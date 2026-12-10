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

    def test_cornucopia_info_gain_and_limit(self) -> None:
        def _decode_s2c(payload: bytes) -> dict:
            r = codec.FastBufReader(payload)
            res = r.i32()
            act_entry = r.i32()
            stone = r.i32()
            stone_gain = r.i32()
            stone_need = r.i32()
            stone_max = r.i32()
            cnt = r.i16()
            msgs = [{'name': r.string(), 'stone': r.i32()} for _ in range(cnt)]
            parm1 = r.i32()
            return {
                'result': res,
                'activity_entry': act_entry,
                'stone': stone,
                'stone_gain': stone_gain,
                'stone_need': stone_need,
                'stone_max': stone_max,
                'msgs': msgs,
                'parm1': parm1,
            }

        battle_data.PROGRESS_STATE['stone'] = 1000
        battle_data.PROGRESS_STATE['txCornucopiaStep'] = {}
        battle_data.PROGRESS_STATE['txCornucopiaMsgs'] = []

        # 1. bgetinfo=True 查询信息：stone_gain 必须为 -1，stone_need=88，stone_max=101
        w_info = _hdr(); w_info.bool(True); w_info.i32(4011)
        f_info = codec.parse_frame(huodong_data.build_s2c_cornucopia_gain(w_info.getvalue()))
        self.assertEqual(f_info.opcode, 4195)
        d_info = _decode_s2c(f_info.payload)
        self.assertEqual(d_info['result'], 0)
        self.assertEqual(d_info['activity_entry'], 4011)
        self.assertEqual(d_info['stone'], 1000)
        self.assertEqual(d_info['stone_gain'], -1)
        self.assertEqual(d_info['stone_need'], 88)
        self.assertEqual(d_info['stone_max'], 101)
        self.assertEqual(d_info['parm1'], 0)

        # 2. bgetinfo=False 首次摇奖：扣 88 返 97~101，下一档 stone_need=388, stone_max=446
        w_gain = _hdr(); w_gain.bool(False); w_gain.i32(4011)
        f_gain = codec.parse_frame(huodong_data.build_s2c_cornucopia_gain(w_gain.getvalue()))
        d_gain = _decode_s2c(f_gain.payload)
        self.assertEqual(d_gain['result'], 0)
        self.assertGreaterEqual(d_gain['stone_gain'], 97)
        self.assertLessEqual(d_gain['stone_gain'], 101)
        self.assertEqual(d_gain['stone'], 1000 - 88 + d_gain['stone_gain'])
        self.assertEqual(d_gain['stone_need'], 388)
        self.assertEqual(d_gain['stone_max'], 446)
        self.assertEqual(d_gain['parm1'], 1)
        self.assertEqual(d_gain['msgs'][0]['stone'], d_gain['stone_gain'])

        # 3. 符石不足：返回 result=1 且 stone_gain=-1，不扣符石
        battle_data.PROGRESS_STATE['stone'] = 10
        f_poor = codec.parse_frame(huodong_data.build_s2c_cornucopia_gain(w_gain.getvalue()))
        d_poor = _decode_s2c(f_poor.payload)
        self.assertEqual(d_poor['result'], 1)
        self.assertEqual(d_poor['stone_gain'], -1)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10)

        # 4. 抽完最后一档 (step=9) 后：stone_need=0, stone_max=0, parm1=0，再查询/摇奖不会越界
        battle_data.PROGRESS_STATE['stone'] = 100000
        battle_data.PROGRESS_STATE['txCornucopiaStep']['4011'] = 9
        f_last = codec.parse_frame(huodong_data.build_s2c_cornucopia_gain(w_gain.getvalue()))
        d_last = _decode_s2c(f_last.payload)
        self.assertEqual(d_last['result'], 0)
        self.assertGreaterEqual(d_last['stone_gain'], 42777)
        self.assertEqual(d_last['stone_need'], 0)
        self.assertEqual(d_last['stone_max'], 0)
        self.assertEqual(d_last['parm1'], 0)

        f_after = codec.parse_frame(huodong_data.build_s2c_cornucopia_gain(w_info.getvalue()))
        d_after = _decode_s2c(f_after.payload)
        self.assertEqual(d_after['stone_gain'], -1)
        self.assertEqual(d_after['stone_need'], 0)
        self.assertEqual(d_after['stone_max'], 0)

    def test_festival_merchant_remaining_purchase_counts(self) -> None:
        battle_data.PROGRESS_STATE['txStoreBought'] = {}
        battle_data.PROGRESS_STATE['stone'] = 10000
        # 未购买时节日商人(6824)商品 950(total=30, day=-1) 必须下发剩余次数 30 和 -1，不能为 0
        c950 = huodong_data._build_commodity(950)
        self.assertIsNotNone(c950)
        assert c950 is not None
        self.assertEqual(c950['flag'], huodong_data.FLAG_CAN_DRAW)
        self.assertEqual(c950['purchaseCount'], 30)
        self.assertEqual(c950['purchaseCountOfDay'], -1)
        self.assertEqual(c950['serverPurCnt'], -1)
        self.assertEqual(c950['serverPurCntOfDay'], -1)

        # 购买 1 次后剩余次数变为 29
        w = _hdr(); w.i32(950); w.i32(1); w.i32(2)
        f = codec.parse_frame(huodong_data.build_s2c_tx_buy_store_item(w.getvalue()))
        self.assertEqual(f.opcode, 1078)
        self.assertEqual(codec.FastBufReader(f.payload).i32(), 0)
        c950_after = huodong_data._build_commodity(950)
        assert c950_after is not None
        self.assertEqual(c950_after['purchaseCount'], 29)
        self.assertEqual(c950_after['flag'], huodong_data.FLAG_CAN_DRAW)

    def test_recharge_day_and_total_parameters(self) -> None:
        import pay_common
        battle_data.PROGRESS_STATE['sevenDayLoginDays'] = 5
        battle_data.PROGRESS_STATE['totalRechargeYuan'] = 0
        battle_data.PROGRESS_STATE['dailyRechargeYuan'] = 0
        battle_data.PROGRESS_STATE['dailyRechargeDate'] = ''
        battle_data.PROGRESS_STATE['rechargeHistory'] = []
        battle_data.PROGRESS_STATE['settledOrders'] = []

        # 充值 30 元档位，检查 dayParameter 与 parameter 均为 30（不再是 sevenDayLoginDays=5）
        pay_common.settle_direct_purchase(
            'ORD|locojoy.immt.d.chs.2|1|1|1',
            'locojoy.immt.d.chs.2',
            progress_state=battle_data.PROGRESS_STATE,
            pay_products=battle_data.PAY_PRODUCTS,
            add_item_fn=battle_data.add_item,
            save_fn=lambda _st: None,
        )
        # 连充商品价格应来自配置表（30元）而非硬编码 6 元
        self.assertEqual(battle_data.PAY_PRODUCTS['locojoy.wechat.charge.continue.sys.1']['price'], 30)

        act_tbl = huodong_data._read_tsv_dict('tencent_activity_config.tsv.bytes')
        d_6830 = huodong_data._make_tx_activity_from_row(act_tbl[6830])
        self.assertEqual(d_6830['dayParameter'], 30)
        self.assertEqual(d_6830['parameter'], 30)
        self.assertEqual(d_6830['subActRewards'][0]['flag'], huodong_data.FLAG_CAN_DRAW)

    def test_sub_activities_and_duplicate_draw_guard(self) -> None:
        # 重复领取同一子项返回 result=1
        battle_data.PROGRESS_STATE['txActClaimed'] = {'6818_0': True}
        w = _hdr(); w.i32(6818); w.i32(0); w.i32(1)
        f_dup = codec.parse_frame(huodong_data.build_s2c_draw_activity_prize(w.getvalue()))
        self.assertEqual(f_dup.opcode, 1136)
        self.assertEqual(codec.FastBufReader(f_dup.payload).i32(), 1)

        # 老虎机物品数量应读取第 3 列 (entry=1 -> 2497 x 30)
        tiger_items = huodong_data._tiger_lottery_items()
        item_2497 = next((it for it in tiger_items if it['entry'] == 2497), None)
        self.assertIsNotNone(item_2497)
        assert item_2497 is not None
        self.assertEqual(item_2497['num'], 30)

        # 新卡牌培养(3721)应读取正确的 schema（第 19 列，非兜底名奖励159）
        act_tbl = huodong_data._read_tsv_dict('tencent_activity_config.tsv.bytes')
        d_3721 = huodong_data._make_tx_activity_from_row(act_tbl[3721])
        self.assertTrue(d_3721['subActRewards'])
        self.assertNotIn('奖励159', d_3721['subActRewards'][0]['name'])

    def test_user_roulette_weighted_cost_and_exhaust(self) -> None:
        battle_data.PROGRESS_STATE['stone'] = 5000
        battle_data.PROGRESS_STATE['gold'] = 10000
        battle_data.PROGRESS_STATE['txUserRoulette'] = {}
        battle_data.PROGRESS_STATE['items'] = {}

        w_draw = _hdr(); w_draw.i32(261223039)  # 6840 嘉年华转盘 (sub_id=6: 第1次100, 第2次220)
        seen_indices = set()
        f1 = codec.parse_frame(huodong_data.build_s2c_get_new_user_roulette(w_draw.getvalue()))
        self.assertEqual(f1.opcode, 4711)
        r1 = codec.FastBufReader(f1.payload)
        self.assertEqual(r1.i32(), 0)
        self.assertEqual(r1.i32(), 261223039)
        stone1 = r1.i32()
        gold1 = r1.i64()
        idx1 = r1.i32()
        self.assertEqual(stone1, 4900)
        self.assertGreaterEqual(idx1, 0)
        self.assertLess(idx1, 12)
        seen_indices.add(idx1)

        f2 = codec.parse_frame(huodong_data.build_s2c_get_new_user_roulette(w_draw.getvalue()))
        r2 = codec.FastBufReader(f2.payload)
        self.assertEqual(r2.i32(), 0)
        r2.i32()
        stone2 = r2.i32()
        r2.i64()
        idx2 = r2.i32()
        self.assertEqual(stone2, 4680)
        self.assertNotIn(idx2, seen_indices)
        self.assertGreaterEqual(gold1, 10000)

        # 符石不足：第3次需要340，设为100应返回 result=1 且不扣费
        battle_data.PROGRESS_STATE['stone'] = 100
        f_poor = codec.parse_frame(huodong_data.build_s2c_get_new_user_roulette(w_draw.getvalue()))
        self.assertEqual(codec.FastBufReader(f_poor.payload).i32(), 1)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 100)

        # 抽完12格后再抽应返回 result=1
        battle_data.PROGRESS_STATE['stone'] = 100000
        battle_data.PROGRESS_STATE['txUserRoulette']['261223039'] = [1] * 12
        f_full = codec.parse_frame(huodong_data.build_s2c_get_new_user_roulette(w_draw.getvalue()))
        self.assertEqual(codec.FastBufReader(f_full.payload).i32(), 1)

        # 4708 状态同步应与已抽数组一致
        f_state = codec.parse_frame(huodong_data.build_s2c_user_roulette_state(w_draw.getvalue()))
        self.assertEqual(f_state.opcode, 4709)
        rs = codec.FastBufReader(f_state.payload)
        self.assertEqual(rs.i32(), 0)
        self.assertEqual(rs.i32(), 261223039)
        rs.i32(); rs.i32()
        for _ in range(12):
            self.assertEqual(rs.i32(), 1)

    def test_score_roulette_and_tiger_limits(self) -> None:
        battle_data.PROGRESS_STATE['stone'] = 2000
        battle_data.PROGRESS_STATE['txScoreRoulette'] = {}
        w_sr = _hdr(); w_sr.i32(6841)

        f_get = codec.parse_frame(huodong_data.build_s2c_tc_act_score_roulette_get(w_sr.getvalue()))
        self.assertEqual(f_get.opcode, 4357)
        boxes0 = huodong_data._score_roulette_boxes(
            huodong_data._read_tsv_dict('tencent_score_roul_rel_config.tsv.bytes').get(18),
            [],
            0,
        )
        self.assertTrue(all(b['reward_state'] == huodong_data.FLAG_NOT_FINISH for b in boxes0))

        # 抽奖扣 399 符石并加 5 分
        f_spin = codec.parse_frame(huodong_data.build_s2c_tc_act_score_roulette(w_sr.getvalue()))
        self.assertEqual(f_spin.opcode, 4359)
        self.assertEqual(codec.FastBufReader(f_spin.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 1601)
        self.assertEqual(battle_data.PROGRESS_STATE['txScoreRoulette']['6841']['score'], 5)

        # 刷新排行榜返回真实积分 5
        f_fresh = codec.parse_frame(huodong_data.build_s2c_fresh_tc_act_score_roulette(w_sr.getvalue()))
        rf = codec.FastBufReader(f_fresh.payload)
        self.assertEqual(rf.i32(), 0)
        self.assertEqual(rf.i16(), 1)
        rf.string()
        self.assertEqual(rf.i32(), 5)

        # 积分不足领30分宝箱 -> result=1；积分达到30 -> result=0；重复领 -> result=1
        w_box = _hdr(); w_box.i32(6841); w_box.i32(30)
        f_no = codec.parse_frame(huodong_data.build_s2c_obtain_tc_act_score_item(w_box.getvalue()))
        self.assertEqual(codec.FastBufReader(f_no.payload).i32(), 1)
        battle_data.PROGRESS_STATE['txScoreRoulette']['6841']['score'] = 30
        f_ok = codec.parse_frame(huodong_data.build_s2c_obtain_tc_act_score_item(w_box.getvalue()))
        self.assertEqual(codec.FastBufReader(f_ok.payload).i32(), 0)
        f_dup = codec.parse_frame(huodong_data.build_s2c_obtain_tc_act_score_item(w_box.getvalue()))
        self.assertEqual(codec.FastBufReader(f_dup.payload).i32(), 1)

        # 老虎机次数耗尽返回 result=1
        battle_data.PROGRESS_STATE['txTigerState'] = {
            '4145': {'change_num': 0, 'get_num': 0, 'ticket_num': 0, 'act_idx': 0, 'lotterys': []}
        }
        wt = _hdr(); wt.i32(4145)
        self.assertEqual(codec.FastBufReader(codec.parse_frame(huodong_data.build_s2c_change_tiger_active_lottery(wt.getvalue())).payload).i32(), 1)
        self.assertEqual(codec.FastBufReader(codec.parse_frame(huodong_data.build_s2c_gain_tiger_lottery(wt.getvalue())).payload).i32(), 1)


if __name__ == '__main__':
    unittest.main()
