"""战斗能量/怒气相关下发字段与二进制编码单元测试。"""
import json
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import battle_data
import codec
import pvp_data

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
            obj = {}
            for sub_type, sub_name in classes[cname]:
                obj[sub_name] = _read_val(sub_type)
            return obj
        if ftype in enums or ftype.split('.')[-1] in enums:
            return r.i32()
        raise ValueError(f'Unsupported type: {ftype}')

    return _read_val(class_name)


class BattleEnergyFieldTest(unittest.TestCase):
    def test_hero_actor_energy_fields(self):
        actor = battle_data._make_hero_actor(1001)
        self.assertEqual(actor['energyMod'], 10000)
        self.assertEqual(actor['energyRecover'], 50)
        self.assertGreater(actor['energyRecoverOnAttack'], 0)

    def test_monster_actor_energy_fields(self):
        actor = battle_data._make_monster_actor(4, 200, 18)
        self.assertEqual(actor['energyMod'], 10000)
        self.assertEqual(actor['energyRecover'], 0)
        self.assertGreater(actor['energyRecoverOnAttack'], 0)

    def test_pvp_bot_actor_energy_fields(self):
        actor = pvp_data._make_bot_actor(0, 1, 1, 1)
        self.assertEqual(actor['energyMod'], 10000)
        self.assertEqual(actor['energyRecover'], 50)
        self.assertGreater(actor['energyRecoverOnAttack'], 0)

    def test_s2c_duplicate_combat_binary_energy_fields(self):
        req = {
            'dupData': {
                'dupEntry': 0,
                'dupType': 0,
                'trenchEntry': 0,
                'battleEntry': 0,
                'stage': 0,
                'grade': 0,
            },
            'cardPosList': [1001, 1002],
            'step': 1,
        }
        raw_frame = battle_data.build_s2c_duplicate_combat(req)
        frame = codec.parse_frame(raw_frame)
        self.assertEqual(frame.opcode, 66)

        msg = _decode_class(codec.FastBufReader(frame.payload), 'S2C_DuplicateCombat')
        attackers = msg['combat_data']['attacker']['actor']
        self.assertEqual(len(attackers), 2)
        for hero in attackers:
            self.assertEqual(hero['energyMod'], 10000)
            self.assertEqual(hero['energyRecover'], 50)
            self.assertGreater(hero['energyRecoverOnAttack'], 0)

        defenders = msg['combat_data']['defenderList'][0]['actor']
        self.assertGreaterEqual(len(defenders), 1)
        for mon in defenders:
            self.assertEqual(mon['energyMod'], 10000)
            self.assertGreater(mon['energyRecoverOnAttack'], 0)


if __name__ == '__main__':
    unittest.main()
