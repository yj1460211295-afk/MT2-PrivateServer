"""公会系统协议处理：公会列表、创建/加入/退出/解散、捐献、成员、建筑与科技、商店与副本信息."""
import copy
import os
import time
from typing import Any, Dict, List, Optional

import battle_data
import codec
import fastbuf_auto

DEFAULT_USER_ID = 10001

# OpResult 常用错误码（il2cpp/dump.cs OpResult）
OP_OK = 0
OP_ERR = 5
OP_NOT_ENOUGH_GOLD = 103
OP_GUILD_ALREADY = 4000
OP_GUILD_NOT_IN = 4001
OP_GUILD_NOT_ENOUGH_CONTRIBUTION = 4003
OP_GUILD_NOT_ENOUGH_POWER = 4005
OP_GUILD_NOT_EXIST = 4006
OP_GUILD_APPLICATION_NOT_EXIST = 4008
OP_GUILD_EXPEL_YOURSELF = 4009
OP_GUILD_NAME_EXIST = 4017
OP_GUILD_LEVEL_LIMIT = 4032
OP_NOT_ENOUGH_GUILD_COIN = 12633

# GuildPosition 枚举
POS_INVALID = -1
POS_MEMBER = 0
POS_CHAIRMAN = 1
POS_VICE_CHAIRMAN = 2

# CostType 枚举
COST_GIVEUP = 0
COST_GOLD = 1
COST_STONE = 2

# 创建/捐献消耗参数
CREATE_COST_GOLD = 50000
CREATE_COST_STONE = 300
CONTRIBUTE_GOLD_COST = 10000
CONTRIBUTE_STONE_COST = 50
REFRESH_GOODS_STONE_COST = 20

# 预设 4 个可加入 NPC 公会
NPC_GUILDS: List[Dict[str, Any]] = [
    {
        'id': 50001,
        'name': '菊爆大队',
        'notice': '每日捐献，公会副本全通，欢迎活跃玩家！',
        'announcement': '开荒团招募各路坦克奶妈！',
        'hall_level': 5,
        'warmill_level': 4,
        'shop_level': 4,
        'parkour_level': 3,
        'contribution': 125000,
        'cur_contribution': 42000,
        'contribution_of_day': 3600,
        'activity': 8500,
        'apply_type': 0,
        'apply_level': 1,
        'icon': 1,
        'head_frame_entry': 2,
        'leader_id': 20001,
        'leader_name': '哀木涕本尊',
        'members': [
            {'id': 20001, 'name': '哀木涕本尊', 'level': 60, 'head_entry': 0, 'head_frame_entry': 3, 'position': POS_CHAIRMAN, 'contribution_of_day': 1200},
            {'id': 20002, 'name': '傻馒闪电链', 'level': 58, 'head_entry': 1, 'head_frame_entry': 2, 'position': POS_VICE_CHAIRMAN, 'contribution_of_day': 900},
            {'id': 20013, 'name': '大小姐治疗', 'level': 52, 'head_entry': 2, 'head_frame_entry': 1, 'position': POS_MEMBER, 'contribution_of_day': 600},
            {'id': 20014, 'name': '暗夜男冲锋', 'level': 48, 'head_entry': 5, 'head_frame_entry': 0, 'position': POS_MEMBER, 'contribution_of_day': 500},
            {'id': 20015, 'name': '神棍德战复', 'level': 45, 'head_entry': 0, 'head_frame_entry': 0, 'position': POS_MEMBER, 'contribution_of_day': 400},
        ],
    },
    {
        'id': 50002,
        'name': '迪奥布斯',
        'notice': '团结友爱，每天记得打公会Boss！',
        'announcement': '全员备战公会战！',
        'hall_level': 4,
        'warmill_level': 3,
        'shop_level': 3,
        'parkour_level': 2,
        'contribution': 84000,
        'cur_contribution': 26000,
        'contribution_of_day': 2400,
        'activity': 6200,
        'apply_type': 0,
        'apply_level': 1,
        'icon': 2,
        'head_frame_entry': 1,
        'leader_id': 20003,
        'leader_name': '劣人精准射',
        'members': [
            {'id': 20003, 'name': '劣人精准射', 'level': 55, 'head_entry': 3, 'head_frame_entry': 2, 'position': POS_CHAIRMAN, 'contribution_of_day': 1000},
            {'id': 20007, 'name': '呆贼潜行中', 'level': 42, 'head_entry': 7, 'head_frame_entry': 0, 'position': POS_VICE_CHAIRMAN, 'contribution_of_day': 700},
            {'id': 20016, 'name': '美屡射击', 'level': 40, 'head_entry': 3, 'head_frame_entry': 0, 'position': POS_MEMBER, 'contribution_of_day': 400},
            {'id': 20017, 'name': '血精灵法师', 'level': 38, 'head_entry': 4, 'head_frame_entry': 0, 'position': POS_MEMBER, 'contribution_of_day': 300},
        ],
    },
    {
        'id': 50003,
        'name': '银色黎明',
        'notice': '休闲养老公会，有奶有T，来者不拒。',
        'announcement': '每日轻松拿贡献换碎片。',
        'hall_level': 3,
        'warmill_level': 2,
        'shop_level': 3,
        'parkour_level': 2,
        'contribution': 52000,
        'cur_contribution': 15000,
        'contribution_of_day': 1500,
        'activity': 4100,
        'apply_type': 0,
        'apply_level': 1,
        'icon': 3,
        'head_frame_entry': 1,
        'leader_id': 20004,
        'leader_name': '沐丝小天使',
        'members': [
            {'id': 20004, 'name': '沐丝小天使', 'level': 52, 'head_entry': 6, 'head_frame_entry': 1, 'position': POS_CHAIRMAN, 'contribution_of_day': 800},
            {'id': 20005, 'name': '大小姐驾到', 'level': 49, 'head_entry': 2, 'head_frame_entry': 1, 'position': POS_VICE_CHAIRMAN, 'contribution_of_day': 500},
            {'id': 20018, 'name': '圣光大叔', 'level': 36, 'head_entry': 0, 'head_frame_entry': 0, 'position': POS_MEMBER, 'contribution_of_day': 200},
        ],
    },
    {
        'id': 50004,
        'name': '肯瑞托议会',
        'notice': '奥术研究协会，萌新友好，自由加入。',
        'announcement': '新成员报到领取公会福利！',
        'hall_level': 2,
        'warmill_level': 1,
        'shop_level': 2,
        'parkour_level': 1,
        'contribution': 23000,
        'cur_contribution': 8000,
        'contribution_of_day': 900,
        'activity': 2200,
        'apply_type': 0,
        'apply_level': 1,
        'icon': 4,
        'head_frame_entry': 0,
        'leader_id': 20006,
        'leader_name': '方砖叔奥爆',
        'members': [
            {'id': 20006, 'name': '方砖叔奥爆', 'level': 45, 'head_entry': 4, 'head_frame_entry': 1, 'position': POS_CHAIRMAN, 'contribution_of_day': 500},
            {'id': 20019, 'name': '发丝火球术', 'level': 30, 'head_entry': 4, 'head_frame_entry': 0, 'position': POS_MEMBER, 'contribution_of_day': 400},
        ],
    },
]

