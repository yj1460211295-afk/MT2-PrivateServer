"""公会系统协议与状态持久化单元测试."""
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
import guild_data


def _load_schema() -> dict:
    with open(os.path.join(SERVER_DIR, 'fastbuf_schema.json'), 'r', encoding='utf-8') as f:
        return json.load(f)


_SCHEMA = _load_schema()


def _read_value(r: codec.FastBufReader, ftype: str):
    enums = set(_SCHEMA['enums'])
    classes = _SCHEMA['classes']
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
        return [_read_value(r, inner) for _ in range(cnt)]
    if ftype.endswith('[]'):
        cnt = r.i16()
        inner = ftype[:-2].strip()
        return [_read_value(r, inner) for _ in range(cnt)]
    cname = ftype if ftype in classes else ftype.split('.')[-1]
    if cname in classes:
        return _decode_class(r, cname)
    ename = ftype if ftype in enums else ftype.split('.')[-1]
    if ename in enums:
        return r.i32()
    raise ValueError('Unsupported type: %s' % ftype)


def _decode_class(r: codec.FastBufReader, class_name: str) -> dict:
    out = {}
    for ftype, fname in _SCHEMA['classes'][class_name]:
        out[fname] = _read_value(r, ftype)
    return out


def _decode_frame(raw: bytes, expected_opcode: int, class_name: str) -> dict:
    frame = codec.parse_frame(raw)
    assert frame.opcode == expected_opcode, f'expected opcode {expected_opcode}, got {frame.opcode}'
    r = codec.FastBufReader(frame.payload)
    parsed = _decode_class(r, class_name)
    assert r.pos == len(frame.payload), f'unconsumed bytes: {len(frame.payload) - r.pos}'
    return parsed


def _session_writer(userid: int = 10001, key: int = 123, seq: int = 1) -> codec.FastBufWriter:
    return codec.FastBufWriter().i64(userid).i32(key).i32(seq)


class GuildSystemTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        battle_data.PROGRESS_STATE.pop('guild', None)
        battle_data.PROGRESS_STATE['gold'] = 500000
        battle_data.PROGRESS_STATE['stone'] = 2000
        battle_data.PROGRESS_STATE['level'] = 20
        battle_data.PROGRESS_STATE['name'] = 'mt2crack1'
        battle_data.PROGRESS_STATE['items'] = {'700': 10}
        self._save_patcher = mock.patch.object(battle_data, 'save_progress')
        self._save_patcher.start()

    def tearDown(self):
        self._save_patcher.stop()
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_guild_data_req_no_guild_and_check_battle(self):
        raw = guild_data.handle_guild_opcode(821, _session_writer().getvalue())
        self.assertIsNotNone(raw)
        resp = _decode_frame(raw, 822, 'S2C_GuildDataReq')
        self.assertEqual(resp['result'], 0)
        self.assertEqual(resp['user_data']['guild_id'], 0)
        self.assertEqual(resp['user_data']['position'], guild_data.POS_INVALID)
        self.assertEqual(resp['member_data']['member'], [])

        battle_raw = guild_data.handle_guild_opcode(4402, _session_writer().getvalue())
        battle_resp = _decode_frame(battle_raw, 4403, 'S2C_CheckGuildBattle')
        self.assertEqual(battle_resp['result'], 0)
        self.assertEqual(battle_resp['status'], 0)

    def test_guild_list_and_search(self):
        req = _session_writer().u32(0).bool(False).getvalue()
        raw = guild_data.handle_guild_opcode(871, req)
        resp = _decode_frame(raw, 872, 'S2C_GuildListReq')
        self.assertEqual(resp['result'], 0)
        self.assertGreaterEqual(resp['num'], 4)
        self.assertEqual(len(resp['data']), resp['num'])
        names = [g['name'] for g in resp['data']]
        self.assertIn('菊爆大队', names)
        self.assertIn('迪奥布斯', names)

        # 搜索存在的公会
        search_raw = guild_data.handle_guild_opcode(869, _session_writer().i64(50001).getvalue())
        search_resp = _decode_frame(search_raw, 870, 'S2C_GuildSearch')
        self.assertEqual(search_resp['result'], 0)
        self.assertEqual(search_resp['data']['id'], 50001)
        self.assertEqual(search_resp['data']['name'], '菊爆大队')

        # 搜索不存在的公会
        miss_raw = guild_data.handle_guild_opcode(869, _session_writer().i64(999999).getvalue())
        miss_resp = _decode_frame(miss_raw, 870, 'S2C_GuildSearch')
        self.assertEqual(miss_resp['result'], guild_data.OP_GUILD_NOT_EXIST)

    def test_apply_join_member_list_and_quit(self):
        apply_raw = guild_data.handle_guild_opcode(837, _session_writer().i64(50001).getvalue())
        apply_resp = _decode_frame(apply_raw, 838, 'S2C_GuildApply')
        self.assertEqual(apply_resp['result'], 0)
        self.assertEqual(apply_resp['data']['id'], 50001)
        self.assertEqual(apply_resp['user_data']['guild_id'], 50001)
        self.assertEqual(apply_resp['user_data']['position'], guild_data.POS_MEMBER)
        self.assertEqual(battle_data.PROGRESS_STATE['guild']['guild_id'], 50001)

        # 重复加入应失败
        dup_raw = guild_data.handle_guild_opcode(837, _session_writer().i64(50002).getvalue())
        dup_resp = _decode_frame(dup_raw, 838, 'S2C_GuildApply')
        self.assertEqual(dup_resp['result'], guild_data.OP_GUILD_ALREADY)

        # 成员列表应包含玩家本人与 NPC 成员
        mem_raw = guild_data.handle_guild_opcode(5479, _session_writer().i64(0).getvalue())
        mem_resp = _decode_frame(mem_raw, 5480, 'S2C_GuildMemberList')
        self.assertEqual(mem_resp['result'], 0)
        member_ids = [m['userInfo']['id'] for m in mem_resp['data']['member']]
        self.assertIn(10001, member_ids)
        self.assertIn(20001, member_ids)

        # 退出公会
        quit_raw = guild_data.handle_guild_opcode(851, _session_writer().getvalue())
        quit_resp = _decode_frame(quit_raw, 852, 'S2C_GuildQuit')
        self.assertEqual(quit_resp['result'], 0)
        self.assertEqual(quit_resp['user_data']['guild_id'], 0)
        self.assertEqual(quit_resp['user_data']['position'], guild_data.POS_INVALID)

    def test_create_manage_upgrade_and_dismiss(self):
        # 与 NPC 公会重名创建应拒绝
        dup_npc_req = _session_writer().string('菊爆大队').i32(guild_data.COST_GOLD).i32(0).i32(1).i32(1).getvalue()
        dup_npc_resp = _decode_frame(guild_data.handle_guild_opcode(823, dup_npc_req), 824, 'S2C_GuildCreate')
        self.assertEqual(dup_npc_resp['result'], guild_data.OP_GUILD_NAME_EXIST)

        req = _session_writer().string('艾泽拉斯之光').i32(guild_data.COST_GOLD).i32(0).i32(1).i32(5).getvalue()
        create_raw = guild_data.handle_guild_opcode(823, req)
        create_resp = _decode_frame(create_raw, 824, 'S2C_GuildCreate')
        self.assertEqual(create_resp['result'], 0)
        gid = create_resp['data']['id']
        self.assertGreaterEqual(gid, 60001)
        self.assertEqual(create_resp['data']['name'], '艾泽拉斯之光')
        self.assertEqual(create_resp['user_data']['position'], guild_data.POS_CHAIRMAN)
        self.assertEqual(create_resp['gold'], 500000 - guild_data.CREATE_COST_GOLD)

        # 已在公会中再次创建应返回 OP_GUILD_ALREADY
        dup_req = _session_writer().string('另一个公会').i32(guild_data.COST_GOLD).i32(0).i32(1).i32(5).getvalue()
        dup_resp = _decode_frame(guild_data.handle_guild_opcode(823, dup_req), 824, 'S2C_GuildCreate')
        self.assertEqual(dup_resp['result'], guild_data.OP_GUILD_ALREADY)

        # 修改公告
        notice_req = _session_writer().string('新公告：周六开荒').i32(0).i32(5).getvalue()
        notice_resp = _decode_frame(guild_data.handle_guild_opcode(857, notice_req), 864, 'S2C_GuildSetNoitce')
        self.assertEqual(notice_resp['result'], 0)
        self.assertEqual(notice_resp['data']['notice'], '新公告：周六开荒')
        self.assertEqual(notice_resp['data']['apply_level'], 5)

        # 升级建筑 & 科技
        bld_resp = _decode_frame(guild_data.handle_guild_opcode(865, _session_writer().i32(1).getvalue()), 866, 'S2C_GuildBuildLevelup')
        self.assertEqual(bld_resp['data']['hall_level'], 2)
        buff_resp = _decode_frame(guild_data.handle_guild_opcode(1029, _session_writer().i32(101).getvalue()), 1030, 'S2C_GuildBuffLevelUp')
        self.assertEqual(buff_resp['data']['tech'], [{'entry': 101, 'level': 1}])

        # 解散公会
        dismiss_resp = _decode_frame(guild_data.handle_guild_opcode(855, _session_writer().getvalue()), 856, 'S2C_GuildDismiss')
        self.assertEqual(dismiss_resp['result'], 0)
        self.assertEqual(dismiss_resp['user_data']['guild_id'], 0)
        self.assertIsNone(guild_data.get_guild_by_id(gid))

    def test_contribute_shop_and_dup_info(self):
        # 加入 NPC 公会
        guild_data.handle_guild_opcode(837, _session_writer().i64(50002).getvalue())

        # 经典捐献 2 次
        c_resp = _decode_frame(guild_data.handle_guild_opcode(825, _session_writer().i32(2).getvalue()), 832, 'S2C_GuildContribute')
        self.assertEqual(c_resp['result'], 0)
        self.assertEqual(c_resp['user_data']['contribution'], 200)
        self.assertEqual(c_resp['gold'], 500000 - 20000)

        # 新版钻石捐献
        cn_resp = _decode_frame(guild_data.handle_guild_opcode(4248, _session_writer().i32(1).i32(1).getvalue()), 4249, 'S2C_GuildContributeNew')
        self.assertEqual(cn_resp['result'], 0)
        self.assertEqual(cn_resp['memberData']['contribution'], 400)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 2000 - guild_data.CONTRIBUTE_STONE_COST)

        # 捐献记录
        rec_resp = _decode_frame(guild_data.handle_guild_opcode(4352, _session_writer().getvalue()), 4353, 'S2C_GuildContributeRecord')
        self.assertEqual(rec_resp['result'], 0)
        self.assertEqual(len(rec_resp['record']), 2)

        # 购买个人公会商店物品（700 价格 100，数量 +5）
        buy_resp = _decode_frame(guild_data.handle_guild_opcode(835, _session_writer().i32(700).getvalue()), 836, 'S2C_GuildBuyGoods')
        self.assertEqual(buy_resp['result'], 0)
        self.assertEqual(buy_resp['user_data']['contribution'], 300)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['700'], 15)

        # 个人公会商店货架 type 必须为 22 (ItemType_Item)，不能是 1 (ItemType_Card)
        for g in guild_data.DEFAULT_GUILD_GOODS:
            self.assertEqual(g['type'], 22)

        # 公会币商店列表 & 购买
        shop_info = _decode_frame(guild_data.handle_guild_opcode(21, _session_writer().getvalue()), 22, 'S2C_GuildCoinShopInfo')
        self.assertEqual(shop_info['result'], 0)
        self.assertEqual(len(shop_info['itemList']), len(guild_data.DEFAULT_COIN_SHOP_ITEMS))
        first_coin_cfg = guild_data.DEFAULT_COIN_SHOP_ITEMS[0]
        self.assertEqual(shop_info['itemList'][0]['entry'], first_coin_cfg['entry'])

        guild_data.ensure_guild_state()['guild_coin'] = 20000
        coin_buy = _decode_frame(
            guild_data.handle_guild_opcode(
                23,
                _session_writer().i32(first_coin_cfg['slot']).i32(first_coin_cfg['entry']).i32(first_coin_cfg['cost']).getvalue(),
            ),
            24,
            'S2C_GuildCoinShopBuy',
        )
        self.assertEqual(coin_buy['result'], 0)
        self.assertEqual(coin_buy['buyResult']['buyCount'], 1)
        self.assertEqual(coin_buy['buyResult']['shopEntry'], first_coin_cfg['entry'])
        goods_key = str(first_coin_cfg['goods_entry'])
        self.assertEqual(battle_data.PROGRESS_STATE['items'][goods_key], first_coin_cfg['stackCount'])

        # 公会副本信息
        dup_resp = _decode_frame(guild_data.handle_guild_opcode(1573, _session_writer().getvalue()), 1574, 'S2C_GetGuildDupInfo')
        self.assertEqual(dup_resp['result'], 0)
        self.assertEqual(len(dup_resp['guildDupStatusInfo']), 1)

    def test_unknown_opcode_returns_none(self):
        self.assertIsNone(guild_data.handle_guild_opcode(999999, b''))


if __name__ == '__main__':
    unittest.main()
