"""主城中间区域活动、首充、7日好礼、开服庆典、新服目标、在线好礼与战令单元测试。"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import activity_data
import battle_data
import codec
import fastbuf_auto


def _make_c2s_header() -> codec.FastBufWriter:
    w = codec.FastBufWriter()
    w.i64(10001)
    w.i32(1)
    w.i32(1)
    return w


class TestMainCityActivities(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        battle_data.save_progress = lambda _st: None

    def tearDown(self) -> None:
        battle_data.save_progress = self._orig_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_user_activity_fields_and_getuserinfo_encode(self) -> None:
        fields = activity_data.build_user_activity_fields()
        self.assertGreater(fields['server_start_time'], 0)
        self.assertGreater(fields['createTime'], 0)
        self.assertGreaterEqual(fields['login_gift_daynum'], 1)
        self.assertTrue(fields['war_order_open_mark'])
        self.assertEqual(len(fields['first_charge_state']['chargeState']), 4)
        self.assertGreater(fields['new_server_gift']['dailylogin_boottime'], 0)
        self.assertGreaterEqual(len(fields['items']), 1)

        payload = fastbuf_auto.encode_class('S2C_GetUserInfo', {
            'userInfo': {
                'name': 'mt2crack1',
                'level': 10,
                **fields,
            }
        })
        self.assertGreater(len(payload), 0)

    def test_activity_data_classes_and_draw_prize(self) -> None:
        # actClassType=0 常驻活动
        f0 = codec.parse_frame(activity_data.build_s2c_get_activity_data(0))
        self.assertEqual(f0.opcode, 1088)
        r0 = codec.FastBufReader(f0.payload)
        self.assertEqual(r0.i32(), 0)  # result
        self.assertEqual(r0.i32(), 0)  # actClassType
        cnt0 = r0.i16()
        self.assertGreaterEqual(cnt0, 3)

        # actClassType=5 主城入口活动（首充/新服目标/超值返利）
        f5 = codec.parse_frame(activity_data.build_s2c_get_activity_data(5))
        self.assertEqual(f5.opcode, 1088)
        r5 = codec.FastBufReader(f5.payload)
        self.assertEqual(r5.i32(), 0)
        self.assertEqual(r5.i32(), 5)
        self.assertEqual(r5.i16(), 3)

        # actClassType=4 保持 VIP 特权礼包兼容
        f4 = codec.parse_frame(activity_data.build_s2c_get_activity_data(4))
        self.assertEqual(f4.opcode, 1088)
        r4 = codec.FastBufReader(f4.payload)
        self.assertEqual(r4.i32(), 0)
        self.assertEqual(r4.i32(), 4)
        self.assertEqual(r4.i16(), 1)

        # 领取累计登录第 1 天奖励
        w = _make_c2s_header()
        w.i32(4115)
        w.i32(0)
        w.i32(1)
        f_draw = codec.parse_frame(activity_data.build_s2c_draw_activity_prize(w.getvalue()))
        self.assertEqual(f_draw.opcode, 1136)
        self.assertTrue(battle_data.PROGRESS_STATE.get('txActClaimed', {}).get('4115_0'))

    def test_first_charge_state_and_claim(self) -> None:
        battle_data.PROGRESS_STATE['totalRechargeYuan'] = 30
        battle_data.PROGRESS_STATE['firstChargeClaimed'] = {}
        f_state = codec.parse_frame(activity_data.build_s2c_get_new_first_charge_state())
        self.assertEqual(f_state.opcode, 4759)
        r = codec.FastBufReader(f_state.payload)
        self.assertEqual(r.i32(), 0)  # result
        cnt = r.i16()
        self.assertEqual(cnt, 4)
        flags = [r.i32() for _ in range(cnt)]
        self.assertEqual(flags[0], activity_data.FLAG_CAN_DRAW)
        self.assertEqual(flags[1], activity_data.FLAG_CAN_DRAW)
        self.assertEqual(flags[2], activity_data.FLAG_NOT_FINISH)

        w = _make_c2s_header()
        w.i32(2104221470)
        w.i32(0)
        w.i32(0)
        f_claim = codec.parse_frame(activity_data.build_s2c_get_new_first_charge_rewards(w.getvalue()))
        self.assertEqual(f_claim.opcode, 4761)
        self.assertTrue(battle_data.PROGRESS_STATE['firstChargeClaimed'].get('0_0'))

    def test_seven_day_login_gift(self) -> None:
        battle_data.PROGRESS_STATE['sevenDayLoginDays'] = 2
        battle_data.PROGRESS_STATE['sevenDayLoginMark'] = 0

        f_info = codec.parse_frame(activity_data.build_s2c_req_7day_login_gift_info())
        self.assertEqual(f_info.opcode, 4889)
        r = codec.FastBufReader(f_info.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.u8(), 2)
        self.assertEqual(r.i32(), 0)

        w = _make_c2s_header()
        w.i32(0)
        f_claim = codec.parse_frame(activity_data.build_s2c_req_7day_login_gift(w.getvalue()))
        self.assertEqual(f_claim.opcode, 4897)
        r2 = codec.FastBufReader(f_claim.payload)
        self.assertEqual(r2.i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['sevenDayLoginMark'], 1)

        # 重复领取应返回失败 result=1
        f_dup = codec.parse_frame(activity_data.build_s2c_req_7day_login_gift(w.getvalue()))
        r3 = codec.FastBufReader(f_dup.payload)
        self.assertEqual(r3.i32(), 1)

    def test_new_server_target_online_and_war_order(self) -> None:
        # 开服庆典
        f_ns = codec.parse_frame(activity_data.build_s2c_get_new_server_gift_info())
        self.assertEqual(f_ns.opcode, 4869)

        # 新服目标
        f_nt = codec.parse_frame(activity_data.build_s2c_get_new_target_activity_data())
        self.assertEqual(f_nt.opcode, 4723)
        r_nt = codec.FastBufReader(f_nt.payload)
        self.assertEqual(r_nt.i32(), 0)
        self.assertGreater(r_nt.i16(), 0)

        # 在线好礼
        f_ol = codec.parse_frame(activity_data.build_s2c_get_online_gift_state())
        self.assertEqual(f_ol.opcode, 4745)
        w_ol = _make_c2s_header()
        w_ol.i32(0)
        f_ol_claim = codec.parse_frame(activity_data.build_s2c_get_online_gift_rewards(w_ol.getvalue()))
        self.assertEqual(f_ol_claim.opcode, 4753)

        # 战令
        f_wo_state = codec.parse_frame(activity_data.build_s2c_war_order_state())
        self.assertEqual(f_wo_state.opcode, 4677)
        f_wo_cfg = codec.parse_frame(activity_data.build_s2c_req_war_order_configs())
        self.assertEqual(f_wo_cfg.opcode, 4913)
        r_wo_cfg = codec.FastBufReader(f_wo_cfg.payload)
        self.assertEqual(r_wo_cfg.i32(), 0)
        self.assertGreater(r_wo_cfg.i16(), 0)

        w_wo = _make_c2s_header()
        w_wo.i32(1)
        w_wo.i32(0)
        f_wo_one = codec.parse_frame(activity_data.build_s2c_get_one_war_order_reward(w_wo.getvalue()))
        self.assertEqual(f_wo_one.opcode, 4705)

        # 乐动活动 & 红点
        self.assertEqual(codec.parse_frame(activity_data.build_s2c_locojoy_activity_info()).opcode, 4887)
        self.assertEqual(codec.parse_frame(activity_data.build_s2c_get_new_reward_flag()).opcode, 1138)

    def test_new_server_celebration_gift_pack_purchase_grants_shards_and_updates_mark(self) -> None:
        """开服庆典购买每日礼包(type=4,day=0,index=2)应扣符石、发碎片入库、置位newServerGiftBagMark并设置need_add_drop_item=True。"""
        battle_data.PROGRESS_STATE['stone'] = 5000
        battle_data.PROGRESS_STATE['items'] = {'2651': 3}
        battle_data.PROGRESS_STATE['newServerGiftBagMark'] = 0
        battle_data.PROGRESS_STATE['newServerGrowupMark'] = 0

        w = _make_c2s_header()
        w.i32(4).i32(0).i32(2)  # type=4 CelebrationReward, day=0, index=2 -> 1200符石: 4|2651|14#4|3056|6
        f = codec.parse_frame(activity_data.build_s2c_get_new_daily_reward(w.getvalue()))
        self.assertEqual(f.opcode, 4871)

        r = codec.FastBufReader(f.payload)
        self.assertEqual(r.i32(), 0)  # result
        self.assertEqual(r.i32(), 4)  # type
        self.assertEqual(r.i32(), 0)  # day
        self.assertEqual(r.i32(), 2)  # index
        self.assertEqual(r.i64(), 1 << 2)  # value = newServerGiftBagMark

        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 3800)
        self.assertEqual(battle_data.PROGRESS_STATE['newServerGiftBagMark'], 1 << 2)
        self.assertEqual(battle_data.PROGRESS_STATE['newServerGrowupMark'], 0)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['2651'], 17)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['3056'], 6)

        # 验证 BattleReward 中 need_add_drop_item=True 且 items.num 为最新总量
        from tests.test_use_item import _decode_s2c_use_item
        # 直接按 BattleReward 结构顺序解析
        _gold = r.i64(); _exp = r.u32(); _courage = r.u32()
        for _ in range(4):
            self.assertEqual(r.i16(), 0)
        for _ in range(10):
            r.u32()
        need_add = r.bool()
        _stone = r.u32(); _badge = r.u32()
        self.assertEqual(r.i16(), 0); self.assertEqual(r.i16(), 0)
        _phy = r.u32()
        self.assertEqual(r.i16(), 0); self.assertEqual(r.i16(), 0)
        _eq = r.u32()
        self.assertEqual(r.i16(), 0)
        icnt = r.i16()
        items = [{'entry': r.i32(), 'num': r.i32(), 'diff': r.i32()} for _ in range(icnt)]
        self.assertTrue(need_add)
        self.assertEqual(items, [
            {'entry': 2651, 'num': 17, 'diff': 14},
            {'entry': 3056, 'num': 6, 'diff': 6},
        ])

        # 重复购买应失败且不重复扣费/发奖
        f_dup = codec.parse_frame(activity_data.build_s2c_get_new_daily_reward(w.getvalue()))
        self.assertEqual(codec.FastBufReader(f_dup.payload).i32(), 1)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['2651'], 17)

    def test_first_charge_new_target_and_seven_day_item_totals(self) -> None:
        """首充第1天应发放整卡与道具，新服目标应区分Gold(2)与Stone(3)，7日好礼应置need_add_drop_item=True。"""
        battle_data.PROGRESS_STATE['cards'] = {}
        battle_data.PROGRESS_STATE['items'] = {'2422': 5, '702': 2}
        battle_data.PROGRESS_STATE['gold'] = 1000
        battle_data.PROGRESS_STATE['stone'] = 500
        battle_data.PROGRESS_STATE['firstChargeClaimed'] = {}

        # 首充档位0第1天: 0|276|1 (Card 276) + 4|2422|1 (Item 2422)
        w_fc = _make_c2s_header()
        w_fc.i32(2104221470).i32(0).i32(0)
        f_fc = codec.parse_frame(activity_data.build_s2c_get_new_first_charge_rewards(w_fc.getvalue()))
        self.assertEqual(f_fc.opcode, 4761)
        owned_entries = {c['entry'] for c in battle_data.PROGRESS_STATE['cards'].values()}
        self.assertIn(276, owned_entries)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['2422'], 6)

        # 新服目标 quest 0: 4|702|5 (Item 702)，quest 6: 2|-1|175000 (Gold) + 5|-1|250 (Exp)
        battle_data.PROGRESS_STATE['exp'] = 0
        w_nt = _make_c2s_header()
        w_nt.i32(0)
        f_nt = codec.parse_frame(activity_data.build_s2c_get_new_target_rewards(w_nt.getvalue()))
        self.assertEqual(f_nt.opcode, 4725)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['702'], 7)

        w_nt6 = _make_c2s_header()
        w_nt6.i32(6)
        f_nt6 = codec.parse_frame(activity_data.build_s2c_get_new_target_rewards(w_nt6.getvalue()))
        self.assertEqual(f_nt6.opcode, 4725)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 1000 + 175000)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 500)
        self.assertEqual(battle_data.PROGRESS_STATE['exp'], 250)

        # 7日好礼第1天: 4|3223|1, need_add_drop_item 应为 True
        battle_data.PROGRESS_STATE['sevenDayLoginDays'] = 1
        battle_data.PROGRESS_STATE['sevenDayLoginMark'] = 0
        w_7d = _make_c2s_header()
        w_7d.i32(0)
        f_7d = codec.parse_frame(activity_data.build_s2c_req_7day_login_gift(w_7d.getvalue()))
        r7 = codec.FastBufReader(f_7d.payload)
        self.assertEqual(r7.i32(), 0)
        r7.u8(); r7.i32()
        r7.i64(); r7.u32(); r7.u32()
        for _ in range(4):
            r7.i16()
        for _ in range(10):
            r7.u32()
        self.assertTrue(r7.bool())

    def test_war_order_full_configs_rewards_and_claim_all(self) -> None:
        """战令 4913/4677/4679 必须返回非空 extras_reward_configs/conversions_configs/extraRewards，且 4704/4706 正常领奖。"""
        battle_data.PROGRESS_STATE['warOrderScore'] = 10500
        battle_data.PROGRESS_STATE['warOrderStoneState'] = 1
        battle_data.PROGRESS_STATE['warOrderPayState'] = 1
        battle_data.PROGRESS_STATE['warOrderClaimed'] = {}
        battle_data.PROGRESS_STATE['warOrderBuyLevelCounts'] = {'first': 0, 'second': 0, 'third': 0}

        # 4913 S2C_ReqWarOrderConfigs
        f_cfg = codec.parse_frame(activity_data.build_s2c_req_war_order_configs())
        self.assertEqual(f_cfg.opcode, 4913)
        rc = codec.FastBufReader(f_cfg.payload)
        self.assertEqual(rc.i32(), 0)
        normal_cnt = rc.i16()
        self.assertEqual(normal_cnt, 100)
        for _ in range(normal_cnt * 13):
            rc.i32()
        extra_cnt = rc.i16()
        self.assertGreater(extra_cnt, 0)
        for _ in range(extra_cnt * 7):
            rc.i32()
        conv_cnt = rc.i16()
        self.assertGreater(conv_cnt, 0)

        # 4677 S2C_WarOrderState
        f_state = codec.parse_frame(activity_data.build_s2c_war_order_state())
        self.assertEqual(f_state.opcode, 4677)
        rs = codec.FastBufReader(f_state.payload)
        self.assertEqual(rs.i32(), 0)   # result
        self.assertEqual(rs.i32(), 0)   # number
        _start = rs.i32()
        dur = rs.i32()
        self.assertEqual(dur, 43200)    # 30 days in minutes
        self.assertEqual(rs.i32(), 10500)  # totalScore
        self.assertEqual(rs.i32(), 1)   # stoneState
        self.assertEqual(rs.i32(), 1)   # payState
        self.assertEqual(rs.i32(), 10)  # firstTimes remaining
        self.assertEqual(rs.i32(), 6)   # secondTimes remaining
        self.assertEqual(rs.i32(), 6)   # thirdTimes remaining

        # 4679 S2C_GetWarOrderRewards
        f_rew = codec.parse_frame(activity_data.build_s2c_get_war_order_rewards())
        self.assertEqual(f_rew.opcode, 4679)
        rr = codec.FastBufReader(f_rew.payload)
        self.assertEqual(rr.i32(), 0)
        self.assertEqual(rr.i32(), 1)
        self.assertEqual(rr.i32(), 1)
        self.assertEqual(rr.i32(), 0)
        stone_cnt = rr.i16()
        self.assertEqual(stone_cnt, 100)
        for _ in range(stone_cnt * 3):
            rr.i32()
        pay_cnt = rr.i16()
        self.assertEqual(pay_cnt, 100)
        for _ in range(pay_cnt * 3):
            rr.i32()
        extra_rew_cnt = rr.i16()
        self.assertEqual(extra_rew_cnt, extra_cnt)
        for _ in range(extra_rew_cnt * 3):
            rr.i32()
        self.assertEqual(rr.i32(), 10500)

        # 4704 领取 105 级额外奖励 (rewardType=2)
        w_ex = _make_c2s_header()
        w_ex.i32(105).i32(2)
        f_ex = codec.parse_frame(activity_data.build_s2c_get_one_war_order_reward(w_ex.getvalue()))
        self.assertEqual(f_ex.opcode, 4705)
        self.assertEqual(codec.FastBufReader(f_ex.payload).i32(), 0)
        self.assertTrue(battle_data.PROGRESS_STATE['warOrderClaimed'].get('2_105'))

        # 4706 一键领取
        f_all = codec.parse_frame(activity_data.build_s2c_get_all_war_order_rewards())
        self.assertEqual(f_all.opcode, 4707)
        self.assertEqual(codec.FastBufReader(f_all.payload).i32(), 0)
        self.assertTrue(battle_data.PROGRESS_STATE['warOrderClaimed'].get('0_1'))
        self.assertTrue(battle_data.PROGRESS_STATE['warOrderClaimed'].get('1_1'))
        self.assertTrue(battle_data.PROGRESS_STATE['warOrderClaimed'].get('0_100'))
        self.assertTrue(battle_data.PROGRESS_STATE['warOrderClaimed'].get('1_100'))


if __name__ == '__main__':
    unittest.main()
