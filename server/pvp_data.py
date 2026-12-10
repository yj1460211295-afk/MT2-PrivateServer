"""PVP (ArenaLadder, LoLArena, CrossArena, BrawlBattleField, Chamship, CampWar) 与 WorldBoss 协议处理模块。

提供 HANDLED_OPCODES 与 handle_pvp_opcode(opcode: int, payload: bytes) -> Optional[bytes]。
所有玩家进度状态持久化在 battle_data.PROGRESS_STATE['pvp'] 中。
"""
import copy
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

DEFAULT_USER_ID = 10001
DEFAULT_PLAYER_NAME = 'mt2crack1'
DEFAULT_GUILD_NAME = 'MT2开荒团'

# OpResult 常用码
OP_OK = 0
OP_ERR = 5
OP_NOT_ENOUGH_GOLD = 103
OP_NOT_ENOUGH_STONE = 104

# WorldBossState (il2cpp/dump.cs)
WB_STATE_SLEEP = 0
WB_STATE_AWAKE = 1
WB_STATE_ROAR = 2
WB_STATE_DYING = 3

# WorldBossEncourageType
WB_ENCOURAGE_ATT = 0
WB_ENCOURAGE_CRI = 1

# EChamshipStatus
CHAMSHIP_NOT_OPEN = 0
CHAMSHIP_CAN_SIGNUP = 1
CHAMSHIP_OPEN = 4

# EChamshipTargetStatus
CHAMSHIP_TARGET_NOT_START = 0
CHAMSHIP_TARGET_WIN = 1
CHAMSHIP_TARGET_FAILED = 2

# EChamshipGoalStatus
CHAMSHIP_GOAL_NOT_FINISH = 0
CHAMSHIP_GOAL_FINISH = 1
CHAMSHIP_GOAL_GOT = 2

# 18 个有真实梯度的 NPC 机器人对手（distinct uid, name, level, head, power, card lineup）
NPC_BOTS: List[Dict[str, Any]] = [
    {
        'userId': 30001, 'name': '哀木涕狂战', 'level': 65, 'headEntry': 0, 'headFrameEntry': 3,
        'guildName': '菊爆大队', 'vipLevel': 8, 'teamPower': 76800, 'winCount': 412,
        'arenaOrder': 1, 'lolOrder': 1, 'brawlScore': 2650, 'campWarScore': 4850, 'bossDamage': 12500000,
        'petEntry': 1, 'cards': [(0, 65, 4, 5, 2), (1, 65, 4, 5, 2), (3, 64, 4, 5, 1), (6, 64, 4, 4, 1), (2, 63, 4, 4, 1)],
    },
    {
        'userId': 30002, 'name': '傻馒奶不动', 'level': 62, 'headEntry': 1, 'headFrameEntry': 3,
        'guildName': '菊爆大队', 'vipLevel': 7, 'teamPower': 71200, 'winCount': 378,
        'arenaOrder': 2, 'lolOrder': 2, 'brawlScore': 2480, 'campWarScore': 4520, 'bossDamage': 11200000,
        'petEntry': 2, 'cards': [(1, 62, 4, 5, 2), (0, 62, 4, 4, 1), (6, 61, 4, 4, 1), (4, 60, 4, 4, 1), (5, 60, 3, 4, 0)],
    },
    {
        'userId': 30003, 'name': '劣人暴击王', 'level': 59, 'headEntry': 3, 'headFrameEntry': 2,
        'guildName': '迪奥布斯', 'vipLevel': 6, 'teamPower': 65400, 'winCount': 341,
        'arenaOrder': 3, 'lolOrder': 3, 'brawlScore': 2310, 'campWarScore': 4180, 'bossDamage': 9800000,
        'petEntry': 1, 'cards': [(3, 59, 4, 4, 1), (0, 59, 4, 4, 1), (6, 58, 3, 4, 1), (1, 58, 3, 4, 0), (7, 57, 3, 3, 0)],
    },
    {
        'userId': 30004, 'name': '沐丝圣光盾', 'level': 56, 'headEntry': 6, 'headFrameEntry': 2,
        'guildName': '银色黎明', 'vipLevel': 6, 'teamPower': 59800, 'winCount': 305,
        'arenaOrder': 4, 'lolOrder': 4, 'brawlScore': 2180, 'campWarScore': 3890, 'bossDamage': 8600000,
        'petEntry': 3, 'cards': [(6, 56, 4, 4, 1), (0, 56, 3, 4, 1), (1, 55, 3, 3, 0), (3, 55, 3, 3, 0), (2, 54, 3, 3, 0)],
    },
    {
        'userId': 30005, 'name': '大小姐氪金', 'level': 53, 'headEntry': 2, 'headFrameEntry': 2,
        'guildName': '银色黎明', 'vipLevel': 9, 'teamPower': 54600, 'winCount': 279,
        'arenaOrder': 5, 'lolOrder': 5, 'brawlScore': 2050, 'campWarScore': 3610, 'bossDamage': 7450000,
        'petEntry': 2, 'cards': [(2, 53, 4, 4, 1), (0, 53, 3, 4, 0), (1, 52, 3, 3, 0), (6, 52, 3, 3, 0), (4, 51, 3, 3, 0)],
    },
    {
        'userId': 30006, 'name': '方砖奥爆帝', 'level': 50, 'headEntry': 4, 'headFrameEntry': 1,
        'guildName': '肯瑞托', 'vipLevel': 5, 'teamPower': 49200, 'winCount': 248,
        'arenaOrder': 6, 'lolOrder': 6, 'brawlScore': 1920, 'campWarScore': 3320, 'bossDamage': 6520000,
        'petEntry': 1, 'cards': [(4, 50, 3, 4, 0), (0, 50, 3, 3, 0), (1, 49, 3, 3, 0), (3, 49, 3, 3, 0), (6, 48, 3, 3, 0)],
    },
    {
        'userId': 30007, 'name': '暗夜男冲锋', 'level': 47, 'headEntry': 5, 'headFrameEntry': 1,
        'guildName': '迪奥布斯', 'vipLevel': 4, 'teamPower': 44100, 'winCount': 215,
        'arenaOrder': 7, 'lolOrder': 7, 'brawlScore': 1810, 'campWarScore': 3050, 'bossDamage': 5600000,
        'petEntry': 0, 'cards': [(5, 47, 3, 3, 0), (0, 47, 3, 3, 0), (1, 46, 3, 3, 0), (3, 46, 2, 3, 0), (6, 45, 2, 2, 0)],
    },
    {
        'userId': 30008, 'name': '呆贼隐身斩', 'level': 44, 'headEntry': 7, 'headFrameEntry': 1,
        'guildName': '军情七处', 'vipLevel': 4, 'teamPower': 39500, 'winCount': 188,
        'arenaOrder': 8, 'lolOrder': 8, 'brawlScore': 1700, 'campWarScore': 2780, 'bossDamage': 4750000,
        'petEntry': 0, 'cards': [(7, 44, 3, 3, 0), (0, 44, 2, 3, 0), (1, 43, 2, 3, 0), (3, 43, 2, 2, 0), (6, 42, 2, 2, 0)],
    },
    {
        'userId': 30009, 'name': '神棍德战复', 'level': 41, 'headEntry': 0, 'headFrameEntry': 1,
        'guildName': '塞纳里奥', 'vipLevel': 3, 'teamPower': 34800, 'winCount': 164,
        'arenaOrder': 9, 'lolOrder': 9, 'brawlScore': 1600, 'campWarScore': 2520, 'bossDamage': 3980000,
        'petEntry': 2, 'cards': [(0, 41, 2, 3, 0), (1, 41, 2, 2, 0), (3, 40, 2, 2, 0), (6, 40, 2, 2, 0), (2, 39, 2, 2, 0)],
    },
    {
        'userId': 30010, 'name': '美屡射穿甲', 'level': 38, 'headEntry': 3, 'headFrameEntry': 0,
        'guildName': '暗夜哨兵', 'vipLevel': 3, 'teamPower': 30400, 'winCount': 142,
        'arenaOrder': 10, 'lolOrder': 10, 'brawlScore': 1510, 'campWarScore': 2290, 'bossDamage': 3250000,
        'petEntry': 1, 'cards': [(3, 38, 2, 3, 0), (0, 38, 2, 2, 0), (1, 37, 2, 2, 0), (6, 37, 2, 2, 0), (4, 36, 2, 2, 0)],
    },
    {
        'userId': 30011, 'name': '桶牛硬如铁', 'level': 35, 'headEntry': 0, 'headFrameEntry': 0,
        'guildName': '雷霆崖', 'vipLevel': 2, 'teamPower': 26200, 'winCount': 118,
        'arenaOrder': 11, 'lolOrder': 11, 'brawlScore': 1420, 'campWarScore': 2040, 'bossDamage': 2600000,
        'petEntry': 0, 'cards': [(0, 35, 2, 2, 0), (1, 35, 2, 2, 0), (3, 34, 2, 2, 0), (6, 34, 2, 2, 0), (5, 33, 2, 2, 0)],
    },
    {
        'userId': 30012, 'name': '地中海防战', 'level': 31, 'headEntry': 5, 'headFrameEntry': 0,
        'guildName': '暴风城', 'vipLevel': 2, 'teamPower': 21900, 'winCount': 96,
        'arenaOrder': 12, 'lolOrder': 12, 'brawlScore': 1340, 'campWarScore': 1820, 'bossDamage': 1950000,
        'petEntry': 0, 'cards': [(5, 31, 2, 2, 0), (0, 31, 2, 2, 0), (1, 30, 2, 2, 0), (6, 30, 2, 2, 0)],
    },
    {
        'userId': 30013, 'name': '大大姐神圣', 'level': 28, 'headEntry': 2, 'headFrameEntry': 0,
        'guildName': '圣光骑士团', 'vipLevel': 4, 'teamPower': 18500, 'winCount': 78,
        'arenaOrder': 13, 'lolOrder': 13, 'brawlScore': 1260, 'campWarScore': 1610, 'bossDamage': 1480000,
        'petEntry': 0, 'cards': [(2, 28, 2, 2, 0), (0, 28, 2, 2, 0), (1, 27, 2, 2, 0), (6, 27, 2, 1, 0)],
    },
    {
        'userId': 30014, 'name': '炮姐雷霆怒', 'level': 24, 'headEntry': 1, 'headFrameEntry': 0,
        'guildName': '奥格瑞玛', 'vipLevel': 2, 'teamPower': 14800, 'winCount': 61,
        'arenaOrder': 14, 'lolOrder': 14, 'brawlScore': 1190, 'campWarScore': 1420, 'bossDamage': 1020000,
        'petEntry': 0, 'cards': [(1, 24, 2, 2, 0), (0, 24, 1, 2, 0), (3, 23, 1, 1, 0), (6, 23, 1, 1, 0)],
    },
    {
        'userId': 30016, 'name': '女贼背刺王', 'level': 20, 'headEntry': 7, 'headFrameEntry': 0,
        'guildName': '军情七处', 'vipLevel': 1, 'teamPower': 11200, 'winCount': 44,
        'arenaOrder': 16, 'lolOrder': 16, 'brawlScore': 1110, 'campWarScore': 1210, 'bossDamage': 680000,
        'petEntry': 0, 'cards': [(7, 20, 1, 2, 0), (0, 20, 1, 1, 0), (1, 19, 1, 1, 0), (6, 19, 1, 1, 0)],
    },
    {
        'userId': 30017, 'name': '会长威武', 'level': 16, 'headEntry': 4, 'headFrameEntry': 0,
        'guildName': '肯瑞托', 'vipLevel': 1, 'teamPower': 8200, 'winCount': 29,
        'arenaOrder': 17, 'lolOrder': 17, 'brawlScore': 1050, 'campWarScore': 1050, 'bossDamage': 410000,
        'petEntry': 0, 'cards': [(4, 16, 1, 1, 0), (0, 16, 1, 1, 0), (1, 15, 1, 1, 0), (3, 15, 1, 1, 0)],
    },
    {
        'userId': 30018, 'name': '发丝冰霜箭', 'level': 12, 'headEntry': 6, 'headFrameEntry': 0,
        'guildName': '暴风城', 'vipLevel': 0, 'teamPower': 5400, 'winCount': 16,
        'arenaOrder': 18, 'lolOrder': 18, 'brawlScore': 980, 'campWarScore': 920, 'bossDamage': 210000,
        'petEntry': 0, 'cards': [(6, 12, 1, 1, 0), (0, 12, 1, 1, 0), (1, 12, 1, 1, 0), (3, 11, 1, 1, 0)],
    },
]

