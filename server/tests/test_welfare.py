"""Unit tests for welfare (FundationPanel) handlers in server/welfare_data.py."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import battle_data
import codec
import fastbuf_auto
import welfare_data


def _session_bytes() -> bytes:
    w = codec.FastBufWriter()
    w.i64(10001).i32(1).i32(1)
    return w.getvalue()


class WelfareTests(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        battle_data.save_progress = lambda _st: None
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update({
            'level': 25,
            'exp': 0,
            'gold': 100000,
            'stone': 1000,
            'phyForce': 60,
            'vipExp': 0,
            'normalProgress': 5,
            'eliteProgress': 2,
            'items': {},
            'cards': [],
        })

    def tearDown(self):
        battle_data.save_progress = self._orig_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_fund_state_claim_buy_and_onekey(self):
        raw = welfare_data.build_s2c_get_fund_state()
        f = codec.parse_frame(raw)
        self.assertEqual(f.opcode, 4727)

        # Claim level fund base reward index 0 (10级可领: 280符石)
        w = codec.FastBufWriter()
        w.bytes_raw(_session_bytes()) if hasattr(w, 'bytes_raw') else None
        req = _session_bytes() + codec.FastBufWriter().i32(0).i32(0).getvalue()
        resp = codec.parse_frame(welfare_data.build_s2c_get_fund_rewards(req))
        self.assertEqual(resp.opcode, 4729)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 1280)

        # Duplicate claim should fail (result != 0) and not grant stone again
        resp2 = codec.parse_frame(welfare_data.build_s2c_get_fund_rewards(req))
        r2 = codec.FastBufReader(resp2.payload)
        self.assertNotEqual(r2.i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 1280)

        # Buy level fund luxury tier
        buy_req = _session_bytes() + codec.FastBufWriter().i32(0).getvalue()
        buy_resp = codec.parse_frame(welfare_data.build_s2c_get_fund_buy_rewards(buy_req))
        self.assertEqual(buy_resp.opcode, 4865)

        # One-key claim remaining available base (20/25级: 280*2) + luxury (10/20/25级: 1280*3)
        ok_req = _session_bytes() + codec.FastBufWriter().i32(0).getvalue()
        ok_resp = codec.parse_frame(welfare_data.build_s2c_get_one_key_fund_rewards(ok_req))
        self.assertEqual(ok_resp.opcode, 4937)
        self.assertGreater(battle_data.PROGRESS_STATE['stone'], 1280)

    def test_monthly_registration_and_duplicate_guard(self):
        cnt, flag = welfare_data.get_registration_info()
        self.assertEqual((cnt, flag), (0, 0))

        resp = codec.parse_frame(welfare_data.build_s2c_registration())
        self.assertEqual(resp.opcode, 386)
        r = codec.FastBufReader(resp.payload)
        self.assertEqual(r.i32(), 0)  # result
        self.assertEqual(r.i32(), 1)  # registrationDays

        cnt2, flag2 = welfare_data.get_registration_info()
        self.assertEqual((cnt2, flag2), (1, 1))

        # Second sign-in today rejected
        resp2 = codec.parse_frame(welfare_data.build_s2c_registration())
        r2 = codec.FastBufReader(resp2.payload)
        self.assertNotEqual(r2.i32(), 0)

    def test_login_fund_info_and_claim(self):
        import datetime
        # 模拟旧存档 cur_reward 为空列表 [] 的情况
        battle_data.PROGRESS_STATE['welfare'] = {
            'loginFund': {
                'login_mark': 1,
                'cur_reward': [],
                'cur_buy_one': True,
                'cur_buy_two': False,
            }
        }
        info = codec.parse_frame(welfare_data.build_s2c_req_user_login_fund_info())
        self.assertEqual(info.opcode, 4933)
        r_info = codec.FastBufReader(info.payload)
        self.assertEqual(r_info.i32(), 0)  # result
        login_mark = r_info.i32()
        self.assertGreaterEqual(login_mark, datetime.date.today().day)
        cnt = r_info.i16()
        self.assertEqual(cnt, 3)  # 必须固定返回 3 档 bitmask，避免 SignInFundsTips 越界
        masks = [r_info.i32() for _ in range(cnt)]
        self.assertEqual(masks, [0, 0, 0])

        req = _session_bytes() + codec.FastBufWriter().i32(1).getvalue()
        resp = codec.parse_frame(welfare_data.build_s2c_req_user_login_fund_reward(req))
        self.assertEqual(resp.opcode, 4935)
        lf = battle_data.PROGRESS_STATE['welfare']['loginFund']
        self.assertEqual(lf['reward_masks'], [1, 1, 0])

        # 重复领取第 1 天应返回失败
        resp_dup = codec.parse_frame(welfare_data.build_s2c_req_user_login_fund_reward(req))
        self.assertNotEqual(codec.FastBufReader(resp_dup.payload).i32(), 0)

        # 旧存档 cur_reward=[1] 应自动迁移为 bitmask [1, 1, 0]
        battle_data.PROGRESS_STATE['welfare'] = {
            'loginFund': {
                'login_mark': 1,
                'cur_reward': [1],
                'cur_buy_one': True,
                'cur_buy_two': False,
            }
        }
        welfare_data.build_s2c_req_user_login_fund_info()
        self.assertEqual(
            battle_data.PROGRESS_STATE['welfare']['loginFund']['reward_masks'],
            [1, 1, 0],
        )

    def test_month_card_and_daily_reward(self):
        info = codec.parse_frame(welfare_data.build_s2c_req_month_card_data())
        self.assertEqual(info.opcode, 1072)

        req = _session_bytes() + codec.FastBufWriter().i32(0).getvalue()
        resp = codec.parse_frame(welfare_data.build_s2c_req_month_card_daily_reward(req))
        self.assertEqual(resp.opcode, 4867)
        r = codec.FastBufReader(resp.payload)
        self.assertEqual(r.i32(), 0)
        self.assertGreater(battle_data.PROGRESS_STATE['stone'], 1000)

        # Second claim today should fail
        resp2 = codec.parse_frame(welfare_data.build_s2c_req_month_card_daily_reward(req))
        self.assertNotEqual(codec.FastBufReader(resp2.payload).i32(), 0)

    def test_daily_gift_and_limit(self):
        info = codec.parse_frame(welfare_data.build_s2c_user_daily_gift_info())
        self.assertEqual(info.opcode, 4883)

        req = _session_bytes() + codec.FastBufWriter().i32(0).i32(1).getvalue()
        resp = codec.parse_frame(welfare_data.build_s2c_req_user_daily_gift(req))
        self.assertEqual(resp.opcode, 4881)
        self.assertEqual(codec.FastBufReader(resp.payload).i32(), 0)
        self.assertGreater(battle_data.PROGRESS_STATE['stone'], 1000)

        # Exceed max_sell_count=1 -> returns result=5 (client must NOT receive empty reward result=0)
        resp2 = codec.parse_frame(welfare_data.build_s2c_req_user_daily_gift(req))
        self.assertEqual(codec.FastBufReader(resp2.payload).i32(), 5)

        # Verify 4883 buy_flags bitmask for multi-buy gifts (entry=5, max_sell_count=3)
        wf = battle_data.PROGRESS_STATE.setdefault('welfare', {})
        wf.setdefault('dailyGifts', {})['5'] = 3
        wf.setdefault('dailyGiftsPendingClaim', {})['5'] = 0
        info3 = codec.parse_frame(welfare_data.build_s2c_user_daily_gift_info())
        ri = codec.FastBufReader(info3.payload)
        self.assertEqual(ri.i32(), 0)
        _start_time = ri.i64()
        cnt_items = ri.i16()
        found_flags = {}
        for _ in range(cnt_items):
            gid = ri.i32(); _cyc = ri.i32(); bcnt = ri.i32(); bflags = ri.i64()
            found_flags[gid] = (bcnt, bflags)
        self.assertEqual(found_flags[5], (0, 7))  # 0b111: 3次全部已领，避免客户端登录自动补发 4880

    def test_daily_gift_battle_reward_has_need_add_drop_item_and_total_num(self):
        """每日礼包(4880->4881)发放道具时，BattleReward.need_add_drop_item 必须为 True 且 Item.num 为背包最新总量。"""
        battle_data.PROGRESS_STATE['items'] = {'1325': 5}
        req = _session_bytes() + codec.FastBufWriter().i32(1).i32(1).getvalue()  # entry=1: 4|1325|2#3|-1|100
        resp = codec.parse_frame(welfare_data.build_s2c_req_user_daily_gift(req))
        self.assertEqual(resp.opcode, 4881)
        r = codec.FastBufReader(resp.payload)
        self.assertEqual(r.i32(), 0)  # result
        self.assertEqual(r.i32(), 1)  # gift_entry
        self.assertEqual(r.i32(), 0)  # gift_count (剩余可购次数=0)
        # BattleReward
        _gold = r.i64(); _exp = r.u32(); _courage = r.u32()
        for _ in range(4):
            self.assertEqual(r.i16(), 0)
        for _ in range(10):
            r.u32()
        need_add = r.bool()
        stone = r.u32()
        _badge = r.u32()
        self.assertEqual(r.i16(), 0); self.assertEqual(r.i16(), 0)
        _phy = r.u32()
        self.assertEqual(r.i16(), 0); self.assertEqual(r.i16(), 0)
        _eq = r.u32()
        self.assertEqual(r.i16(), 0)
        icnt = r.i16()
        items = [{'entry': r.i32(), 'num': r.i32(), 'diff': r.i32()} for _ in range(icnt)]
        self.assertTrue(need_add)
        self.assertEqual(stone, 100)
        self.assertEqual(items, [{'entry': 1325, 'num': 7, 'diff': 2}])
        self.assertEqual(battle_data.PROGRESS_STATE['items']['1325'], 7)

    def test_customizing_hero_rebate_and_lottery_gifts(self):
        self.assertEqual(codec.parse_frame(welfare_data.build_s2c_req_customizing_gift_info()).opcode, 4947)
        sel_req = _session_bytes() + codec.FastBufWriter().i32(0).i16(1).i32(0).getvalue()
        self.assertEqual(codec.parse_frame(welfare_data.build_s2c_req_customizing_select(sel_req)).opcode, 4949)
        rew_req = _session_bytes() + codec.FastBufWriter().i32(0).i16(1).i32(0).getvalue()
        rew_resp = codec.parse_frame(welfare_data.build_s2c_req_customizing_reward(rew_req))
        self.assertEqual(rew_resp.opcode, 4951)
        self.assertEqual(codec.FastBufReader(rew_resp.payload).i32(), 0)

        self.assertEqual(codec.parse_frame(welfare_data.build_s2c_req_hero_star_info()).opcode, 4953)
        star_req = _session_bytes() + codec.FastBufWriter().i32(0).i32(0).getvalue()
        star_resp = codec.parse_frame(welfare_data.build_s2c_req_hero_star_reward(star_req))
        self.assertEqual(star_resp.opcode, 4961)
        self.assertEqual(codec.FastBufReader(star_resp.payload).i32(), 0)

        self.assertEqual(codec.parse_frame(welfare_data.build_s2c_req_hero_qual_info()).opcode, 4963)
        qual_req = _session_bytes() + codec.FastBufWriter().i32(0).i32(0).getvalue()
        qual_resp = codec.parse_frame(welfare_data.build_s2c_req_hero_qual_reward(qual_req))
        self.assertEqual(qual_resp.opcode, 4965)
        self.assertEqual(codec.FastBufReader(qual_resp.payload).i32(), 0)

        self.assertEqual(codec.parse_frame(welfare_data.build_s2c_req_user_charge_heap()).opcode, 4931)
        self.assertEqual(codec.parse_frame(welfare_data.build_s2c_req_lottery_gift_info()).opcode, 5120)
        lot_req = _session_bytes() + codec.FastBufWriter().i32(0).i32(0).getvalue()
        lot_resp = codec.parse_frame(welfare_data.build_s2c_req_lottery_gift_reward(lot_req))
        self.assertEqual(lot_resp.opcode, 5122)
        self.assertEqual(codec.FastBufReader(lot_resp.payload).i32(), 0)

    def test_sign_reward_zero_based_month_and_locojoy_welfare_items(self):
        # 12月应加载 sign_reward_11_config.tsv.bytes（31天），而非 fallback 到 30 天的默认表
        dec_rows = welfare_data._load_sign_rewards(12)
        self.assertEqual(len(dec_rows), 31)
        jan_rows = welfare_data._load_sign_rewards(1)
        self.assertEqual(len(jan_rows), 31)

        # 签到基金非法天数 day=0 应返回失败
        bad_req = _session_bytes() + codec.FastBufWriter().i32(0).getvalue()
        bad_resp = codec.parse_frame(welfare_data.build_s2c_req_user_login_fund_reward(bad_req))
        self.assertNotEqual(codec.FastBufReader(bad_resp.payload).i32(), 0)

        # 全服福利表仅包含2个奖励槽位，不误读 level_limit/vip_limit 列
        for ftype, wrows in welfare_data.FUND_WELFARE.items():
            for row in wrows:
                self.assertLessEqual(len(row['rewards']), 2, f'ftype={ftype}')

        # 乐动活动应包含福利页签所需的 0/5/6/7/8/9 条目及合法 sub_entry
        import activity_data
        items = activity_data._build_locojoy_activity_items()
        by_entry = {it['entry']: it for it in items}
        self.assertEqual(set(by_entry.keys()), {0, 5, 6, 7, 8, 9})
        self.assertEqual(by_entry[0]['sub_entry'], '-1')
        self.assertEqual(by_entry[5]['sub_entry'], '0')
        self.assertEqual(by_entry[6]['sub_entry'], '8|16')
        self.assertEqual(by_entry[7]['sub_entry'], '0|3')
        self.assertEqual(by_entry[8]['sub_entry'], '0|5')
        self.assertEqual(by_entry[9]['sub_entry'], '0|5')

    def test_login_fund_pay_linkage_and_continue_claim_to_finished(self):
        """签到基金购买 locojoy.wechat.fund.sign.in.2(1061) 后，必须联动解锁 cur_buy_two=True 并发放 1980 符石，再点继续领取(4934) 3 档 bit 全置 1。"""
        battle_data.PROGRESS_STATE['welfare'] = {
            'loginFund': {
                'login_mark': 9,
                'reward_masks': [1, 1, 0],
                'cur_reward': [1, 1, 0],
                'cur_buy_one': True,
                'cur_buy_two': False,
            }
        }
        # 模拟真机 1061 购买 locojoy.wechat.fund.sign.in.2
        w = codec.FastBufWriter()
        w.i64(10001).i32(1).i32(1).string('').string('locojoy.wechat.fund.sign.in.2|1796831533052')
        tx_resp = codec.parse_frame(battle_data.build_s2c_query_tx_balance(w.getvalue()))
        self.assertEqual(tx_resp.opcode, 1062)
        r_tx = codec.FastBufReader(tx_resp.payload)
        self.assertEqual(r_tx.i32(), 0)
        self.assertEqual(r_tx.i32(), 1000 + 1980)  # balance 精确加 1980 符石，不走首充双倍

        # 刷新 4932->4933 应返回 cur_buy_two=True
        info = codec.parse_frame(welfare_data.build_s2c_req_user_login_fund_info())
        r_info = codec.FastBufReader(info.payload)
        self.assertEqual(r_info.i32(), 0)
        _mark = r_info.i32()
        cnt = r_info.i16()
        masks = [r_info.i32() for _ in range(cnt)]
        self.assertEqual(masks, [1, 1, 0])
        self.assertTrue(r_info.bool())  # cur_buy_one
        self.assertTrue(r_info.bool())  # cur_buy_two

        # 再点第 1 天继续领取(4934->4935) 应补领第 3 档，masks 变为 [1, 1, 1]
        req = _session_bytes() + codec.FastBufWriter().i32(1).getvalue()
        rew = codec.parse_frame(welfare_data.build_s2c_req_user_login_fund_reward(req))
        self.assertEqual(rew.opcode, 4935)
        self.assertEqual(codec.FastBufReader(rew.payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['welfare']['loginFund']['reward_masks'], [1, 1, 1])

        # 全部领完后再次领取第 1 天应拦截
        dup = codec.parse_frame(welfare_data.build_s2c_req_user_login_fund_reward(req))
        self.assertNotEqual(codec.FastBufReader(dup.payload).i32(), 0)

    def test_monthly_sign_in_returns_total_stone_and_gold(self):
        """每月签到 S2C_Registration(386) 返回的 gold/stone 必须是更新后最新总量（ActorData.set_Gold/set_Stone）。"""
        resp = codec.parse_frame(welfare_data.build_s2c_registration())
        self.assertEqual(resp.opcode, 386)
        r = codec.FastBufReader(resp.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i32(), 1)
        gold = r.i64()
        stone = r.i32()
        self.assertEqual(gold, battle_data.PROGRESS_STATE['gold'])
        self.assertEqual(stone, battle_data.PROGRESS_STATE['stone'])
        self.assertGreaterEqual(gold, 100000)
        self.assertGreaterEqual(stone, 1000)

    def test_dark_fund_progress_and_fund_buy_rewards(self):
        """黑暗基金/黑暗精英基金应按 normalProgress/eliteProgress 判定，且购买基金(4864)应发放立即奖励。"""
        battle_data.PROGRESS_STATE['normalProgress'] = 170
        battle_data.PROGRESS_STATE['eliteProgress'] = 100
        self.assertEqual(welfare_data._fund_progress_value(3), 170)
        self.assertEqual(welfare_data._fund_progress_value(4), 100)
        is_open, _, _, base_arr, _, _ = welfare_data._compute_fund_arrays(3)
        self.assertEqual(is_open, 1)
        self.assertEqual(base_arr[0], welfare_data.FUND_STATE_AVAILABLE)

        # 4864 购买等级基金应发放 980 符石并解锁 isBuy=1
        before_stone = battle_data.PROGRESS_STATE['stone']
        buy_req = _session_bytes() + codec.FastBufWriter().i32(0).getvalue()
        buy_resp = codec.parse_frame(welfare_data.build_s2c_get_fund_buy_rewards(buy_req))
        self.assertEqual(buy_resp.opcode, 4865)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], before_stone + 980)

    def test_pay_linkage_for_customizing_hero_daily_month_and_lottery(self):
        """验证 1061 支付回调对私人定制、英雄星级/品质礼包、月卡续费、每日礼包、超级召唤礼包的完整联动与 bitmask 语义。"""
        # 1) 私人定制付费档 entry=1 (locojoy.wechat.customized.6) 未买直接领奖应拦截
        rew_req = _session_bytes() + codec.FastBufWriter().i32(1).i16(1).i32(0).getvalue()
        self.assertNotEqual(codec.FastBufReader(codec.parse_frame(welfare_data.build_s2c_req_customizing_reward(rew_req)).payload).i32(), 0)

        # 走 1061 购买后 buy_number bit0=1，再发 4950 领奖成功且 buy_reward bit0=1
        tx1 = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string('locojoy.wechat.customized.6|1001').getvalue()
        battle_data.build_s2c_query_tx_balance(tx1)
        cm = battle_data.PROGRESS_STATE['welfare']['customizing']['1']
        self.assertEqual(cm['buy_number'], 1)
        self.assertEqual(cm['buy_reward'], 0)
        self.assertEqual(codec.FastBufReader(codec.parse_frame(welfare_data.build_s2c_req_customizing_reward(rew_req)).payload).i32(), 0)
        self.assertEqual(cm['buy_reward'], 1)
        # 重复领奖应拦截
        self.assertNotEqual(codec.FastBufReader(codec.parse_frame(welfare_data.build_s2c_req_customizing_reward(rew_req)).payload).i32(), 0)

        # 2) 英雄星级礼包付费档 (locojoy.wechat.cardStar.128) 未买拦截 -> 购买后 bitmask 领奖成功
        battle_data.PROGRESS_STATE['cards'] = [{'entry': 285, 'level': 1, 'star': 2, 'quality': 4}]
        star_pay_req = _session_bytes() + codec.FastBufWriter().i32(0).i32(1).getvalue()
        self.assertNotEqual(codec.FastBufReader(codec.parse_frame(welfare_data.build_s2c_req_hero_star_reward(star_pay_req)).payload).i32(), 0)
        tx2 = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string('locojoy.wechat.cardStar.128|1002').getvalue()
        battle_data.build_s2c_query_tx_balance(tx2)
        self.assertEqual(battle_data.PROGRESS_STATE['welfare']['heroStar']['0']['buy_number'], 1)
        self.assertEqual(codec.FastBufReader(codec.parse_frame(welfare_data.build_s2c_req_hero_star_reward(star_pay_req)).payload).i32(), 0)
        self.assertEqual(battle_data.PROGRESS_STATE['welfare']['heroStar']['0']['buy_reward'], 1)

        # 3) 周卡续费 (locojoy.wechat.new.week.1) 发放 120 符石 + 120 体力并延长过期时间
        before_phy = battle_data.PROGRESS_STATE['phyForce']
        before_stone = battle_data.PROGRESS_STATE['stone']
        tx3 = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string('locojoy.wechat.new.week.1|1003').getvalue()
        battle_data.build_s2c_query_tx_balance(tx3)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], before_stone + 120)
        self.assertEqual(battle_data.PROGRESS_STATE['phyForce'], before_phy + 120)

        # 4) 每日礼包付费档 (locojoy.wechat.charge.day.1) 直接发放道具并计入限购
        tx4 = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string('locojoy.wechat.charge.day.1|1004').getvalue()
        battle_data.build_s2c_query_tx_balance(tx4)
        self.assertEqual(battle_data.PROGRESS_STATE['welfare']['dailyGifts']['1'], 1)
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get('1325'), 2)

        # 5) 超级召唤礼包付费档 (locojoy.wechat.lottery.68) 直接发放并计入限购
        tx5 = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string('locojoy.wechat.lottery.68|1005').getvalue()
        battle_data.build_s2c_query_tx_balance(tx5)
        self.assertEqual(battle_data.PROGRESS_STATE['welfare']['lotteryGifts']['1']['buy_number'], 1)

        # 6) 每日礼包跨天自动重置计数
        battle_data.PROGRESS_STATE['welfare']['dailyGiftsReset']['0'] = '2000-01-01'
        battle_data.PROGRESS_STATE['welfare']['dailyGifts']['0'] = 1
        welfare_data.build_s2c_user_daily_gift_info()
        self.assertEqual(battle_data.PROGRESS_STATE['welfare']['dailyGifts']['0'], 0)

    def test_all_welfare_purchases_and_month_gift_zero_count(self):
        """全量测试福利页面所有购买项：每月礼包 4880(gift_count=0)不断连、5种基金/签到基金/月卡周卡/私人定制/英雄礼包/超级召唤/累充返利全部正常。"""
        # 1) 复现真机 4880 抓包：gift_entry=11(每月礼包 locojoy.wechat.charge.month.3), gift_count=0
        req_m11 = _session_bytes() + codec.FastBufWriter().i32(11).i32(0).getvalue()
        resp_m11 = codec.parse_frame(welfare_data.build_s2c_req_user_daily_gift(req_m11))
        self.assertEqual(resp_m11.opcode, 4881)
        r_m11 = codec.FastBufReader(resp_m11.payload)
        self.assertEqual(r_m11.i32(), 0)   # result == 0 (非 1=ReLogin)
        self.assertEqual(r_m11.i32(), 11)  # gift_entry
        self.assertEqual(r_m11.i32(), 0)   # gift_count (剩余可购次数=0，触发 sellOutPanel)
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get('2499'), 10)
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get('3305'), 200)

        # 超限重复领取返回 result=5 (OpResult_Err)，绝不返回 1 (OpResult_ReLogin) 或 0(空弹窗)
        resp_m11_dup = codec.parse_frame(welfare_data.build_s2c_req_user_daily_gift(req_m11))
        self.assertEqual(codec.FastBufReader(resp_m11_dup.payload).i32(), 5)

        # 2) 日/周/月礼包全档位：先 1061 直购再紧接 4880(gift_count=0) 核销，均返回 result=0（不提示业务繁忙）且不重复发奖
        for eid, cfg in sorted(welfare_data.DAILY_GIFTS.items()):
            pid = cfg.get('productid', '')
            if not pid or pid == '-1' or eid == 11:
                continue
            tx = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string(f'{pid}|1796867190').getvalue()
            f_tx = codec.parse_frame(battle_data.build_s2c_query_tx_balance(tx))
            self.assertEqual(f_tx.opcode, 1062)
            self.assertEqual(battle_data.PROGRESS_STATE['welfare']['dailyGifts'].get(str(eid)), 1)
            before_stone_claim = battle_data.PROGRESS_STATE['stone']
            req_claim = _session_bytes() + codec.FastBufWriter().i32(eid).i32(0).getvalue()
            f_claim = codec.parse_frame(welfare_data.build_s2c_req_user_daily_gift(req_claim))
            self.assertEqual(f_claim.opcode, 4881)
            r_claim = codec.FastBufReader(f_claim.payload)
            self.assertEqual(r_claim.i32(), 0)
            self.assertEqual(r_claim.i32(), eid)
            self.assertEqual(r_claim.i32(), max(0, int(cfg['max_sell_count']) - 1))  # 剩余可购次数
            self.assertEqual(battle_data.PROGRESS_STATE['stone'], before_stone_claim)

        # 3) 5 种成长基金 (level/duplicate/elite/dark/dark.elite) 全部通过 1061 激活
        for ftype, cfg in sorted(welfare_data.FUND_BUY_COMMON.items()):
            pid = cfg['productid']
            tx = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string(f'{pid}|1796867190').getvalue()
            battle_data.build_s2c_query_tx_balance(tx)
            self.assertEqual(welfare_data._ensure_fund_state(ftype)['isBuy'], 1)
            f4727 = codec.parse_frame(welfare_data.build_s2c_get_fund_state())
            self.assertEqual(f4727.opcode, 4727)

        # 4) 签到基金 (sign.in.1 / .2) 通过 1061 解锁
        for eid, cfg in sorted(welfare_data.LOGIN_FUND_BUY.items()):
            tx = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string(f"{cfg['productid']}|1796867190").getvalue()
            battle_data.build_s2c_query_tx_balance(tx)
        lf = battle_data.PROGRESS_STATE['welfare']['loginFund']
        self.assertTrue(lf['cur_buy_one'])
        self.assertTrue(lf['cur_buy_two'])

        # 5) 周卡/月卡 (new.week.1 / new.month.1) 通过 1061 购买并可领每日奖励
        for eid, cfg in sorted(welfare_data.MONTH_CARDS.items()):
            tx = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string(f"{cfg['productid']}|1796867190").getvalue()
            battle_data.build_s2c_query_tx_balance(tx)
            f_mc = codec.parse_frame(welfare_data.build_s2c_req_month_card_daily_reward(_session_bytes() + codec.FastBufWriter().i32(eid).getvalue()))
            self.assertEqual(f_mc.opcode, 4867)
            self.assertEqual(codec.FastBufReader(f_mc.payload).i32(), 0)

        # 6) 私人定制、英雄星级/品质礼包、超级召唤礼包通过 1061 购买与领奖均不断连
        for pid in ('locojoy.wechat.customized.6', 'locojoy.wechat.cardStar.128', 'locojoy.wechat.cardQlty.30', 'locojoy.wechat.lottery.68'):
            if pid in battle_data.PAY_PRODUCTS:
                tx = codec.FastBufWriter().i64(10001).i32(1).i32(1).string('').string(f'{pid}|1796867190').getvalue()
                f_tx = codec.parse_frame(battle_data.build_s2c_query_tx_balance(tx))
                self.assertEqual(f_tx.opcode, 1062)
                self.assertEqual(codec.FastBufReader(f_tx.payload).i32(), 0)

        # 7) 累充返利查询与领奖
        battle_data.PROGRESS_STATE['totalRechargeYuan'] = 100
        f_heap = codec.parse_frame(welfare_data.build_s2c_req_user_charge_heap())
        self.assertEqual(f_heap.opcode, 4931)
        self.assertEqual(codec.FastBufReader(f_heap.payload).i32(), 0)


if __name__ == '__main__':
    unittest.main()
