import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

import battle_data
import codec
import pvp_data
from opcodes import OPCODE_NAMES


def _make_session_prefix(uid: int = 10001) -> bytes:
    w = codec.FastBufWriter()
    w.i64(uid)
    w.i32(1)
    w.i32(1)
    return w.getvalue()


class TestPvpAndWorldBoss(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        self.save_calls = 0

        def _fake_save(state):
            self.save_calls += 1

        battle_data.save_progress = _fake_save
        battle_data.PROGRESS_STATE.pop('pvp', None)
        battle_data.PROGRESS_STATE['gold'] = 100000
        battle_data.PROGRESS_STATE['stone'] = 10000

    def tearDown(self):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)
        battle_data.save_progress = self._orig_save

    def test_npc_bot_pool(self):
        self.assertGreaterEqual(len(pvp_data.NPC_BOTS), 15)
        self.assertLessEqual(len(pvp_data.NPC_BOTS), 20)
        uids = [b['userId'] for b in pvp_data.NPC_BOTS]
        names = [b['name'] for b in pvp_data.NPC_BOTS]
        self.assertEqual(len(uids), len(set(uids)))
        self.assertEqual(len(names), len(set(names)))
        for bot in pvp_data.NPC_BOTS:
            self.assertGreater(bot['level'], 0)
            self.assertGreater(bot['teamPower'], 0)
            self.assertGreaterEqual(len(bot['cards']), 4)

    def test_all_handled_opcodes_roundtrip(self):
        self.assertEqual(len(pvp_data.HANDLED_OPCODES), 71)
        self.assertIsNone(pvp_data.handle_pvp_opcode(1814, b''))  # C2S_GETARENAALLRANK (rank_data)
        self.assertIsNone(pvp_data.handle_pvp_opcode(5205, b''))  # C2S_GETCAMPWARRANKLIST (rank_data)
        self.assertIsNone(pvp_data.handle_pvp_opcode(999999, b''))

        sess = _make_session_prefix()
        for op in pvp_data.HANDLED_OPCODES:
            raw = pvp_data.handle_pvp_opcode(op, sess)
            self.assertIsNotNone(raw, f'opcode {op} ({OPCODE_NAMES.get(op)}) returned None')
            frame = codec.parse_frame(raw)
            s2c_name = OPCODE_NAMES.get(frame.opcode, '')
            self.assertTrue(s2c_name.startswith('S2C_'), f'unexpected response {frame.opcode} for {op}')
            self.assertGreater(len(frame.payload), 0)

    def test_world_boss_flow(self):
        sess = _make_session_prefix()
        # Req
        w = codec.FastBufWriter()
        w.buf += sess
        w.i32(1)
        resp = pvp_data.handle_pvp_opcode(149, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 150)

        # Encourage
        w = codec.FastBufWriter()
        w.buf += sess
        w.i32(1)
        w.i32(0)
        resp = pvp_data.handle_pvp_opcode(153, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 256)
        self.assertEqual(battle_data.PROGRESS_STATE['pvp']['world_boss']['attStrengthTimes'], 1)

        # Combat
        w = codec.FastBufWriter()
        w.buf += sess
        w.i32(1)
        w.i16(2)
        w.i64(1001)
        w.i64(1002)
        w.bool(False)
        resp = pvp_data.handle_pvp_opcode(151, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 152)

        # CombatEnd
        w = codec.FastBufWriter()
        w.buf += sess
        w.i32(1)
        w.bool(True)
        w.buf += (123456).to_bytes(8, 'little')
        w.i32(0)
        w.i32(30)
        resp = pvp_data.handle_pvp_opcode(917, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 918)
        self.assertEqual(battle_data.PROGRESS_STATE['pvp']['world_boss']['myDamage'], 123456)
        self.assertGreater(self.save_calls, 0)

        # Gains
        resp = pvp_data.handle_pvp_opcode(259, sess)
        self.assertEqual(codec.parse_frame(resp).opcode, 260)
        self.assertTrue(battle_data.PROGRESS_STATE['pvp']['world_boss']['pickRewardFlag'])

    def test_arena_ladder_and_shop_flow(self):
        sess = _make_session_prefix()
        # Combat
        w = codec.FastBufWriter()
        w.buf += sess
        w.i32(10)
        w.i32(0)
        w.i64(30010)
        w.i16(2)
        w.i64(1001)
        w.i64(1002)
        w.u32(1700000000)
        resp = pvp_data.handle_pvp_opcode(1171, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 1172)

        # CombatEnd (win against rank 10 from rank 15)
        w = codec.FastBufWriter()
        w.buf += sess
        w.bool(True)
        w.buf += (88000).to_bytes(8, 'little')
        w.i32(0)
        w.i32(18)
        w.i64(30010)
        w.i32(0)
        w.i32(10)
        resp = pvp_data.handle_pvp_opcode(1173, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 1174)
        ar = battle_data.PROGRESS_STATE['pvp']['arena']
        self.assertEqual(ar['selfOrder'], 10)
        self.assertEqual(ar['bestOrder'], 10)
        self.assertEqual(len(ar['history']), 1)

        # ShopBuy
        w = codec.FastBufWriter()
        w.buf += sess
        w.i32(0)
        w.i32(1301)
        w.i32(100)
        resp = pvp_data.handle_pvp_opcode(1297, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 1298)
        self.assertEqual(ar['shop'][0]['buyCount'], 1)
        self.assertEqual(ar['score'], 5000 + 100 - 100)

        # ShopRefresh
        resp = pvp_data.handle_pvp_opcode(1299, sess)
        self.assertEqual(codec.parse_frame(resp).opcode, 1300)
        self.assertEqual(ar['shopRefreshCount'], 1)

    def test_lol_arena_flow(self):
        sess = _make_session_prefix()
        # Set member
        w = codec.FastBufWriter()
        w.buf += sess
        w.i32(6)
        w.i16(3)
        w.i64(1001)
        w.i64(1002)
        w.i64(1003)
        resp = pvp_data.handle_pvp_opcode(1856, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 1857)
        self.assertEqual(battle_data.PROGRESS_STATE['pvp']['lol_arena']['formation']['card_id'], [1001, 1002, 1003])

        # Disable card
        w = codec.FastBufWriter()
        w.buf += sess
        w.i64(300140)
        w.i32(14)
        resp = pvp_data.handle_pvp_opcode(1860, w.getvalue())
        self.assertEqual(codec.parse_frame(resp).opcode, 1861)
        self.assertIn(300140, battle_data.PROGRESS_STATE['pvp']['lol_arena']['disabled_cards'])

    def test_chamship_flow(self):
        sess = _make_session_prefix()
        resp = pvp_data.handle_pvp_opcode(4370, sess)
        self.assertEqual(codec.parse_frame(resp).opcode, 4371)
        self.assertTrue(battle_data.PROGRESS_STATE['pvp']['chamship']['signed_up'])

        resp = pvp_data.handle_pvp_opcode(4376, sess)
        self.assertEqual(codec.parse_frame(resp).opcode, 4377)
        self.assertEqual(battle_data.PROGRESS_STATE['pvp']['chamship']['winTargets'], 1)

    def test_campwar_and_brawl_flow(self):
        sess = _make_session_prefix()
        resp = pvp_data.handle_pvp_opcode(5137, sess)
        self.assertEqual(codec.parse_frame(resp).opcode, 5138)
        self.assertEqual(battle_data.PROGRESS_STATE['pvp']['campwar']['win_boxs_process'], 1)

        resp = pvp_data.handle_pvp_opcode(5459, sess)
        self.assertEqual(codec.parse_frame(resp).opcode, 5460)
        self.assertEqual(battle_data.PROGRESS_STATE['pvp']['brawl']['ranking'], 11)
        self.assertEqual(battle_data.PROGRESS_STATE['pvp']['brawl']['score'], 1250)


if __name__ == '__main__':
    unittest.main()
