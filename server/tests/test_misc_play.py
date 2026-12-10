"""Unit tests for misc_play_data.py (WarOrder extras, Duplicate sweep/extras, Gift/Exchange/Shop)."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import battle_data
import codec
import misc_play_data


def _session_writer(uid: int = 10001) -> codec.FastBufWriter:
    w = codec.FastBufWriter()
    w.i64(uid).i32(1).i32(1)
    return w


def _write_dup_common(
    w: codec.FastBufWriter,
    dup_entry: int = 0,
    dup_type: int = 0,
    trench_entry: int = 1,
    battle_entry: int = 1,
    stage: int = 1,
    grade: int = 3,
) -> codec.FastBufWriter:
    w.i32(dup_entry).i32(dup_type).i32(trench_entry).i32(battle_entry).u8(stage).u8(grade)
    return w


def _unpack_single(raw: bytes) -> codec.Frame:
    assert raw is not None
    return codec.parse_frame(raw)


class TestMiscPlayData(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        self.save_calls = 0

        def _mock_save(_state):
            self.save_calls += 1

        battle_data.save_progress = _mock_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(copy.deepcopy(self._orig_state))
        battle_data.PROGRESS_STATE['gold'] = 100000
        battle_data.PROGRESS_STATE['stone'] = 10000
        battle_data.PROGRESS_STATE['phyForce'] = 120
        battle_data.PROGRESS_STATE['level'] = 10
        battle_data.PROGRESS_STATE['exp'] = 0
        battle_data.PROGRESS_STATE['items'] = dict(battle_data.PROGRESS_STATE.get('items', {}))
        battle_data.PROGRESS_STATE['warOrderScore'] = 500
        battle_data.PROGRESS_STATE['warOrderStoneState'] = 0
        battle_data.PROGRESS_STATE['warOrderPayState'] = 0

    def tearDown(self):
        battle_data.save_progress = self._orig_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_unhandled_opcode_returns_none(self):
        self.assertIsNone(misc_play_data.handle_misc_play_opcode(999999, b''))
        self.assertEqual(len(misc_play_data.HANDLED_OPCODES), 23)

    def test_war_order_stone_and_money_and_level(self):
        # 4680 PayStoneWarOrder
        raw = misc_play_data.handle_misc_play_opcode(4680, _session_writer().getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4681)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertLess(r.i32(), 10000)
        self.assertEqual(battle_data.PROGRESS_STATE['warOrderStoneState'], 1)

        # 4688 BuyWarOrderLevel
        w = _session_writer().i32(1)
        raw = misc_play_data.handle_misc_play_opcode(4688, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4689)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        _stone = r.i32()
        total_score = r.i32()
        self.assertEqual(total_score, 1000)
        self.assertEqual(r.i32(), 10)  # firstTimes remaining
        self.assertEqual(r.i32(), 5)   # secondTimes remaining

        # 4696 PayMoneyWarOrder
        w = _session_writer().string('tok_abc')
        raw = misc_play_data.handle_misc_play_opcode(4696, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4697)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i32(), 1200)
        self.assertEqual(battle_data.PROGRESS_STATE['warOrderPayState'], 1)

        # 1061 直购结算回调
        battle_data.PROGRESS_STATE['warOrderPayState'] = 0
        misc_play_data.on_pay_war_order_settled('locojoy.wechat.zhanling.98', 1)
        self.assertEqual(battle_data.PROGRESS_STATE['warOrderPayState'], 1)

    def test_war_order_quests_and_shop_exchange(self):
        # 4692 GetWarOrderQuestLists
        raw = misc_play_data.handle_misc_play_opcode(4692, _session_writer().getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4693)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        cnt = r.i16()
        self.assertGreater(cnt, 0)
        first_qid = r.i32()

        # 4690 GetQuestWarOrderScore
        raw = misc_play_data.handle_misc_play_opcode(4690, _session_writer().i32(first_qid).getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4691)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        score1 = r.i32()
        self.assertGreater(score1, 500)

        # 4694 GetWarOrderQuestScore (second quest)
        raw = misc_play_data.handle_misc_play_opcode(4694, _session_writer().i32(first_qid + 1).getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4695)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertGreater(r.i32(), score1)

        # 4916 ReqWarOrderShopInfo
        battle_data.add_item(3188, 100, save=False)
        raw = misc_play_data.handle_misc_play_opcode(4916, _session_writer().getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4917)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        shop_cnt = r.i16()
        self.assertGreater(shop_cnt, 0)
        first_entry = r.i32()

        # 4914 ReqWarOrderExchange
        raw = misc_play_data.handle_misc_play_opcode(4914, _session_writer().i32(first_entry).getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 4915)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i32(), first_entry)
        self.assertEqual(battle_data.PROGRESS_STATE['warOrderShopBought'][str(first_entry)], 1)

    def test_duplicate_forward_and_reward_info(self):
        # 73 DuplicateForward
        w = _session_writer()
        w.i16(2).i64(1001).i64(1002)
        w.i16(0)
        w.bool(False).i16(0).i16(2)
        raw = misc_play_data.handle_misc_play_opcode(73, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 80)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertTrue(r.bool())
        self.assertTrue(r.bool())

        # 785 GetDuplicateRewardInfo
        raw = misc_play_data.handle_misc_play_opcode(785, _session_writer().getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 786)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertGreaterEqual(r.i16(), 1)

    def test_duplicate_smash_and_buy_times(self):
        # 889 DuplicateSmash
        w = _write_dup_common(_session_writer(), dup_entry=0, dup_type=0, trench_entry=2, battle_entry=2)
        w.i32(3).bool(False).bool(True)
        raw = misc_play_data.handle_misc_play_opcode(889, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 896)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 100600)
        self.assertGreater(battle_data.PROGRESS_STATE['level'], 10)
        self.assertGreater(battle_data.PROGRESS_STATE['phyForce'], 102)

        # 1049 DuplicateBuyTimesReq
        w = _write_dup_common(_session_writer(), trench_entry=2)
        w.i32(2).bool(False)
        raw = misc_play_data.handle_misc_play_opcode(1049, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 1056)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['dupBuyTimes']['2'], 2)

        # 1079 DuplicateBuySmashTimesReq
        raw = misc_play_data.handle_misc_play_opcode(1079, _session_writer().getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 1080)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['dupSmashBuyTimes'], 1)

    def test_auto_duplicate_and_new_dungeons_and_smash_dup(self):
        # 1890 AutoDuplicateBegin
        w = _write_dup_common(_session_writer(), trench_entry=1)
        w.i16(2).i64(1001).i64(1002).u32(1000).i16(0)
        raw = misc_play_data.handle_misc_play_opcode(1890, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 1891)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)

        # 1892 AutoDuplicateEnd
        w = _session_writer().bool(True)
        w.buf += (5000).to_bytes(8, 'little')
        w.i32(0).i32(12)
        raw = misc_play_data.handle_misc_play_opcode(1892, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 1893)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)

        # 2310 SmashDupCombat
        w = _write_dup_common(_session_writer(), trench_entry=7)
        w.i32(4)
        raw = misc_play_data.handle_misc_play_opcode(2310, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 2311)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)

        # 2312 SmashDupCondition
        w = _write_dup_common(_session_writer(), trench_entry=7)
        raw = misc_play_data.handle_misc_play_opcode(2312, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 2313)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        _read_dup = (r.i32(), r.i32(), r.i32(), r.i32(), r.u8(), r.u8())
        self.assertEqual(r.i16(), 3)
        self.assertEqual(r.i32(), 4)

    def test_pick_gift_and_exchange_card_chip(self):
        # 817 PickGift
        raw = misc_play_data.handle_misc_play_opcode(817, _session_writer().string('VIP888').getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 818)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.string(), 'VIP888')
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10500)

        # Duplicate pick returns error
        raw2 = misc_play_data.handle_misc_play_opcode(817, _session_writer().string('VIP888').getvalue())
        frame2 = _unpack_single(raw2)
        self.assertEqual(codec.FastBufReader(frame2.payload).i32(), misc_play_data.OP_ERR)

        # 5013 ExchangeCardChip
        w = _session_writer().i32(0).i32(0).i32(5).i64(1001)
        raw = misc_play_data.handle_misc_play_opcode(5013, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 5014)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i32(), 0)

    def test_shop_status_and_currency_shop(self):
        # 2184 GetShopStatusInfo
        goblin_fixed = bool(battle_data.PROGRESS_STATE.get('goblinShop', {}).get('fixed', False))
        raw = misc_play_data.handle_misc_play_opcode(2184, _session_writer().getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 2185)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertGreater(r.i32(), 0)
        self.assertEqual(r.i32(), -1 if goblin_fixed else 86400)

        # 2130 GetCurrencyShopInfo
        raw = misc_play_data.handle_misc_play_opcode(2130, _session_writer().getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 2131)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        cnt = r.i16()
        self.assertGreater(cnt, 0)
        slot0 = r.i32()
        entry0 = r.i32()
        _stack0 = r.i32()
        _buy0 = r.i32()
        cost0 = r.i32()

        # 2132 CurrencyShopBuy (make sure stone covers cost0 if TSV cost is 999999)
        battle_data.PROGRESS_STATE['stone'] = max(10000, cost0 + 500)
        w = _session_writer().i32(slot0).i32(entry0).i32(cost0)
        raw = misc_play_data.handle_misc_play_opcode(2132, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 2133)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)

        # 2134 CurrencyShopRefresh
        w = _session_writer().bool(False)
        raw = misc_play_data.handle_misc_play_opcode(2134, w.getvalue())
        frame = _unpack_single(raw)
        self.assertEqual(frame.opcode, 2135)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i32(), 1)


if __name__ == '__main__':
    unittest.main()
