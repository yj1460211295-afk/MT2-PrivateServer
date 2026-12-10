"""冰封王座 (FlameBattle) 全流程与 dupType=17(NightMare) 单元测试。"""
import json
import os
import struct
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import battle_data
import codec
import flame_battle_data

_SCHEMA_PATH = os.path.join(os.path.dirname(__file__), '..', 'fastbuf_schema.json')
with open(_SCHEMA_PATH, 'r', encoding='utf-8') as _f:
    _SCHEMA = json.load(_f)


def _decode_class(r: codec.FastBufReader, class_name: str):
    enums = set(_SCHEMA['enums'])
    classes = _SCHEMA['classes']

    def _read_val(ftype: str):
        if ftype in ('int', 'Int32'):
            return r.i32()
        if ftype in ('uint', 'UInt32'):
            return r.u32()
        if ftype in ('long', 'Int64'):
            return r.i64()
        if ftype in ('ulong', 'UInt64'):
            return int.from_bytes(r._take(8), 'little', signed=False)
        if ftype in ('short', 'Int16'):
            return r.i16()
        if ftype in ('ushort', 'UInt16'):
            return r.u16()
        if ftype in ('byte', 'Byte'):
            return r.u8()
        if ftype in ('bool', 'Boolean'):
            return r.bool()
        if ftype in ('float', 'Single'):
            return struct.unpack('<f', r._take(4))[0]
        if ftype in ('string', 'String'):
            return r.string()
        if ftype.startswith('List<') and ftype.endswith('>'):
            cnt = r.i16()
            inner = ftype[5:-1].strip()
            return [_read_val(inner) for _ in range(cnt)]
        if ftype.endswith('[]'):
            cnt = r.i16()
            inner = ftype[:-2].strip()
            return [_read_val(inner) for _ in range(cnt)]
        cname = ftype if ftype in classes else ftype.split('.')[-1]
        if cname in classes:
            return {sub_name: _read_val(sub_type) for sub_type, sub_name in classes[cname]}
        if ftype in enums or ftype.split('.')[-1] in enums:
            return r.i32()
        raise ValueError(f'Unsupported type: {ftype}')

    return _read_val(class_name)


def _sess() -> codec.FastBufWriter:
    return codec.FastBufWriter().i64(10001).i32(123456).i32(1)


