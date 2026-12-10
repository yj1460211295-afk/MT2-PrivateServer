"""C2S_DuplicateSmash(889) -> S2C_DuplicateSmash(896) 真实抓包与掉落物品单元测试。"""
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
import misc_play_data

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


class DuplicateSmashTest(unittest.TestCase):
    def _base_state(self):
        return {
            'normalProgress': 18,
            'passed': {'0': 3, '1': 3, '2': 3},
            'eliteProgress': 0,
            'elitePassed': {},
            'eliteUsedToday': {},
            'eliteDailyDate': time.strftime('%Y-%m-%d'),
            'dupBuyTimes': {},
            'level': 10,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'phyForce': 120,
            'cards': {'1001': {'level': 1, 'curExp': 0}},
            'items': {'936': 20},
        }

    def test_captured_10x_smash_returns_trench_drop_items(self):
        # 真实抓包 raw_hex: dupEntry=0, dupType=0, trenchEntry=2(风蛇之怒), times=10
        raw_req = bytes.fromhex(
            '00 01 0a 02 00 33 00 00 00 79 03 11 27 00 00 00 '
            '00 00 00 40 e2 01 00 80 00 00 00 00 00 00 00 00 '
            '00 00 00 02 00 00 00 00 00 00 00 00 00 0a 00 00 00 00 00'
        )
        req_frame = codec.parse_frame(raw_req)
        self.assertEqual(req_frame.opcode, 889)

        st = self._base_state()
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, st, clear=True):
            raw_resp = misc_play_data.handle_misc_play_opcode(889, req_frame.payload)
            resp_frame = codec.parse_frame(raw_resp)
            self.assertEqual(resp_frame.opcode, 896)

            msg = _decode_class(codec.FastBufReader(resp_frame.payload), 'S2C_DuplicateSmash')
            self.assertEqual(msg['result'], 0)
            self.assertEqual(msg['times'], 10)
            self.assertEqual(len(msg['reward']), 10)
            self.assertEqual(msg['gold'], 102000)
            self.assertGreater(msg['level'], 10)

            expected_pool = set(battle_data.TRENCH_DROPS.get((0, 2), [777, 938, 891]))
            total_items = 0
            for br in msg['reward']:
                self.assertTrue(br['need_add_drop_item'])
                self.assertGreaterEqual(len(br['items']), 1)
                for it in br['items']:
                    self.assertIn(it['entry'], expected_pool)
                    self.assertEqual(it['diff'], 1)
                    self.assertGreaterEqual(it['num'], 1)
                    total_items += it['diff']

            bag_total = sum(
                int(battle_data.PROGRESS_STATE['items'].get(str(eid), 0))
                for eid in expected_pool
            )
            self.assertEqual(bag_total, total_items)

    def test_smash_uses_ticket_936_and_elite_drops(self):
        st = self._base_state()
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, st, clear=True):
            req = (
                codec.FastBufWriter()
                .i64(10001).i32(1).i32(1)
                .i32(0).i32(1).i32(0).i32(0).u8(0).u8(0)
                .i32(2).bool(True).bool(False)
                .getvalue()
            )
            raw_resp = misc_play_data.handle_misc_play_opcode(889, req)
            msg = _decode_class(codec.FastBufReader(codec.parse_frame(raw_resp).payload), 'S2C_DuplicateSmash')
            self.assertEqual(msg['ticket']['entry'], 936)
            self.assertEqual(msg['ticket']['num'], 18)
            self.assertEqual(msg['ticket']['diff'], -2)
            self.assertEqual(msg['phyForce'], 96)  # 120 - 12 * 2
            expected_elite = set(battle_data.TRENCH_DROPS.get((1, 0), [818, 732]))
            for br in msg['reward']:
                self.assertGreaterEqual(len(br['items']), 1)
                for it in br['items']:
                    self.assertIn(it['entry'], expected_elite)


if __name__ == '__main__':
    unittest.main()
