"""Outland, Dungeons (Normal / Elite / New), and Void (Tower / Rush) PVE protocol handlers.

Covers all 53 unhandled C2S->S2C opcode pairs:
  - Outland: 26 pairs (1089..5417)
  - Dungeons: 15 pairs (595..1894)
  - Void: 12 pairs (409..1938, skipping 2064/2066 handled by rank_data in stub_server)
Persists mode progress in battle_data.PROGRESS_STATE ('outland', 'dungeons', 'void')
and grants gold, stone, items, exp, and mode currencies via battle_data.save_progress().
"""
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

_TSV_DIR = battle_data._TSV_DIR


# ---------------------------------------------------------------------------
# Helpers & TSV Config Loaders
# ---------------------------------------------------------------------------

def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(str(val).strip())
    except (ValueError, TypeError):
        return default


def _read_tsv_rows(filename: str) -> List[List[str]]:
    path = os.path.join(_TSV_DIR, filename)
    if not os.path.exists(path):
        return []
    rows: List[List[str]] = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()  # header
        for line in f:
            line = line.rstrip('\r\n')
            if not line:
                continue
            cols = line.split('\t')
            if cols and cols[0].lstrip('-').isdigit():
                rows.append(cols)
    return rows


def _skip_session(payload: bytes) -> Optional[codec.FastBufReader]:
    if len(payload) < 16:
        return None
    r = codec.FastBufReader(payload)
    r.i64()  # userid
    r.i32()  # key
    r.i32()  # protocolKey
    return r


def _safe_i32(r: Optional[codec.FastBufReader], default: int = 0) -> int:
    if r is None or r.pos + 4 > len(r.data):
        return default
    return r.i32()


def _safe_u32(r: Optional[codec.FastBufReader], default: int = 0) -> int:
    if r is None or r.pos + 4 > len(r.data):
        return default
    return r.u32()


def _safe_i64(r: Optional[codec.FastBufReader], default: int = 0) -> int:
    if r is None or r.pos + 8 > len(r.data):
        return default
    return r.i64()


def _safe_u8(r: Optional[codec.FastBufReader], default: int = 0) -> int:
    if r is None or r.pos + 1 > len(r.data):
        return default
    return r.u8()


def _safe_bool(r: Optional[codec.FastBufReader], default: bool = False) -> bool:
    if r is None or r.pos + 1 > len(r.data):
        return default
    return r.bool()


def _safe_i64_list(r: Optional[codec.FastBufReader]) -> List[int]:
    if r is None or r.pos + 2 > len(r.data):
        return []
    cnt = r.i16()
    out: List[int] = []
    for _ in range(max(0, cnt)):
        if r.pos + 8 > len(r.data):
            break
        out.append(r.i64())
    return out


def _safe_dup_common(r: Optional[codec.FastBufReader]) -> Dict[str, Any]:
    if r is None or r.pos + 18 > len(r.data):
        return {
            'dupEntry': 0,
            'dupType': 0,
            'trenchEntry': 0,
            'battleEntry': 0,
            'stage': 0,
            'grade': 0,
        }
    return {
        'dupEntry': r.i32(),
        'dupType': r.i32(),
        'trenchEntry': r.i32(),
        'battleEntry': r.i32(),
        'stage': r.u8(),
        'grade': r.u8(),
    }


def _safe_battle_back(r: Optional[codec.FastBufReader]) -> Dict[str, Any]:
    if r is None or r.pos + 1 > len(r.data):
        return {'result': True, 'damage_amount': 12000, 'deaths': 0, 'time': 15}
    res = r.bool()
    dmg = int.from_bytes(r._take(8), 'little') if r.pos + 8 <= len(r.data) else 12000
    deaths = _safe_i32(r, 0)
    duration = _safe_i32(r, 15)
    return {'result': res, 'damage_amount': dmg, 'deaths': deaths, 'time': duration}