_BOT_BY_ID: Dict[int, Dict[str, Any]] = {b['userId']: b for b in NPC_BOTS}


# ---------------------------------------------------------------------------
# 通用工具函数
# ---------------------------------------------------------------------------

def _empty_battle_reward() -> Dict[str, Any]:
    return {
        'gold': 0, 'exp': 0, 'courage': 0, 'monster_drop': [], 'cards': [],
        'equips': [], 'gems': [], 'freetoy': 0, 'paytoy': 0, 'purpletoy': 0,
        'orangetoy': 0, 'skillbook': 0, 'superskillbook': 0, 'wine': 0,
        'gold_key': 0, 'silver_key': 0, 'copper_key': 0, 'need_add_drop_item': False,
        'stone': 0, 'badge': 0, 'dropMaterialList': [], 'dropScrollList': [],
        'phyforce': 0, 'present': [], 'components': [], 'eq': 0,
        'discovery_card': [], 'items': [], 'card_exp': 0, 'outland_coin': 0,
        'add_flame_battle_coin': 0, 'add_arena_ladder_score': 0,
        'add_contribution': 0, 'add_lol_arena_score': 0, 'exp_pool': 0,
        'cross_arena_score': 0, 'add_championship_badge': 0, 'pets': [],
        'addfmstone': 0, 'addjjstone': 0, 'soulmarks': [], 'campwar_stone': 0,
        'guild_token': 0, 'guild_golds': 0,
    }


def _default_shop_items(base_entry: int = 1301) -> List[Dict[str, Any]]:
    return [
        {
            'slot': i,
            'entry': base_entry + i,
            'stackCount': 5 if i % 2 == 0 else 10,
            'buyCount': 0,
            'cost': 100 + i * 50,
            'buyLimit': 5,
        }
        for i in range(6)
    ]


def _get_pvp_state() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    pvp = st.setdefault('pvp', {})

    arena = pvp.setdefault('arena', {})
    arena.setdefault('selfOrder', 15)
    arena.setdefault('bestOrder', 15)
    arena.setdefault('attackCount', 5)
    arena.setdefault('totalFreeAttackCount', 5)
    arena.setdefault('buyAttackCount', 0)
    arena.setdefault('remainAttackTime', 0)
    arena.setdefault('score', 5000)
    arena.setdefault('history', [])
    arena.setdefault('shop', _default_shop_items(1301))
    arena.setdefault('shopRefreshCount', 0)
    arena.setdefault('lastTargetId', 30014)
    arena.setdefault('lastTargetOrder', 14)

    lol = pvp.setdefault('lol_arena', {})
    lol.setdefault('selfOrder', 15)
    lol.setdefault('bestOrder', 15)
    lol.setdefault('attackCount', 5)
    lol.setdefault('totalFreeAttackCount', 5)
    lol.setdefault('buyAttackCount', 0)
    lol.setdefault('remainAttackTime', 0)
    lol.setdefault('score', 5000)
    lol.setdefault('formation', {'card_id': [1001, 1002, 1003, 1004], 'captain_id': 1001})
    lol.setdefault('disabled_cards', [])
    lol.setdefault('history', [])
    lol.setdefault('shop', _default_shop_items(1311))
    lol.setdefault('shopRefreshCount', 0)
    lol.setdefault('lastTargetId', 30014)
    lol.setdefault('lastTargetOrder', 14)

    cross = pvp.setdefault('cross_arena', {})
    cross.setdefault('score', 5000)
    cross.setdefault('shop', _default_shop_items(1321))
    cross.setdefault('shopRefreshCount', 0)

    wb = pvp.setdefault('world_boss', {})
    wb.setdefault('entry', 1)
    wb.setdefault('level', 60)
    wb.setdefault('maxLife', 50000000)
    wb.setdefault('curLife', 42000000)
    wb.setdefault('myDamage', 0)
    wb.setdefault('attTimes', 5)
    wb.setdefault('buyTimes', 0)
    wb.setdefault('attStrengthTimes', 0)
    wb.setdefault('criStrengthTimes', 0)
    wb.setdefault('pickRewardFlag', False)
    wb.setdefault('rebornInterval', 0)
    wb.setdefault('courage', 1000)

    brawl = pvp.setdefault('brawl', {})
    brawl.setdefault('score', 1200)
    brawl.setdefault('ranking', 12)
    brawl.setdefault('buy_times', 0)
    brawl.setdefault('left_challenge_times', 5)
    brawl.setdefault('is_promote', False)
    brawl.setdefault('promotion_reward_flag', 0)
    brawl.setdefault('is_choose_cards', True)
    brawl.setdefault('pet', 0)
    brawl.setdefault('formation', [0, 1, 3, 6])
    brawl.setdefault('defend_pet', 0)
    brawl.setdefault('defend_formation', [0, 1, 3, 6])
    brawl.setdefault('battle_card', [0, 1, 3, 6])
    brawl.setdefault('guess_card_entry', [0, 1])
    brawl.setdefault('fighting_spirits', [{'season_start_time': 1700000000, 'id': 1, 'entry': 101, 'use_flag': 1}])
    brawl.setdefault('combat_logs', [])
    brawl.setdefault('lastTargetIndex', 0)

    champ = pvp.setdefault('chamship', {})
    champ.setdefault('status', CHAMSHIP_CAN_SIGNUP)
    champ.setdefault('signed_up', False)
    champ.setdefault('remainTimes', 5)
    champ.setdefault('winTargets', 0)
    champ.setdefault('floor', 1)
    champ.setdefault('targetIdx', 0)
    champ.setdefault('roundIdx', 0)
    champ.setdefault('totalWin', 0)
    champ.setdefault('badge', 1000)
    champ.setdefault('cardPosList', [{'cardIds': [1001, 1002, 1003, 1004], 'petEntry': 0}])
    champ.setdefault('targetStatuses', {})
    champ.setdefault('goalStatuses', {'1': CHAMSHIP_GOAL_FINISH, '2': CHAMSHIP_GOAL_NOT_FINISH})
    champ.setdefault('records', [])
    champ.setdefault('shop', _default_shop_items(1331))
    champ.setdefault('shopRefreshCount', 0)

    cw = pvp.setdefault('campwar', {})
    cw.setdefault('season_id', 1)
    cw.setdefault('season_entry', 1)
    cw.setdefault('war_defier_count', 5)
    cw.setdefault('buy_ticket_count', 0)
    cw.setdefault('win_boxs_process', 0)
    cw.setdefault('week_reward_mark', 0)
    cw.setdefault('war_defier_scroe', 1500)
    cw.setdefault('rank', 12)
    cw.setdefault('stone', 1000)
    cw.setdefault('attack_formation', [{'fighter': [0, 1, 3, 6], 'pet': 0}])
    cw.setdefault('defend_formation', [{'fighter': [0, 1, 3, 6], 'pet': 0}])
    cw.setdefault('history', [])
    cw.setdefault('shop', _default_shop_items(1341))
    cw.setdefault('lastTargetIndex', 0)

    return pvp


def _save() -> None:
    battle_data.save_progress(battle_data.PROGRESS_STATE)


def _rem(r: codec.FastBufReader) -> int:
    return len(r.data) - r.pos


def _skip_session(payload: bytes) -> codec.FastBufReader:
    r = codec.FastBufReader(payload)
    if len(payload) >= 16:
        r.i64()  # userid
        r.i32()  # key
        r.i32()  # protocolKey
    return r


def _currency_info() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    pvp = _get_pvp_state()
    return {
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'arena_ladder_score': int(pvp['arena'].get('score', 5000)),
        'flame_battle_coin': 0,
        'outland_coin': 0,
        'lolarena_score': int(pvp['lol_arena'].get('score', 5000)),
        'crossarena_score': int(pvp['cross_arena'].get('score', 5000)),
        'currency': 0,
        'recall_score': 0,
        'championship_badge': int(pvp['chamship'].get('badge', 1000)),
        'campwar_stone': int(pvp['campwar'].get('stone', 1000)),
        'guildcoin': int(st.get('guildCoin', 0)),
    }


def _player_level() -> int:
    return int(battle_data.PROGRESS_STATE.get('level', 15))


def _player_power() -> int:
    cards = battle_data.PROGRESS_STATE.get('cards', {})
    total = 0
    for cid_str, cs in cards.items():
        lv = int(cs.get('level', 1))
        total += 400 + lv * 220
    return max(4800, total)


def _player_card_briefs() -> List[Dict[str, Any]]:
    cards = battle_data.PROGRESS_STATE.get('cards', {})
    out: List[Dict[str, Any]] = []
    for cid in [1001, 1002, 1003, 1004]:
        spec = battle_data.STARTER_HEROES.get(cid, battle_data.STARTER_HEROES[1001])
        cs = cards.get(str(cid), {'level': 1})
        out.append({
            'entry': int(spec['entry']),
            'level': int(cs.get('level', 1)),
            'quality': 2,
            'starLv': 2,
            'arousalStarLv': 0,
            'reserve': 0,
        })
    return out


def _player_combat_actors(card_ids: Optional[List[int]] = None) -> List[Dict[str, Any]]:
    cids = [int(c) for c in (card_ids or [1001, 1002, 1003, 1004]) if int(c) > 0]
    if not cids:
        cids = [1001, 1002, 1003, 1004]
    return [battle_data._make_hero_actor(cid) for cid in cids]


