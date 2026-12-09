import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec


def _pack_c2s_use_item(item_entry: int, use_num: int = 1, select_index: int = 0) -> bytes:
    w = codec.FastBufWriter()
    w.i64(10001).i32(123456).i32(1)
    w.i32(item_entry).i32(use_num).i64(-1).i32(-1).i32(select_index)
    return w.getvalue()


def _decode_s2c_use_item(frame_bytes: bytes) -> dict:
    frame = codec.parse_frame(frame_bytes)
    assert frame.opcode == 882
    r = codec.FastBufReader(frame.payload)
    result = r.i32()
    use_item = {'entry': r.i32(), 'num': r.i32(), 'diff': r.i32()}
    gold = r.i32()
    change_card_cnt = r.i16()
    assert change_card_cnt == 0
    # BattleReward 字段顺序严格对应 fastbuf_schema.json
    r_gold = r.i64()
    r_exp = r.u32()
    r_courage = r.u32()
    for _ in range(4):  # monster_drop, cards, equips, gems
        assert r.i16() == 0
    for _ in range(10):  # freetoy..copper_key
        r.u32()
    need_add_drop_item = r.bool()
    r_stone = r.u32()
    _r_badge = r.u32()
    assert r.i16() == 0  # dropMaterialList
    assert r.i16() == 0  # dropScrollList
    r_phyforce = r.u32()
    for _ in range(2):  # present, components
        assert r.i16() == 0
    _r_eq = r.u32()
    assert r.i16() == 0  # discovery_card
    item_cnt = r.i16()
    reward_items = [
        {'entry': r.i32(), 'num': r.i32(), 'diff': r.i32()}
        for _ in range(item_cnt)
    ]
    return {
        'result': result,
        'useItem': use_item,
        'gold': gold,
        'reward': {
            'gold': r_gold,
            'exp': r_exp,
            'courage': r_courage,
            'need_add_drop_item': need_add_drop_item,
            'stone': r_stone,
            'phyforce': r_phyforce,
            'items': reward_items,
        },
    }


class UseItemSelfSelectGiftTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)

    def tearDown(self):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_use_self_select_blue_plus_one_material_pack(self):
        """使用 3073 自选全系蓝+1材料包，选中第 0 项(786)和第 7 项(949)应正确入库并写入 S2C_UseItem.reward。"""
        battle_data.PROGRESS_STATE['items'] = {'3073': 3, '949': 2}
        with mock.patch.object(battle_data, 'save_progress'):
            # 选中下标 0 -> 786 * 1
            resp0 = battle_data.build_s2c_use_item(_pack_c2s_use_item(3073, 1, 0))
            dec0 = _decode_s2c_use_item(resp0)
            self.assertEqual(dec0['result'], 0)
            self.assertEqual(dec0['useItem'], {'entry': 3073, 'num': 2, 'diff': -1})
            self.assertTrue(dec0['reward']['need_add_drop_item'])
            self.assertEqual(dec0['reward']['items'], [{'entry': 786, 'num': 1, 'diff': 1}])
            self.assertEqual(battle_data.PROGRESS_STATE['items']['786'], 1)

            # 再使用 2 个，选中下标 7 -> 949 * 2（原本已有 2 个，新总量应为 4）
            resp1 = battle_data.build_s2c_use_item(_pack_c2s_use_item(3073, 2, 7))
            dec1 = _decode_s2c_use_item(resp1)
            self.assertEqual(dec1['useItem'], {'entry': 3073, 'num': 0, 'diff': -2})
            self.assertTrue(dec1['reward']['need_add_drop_item'])
            self.assertEqual(dec1['reward']['items'], [{'entry': 949, 'num': 4, 'diff': 2}])
            self.assertEqual(battle_data.PROGRESS_STATE['items']['949'], 4)

    def test_use_self_select_currency_gift(self):
        """使用 3354 温馨货币自选包，选金币(0)或符石(1)应正确累加并同步。"""
        battle_data.PROGRESS_STATE['items'] = {'3354': 2}
        battle_data.PROGRESS_STATE['gold'] = 1000
        battle_data.PROGRESS_STATE['stone'] = 500
        with mock.patch.object(battle_data, 'save_progress'):
            resp_gold = battle_data.build_s2c_use_item(_pack_c2s_use_item(3354, 1, 0))
            dec_gold = _decode_s2c_use_item(resp_gold)
            self.assertEqual(dec_gold['gold'], 1000 + 588888)
            self.assertEqual(dec_gold['reward']['gold'], 588888)
            self.assertTrue(dec_gold['reward']['need_add_drop_item'])

            resp_stone = battle_data.build_s2c_use_item(_pack_c2s_use_item(3354, 1, 1))
            dec_stone = _decode_s2c_use_item(resp_stone)
            self.assertEqual(dec_stone['reward']['stone'], 188)
            self.assertEqual(battle_data.PROGRESS_STATE['stone'], 500 + 188)

    def test_use_self_select_invalid_index_no_reward(self):
        """下标越界时不应发放奖励，仅返回空 reward。"""
        battle_data.PROGRESS_STATE['items'] = {'3073': 1}
        with mock.patch.object(battle_data, 'save_progress'):
            resp = battle_data.build_s2c_use_item(_pack_c2s_use_item(3073, 1, 999))
            dec = _decode_s2c_use_item(resp)
            self.assertEqual(dec['useItem'], {'entry': 3073, 'num': 0, 'diff': -1})
            self.assertFalse(dec['reward']['need_add_drop_item'])
            self.assertEqual(dec['reward']['items'], [])


if __name__ == '__main__':
    unittest.main()
