import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
import left_gift_data


def _session_writer() -> codec.FastBufWriter:
    return codec.FastBufWriter().i64(10001).i32(123456).i32(1)


def _read_item_list(r: codec.FastBufReader):
    cnt = r.i16()
    return [{'entry': r.i32(), 'num': r.i32(), 'diff': r.i32()} for _ in range(cnt)]


class LeftGiftsTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._save_patch = mock.patch.object(battle_data, 'save_progress', return_value=None)
        self._save_patch.start()
        for k in (
            'newServerDailyLoginMark', 'newServerDailyChargeMark',
            'newServerGiftBagMark', 'newServerMissionMark',
            'newServerGrowupMark', 'limitGiftStates', 'superLimitGiftStates',
            'onlineGiftIndex', 'onlineGiftStartTime',
        ):
            battle_data.PROGRESS_STATE.pop(k, None)
        battle_data.PROGRESS_STATE['gold'] = 100000
        battle_data.PROGRESS_STATE['stone'] = 2000
        battle_data.PROGRESS_STATE['vipExp'] = 0
        battle_data.PROGRESS_STATE['items'] = {'1229': 2, '2424': 10}

    def tearDown(self):
        self._save_patch.stop()
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_user_left_gift_fields_non_empty(self):
        fields = left_gift_data.build_user_left_gift_fields()
        self.assertGreater(fields['server_start_time'], 0)
        self.assertIn('new_server_gift', fields)
        self.assertGreater(len(fields['limit_gift_state']['items']), 0)

    def test_new_server_celebration_rewards_and_buy(self):
        # 4868 -> 4869
        resp = left_gift_data.handle_left_gift_packet(4868, _session_writer().getvalue())
        self.assertIsNotNone(resp)
        f = codec.parse_frame(resp)
        self.assertEqual(f.opcode, 4869)
        self.assertEqual(codec.FastBufReader(f.payload).i32(), 0)

        # type=0 (DayReward) day=0 -> 4|1229|1#4|704|10#4|1927|1
        req = _session_writer().i32(0).i32(0).i32(0).getvalue()
        f = codec.parse_frame(left_gift_data.handle_left_gift_packet(4870, req))
        self.assertEqual(f.opcode, 4871)
        r = codec.FastBufReader(f.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['1229'], 3)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['704'], 10)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['1927'], 1)

        # 重复领取拒绝
        f_dup = codec.parse_frame(left_gift_data.handle_left_gift_packet(4870, req))
        self.assertEqual(codec.FastBufReader(f_dup.payload).i32(), 1)

        # type=3 (UpgradeReward) day=0, index=1 -> 2|-1|100000 (gold), index=2 -> 3|-1|500 (stone)
        gold_before = battle_data.PROGRESS_STATE['gold']
        req_up1 = _session_writer().i32(3).i32(0).i32(1).getvalue()
        f_up1 = codec.parse_frame(left_gift_data.handle_left_gift_packet(4870, req_up1))
        self.assertEqual(codec.FastBufReader(f_up1.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], gold_before + 100000)

        stone_before = battle_data.PROGRESS_STATE['stone']
        req_up2 = _session_writer().i32(3).i32(0).i32(2).getvalue()
        f_up2 = codec.parse_frame(left_gift_data.handle_left_gift_packet(4870, req_up2))
        self.assertEqual(codec.FastBufReader(f_up2.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], stone_before + 500)

        # type=4 (CelebrationReward) day=0, index=0 -> 花费300符石购买 4|702|10
        stone_before = battle_data.PROGRESS_STATE['stone']
        req_buy = _session_writer().i32(4).i32(0).i32(0).getvalue()
        f_buy = codec.parse_frame(left_gift_data.handle_left_gift_packet(4870, req_buy))
        self.assertEqual(codec.FastBufReader(f_buy.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], stone_before - 300)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['702'], 10)

    def test_limit_gift_state_and_rewards(self):
        f_state = codec.parse_frame(left_gift_data.handle_left_gift_packet(4736, _session_writer().getvalue()))
        self.assertEqual(f_state.opcode, 4737)
        r = codec.FastBufReader(f_state.payload)
        self.assertEqual(r.i32(), 0)
        cnt = r.i16()
        self.assertGreater(cnt, 0)
        first_gift_id = r.i32()
        self.assertEqual(first_gift_id, 0)

        # 领取 entry=0: 4|3057|5#4|1229|1#4|2422|1
        req = _session_writer().i32(0).getvalue()
        f_rew = codec.parse_frame(left_gift_data.handle_left_gift_packet(4738, req))
        self.assertEqual(f_rew.opcode, 4739)
        rr = codec.FastBufReader(f_rew.payload)
        self.assertEqual(rr.i32(), 0)   # result
        self.assertEqual(rr.i32(), 0)   # giftId
        _lv, _exp, _gold, _stone, _phy, _fm, _jj = rr.i32(), rr.i32(), rr.i64(), rr.i32(), rr.i32(), rr.i32(), rr.i32()
        card_cnt = rr.i16()
        self.assertEqual(card_cnt, 0)
        items = _read_item_list(rr)
        item_map = {it['entry']: it for it in items}
        # 1229 原本有 2 个，本次 +1，最新总量应为 3
        self.assertEqual(item_map[1229]['num'], 3)
        self.assertEqual(item_map[1229]['diff'], 1)
        self.assertEqual(item_map[3057]['num'], 5)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['1229'], 3)

        # 再次领取同 giftId 应失败
        f_dup = codec.parse_frame(left_gift_data.handle_left_gift_packet(4738, req))
        self.assertEqual(codec.FastBufReader(f_dup.payload).i32(), 1)

    def test_online_gift_flow(self):
        f_state = codec.parse_frame(left_gift_data.handle_left_gift_packet(4744, _session_writer().getvalue()))
        self.assertEqual(f_state.opcode, 4745)
        r = codec.FastBufReader(f_state.payload)
        self.assertEqual(r.i32(), 0)
        _start, cont, idx, st = r.i32(), r.i32(), r.i32(), r.i32()
        self.assertEqual(idx, 0)
        self.assertEqual(st, 1)
        self.assertEqual(cont, 300)

        # 领取第0档: 4|1227|1
        f_rew = codec.parse_frame(left_gift_data.handle_left_gift_packet(4752, _session_writer().i32(0).getvalue()))
        self.assertEqual(f_rew.opcode, 4753)
        self.assertEqual(codec.FastBufReader(f_rew.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['1227'], 1)
        self.assertEqual(battle_data.PROGRESS_STATE['onlineGiftIndex'], 1)

        # 第6档 (entry=6): 3|-1|888 (符石+888)
        battle_data.PROGRESS_STATE['onlineGiftIndex'] = 6
        stone_before = battle_data.PROGRESS_STATE['stone']
        f_rew6 = codec.parse_frame(left_gift_data.handle_left_gift_packet(4752, _session_writer().i32(6).getvalue()))
        self.assertEqual(codec.FastBufReader(f_rew6.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], stone_before + 888)

    def test_super_limit_gift_flow_and_sync(self):
        # 5239 -> 5240
        f_info = codec.parse_frame(left_gift_data.handle_left_gift_packet(5239, _session_writer().getvalue()))
        self.assertEqual(f_info.opcode, 5240)
        r = codec.FastBufReader(f_info.payload)
        self.assertEqual(r.i32(), 0)
        self.assertGreater(r.i16(), 0)

        # 279 -> 280 同步配置
        req_sync = _session_writer().i16(2).i32(0).i32(7).getvalue()
        f_sync = codec.parse_frame(left_gift_data.handle_left_gift_packet(279, req_sync))
        self.assertEqual(f_sync.opcode, 280)
        rs = codec.FastBufReader(f_sync.payload)
        self.assertEqual(rs.i32(), 0)
        row_cnt = rs.i16()
        self.assertEqual(row_cnt, 2)
        self.assertEqual(rs.i32(), 0)  # first row entry

        # 5241 -> 5248 领取 entry=0: 3|-1|1200#4|2424|72#4|4886|20#2|-1|8688688
        gold_before = battle_data.PROGRESS_STATE['gold']
        stone_before = battle_data.PROGRESS_STATE['stone']
        req_rew = _session_writer().i32(0).getvalue()
        f_rew = codec.parse_frame(left_gift_data.handle_left_gift_packet(5241, req_rew))
        self.assertEqual(f_rew.opcode, 5248)
        rr = codec.FastBufReader(f_rew.payload)
        self.assertEqual(rr.i32(), 0)   # result
        self.assertEqual(rr.i32(), 0)   # giftId
        _lv, _exp, gold_now, stone_now = rr.i32(), rr.i32(), rr.i64(), rr.i32()
        self.assertEqual(gold_now, gold_before + 8688688)
        self.assertEqual(stone_now, stone_before + 1200)
        _phy, _fm, _jj = rr.i32(), rr.i32(), rr.i32()
        self.assertEqual(rr.i16(), 0)  # cardList
        items = _read_item_list(rr)
        item_map = {it['entry']: it for it in items}
        # 2424 原本有 10 个，本次 +72 -> 最新总量 82
        self.assertEqual(item_map[2424]['num'], 82)
        self.assertEqual(item_map[2424]['diff'], 72)
        self.assertEqual(item_map[4886]['num'], 20)

        # 重复领取拒绝
        f_dup = codec.parse_frame(left_gift_data.handle_left_gift_packet(5241, req_rew))
        self.assertEqual(codec.FastBufReader(f_dup.payload).i32(), 1)


if __name__ == '__main__':
    unittest.main()