def _make_bot_actor(entry: int, level: int, quality: int, star_lv: int) -> Dict[str, Any]:
    spec = battle_data.HERO_POOL.get(entry) or battle_data.STARTER_HEROES[1001]
    hp = 1000 + (level - 1) * 200 + quality * 180 + star_lv * 220
    atk = 75 + (level - 1) * 18 + quality * 15 + star_lv * 20
    normal_skills = list(spec.get('normalSkills', [3]))
    active_skill = int(spec.get('activeSkill', -1))
    foremost_skill = int(spec.get('foremostSkill', -1))
    prewar_skill = int(spec.get('prewarSkill', -1))
    prewar_skill2 = int(spec.get('prewarSkill2', -1))
    default_skill = int(spec.get('defaultSkill', normal_skills[0] if normal_skills else 3))
    all_skills = normal_skills + [active_skill, foremost_skill, prewar_skill, prewar_skill2, default_skill]
    return {
        'isCard': True,
        'curHp': hp,
        'radius': 0.5,
        'entry': int(entry),
        'canMove': True,
        'hate': 1,
        'level': int(level),
        'quality': int(quality),
        'starlv': int(star_lv),
        'maxHp': hp,
        'attack': atk,
        'physicsDefence': 8 + (level - 1) * 2,
        'spellDefence': 8 + (level - 1) * 2,
        'critRate': 1000,
        'critDmg': 15000,
        'hitRate': 10000,
        'beHealMod': 10000,
        'healMod': 10000,
        'attackSpeed': 1.0,
        'energyRecover': 50,
        'energyRecoverOnAttack': 100,
        'energyMod': 10000,
        'normalSkills': normal_skills,
        'activeSkill': active_skill,
        'foremostSkill': foremost_skill,
        'prewarSkill': prewar_skill,
        'prewarSkill2': prewar_skill2,
        'prewarSkill3': -1,
        'prewarSkill4': -1,
        'backupSkill': -1,
        'defaultSkill': default_skill,
        'skillLvList': battle_data._make_skill_lvs(all_skills, level),
        'version': 1,
    }


def _bot_combat_actors(bot: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [_make_bot_actor(c[0], c[1], c[2], c[3]) for c in bot['cards']]


def _bot_card_briefs(bot: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        {
            'entry': c[0],
            'level': c[1],
            'quality': c[2],
            'starLv': c[3],
            'arousalStarLv': c[4],
            'reserve': 0,
        }
        for c in bot['cards']
    ]


def _pick_bot(target_id: int = 0, target_order: int = 0) -> Dict[str, Any]:
    if target_id in _BOT_BY_ID:
        return _BOT_BY_ID[target_id]
    if target_order > 0:
        for b in NPC_BOTS:
            if b['arenaOrder'] == target_order:
                return b
    return NPC_BOTS[min(13, len(NPC_BOTS) - 1)]


def _player_season_base(rank: int, score: int) -> Dict[str, Any]:
    return {
        'user_id': DEFAULT_USER_ID,
        'guild_id': 0,
        'vip_level': int(battle_data.PROGRESS_STATE.get('vipLevel', 1)),
        'server_id': 1,
        'head_entry': int(battle_data.PROGRESS_STATE.get('headEntry', 0)),
        'head_frame': int(battle_data.PROGRESS_STATE.get('headFrameEntry', 0)),
        'guild_name': DEFAULT_GUILD_NAME,
        'rank': int(rank),
        'score': int(score),
        'name': DEFAULT_PLAYER_NAME,
        'level': _player_level(),
    }


def _bot_season_base(bot: Dict[str, Any], rank: int, score: int) -> Dict[str, Any]:
    return {
        'user_id': bot['userId'],
        'guild_id': 50001,
        'vip_level': bot['vipLevel'],
        'server_id': 1,
        'head_entry': bot['headEntry'],
        'head_frame': bot['headFrameEntry'],
        'guild_name': bot['guildName'],
        'rank': int(rank),
        'score': int(score),
        'name': bot['name'],
        'level': bot['level'],
    }


def _decode_battle_back(r: codec.FastBufReader) -> Dict[str, Any]:
    if _rem(r) < 17:
        return {'result': True, 'damage_amount': 50000, 'deaths': 0, 'time': 20}
    res = r.bool()
    dmg = int.from_bytes(r._take(8), 'little')
    deaths = r.i32()
    duration = r.i32()
    return {'result': res, 'damage_amount': dmg, 'deaths': deaths, 'time': duration}


def _handle_shop_buy(shop_items: List[Dict[str, Any]], payload: bytes, score_key: Tuple[str, str],
                     s2c_opcode: int, s2c_cls: str) -> bytes:
    r = _skip_session(payload)
    slot = r.i32() if _rem(r) >= 4 else 0
    shop_entry = r.i32() if _rem(r) >= 4 else 0
    _cost = r.i32() if _rem(r) >= 4 else 0

    bought_item = None
    for item in shop_items:
        if item['slot'] == slot or (shop_entry > 0 and item['entry'] == shop_entry):
            bought_item = item
            break
    if bought_item is None and shop_items:
        bought_item = shop_items[0]

    result = OP_OK
    item_diff = {'entry': -1, 'num': 0, 'diff': 0}
    if bought_item is not None:
        if bought_item['buyCount'] >= bought_item['buyLimit']:
            result = OP_ERR
        else:
            bought_item['buyCount'] += 1
            pvp = _get_pvp_state()
            sec, field = score_key
            cur_score = int(pvp[sec].get(field, 5000))
            pvp[sec][field] = max(0, cur_score - int(bought_item['cost']))
            new_num = battle_data.add_item(bought_item['entry'], bought_item['stackCount'], save=False)
            item_diff = {
                'entry': bought_item['entry'],
                'num': new_num,
                'diff': bought_item['stackCount'],
            }
            _save()

    out = fastbuf_auto.encode_class(s2c_cls, {
        'result': result,
        'buyResult': {
            'slot': bought_item['slot'] if bought_item else slot,
            'shopEntry': bought_item['entry'] if bought_item else shop_entry,
            'buyCount': bought_item['buyCount'] if bought_item else 0,
            'cardList': [],
            'item': item_diff,
            'currency_info': _currency_info(),
            'shopItem': bought_item or {'slot': slot, 'entry': shop_entry, 'stackCount': 1, 'buyCount': 0, 'cost': 0, 'buyLimit': 1},
        },
    })
    return codec.Frame(opcode=s2c_opcode, payload=out).pack()


def _handle_shop_refresh(pvp_sec: str, shop_key: str, count_key: str, s2c_opcode: int, s2c_cls: str) -> bytes:
    pvp = _get_pvp_state()
    sec = pvp[pvp_sec]
    cnt = int(sec.get(count_key, 0)) + 1
    sec[count_key] = cnt
    base_entry = sec[shop_key][0]['entry'] if sec.get(shop_key) else 1301
    sec[shop_key] = _default_shop_items(base_entry)
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 20)
    _save()
    out = fastbuf_auto.encode_class(s2c_cls, {
        'result': OP_OK,
        'refreshCount': cnt,
        'currencyInfo': _currency_info(),
        'itemList': sec[shop_key],
        'ticket': {'entry': -1, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=s2c_opcode, payload=out).pack()


# ---------------------------------------------------------------------------
# 1. WorldBoss (149, 151, 153, 257, 259, 917, 1033)
# ---------------------------------------------------------------------------

def _build_world_boss_data() -> Dict[str, Any]:
    wb = _get_pvp_state()['world_boss']
    now = int(time.time())
    rankers: List[Dict[str, Any]] = [
        {'name': b['name'], 'faction': 1 if i % 2 == 0 else 2, 'damage_amount': b['bossDamage']}
        for i, b in enumerate(NPC_BOTS[:5])
    ]
    if wb['myDamage'] > 0:
        rankers.append({'name': DEFAULT_PLAYER_NAME, 'faction': 1, 'damage_amount': int(wb['myDamage'])})
    rankers.sort(key=lambda x: x['damage_amount'], reverse=True)
    my_rank = next((idx + 1 for idx, r in enumerate(rankers) if r['name'] == DEFAULT_PLAYER_NAME), 10)
    top = rankers[0]
    recorder = {'name': top['name'], 'faction': top['faction'], 'damage_amount': top['damage_amount']}
    return {
        'boss': {
            'entry': int(wb['entry']),
            'state': WB_STATE_AWAKE,
            'level': int(wb['level']),
            'curLife': int(wb['curLife']),
            'maxLife': int(wb['maxLife']),
            'ranker': rankers[:10],
            'begin_time': now - 600,
            'end_time': now + 3000,
            'drangon_knight': recorder,
            'history': {
                'history_winner': recorder,
                'last_winner': recorder,
                'record': [recorder],
            },
        },
        'user': {
            'entry': int(wb['entry']),
            'reborn_interval': int(wb['rebornInterval']),
            'att_strength_times': int(wb['attStrengthTimes']),
            'cri_strength_times': int(wb['criStrengthTimes']),
            'damage_amount': int(wb['myDamage']),
            'critical_fight': False,
            'pick_reward_flag': bool(wb['pickRewardFlag']),
            'rank': my_rank,
            'att_times': int(wb['attTimes']),
            'buy_times': int(wb['buyTimes']),
        },
        'stone': int(battle_data.PROGRESS_STATE.get('stone', 10000)),
        'courage': int(wb.get('courage', 1000)),
        'gold': int(battle_data.PROGRESS_STATE.get('gold', 100000)),
        'dam': int(wb['myDamage']),
        'reward_gold': 5000,
    }


def build_s2c_world_boss_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    if _rem(r) >= 4:
        _get_pvp_state()['world_boss']['entry'] = max(1, r.i32())
    out = fastbuf_auto.encode_class('S2C_WorldBossReq', {
        'result': OP_OK,
        'data': _build_world_boss_data(),
    })
    return codec.Frame(opcode=150, payload=out).pack()


def build_s2c_world_boss_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = r.i32() if _rem(r) >= 4 else 1
    cnt = r.i16() if _rem(r) >= 2 else 0
    card_ids = [r.i64() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 8 else []
    wb = _get_pvp_state()['world_boss']
    wb['entry'] = max(1, entry)
    if wb['attTimes'] > 0:
        wb['attTimes'] -= 1
    _save()

    boss_actor = battle_data._make_monster_actor(
        entry=max(1, entry),
        hp=int(wb['curLife']),
        attack=180,
        normal_skills=[162],
        default_skill=162,
        active_skill=162,
        level=int(wb['level']),
    )
    out = fastbuf_auto.encode_class('S2C_WorldBossCombat', {
        'result': OP_OK,
        'world_data': _build_world_boss_data(),
        'battle_data': {
            'seed': int(time.time()) & 0x7fffffff,
            'attacker': {'actor': _player_combat_actors(card_ids)},
            'defenderList': [{'actor': [boss_actor]}],
        },
        'is_end': False,
    })
    return codec.Frame(opcode=152, payload=out).pack()


def build_s2c_world_boss_encourage(payload: bytes) -> bytes:
    r = _skip_session(payload)
    _entry = r.i32() if _rem(r) >= 4 else 1
    enc_type = r.i32() if _rem(r) >= 4 else WB_ENCOURAGE_ATT
    wb = _get_pvp_state()['world_boss']
    if enc_type == WB_ENCOURAGE_ATT:
        wb['attStrengthTimes'] = min(10, int(wb['attStrengthTimes']) + 1)
    else:
        wb['criStrengthTimes'] = min(10, int(wb['criStrengthTimes']) + 1)
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 20)
    _save()
    out = fastbuf_auto.encode_class('S2C_WorldBossEncourage', {
        'result': OP_OK,
        'data': _build_world_boss_data(),
    })
    return codec.Frame(opcode=256, payload=out).pack()


def build_s2c_world_boss_reborn(payload: bytes) -> bytes:
    wb = _get_pvp_state()['world_boss']
    wb['rebornInterval'] = 0
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 20)
    _save()
    out = fastbuf_auto.encode_class('S2C_WorldBossReborn', {
        'result': OP_OK,
        'data': _build_world_boss_data(),
    })
    return codec.Frame(opcode=258, payload=out).pack()


def build_s2c_world_boss_gains(payload: bytes) -> bytes:
    wb = _get_pvp_state()['world_boss']
    wb['pickRewardFlag'] = True
    st = battle_data.PROGRESS_STATE
    st['gold'] = int(st.get('gold', 100000)) + 10000
    st['stone'] = int(st.get('stone', 10000)) + 50
    wb['courage'] = int(wb.get('courage', 1000)) + 100
    _save()
    reward = _empty_battle_reward()
    reward['gold'] = 10000
    reward['stone'] = 50
    reward['courage'] = 100
    out = fastbuf_auto.encode_class('S2C_WorldBossGains', {
        'result': OP_OK,
        'data': _build_world_boss_data(),
        'pos': 1,
        'reward': reward,
        'gold': int(st['gold']),
        'courage': int(wb['courage']),
        'stone': int(st['stone']),
    })
    return codec.Frame(opcode=260, payload=out).pack()


def build_s2c_world_boss_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    if _rem(r) >= 4:
        r.i32()  # entry
    bb = _decode_battle_back(r)
    dmg = max(10000, int(bb.get('damage_amount', 50000)))
    wb = _get_pvp_state()['world_boss']
    wb['myDamage'] = int(wb.get('myDamage', 0)) + dmg
    wb['curLife'] = max(1000, int(wb.get('curLife', 42000000)) - dmg)
    st = battle_data.PROGRESS_STATE
    st['gold'] = int(st.get('gold', 100000)) + 5000
    _save()
    out = fastbuf_auto.encode_class('S2C_WorldBossCombatEndReq', {
        'result': OP_OK,
        'world_data': _build_world_boss_data(),
        'gold': 5000,
    })
    return codec.Frame(opcode=918, payload=out).pack()


def build_s2c_world_boss_buy_times(payload: bytes) -> bytes:
    wb = _get_pvp_state()['world_boss']
    wb['attTimes'] = int(wb.get('attTimes', 0)) + 1
    wb['buyTimes'] = int(wb.get('buyTimes', 0)) + 1
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 50)
    _save()
    out = fastbuf_auto.encode_class('S2C_WorldBossBuyTimes', {
        'result': OP_OK,
        'data': _build_world_boss_data(),
    })
    return codec.Frame(opcode=1040, payload=out).pack()