class FlameBattleTest(unittest.TestCase):
    def _base_state(self):
        return {
            'normalProgress': 18,
            'passed': {'0': 3, '1': 3},
            'level': 12,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'phyForce': 120,
            'cards': {'1001': {'level': 10, 'curExp': 0}},
            'items': {},
        }

    def test_captured_duptype17_remain_does_not_leak_normal_passed(self):
        raw_req = bytes.fromhex(
            '00 01 0a 02 00 23 00 00 00 45 00 11 27 00 00 00 '
            '00 00 00 40 e2 01 00 a2 00 00 00 11 00 00 00 00 00 00 00'
        )
        f69 = codec.parse_frame(raw_req)
        self.assertEqual(f69.opcode, 69)
        r = codec.FastBufReader(f69.payload)
        r.i64(); r.i32(); r.i32()
        dup_type, dup_entry = r.i32(), r.i32()
        self.assertEqual((dup_type, dup_entry), (17, 0))

        st = self._base_state()
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, st, clear=True):
            f70 = codec.parse_frame(battle_data.build_s2c_duplicate_remain(dup_type, dup_entry))
            msg = _decode_class(codec.FastBufReader(f70.payload), 'S2C_GetDuplicateRemain')
            self.assertEqual(msg['dupType'], 17)
            self.assertEqual(msg['remainList'], [])

    def test_flame_battle_full_flow(self):
        st = self._base_state()
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, st, clear=True):
            # 1) 1105 获取冰封王座信息 -> 返回 10 个对手
            f1106 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1105, _sess().getvalue()))
            self.assertEqual(f1106.opcode, 1106)
            info_msg = _decode_class(codec.FastBufReader(f1106.payload), 'S2C_GetFlameBattleInfo')
            self.assertEqual(info_msg['result'], 0)
            fb = info_msg['flame_battle_info']
            self.assertEqual(fb['surplus_reset_count'], 1)
            self.assertEqual(fb['cur_node'], 0)
            self.assertEqual(len(fb['target_data_list']), 10)
            self.assertEqual(len(fb['target_data_list'][0]['target_card_list']), 5)

            # 2) 1107 开始战斗 -> 返回 CombatCrewData
            w_start = _sess().i16(1).i64(1001).u32(int(time.time()))
            f1108 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1107, w_start.getvalue()))
            self.assertEqual(f1108.opcode, 1108)
            start_msg = _decode_class(codec.FastBufReader(f1108.payload), 'S2C_FlameBattleStart')
            self.assertEqual(start_msg['result'], 0)
            self.assertEqual(start_msg['combat_data']['attacker']['actor'][0]['energyMod'], 10000)
            self.assertEqual(len(start_msg['combat_data']['defenderList'][0]['actor']), 5)

            # 3) 1109 战斗胜利结算 -> cur_node 推进到 1 (宝箱)
            w_end = _sess().bool(True)
            w_end.buf += (12000).to_bytes(8, 'little')
            w_end.i32(0).i32(15).i16(0).u32(int(time.time()))
            w_end.i16(1).u16(0).u16(500).u32(1200)
            w_end.buf += (1500).to_bytes(8, 'little')
            w_end.i16(0)
            f1110 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1109, w_end.getvalue()))
            self.assertEqual(f1110.opcode, 1110)
            end_msg = _decode_class(codec.FastBufReader(f1110.payload), 'S2C_FlameBattleEnd')
            self.assertTrue(end_msg['battle_result'])
            self.assertEqual(end_msg['cur_node'], 1)

            # 4) 1111 领取宝箱奖励 -> cur_node 推进到 2，获得远征币和道具
            f1112 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1111, _sess().getvalue()))
            self.assertEqual(f1112.opcode, 1112)
            rew_msg = _decode_class(codec.FastBufReader(f1112.payload), 'S2C_GainFlameBattleReward')
            self.assertEqual(rew_msg['cur_node'], 2)
            self.assertGreater(rew_msg['flamebattleCoin'], 0)
            self.assertGreaterEqual(len(rew_msg['reward']['items']), 1)

            # 5) 1113 刷新对手、1155 目标状态、2308 切模式、1123/1125/1143 商店、1121 重置、1601 扫荡
            f1120 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1113, _sess().getvalue()))
            self.assertEqual(f1120.opcode, 1120)

            f1156 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1155, _sess().getvalue()))
            self.assertEqual(f1156.opcode, 1156)

            f1124 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1123, _sess().getvalue()))
            self.assertEqual(f1124.opcode, 1124)

            battle_data.PROGRESS_STATE['flame_battle_coin'] = 2000
            w_buy = _sess().i32(0).i32(704).i32(500)
            f1126 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1125, w_buy.getvalue()))
            self.assertEqual(f1126.opcode, 1126)
            buy_msg = _decode_class(codec.FastBufReader(f1126.payload), 'S2C_FlameBattleShopBuy')
            self.assertEqual(buy_msg['result'], 0)

            f1144 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1143, _sess().bool(False).getvalue()))
            self.assertEqual(f1144.opcode, 1144)

            f1122 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1121, _sess().bool(False).i32(0).getvalue()))
            self.assertEqual(f1122.opcode, 1122)
            reset_msg = _decode_class(codec.FastBufReader(f1122.payload), 'S2C_ResetFlameBattle')
            self.assertEqual(reset_msg['flame_battle_info']['cur_node'], 0)
            self.assertEqual(reset_msg['flame_battle_info']['surplus_reset_count'], 0)

            f1602 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(1601, _sess().getvalue()))
            self.assertEqual(f1602.opcode, 1602)
            smash_msg = _decode_class(codec.FastBufReader(f1602.payload), 'S2C_FlameBattleSmash')
            self.assertGreaterEqual(len(smash_msg['reward']), 1)

            f2309 = codec.parse_frame(flame_battle_data.handle_flame_battle_opcode(2308, _sess().i32(1).getvalue()))
            self.assertEqual(f2309.opcode, 2309)


if __name__ == '__main__':
    unittest.main()