# 个人公会商店货架（UserGuildMemberData.goods）
# ItemType_Item = 22（不能填 1=ItemType_Card，否则客户端按卡牌查表 NRE）
DEFAULT_GUILD_GOODS: List[Dict[str, Any]] = [
    {'type': 22, 'item_entry': 700, 'item_param': 5, 'item_price': 100, 'item_param_ex': 0},   # 魔法泉水 x5
    {'type': 22, 'item_entry': 703, 'item_param': 5, 'item_price': 200, 'item_param_ex': 0},   # 万能碎片 x5
    {'type': 22, 'item_entry': 704, 'item_param': 5, 'item_price': 150, 'item_param_ex': 0},   # 碎片-哀木涕 x5
    {'type': 22, 'item_entry': 936, 'item_param': 10, 'item_price': 80, 'item_param_ex': 0},   # 扫荡券 x10
]

# 公会币商店 fallback（对应 guildcoin_shop_config.tsv.bytes 的真实 entry 与 goods_entry）
_FALLBACK_COIN_SHOP_ITEMS: List[Dict[str, Any]] = [
    {'slot': 0, 'entry': 0, 'goods_entry': 773, 'stackCount': 20, 'buyLimit': 99, 'cost': 13000},   # 小金龙Ⅴ
    {'slot': 1, 'entry': 1, 'goods_entry': 702, 'stackCount': 5, 'buyLimit': 99, 'cost': 12500},    # 魔法奶酪
    {'slot': 2, 'entry': 2, 'goods_entry': 3065, 'stackCount': 5, 'buyLimit': 5, 'cost': 17000},    # 自选全系蓝材料包
    {'slot': 3, 'entry': 3, 'goods_entry': 3073, 'stackCount': 4, 'buyLimit': 5, 'cost': 13600},    # 自选全系蓝+1材料包
    {'slot': 4, 'entry': 4, 'goods_entry': 3081, 'stackCount': 3, 'buyLimit': 5, 'cost': 22500},    # 自选全系紫材料包
]


def _load_coin_shop_items() -> List[Dict[str, Any]]:
    path = os.path.join(battle_data._TSV_DIR, 'guildcoin_shop_config.tsv.bytes')
    if not os.path.exists(path):
        return [dict(x) for x in _FALLBACK_COIN_SHOP_ITEMS]
    items: List[Dict[str, Any]] = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for idx, line in enumerate(f):
            if idx == 0:
                continue
            c = line.rstrip('\r\n').split('\t')
            if len(c) < 10:
                continue
            if not (c[0].isdigit() and c[2].isdigit()):
                continue
            items.append({
                'slot': len(items),
                'entry': int(c[0]),
                'goods_entry': int(c[2]),
                'stackCount': max(1, int(c[4]) if c[4].isdigit() else 1),
                'buyLimit': max(1, int(c[6]) if c[6].isdigit() else 5),
                'cost': max(1, int(c[9]) if c[9].isdigit() else 100),
            })
            if len(items) >= 8:
                break
    return items or [dict(x) for x in _FALLBACK_COIN_SHOP_ITEMS]


DEFAULT_COIN_SHOP_ITEMS: List[Dict[str, Any]] = _load_coin_shop_items()

# 公会副本预设状态
DEFAULT_GUILD_DUPS: List[Dict[str, Any]] = [
    {
        'guildDupEntry': 1,
        'status': 1,
        'damage_amount': 0,
        'total_hp_amount': 500000,
        'start_time': 0,
        'end_time': 0,
        'finish_time': 0,
        'remain_times': 2,
        'dropItems': {'itemList': []},
        'selfDamage': 0,
        'bResetDamage': False,
        'getGoldNum': 0,
    },
]


def _skip_session(payload: bytes) -> Optional[codec.FastBufReader]:
    """跳过 16 字节 Session 头（userid: i64, key: i32, protocolKey: i32）."""
    if len(payload) < 16:
        return None
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    return r