# ---------------------------------------------------------------------------
# 2. ArenaLadder (1171..1312)
# ---------------------------------------------------------------------------

def _bot_to_arena_enemy(bot: Dict[str, Any], order_key: str = 'arenaOrder') -> Dict[str, Any]:
    return {
        'order': int(bot[order_key]),
        'targetId': int(bot['userId']),
        'target_type': 0,
        'team_power': int(bot['teamPower']),
        'level': int(bot['level']),
        'head_entry': int(bot['headEntry']),
        'head_frame_entry': int(bot['headFrameEntry']),
        'win_count': int(bot['winCount']),
        'name': bot['name'],
        'guild_name': bot['guildName'],
        'cardIdList': [bot['userId'] * 10 + i for i in range(len(bot['cards']))],
        'cardList': _bot_card_briefs(bot),
    }


def _pick_arena_opponents(self_order: int, order_key: str = 'arenaOrder') -> List[Dict[str, Any]]:
    candidates = [b for b in NPC_BOTS if b[order_key] != self_order]
    ahead = [b for b in candidates if b[order_key] < self_order]
    selected = ahead[-3:] if len(ahead) >= 3 else (ahead + candidates)[:3]
    return [_bot_to_arena_enemy(b, order_key) for b in selected]


def build_s2c_arena_ladder_info(payload: bytes) -> bytes:
    ar = _get_pvp_state()['arena']
    out = fastbuf_auto.encode_class('S2C_ArenaLadderInfo', {
        'result': OP_OK,
        'attackCount': int(ar['attackCount']),
        'totalFreeAttackCount': int(ar['totalFreeAttackCount']),
        'buyAttackCount': int(ar['buyAttackCount']),
        'remainAttackTime': int(ar['remainAttackTime']),
        'selfOrder': int(ar['selfOrder']),
        'bestOrder': int(ar['bestOrder']),
        'is_new_mail': False,
        'has_new_record': bool(ar['history']),
        'enemys': _pick_arena_opponents(int(ar['selfOrder']), 'arenaOrder'),
    })
    return codec.Frame(opcode=1280, payload=out).pack()


