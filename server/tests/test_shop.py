"""Unit tests for shop_data.py (GoblinShop info, buy, refresh, fix, open-by-ticket)."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import battle_data
import codec
import misc_play_data
import shop_data


def _session_writer(uid: int = 10001) -> codec.FastBufWriter:
    w = codec.FastBufWriter()
    w.i64(uid).i32(1).i32(1)
    return w


def _read_shop_items(r: codec.FastBufReader):
    cnt = r.i16()
    items = []
    for _ in range(cnt):
        items.append({
            'slot': r.i32(),
            'entry': r.i32(),
            'stackCount': r.i32(),
            'buyCount': r.i32(),
            'cost': r.i32(),
            'buyLimit': r.i32(),
        })
    return items


class TestShopData(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        self.save_calls = 0

        def _mock_save(_state):
            self.save_calls += 1

        battle_data.save_progress = _mock_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(copy.deepcopy(self._orig_state))
        battle_data.PROGRESS_STATE['gold'] = 200000
        battle_data.PROGRESS_STATE['stone'] = 10000
        battle_data.PROGRESS_STATE['level'] = 30
        battle_data.PROGRESS_STATE['items'] = {}
        battle_data.PROGRESS_STATE.pop('goblinShop', None)
        battle_data.PROGRESS_STATE.pop('courageShop', None)
        battle_data.PROGRESS_STATE.pop('secretShop', None)
        battle_data.PROGRESS_STATE.pop('vipShopBought', None)

    def tearDown(self):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)
        battle_data.save_progress = self._orig_save

    def test_get_goblin_shop_info_non_empty(self):
        raw = shop_data.handle_shop_opcode(1351, _session_writer().getvalue())
        self.assertIsNotNone(raw)
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 1352)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), shop_data.OP_OK)
        items = _read_shop_items(r)
        self.assertGreater(len(items), 0)
        for idx, it in enumerate(items):
            self.assertEqual(it['slot'], idx)
            self.assertGreater(it['stackCount'], 0)
            self.assertGreater(it['cost'], 0)
            self.assertGreater(it['buyLimit'], 0)
            self.assertEqual(it['buyCount'], 0)
        self.assertGreater(self.save_calls, 0)

    def test_goblin_shop_buy_stone_and_gold_and_limit(self):
        # 固定两个可控商品：slot 0 符石商品 (entry 0 -> 704 碎片-哀木涕, cost=150, rise=22, limit=5)
        # slot 1 金币商品 (entry 77 -> 774 青铜刀锋, 或 fallback entry 7)
        goods_map = shop_data._get_goods_map()
        stone_entry = 0
        gold_entry = next((k for k, v in goods_map.items() if v['cost_type'] == shop_data.COST_TYPE_GOLD), 7)
        stone_cfg = goods_map[stone_entry]
        gold_cfg = goods_map[gold_entry]

        battle_data.PROGRESS_STATE['goblinShop'] = {
            'items': [
                {'slot': 0, 'entry': stone_entry, 'stackCount': 3, 'buyCount': 0, 'cost': stone_cfg['cost_value'], 'buyLimit': 2},
                {'slot': 1, 'entry': gold_entry, 'stackCount': 1, 'buyCount': 0, 'cost': gold_cfg['cost_value'], 'buyLimit': 3},
            ],
            'refreshCount': 0,
            'fixed': False,
        }

        # 1) 购买 slot 0（符石）
        w = _session_writer()
        w.i32(0).i32(stone_entry).i32(stone_cfg['cost_value'])
        frame = codec.parse_frame(shop_data.handle_shop_opcode(1353, w.getvalue()))
        self.assertEqual(frame.opcode, 1360)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), shop_data.OP_OK)
        self.assertEqual(r.i32(), 0)  # slot
        self.assertEqual(r.i32(), stone_entry)
        self.assertEqual(r.i32(), 1)  # buyCount
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10000 - stone_cfg['cost_value'])
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get(str(stone_cfg['goods_entry'])), 3)
        expected_next_cost = stone_cfg['cost_value'] + stone_cfg['rise_in_price']
        self.assertEqual(battle_data.PROGRESS_STATE['goblinShop']['items'][0]['cost'], expected_next_cost)

        # 2) 购买 slot 1（金币）
        w2 = _session_writer()
        w2.i32(1).i32(gold_entry).i32(gold_cfg['cost_value'])
        frame2 = codec.parse_frame(shop_data.handle_shop_opcode(1353, w2.getvalue()))
        self.assertEqual(frame2.opcode, 1360)
        r2 = codec.FastBufReader(frame2.payload)
        self.assertEqual(r2.i32(), shop_data.OP_OK)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 200000 - gold_cfg['cost_value'])
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get(str(gold_cfg['goods_entry'])), 1)

        # 3) 再买一次 slot 0 达到 buyLimit=2，第三次返回 OP_ERR
        w3 = _session_writer()
        w3.i32(0).i32(stone_entry).i32(expected_next_cost)
        frame3 = codec.parse_frame(shop_data.handle_shop_opcode(1353, w3.getvalue()))
        self.assertEqual(codec.FastBufReader(frame3.payload).i32(), shop_data.OP_OK)

        frame4 = codec.parse_frame(shop_data.handle_shop_opcode(1353, w3.getvalue()))
        self.assertEqual(codec.FastBufReader(frame4.payload).i32(), shop_data.OP_ERR)

    def test_goblin_shop_buy_insufficient_currency(self):
        battle_data.PROGRESS_STATE['stone'] = 10
        battle_data.PROGRESS_STATE['goblinShop'] = {
            'items': [{'slot': 0, 'entry': 0, 'stackCount': 3, 'buyCount': 0, 'cost': 150, 'buyLimit': 5}],
            'refreshCount': 0,
            'fixed': False,
        }
        w = _session_writer()
        w.i32(0).i32(0).i32(150)
        frame = codec.parse_frame(shop_data.handle_shop_opcode(1353, w.getvalue()))
        self.assertEqual(codec.FastBufReader(frame.payload).i32(), shop_data.OP_NOT_ENOUGH_STONE)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10)
        self.assertEqual(battle_data.PROGRESS_STATE['items'], {})

    def test_goblin_shop_refresh_and_fix_and_ticket(self):
        # 首次获取
        shop_data.handle_shop_opcode(1351, _session_writer().getvalue())
        battle_data.PROGRESS_STATE['goblinShop']['items'][0]['buyCount'] = 1

        # 刷新
        w_ref = _session_writer()
        w_ref.bool(False)
        frame_ref = codec.parse_frame(shop_data.handle_shop_opcode(1361, w_ref.getvalue()))
        self.assertEqual(frame_ref.opcode, 1362)
        r = codec.FastBufReader(frame_ref.payload)
        self.assertEqual(r.i32(), shop_data.OP_OK)
        self.assertEqual(r.i32(), 1)  # refreshCount
        self.assertLess(battle_data.PROGRESS_STATE['stone'], 10000)
        self.assertEqual(battle_data.PROGRESS_STATE['goblinShop']['items'][0]['buyCount'], 0)

        # 符石不足时刷新失败
        battle_data.PROGRESS_STATE['stone'] = 0
        frame_fail = codec.parse_frame(shop_data.handle_shop_opcode(1361, w_ref.getvalue()))
        self.assertEqual(codec.FastBufReader(frame_fail.payload).i32(), shop_data.OP_NOT_ENOUGH_STONE)

        # 固定商店 & 召唤券开启
        battle_data.PROGRESS_STATE['stone'] = 10000
        w_fix = _session_writer()
        w_fix.bool(False)
        frame_fix = codec.parse_frame(shop_data.handle_shop_opcode(1369, w_fix.getvalue()))
        self.assertEqual(frame_fix.opcode, 1376)
        self.assertEqual(codec.FastBufReader(frame_fix.payload).i32(), shop_data.OP_OK)
        self.assertTrue(battle_data.PROGRESS_STATE['goblinShop']['fixed'])

        frame_tkt = codec.parse_frame(shop_data.handle_shop_opcode(2304, _session_writer().getvalue()))
        self.assertEqual(frame_tkt.opcode, 2305)
        self.assertEqual(codec.FastBufReader(frame_tkt.payload).i32(), shop_data.OP_OK)

    def test_courage_shop_info_buy_and_refresh(self):
        # 拉取勇气商店列表 (307 -> 308)
        raw = shop_data.handle_shop_opcode(307, _session_writer().getvalue())
        self.assertIsNotNone(raw)
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 308)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), shop_data.OP_OK)
        items = _read_shop_items(r)
        self.assertGreater(len(items), 0)

        # 购买第一件商品 (309 -> 310)
        first = items[0]
        cfg = shop_data._get_goods_map('courage')[first['entry']]
        gold_before = battle_data.PROGRESS_STATE['gold']
        stone_before = battle_data.PROGRESS_STATE['stone']
        w = _session_writer()
        w.i32(first['slot']).i32(first['entry']).i32(first['cost'])
        buy_frame = codec.parse_frame(shop_data.handle_shop_opcode(309, w.getvalue()))
        self.assertEqual(buy_frame.opcode, 310)
        rb = codec.FastBufReader(buy_frame.payload)
        self.assertEqual(rb.i32(), shop_data.OP_OK)
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get(str(cfg['goods_entry'])), first['stackCount'])
        if cfg['cost_type'] == shop_data.COST_TYPE_GOLD:
            self.assertEqual(battle_data.PROGRESS_STATE['gold'], gold_before - first['cost'])
        else:
            self.assertEqual(battle_data.PROGRESS_STATE['stone'], stone_before - first['cost'])

        # 刷新勇气商店 (789 -> 790)
        w_ref = _session_writer()
        w_ref.bool(False)
        ref_frame = codec.parse_frame(shop_data.handle_shop_opcode(789, w_ref.getvalue()))
        self.assertEqual(ref_frame.opcode, 790)
        rr = codec.FastBufReader(ref_frame.payload)
        self.assertEqual(rr.i32(), shop_data.OP_OK)
        self.assertEqual(rr.i32(), 1)  # refreshCount
        self.assertEqual(battle_data.PROGRESS_STATE['courageShop']['refreshCount'], 1)

    def test_secret_shop_info_buy_refresh_fix_and_ticket(self):
        # 拉取神秘商店列表 (1363 -> 1364)
        raw = shop_data.handle_shop_opcode(1363, _session_writer().getvalue())
        self.assertIsNotNone(raw)
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 1364)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), shop_data.OP_OK)
        items = _read_shop_items(r)
        self.assertGreater(len(items), 0)

        # 购买第一件商品 (1365 -> 1366)
        first = items[0]
        cfg = shop_data._get_goods_map('secret')[first['entry']]
        stone_before = battle_data.PROGRESS_STATE['stone']
        w = _session_writer()
        w.i32(first['slot']).i32(first['entry']).i32(first['cost'])
        buy_frame = codec.parse_frame(shop_data.handle_shop_opcode(1365, w.getvalue()))
        self.assertEqual(buy_frame.opcode, 1366)
        rb = codec.FastBufReader(buy_frame.payload)
        self.assertEqual(rb.i32(), shop_data.OP_OK)
        self.assertEqual(battle_data.PROGRESS_STATE['items'].get(str(cfg['goods_entry'])), first['stackCount'])
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], stone_before - first['cost'])

        # 刷新神秘商店 (1367 -> 1368)
        w_ref = _session_writer()
        w_ref.bool(False)
        ref_frame = codec.parse_frame(shop_data.handle_shop_opcode(1367, w_ref.getvalue()))
        self.assertEqual(ref_frame.opcode, 1368)
        rr = codec.FastBufReader(ref_frame.payload)
        self.assertEqual(rr.i32(), shop_data.OP_OK)
        self.assertEqual(rr.i32(), 1)

        # 固定神秘商店 (1377 -> 1378) 与 召唤券开启 (2306 -> 2307)
        w_fix = _session_writer()
        w_fix.bool(False)
        fix_frame = codec.parse_frame(shop_data.handle_shop_opcode(1377, w_fix.getvalue()))
        self.assertEqual(fix_frame.opcode, 1378)
        self.assertEqual(codec.FastBufReader(fix_frame.payload).i32(), shop_data.OP_OK)
        self.assertTrue(battle_data.PROGRESS_STATE['secretShop']['fixed'])

        tkt_frame = codec.parse_frame(shop_data.handle_shop_opcode(2306, _session_writer().getvalue()))
        self.assertEqual(tkt_frame.opcode, 2307)
        self.assertEqual(codec.FastBufReader(tkt_frame.payload).i32(), shop_data.OP_OK)

    def test_goblin_fix_deducts_stone_and_updates_shop_status(self):
        # 固定前状态为限时 86400
        status_before = codec.parse_frame(misc_play_data.build_s2c_get_shop_status_info())
        rb = codec.FastBufReader(status_before.payload)
        self.assertEqual(rb.i32(), 0)
        _g_open = rb.i32()
        self.assertEqual(rb.i32(), 86400)

        # 符石不足时拒绝固定
        battle_data.PROGRESS_STATE['stone'] = 100
        w_fix = _session_writer()
        w_fix.bool(False)
        fail_frame = codec.parse_frame(shop_data.handle_shop_opcode(1369, w_fix.getvalue()))
        self.assertEqual(fail_frame.opcode, 1376)
        self.assertEqual(codec.FastBufReader(fail_frame.payload).i32(), shop_data.OP_NOT_ENOUGH_STONE)

        # 符石充足时固定成功并扣 680 符石，之后 GetShopStatusInfo 返回 -1（永久开启）
        battle_data.PROGRESS_STATE['stone'] = 10000
        ok_frame = codec.parse_frame(shop_data.handle_shop_opcode(1369, w_fix.getvalue()))
        rf = codec.FastBufReader(ok_frame.payload)
        self.assertEqual(rf.i32(), shop_data.OP_OK)
        self.assertEqual(rf.i32(), 10000 - 680)
        self.assertTrue(battle_data.PROGRESS_STATE['goblinShop']['fixed'])

        status_after = codec.parse_frame(misc_play_data.build_s2c_get_shop_status_info())
        ra = codec.FastBufReader(status_after.payload)
        self.assertEqual(ra.i32(), 0)
        _g_open2 = ra.i32()
        self.assertEqual(ra.i32(), -1)

    def test_vip_shop_data_and_buy(self):
        # 拉取 VIP 商店数据 (4150 -> 4151)
        rep_frame = codec.parse_frame(shop_data.handle_shop_opcode(4150, _session_writer().getvalue()))
        self.assertEqual(rep_frame.opcode, 4151)
        r = codec.FastBufReader(rep_frame.payload)
        self.assertEqual(r.i32(), shop_data.OP_OK)
        cnt = r.i16()
        self.assertEqual(cnt, len(shop_data._get_vip_shop_map()))

        # 购买 entry=0（vip_shop_config 第一条）
        cfg0 = shop_data._get_vip_shop_map()[0]
        stone_before = battle_data.PROGRESS_STATE['stone']
        w = _session_writer()
        w.i32(0)
        buy_frame = codec.parse_frame(shop_data.handle_shop_opcode(4152, w.getvalue()))
        self.assertEqual(buy_frame.opcode, 4153)
        rb = codec.FastBufReader(buy_frame.payload)
        self.assertEqual(rb.i32(), shop_data.OP_OK)
        self.assertEqual(rb.i32(), 0)
        item_cnt = rb.i16()
        self.assertEqual(item_cnt, len(cfg0['rewards']))
        for iid, cnt_val in cfg0['rewards']:
            self.assertEqual(battle_data.PROGRESS_STATE['items'].get(str(iid)), cnt_val)
        if cfg0['cost_type'] == shop_data.COST_TYPE_STONE:
            self.assertEqual(battle_data.PROGRESS_STATE['stone'], stone_before - cfg0['cost_value'])


if __name__ == '__main__':
    unittest.main()
