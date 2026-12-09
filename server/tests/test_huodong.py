"""主城活动页（huodong_data.py）单元测试。"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
import huodong_data


def _hdr() -> codec.FastBufWriter:
    w = codec.FastBufWriter()
    w.i64(10001)
    w.i32(1)
    w.i32(1)
    return w


class TestHuodongData(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        battle_data.save_progress = lambda _st: None

    def tearDown(self) -> None:
        battle_data.save_progress = self._orig_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_get_activity_data_all_class_types(self) -> None:
        # actClassType=0 常驻主城活动页：应包含官方表全部主要活动类型
        f0 = codec.parse_frame(huodong_data.build_s2c_get_activity_data(0))
        self.assertEqual(f0.opcode, 1088)
        r0 = codec.FastBufReader(f0.payload)
        self.assertEqual(r0.i32(), 0)  # result
        self.assertEqual(r0.i32(), 0)  # actClassType
        cnt0 = r0.i16()
        self.assertGreaterEqual(cnt0, 15)

        # actClassType=1, 2, 3, 4, 5 均能正常编码且返回正确数量
        expected_min = {1: 3, 2: 3, 3: 4, 4: 1, 5: 3}
        for ctype, min_cnt in expected_min.items():
            fc = codec.parse_frame(huodong_data.build_s2c_get_activity_data(ctype))
            self.assertEqual(fc.opcode, 1088)
            rc = codec.FastBufReader(fc.payload)
            self.assertEqual(rc.i32(), 0)
            self.assertEqual(rc.i32(), ctype)
            self.assertGreaterEqual(rc.i16(), min_cnt)

    def test_draw_activity_prize_updates_gold_and_claimed(self) -> None:
        battle_data.PROGRESS_STATE['gold'] = 100000
        battle_data.PROGRESS_STATE['txActClaimed'] = {}

        # 6818(双旦累计登录) 第0档(subEntry=0 -> schema 0: 500000金币)
        w = _hdr()
        w.i32(6818)
        w.i32(0)
        w.i32(1)
        f = codec.parse_frame(huodong_data.build_s2c_draw_activity_prize(w.getvalue()))
        self.assertEqual(f.opcode, 1136)
        r = codec.FastBufReader(f.payload)
        self.assertEqual(r.i32(), 0)  # result
        self.assertEqual(r.i32(), 0)  # activity_type
        self.assertEqual(r.i32(), 6818)
        self.assertEqual(r.i32(), 0)
        self.assertTrue(battle_data.PROGRESS_STATE['txActClaimed'].get('6818_0'))
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 600000)

    def test_collect_exchange_consumes_and_grants(self) -> None:
        # tencent_collect_exchange_config entry=0 需要 14|3297|180，奖励 schema=2336
        battle_data.PROGRESS_STATE.setdefault('items', {})['3297'] = 200
        battle_data.PROGRESS_STATE['txExchangeCount'] = {}

        w = _hdr()
        w.i32(6822)
        w.i32(0)
        w.i32(1)
        f = codec.parse_frame(huodong_data.build_s2c_collect_exchange(w.getvalue()))
        self.assertEqual(f.opcode, 1556)
        r = codec.FastBufReader(f.payload)
        self.assertEqual(r.i32(), 0)  # result
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get('3297'), 20)
        self.assertEqual(battle_data.PROGRESS_STATE['txExchangeCount'].get('6822_0'), 1)

        # 材料不足时返回 result=1
        f_fail = codec.parse_frame(huodong_data.build_s2c_collect_exchange(w.getvalue()))
        self.assertEqual(f_fail.opcode, 1556)
        self.assertEqual(codec.FastBufReader(f_fail.payload).i32(), 1)

    def test_tx_buy_store_item_and_vip_delegate(self) -> None:
        # 购买 tencent_store_config entry=0 (388符石)
        battle_data.PROGRESS_STATE['stone'] = 5000
        battle_data.PROGRESS_STATE['txStoreBought'] = {}
        w = _hdr()
        w.i32(0)
        w.i32(1)
        w.i32(2)
        f = codec.parse_frame(huodong_data.build_s2c_tx_buy_store_item(w.getvalue()))
        self.assertEqual(f.opcode, 1078)
        self.assertEqual(codec.FastBufReader(f.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 5000 - 388)
        self.assertEqual(battle_data.PROGRESS_STATE['txStoreBought']['0']['total'], 1)

        # VIP 礼包商品仍委托 battle_data 处理
        if hasattr(battle_data, '_VIP_GIFT_BY_ID') and battle_data._VIP_GIFT_BY_ID:
            vip_cid = next(iter(battle_data._VIP_GIFT_BY_ID.keys()))
            battle_data.PROGRESS_STATE['vipExp'] = 999999
            battle_data.PROGRESS_STATE['stone'] = 100000
            battle_data.PROGRESS_STATE['vipGiftBought'] = {}
            wv = _hdr()
            wv.i32(vip_cid)
            wv.i32(1)
            wv.i32(2)
            fv = codec.parse_frame(huodong_data.build_s2c_tx_buy_store_item(wv.getvalue()))
            self.assertEqual(fv.opcode, 1078)
            self.assertEqual(codec.FastBufReader(fv.payload).i32(), 0)

    def test_tiger_cornucopia_roulette_protocols(self) -> None:
        # 老虎机 4128 / 4130 / 4132
        w = _hdr(); w.i32(4145)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_get_tiger_lottery_info(w.getvalue())).opcode, 4129)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_change_tiger_active_lottery(w.getvalue())).opcode, 4131)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_gain_tiger_lottery(w.getvalue())).opcode, 4133)

        # 招财猫 4194
        battle_data.PROGRESS_STATE['stone'] = 1000
        wc = _hdr(); wc.bool(False); wc.i32(4011)
        fc = codec.parse_frame(huodong_data.build_s2c_cornucopia_gain(wc.getvalue()))
        self.assertEqual(fc.opcode, 4195)
        self.assertEqual(codec.FastBufReader(fc.payload).i32(), 0)
        self.assertGreater(battle_data.PROGRESS_STATE['stone'], 1000)

        # 积分转盘 4356 / 4358 / 4360 / 4368
        ws = _hdr(); ws.i32(6841)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_tc_act_score_roulette_get(ws.getvalue())).opcode, 4357)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_tc_act_score_roulette(ws.getvalue())).opcode, 4359)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_fresh_tc_act_score_roulette(ws.getvalue())).opcode, 4361)
        wo = _hdr(); wo.i32(6841); wo.i32(10)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_obtain_tc_act_score_item(wo.getvalue())).opcode, 4369)

        # 嘉年华转盘 4708 / 4710 & 幸运转盘 2320
        wu = _hdr(); wu.i32(261223039)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_user_roulette_state(wu.getvalue())).opcode, 4709)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_get_new_user_roulette(wu.getvalue())).opcode, 4711)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_tc_act_roulette(ws.getvalue())).opcode, 2321)

        # 辅助协议 4216 / 2322 / 2182
        w_click = _hdr(); w_click.i32(1)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_click_ten_active(w_click.getvalue())).opcode, 4217)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_tc_act_buy_fund(ws.getvalue())).opcode, 2323)
        w_box = _hdr(); w_box.i32(6818); w_box.i32(0)
        self.assertEqual(codec.parse_frame(huodong_data.build_s2c_get_tc_act_box_id(w_box.getvalue())).opcode, 2183)


if __name__ == '__main__':
    unittest.main()