def build_s2c_arena_ladder_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    enemy_order = r.i32() if _rem(r) >= 4 else 14
    enemy_type = r.i32() if _rem(r) >= 4 else 0
    target_id = r.i64() if _rem(r) >= 8 else 30014
    cnt = r.i16() if _rem(r) >= 2 else 0
    card_ids = [r.i64() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 8 else []

    ar = _get_pvp_state()['arena']
    bot = _pick_bot(target_id, enemy_order)
    ar['lastTargetId'] = bot['userId']
    ar['lastTargetOrder'] = bot['arenaOrder']
    if ar['attackCount'] > 0:
        ar['attackCount'] -= 1
    _save()

    out = fastbuf_auto.encode_class('S2C_ArenaLadderCombat', {
        'result': OP_OK,
        'enemyType': enemy_type,
        'targetOrder': int(bot['arenaOrder']),
        'targetId': int(bot['userId']),
        'combatData': {
            'seed': int(time.time()) & 0x7fffffff,
            'attacker': {'actor': _player_combat_actors(card_ids)},
            'defenderList': [{'actor': _bot_combat_actors(bot)}],
        },
    })
    return codec.Frame(opcode=1172, payload=out).pack()


def build_s2c_arena_ladder_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    bb = _decode_battle_back(r)
    target_id = r.i64() if _rem(r) >= 8 else _get_pvp_state()['arena']['lastTargetId']
    _target_type = r.i32() if _rem(r) >= 4 else 0
    target_order = r.i32() if _rem(r) >= 4 else _get_pvp_state()['arena']['lastTargetOrder']

    ar = _get_pvp_state()['arena']
    is_win = bool(bb.get('result', True))
    old_order = int(ar['selfOrder'])
    new_order = old_order
    if is_win and 0 < target_order < old_order:
        new_order = target_order
        ar['selfOrder'] = new_order
        if new_order < int(ar['bestOrder']):
            ar['bestOrder'] = new_order

    ar['score'] = int(ar.get('score', 5000)) + (100 if is_win else 30)
    bot = _pick_bot(target_id, target_order)
    ar['history'].insert(0, {
        'target_name': bot['name'],
        'level': bot['level'],
        'head_entry': bot['headEntry'],
        'head_frame_entry': bot['headFrameEntry'],
        'combat_time': int(time.time()),
        'order_change': old_order - new_order,
        'is_attacker': True,
        'cur_order': new_order,
        'self_card_list': [],
        'oth_card_list': [],
        'target_id': bot['userId'],
    })
    ar['history'] = ar['history'][:20]

    st = battle_data.PROGRESS_STATE
    if is_win:
        st['gold'] = int(st.get('gold', 100000)) + 2000
    _save()

    reward = _empty_battle_reward()
    reward['gold'] = 2000 if is_win else 500
    reward['add_arena_ladder_score'] = 100 if is_win else 30

    out = fastbuf_auto.encode_class('S2C_ArenaLadderCombatEnd', {
        'result': OP_OK,
        'isWin': is_win,
        'is_new_mail': False,
        'curOrder': new_order,
        'bestOrder': int(ar['bestOrder']),
        'battleReward': reward,
        'curStone': int(st.get('stone', 10000)),
    })
    return codec.Frame(opcode=1174, payload=out).pack()


def build_s2c_arena_ladder_refresh_attack_time(payload: bytes) -> bytes:
    ar = _get_pvp_state()['arena']
    ar['remainAttackTime'] = 0
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 20)
    _save()
    out = fastbuf_auto.encode_class('S2C_ArenaLadderRefreshAttackTime', {
        'result': OP_OK,
        'attackCount': int(ar['attackCount']),
        'remainAttackTime': 0,
        'stone': int(st['stone']),
        'ticket': {'entry': -1, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=1176, payload=out).pack()


def build_s2c_arena_ladder_rank_list(payload: bytes) -> bytes:
    enemys = [_bot_to_arena_enemy(b, 'arenaOrder') for b in sorted(NPC_BOTS, key=lambda x: x['arenaOrder'])]
    out = fastbuf_auto.encode_class('S2C_ArenaLadderRankList', {
        'result': OP_OK,
        'enemys': enemys,
    })
    return codec.Frame(opcode=1284, payload=out).pack()


def build_s2c_arena_ladder_buy_attack(payload: bytes) -> bytes:
    ar = _get_pvp_state()['arena']
    ar['attackCount'] = int(ar['attackCount']) + 5
    ar['buyAttackCount'] = int(ar['buyAttackCount']) + 1
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 50)
    _save()
    out = fastbuf_auto.encode_class('S2C_ArenaLadderBuyAttack', {
        'result': OP_OK,
        'stone': int(st['stone']),
        'attackCount': int(ar['attackCount']),
        'buyAttackCount': int(ar['buyAttackCount']),
        'ticket': {'entry': -1, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=1286, payload=out).pack()


def build_s2c_get_arena_ladder_shop_info(payload: bytes) -> bytes:
    ar = _get_pvp_state()['arena']
    out = fastbuf_auto.encode_class('S2C_GetArenaLadderShopInfo', {
        'result': OP_OK,
        'itemList': ar['shop'],
    })
    return codec.Frame(opcode=1296, payload=out).pack()


def build_s2c_arena_ladder_shop_buy(payload: bytes) -> bytes:
    ar = _get_pvp_state()['arena']
    return _handle_shop_buy(ar['shop'], payload, ('arena', 'score'), 1298, 'S2C_ArenaLadderShopBuy')


def build_s2c_arena_ladder_shop_refresh(payload: bytes) -> bytes:
    return _handle_shop_refresh('arena', 'shop', 'shopRefreshCount', 1300, 'S2C_ArenaLadderShopRefresh')


def build_s2c_arena_ladder_combat_history(payload: bytes) -> bytes:
    ar = _get_pvp_state()['arena']
    out = fastbuf_auto.encode_class('S2C_ArenaLadderCombatHistory', {
        'result': OP_OK,
        'itemList': ar['history'],
    })
    return codec.Frame(opcode=1312, payload=out).pack()


# ---------------------------------------------------------------------------
# 3. LoLArena (1816..1861) & CrossArenaShop (2118..2129) & ArenaRankGift (4898)
# ---------------------------------------------------------------------------

def build_s2c_lol_arena_info(payload: bytes) -> bytes:
    lol = _get_pvp_state()['lol_arena']
    out = fastbuf_auto.encode_class('S2C_LoLArenaInfo', {
        'result': OP_OK,
        'attackCount': int(lol['attackCount']),
        'totalFreeAttackCount': int(lol['totalFreeAttackCount']),
        'buyAttackCount': int(lol['buyAttackCount']),
        'remainAttackTime': int(lol['remainAttackTime']),
        'selfOrder': int(lol['selfOrder']),
        'bestOrder': int(lol['bestOrder']),
        'is_new_mail': False,
        'lastSetFormationTime': int(time.time()) - 3600,
        'has_new_record': bool(lol['history']),
        'enemys': _pick_arena_opponents(int(lol['selfOrder']), 'lolOrder'),
    })
    return codec.Frame(opcode=1817, payload=out).pack()


def build_s2c_lol_arena_enter_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    enemy_order = r.i32() if _rem(r) >= 4 else 14
    enemy_type = r.i32() if _rem(r) >= 4 else 0
    target_id = r.i64() if _rem(r) >= 8 else 30014
    cnt = r.i16() if _rem(r) >= 2 else 0
    card_ids = [r.i64() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 8 else []

    lol = _get_pvp_state()['lol_arena']
    bot = _pick_bot(target_id, enemy_order)
    lol['lastTargetId'] = bot['userId']
    lol['lastTargetOrder'] = bot['lolOrder']
    if lol['attackCount'] > 0:
        lol['attackCount'] -= 1
    _save()

    out = fastbuf_auto.encode_class('S2C_LoLArenaEnterCombat', {
        'result': OP_OK,
        'enemyType': enemy_type,
        'targetOrder': int(bot['lolOrder']),
        'targetId': int(bot['userId']),
        'combatData': {
            'seed': int(time.time()) & 0x7fffffff,
            'attacker': {'actor': _player_combat_actors(card_ids)},
            'defenderList': [{'actor': _bot_combat_actors(bot)}],
        },
    })
    return codec.Frame(opcode=1825, payload=out).pack()


def build_s2c_lol_arena_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    bb = _decode_battle_back(r)
    target_id = r.i64() if _rem(r) >= 8 else _get_pvp_state()['lol_arena']['lastTargetId']
    _target_type = r.i32() if _rem(r) >= 4 else 0
    target_order = r.i32() if _rem(r) >= 4 else _get_pvp_state()['lol_arena']['lastTargetOrder']

    lol = _get_pvp_state()['lol_arena']
    is_win = bool(bb.get('result', True))
    old_order = int(lol['selfOrder'])
    new_order = old_order
    if is_win and 0 < target_order < old_order:
        new_order = target_order
        lol['selfOrder'] = new_order
        if new_order < int(lol['bestOrder']):
            lol['bestOrder'] = new_order

    lol['score'] = int(lol.get('score', 5000)) + (120 if is_win else 40)
    bot = _pick_bot(target_id, target_order)
    lol['history'].insert(0, {
        'target_name': bot['name'],
        'level': bot['level'],
        'head_entry': bot['headEntry'],
        'head_frame_entry': bot['headFrameEntry'],
        'combat_time': int(time.time()),
        'order_change': old_order - new_order,
        'is_attacker': True,
        'cur_order': new_order,
        'self_card_list': [],
        'oth_card_list': [],
        'target_id': bot['userId'],
    })
    lol['history'] = lol['history'][:20]

    st = battle_data.PROGRESS_STATE
    if is_win:
        st['gold'] = int(st.get('gold', 100000)) + 2500
    _save()

    reward = _empty_battle_reward()
    reward['gold'] = 2500 if is_win else 600
    reward['add_lol_arena_score'] = 120 if is_win else 40

    out = fastbuf_auto.encode_class('S2C_LoLArenaCombatEnd', {
        'result': OP_OK,
        'isWin': is_win,
        'is_new_mail': False,
        'curOrder': new_order,
        'bestOrder': int(lol['bestOrder']),
        'battleReward': reward,
        'curStone': int(st.get('stone', 10000)),
    })
    return codec.Frame(opcode=1827, payload=out).pack()


def build_s2c_lol_arena_refresh_attack_time(payload: bytes) -> bytes:
    lol = _get_pvp_state()['lol_arena']
    lol['remainAttackTime'] = 0
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 20)
    _save()
    out = fastbuf_auto.encode_class('S2C_LoLArenaRefreshAttackTime', {
        'result': OP_OK,
        'attackCount': int(lol['attackCount']),
        'remainAttackTime': 0,
        'stone': int(st['stone']),
        'ticket': {'entry': -1, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=1829, payload=out).pack()


def build_s2c_lol_arena_rank_list(payload: bytes) -> bytes:
    enemys = [_bot_to_arena_enemy(b, 'lolOrder') for b in sorted(NPC_BOTS, key=lambda x: x['lolOrder'])]
    out = fastbuf_auto.encode_class('S2C_LoLArenaRankList', {
        'result': OP_OK,
        'enemys': enemys,
    })
    return codec.Frame(opcode=1831, payload=out).pack()


def build_s2c_lol_arena_buy_attack(payload: bytes) -> bytes:
    lol = _get_pvp_state()['lol_arena']
    lol['attackCount'] = int(lol['attackCount']) + 5
    lol['buyAttackCount'] = int(lol['buyAttackCount']) + 1
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 50)
    _save()
    out = fastbuf_auto.encode_class('S2C_LoLArenaBuyAttack', {
        'result': OP_OK,
        'stone': int(st['stone']),
        'attackCount': int(lol['attackCount']),
        'buyAttackCount': int(lol['buyAttackCount']),
        'ticket': {'entry': -1, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=1833, payload=out).pack()


def build_s2c_get_lol_arena_shop_info(payload: bytes) -> bytes:
    lol = _get_pvp_state()['lol_arena']
    out = fastbuf_auto.encode_class('S2C_GetLoLArenaShopInfo', {
        'result': OP_OK,
        'itemList': lol['shop'],
    })
    return codec.Frame(opcode=1841, payload=out).pack()


def build_s2c_lol_arena_shop_buy(payload: bytes) -> bytes:
    lol = _get_pvp_state()['lol_arena']
    return _handle_shop_buy(lol['shop'], payload, ('lol_arena', 'score'), 1843, 'S2C_LoLArenaShopBuy')


def build_s2c_lol_arena_shop_refresh(payload: bytes) -> bytes:
    return _handle_shop_refresh('lol_arena', 'shop', 'shopRefreshCount', 1845, 'S2C_LoLArenaShopRefresh')


def build_s2c_lol_arena_combat_history(payload: bytes) -> bytes:
    lol = _get_pvp_state()['lol_arena']
    out = fastbuf_auto.encode_class('S2C_LoLArenaCombatHistory', {
        'result': OP_OK,
        'itemList': lol['history'],
    })
    return codec.Frame(opcode=1847, payload=out).pack()


def build_s2c_get_lol_arena_formation(payload: bytes) -> bytes:
    lol = _get_pvp_state()['lol_arena']
    out = fastbuf_auto.encode_class('S2C_GetLoLArenaFormation', {
        'result': OP_OK,
        'formation': lol['formation'],
    })
    return codec.Frame(opcode=1849, payload=out).pack()


def build_s2c_set_lol_arena_member(payload: bytes) -> bytes:
    r = _skip_session(payload)
    _ftype = r.i32() if _rem(r) >= 4 else 6
    cnt = r.i16() if _rem(r) >= 2 else 0
    mids = [r.i64() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 8 else []
    lol = _get_pvp_state()['lol_arena']
    if mids:
        lol['formation'] = {'card_id': mids, 'captain_id': mids[0]}
        _save()
    out = fastbuf_auto.encode_class('S2C_SetLoLArenaMember', {
        'result': OP_OK,
        'formation': lol['formation'],
    })
    return codec.Frame(opcode=1857, payload=out).pack()


def build_s2c_lol_arena_before_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    target_order = r.i32() if _rem(r) >= 4 else 14
    bot = _pick_bot(target_order=target_order)
    lol = _get_pvp_state()['lol_arena']
    disabled = set(lol.get('disabled_cards', []))
    card_info = [
        {'card_id': bot['userId'] * 10 + i, 'is_disable': 1 if (bot['userId'] * 10 + i) in disabled else 0}
        for i in range(len(bot['cards']))
    ]
    out = fastbuf_auto.encode_class('S2C_LoLArenaBeforeCombat', {
        'result': OP_OK,
        'card_info': card_info,
        'self_team_power': _player_power(),
        'enemy_team_power': int(bot['teamPower']),
    })
    return codec.Frame(opcode=1859, payload=out).pack()


def build_s2c_lol_arena_disable_card(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if _rem(r) >= 8 else 0
    target_order = r.i32() if _rem(r) >= 4 else 14
    bot = _pick_bot(target_order=target_order)
    lol = _get_pvp_state()['lol_arena']
    if card_id and card_id not in lol['disabled_cards']:
        lol['disabled_cards'].append(card_id)
        _save()
    out = fastbuf_auto.encode_class('S2C_LoLArenaDisableCard', {
        'result': OP_OK,
        'card_id': card_id,
        'self_team_power': _player_power(),
        'enemy_team_power': max(1000, int(bot['teamPower']) - 5000),
    })
    return codec.Frame(opcode=1861, payload=out).pack()


def build_s2c_get_cross_arena_shop_info(payload: bytes) -> bytes:
    cross = _get_pvp_state()['cross_arena']
    out = fastbuf_auto.encode_class('S2C_GetCrossArenaShopInfo', {
        'result': OP_OK,
        'itemList': cross['shop'],
    })
    return codec.Frame(opcode=2119, payload=out).pack()


def build_s2c_cross_arena_shop_buy(payload: bytes) -> bytes:
    cross = _get_pvp_state()['cross_arena']
    return _handle_shop_buy(cross['shop'], payload, ('cross_arena', 'score'), 2121, 'S2C_CrossArenaShopBuy')


def build_s2c_cross_arena_shop_refresh(payload: bytes) -> bytes:
    return _handle_shop_refresh('cross_arena', 'shop', 'shopRefreshCount', 2129, 'S2C_CrossArenaShopRefresh')


def build_s2c_req_arena_rank_gift(payload: bytes) -> bytes:
    r = _skip_session(payload)
    day_index = r.i32() if _rem(r) >= 4 else 0
    ar = _get_pvp_state()['arena']
    ranks = [
        {
            'user_id': b['userId'],
            'guild_id': 50001,
            'head_entry': b['headEntry'],
            'head_frame': b['headFrameEntry'],
            'order': b['arenaOrder'],
            'user_name': b['name'],
            'guild_name': b['guildName'],
        }
        for b in NPC_BOTS[:10]
    ]
    out = fastbuf_auto.encode_class('S2C_ReqArenaRankGift', {
        'result': OP_OK,
        'ranks': ranks,
        'selforder': int(ar['selfOrder']),
        'day_index': day_index,
    })
    return codec.Frame(opcode=4899, payload=out).pack()


# ---------------------------------------------------------------------------
# 4. Chamship (4370..4437)
# ---------------------------------------------------------------------------

def _chamship_targets(statuses: Dict[str, int]) -> List[Dict[str, Any]]:
    targets = []
    for idx, bot in enumerate(NPC_BOTS[:4]):
        st = int(statuses.get(str(idx), CHAMSHIP_TARGET_NOT_START))
        targets.append({
            'userId': bot['userId'],
            'headEntry': bot['headEntry'],
            'headFrameEntry': bot['headFrameEntry'],
            'totalWinCount': bot['winCount'],
            'nickName': bot['name'],
            'guildName': bot['guildName'],
            'level': bot['level'],
            'targetStatus': st,
            'serverSerialNum': 1,
            'teamPower': bot['teamPower'],
            'battleBriefInfos': [{'status': st, 'cardInfos': _bot_card_briefs(bot)}],
        })
    return targets


def build_s2c_chamship_sign_up(payload: bytes) -> bytes:
    ch = _get_pvp_state()['chamship']
    ch['signed_up'] = True
    ch['status'] = CHAMSHIP_OPEN
    st = battle_data.PROGRESS_STATE
    st['gold'] = int(st.get('gold', 100000)) + 1000
    ch['badge'] = int(ch.get('badge', 1000)) + 50
    _save()
    out = fastbuf_auto.encode_class('S2C_ChamshipSignUp', {
        'result': OP_OK,
        'gold': int(st['gold']),
        'stone': int(st.get('stone', 10000)),
        'championship_badge': int(ch['badge']),
        'itemList': [],
    })
    return codec.Frame(opcode=4371, payload=out).pack()


def build_s2c_chamship_get_info(payload: bytes) -> bytes:
    ch = _get_pvp_state()['chamship']
    out = fastbuf_auto.encode_class('S2C_ChamshipGetInfo', {
        'result': OP_OK,
        'championshipStatus': int(ch['status']),
        'remainTimes': int(ch['remainTimes']),
        'winTargets': int(ch['winTargets']),
        'floor': int(ch['floor']),
        'targetInfos': _chamship_targets(ch['targetStatuses']),
        'targetIdx': int(ch['targetIdx']),
        'roundIdx': int(ch['roundIdx']),
        'cardPosList': ch['cardPosList'],
    })
    return codec.Frame(opcode=4385, payload=out).pack()


def build_s2c_chamship_combat_begin(payload: bytes) -> bytes:
    r = _skip_session(payload)
    ch = _get_pvp_state()['chamship']
    cnt = r.i16() if _rem(r) >= 2 else 0
    card_ids: List[int] = []
    if cnt > 0 and _rem(r) >= 6:
        c_cnt = r.i16()
        card_ids = [r.i64() for _ in range(min(c_cnt, 10))] if _rem(r) >= c_cnt * 8 else []
        if card_ids:
            ch['cardPosList'] = [{'cardIds': card_ids, 'petEntry': 0}]
    if ch['remainTimes'] > 0:
        ch['remainTimes'] -= 1
    _save()

    t_idx = int(ch['targetIdx']) % 4
    bot = NPC_BOTS[t_idx]
    out = fastbuf_auto.encode_class('S2C_ChamshipCombatBegin', {
        'result': OP_OK,
        'combat_data': {
            'seed': int(time.time()) & 0x7fffffff,
            'attacker': {'actor': _player_combat_actors(card_ids)},
            'defenderList': [{'actor': _bot_combat_actors(bot)}],
        },
    })
    return codec.Frame(opcode=4375, payload=out).pack()


def build_s2c_chamship_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    bb = _decode_battle_back(r)
    is_win = bool(bb.get('result', True))
    ch = _get_pvp_state()['chamship']
    t_idx = int(ch['targetIdx']) % 4
    bot = NPC_BOTS[t_idx]
    promotion = False
    if is_win:
        ch['targetStatuses'][str(t_idx)] = CHAMSHIP_TARGET_WIN
        ch['winTargets'] = int(ch['winTargets']) + 1
        ch['totalWin'] = int(ch['totalWin']) + 1
        ch['targetIdx'] = (t_idx + 1) % 4
        if ch['winTargets'] >= 4:
            ch['floor'] = int(ch['floor']) + 1
            ch['winTargets'] = 0
            ch['targetStatuses'] = {}
            promotion = True
    else:
        ch['targetStatuses'][str(t_idx)] = CHAMSHIP_TARGET_FAILED

    ch['records'].insert(0, {
        'target_name': bot['name'],
        'level': bot['level'],
        'head_entry': bot['headEntry'],
        'head_frame_entry': bot['headFrameEntry'],
        'self_floor': int(ch['floor']),
        'combat_time': int(time.time()),
        'is_attacker': True,
        'is_win': is_win,
        'records': [],
        'target_id': bot['userId'],
        'server_serial_number': 1,
    })
    ch['records'] = ch['records'][:20]
    _save()

    out = fastbuf_auto.encode_class('S2C_ChamshipCombatEnd', {
        'result': OP_OK,
        'targetIdx': int(ch['targetIdx']),
        'roundIdx': int(ch['roundIdx']),
        'remainTimes': int(ch['remainTimes']),
        'winTargets': int(ch['winTargets']),
        'isWin': is_win,
        'promotion': promotion,
    })
    return codec.Frame(opcode=4377, payload=out).pack()


def build_s2c_chamship_combat_records(payload: bytes) -> bytes:
    ch = _get_pvp_state()['chamship']
    out = fastbuf_auto.encode_class('S2C_ChamshipCombatRecords', {
        'result': OP_OK,
        'records': ch['records'],
    })
    return codec.Frame(opcode=4373, payload=out).pack()


def build_s2c_chamship_daily_reward_status(payload: bytes) -> bytes:
    ch = _get_pvp_state()['chamship']
    goals = [
        {'entry': int(k), 'parameter': 1, 'status': int(v)}
        for k, v in ch['goalStatuses'].items()
    ]
    out = fastbuf_auto.encode_class('S2C_ChamshipDailyRewardStatus', {
        'result': OP_OK,
        'floor': int(ch['floor']),
        'totalWin': int(ch['totalWin']),
        'goalInfos': goals,
    })
    return codec.Frame(opcode=4387, payload=out).pack()


def build_s2c_chamship_get_daily_reward(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = r.i16() if _rem(r) >= 2 else 1
    ch = _get_pvp_state()['chamship']
    ch['goalStatuses'][str(entry)] = CHAMSHIP_GOAL_GOT
    st = battle_data.PROGRESS_STATE
    st['gold'] = int(st.get('gold', 100000)) + 3000
    st['stone'] = int(st.get('stone', 10000)) + 50
    ch['badge'] = int(ch.get('badge', 1000)) + 100
    _save()

    out = fastbuf_auto.encode_class('S2C_ChamshipGetDailyReward', {
        'result': OP_OK,
        'goalInfo': {'entry': entry, 'parameter': 1, 'status': CHAMSHIP_GOAL_GOT},
        'gold': int(st['gold']),
        'stone': int(st['stone']),
        'championship_badge': int(ch['badge']),
        'itemList': [],
    })
    return codec.Frame(opcode=4389, payload=out).pack()


def build_s2c_get_chamship_shop_info(payload: bytes) -> bytes:
    ch = _get_pvp_state()['chamship']
    out = fastbuf_auto.encode_class('S2C_GetChamshipShopInfo', {
        'result': OP_OK,
        'itemList': ch['shop'],
    })
    return codec.Frame(opcode=4391, payload=out).pack()


def build_s2c_chamship_shop_buy(payload: bytes) -> bytes:
    ch = _get_pvp_state()['chamship']
    return _handle_shop_buy(ch['shop'], payload, ('chamship', 'badge'), 4393, 'S2C_ChamshipShopBuy')


def build_s2c_chamship_shop_refresh(payload: bytes) -> bytes:
    return _handle_shop_refresh('chamship', 'shop', 'shopRefreshCount', 4401, 'S2C_ChamshipShopRefresh')


def build_s2c_chamship_floor_info(payload: bytes) -> bytes:
    floors = []
    for f_idx in range(1, 4):
        bots = NPC_BOTS[(f_idx - 1) * 4: f_idx * 4]
        floors.append({
            'floor': f_idx,
            'totalUser': len(bots),
            'floorUserInfoes': [
                {
                    'userId': b['userId'],
                    'headEntry': b['headEntry'],
                    'headFrameEntry': b['headFrameEntry'],
                    'nickName': b['name'],
                    'guildName': b['guildName'],
                    'level': b['level'],
                    'serverSerialNum': 1,
                    'teamPower': b['teamPower'],
                    'totalWinCount': b['winCount'],
                    'cardBriefInfos': [{'cardInfos': _bot_card_briefs(b)}],
                }
                for b in bots
            ],
        })
    out = fastbuf_auto.encode_class('S2C_ChamshipFloorInfo', {
        'result': OP_OK,
        'floorInfoes': floors,
    })
    return codec.Frame(opcode=4437, payload=out).pack()


# ---------------------------------------------------------------------------
# 5. CampWar (5125..5208, 跳过 5205 C2S_GETCAMPWARRANKLIST)
# ---------------------------------------------------------------------------

def _campwar_basics() -> Dict[str, Any]:
    cw = _get_pvp_state()['campwar']
    return {
        'season_id': int(cw['season_id']),
        'season_entry': int(cw['season_entry']),
        'war_defier_count': int(cw['war_defier_count']),
        'buy_ticket_count': int(cw['buy_ticket_count']),
        'win_boxs_process': int(cw['win_boxs_process']),
        'week_reward_mark': int(cw['week_reward_mark']),
        'week_resets_time': int(time.time()) + 86400 * 3,
        'war_defier_scroe': int(cw['war_defier_scroe']),
        'rank': int(cw['rank']),
        'week_index': 1,
    }


def _bot_to_campwar_client(bot: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'baseinfo': _bot_season_base(bot, bot['arenaOrder'], bot['campWarScore']),
        'defenders': [
            {
                'teamPower': int(bot['teamPower']),
                'cardInfos': _bot_card_briefs(bot),
                'petInfo': {'otherUid': bot['userId'], 'entry': bot['petEntry'], 'level': 10, 'quality': 1},
            }
        ],
        'liver_pos': [0, 1, 2, 3],
    }


def build_s2c_get_camp_war_data(payload: bytes) -> bytes:
    st = battle_data.PROGRESS_STATE
    out = fastbuf_auto.encode_class('S2C_GetCampWarData', {
        'result': OP_OK,
        'golds': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'ticket': 5,
        'campwar_data': _campwar_basics(),
        'rank_seven': [_bot_to_campwar_client(b) for b in NPC_BOTS[:7]],
    })
    return codec.Frame(opcode=5126, payload=out).pack()


def build_s2c_set_camp_war_defenders(payload: bytes) -> bytes:
    r = _skip_session(payload)
    cw = _get_pvp_state()['campwar']
    cnt = r.i16() if _rem(r) >= 2 else 0
    teams = []
    for _ in range(min(cnt, 5)):
        if _rem(r) < 2:
            break
        fc = r.i16()
        fighters = [r.i32() for _ in range(min(fc, 10))] if _rem(r) >= fc * 4 else []
        pet = r.i32() if _rem(r) >= 4 else 0
        teams.append({'fighter': fighters, 'pet': pet})
    if teams:
        cw['defend_formation'] = teams
        _save()
    out = fastbuf_auto.encode_class('S2C_SetCampWarDefenders', {'result': OP_OK})
    return codec.Frame(opcode=5128, payload=out).pack()


def build_s2c_camp_war_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    target_idx = r.i32() if _rem(r) >= 4 else 0
    cw = _get_pvp_state()['campwar']
    cw['lastTargetIndex'] = target_idx
    if cw['war_defier_count'] > 0:
        cw['war_defier_count'] -= 1
    _save()

    bot = NPC_BOTS[target_idx % len(NPC_BOTS)]
    out = fastbuf_auto.encode_class('S2C_CampWarCombat', {
        'result': OP_OK,
        'crewData': [{
            'seed': int(time.time()) & 0x7fffffff,
            'attacker': {'actor': _player_combat_actors()},
            'defenderList': [{'actor': _bot_combat_actors(bot)}],
        }],
    })
    return codec.Frame(opcode=5136, payload=out).pack()


def build_s2c_camp_war_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    cnt = r.i16() if _rem(r) >= 2 else 0
    is_win = True
    if cnt > 0 and _rem(r) >= 17:
        bb = _decode_battle_back(r)
        is_win = bool(bb.get('result', True))

    cw = _get_pvp_state()['campwar']
    t_idx = int(cw.get('lastTargetIndex', 0)) % len(NPC_BOTS)
    bot = NPC_BOTS[t_idx]
    old_rank = int(cw['rank'])
    diff = 60 if is_win else -10
    cw['war_defier_scroe'] = max(0, int(cw['war_defier_scroe']) + diff)
    if is_win:
        cw['win_boxs_process'] = int(cw['win_boxs_process']) + 1
        if old_rank > 1:
            cw['rank'] = old_rank - 1
    cw['stone'] = int(cw.get('stone', 1000)) + (50 if is_win else 15)
    _save()

    reward = _empty_battle_reward()
    reward['campwar_stone'] = 50 if is_win else 15

    out = fastbuf_auto.encode_class('S2C_CampWarCombatEnd', {
        'result': OP_OK,
        'is_win': is_win,
        'target_index': t_idx,
        'rounds_index': 0,
        'attacker_score': int(cw['war_defier_scroe']),
        'attacker_old_rank': old_rank,
        'attacker_new_rank': int(cw['rank']),
        'attacker_score_diff': diff,
        'defender_score': int(bot['campWarScore']),
        'defender_old_rank': int(bot['arenaOrder']),
        'defender_new_rank': int(bot['arenaOrder']),
        'defender_score_diff': 0,
        'attack_count': int(cw['war_defier_count']),
        'ticket_count': 5,
        'attacker': _player_season_base(cw['rank'], cw['war_defier_scroe']),
        'defender': _bot_season_base(bot, bot['arenaOrder'], bot['campWarScore']),
        'reward': reward,
        'campwar_data': _campwar_basics(),
        'ranks': [_bot_to_campwar_client(b) for b in NPC_BOTS[:7]],
        'fighers': [_bot_to_campwar_client(b) for b in NPC_BOTS[:3]],
    })
    return codec.Frame(opcode=5138, payload=out).pack()


def build_s2c_get_camp_war_targets(payload: bytes) -> bytes:
    out = fastbuf_auto.encode_class('S2C_GetCampWarTargets', {
        'result': OP_OK,
        'campwar_data': _campwar_basics(),
        'fighers': [_bot_to_campwar_client(b) for b in NPC_BOTS[8:11]],
    })
    return codec.Frame(opcode=5140, payload=out).pack()


def build_s2c_get_camp_war_history(payload: bytes) -> bytes:
    cw = _get_pvp_state()['campwar']
    out = fastbuf_auto.encode_class('S2C_GetCampWarHistory', {
        'result': OP_OK,
        'list': cw['history'],
    })
    return codec.Frame(opcode=5142, payload=out).pack()


def build_s2c_camp_war_shop_buy(payload: bytes) -> bytes:
    cw = _get_pvp_state()['campwar']
    return _handle_shop_buy(cw['shop'], payload, ('campwar', 'stone'), 5144, 'S2C_CampWarShopBuy')


def build_s2c_get_camp_war_box_reward(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = r.i32() if _rem(r) >= 4 else 1
    cw = _get_pvp_state()['campwar']
    cw['week_reward_mark'] = int(cw['week_reward_mark']) | (1 << max(0, entry % 16))
    st = battle_data.PROGRESS_STATE
    st['gold'] = int(st.get('gold', 100000)) + 3000
    cw['stone'] = int(cw.get('stone', 1000)) + 100
    _save()
    reward = _empty_battle_reward()
    reward['gold'] = 3000
    reward['campwar_stone'] = 100
    out = fastbuf_auto.encode_class('S2C_GetCampWarBoxReward', {
        'result': OP_OK,
        'win_boxs_process': int(cw['win_boxs_process']),
        'week_reward_mark': int(cw['week_reward_mark']),
        'reward': reward,
    })
    return codec.Frame(opcode=5154, payload=out).pack()


def build_s2c_get_camp_war_formation(payload: bytes) -> bytes:
    cw = _get_pvp_state()['campwar']
    out = fastbuf_auto.encode_class('S2C_GetCampWarFromation', {
        'result': OP_OK,
        'attack': cw['attack_formation'],
        'defend': cw['defend_formation'],
    })
    return codec.Frame(opcode=5204, payload=out).pack()


def build_s2c_get_camp_war_shop_info(payload: bytes) -> bytes:
    cw = _get_pvp_state()['campwar']
    out = fastbuf_auto.encode_class('S2C_GetCampWarShopInfo', {
        'result': OP_OK,
        'itemList': cw['shop'],
    })
    return codec.Frame(opcode=5208, payload=out).pack()


# ---------------------------------------------------------------------------
# 6. BrawlBattleField (5429..5476)
# ---------------------------------------------------------------------------

def _bot_to_brawl_ranking(bot: Dict[str, Any], rank: int) -> Dict[str, Any]:
    return {
        'user_base_info': _bot_season_base(bot, rank, bot['brawlScore']),
        'card_and_pet_info': {
            'power': int(bot['teamPower']),
            'card_infos': _bot_card_briefs(bot),
            'pet_info': {'otherUid': bot['userId'], 'entry': bot['petEntry'], 'level': 10, 'quality': 1},
        },
    }


def _player_brawl_ranking() -> Dict[str, Any]:
    br = _get_pvp_state()['brawl']
    return {
        'user_base_info': _player_season_base(br['ranking'], br['score']),
        'card_and_pet_info': {
            'power': _player_power(),
            'card_infos': _player_card_briefs(),
            'pet_info': {'otherUid': DEFAULT_USER_ID, 'entry': int(br['pet']), 'level': 10, 'quality': 1},
        },
    }


def build_s2c_brawl_info(payload: bytes) -> bytes:
    br = _get_pvp_state()['brawl']
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldInfo', {
        'result': OP_OK,
        'score': int(br['score']),
        'ranking': int(br['ranking']),
        'buy_times': int(br['buy_times']),
        'left_challenge_times': int(br['left_challenge_times']),
        'is_promote': bool(br['is_promote']),
        'promotion_reward_flag': int(br['promotion_reward_flag']),
        'is_choose_cards': bool(br['is_choose_cards']),
        'pet': int(br['pet']),
        'formation': list(br['formation']),
        'fighting_spirit_info': {'fighting_spirit_status': br['fighting_spirits']},
        'card_pool': [0, 1, 2, 3, 4, 5, 6, 7],
        'battle_card': list(br['battle_card']),
        'guess_card_entry': list(br['guess_card_entry']),
        'index_ranking': [_bot_to_brawl_ranking(b, i + 1) for i, b in enumerate(NPC_BOTS[:5])],
    })
    return codec.Frame(opcode=5430, payload=out).pack()


def build_s2c_brawl_set_battle_card(payload: bytes) -> bytes:
    r = _skip_session(payload)
    cnt = r.i16() if _rem(r) >= 2 else 0
    cards = [r.i32() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 4 else []
    if cards:
        _get_pvp_state()['brawl']['battle_card'] = cards
        _save()
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldSetBattleCardInfo', {'result': OP_OK})
    return codec.Frame(opcode=5432, payload=out).pack()


def build_s2c_brawl_card_guess(payload: bytes) -> bytes:
    r = _skip_session(payload)
    cnt = r.i16() if _rem(r) >= 2 else 0
    cards = [r.i32() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 4 else []
    if cards:
        _get_pvp_state()['brawl']['guess_card_entry'] = cards
        _save()
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldCardGuess', {'result': OP_OK})
    return codec.Frame(opcode=5440, payload=out).pack()


def build_s2c_brawl_set_defend_formation(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet = r.i32() if _rem(r) >= 4 else 0
    cnt = r.i16() if _rem(r) >= 2 else 0
    cards = [r.i32() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 4 else []
    br = _get_pvp_state()['brawl']
    br['defend_pet'] = pet
    if cards:
        br['defend_formation'] = cards
    _save()
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldSetDefendFormation', {'result': OP_OK})
    return codec.Frame(opcode=5442, payload=out).pack()


def build_s2c_brawl_get_defend_formation(payload: bytes) -> bytes:
    br = _get_pvp_state()['brawl']
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldGetDefendFormation', {
        'result': OP_OK,
        'pet_entry': int(br['defend_pet']),
        'card_entry': list(br['defend_formation']),
    })
    return codec.Frame(opcode=5444, payload=out).pack()


def build_s2c_brawl_choose_target(payload: bytes) -> bytes:
    br = _get_pvp_state()['brawl']
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldChooseTarget', {
        'result': OP_OK,
        'targets': [_bot_to_brawl_ranking(b, i + 8) for i, b in enumerate(NPC_BOTS[7:10])],
        'score': int(br['score']),
        'ranking': int(br['ranking']),
    })
    return codec.Frame(opcode=5446, payload=out).pack()


def build_s2c_brawl_get_fighting_spirit(payload: bytes) -> bytes:
    br = _get_pvp_state()['brawl']
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldGetFightingSpirit', {
        'result': OP_OK,
        'fighting_spirit_info': {'fighting_spirit_status': br['fighting_spirits']},
    })
    return codec.Frame(opcode=5448, payload=out).pack()


def build_s2c_brawl_choose_fighting_spirit(payload: bytes) -> bytes:
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldChooseFightingSpirit', {'result': OP_OK})
    return codec.Frame(opcode=5456, payload=out).pack()


def build_s2c_brawl_combat_begin(payload: bytes) -> bytes:
    r = _skip_session(payload)
    target_idx = r.i32() if _rem(r) >= 4 else 0
    _pet_entry = r.i32() if _rem(r) >= 4 else 0
    cnt = r.i16() if _rem(r) >= 2 else 0
    card_entries = [r.i32() for _ in range(min(cnt, 10))] if _rem(r) >= cnt * 4 else []

    br = _get_pvp_state()['brawl']
    br['lastTargetIndex'] = target_idx
    if card_entries:
        br['formation'] = card_entries
    if br['left_challenge_times'] > 0:
        br['left_challenge_times'] -= 1
    _save()

    bot = NPC_BOTS[(7 + target_idx) % len(NPC_BOTS)]
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldCombatBegin', {
        'result': OP_OK,
        'combat_data': {
            'seed': int(time.time()) & 0x7fffffff,
            'attacker': {'actor': _player_combat_actors()},
            'defenderList': [{'actor': _bot_combat_actors(bot)}],
        },
    })
    return codec.Frame(opcode=5458, payload=out).pack()


def build_s2c_brawl_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    bb = _decode_battle_back(r)
    is_win = bool(bb.get('result', True))

    br = _get_pvp_state()['brawl']
    t_idx = int(br.get('lastTargetIndex', 0))
    bot = NPC_BOTS[(7 + t_idx) % len(NPC_BOTS)]
    old_rank = int(br['ranking'])
    new_rank = max(1, old_rank - 1) if is_win else old_rank
    score_diff = 50 if is_win else -15
    br['ranking'] = new_rank
    br['score'] = max(0, int(br['score']) + score_diff)
    if new_rank <= 5:
        br['is_promote'] = True
    _save()

    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldCombatEnd', {
        'result': OP_OK,
        'ranking_from': old_rank,
        'ranking_to': new_rank,
        'is_win': is_win,
        'my_score': int(br['score']),
        'my_score_changed': score_diff,
        'target_score': int(bot['brawlScore']),
        'taerget_score_changed': -score_diff if is_win else 10,
        'defender': _bot_season_base(bot, 7 + t_idx, bot['brawlScore']),
        'attacker': _player_season_base(new_rank, br['score']),
        'drop_fighting_spirit': [102] if is_win else [],
        'fighting_spirit_info': {'fighting_spirit_status': br['fighting_spirits']},
        'index_ranking': [_bot_to_brawl_ranking(b, i + 1) for i, b in enumerate(NPC_BOTS[:5])],
    })
    return codec.Frame(opcode=5460, payload=out).pack()


def build_s2c_brawl_buy_challenge_times(payload: bytes) -> bytes:
    br = _get_pvp_state()['brawl']
    br['buy_times'] = int(br['buy_times']) + 1
    br['left_challenge_times'] = int(br['left_challenge_times']) + 1
    st = battle_data.PROGRESS_STATE
    st['stone'] = max(0, int(st.get('stone', 10000)) - 50)
    _save()
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldBuyChallengeTimes', {
        'result': OP_OK,
        'buy_times': int(br['buy_times']),
        'left_challenge_times': int(br['left_challenge_times']),
        'store': int(st['stone']),
    })
    return codec.Frame(opcode=5462, payload=out).pack()


