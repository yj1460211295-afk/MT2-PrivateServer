"""阵型保存、战力计算与助战玩家列表协议单元测试。"""
import copy
import json
import os
import struct
import sys
import unittest
from unittest import mock

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

import battle_data
import codec
import formation_data


def _load_schema() -> dict:
    path = os.path.join(SERVER_DIR, 'fastbuf_schema.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _read_value(r: codec.FastBufReader, ftype: str, schema: dict, enums: set, classes: dict):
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
        return [_read_value(r, inner, schema, enums, classes) for _ in range(cnt)]
    if ftype.endswith('[]'):
        cnt = r.i16()
        inner = ftype[:-2].strip()
        return [_read_value(r, inner, schema, enums, classes) for _ in range(cnt)]
    cname = ftype if ftype in classes else ftype.split('.')[-1]
    if cname in classes:
        return _decode_class(r, cname, schema, enums, classes)
    ename = ftype if ftype in enums else ftype.split('.')[-1]
    if ename in enums:
        return r.i32()
    raise ValueError(f'Unsupported FastBuf type: {ftype}')


def _decode_class(r: codec.FastBufReader, class_name: str, schema: dict,
                  enums: set = None, classes: dict = None) -> dict:
    if enums is None:
        enums = set(schema['enums'])
    if classes is None:
        classes = schema['classes']
    out = {}
    for ftype, fname in classes[class_name]:
        out[fname] = _read_value(r, ftype, schema, enums, classes)
    return out


def _write_session(w: codec.FastBufWriter, userid: int = 10001) -> None:
    w.i64(userid)
    w.i32(1)
    w.i32(1)


class TestFormationProtocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = _load_schema()

    def setUp(self) -> None:
        self.state = {
            'level': 15,
            'cards': {
                '1001': {'level': 10, 'curExp': 0, 'starLv': 2, 'quality': 2, 'skills': [5, 5, 5, 5]},
                '1002': {'level': 8, 'curExp': 0, 'starLv': 1, 'quality': 1, 'skills': [3, 3, 3, 3]},
                '1003': {'level': 12, 'curExp': 0, 'starLv': 3, 'quality': 2, 'skills': [6, 6, 6, 6]},
                '1004': {'level': 6, 'curExp': 0, 'starLv': 1, 'quality': 1, 'skills': [2, 2, 2, 2]},
                '1005': {'level': 14, 'curExp': 0, 'starLv': 3, 'quality': 3, 'skills': [8, 8, 8, 8]},
                '1006': {'level': 1, 'curExp': 0, 'starLv': 1, 'quality': 1, 'skills': [1, 1, 1, 1]},
            },
        }
        self.p_state = mock.patch.object(battle_data, 'PROGRESS_STATE', self.state)
        self.p_save = mock.patch.object(battle_data, 'save_progress')
        self.p_state.start()
        self.mock_save = self.p_save.start()

    def tearDown(self) -> None:
        self.p_save.stop()
        self.p_state.stop()

    def _decode_s2c(self, raw_frame: bytes, expected_opcode: int, class_name: str) -> dict:
        self.assertIsNotNone(raw_frame)
        frame = codec.parse_frame(raw_frame)
        self.assertEqual(frame.opcode, expected_opcode)
        r = codec.FastBufReader(frame.payload)
        decoded = _decode_class(r, class_name, self.schema)
        self.assertEqual(r.pos, len(frame.payload), f'Unconsumed trailing bytes in {class_name}')
        return decoded

    def test_unknown_opcode_returns_none(self) -> None:
        self.assertIsNone(formation_data.handle_formation_opcode(999999, b''))

    def test_cal_power_calculates_real_power_and_scales(self) -> None:
        w = codec.FastBufWriter()
        _write_session(w)
        w.bool(True)
        w.i32(0)  # BattleFormationType_Normal
        cids = [1001, 1003, 1005, 0, 999999]
        w.i16(len(cids))
        for cid in cids:
            w.i64(cid)
        w.i64(0)  # petUid

        resp = formation_data.handle_formation_opcode(1041, bytes(w.buf))
        data = self._decode_s2c(resp, 1042, 'S2C_CalPower')
        self.assertEqual(data['result'], 0)
        self.assertTrue(data['needTeamPower'])
        self.assertEqual(data['formationType'], 0)
        self.assertEqual(data['cardIdList'], cids)
        powers = data['cardPowerList']
        self.assertEqual(len(powers), len(cids))
        self.assertGreater(powers[0], 0)
        self.assertGreater(powers[2], powers[0])  # 1005 等级/星级/品质高于 1001
        self.assertEqual(powers[3], 0)
        self.assertEqual(powers[4], 0)
        self.assertEqual(data['teamPower'], sum(powers))

        # 提升 1001 等级与星级后战力应明显上涨
        old_p = powers[0]
        self.state['cards']['1001']['level'] = 25
        self.state['cards']['1001']['starLv'] = 4
        resp2 = formation_data.handle_formation_opcode(1041, bytes(w.buf))
        data2 = self._decode_s2c(resp2, 1042, 'S2C_CalPower')
        self.assertGreater(data2['cardPowerList'][0], old_p)

    def test_cal_power_empty_list_falls_back_to_formation_and_pet_bonus(self) -> None:
        w = codec.FastBufWriter()
        _write_session(w)
        w.bool(True)
        w.i32(0)
        w.i16(0)
        w.i64(7001)  # petUid > 0

        resp = formation_data.handle_formation_opcode(1041, bytes(w.buf))
        data = self._decode_s2c(resp, 1042, 'S2C_CalPower')
        self.assertEqual(len(data['cardIdList']), 5)
        self.assertEqual(data['teamPower'], sum(data['cardPowerList']) + 300)
        self.assertGreater(data['teamPower'], 0)

    def test_get_battle_formation_defaults_to_top_5_and_persists(self) -> None:
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(1)  # BattleFormationType_Arena

        resp = formation_data.handle_formation_opcode(89, bytes(w.buf))
        data = self._decode_s2c(resp, 96, 'S2C_GetBattleFormation')
        self.assertEqual(data['result'], 0)
        fmt = data['formation']
        self.assertEqual(fmt['type'], 1)
        # 6张卡中最弱的 1006 应被排除，前5强入选，且最强 1005 为第一张（默认队长）
        self.assertEqual(len(fmt['card_id']), 5)
        self.assertNotIn(1006, fmt['card_id'])
        self.assertEqual(fmt['card_id'][0], 1005)
        self.assertEqual(fmt['captain_id'], 1005)
        self.mock_save.assert_called()

    def test_set_battle_member_and_commander_persist(self) -> None:
        # 1. 设置成员列表
        w_mem = codec.FastBufWriter()
        _write_session(w_mem)
        w_mem.i32(0)
        members = [1002, 1004, 1006, 0, 0]
        w_mem.i16(len(members))
        for cid in members:
            w_mem.i64(cid)

        resp_mem = formation_data.handle_formation_opcode(103, bytes(w_mem.buf))
        data_mem = self._decode_s2c(resp_mem, 104, 'S2C_SetBattleMember')
        self.assertEqual(data_mem['result'], 0)
        self.assertEqual(data_mem['formation']['card_id'], members)
        self.assertEqual(data_mem['formation']['captain_id'], 1002)

        # 2. 切换队长为 1004
        w_cmd = codec.FastBufWriter()
        _write_session(w_cmd)
        w_cmd.i32(0)
        w_cmd.i64(1004)

        resp_cmd = formation_data.handle_formation_opcode(101, bytes(w_cmd.buf))
        data_cmd = self._decode_s2c(resp_cmd, 102, 'S2C_SetBattleCommander')
        self.assertEqual(data_cmd['result'], 0)
        self.assertEqual(data_cmd['formation']['captain_id'], 1004)
        self.assertEqual(data_cmd['formation']['card_id'], members)

        # 3. 再次读取阵型，应保持修改后的成员与队长
        w_get = codec.FastBufWriter()
        _write_session(w_get)
        w_get.i32(0)
        resp_get = formation_data.handle_formation_opcode(89, bytes(w_get.buf))
        data_get = self._decode_s2c(resp_get, 96, 'S2C_GetBattleFormation')
        self.assertEqual(data_get['formation']['card_id'], members)
        self.assertEqual(data_get['formation']['captain_id'], 1004)

    def test_get_assist_user_list_returns_realistic_npcs(self) -> None:
        w = codec.FastBufWriter()
        _write_session(w)

        resp = formation_data.handle_formation_opcode(71, bytes(w.buf))
        data = self._decode_s2c(resp, 72, 'S2C_GetAssistUserList')
        self.assertEqual(data['result'], 0)
        users = data['userList']
        self.assertGreaterEqual(len(users), 3)
        self.assertLessEqual(len(users), 5)
        for u in users:
            self.assertGreater(u['power'], 0)
            self.assertTrue(u['userInfo']['name'])
            self.assertGreater(u['userInfo']['level'], 0)
            self.assertGreater(u['userInfo']['leaderInfo']['cardInfo']['level'], 0)
            self.assertTrue(u['guild_name'])


if __name__ == '__main__':
    unittest.main()
