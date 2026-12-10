import copy
import json
import os
import sys
import unittest

_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SERVER_DIR not in sys.path:
    sys.path.insert(0, _SERVER_DIR)

import battle_data
import codec
import quest_data

with open(os.path.join(_SERVER_DIR, 'fastbuf_schema.json'), 'r', encoding='utf-8') as _f:
    _SCHEMA = json.load(_f)
_CLASSES = _SCHEMA.get('classes', {})
_ENUMS = set(_SCHEMA.get('enums', []))


def _read_type(r: codec.FastBufReader, tname: str):
    if tname in ('int', 'OpResult') or tname in _ENUMS:
        return r.i32()
    if tname == 'uint':
        return r.u32()
    if tname == 'short':
        return r.i16()
    if tname == 'ushort':
        return r.u16()
    if tname in ('long', 'ulong'):
        return r.i64()
    if tname == 'bool':
        return r.bool()
    if tname == 'byte':
        return r.u8()
    if tname == 'string':
        return r.string()
    if tname == 'float':
        import struct
        return struct.unpack('<f', r.bytes(4))[0]
    if tname.startswith('List<') and tname.endswith('>'):
        inner = tname[5:-1]
        n = r.i16()
        return [_read_type(r, inner) for _ in range(n)]
    if tname in _CLASSES:
        return {fname: _read_type(r, ftype) for ftype, fname in _CLASSES[tname]}
    raise ValueError(f'Unknown type: {tname}')


def _decode_class(class_name: str, payload: bytes):
    r = codec.FastBufReader(payload)
    return _read_type(r, class_name)


def _make_session_payload(extra_ints=()):
    w = codec.FastBufWriter()
    w.i64(10001)
    w.i32(1)
    w.i32(1)
    for v in extra_ints:
        w.i32(v)
    return w.getvalue()


def _unpack_frame(raw: bytes) -> codec.Frame:
    return codec.parse_frame(raw)