def build_s2c_brawl_combat_log(payload: bytes) -> bytes:
    br = _get_pvp_state()['brawl']
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldCombatLog', {
        'result': OP_OK,
        'combat_log': {
            'update_time': int(time.time()),
            'combat_log': br['combat_logs'],
        },
    })
    return codec.Frame(opcode=5464, payload=out).pack()


def build_s2c_brawl_ranking(payload: bytes) -> bytes:
    ranking = [_bot_to_brawl_ranking(b, i + 1) for i, b in enumerate(NPC_BOTS)]
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldRanking', {
        'result': OP_OK,
        'my_ranking': _player_brawl_ranking(),
        'ranking': ranking,
    })
    return codec.Frame(opcode=5472, payload=out).pack()


def build_s2c_brawl_promotion_reward(payload: bytes) -> bytes:
    br = _get_pvp_state()['brawl']
    br['promotion_reward_flag'] = 1
    st = battle_data.PROGRESS_STATE
    st['gold'] = int(st.get('gold', 100000)) + 5000
    st['stone'] = int(st.get('stone', 10000)) + 100
    _save()
    reward = _empty_battle_reward()
    reward['gold'] = 5000
    reward['stone'] = 100
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldPromotionReward', {
        'result': OP_OK,
        'reward': reward,
    })
    return codec.Frame(opcode=5474, payload=out).pack()