def _pack_auto(s2c_opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(class_name, overrides)
    return codec.Frame(opcode=s2c_opcode, payload=payload).pack()


def ensure_guild_state() -> Dict[str, Any]:
    """确保 PROGRESS_STATE['guild'] 存在并补齐默认字段."""
    st = battle_data.PROGRESS_STATE
    g = st.get('guild')
    if not isinstance(g, dict):
        g = {}
        st['guild'] = g
    g.setdefault('guild_id', 0)
    g.setdefault('position', POS_INVALID)
    g.setdefault('contribution', 0)
    g.setdefault('contribution_of_day', 0)
    g.setdefault('contribute_times', 0)
    g.setdefault('gold_contribute_of_day', 0)
    g.setdefault('token_contribute_of_day', 0)
    g.setdefault('guild_coin', 1000)
    g.setdefault('refresh_shop_times', 0)
    g.setdefault('tech', 0)
    g.setdefault('bufftimes', 0)
    g.setdefault('next_guild_id', 60001)
    g.setdefault('custom_guilds', {})
    g.setdefault('npc_overrides', {})
    g.setdefault('contribute_records', [])
    g.setdefault('coin_shop_bought', {})
    g.setdefault('applications', [])
    return g


def _player_brief_user(gstate: Dict[str, Any]) -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    now = int(time.time())
    return {
        'id': DEFAULT_USER_ID,
        'name': str(st.get('name', 'mt2crack1')),
        'level': int(st.get('level', 1)),
        'faction': 0,
        'lastOnlineTime': now,
        'titleEntry': int(st.get('titleEntry', 0)),
        'head_entry': int(st.get('headEntry', 1)),
        'head_frame_entry': int(st.get('headFrameEntry', 0)),
        'contribution_of_day': int(gstate.get('contribution_of_day', 0)),
        'redpackage_num': 0,
        'redpackage_isdraw': False,
        'contribution_of_day_reach_max_time': 0,
    }


def _merge_npc_guild(tpl: Dict[str, Any], gstate: Dict[str, Any]) -> Dict[str, Any]:
    guild = copy.deepcopy(tpl)
    ov = gstate.get('npc_overrides', {}).get(str(guild['id']))
    if isinstance(ov, dict):
        for k, v in ov.items():
            if k != 'members':
                guild[k] = copy.deepcopy(v)
    return guild


def get_all_guilds() -> List[Dict[str, Any]]:
    """返回所有可见公会（NPC 公会 + 玩家自建公会）."""
    gstate = ensure_guild_state()
    guilds: List[Dict[str, Any]] = []
    for tpl in NPC_GUILDS:
        guilds.append(_merge_npc_guild(tpl, gstate))
    for cg in gstate.get('custom_guilds', {}).values():
        if isinstance(cg, dict) and cg.get('id'):
            guilds.append(copy.deepcopy(cg))
    return guilds


def get_guild_by_id(guild_id: int) -> Optional[Dict[str, Any]]:
    if guild_id <= 0:
        return None
    for g in get_all_guilds():
        if int(g['id']) == int(guild_id):
            return g
    return None


def _save_guild_mutable(guild: Dict[str, Any], gstate: Dict[str, Any]) -> None:
    """将对公会的修改持久化到 custom_guilds 或 npc_overrides."""
    gid_str = str(guild['id'])
    if gid_str in gstate.get('custom_guilds', {}):
        gstate['custom_guilds'][gid_str] = guild
    else:
        gstate.setdefault('npc_overrides', {})[gid_str] = {
            k: v for k, v in guild.items() if k != 'members'
        }


def build_guild_member_list(guild_id: int) -> List[Dict[str, Any]]:
    """构造指定公会的 GuildMember 列表（含 NPC 成员与当前玩家）."""
    guild = get_guild_by_id(guild_id)
    if guild is None:
        return []
    gstate = ensure_guild_state()
    now = int(time.time())
    members: List[Dict[str, Any]] = []
    seen_ids = set()
    for m in guild.get('members', []):
        uid = int(m.get('id', 0))
        if uid == DEFAULT_USER_ID:
            continue
        seen_ids.add(uid)
        members.append({
            'userInfo': {
                'id': uid,
                'name': str(m.get('name', '成员')),
                'level': int(m.get('level', 1)),
                'faction': 0,
                'lastOnlineTime': now,
                'titleEntry': 0,
                'head_entry': int(m.get('head_entry', 1)),
                'head_frame_entry': int(m.get('head_frame_entry', 0)),
                'contribution_of_day': int(m.get('contribution_of_day', 0)),
                'redpackage_num': 0,
                'redpackage_isdraw': False,
                'contribution_of_day_reach_max_time': 0,
            },
            'position': int(m.get('position', POS_MEMBER)),
        })
    if int(gstate.get('guild_id', 0)) == int(guild_id) and DEFAULT_USER_ID not in seen_ids:
        pos = int(gstate.get('position', POS_MEMBER))
        if pos < 0:
            pos = POS_MEMBER
        members.append({
            'userInfo': _player_brief_user(gstate),
            'position': pos,
        })
    return members


def build_guild_data_dict(guild: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if guild is None:
        return {}
    return {
        'id': int(guild['id']),
        'name': str(guild.get('name', '')),
        'notice': str(guild.get('notice', '')),
        'announcement': str(guild.get('announcement', '')),
        'contribution': int(guild.get('contribution', 0)),
        'cur_contribution': int(guild.get('cur_contribution', 0)),
        'contribution_of_day': int(guild.get('contribution_of_day', 0)),
        'activity': int(guild.get('activity', 0)),
        'apply_type': int(guild.get('apply_type', 0)),
        'apply_level': int(guild.get('apply_level', 1)),
        'icon': int(guild.get('icon', 1)),
        'dupEnergy': int(guild.get('dupEnergy', 100)),
        'accuse_time': 0,
        'accuse_vote': 0,
        'hall_level': int(guild.get('hall_level', 1)),
        'warmill_level': int(guild.get('warmill_level', 1)),
        'shop_level': int(guild.get('shop_level', 1)),
        'parkour_level': int(guild.get('parkour_level', 1)),
        'tech': list(guild.get('tech', [])),
        'rename_times': int(guild.get('rename_times', 0)),
        'guild_coin': int(guild.get('guild_coin', 0)),
        'guild_day_enery': int(guild.get('guild_day_enery', 100)),
        'max_guild_day_enery': int(guild.get('max_guild_day_enery', 1000)),
        'free_modify_icon': bool(guild.get('free_modify_icon', True)),
    }


def build_brief_guild_dict(guild: Dict[str, Any]) -> Dict[str, Any]:
    members = build_guild_member_list(int(guild['id']))
    return {
        'id': int(guild['id']),
        'name': str(guild.get('name', '')),
        'notice': str(guild.get('notice', '')),
        'announcement': str(guild.get('announcement', '')),
        'num': len(members),
        'level': int(guild.get('hall_level', 1)),
        'apply_type': int(guild.get('apply_type', 0)),
        'apply_level': int(guild.get('apply_level', 1)),
        'icon': int(guild.get('icon', 1)),
        'head_frame_entry': int(guild.get('head_frame_entry', 0)),
        'today_contribution': int(guild.get('contribution_of_day', 0)),
    }


def build_user_guild_member_dict(gstate: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'guild_id': int(gstate.get('guild_id', 0)),
        'position': int(gstate.get('position', POS_INVALID)),
        'contribution': int(gstate.get('contribution', 0)),
        'contribution_of_day': int(gstate.get('contribution_of_day', 0)),
        'tech': int(gstate.get('tech', 0)),
        'bufftimes': int(gstate.get('bufftimes', 0)),
        'contribute_times': int(gstate.get('contribute_times', 0)),
        'goods': {'itemList': copy.deepcopy(DEFAULT_GUILD_GOODS)},
        'refresh_shop_times': int(gstate.get('refresh_shop_times', 0)),
        'dupenergy_phy_of_day': 0,
        'parkour_times': 0,
        'parkour_star': {'star': []},
        'parkour_reset_times': 0,
        'parkour_revive_times': 0,
        'accuse_vote_time': 0,
        'gold_contribute_of_day': int(gstate.get('gold_contribute_of_day', 0)),
        'token_contribute_of_day': int(gstate.get('token_contribute_of_day', 0)),
        'guildgoldcd': 0,
        'exit_check_guild_times': 0,
        'outland_extend_stemp': 0,
        'time': int(time.time()),
        'next_dup_open_time': 0,
    }


def _add_item_to_bag(entry: int, count: int) -> None:
    items = battle_data.PROGRESS_STATE.setdefault('items', {})
    k = str(entry)
    items[k] = int(items.get(k, 0)) + count


# ---------------------------------------------------------------- handlers

def build_s2c_guild_data_req() -> bytes:
    """处理 C2S_GUILDDATAREQ(821)."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None and gid != 0:
        gstate['guild_id'] = 0
        gstate['position'] = POS_INVALID
        gid = 0
    members = build_guild_member_list(gid) if guild else []
    return _pack_auto(822, 'S2C_GuildDataReq', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'member_data': {'member': members},
        'user_data': build_user_guild_member_dict(gstate),
        'guild_battle': {'guild_battle_status': 0, 'guild_battle_starttime': 0, 'guild_battle_endtime': 0},
    })


def build_s2c_guild_list_req(payload: bytes) -> bytes:
    """处理 C2S_GUILDLISTREQ(871)：返回可加入公会列表."""
    bias = 0
    is_filter = False
    r = _skip_session(payload)
    if r is not None:
        try:
            if len(payload) - r.pos >= 4:
                bias = r.u32()
            if len(payload) - r.pos >= 1:
                is_filter = r.bool()
        except ValueError:
            pass
    player_lv = int(battle_data.PROGRESS_STATE.get('level', 1))
    guilds = get_all_guilds()
    if is_filter:
        guilds = [g for g in guilds if int(g.get('apply_level', 1)) <= player_lv]
    briefs = [build_brief_guild_dict(g) for g in guilds]
    sliced = briefs[bias:bias + 20] if bias < len(briefs) else []
    return _pack_auto(872, 'S2C_GuildListReq', {
        'result': OP_OK,
        'data': sliced,
        'num': len(briefs),
        'bias': bias,
        'is_filter': is_filter,
    })


def build_s2c_check_guild_battle() -> bytes:
    """处理 C2S_CHECKGUILDBATTLE(4402)."""
    return _pack_auto(4403, 'S2C_CheckGuildBattle', {
        'result': OP_OK,
        'status': 0,
        'fcm_remind_flag': 0,
    })


def build_s2c_guild_create(payload: bytes) -> bytes:
    """处理 C2S_GUILDCREATE(823)：创建玩家公会并持久化."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    name = '新公会'
    cost_type = COST_GOLD
    apply_type = 0
    apply_level = 1
    head_icon = 1

    r = _skip_session(payload)
    if r is not None:
        try:
            name = r.string() or name
            cost_type = r.i32()
            apply_type = r.i32()
            apply_level = max(1, r.i32())
            head_icon = r.i32()
        except ValueError:
            pass

    if int(gstate.get('guild_id', 0)) > 0 and get_guild_by_id(int(gstate['guild_id'])) is not None:
        return _pack_auto(824, 'S2C_GuildCreate', {
            'result': OP_GUILD_ALREADY,
            'stone': int(st.get('stone', 0)),
            'gold': int(st.get('gold', 0)),
        })

    if any(g.get('name') == name for g in get_all_guilds()):
        return _pack_auto(824, 'S2C_GuildCreate', {
            'result': OP_GUILD_NAME_EXIST,
            'stone': int(st.get('stone', 0)),
            'gold': int(st.get('gold', 0)),
        })

    gold = int(st.get('gold', 0))
    stone = int(st.get('stone', 0))
    if cost_type == COST_STONE:
        if stone < CREATE_COST_STONE:
            return _pack_auto(824, 'S2C_GuildCreate', {'result': OP_ERR, 'stone': stone, 'gold': gold})
        st['stone'] = stone - CREATE_COST_STONE
    else:
        if gold < CREATE_COST_GOLD:
            return _pack_auto(824, 'S2C_GuildCreate', {'result': OP_NOT_ENOUGH_GOLD, 'stone': stone, 'gold': gold})
        st['gold'] = gold - CREATE_COST_GOLD

    new_gid = int(gstate.get('next_guild_id', 60001))
    gstate['next_guild_id'] = new_gid + 1
    new_guild = {
        'id': new_gid,
        'name': name,
        'notice': '欢迎加入本公会！',
        'announcement': '',
        'hall_level': 1,
        'warmill_level': 1,
        'shop_level': 1,
        'parkour_level': 1,
        'contribution': 0,
        'cur_contribution': 0,
        'contribution_of_day': 0,
        'activity': 0,
        'apply_type': apply_type,
        'apply_level': apply_level,
        'icon': head_icon,
        'head_frame_entry': 0,
        'leader_id': DEFAULT_USER_ID,
        'leader_name': str(st.get('name', 'mt2crack1')),
        'members': [],
        'tech': [],
    }
    gstate['custom_guilds'][str(new_gid)] = new_guild
    gstate['guild_id'] = new_gid
    gstate['position'] = POS_CHAIRMAN
    battle_data.save_progress(st)

    members = build_guild_member_list(new_gid)
    return _pack_auto(824, 'S2C_GuildCreate', {
        'result': OP_OK,
        'data': build_guild_data_dict(new_guild),
        'member_data': {'member': members},
        'user_data': build_user_guild_member_dict(gstate),
        'stone': int(st.get('stone', 0)),
        'gold': int(st.get('gold', 0)),
    })


def build_s2c_guild_apply(payload: bytes) -> bytes:
    """处理 C2S_GUILDAPPLY(837)：申请/加入公会."""
    gstate = ensure_guild_state()
    guild_id = 0
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 8:
        guild_id = r.i64()

    if int(gstate.get('guild_id', 0)) > 0 and get_guild_by_id(int(gstate['guild_id'])) is not None:
        return _pack_auto(838, 'S2C_GuildApply', {'result': OP_GUILD_ALREADY})

    guild = get_guild_by_id(guild_id)
    if guild is None:
        return _pack_auto(838, 'S2C_GuildApply', {'result': OP_GUILD_NOT_EXIST})

    player_lv = int(battle_data.PROGRESS_STATE.get('level', 1))
    if player_lv < int(guild.get('apply_level', 1)):
        return _pack_auto(838, 'S2C_GuildApply', {'result': OP_GUILD_LEVEL_LIMIT})

    gstate['guild_id'] = int(guild['id'])
    gstate['position'] = POS_MEMBER
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack_auto(838, 'S2C_GuildApply', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'user_data': build_user_guild_member_dict(gstate),
        'member_data': {'member': build_guild_member_list(int(guild['id']))},
    })


def build_s2c_guild_quit() -> bytes:
    """处理 C2S_GUILDQUIT(851)：退出当前公会."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    if gid <= 0:
        return _pack_auto(852, 'S2C_GuildQuit', {
            'result': OP_GUILD_NOT_IN,
            'user_data': build_user_guild_member_dict(gstate),
        })

    if str(gid) in gstate.get('custom_guilds', {}) and int(gstate.get('position', POS_MEMBER)) == POS_CHAIRMAN:
        gstate['custom_guilds'].pop(str(gid), None)

    gstate['guild_id'] = 0
    gstate['position'] = POS_INVALID
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(852, 'S2C_GuildQuit', {
        'result': OP_OK,
        'user_data': build_user_guild_member_dict(gstate),
    })


def build_s2c_guild_dismiss() -> bytes:
    """处理 C2S_GUILDDISMISS(855)：解散公会."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    if gid <= 0:
        return _pack_auto(856, 'S2C_GuildDismiss', {
            'result': OP_GUILD_NOT_IN,
            'user_data': build_user_guild_member_dict(gstate),
        })
    if int(gstate.get('position', POS_INVALID)) != POS_CHAIRMAN:
        return _pack_auto(856, 'S2C_GuildDismiss', {
            'result': OP_GUILD_NOT_ENOUGH_POWER,
            'user_data': build_user_guild_member_dict(gstate),
        })
    gstate.get('custom_guilds', {}).pop(str(gid), None)
    gstate['guild_id'] = 0
    gstate['position'] = POS_INVALID
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(856, 'S2C_GuildDismiss', {
        'result': OP_OK,
        'user_data': build_user_guild_member_dict(gstate),
    })


def build_s2c_guild_contribute(payload: bytes) -> bytes:
    """处理 C2S_GUILDCONTRIBUTE(825)：经典公会捐献."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(832, 'S2C_GuildContribute', {
            'result': OP_GUILD_NOT_IN,
            'stone': int(st.get('stone', 0)),
            'gold': int(st.get('gold', 0)),
        })

    times = 1
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        times = max(1, r.i32())

    cost_gold = CONTRIBUTE_GOLD_COST * times
    gold = int(st.get('gold', 0))
    if gold < cost_gold:
        return _pack_auto(832, 'S2C_GuildContribute', {
            'result': OP_NOT_ENOUGH_GOLD,
            'stone': int(st.get('stone', 0)),
            'gold': gold,
        })

    gain_contrib = 100 * times
    st['gold'] = gold - cost_gold
    gstate['contribution'] = int(gstate.get('contribution', 0)) + gain_contrib
    gstate['contribution_of_day'] = int(gstate.get('contribution_of_day', 0)) + gain_contrib
    gstate['contribute_times'] = int(gstate.get('contribute_times', 0)) + times
    gstate['gold_contribute_of_day'] = int(gstate.get('gold_contribute_of_day', 0)) + cost_gold
    gstate['guild_coin'] = int(gstate.get('guild_coin', 0)) + gain_contrib

    guild['contribution'] = int(guild.get('contribution', 0)) + gain_contrib
    guild['cur_contribution'] = int(guild.get('cur_contribution', 0)) + gain_contrib
    guild['contribution_of_day'] = int(guild.get('contribution_of_day', 0)) + gain_contrib
    _save_guild_mutable(guild, gstate)

    gstate.setdefault('contribute_records', []).insert(0, {
        'user_id': DEFAULT_USER_ID,
        'operTime': int(time.time()),
        'name': str(st.get('name', 'mt2crack1')),
        'operType': 0,
        'costValue': cost_gold,
        'rewardValue': gain_contrib,
    })
    gstate['contribute_records'] = gstate['contribute_records'][:30]
    battle_data.save_progress(st)

    return _pack_auto(832, 'S2C_GuildContribute', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'user_data': build_user_guild_member_dict(gstate),
        'stone': int(st.get('stone', 0)),
        'gold': int(st.get('gold', 0)),
    })


def build_s2c_guild_contribute_new(payload: bytes) -> bytes:
    """处理 C2S_GUILDCONTRIBUTENEW(4248)：新版公会捐献（金币/钻石）."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(4249, 'S2C_GuildContributeNew', {
            'result': OP_GUILD_NOT_IN,
            'currGold': int(st.get('gold', 0)),
        })

    oper_type = 0
    contrib_val = 1
    r = _skip_session(payload)
    if r is not None:
        try:
            if len(payload) - r.pos >= 4:
                oper_type = r.i32()
            if len(payload) - r.pos >= 4:
                contrib_val = max(1, r.i32())
        except ValueError:
            pass

    if oper_type == 1:  # 钻石捐献
        cost_stone = CONTRIBUTE_STONE_COST * contrib_val
        stone = int(st.get('stone', 0))
        if stone < cost_stone:
            return _pack_auto(4249, 'S2C_GuildContributeNew', {
                'result': OP_ERR,
                'operType': oper_type,
                'contributeValue': contrib_val,
                'currGold': int(st.get('gold', 0)),
            })
        st['stone'] = stone - cost_stone
        gain_contrib = 200 * contrib_val
        cost_val = cost_stone
    else:  # 金币捐献
        cost_gold = CONTRIBUTE_GOLD_COST * contrib_val
        gold = int(st.get('gold', 0))
        if gold < cost_gold:
            return _pack_auto(4249, 'S2C_GuildContributeNew', {
                'result': OP_NOT_ENOUGH_GOLD,
                'operType': oper_type,
                'contributeValue': contrib_val,
                'currGold': gold,
            })
        st['gold'] = gold - cost_gold
        gain_contrib = 100 * contrib_val
        cost_val = cost_gold
        gstate['gold_contribute_of_day'] = int(gstate.get('gold_contribute_of_day', 0)) + cost_gold

    gstate['contribution'] = int(gstate.get('contribution', 0)) + gain_contrib
    gstate['contribution_of_day'] = int(gstate.get('contribution_of_day', 0)) + gain_contrib
    gstate['contribute_times'] = int(gstate.get('contribute_times', 0)) + contrib_val
    gstate['guild_coin'] = int(gstate.get('guild_coin', 0)) + gain_contrib

    guild['contribution'] = int(guild.get('contribution', 0)) + gain_contrib
    guild['cur_contribution'] = int(guild.get('cur_contribution', 0)) + gain_contrib
    guild['contribution_of_day'] = int(guild.get('contribution_of_day', 0)) + gain_contrib
    _save_guild_mutable(guild, gstate)

    gstate.setdefault('contribute_records', []).insert(0, {
        'user_id': DEFAULT_USER_ID,
        'operTime': int(time.time()),
        'name': str(st.get('name', 'mt2crack1')),
        'operType': oper_type,
        'costValue': cost_val,
        'rewardValue': gain_contrib,
    })
    gstate['contribute_records'] = gstate['contribute_records'][:30]
    battle_data.save_progress(st)

    return _pack_auto(4249, 'S2C_GuildContributeNew', {
        'result': OP_OK,
        'operType': oper_type,
        'contributeValue': gain_contrib,
        'guildData': build_guild_data_dict(guild),
        'memberData': build_user_guild_member_dict(gstate),
        'currGold': int(st.get('gold', 0)),
        'changeItem': {'entry': 0, 'num': 0, 'diff': 0},
        'guildToken': int(gstate.get('guild_coin', 0)),
    })


