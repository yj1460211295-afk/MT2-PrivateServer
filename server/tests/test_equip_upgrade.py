import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec


def _read_card_from_reader(r: codec.FastBufReader) -> dict:
    """按 fastbuf_schema.json 中 Card 顺序解码核心字段并跳过其余字段。"""
    card_id = r.i64()
    # CardInfo
    entry = r.u32()
    level = r.i32()
    cur_exp = r.u32()
    skill_cnt = r.i16()
    for _ in range(skill_cnt):
        r.i32(); r.i32()
    quality = r.i32()
    star_lv = r.i32()
    _create_time = r.i32()

    # equipInfo: List<EquipInfo>
    eq_cnt = r.i16()
    equips = [
        {'part': r.i32(), 'entry': r.i32(), 'quality': r.i32(), 'lv': r.i32()}
        for _ in range(eq_cnt)
    ]

    # cardGemInfo: List<CardGemInfo>
    gem_cnt = r.i16()
    for _ in range(gem_cnt):
        r.i32(); r.i32()
    # engraveData(u64), clientfields(i32), epicWeaponId(i16), cur_skin(i16)
    r.i64(); r.i32(); r.i16(); r.i16()
    # cardEnhanceAttr: CardAttr (4 个 i32)
    for _ in range(4):
        r.i32()
    # cardEnhanceAward: List<CardEnhanceAward> (enum i32 + i32)
    for _ in range(r.i16()):
        r.i32(); r.i32()
    # cardArousal: CardArousalInfo (u32 + u8 + List<CardArousalEnhanceInfo>)
    r.u32(); r.u8()
    for _ in range(r.i16()):
        r.i32(); r.i32()
    # cardBlessAward: List<CardBlessAward> (enum i32 + i32)
    for _ in range(r.i16()):
        r.i32(); r.i32()
    # cardFel: CardFelInfo (i16 + i16)
    r.i16(); r.i16()
    # equipSuffix: List<EquipSuffixInfo> (byte part + i32 dayTimes + i32 Exp + List<EquipSuffixAttr>)
    for _ in range(r.i16()):
        r.u8(); r.i32(); r.i32()
        for _ in range(r.i16()):
            r.i32(); r.i32()
    # peak_level(i16)
    r.i16()
    # peak_talent_infos
    for _ in range(r.i16()):
        r.i16(); r.i16()
    # left_peak_talent_point(i16), peak_telent_level_up_free_times(i16)
    r.i16(); r.i16()
    # engrave_level: List<short>
    for _ in range(r.i16()):
        r.i16()
    # magic_crystal: List<int>
    for _ in range(r.i16()):
        r.i32()

    return {
        'card_id': card_id,
        'entry': entry,
        'level': level,
        'curExp': cur_exp,
        'quality': quality,
        'starLv': star_lv,
        'equips': equips,
    }


def _pack_session(w: codec.FastBufWriter) -> None:
    w.i64(10001).i32(123456).i32(1)


class EquipUpgradeTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update({
            'level': 10,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'cards': {
                '1001': {'level': 5, 'curExp': 0, 'quality': 1, 'starLv': 1},
            },
            'items': {'774': 15, '780': 5, '2621': 10},
        })
        self._save_patcher = mock.patch('battle_data.save_progress')
        self._save_patcher.start()

    def tearDown(self):
        self._save_patcher.stop()
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_equip_break_deducts_gold_and_returns_latest_balance(self):
        w = codec.FastBufWriter()
        _pack_session(w)
        w.i64(1001).i32(0).i32(10034)

        resp = battle_data.build_s2c_equip_break(w.getvalue())
        frame = codec.parse_frame(resp)
        self.assertEqual(frame.opcode, 886)

        r = codec.FastBufReader(frame.payload)
        result = r.i32()
        gold = r.i64()
        card = _read_card_from_reader(r)
        item_cnt = r.i16()
        items = [{'entry': r.i32(), 'num': r.i32(), 'diff': r.i32()} for _ in range(item_cnt)]
        step = r.i32()

        self.assertEqual(result, 0)
        # 252 -> 253 消耗 500 金币，剩余 99500（绝不能清零）
        self.assertEqual(gold, 99500)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 99500)
        self.assertEqual(card['equips'][0]['entry'], 253)
        self.assertEqual(card['equips'][0]['quality'], 2)
        self.assertEqual(items, [{'entry': 774, 'num': 14, 'diff': -1}])
        self.assertEqual(step, 10034)

    def test_equip_break_quick_deducts_gold_and_updates_equip(self):
        w = codec.FastBufWriter()
        _pack_session(w)
        w.i64(1001).i32(0)

        resp = battle_data.build_s2c_equip_break_quick(w.getvalue())
        frame = codec.parse_frame(resp)
        self.assertEqual(frame.opcode, 1654)

        r = codec.FastBufReader(frame.payload)
        result = r.i32()
        gold = r.i64()
        card = _read_card_from_reader(r)
        item_cnt = r.i16()
        items = [{'entry': r.i32(), 'num': r.i32(), 'diff': r.i32()} for _ in range(item_cnt)]

        self.assertEqual(result, 0)
        self.assertEqual(gold, 99500)
        self.assertEqual(card['equips'][0]['entry'], 253)
        self.assertEqual(items, [{'entry': 774, 'num': 14, 'diff': -1}])

    def test_equip_lv_up_single_and_insufficient_gold(self):
        # 将 1001 装备初始等级设为 1，卡牌等级为 5
        battle_data.PROGRESS_STATE['cards']['1001']['equips'] = [
            {'part': p, 'entry': eq, 'quality': 1, 'lv': 1}
            for p, eq in enumerate(battle_data._get_card_spec(1001)['equips'])
        ]
        w = codec.FastBufWriter()
        _pack_session(w)
        w.i64(1001).i32(0).bool(False)

        resp = battle_data.build_s2c_equip_lv_up(w.getvalue())
        frame = codec.parse_frame(resp)
        self.assertEqual(frame.opcode, 888)

        r = codec.FastBufReader(frame.payload)
        result = r.i32()
        b_auto = r.bool()
        b_gold_not_enough = r.bool()
        gold = r.i64()
        card = _read_card_from_reader(r)
        auto_cnt = r.i32()

        self.assertEqual(result, 0)
        self.assertFalse(b_auto)
        self.assertFalse(b_gold_not_enough)
        self.assertEqual(gold, 99800)  # lv 1 -> 2 扣 200
        self.assertEqual(card['equips'][0]['lv'], 2)
        self.assertEqual(auto_cnt, 10)

        # 金币不足时不扣成负数、不改等级，返回原余额与 bGoldNotEnough=True
        battle_data.PROGRESS_STATE['gold'] = 50
        resp2 = battle_data.build_s2c_equip_lv_up(w.getvalue())
        r2 = codec.FastBufReader(codec.parse_frame(resp2).payload)
        r2.i32(); r2.bool()
        self.assertTrue(r2.bool())
        self.assertEqual(r2.i64(), 50)
        card2 = _read_card_from_reader(r2)
        self.assertEqual(card2['equips'][0]['lv'], 2)

    def test_one_key_equip_lv_up_upgrades_all_parts_and_syncs_gold(self):
        battle_data.PROGRESS_STATE['cards']['1001']['equips'] = [
            {'part': p, 'entry': eq, 'quality': 1, 'lv': 1}
            for p, eq in enumerate(battle_data._get_card_spec(1001)['equips'])
        ]
        w = codec.FastBufWriter()
        _pack_session(w)
        w.i64(1001)

        resp = battle_data.build_s2c_one_key_equip_lv_up(w.getvalue())
        frame = codec.parse_frame(resp)
        self.assertEqual(frame.opcode, 1060)

        r = codec.FastBufReader(frame.payload)
        result = r.i32()
        gold = r.i64()
        card = _read_card_from_reader(r)

        self.assertEqual(result, 0)
        # 6 件装备从 lv1 升到 lv5，每件消耗 200+300+400+500 = 1400，总计 8400
        self.assertEqual(gold, 100000 - 8400)
        for eq in card['equips']:
            self.assertEqual(eq['lv'], 5)

    def test_equip_slot_up_deducts_gold_and_returns_balance(self):
        battle_data.PROGRESS_STATE['cards']['1001']['equipSlots'] = [
            {'level': 1, 'exp': 0} for _ in range(6)
        ]
        w = codec.FastBufWriter()
        _pack_session(w)
        w.i32(0).i16(0).i32(50).i16(2)

        resp = battle_data.build_s2c_equip_slot_up(w.getvalue())
        frame = codec.parse_frame(resp)
        self.assertEqual(frame.opcode, 4613)

        r = codec.FastBufReader(frame.payload)
        result = r.i32()
        _crite = r.i32()
        _card_entry = r.i32()
        part_cnt = r.i16()
        parts = [{'level': r.i16(), 'exp': r.i32()} for _ in range(part_cnt)]
        gold = r.i64()

        self.assertEqual(result, 0)
        self.assertEqual(parts[0]['level'], 2)
        self.assertEqual(gold, 60000)


if __name__ == '__main__':
    unittest.main()