def build_s2c_brawl_hall_of_fame(payload: bytes) -> bytes:
    hof = [
        {
            'server_id': 1,
            'player_name': b['name'],
            'player_head_entry': b['headEntry'],
            'month': 12 - i,
        }
        for i, b in enumerate(NPC_BOTS[:3])
    ]
    out = fastbuf_auto.encode_class('S2C_BrawlBattleFieldHallOfFame', {
        'result': OP_OK,
        'hall_of_fame': hof,
    })
    return codec.Frame(opcode=5476, payload=out).pack()


# ---------------------------------------------------------------------------
# 统一分发入口
# ---------------------------------------------------------------------------

_DISPATCH = {
    # WorldBoss
    149: build_s2c_world_boss_req,
    151: build_s2c_world_boss_combat,
    153: build_s2c_world_boss_encourage,
    257: build_s2c_world_boss_reborn,
    259: build_s2c_world_boss_gains,
    917: build_s2c_world_boss_combat_end,
    1033: build_s2c_world_boss_buy_times,
    # ArenaLadder
    1171: build_s2c_arena_ladder_combat,
    1173: build_s2c_arena_ladder_combat_end,
    1175: build_s2c_arena_ladder_refresh_attack_time,
    1177: build_s2c_arena_ladder_info,
    1283: build_s2c_arena_ladder_rank_list,
    1285: build_s2c_arena_ladder_buy_attack,
    1289: build_s2c_get_arena_ladder_shop_info,
    1297: build_s2c_arena_ladder_shop_buy,
    1299: build_s2c_arena_ladder_shop_refresh,
    1305: build_s2c_arena_ladder_combat_history,
    # LoLArena
    1816: build_s2c_lol_arena_info,
    1824: build_s2c_lol_arena_enter_combat,
    1826: build_s2c_lol_arena_combat_end,
    1828: build_s2c_lol_arena_refresh_attack_time,
    1830: build_s2c_lol_arena_rank_list,
    1832: build_s2c_lol_arena_buy_attack,
    1840: build_s2c_get_lol_arena_shop_info,
    1842: build_s2c_lol_arena_shop_buy,
    1844: build_s2c_lol_arena_shop_refresh,
    1846: build_s2c_lol_arena_combat_history,
    1848: build_s2c_get_lol_arena_formation,
    1856: build_s2c_set_lol_arena_member,
    1858: build_s2c_lol_arena_before_combat,
    1860: build_s2c_lol_arena_disable_card,
    # CrossArenaShop & ArenaRankGift
    2118: build_s2c_get_cross_arena_shop_info,
    2120: build_s2c_cross_arena_shop_buy,
    2128: build_s2c_cross_arena_shop_refresh,
    4898: build_s2c_req_arena_rank_gift,
    # Chamship
    4370: build_s2c_chamship_sign_up,
    4372: build_s2c_chamship_combat_records,
    4374: build_s2c_chamship_combat_begin,
    4376: build_s2c_chamship_combat_end,
    4384: build_s2c_chamship_get_info,
    4386: build_s2c_chamship_daily_reward_status,
    4388: build_s2c_chamship_get_daily_reward,
    4390: build_s2c_get_chamship_shop_info,
    4392: build_s2c_chamship_shop_buy,
    4400: build_s2c_chamship_shop_refresh,
    4436: build_s2c_chamship_floor_info,
    # CampWar
    5125: build_s2c_get_camp_war_data,
    5127: build_s2c_set_camp_war_defenders,
    5129: build_s2c_camp_war_combat,
    5137: build_s2c_camp_war_combat_end,
    5139: build_s2c_get_camp_war_targets,
    5141: build_s2c_get_camp_war_history,
    5143: build_s2c_camp_war_shop_buy,
    5153: build_s2c_get_camp_war_box_reward,
    5203: build_s2c_get_camp_war_formation,
    5207: build_s2c_get_camp_war_shop_info,
    # BrawlBattleField
    5429: build_s2c_brawl_info,
    5431: build_s2c_brawl_set_battle_card,
    5433: build_s2c_brawl_card_guess,
    5441: build_s2c_brawl_set_defend_formation,
    5443: build_s2c_brawl_get_defend_formation,
    5445: build_s2c_brawl_choose_target,
    5447: build_s2c_brawl_get_fighting_spirit,
    5449: build_s2c_brawl_choose_fighting_spirit,
    5457: build_s2c_brawl_combat_begin,
    5459: build_s2c_brawl_combat_end,
    5461: build_s2c_brawl_buy_challenge_times,
    5463: build_s2c_brawl_combat_log,
    5465: build_s2c_brawl_ranking,
    5473: build_s2c_brawl_promotion_reward,
    5475: build_s2c_brawl_hall_of_fame,
}

HANDLED_OPCODES = tuple(sorted(_DISPATCH.keys()))


def handle_pvp_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    """统一分发 PVP 与 WorldBoss 相关 C2S opcode，未命中返回 None。"""
    handler = _DISPATCH.get(opcode)
    if handler is None:
        return None
    return handler(payload)