def build_s2c_guild_contribute_record() -> bytes:
    """处理 C2S_GUILDCONTRIBUTERECORD(4352)."""
    gstate = ensure_guild_state()
    return _pack_auto(4353, 'S2C_GuildContributeRecord', {
        'result': OP_OK,
        'record': list(gstate.get('contribute_records', [])),
    })


def build_s2c_guild_member_list(payload: bytes) -> bytes:
    """处理 C2S_GUILDMEMBERLIST(5479)：返回公会成员列表."""
    gstate = ensure_guild_state()
    guild_uid = int(gstate.get('guild_id', 0))
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 8:
        req_gid = r.i64()
        if req_gid > 0:
            guild_uid = req_gid

    if guild_uid <= 0 or get_guild_by_id(guild_uid) is None:
        return _pack_auto(5480, 'S2C_GuildMemberList', {
            'result': OP_GUILD_NOT_EXIST if guild_uid > 0 else OP_GUILD_NOT_IN,
            'data': {'member': []},
        })

    return _pack_auto(5480, 'S2C_GuildMemberList', {
        'result': OP_OK,
        'data': {'member': build_guild_member_list(guild_uid)},
    })


def build_s2c_guild_search(payload: bytes) -> bytes:
    """处理 C2S_GUILDSEARCH(869)：按 guild_id 搜索公会."""
    guild_id = 0
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 8:
        guild_id = r.i64()
    guild = get_guild_by_id(guild_id)
    if guild is None:
        return _pack_auto(870, 'S2C_GuildSearch', {'result': OP_GUILD_NOT_EXIST})
    return _pack_auto(870, 'S2C_GuildSearch', {
        'result': OP_OK,
        'data': build_brief_guild_dict(guild),
    })