class QuestDataTests(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        self.saved_calls = []

        battle_data.PROGRESS_STATE = {
            'level': 1,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'phyForce': 120,
            'passed': {},
            'items': {'701': 10},
        }
        battle_data.save_progress = lambda st: self.saved_calls.append(copy.deepcopy(st))

    def tearDown(self):
        battle_data.PROGRESS_STATE = self._orig_state
        battle_data.save_progress = self._orig_save

    def test_unknown_opcode_returns_none(self):
        self.assertIsNone(quest_data.handle_quest_opcode(999999, b''))

    def test_get_and_commit_daily_quest(self):
        raw = quest_data.handle_quest_opcode(1159, _make_session_payload())
        frame = _unpack_frame(raw)
        self.assertEqual(frame.opcode, 1160)
        msg = _decode_class('S2C_GetDailyQuest', frame.payload)
        self.assertEqual(msg['result'], 0)
        self.assertFalse(msg['haveReceiveReward'])
        by_entry = {c['entry']: c for c in msg['rewardConfigs']}
        self.assertIn(0, by_entry)
        self.assertEqual(by_entry[0]['flag'], quest_data.FLAG_CAN_DRAW)
        self.assertEqual(by_entry[6]['flag'], quest_data.FLAG_NOT_FINISH)
        self.assertEqual(by_entry[6]['parameter'], 0)
        self.assertEqual(by_entry[6]['parameter2'], 5)
        self.assertEqual(by_entry[7]['flag'], quest_data.FLAG_NOT_FINISH)
        self.assertEqual(by_entry[7]['parameter'], 0)
        self.assertEqual(by_entry[7]['parameter2'], 10)

        # Commit entry 0 (超能午餐: +60 phyForce, +10 activityScore)
        raw_commit = quest_data.handle_quest_opcode(1157, _make_session_payload((0,)))
        f_commit = _unpack_frame(raw_commit)
        self.assertEqual(f_commit.opcode, 1158)
        res = _decode_class('S2C_CommitDailyQuest', f_commit.payload)
        self.assertEqual(res['result'], 0)
        self.assertEqual(res['phyForce'], 180)
        self.assertEqual(res['rewards']['addPhyForce'], 60)
        self.assertEqual(battle_data.PROGRESS_STATE['dailyQuests']['activityScore'], 10)
        self.assertEqual(len(self.saved_calls), 1)

        # Idempotent re-commit does not double grant
        raw_dup = quest_data.handle_quest_opcode(1157, _make_session_payload((0,)))
        res_dup = _decode_class('S2C_CommitDailyQuest', _unpack_frame(raw_dup).payload)
        self.assertEqual(res_dup['result'], 0)
        self.assertEqual(res_dup['phyForce'], 180)
        self.assertEqual(res_dup['rewards']['addPhyForce'], 0)

        # Verify flag changed to FLAG_HAVE_DRAW
        raw2 = quest_data.handle_quest_opcode(1159, _make_session_payload())
        msg2 = _decode_class('S2C_GetDailyQuest', _unpack_frame(raw2).payload)
        self.assertTrue(msg2['haveReceiveReward'])
        by_entry2 = {c['entry']: c for c in msg2['rewardConfigs']}
        self.assertEqual(by_entry2[0]['flag'], quest_data.FLAG_HAVE_DRAW)

    def test_daily_quest_progress_and_exp_levelup(self):
        # Partial progress: 2/5 -> FLAG_NOT_FINISH
        quest_data.advance_daily_quest(4, delta=2, save=False)
        raw_part = quest_data.handle_quest_opcode(1159, _make_session_payload())
        msg_part = _decode_class('S2C_GetDailyQuest', _unpack_frame(raw_part).payload)
        by_part = {c['entry']: c for c in msg_part['rewardConfigs']}
        self.assertEqual(by_part[6]['parameter'], 2)
        self.assertEqual(by_part[6]['parameter2'], 5)
        self.assertEqual(by_part[6]['flag'], quest_data.FLAG_NOT_FINISH)

        # Advance lottery daily quest to 5/5 (type=4, entry=6, target=5, reward=7: +5000 gold, +30 exp, +20 act)
        quest_data.advance_daily_quest(4, delta=3, save=False)
        raw = quest_data.handle_quest_opcode(1159, _make_session_payload())
        msg = _decode_class('S2C_GetDailyQuest', _unpack_frame(raw).payload)
        by_entry = {c['entry']: c for c in msg['rewardConfigs']}
        self.assertEqual(by_entry[6]['parameter'], 5)
        self.assertEqual(by_entry[6]['parameter2'], 5)
        self.assertEqual(by_entry[6]['flag'], quest_data.FLAG_CAN_DRAW)

        raw_commit = quest_data.handle_quest_opcode(1157, _make_session_payload((6,)))
        res = _decode_class('S2C_CommitDailyQuest', _unpack_frame(raw_commit).payload)
        self.assertEqual(res['result'], 0)
        self.assertEqual(res['rewards']['addGold'], 5000)
        self.assertEqual(res['rewards']['addExp'], 30)
        self.assertGreaterEqual(res['level'], 1)
        self.assertEqual(battle_data.PROGRESS_STATE['dailyQuests']['activityScore'], 20)

    def test_commit_invalid_daily_quest(self):
        raw = quest_data.handle_quest_opcode(1157, _make_session_payload((9999,)))
        res = _decode_class('S2C_CommitDailyQuest', _unpack_frame(raw).payload)
        self.assertEqual(res['result'], 1)

    def test_daily_quest_activity_state_and_rewards(self):
        # Not enough liveness -> cannot claim box 0 (need 60)
        raw_fail = quest_data.handle_quest_opcode(4742, _make_session_payload((0,)))
        f_fail = _unpack_frame(raw_fail)
        self.assertEqual(f_fail.opcode, 4743)
        res_fail = _decode_class('S2C_GetDailyQuestActivityRewards', f_fail.payload)
        self.assertEqual(res_fail['result'], 1)

        # Reach 60 liveness via daily quests
        dq = quest_data._ensure_daily_state(battle_data.PROGRESS_STATE)
        dq['activityScore'] = 65

        raw_state = quest_data.handle_quest_opcode(4740, _make_session_payload())
        f_state = _unpack_frame(raw_state)
        self.assertEqual(f_state.opcode, 4741)
        st_msg = _decode_class('S2C_GetDailyQuestActivityState', f_state.payload)
        self.assertEqual(st_msg['result'], 0)
        acts = {a['activityId']: a for a in st_msg['activityList']}
        self.assertEqual(acts[0]['activityState'], quest_data.ACTIVITY_STATE_FINISH)
        self.assertEqual(acts[1]['activityState'], quest_data.ACTIVITY_STATE_BASE)

        # Claim box 0 (+20 stone, +20000 gold)
        raw_claim = quest_data.handle_quest_opcode(4742, _make_session_payload((0,)))
        res_claim = _decode_class('S2C_GetDailyQuestActivityRewards', _unpack_frame(raw_claim).payload)
        self.assertEqual(res_claim['result'], 0)
        self.assertEqual(res_claim['stone'], 10020)
        self.assertEqual(res_claim['gold'], 120000)

        # State becomes GOT (1)
        raw_state2 = quest_data.handle_quest_opcode(4740, _make_session_payload())
        st_msg2 = _decode_class('S2C_GetDailyQuestActivityState', _unpack_frame(raw_state2).payload)
        acts2 = {a['activityId']: a for a in st_msg2['activityList']}
        self.assertEqual(acts2[0]['activityState'], quest_data.ACTIVITY_STATE_GOT)

    def test_main_quest_list_and_commit_unlocks_next(self):
        battle_data.PROGRESS_STATE['level'] = 5
        raw = quest_data.handle_quest_opcode(135, _make_session_payload())
        f_list = _unpack_frame(raw)
        self.assertEqual(f_list.opcode, 136)
        msg = _decode_class('S2C_GetQuestList', f_list.payload)
        self.assertEqual(msg['result'], 0)
        qmap = {q['entry']: q for q in msg['questList']}
        self.assertIn(0, qmap)
        self.assertTrue(qmap[0]['is_finish'])
        self.assertNotIn(1, qmap)  # need_quest=0

        # Commit quest 0 (+5000 gold, +5x item 701)
        raw_commit = quest_data.handle_quest_opcode(137, _make_session_payload((0,)))
        f_commit = _unpack_frame(raw_commit)
        self.assertEqual(f_commit.opcode, 144)
        res = _decode_class('S2C_CommitQuest', f_commit.payload)
        self.assertEqual(res['result'], 0)
        self.assertEqual(res['questEntry'], 0)
        self.assertEqual(res['gold'], 105000)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['701'], 15)
        next_qmap = {q['entry']: q for q in res['questList']}
        self.assertNotIn(0, next_qmap)
        self.assertIn(1, next_qmap)
        self.assertFalse(next_qmap[1]['is_finish'])

    def test_achievements_info_query_and_gain(self):
        battle_data.PROGRESS_STATE['level'] = 12
        battle_data.PROGRESS_STATE['passed'] = {'0': 3, '1': 3}

        raw_info = quest_data.handle_quest_opcode(265, _make_session_payload())
        f_info = _unpack_frame(raw_info)
        self.assertEqual(f_info.opcode, 272)
        info = _decode_class('S2C_GetAchievementInfo', f_info.payload)
        self.assertEqual(info['result'], 0)
        kv = dict(zip(info['keys'], info['value']))
        self.assertEqual(kv[33], 12)
        self.assertEqual(kv[35], 2)

        # Query can-gain achievements (entry 0 requires level >= 10)
        raw_q = quest_data.handle_quest_opcode(263, _make_session_payload())
        f_q = _unpack_frame(raw_q)
        self.assertEqual(f_q.opcode, 264)
        r_q = codec.FastBufReader(f_q.payload)
        self.assertEqual(r_q.i32(), 0)
        cnt = r_q.i32()
        can_gain = [r_q.i32() for _ in range(cnt)]
        self.assertIn(0, can_gain)

        # Gain achievement 0 (+50 gold)
        raw_g = quest_data.handle_quest_opcode(273, _make_session_payload((0,)))
        f_g = _unpack_frame(raw_g)
        self.assertEqual(f_g.opcode, 274)
        r_g = codec.FastBufReader(f_g.payload)
        self.assertEqual(r_g.i32(), 0)
        self.assertEqual(r_g.i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 100050)
        self.assertIn(0, battle_data.PROGRESS_STATE['achievements']['claimed'])

    def test_daily_reset_on_new_date(self):
        battle_data.PROGRESS_STATE['dailyQuests'] = {
            'date': '2020-01-01',
            'claimed': [0, 1],
            'progress': {'6': 5},
            'activityScore': 100,
            'activityClaimed': [0],
        }
        raw = quest_data.handle_quest_opcode(1159, _make_session_payload())
        msg = _decode_class('S2C_GetDailyQuest', _unpack_frame(raw).payload)
        self.assertFalse(msg['haveReceiveReward'])
        self.assertEqual(battle_data.PROGRESS_STATE['dailyQuests']['activityScore'], 0)
        self.assertEqual(battle_data.PROGRESS_STATE['dailyQuests']['claimed'], [])


if __name__ == '__main__':
    unittest.main()