def _pack(s2c_opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(class_name, overrides)
    return codec.Frame(opcode=s2c_opcode, payload=payload).pack()


def _grant_rewards(gold: int = 0, stone: int = 0, exp: int = 0,
                   items: Optional[List[Tuple[int, int]]] = None,
                   outland_coin: int = 0, courage: int = 0,
                   temple_badge: int = 0, save: bool = True) -> List[Dict[str, int]]:
    """Grant currencies, exp (with player level-up), and items into PROGRESS_STATE."""
    ps = battle_data.PROGRESS_STATE
    if gold:
        ps['gold'] = max(0, int(ps.get('gold', 100000)) + gold)
    if stone:
        ps['stone'] = max(0, int(ps.get('stone', 10000)) + stone)
    if outland_coin:
        ps['outland_coin'] = max(0, int(ps.get('outland_coin', 5000)) + outland_coin)
    if courage:
        ps['courage'] = max(0, int(ps.get('courage', 0)) + courage)
    if temple_badge:
        ps['temple_badge'] = max(0, int(ps.get('temple_badge', 0)) + temple_badge)

    if exp > 0:
        u_lv = int(ps.get('level', 1))
        u_exp = int(ps.get('exp', 0)) + exp
        while u_lv < 99:
            need = battle_data.USER_LV_EXP.get(u_lv, u_lv * 10)
            if u_exp >= need:
                u_exp -= need
                u_lv += 1
            else:
                break
        ps['level'] = u_lv
        ps['exp'] = u_exp

    item_objs: List[Dict[str, int]] = []
    if items:
        for entry, cnt in items:
            if entry >= 0 and cnt > 0:
                new_total = battle_data.add_item(entry, cnt, save=False)
                item_objs.append({'entry': entry, 'num': new_total, 'diff': cnt})

    if save:
        battle_data.save_progress(ps)
    return item_objs


def _make_reward_dict(gold: int = 0, stone: int = 0, exp: int = 0,
                      items: Optional[List[Dict[str, int]]] = None,
                      outland_coin: int = 0, courage: int = 0) -> Dict[str, Any]:
    return {
        'gold': gold,
        'exp': exp,
        'courage': courage,
        'stone': stone,
        'outland_coin': outland_coin,
        'items': items or [],
        'need_add_drop_item': bool(items),
    }


def _make_currency_info() -> Dict[str, Any]:
    ps = battle_data.PROGRESS_STATE
    return {
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'outland_coin': int(ps.get('outland_coin', 5000)),
    }


def _build_combat_crew(card_ids: Optional[List[int]] = None,
                       monster_specs: Optional[List[Dict[str, Any]]] = None,
                       wave_cnt: int = 1) -> Dict[str, Any]:
    cids = [c for c in (card_ids or []) if c > 0] or [1001, 1002, 1003, 1004]
    attacker_actors = [battle_data._make_hero_actor(cid) for cid in cids]
    specs = monster_specs or [
        {'entry': 4, 'hp': 450, 'attack': 28, 'normalSkills': [162], 'defaultSkill': 162, 'activeSkill': -1, 'level': 10},
        {'entry': 5, 'hp': 380, 'attack': 24, 'normalSkills': [162], 'defaultSkill': 162, 'activeSkill': -1, 'level': 10},
    ]
    wave = {
        'actor': [
            battle_data._make_monster_actor(
                m.get('entry', 4), m.get('hp', 450), m.get('attack', 28),
                m.get('normalSkills'), m.get('defaultSkill', 162), m.get('activeSkill', -1),
                m.get('physicsDefence', 12), m.get('spellDefence', 12),
                m.get('critRate', 500), m.get('critDmg', 15000), m.get('hitRate', 9000),
                m.get('level', 10),
            )
            for m in specs
        ]
    }
    return {
        'seed': int(time.time()) & 0x7FFFFFFF,
        'attacker': {'actor': attacker_actors},
        'defenderList': [wave for _ in range(max(1, wave_cnt))],
    }


# ---------------------------------------------------------------------------
# Load TSV Configs
# ---------------------------------------------------------------------------

def _load_outland_configs() -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('outland_config.tsv.bytes'):
        eid = _to_int(cols[0], -1)
        if eid < 0:
            continue
        out[eid] = {
            'entry': eid,
            'name': cols[1] if len(cols) > 1 else f'Outland {eid}',
            'layer_map': _to_int(cols[3], eid) if len(cols) > 3 else eid,
        }
    if not out:
        out = {0: {'entry': 0, 'name': '溶火之心', 'layer_map': 0},
               1: {'entry': 1, 'name': '溶火之心', 'layer_map': 1}}
    return out


def _load_outland_shop_configs() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for cols in _read_tsv_rows('outland_shop_config.tsv.bytes'):
        if len(cols) < 10:
            continue
        eid = _to_int(cols[0], -1)
        g_entry = _to_int(cols[2], 793)
        stack = max(1, _to_int(cols[4], 1))
        limit = max(1, _to_int(cols[6], 1))
        cost = max(10, _to_int(cols[9], 500))
        if eid >= 0:
            items.append({
                'slot': len(items),
                'entry': eid,
                'goods_entry': g_entry,
                'stackCount': stack,
                'buyCount': 0,
                'cost': cost,
                'buyLimit': limit,
            })
        if len(items) >= 8:
            break
    if not items:
        items = [
            {'slot': 0, 'entry': 0, 'goods_entry': 793, 'stackCount': 1, 'buyCount': 0, 'cost': 200, 'buyLimit': 1},
            {'slot': 1, 'entry': 1, 'goods_entry': 797, 'stackCount': 1, 'buyCount': 0, 'cost': 200, 'buyLimit': 1},
        ]
    return items


def _load_dungeons_configs() -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('dungeons_config.tsv.bytes'):
        eid = _to_int(cols[0], -1)
        if eid < 0:
            continue
        out[eid] = {
            'entry': eid,
            'name': cols[1] if len(cols) > 1 else f'Dungeon {eid}',
            'level': _to_int(cols[2], 1) if len(cols) > 2 else 1,
            'map_type': _to_int(cols[4], 1) if len(cols) > 4 else 1,
        }
    if not out:
        out[0] = {'entry': 0, 'name': '彩虹山谷', 'level': 24, 'map_type': 1}
    return out


def _load_void_tower_configs() -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('void_tower_trench_config.tsv.bytes'):
        eid = _to_int(cols[0], -1)
        if eid < 0:
            continue
        drop_types = [x for x in (cols[6].split('|') if len(cols) > 6 else []) if x]
        drop_ids = [x for x in (cols[7].split('|') if len(cols) > 7 else []) if x]
        drop_params = [x for x in (cols[8].split('|') if len(cols) > 8 else []) if x]
        gold = 5000 + eid * 1000
        item_id = 858
        for i, dt in enumerate(drop_types):
            if dt == '1' and i < len(drop_params):
                gold = max(1000, _to_int(drop_params[i], gold))
            elif dt == '22' and i < len(drop_ids):
                item_id = max(1, _to_int(drop_ids[i], item_id))
        out[eid] = {'entry': eid, 'gold': gold, 'item_entry': item_id}
    if not out:
        out[0] = {'entry': 0, 'gold': 5000, 'item_entry': 858}
    return out


def _load_void_rush_configs() -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('void_rush_config.tsv.bytes'):
        eid = _to_int(cols[0], -1)
        if eid < 0:
            continue
        out[eid] = {
            'entry': eid,
            'level': _to_int(cols[2], 50) if len(cols) > 2 else 50,
            'monster_entry': _to_int(cols[6], 8) if len(cols) > 6 else 8,
        }
    if not out:
        out[0] = {'entry': 0, 'level': 50, 'monster_entry': 8}
    return out


OUTLAND_CONFIGS = _load_outland_configs()
OUTLAND_SHOP_TEMPLATE = _load_outland_shop_configs()
DUNGEONS_CONFIGS = _load_dungeons_configs()
VOID_TOWER_CONFIGS = _load_void_tower_configs()
VOID_RUSH_CONFIGS = _load_void_rush_configs()


# ---------------------------------------------------------------------------
# State Accessors in battle_data.PROGRESS_STATE
# ---------------------------------------------------------------------------

def _get_outland_state() -> Dict[str, Any]:
    ps = battle_data.PROGRESS_STATE
    ol = ps.setdefault('outland', {})
    ol.setdefault('remain_times', 3)
    ol.setdefault('buy_times_count', 0)
    ol.setdefault('max_buy_times_count', 5)
    ol.setdefault('ticket_num', 2)
    ol.setdefault('smash_times', 3)
    ol.setdefault('guild_contribution', 1000)
    ol.setdefault('cur_entry', 0)
    ol.setdefault('cur_map_entry', 0)
    ol.setdefault('discovery_points', [0, 1, 2])
    ol.setdefault('shop_refresh_count', 0)
    if 'shop_items' not in ol or not ol['shop_items']:
        ol['shop_items'] = [dict(x) for x in OUTLAND_SHOP_TEMPLATE]
    floors = ol.setdefault('floors', {})
    for eid in sorted(OUTLAND_CONFIGS.keys()):
        fl = floors.setdefault(str(eid), {})
        fl.setdefault('is_pass', False)
        fl.setdefault('remain', 1)
        fl.setdefault('clear_box_reward', False)
        fl.setdefault('boss_killed', False)
        fl.setdefault('common_reward', 0)
        fl.setdefault('perfect_reward', 0)
        fl.setdefault('damage', 0)
        fl.setdefault('buffs', [])
        fl.setdefault('events', [
            {'entry': 3, 'point': 10, 'state': 0},
            {'entry': 10, 'point': 20, 'state': 0},
        ])
    return ol


def _build_outland_titles(ol: Dict[str, Any]) -> List[Dict[str, Any]]:
    titles: List[Dict[str, Any]] = []
    floors = ol.get('floors', {})
    for eid in sorted(OUTLAND_CONFIGS.keys()):
        fl = floors.get(str(eid), {})
        titles.append({
            'entry': eid,
            'is_open': True,
            'progress': 100 if fl.get('is_pass') else 0,
            'have_rewards': fl.get('common_reward', 0) == 1 or fl.get('perfect_reward', 0) == 1,
            'dup_status': 2 if ol.get('cur_entry') == eid else 1,
        })
    return titles


def _build_outland_simple_data(ol: Dict[str, Any], entry: int) -> Dict[str, Any]:
    fl = ol.get('floors', {}).get(str(entry), {})
    return {
        'entry': entry,
        'clear_box_reward': bool(fl.get('clear_box_reward', False)),
        'is_pass_this': bool(fl.get('is_pass', False)),
        'is_new_map': False,
        'outland_sequence': 1,
        'bossInfo': [
            {
                'eventID': 10,
                'state': 2 if fl.get('boss_killed') else 0,
                'entry': entry,
                'point': 20,
                'progress': 100 if fl.get('boss_killed') else 0,
                'rewardStatus': fl.get('common_reward', 0),
                'personal_damage': int(fl.get('damage', 0)),
                'guild_damage': int(fl.get('damage', 0)),
                'commom_reward_status': fl.get('common_reward', 0),
                'pefect_reward_status': fl.get('perfect_reward', 0),
            }
        ],
        'droplist': {'itemList': []},
    }


def _build_outland_activity_data(ol: Dict[str, Any], entry: int) -> Dict[str, Any]:
    fl = ol.get('floors', {}).get(str(entry), {})
    return {
        'data': {
            'entry': entry,
            'events': fl.get('events', []),
            'last_event_index': 0,
            'buff_data': fl.get('buffs', []),
        },
        'activity_data': _build_outland_simple_data(ol, entry),
        'card_simple_data': {'self_card_data': []},
    }


def _build_outland_page(ol: Dict[str, Any]) -> Dict[str, Any]:
    floors = ol.get('floors', {})
    infos: List[Dict[str, Any]] = []
    for eid in sorted(OUTLAND_CONFIGS.keys()):
        fl = floors.get(str(eid), {})
        infos.append({
            'entry': eid,
            'is_pass': bool(fl.get('is_pass', False)),
            'remain': int(fl.get('remain', 1)),
            'money_type': 0,
            'cost_num': 0,
        })
    return {'floor_info': infos}


def _get_dungeons_state() -> Dict[str, Any]:
    ps = battle_data.PROGRESS_STATE
    dg = ps.setdefault('dungeons', {})
    dg.setdefault('dungeons_1_times', 2)
    dg.setdefault('dungeons_2_times', 2)
    dg.setdefault('buy_times_count', 0)
    dg.setdefault('cur_entry', 0)
    dg.setdefault('cur_level_entry', 0)
    dg.setdefault('cur_map_entry', 0)
    dg.setdefault('cleared_points', [])
    dg.setdefault('grades', {})
    dg.setdefault('elite_progress', 0)
    dg.setdefault('elite_cleared', {})
    return dg


def _build_dungeons_activity_data(dg: Dict[str, Any], entry: int) -> Dict[str, Any]:
    grade = int(dg.get('grades', {}).get(str(entry), 0))
    return {
        'data': {
            'entry': entry,
            'map_entry': int(dg.get('cur_map_entry', 0)),
            'events': [
                {'entry': 0, 'point': 10, 'state': 1 if 10 in dg.get('cleared_points', []) else 0},
                {'entry': 1, 'point': 20, 'state': 1 if 20 in dg.get('cleared_points', []) else 0},
            ],
            'last_event_index': 0,
            'user': [{'user_id': 10001, 'user_leader': 0, 'point': 0}],
            'buff_data': [],
        },
        'activity_data': {
            'entry': entry,
            'remain': int(dg.get('dungeons_1_times', 2)),
            'grade': grade,
            'opentime': 0,
        },
    }


def _build_elite_dungeons_data(dg: Dict[str, Any], dup_entry: int, elite_entry: int) -> Dict[str, Any]:
    cleared = dg.get('elite_cleared', {}).get(str(dup_entry), [])
    return {
        'data': {
            'entry': elite_entry,
            'map_entry': 0,
            'events': [{'entry': 0, 'point': 10, 'state': 1 if 10 in cleared else 0}],
            'last_event_index': 0,
            'user': [{'user_id': 10001, 'user_leader': 0, 'point': 0}],
            'buff_data': [],
        },
        'elite_data': {
            'entry': elite_entry,
            'remain': 3,
            'grade': 3 if cleared else 0,
            'opentime': 0,
        },
    }


def _get_void_state() -> Dict[str, Any]:
    ps = battle_data.PROGRESS_STATE
    vd = ps.setdefault('void', {})
    vd.setdefault('trench_entry', 0)
    vd.setdefault('battle_entry', 0)
    vd.setdefault('attack_times', 3)
    vd.setdefault('revive_gold_times', 0)
    vd.setdefault('revive_stone_times', 0)
    vd.setdefault('reward_flag', False)
    vd.setdefault('record', 0)
    vd.setdefault('stage', 0)
    vd.setdefault('smash_time', 0)
    if 'rush_list' not in vd or not vd['rush_list']:
        rush_entries = sorted(VOID_RUSH_CONFIGS.keys())[:3]
        vd['rush_list'] = [
            {
                'entry': e,
                'level': VOID_RUSH_CONFIGS[e]['level'],
                'time': int(time.time()) + 7200,
                'attack_times': 3,
                'state': 0,
            }
            for e in rush_entries
        ]
    return vd


def _build_void_tower_data(vd: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'trench_entry': int(vd.get('trench_entry', 0)),
        'battle_entry': int(vd.get('battle_entry', 0)),
        'attack_times': int(vd.get('attack_times', 3)),
        'revive_gold_times': int(vd.get('revive_gold_times', 0)),
        'revive_stone_times': int(vd.get('revive_stone_times', 0)),
        'reward_flag': bool(vd.get('reward_flag', False)),
        'record': int(vd.get('record', 0)),
        'stage': int(vd.get('stage', 0)),
        'smash_time': int(vd.get('smash_time', 0)),
        'voidrush_data': list(vd.get('rush_list', [])),
    }


# ---------------------------------------------------------------------------
# Outland Handlers (26 pairs)
# ---------------------------------------------------------------------------

def _handle_outland_data_req(payload: bytes) -> bytes:
    ol = _get_outland_state()
    return _pack(1090, 'S2C_OutlandDataReq', {
        'result': 0,
        'title': _build_outland_titles(ol),
        'ticket_num': int(ol.get('ticket_num', 2)),
        'remain_times': int(ol.get('remain_times', 3)),
        'buy_times_count': int(ol.get('buy_times_count', 0)),
        'max_buy_times_count': int(ol.get('max_buy_times_count', 5)),
        'buy_times_cost_stone': 50,
        'guild_contribution': int(ol.get('guild_contribution', 1000)),
    })


def _handle_outland_data_enter(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    use_ticket = _safe_bool(r, False)
    ol = _get_outland_state()
    ol['cur_entry'] = entry
    if use_ticket and int(ol.get('ticket_num', 0)) > 0:
        ol['ticket_num'] = int(ol['ticket_num']) - 1
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(1092, 'S2C_OutlandDataEnter', {
        'result': 0,
        'entry': entry,
        'data': _build_outland_activity_data(ol, entry),
        'ticket': {'entry': 1576, 'num': int(ol.get('ticket_num', 2)), 'diff': 0},
        'guild_contribution': int(ol.get('guild_contribution', 1000)),
        'remain_times': int(ol.get('remain_times', 3)),
        'buy_times_count': int(ol.get('buy_times_count', 0)),
        'max_buy_times_count': int(ol.get('max_buy_times_count', 5)),
        'buy_times_cost_stone': 50,
        'title': _build_outland_titles(ol),
        'discovery_data': {'point': list(ol.get('discovery_points', [0, 1, 2]))},
    })


def _handle_outland_combat_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    point = _safe_i32(r, 20)
    cids = _safe_i64_list(r)
    ol = _get_outland_state()
    ol['cur_entry'] = entry
    return _pack(1094, 'S2C_OutlandCombatReq', {
        'result': 0,
        'entry': entry,
        'point': point,
        'combat_data': _build_combat_crew(cids, wave_cnt=1),
        'reward_view': [],
        'simpleData': _build_outland_simple_data(ol, entry),
        'changeEventList': [],
    })


def _handle_outland_trigger_event(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    point = _safe_i32(r, 10)
    ol = _get_outland_state()
    fl = ol.get('floors', {}).get(str(entry), {})
    for ev in fl.get('events', []):
        if ev.get('point') == point:
            ev['state'] = 1
    items = _grant_rewards(gold=500, exp=20, items=[(793, 1)], outland_coin=50)
    return _pack(1096, 'S2C_OutlandTriggerEvent', {
        'result': 0,
        'entry': entry,
        'point': point,
        'changeItems': items,
        'changeEventList': [{'entry': 3, 'point': point, 'state': 1}],
    })


def _handle_outland_quit(payload: bytes) -> bytes:
    ol = _get_outland_state()
    return _pack(1104, 'S2C_OutlandQuit', {
        'result': 0,
        'box_item_list': {'itemList': []},
        'title': _build_outland_titles(ol),
    })


def _handle_outland_drop_event(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    point = _safe_i32(r, 10)
    items = _grant_rewards(gold=800, stone=10, items=[(793, 1)], outland_coin=80)
    ps = battle_data.PROGRESS_STATE
    return _pack(1140, 'S2C_OutlandDropEvent', {
        'result': 0,
        'point': point,
        'isPass': True,
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'reward': _make_reward_dict(gold=800, stone=10, items=items, outland_coin=80),
        'changeEventList': [{'entry': 3, 'point': point, 'state': 1}],
    })


def _handle_outland_combat_end_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    point = _safe_i32(r, 20)
    bb = _safe_battle_back(r)
    is_win = bool(bb.get('result', True))
    ol = _get_outland_state()
    fl = ol.get('floors', {}).setdefault(str(entry), {})
    items: List[Dict[str, int]] = []
    if is_win:
        fl['is_pass'] = True
        fl['boss_killed'] = True
        fl['common_reward'] = 1
        fl['perfect_reward'] = 1
        fl['damage'] = int(fl.get('damage', 0)) + int(bb.get('damage_amount', 12000))
        if int(ol.get('remain_times', 3)) > 0:
            ol['remain_times'] = int(ol['remain_times']) - 1
        items = _grant_rewards(gold=1500, stone=20, exp=40, items=[(793, 2)], outland_coin=150)
    else:
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    ps = battle_data.PROGRESS_STATE
    return _pack(1142, 'S2C_OutlandCombatEndReq', {
        'result': 0,
        'isWin': is_win,
        'entry': entry,
        'point': point,
        'reward': _make_reward_dict(
            gold=1500 if is_win else 0,
            stone=20 if is_win else 0,
            exp=40 if is_win else 0,
            items=items,
            outland_coin=150 if is_win else 0,
        ),
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'simpleData': _build_outland_simple_data(ol, entry),
        'changeEventList': [{'entry': 10, 'point': point, 'state': 2 if is_win else 0}],
        'data': list(fl.get('buffs', [])),
        'outland_battle_data': {'self_card_data': []},
        'remain_times': int(ol.get('remain_times', 3)),
    })


def _handle_outland_enter_next_floor(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    map_entry = _safe_i32(r, 1)
    ol = _get_outland_state()
    ol['cur_entry'] = entry
    ol['cur_map_entry'] = map_entry
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(1152, 'S2C_OutlandEnterNextFloorReq', {
        'result': 0,
        'entry': entry,
        'map_entry': map_entry,
        'data': _build_outland_activity_data(ol, entry),
    })


def _handle_outland_get_reward(payload: bytes) -> bytes:
    r = _skip_session(payload)
    _safe_i32(r, 0)
    _safe_i32(r, 0)
    point = _safe_i32(r, 10)
    items = _grant_rewards(gold=1000, stone=15, exp=25, items=[(797, 1)], outland_coin=100, courage=50)
    ps = battle_data.PROGRESS_STATE
    return _pack(1154, 'S2C_OutlandGetRewardReq', {
        'result': 0,
        'point': point,
        'phyForce': int(ps.get('phyForce', 120)),
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'eq': 0,
        'dragonTire': 0,
        'reward': _make_reward_dict(gold=1000, stone=15, exp=25, items=items, outland_coin=100, courage=50),
        'badge': int(ps.get('temple_badge', 0)),
        'courage': int(ps.get('courage', 0)),
        'outland_coin': int(ps.get('outland_coin', 5000)),
    })


def _handle_outland_get_monster_info(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    map_entry = _safe_i32(r, 0)
    point = _safe_i32(r, 20)
    return _pack(1302, 'S2C_OutlandGetMonsterInfo', {
        'result': 0,
        'entry': entry,
        'map_entry': map_entry,
        'point': point,
        'monster_info': {
            'power': 25000,
            'monster_desc': '溶火守卫',
            'title': [{'card_entry': 4, 'card_lv': 30}],
        },
    })


def _handle_outland_buffer_event(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    point = _safe_i32(r, 10)
    ol = _get_outland_state()
    fl = ol.get('floors', {}).setdefault(str(entry), {})
    buffs = fl.setdefault('buffs', [])
    if point not in buffs:
        buffs.append(point)
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(1304, 'S2C_OutlandBufferEventReq', {
        'result': 0,
        'data': list(buffs),
        'outland_battle_data': {'self_card_data': []},
        'changeEventList': [],
    })


def _handle_outland_get_floor_box_reward(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    ol = _get_outland_state()
    fl = ol.get('floors', {}).setdefault(str(entry), {})
    fl['clear_box_reward'] = True
    items = _grant_rewards(gold=2000, stone=30, exp=30, items=[(797, 2)], outland_coin=200)
    ps = battle_data.PROGRESS_STATE
    return _pack(1314, 'S2C_OutlandGetFloorBoxReward', {
        'result': 0,
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'reward': _make_reward_dict(gold=2000, stone=30, exp=30, items=items, outland_coin=200),
    })


def _handle_outland_shop_info(payload: bytes) -> bytes:
    ol = _get_outland_state()
    return _pack(1380, 'S2C_OutlandShopInfo', {
        'result': 0,
        'itemList': [
            {
                'slot': it['slot'],
                'entry': it['entry'],
                'stackCount': it['stackCount'],
                'buyCount': it['buyCount'],
                'cost': it['cost'],
                'buyLimit': it['buyLimit'],
            }
            for it in ol['shop_items']
        ],
    })


def _handle_outland_shop_buy(payload: bytes) -> bytes:
    r = _skip_session(payload)
    slot = _safe_i32(r, 0)
    shop_entry = _safe_i32(r, 0)
    ol = _get_outland_state()
    target = None
    for it in ol['shop_items']:
        if it['slot'] == slot or it['entry'] == shop_entry:
            target = it
            break
    if target is None:
        target = ol['shop_items'][0]
    cost = int(target.get('cost', 200))
    ps = battle_data.PROGRESS_STATE
    cur_coin = int(ps.get('outland_coin', 5000))
    if cur_coin >= cost:
        ps['outland_coin'] = cur_coin - cost
    target['buyCount'] = int(target.get('buyCount', 0)) + 1
    item_objs = _grant_rewards(items=[(int(target.get('goods_entry', 793)), int(target.get('stackCount', 1)))])
    bought_item = item_objs[0] if item_objs else {'entry': 793, 'num': 1, 'diff': 1}
    return _pack(1382, 'S2C_OutlandShopBuy', {
        'result': 0,
        'buyResult': {
            'slot': target['slot'],
            'shopEntry': target['entry'],
            'buyCount': target['buyCount'],
            'cardList': [],
            'item': bought_item,
            'currency_info': _make_currency_info(),
            'shopItem': {
                'slot': target['slot'],
                'entry': target['entry'],
                'stackCount': target['stackCount'],
                'buyCount': target['buyCount'],
                'cost': target['cost'],
                'buyLimit': target['buyLimit'],
            },
        },
    })


def _handle_outland_shop_refresh(payload: bytes) -> bytes:
    ol = _get_outland_state()
    ol['shop_refresh_count'] = int(ol.get('shop_refresh_count', 0)) + 1
    for it in ol['shop_items']:
        it['buyCount'] = 0
    ps = battle_data.PROGRESS_STATE
    cur_coin = int(ps.get('outland_coin', 5000))
    if cur_coin >= 50:
        ps['outland_coin'] = cur_coin - 50
    battle_data.save_progress(ps)
    return _pack(1384, 'S2C_OutlandShopRefresh', {
        'result': 0,
        'refreshCount': ol['shop_refresh_count'],
        'currencyInfo': _make_currency_info(),
        'itemList': [
            {
                'slot': it['slot'],
                'entry': it['entry'],
                'stackCount': it['stackCount'],
                'buyCount': it['buyCount'],
                'cost': it['cost'],
                'buyLimit': it['buyLimit'],
            }
            for it in ol['shop_items']
        ],
        'ticket': {'entry': 1576, 'num': int(ol.get('ticket_num', 2)), 'diff': 0},
    })


def _handle_outland_create_map(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    ol = _get_outland_state()
    ol['cur_entry'] = entry
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(1632, 'S2C_OutlandCreateMapReq', {
        'result': 0,
        'entry': entry,
        'map_entry': int(ol.get('cur_map_entry', 0)),
        'isNewMap': True,
        'data': _build_outland_activity_data(ol, entry),
        'goods': {'itemList': []},
    })


def _handle_outland_page_map(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    ol = _get_outland_state()
    return _pack(1634, 'S2C_OutlandPageMapReq', {
        'result': 0,
        'entry': entry,
        'page': _build_outland_page(ol),
    })


def _handle_outland_sweep(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    ol = _get_outland_state()
    if int(ol.get('smash_times', 3)) > 0:
        ol['smash_times'] = int(ol['smash_times']) - 1
    items = _grant_rewards(gold=2500, exp=50, items=[(793, 2)], outland_coin=250, temple_badge=5)
    ps = battle_data.PROGRESS_STATE
    return _pack(1648, 'S2C_OutlandSweepReq', {
        'result': 0,
        'entry': entry,
        'data': _build_outland_activity_data(ol, entry),
        'isNewMap': 0,
        'phyForce': int(ps.get('phyForce', 120)),
        'stone': int(ps.get('stone', 10000)),
        'map_entry': int(ol.get('cur_map_entry', 0)),
        'page': _build_outland_page(ol),
        'sweepData': {
            'floorDrop': [
                {
                    'entry': entry,
                    'add_exp': 50,
                    'add_outlandcoin': 250,
                    'goods': items,
                }
            ]
        },
        'reward': _make_reward_dict(gold=2500, exp=50, items=items, outland_coin=250),
        'outland_coin': int(ps.get('outland_coin', 5000)),
        'exp': int(ps.get('exp', 0)),
        'add_exp': 50,
        'level': int(ps.get('level', 1)),
        'smashItem': {'entry': 1576, 'num': int(ol.get('smash_times', 3)), 'diff': -1},
        'temple_badge': int(ps.get('temple_badge', 0)),
        'surplus_temple_badge': int(ps.get('temple_badge', 0)),
        'e_gain': 0,
    })


def _handle_outland_reset(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    ol = _get_outland_state()
    fl = ol.get('floors', {}).setdefault(str(entry), {})
    fl['is_pass'] = False
    fl['clear_box_reward'] = False
    fl['boss_killed'] = False
    fl['remain'] = 1
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(1925, 'S2C_OutlandResetReq', {
        'result': 0,
        'entry': entry,
        'ticket': {'entry': 1576, 'num': int(ol.get('ticket_num', 2)), 'diff': 0},
        'title': _build_outland_titles(ol),
    })


def _handle_outland_buy_smash_times(payload: bytes) -> bytes:
    r = _skip_session(payload)
    num = max(1, _safe_i32(r, 1))
    ol = _get_outland_state()
    ol['smash_times'] = int(ol.get('smash_times', 3)) + num
    ps = battle_data.PROGRESS_STATE
    cost = 50 * num
    if int(ps.get('stone', 10000)) >= cost:
        ps['stone'] = int(ps['stone']) - cost
    battle_data.save_progress(ps)
    return _pack(2069, 'S2C_OutlandBuySmashTimesReq', {
        'result': 0,
        'item': {'entry': 1576, 'num': int(ol['smash_times']), 'diff': num},
        'stone': int(ps.get('stone', 10000)),
    })


def _handle_outland_buy_enter_times(payload: bytes) -> bytes:
    ol = _get_outland_state()
    ps = battle_data.PROGRESS_STATE
    if int(ps.get('stone', 10000)) >= 50:
        ps['stone'] = int(ps['stone']) - 50
    ol['remain_times'] = int(ol.get('remain_times', 3)) + 1
    ol['buy_times_count'] = int(ol.get('buy_times_count', 0)) + 1
    battle_data.save_progress(ps)
    return _pack(4617, 'S2C_OutlandBuyEnterTimes', {
        'result': 0,
        'remain_times': int(ol['remain_times']),
        'buy_times_count': int(ol['buy_times_count']),
        'max_buy_times_count': int(ol.get('max_buy_times_count', 5)),
        'stone': int(ps.get('stone', 10000)),
        'buy_times_cost_stone': 50,
        'title': _build_outland_titles(ol),
        'card_simple_data': {'self_card_data': []},
    })


def _handle_outland_get_kill_monster_reward(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    point = _safe_i32(r, 20)
    is_get_all = _safe_bool(r, True)
    ol = _get_outland_state()
    fl = ol.get('floors', {}).setdefault(str(entry), {})
    fl['common_reward'] = 2
    fl['perfect_reward'] = 2
    items = _grant_rewards(gold=3000, stone=50, exp=30, items=[(797, 2)], outland_coin=300)
    return _pack(4625, 'S2C_OutlandGetKillMonsterReward', {
        'result': 0,
        'entry': entry,
        'point': point,
        'reward': _make_reward_dict(gold=3000, stone=50, exp=30, items=items, outland_coin=300),
        'simpleData': _build_outland_simple_data(ol, entry),
        'is_get_all': is_get_all,
        'title': _build_outland_titles(ol),
    })


def _handle_outland_progress_rank(payload: bytes) -> bytes:
    ps = battle_data.PROGRESS_STATE
    return _pack(4629, 'S2C_OutlandProgressRank', {
        'result': 0,
        'progressRankList': [
            {
                'userId': 10001,
                'level': int(ps.get('level', 1)),
                'name': str(ps.get('name', 'mt2crack1')),
                'headEntry': int(ps.get('headEntry', 0)),
                'headFrameEntry': int(ps.get('headFrameEntry', 0)),
                'progress': 10,
                'guild_name': 'MT2开荒团',
                'guildId': 1,
                'cards': [],
            }
        ],
    })


def _handle_outland_damage_rank(payload: bytes) -> bytes:
    ps = battle_data.PROGRESS_STATE
    ol = _get_outland_state()
    dmg = sum(int(fl.get('damage', 0)) for fl in ol.get('floors', {}).values())
    row = {
        'userId': 10001,
        'level': int(ps.get('level', 1)),
        'name': str(ps.get('name', 'mt2crack1')),
        'headEntry': int(ps.get('headEntry', 0)),
        'headFrameEntry': int(ps.get('headFrameEntry', 0)),
        'damage': max(12000, dmg),
        'cards': [],
    }
    return _pack(4631, 'S2C_OutlandDamageRank', {
        'result': 0,
        'totalDmgRankList': [row],
        'singleDmgRankList': [row],
    })


def _handle_sync_outland_map_data(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    ol = _get_outland_state()
    return _pack(4633, 'S2C_SyncOutlandMapData', {
        'result': 0,
        'entry': entry,
        'simpleData': _build_outland_simple_data(ol, entry),
        'changeEventList': [],
    })


def _handle_outland_map_data(payload: bytes) -> bytes:
    r = _skip_session(payload)
    ol = _get_outland_state()
    if r is not None and r.pos + 2 <= len(r.data):
        cnt = r.i16()
        pts = [r.i16() for _ in range(max(0, min(cnt, 256))) if r.pos + 2 <= len(r.data)]
        if pts:
            ol['discovery_points'] = pts
            battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(5424, 'S2C_OutlandMapDataReq', {'result': 0})


# ---------------------------------------------------------------------------
# Dungeons Handlers (15 pairs)
# ---------------------------------------------------------------------------

def _handle_dungeons_data_req(payload: bytes) -> bytes:
    dg = _get_dungeons_state()
    return _pack(596, 'S2C_DungeonsDataReq', {
        'result': 0,
        'dungeons_1_times': int(dg.get('dungeons_1_times', 2)),
        'dungeons_2_times': int(dg.get('dungeons_2_times', 2)),
        'dungeons_1_is_open': True,
        'dungeons_2_is_open': True,
    })


def _handle_dungeons_enter(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    level_entry = _safe_i32(r, 0)
    dg = _get_dungeons_state()
    dg['cur_entry'] = entry
    dg['cur_level_entry'] = level_entry
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    ps = battle_data.PROGRESS_STATE
    return _pack(598, 'S2C_DungeonsEnter', {
        'result': 0,
        'entry': entry,
        'level_entry': level_entry,
        'data': _build_dungeons_activity_data(dg, entry),
        'phyForce': int(ps.get('phyForce', 120)),
        'ticket': {'entry': 1423, 'num': 1, 'diff': 0},
    })


def _handle_dungeons_quit(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    dg = _get_dungeons_state()
    grade = int(dg.get('grades', {}).get(str(entry), 3))
    ps = battle_data.PROGRESS_STATE
    return _pack(600, 'S2C_DungeonsQuit', {
        'result': 0,
        'entry': entry,
        'grade': grade,
        'data': _build_dungeons_activity_data(dg, entry),
        'reward_type': [],
        'reward': [],
        'get_gold': 0,
        'get_exp': 0,
        'gold': int(ps.get('gold', 100000)),
        'exp': int(ps.get('exp', 0)),
    })


def _handle_dungeons_trigger_event(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    _safe_i32(r, 0)  # map_entry
    point = _safe_i32(r, 10)
    dg = _get_dungeons_state()
    pts = dg.setdefault('cleared_points', [])
    if point not in pts:
        pts.append(point)
    items = _grant_rewards(gold=1200, stone=10, exp=25, items=[(700, 1)], courage=40)
    ps = battle_data.PROGRESS_STATE
    return _pack(608, 'S2C_DungeonsTriggerEvent', {
        'result': 0,
        'point': point,
        'isPass': True,
        'data': _build_dungeons_activity_data(dg, entry),
        'phyForce': int(ps.get('phyForce', 120)),
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'eq': 0,
        'dragonTire': 0,
        'reward': _make_reward_dict(gold=1200, stone=10, exp=25, items=items, courage=40),
        'cards': [],
        'badge': int(ps.get('temple_badge', 0)),
        'courage': int(ps.get('courage', 0)),
    })


def _handle_dungeons_target_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    point = _safe_i32(r, 10)
    return _pack(612, 'S2C_DungeonsTargetReq', {
        'result': 0,
        'point': point,
        'combatEffectivness': 15000,
    })


def _handle_elite_dungeons_data_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_entry = _safe_i32(r, 0)
    dg = _get_dungeons_state()
    return _pack(792, 'S2C_EliteDungeonsDataReq', {
        'result': 0,
        'dup_entry': dup_entry,
        'data': [_build_elite_dungeons_data(dg, dup_entry, 0)],
    })


def _handle_elite_dungeons_enter(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_entry = _safe_i32(r, 0)
    elite_entry = _safe_i32(r, 0)
    dg = _get_dungeons_state()
    ps = battle_data.PROGRESS_STATE
    return _pack(800, 'S2C_EliteDungeonsEnter', {
        'result': 0,
        'dup_entry': dup_entry,
        'elite_entry': elite_entry,
        'data': _build_elite_dungeons_data(dg, dup_entry, elite_entry),
        'phyForce': int(ps.get('phyForce', 120)),
    })


def _handle_elite_dungeons_quit(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_entry = _safe_i32(r, 0)
    elite_entry = _safe_i32(r, 0)
    dg = _get_dungeons_state()
    ps = battle_data.PROGRESS_STATE
    return _pack(802, 'S2C_EliteDungeonsQuit', {
        'result': 0,
        'dup_entry': dup_entry,
        'elite_entry': elite_entry,
        'grade': 3,
        'data': _build_elite_dungeons_data(dg, dup_entry, elite_entry),
        'reward': [],
        'gold': int(ps.get('gold', 100000)),
        'exp': int(ps.get('exp', 0)),
        'elite_progress': int(dg.get('elite_progress', 0)),
    })


def _handle_elite_dungeons_trigger_event(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_entry = _safe_i32(r, 0)
    elite_entry = _safe_i32(r, 0)
    point = _safe_i32(r, 10)
    dg = _get_dungeons_state()
    ec = dg.setdefault('elite_cleared', {}).setdefault(str(dup_entry), [])
    if point not in ec:
        ec.append(point)
    dg['elite_progress'] = max(int(dg.get('elite_progress', 0)), dup_entry + 1)
    items = _grant_rewards(gold=2000, stone=20, exp=40, items=[(701, 1)], courage=60)
    ps = battle_data.PROGRESS_STATE
    return _pack(804, 'S2C_EliteDungeonsTriggerEvent', {
        'result': 0,
        'dup_entry': dup_entry,
        'elite_entry': elite_entry,
        'point': point,
        'isPass': True,
        'data': _build_elite_dungeons_data(dg, dup_entry, elite_entry),
        'phyForce': int(ps.get('phyForce', 120)),
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'eq': 0,
        'dragonTire': 0,
        'reward': _make_reward_dict(gold=2000, stone=20, exp=40, items=items, courage=60),
        'cards': [],
        'badge': int(ps.get('temple_badge', 0)),
        'courage': int(ps.get('courage', 0)),
    })


def _handle_dungeons_combat_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    _safe_i32(r, 0)  # entry
    _safe_i32(r, 0)  # map_entry
    point = _safe_i32(r, 10)
    cids = _safe_i64_list(r)
    return _pack(904, 'S2C_DungeonsCombatReq', {
        'result': 0,
        'point': point,
        'combat_data': _build_combat_crew(cids, wave_cnt=2),
        'reward_view': [],
    })


def _handle_dungeons_combat_end_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = _safe_i32(r, 0)
    _safe_i32(r, 0)  # map_entry
    point = _safe_i32(r, 10)
    bb = _safe_battle_back(r)
    is_pass = bool(bb.get('result', True))
    dg = _get_dungeons_state()
    items: List[Dict[str, int]] = []
    if is_pass:
        dg.setdefault('grades', {})[str(entry)] = 3
        items = _grant_rewards(gold=1800, stone=15, exp=35, items=[(700, 2)], courage=50)
    else:
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    ps = battle_data.PROGRESS_STATE
    return _pack(912, 'S2C_DungeonsCombatEndReq', {
        'result': 0,
        'point': point,
        'reward': _make_reward_dict(
            gold=1800 if is_pass else 0,
            stone=15 if is_pass else 0,
            exp=35 if is_pass else 0,
            items=items,
            courage=50 if is_pass else 0,
        ),
        'grade': 3 if is_pass else 0,
        'courage': int(ps.get('courage', 0)),
        'is_pass': is_pass,
        'level': int(ps.get('level', 1)),
        'exp': int(ps.get('exp', 0)),
        'phyForce': int(ps.get('phyForce', 120)),
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
        'eq': 0,
        'cards': [],
        'data': _build_dungeons_activity_data(dg, entry),
    })


def _handle_new_dungeons_combat_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_data = _safe_dup_common(r)
    cids = _safe_i64_list(r)
    dg = _get_dungeons_state()
    dg['cur_entry'] = int(dup_data.get('dupEntry', 0))
    ps = battle_data.PROGRESS_STATE
    return _pack(1044, 'S2C_NewDungeonsCombatReq', {
        'result': 0,
        'dupData': dup_data,
        'combat_data': _build_combat_crew(cids, wave_cnt=2),
        'phyForce': int(ps.get('phyForce', 120)),
        'reward_view': [],
    })


def _handle_new_dungeons_combat_end_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_data = _safe_dup_common(r)
    bb = _safe_battle_back(r)
    is_pass = bool(bb.get('result', True))
    dg = _get_dungeons_state()
    entry = int(dup_data.get('dupEntry', 0))
    items: List[Dict[str, int]] = []
    if is_pass:
        dup_data['grade'] = 3
        dg.setdefault('grades', {})[str(entry)] = 3
        if entry % 2 == 0 and int(dg.get('dungeons_1_times', 2)) > 0:
            dg['dungeons_1_times'] = int(dg['dungeons_1_times']) - 1
        elif entry % 2 == 1 and int(dg.get('dungeons_2_times', 2)) > 0:
            dg['dungeons_2_times'] = int(dg['dungeons_2_times']) - 1
        items = _grant_rewards(gold=2200, stone=20, exp=45, items=[(700, 2)], temple_badge=5)
    else:
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    ps = battle_data.PROGRESS_STATE
    return _pack(1046, 'S2C_NewDungeonsCombatEndReq', {
        'result': 0,
        'dupData': dup_data,
        'reward': _make_reward_dict(
            gold=2200 if is_pass else 0,
            stone=20 if is_pass else 0,
            exp=45 if is_pass else 0,
            items=items,
        ),
        'grade': 3 if is_pass else 0,
        'is_pass': is_pass,
        'level': int(ps.get('level', 1)),
        'exp': int(ps.get('exp', 0)),
        'phyForce': int(ps.get('phyForce', 120)),
        'cards': [],
        'dungeons_1_times': int(dg.get('dungeons_1_times', 2)),
        'dungeons_2_times': int(dg.get('dungeons_2_times', 2)),
        'temple_badge': int(ps.get('temple_badge', 0)),
        'surplus_temple_badge': int(ps.get('temple_badge', 0)),
        'ticket': {'entry': 1423, 'num': 1, 'diff': 0},
        'e_gain': 0,
    })


def _handle_dungeons_buy_times_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_data = _safe_dup_common(r)
    times = max(1, _safe_i32(r, 1))
    dg = _get_dungeons_state()
    entry = int(dup_data.get('dupEntry', 0))
    if entry % 2 == 0:
        dg['dungeons_1_times'] = int(dg.get('dungeons_1_times', 2)) + times
    else:
        dg['dungeons_2_times'] = int(dg.get('dungeons_2_times', 2)) + times
    dg['buy_times_count'] = int(dg.get('buy_times_count', 0)) + times
    ps = battle_data.PROGRESS_STATE
    cost = 50 * times
    if int(ps.get('stone', 10000)) >= cost:
        ps['stone'] = int(ps['stone']) - cost
    battle_data.save_progress(ps)
    return _pack(1048, 'S2C_DungeonsBuyTimesReq', {
        'result': 0,
        'dupData': dup_data,
        'times': times,
    })


def _handle_new_dungeons_smash(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_data = _safe_dup_common(r)
    times = max(1, _safe_i32(r, 1))
    dg = _get_dungeons_state()
    entry = int(dup_data.get('dupEntry', 0))
    if entry % 2 == 0:
        dg['dungeons_1_times'] = max(0, int(dg.get('dungeons_1_times', 2)) - times)
    else:
        dg['dungeons_2_times'] = max(0, int(dg.get('dungeons_2_times', 2)) - times)
    items = _grant_rewards(gold=2000 * times, exp=35 * times, items=[(700, times)], temple_badge=3 * times)
    ps = battle_data.PROGRESS_STATE
    return _pack(1895, 'S2C_NewDungeonsSmash', {
        'result': 0,
        'dupData': dup_data,
        'reward': [_make_reward_dict(gold=2000 * times, exp=35 * times, items=items)],
        'level': int(ps.get('level', 1)),
        'exp': int(ps.get('exp', 0)),
        'phyForce': int(ps.get('phyForce', 120)),
        'item': items[0] if items else {'entry': 700, 'num': 1, 'diff': 1},
        'phyForce_passtime': 0,
        'ticket': {'entry': 1423, 'num': 1, 'diff': 0},
        'dungeons_1_times': int(dg.get('dungeons_1_times', 2)),
        'dungeons_2_times': int(dg.get('dungeons_2_times', 2)),
        'times': times,
        'temple_badge': int(ps.get('temple_badge', 0)),
        'surplus_temple_badge': int(ps.get('temple_badge', 0)),
        'e_gain': 0,
    })


# ---------------------------------------------------------------------------
# Void Handlers (12 pairs; 2064 & 2066 skipped as handled in stub_server.py)
# ---------------------------------------------------------------------------

def _handle_void_tower_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    flag = _safe_i32(r, 0)
    vd = _get_void_state()
    return _pack(512, 'S2C_VoidTowerReq', {
        'result': 0,
        'data': _build_void_tower_data(vd),
        'flag': flag,
    })


def _handle_void_tower_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    cids = _safe_i64_list(r)
    vd = _get_void_state()
    return _pack(514, 'S2C_VoidTowerCombat', {
        'result': 0,
        'dupData': _build_void_tower_data(vd),
        'combat_data': _build_combat_crew(cids, wave_cnt=2),
    })


def _handle_void_tower_forward(payload: bytes) -> bytes:
    vd = _get_void_state()
    cur_trench = int(vd.get('trench_entry', 0))
    cfg = VOID_TOWER_CONFIGS.get(cur_trench, {'gold': 5000, 'item_entry': 858})
    items = _grant_rewards(gold=cfg['gold'], stone=20, exp=30, items=[(cfg['item_entry'], 1)], save=False)
    vd['trench_entry'] = cur_trench + 1
    vd['record'] = max(int(vd.get('record', 0)), vd['trench_entry'])
    vd['reward_flag'] = False
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(516, 'S2C_VoidTowerForward', {
        'result': 0,
        'isPass': True,
        'isEnd': False,
        'dupData': _build_void_tower_data(vd),
        'dragonTire': 0,
        'reward': _make_reward_dict(gold=cfg['gold'], stone=20, exp=30, items=items),
        'reborn_times': 0,
    })


def _handle_void_tower_revive(payload: bytes) -> bytes:
    r = _skip_session(payload)
    cost_type = _safe_i32(r, 0)
    vd = _get_void_state()
    ps = battle_data.PROGRESS_STATE
    if cost_type == 1:
        vd['revive_stone_times'] = int(vd.get('revive_stone_times', 0)) + 1
        if int(ps.get('stone', 10000)) >= 50:
            ps['stone'] = int(ps['stone']) - 50
    else:
        vd['revive_gold_times'] = int(vd.get('revive_gold_times', 0)) + 1
        if int(ps.get('gold', 100000)) >= 2000:
            ps['gold'] = int(ps['gold']) - 2000
    battle_data.save_progress(ps)
    return _pack(518, 'S2C_VoidTowerRevive', {
        'result': 0,
        'isGiveup': False,
        'data': _build_void_tower_data(vd),
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
    })


def _handle_void_tower_reward(payload: bytes) -> bytes:
    vd = _get_void_state()
    cur_trench = int(vd.get('trench_entry', 0))
    cfg = VOID_TOWER_CONFIGS.get(cur_trench, {'gold': 5000, 'item_entry': 858})
    vd['reward_flag'] = True
    items = _grant_rewards(gold=cfg['gold'], stone=30, exp=40, items=[(cfg['item_entry'], 1)])
    ps = battle_data.PROGRESS_STATE
    return _pack(520, 'S2C_VoidTowerReward', {
        'result': 0,
        'data': _build_void_tower_data(vd),
        'reward': _make_reward_dict(gold=cfg['gold'], stone=30, exp=40, items=items),
        'gold': int(ps.get('gold', 100000)),
        'stone': int(ps.get('stone', 10000)),
    })


def _handle_void_tower_smash(payload: bytes) -> bytes:
    vd = _get_void_state()
    target = max(1, int(vd.get('record', 1)))
    vd['trench_entry'] = target
    vd['smash_time'] = int(time.time())
    items = _grant_rewards(gold=5000 * target, stone=25, exp=50, items=[(858, 2)])
    return _pack(772, 'S2C_VoidTowerSmash', {
        'result': 0,
        'data': _build_void_tower_data(vd),
        'reward': _make_reward_dict(gold=5000 * target, stone=25, exp=50, items=items),
    })


def _handle_void_tower_smash_begin(payload: bytes) -> bytes:
    vd = _get_void_state()
    vd['smash_time'] = int(time.time())
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(774, 'S2C_VoidTowerSmashBeginReq', {
        'result': 0,
        'data': _build_void_tower_data(vd),
    })


def _handle_void_tower_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    bb = _safe_battle_back(r)
    is_pass = bool(bb.get('result', True))
    vd = _get_void_state()
    items: List[Dict[str, int]] = []
    gold_gain = 0
    if is_pass:
        cur = int(vd.get('trench_entry', 0))
        cfg = VOID_TOWER_CONFIGS.get(cur, {'gold': 5000, 'item_entry': 858})
        gold_gain = cfg['gold']
        vd['trench_entry'] = cur + 1
        vd['record'] = max(int(vd.get('record', 0)), vd['trench_entry'])
        vd['reward_flag'] = False
        items = _grant_rewards(gold=gold_gain, stone=20, exp=35, items=[(cfg['item_entry'], 1)])
    else:
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(920, 'S2C_VoidTowerCombatEndReq', {
        'result': 0,
        'dupData': _build_void_tower_data(vd),
        'reward': _make_reward_dict(gold=gold_gain, stone=20 if is_pass else 0, exp=35 if is_pass else 0, items=items),
        'is_pass': is_pass,
    })


def _handle_void_tower_buy(payload: bytes) -> bytes:
    vd = _get_void_state()
    ps = battle_data.PROGRESS_STATE
    if int(ps.get('stone', 10000)) >= 50:
        ps['stone'] = int(ps['stone']) - 50
    vd['attack_times'] = int(vd.get('attack_times', 3)) + 1
    battle_data.save_progress(ps)
    return _pack(1927, 'S2C_VoidTowerBuyReq', {
        'result': 0,
        'data': _build_void_tower_data(vd),
        'ticket': {'entry': 1961, 'num': int(vd['attack_times']), 'diff': 1},
    })


def _handle_void_rush_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    cids = _safe_i64_list(r)
    _safe_u32(r, 0)
    entry = _safe_i32(r, 0)
    vd = _get_void_state()
    vd['cur_rush_entry'] = entry
    return _pack(1929, 'S2C_VoidRushCombat', {
        'result': 0,
        'combat_data': _build_combat_crew(cids, wave_cnt=1),
        'entry': entry,
    })


def _handle_void_rush_combat_end(payload: bytes) -> bytes:
    r = _skip_session(payload)
    bb = _safe_battle_back(r)
    is_pass = bool(bb.get('result', True))
    vd = _get_void_state()
    cur_rush = int(vd.get('cur_rush_entry', 0))
    for item in vd.get('rush_list', []):
        if item.get('entry') == cur_rush and item.get('attack_times', 0) > 0:
            item['attack_times'] = int(item['attack_times']) - 1
            if is_pass:
                item['state'] = 1
    items: List[Dict[str, int]] = []
    if is_pass:
        items = _grant_rewards(gold=4000, stone=30, exp=50, items=[(1376, 1)])
    else:
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack(1937, 'S2C_VoidRushCombatEnd', {
        'result': 0,
        'dupData': _build_void_tower_data(vd),
        'reward': _make_reward_dict(gold=4000 if is_pass else 0, stone=30 if is_pass else 0, exp=50 if is_pass else 0, items=items),
        'is_pass': is_pass,
    })


def _handle_get_pass_void_tower_record(payload: bytes) -> bytes:
    ps = battle_data.PROGRESS_STATE
    return _pack(1939, 'S2C_GetPassVoidTowerRecord', {
        'result': 0,
        'recordList': [
            {
                'recordTime': int(time.time()),
                'userNickName': str(ps.get('name', 'mt2crack1')),
                'userLevel': int(ps.get('level', 1)),
                'userHeadEntry': int(ps.get('headEntry', 0)),
                'userHeadFrameEntry': int(ps.get('headFrameEntry', 0)),
                'TeamCardList': [
                    {'entry': 0, 'starLv': 3, 'quality': 2, 'level': int(ps.get('level', 1)), 'arousalstarlv': 0},
                    {'entry': 1, 'starLv': 3, 'quality': 2, 'level': int(ps.get('level', 1)), 'arousalstarlv': 0},
                ],
            }
        ],
    })


# ---------------------------------------------------------------------------
# Dispatch Table
# ---------------------------------------------------------------------------

_DISPATCH: Dict[int, Callable[[bytes], bytes]] = {
    # Outland (26)
    1089: _handle_outland_data_req,
    1091: _handle_outland_data_enter,
    1093: _handle_outland_combat_req,
    1095: _handle_outland_trigger_event,
    1097: _handle_outland_quit,
    1139: _handle_outland_drop_event,
    1141: _handle_outland_combat_end_req,
    1145: _handle_outland_enter_next_floor,
    1153: _handle_outland_get_reward,
    1301: _handle_outland_get_monster_info,
    1303: _handle_outland_buffer_event,
    1313: _handle_outland_get_floor_box_reward,
    1379: _handle_outland_shop_info,
    1381: _handle_outland_shop_buy,
    1383: _handle_outland_shop_refresh,
    1625: _handle_outland_create_map,
    1633: _handle_outland_page_map,
    1641: _handle_outland_sweep,
    1924: _handle_outland_reset,
    2068: _handle_outland_buy_smash_times,
    4616: _handle_outland_buy_enter_times,
    4624: _handle_outland_get_kill_monster_reward,
    4628: _handle_outland_progress_rank,
    4630: _handle_outland_damage_rank,
    4632: _handle_sync_outland_map_data,
    5417: _handle_outland_map_data,

    # Dungeons (15)
    595: _handle_dungeons_data_req,
    597: _handle_dungeons_enter,
    599: _handle_dungeons_quit,
    601: _handle_dungeons_trigger_event,
    611: _handle_dungeons_target_req,
    791: _handle_elite_dungeons_data_req,
    793: _handle_elite_dungeons_enter,
    801: _handle_elite_dungeons_quit,
    803: _handle_elite_dungeons_trigger_event,
    903: _handle_dungeons_combat_req,
    905: _handle_dungeons_combat_end_req,
    1043: _handle_new_dungeons_combat_req,
    1045: _handle_new_dungeons_combat_end_req,
    1047: _handle_dungeons_buy_times_req,
    1894: _handle_new_dungeons_smash,

    # Void (12)
    409: _handle_void_tower_req,
    513: _handle_void_tower_combat,
    515: _handle_void_tower_forward,
    517: _handle_void_tower_revive,
    519: _handle_void_tower_reward,
    771: _handle_void_tower_smash,
    773: _handle_void_tower_smash_begin,
    919: _handle_void_tower_combat_end,
    1926: _handle_void_tower_buy,
    1928: _handle_void_rush_combat,
    1936: _handle_void_rush_combat_end,
    1938: _handle_get_pass_void_tower_record,
}

HANDLED_OPCODES = frozenset(_DISPATCH.keys())


def handle_pve_extra_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    handler = _DISPATCH.get(opcode)
    if handler is None:
        return None
    return handler(payload)