def build_s2c_guild_set_notice(payload: bytes) -> bytes:
    """处理 C2S_GUILDSETNOITCE(857)：修改公告与入帮条件."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(864, 'S2C_GuildSetNoitce', {'result': OP_GUILD_NOT_IN})
    if int(gstate.get('position', POS_INVALID)) not in (POS_CHAIRMAN, POS_VICE_CHAIRMAN):
        return _pack_auto(864, 'S2C_GuildSetNoitce', {'result': OP_GUILD_NOT_ENOUGH_POWER})

    r = _skip_session(payload)
    if r is not None:
        try:
            notice = r.string()
            apply_type = r.i32()
            apply_level = max(1, r.i32())
            guild['notice'] = notice
            guild['apply_type'] = apply_type
            guild['apply_level'] = apply_level
            _save_guild_mutable(guild, gstate)
            battle_data.save_progress(battle_data.PROGRESS_STATE)
        except ValueError:
            pass
    return _pack_auto(864, 'S2C_GuildSetNoitce', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
    })


def build_s2c_modify_guild_head(payload: bytes) -> bytes:
    """处理 C2S_MODIFYGUILDHEAD(105)：修改公会图标."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(112, 'S2C_ModifyGuildHead', {
            'result': OP_GUILD_NOT_IN,
            'stone': int(st.get('stone', 0)),
            'gold': int(st.get('gold', 0)),
        })
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        guild['icon'] = r.i32()
        _save_guild_mutable(guild, gstate)
        battle_data.save_progress(st)
    return _pack_auto(112, 'S2C_ModifyGuildHead', {
        'result': OP_OK,
        'stone': int(st.get('stone', 0)),
        'gold': int(st.get('gold', 0)),
    })


def build_s2c_guild_rename(payload: bytes) -> bytes:
    """处理 C2S_GUILDRENAME(4214)：修改公会名称."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(4215, 'S2C_GuildRename', {'result': OP_GUILD_NOT_IN, 'stone': int(st.get('stone', 0))})
    r = _skip_session(payload)
    if r is not None:
        try:
            new_name = r.string()
            if len(payload) - r.pos >= 1:
                r.bool()  # isFree
            if new_name:
                guild['name'] = new_name
                guild['rename_times'] = int(guild.get('rename_times', 0)) + 1
                _save_guild_mutable(guild, gstate)
                battle_data.save_progress(st)
        except ValueError:
            pass
    return _pack_auto(4215, 'S2C_GuildRename', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'stone': int(st.get('stone', 0)),
    })


def build_s2c_guild_build_levelup(payload: bytes) -> bytes:
    """处理 C2S_GUILDBUILDLEVELUP(865)：公会建筑升级."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(866, 'S2C_GuildBuildLevelup', {'result': OP_GUILD_NOT_IN})

    entry = 1
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        entry = r.i32()

    field_map = {1: 'hall_level', 2: 'warmill_level', 3: 'shop_level', 4: 'parkour_level'}
    key = field_map.get(entry, 'hall_level')
    guild[key] = int(guild.get(key, 1)) + 1
    _save_guild_mutable(guild, gstate)
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(866, 'S2C_GuildBuildLevelup', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
    })


def build_s2c_guild_select_buff(payload: bytes) -> bytes:
    """处理 C2S_GUILDSELECTBUFF(867)：选择个人公会 Buff."""
    gstate = ensure_guild_state()
    if int(gstate.get('guild_id', 0)) <= 0:
        return _pack_auto(868, 'S2C_GuildSelectBuff', {
            'result': OP_GUILD_NOT_IN,
            'user_data': build_user_guild_member_dict(gstate),
        })
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        gstate['tech'] = r.i32()
        gstate['bufftimes'] = int(gstate.get('bufftimes', 0)) + 1
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(868, 'S2C_GuildSelectBuff', {
        'result': OP_OK,
        'user_data': build_user_guild_member_dict(gstate),
    })


def build_s2c_guild_buff_levelup(payload: bytes) -> bytes:
    """处理 C2S_GUILDBUFFLEVELUP(1029)：升级公会科技."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(1030, 'S2C_GuildBuffLevelUp', {'result': OP_GUILD_NOT_IN})

    buff_entry = 1
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        buff_entry = r.i32()

    tech_list = list(guild.get('tech', []))
    found = False
    for t in tech_list:
        if int(t.get('entry', 0)) == buff_entry:
            t['level'] = int(t.get('level', 0)) + 1
            found = True
            break
    if not found:
        tech_list.append({'entry': buff_entry, 'level': 1})
    guild['tech'] = tech_list
    _save_guild_mutable(guild, gstate)
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(1030, 'S2C_GuildBuffLevelUp', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
    })


def build_s2c_guild_refresh_goods(payload: bytes) -> bytes:
    """处理 C2S_GUILDREFRESHGOODS(833)：刷新公会个人商品."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    if int(gstate.get('guild_id', 0)) <= 0:
        return _pack_auto(834, 'S2C_GuildRefreshGoods', {
            'result': OP_GUILD_NOT_IN,
            'user_data': build_user_guild_member_dict(gstate),
            'ticket': {'entry': 0, 'num': 0, 'diff': 0},
            'stone': int(st.get('stone', 0)),
        })
    gstate['refresh_shop_times'] = int(gstate.get('refresh_shop_times', 0)) + 1
    battle_data.save_progress(st)
    return _pack_auto(834, 'S2C_GuildRefreshGoods', {
        'result': OP_OK,
        'user_data': build_user_guild_member_dict(gstate),
        'ticket': {'entry': 0, 'num': 0, 'diff': 0},
        'stone': int(st.get('stone', 0)),
    })


def build_s2c_guild_buy_goods(payload: bytes) -> bytes:
    """处理 C2S_GUILDBUYGOODS(835)：消耗贡献购买公会个人商店物品."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    if int(gstate.get('guild_id', 0)) <= 0:
        return _pack_auto(836, 'S2C_GuildBuyGoods', {
            'result': OP_GUILD_NOT_IN,
            'user_data': build_user_guild_member_dict(gstate),
            'gold': int(st.get('gold', 0)),
            'stone': int(st.get('stone', 0)),
        })

    entry = 0
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        entry = r.i32()

    good = next((g for g in DEFAULT_GUILD_GOODS if g['item_entry'] == entry), None)
    if good is None:
        good = {'type': 22, 'item_entry': entry or 700, 'item_param': 1, 'item_price': 100, 'item_param_ex': 0}

    price = int(good['item_price'])
    cur_contrib = int(gstate.get('contribution', 0))
    if cur_contrib < price:
        return _pack_auto(836, 'S2C_GuildBuyGoods', {
            'result': OP_GUILD_NOT_ENOUGH_CONTRIBUTION,
            'user_data': build_user_guild_member_dict(gstate),
            'gold': int(st.get('gold', 0)),
            'stone': int(st.get('stone', 0)),
        })

    gstate['contribution'] = cur_contrib - price
    item_entry = int(good['item_entry'])
    item_cnt = int(good['item_param'])
    _add_item_to_bag(item_entry, item_cnt)
    battle_data.save_progress(st)

    return _pack_auto(836, 'S2C_GuildBuyGoods', {
        'result': OP_OK,
        'user_data': build_user_guild_member_dict(gstate),
        'reward': {
            'items': [{'entry': item_entry, 'num': int(st['items'][str(item_entry)]), 'diff': item_cnt}],
        },
        'gold': int(st.get('gold', 0)),
        'stone': int(st.get('stone', 0)),
    })


def build_s2c_guild_coin_shop_info() -> bytes:
    """处理 C2S_GUILDCOINSHOPINFO(21)：返回公会币商店商品列表."""
    gstate = ensure_guild_state()
    bought = gstate.get('coin_shop_bought', {})
    items = []
    for it in DEFAULT_COIN_SHOP_ITEMS:
        slot = it['slot']
        items.append({
            'slot': slot,
            'entry': it['entry'],
            'stackCount': it['stackCount'],
            'buyCount': int(bought.get(str(slot), 0)),
            'cost': it['cost'],
            'buyLimit': it['buyLimit'],
        })
    return _pack_auto(22, 'S2C_GuildCoinShopInfo', {
        'result': OP_OK,
        'itemList': items,
    })


def build_s2c_guild_coin_shop_buy(payload: bytes) -> bytes:
    """处理 C2S_GUILDCOINSHOPBUY(23)：购买公会币商店商品."""
    gstate = ensure_guild_state()
    st = battle_data.PROGRESS_STATE
    slot = 0
    shop_entry = 0
    cost = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            slot = r.i32()
            shop_entry = r.i32()
            cost = r.i32()
        except ValueError:
            pass

    cfg = next((it for it in DEFAULT_COIN_SHOP_ITEMS if it['slot'] == slot), DEFAULT_COIN_SHOP_ITEMS[0])
    real_cost = int(cfg['cost']) if cost <= 0 else cost
    coin = int(gstate.get('guild_coin', 0))
    if coin < real_cost:
        return _pack_auto(24, 'S2C_GuildCoinShopBuy', {
            'result': OP_NOT_ENOUGH_GUILD_COIN,
            'goldtokennum': min(32767, max(0, coin)),
        })

    gstate['guild_coin'] = coin - real_cost
    bought = gstate.setdefault('coin_shop_bought', {})
    new_buy_cnt = int(bought.get(str(cfg['slot']), 0)) + 1
    bought[str(cfg['slot'])] = new_buy_cnt

    shop_cfg_entry = int(cfg['entry'])
    goods_entry = int(cfg.get('goods_entry', shop_cfg_entry))
    stack_cnt = int(cfg['stackCount'])
    _add_item_to_bag(goods_entry, stack_cnt)
    battle_data.save_progress(st)

    return _pack_auto(24, 'S2C_GuildCoinShopBuy', {
        'result': OP_OK,
        'buyResult': {
            'slot': int(cfg['slot']),
            'shopEntry': shop_cfg_entry,
            'buyCount': new_buy_cnt,
            'cardList': [],
            'item': {'entry': goods_entry, 'num': int(st['items'][str(goods_entry)]), 'diff': stack_cnt},
            'currency_info': {
                'gold': int(st.get('gold', 0)),
                'stone': int(st.get('stone', 0)),
                'guildcoin': int(gstate['guild_coin']),
            },
            'shopItem': {
                'slot': int(cfg['slot']),
                'entry': shop_cfg_entry,
                'stackCount': stack_cnt,
                'buyCount': new_buy_cnt,
                'cost': real_cost,
                'buyLimit': int(cfg['buyLimit']),
            },
        },
        'goldtokennum': min(32767, max(0, int(gstate['guild_coin']))),
    })


def build_s2c_get_guild_dup_info() -> bytes:
    """处理 C2S_GETGUILDDUPINFO(1573)：返回公会副本状态信息."""
    gstate = ensure_guild_state()
    dups = copy.deepcopy(DEFAULT_GUILD_DUPS) if int(gstate.get('guild_id', 0)) > 0 else []
    return _pack_auto(1574, 'S2C_GetGuildDupInfo', {
        'result': OP_OK,
        'guildDupStatusInfo': dups,
    })


def build_s2c_guild_application_req() -> bytes:
    """处理 C2S_GUILDAPPLICATIONREQ(839)：返回入帮申请列表."""
    gstate = ensure_guild_state()
    return _pack_auto(840, 'S2C_GuildApplicationReq', {
        'result': OP_OK,
        'applications': list(gstate.get('applications', [])),
    })


def build_s2c_guild_application_process(payload: bytes) -> bytes:
    """处理 C2S_GUILDAPPLICATIONPROCESS(841)：审批入帮申请."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(848, 'S2C_GuildApplicationProcess', {'result': OP_GUILD_NOT_IN})
    user_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            user_id = r.i64()
            r.bool()
        except ValueError:
            pass
    apps = [a for a in gstate.get('applications', []) if int(a.get('user_data', {}).get('id', 0)) != user_id]
    gstate['applications'] = apps
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(848, 'S2C_GuildApplicationProcess', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'member_data': {'member': build_guild_member_list(gid)},
        'applications': apps,
    })


def build_s2c_guild_expel_member(payload: bytes) -> bytes:
    """处理 C2S_GUILDEXPELMEMBER(849)：踢出公会成员."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(850, 'S2C_GuildExpelMember', {'result': OP_GUILD_NOT_IN})
    target_uid = 0
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 8:
        target_uid = r.i64()
    if target_uid == DEFAULT_USER_ID:
        return _pack_auto(850, 'S2C_GuildExpelMember', {'result': OP_GUILD_EXPEL_YOURSELF})
    guild['members'] = [m for m in guild.get('members', []) if int(m.get('id', 0)) != target_uid]
    _save_guild_mutable(guild, gstate)
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(850, 'S2C_GuildExpelMember', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'member_data': {'member': build_guild_member_list(gid)},
    })


def build_s2c_guild_transfer(payload: bytes) -> bytes:
    """处理 C2S_GUILDTRANSFER(853)：转让会长."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(854, 'S2C_GuildTransfer', {'result': OP_GUILD_NOT_IN})
    target_uid = 0
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 8:
        target_uid = r.i64()
    if target_uid > 0 and target_uid != DEFAULT_USER_ID:
        gstate['position'] = POS_MEMBER
        for m in guild.get('members', []):
            if int(m.get('id', 0)) == target_uid:
                m['position'] = POS_CHAIRMAN
        _save_guild_mutable(guild, gstate)
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(854, 'S2C_GuildTransfer', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'member_data': {'member': build_guild_member_list(gid)},
        'user_data': build_user_guild_member_dict(gstate),
    })


def build_s2c_guild_commission(payload: bytes) -> bytes:
    """处理 C2S_GUILDCOMMISSION(1896)：任免公会成员职位."""
    gstate = ensure_guild_state()
    gid = int(gstate.get('guild_id', 0))
    guild = get_guild_by_id(gid)
    if guild is None:
        return _pack_auto(1897, 'S2C_GuildCommission', {'result': OP_GUILD_NOT_IN})
    target_uid = 0
    new_pos = POS_MEMBER
    r = _skip_session(payload)
    if r is not None:
        try:
            target_uid = r.i64()
            new_pos = r.i32()
        except ValueError:
            pass
    for m in guild.get('members', []):
        if int(m.get('id', 0)) == target_uid:
            m['position'] = new_pos
    _save_guild_mutable(guild, gstate)
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(1897, 'S2C_GuildCommission', {
        'result': OP_OK,
        'data': build_guild_data_dict(guild),
        'member_data': {'member': build_guild_member_list(gid)},
        'user_data': build_user_guild_member_dict(gstate),
    })


def build_s2c_get_guild_rank_list() -> bytes:
    """处理 C2S_GETGUILDRANKLIST(4354)：返回公会战排行概览."""
    return _pack_auto(4355, 'S2C_GetGuildRankList', {
        'result': OP_OK,
        'status': 0,
        'holdGuild': 0,
        'rank_list': [],
    })


HANDLED_OPCODES = (
    21,    # C2S_GUILDCOINSHOPINFO
    23,    # C2S_GUILDCOINSHOPBUY
    105,   # C2S_MODIFYGUILDHEAD
    821,   # C2S_GUILDDATAREQ
    823,   # C2S_GUILDCREATE
    825,   # C2S_GUILDCONTRIBUTE
    833,   # C2S_GUILDREFRESHGOODS
    835,   # C2S_GUILDBUYGOODS
    837,   # C2S_GUILDAPPLY
    839,   # C2S_GUILDAPPLICATIONREQ
    841,   # C2S_GUILDAPPLICATIONPROCESS
    849,   # C2S_GUILDEXPELMEMBER
    851,   # C2S_GUILDQUIT
    853,   # C2S_GUILDTRANSFER
    855,   # C2S_GUILDDISMISS
    857,   # C2S_GUILDSETNOITCE
    865,   # C2S_GUILDBUILDLEVELUP
    867,   # C2S_GUILDSELECTBUFF
    869,   # C2S_GUILDSEARCH
    871,   # C2S_GUILDLISTREQ
    1029,  # C2S_GUILDBUFFLEVELUP
    1573,  # C2S_GETGUILDDUPINFO
    1896,  # C2S_GUILDCOMMISSION
    4214,  # C2S_GUILDRENAME
    4248,  # C2S_GUILDCONTRIBUTENEW
    4352,  # C2S_GUILDCONTRIBUTERECORD
    4354,  # C2S_GETGUILDRANKLIST
    4402,  # C2S_CHECKGUILDBATTLE
    5479,  # C2S_GUILDMEMBERLIST
)


def handle_guild_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    """统一分发公会相关 C2S opcode，未命中返回 None."""
    if opcode == 821:
        return build_s2c_guild_data_req()
    if opcode == 871:
        return build_s2c_guild_list_req(payload)
    if opcode == 4402:
        return build_s2c_check_guild_battle()
    if opcode == 823:
        return build_s2c_guild_create(payload)
    if opcode == 837:
        return build_s2c_guild_apply(payload)
    if opcode == 851:
        return build_s2c_guild_quit()
    if opcode == 855:
        return build_s2c_guild_dismiss()
    if opcode == 825:
        return build_s2c_guild_contribute(payload)
    if opcode == 4248:
        return build_s2c_guild_contribute_new(payload)
    if opcode == 4352:
        return build_s2c_guild_contribute_record()
    if opcode == 5479:
        return build_s2c_guild_member_list(payload)
    if opcode == 869:
        return build_s2c_guild_search(payload)
    if opcode == 857:
        return build_s2c_guild_set_notice(payload)
    if opcode == 105:
        return build_s2c_modify_guild_head(payload)
    if opcode == 4214:
        return build_s2c_guild_rename(payload)
    if opcode == 865:
        return build_s2c_guild_build_levelup(payload)
    if opcode == 867:
        return build_s2c_guild_select_buff(payload)
    if opcode == 1029:
        return build_s2c_guild_buff_levelup(payload)
    if opcode == 833:
        return build_s2c_guild_refresh_goods(payload)
    if opcode == 835:
        return build_s2c_guild_buy_goods(payload)
    if opcode == 21:
        return build_s2c_guild_coin_shop_info()
    if opcode == 23:
        return build_s2c_guild_coin_shop_buy(payload)
    if opcode == 1573:
        return build_s2c_get_guild_dup_info()
    if opcode == 839:
        return build_s2c_guild_application_req()
    if opcode == 841:
        return build_s2c_guild_application_process(payload)
    if opcode == 849:
        return build_s2c_guild_expel_member(payload)
    if opcode == 853:
        return build_s2c_guild_transfer(payload)
    if opcode == 1896:
        return build_s2c_guild_commission(payload)
    if opcode == 4354:
        return build_s2c_get_guild_rank_list()
    return None
