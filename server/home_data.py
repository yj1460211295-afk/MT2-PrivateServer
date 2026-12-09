"""家园系统（StrongHold / Fort）服务端逻辑与持久化模块。"""
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

# Fort_Type 枚举（dump.cs:437772）
FORT_HALL = 0
FORT_ORE = 1
FORT_WOOD = 2
FORT_ALCHEMY = 3
FORT_RELIC = 4
FORT_FORGE = 5
FORT_NUM_MAX = 6

# Cell_Type 枚举（dump.cs:437786）
CELL_NORMAL = 0
CELL_VIP = 1
CELL_FRIEND = 2

# Cell_Lock_Type 枚举（dump.cs:437796）
CELL_LOCK_NONE = -1
CELL_LOCK_CAN_USE = 0
CELL_LOCK_FUTURE_OPEN = 1

# FortBuildState 枚举（dump.cs:437868）
BUILD_STATE_NORMAL = 0
BUILD_STATE_BUILDING = 1

# FortResourceType 枚举（dump.cs:437877）
RES_ORE = 0
RES_WOOD = 1
RES_ENERGY_CORE = 2
RES_RELIC = 3
RES_GOLD = 4

# EnumHolySealState 枚举（dump.cs:437806）
HOLY_SEAL_UNACTIVE = -1
HOLY_SEAL_ACTIVE = 0
HOLY_SEAL_REPAIRED = 1

_BUILD_TSV_FILES = {
    FORT_HALL: 'hall_config.tsv.bytes',
    FORT_ORE: 'ore_config.tsv.bytes',
    FORT_WOOD: 'wood_config.tsv.bytes',
    FORT_ALCHEMY: 'alchemy_config.tsv.bytes',
    FORT_RELIC: 'relic_config.tsv.bytes',
    FORT_FORGE: 'forge_config.tsv.bytes',
}

_DEFAULT_SCHEMES: Dict[int, int] = {0: 120, 1: 360, 2: 720}

_DEFAULT_BUILD_CFG: Dict[int, List[Dict[str, Any]]] = {
    FORT_HALL: [
        {'entry': 0, 'level': 1, 'limit_hall_level': 0, 'limit_user_level': 0, 'normal_cell': 0, 'vip_cell': 0,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'max_ore': 50000, 'max_wood': 50000, 'max_relic': 20000, 'max_energy': 50000,
         'per_gold': 0, 'per_ore': 0, 'per_wood': 0, 'per_energy': 0, 'per_relic': 10},
        {'entry': 1, 'level': 2, 'limit_hall_level': 1, 'limit_user_level': 42, 'normal_cell': 0, 'vip_cell': 0,
         'cost_gold': 1000000, 'cost_ore': 10000, 'cost_wood': 10000, 'cost_enery_core': 10000, 'times': 1800,
         'max_ore': 150000, 'max_wood': 150000, 'max_relic': 50000, 'max_energy': 150000,
         'per_gold': 0, 'per_ore': 0, 'per_wood': 0, 'per_energy': 0, 'per_relic': 10},
    ],
    FORT_ORE: [
        {'entry': 0, 'level': 1, 'limit_hall_level': 0, 'limit_user_level': 0, 'normal_cell': 1, 'vip_cell': 1,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'per_gold': 500, 'per_ore': 12, 'per_wood': 0, 'per_energy': 4, 'per_relic': 0},
        {'entry': 1, 'level': 2, 'limit_hall_level': 2, 'limit_user_level': 0, 'normal_cell': 2, 'vip_cell': 1,
         'cost_gold': 800000, 'cost_ore': 8000, 'cost_wood': 8000, 'cost_enery_core': 8000, 'times': 600,
         'per_gold': 600, 'per_ore': 16, 'per_wood': 0, 'per_energy': 6, 'per_relic': 0},
    ],
    FORT_WOOD: [
        {'entry': 0, 'level': 1, 'limit_hall_level': 0, 'limit_user_level': 0, 'normal_cell': 1, 'vip_cell': 1,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'per_gold': 500, 'per_ore': 0, 'per_wood': 12, 'per_energy': 4, 'per_relic': 0},
        {'entry': 1, 'level': 2, 'limit_hall_level': 2, 'limit_user_level': 0, 'normal_cell': 2, 'vip_cell': 1,
         'cost_gold': 800000, 'cost_ore': 8000, 'cost_wood': 8000, 'cost_enery_core': 8000, 'times': 600,
         'per_gold': 600, 'per_ore': 0, 'per_wood': 16, 'per_energy': 6, 'per_relic': 0},
    ],
    FORT_ALCHEMY: [
        {'entry': 0, 'level': 0, 'limit_hall_level': 0, 'limit_user_level': 0, 'normal_cell': 0, 'vip_cell': 0,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'per_gold': 0, 'per_ore': 0, 'per_wood': 0, 'per_energy': 0, 'per_relic': 0},
        {'entry': 1, 'level': 1, 'limit_hall_level': 2, 'limit_user_level': 0, 'normal_cell': 0, 'vip_cell': 0,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'per_gold': 0, 'per_ore': 0, 'per_wood': 0, 'per_energy': 0, 'per_relic': 0},
    ],
    FORT_RELIC: [
        {'entry': 0, 'level': 0, 'limit_hall_level': 0, 'limit_user_level': 0, 'normal_cell': 0, 'vip_cell': 0,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'per_gold': 0, 'per_ore': 0, 'per_wood': 0, 'per_energy': 0, 'per_relic': 0},
        {'entry': 1, 'level': 1, 'limit_hall_level': 4, 'limit_user_level': 0, 'normal_cell': 1, 'vip_cell': 1,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'per_gold': 0, 'per_ore': 0, 'per_wood': 0, 'per_energy': 0, 'per_relic': 4},
    ],
    FORT_FORGE: [
        {'entry': 0, 'level': 0, 'limit_hall_level': 0, 'limit_user_level': 0, 'normal_cell': 0, 'vip_cell': 0,
         'cost_gold': 0, 'cost_ore': 0, 'cost_wood': 0, 'cost_enery_core': 0, 'times': 0,
         'per_gold': 0, 'per_ore': 0, 'per_wood': 0, 'per_energy': 0, 'per_relic': 0, 'max_dur': 80},
        {'entry': 1, 'level': 1, 'limit_hall_level': 3, 'limit_user_level': 0, 'normal_cell': 0, 'vip_cell': 0,
         'cost_gold': 2000000, 'cost_ore': 20000, 'cost_wood': 20000, 'cost_enery_core': 20000, 'times': 3600,
         'per_gold': 350, 'per_ore': 12, 'per_wood': 0, 'per_energy': 4, 'per_relic': 0, 'max_dur': 80},
    ],
}


def _to_int(val: str, default: int = 0) -> int:
    s = (val or '').strip()
    if s and (s.isdigit() or (s.startswith('-') and s[1:].isdigit())):
        return int(s)
    return default


def _parse_tsv_rows(filename: str) -> List[Dict[str, str]]:
    path = os.path.join(battle_data._TSV_DIR, filename)
    if not os.path.exists(path):
        return []
    rows: List[Dict[str, str]] = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        header_line = f.readline().rstrip('\r\n')
        if not header_line:
            return []
        cols = header_line.split('\t')
        keys: List[str] = []
        for col in cols:
            raw_k = col.rsplit('|', 1)[-1]
            keys.append(raw_k.split('(', 1)[0].strip())
        for line in f:
            vals = line.rstrip('\r\n').split('\t')
            if not vals or not vals[0].strip().lstrip('-').isdigit():
                continue
            row = {keys[i]: (vals[i] if i < len(vals) else '') for i in range(len(keys))}
            rows.append(row)
    return rows


def _load_build_configs() -> Dict[int, List[Dict[str, Any]]]:
    result: Dict[int, List[Dict[str, Any]]] = {}
    for ftype, fname in _BUILD_TSV_FILES.items():
        rows = _parse_tsv_rows(fname)
        if not rows:
            result[ftype] = list(_DEFAULT_BUILD_CFG[ftype])
            continue
        parsed: List[Dict[str, Any]] = []
        for r in rows:
            parsed.append({
                'entry': _to_int(r.get('entry', '0')),
                'level': _to_int(r.get('level', '0')),
                'limit_hall_level': _to_int(r.get('limit_hall_level', '0')),
                'limit_user_level': _to_int(r.get('limit_user_level', '0')),
                'normal_cell': _to_int(r.get('normal_cell', '0')),
                'vip_cell': _to_int(r.get('vip_cell', '0')),
                'cost_gold': _to_int(r.get('cost_gold', '0')),
                'cost_ore': _to_int(r.get('cost_ore', '0')),
                'cost_wood': _to_int(r.get('cost_wood', '0')),
                'cost_enery_core': _to_int(r.get('cost_enery_core', '0')),
                'times': _to_int(r.get('times', '0')),
                'max_ore': _to_int(r.get('max_ore_num', '50000')),
                'max_wood': _to_int(r.get('max_wood_num', '50000')),
                'max_relic': _to_int(r.get('max_relicchip_num', '20000')),
                'max_energy': _to_int(r.get('max_energycore_num', '50000')),
                'per_gold': _to_int(r.get('per_gold', '0')),
                'per_ore': _to_int(r.get('per_ore', '0')),
                'per_wood': _to_int(r.get('per_wood', '0')),
                'per_energy': _to_int(r.get('per_enery_core', '0')),
                'per_relic': _to_int(r.get('pre_relic_chip', '0')),
                'max_dur': _to_int(r.get('max_dur', '80'), 80),
            })
        parsed.sort(key=lambda x: x['level'])
        result[ftype] = parsed
    return result


def _load_schemes() -> Dict[int, int]:
    rows = _parse_tsv_rows('fort_scheme_config.tsv.bytes')
    if not rows:
        return dict(_DEFAULT_SCHEMES)
    return {_to_int(r.get('entry', '0')): max(1, _to_int(r.get('mins', '120'), 120)) for r in rows}


def _load_holy_configs() -> Tuple[Dict[int, List[int]], Dict[int, Dict[str, Any]]]:
    holys: Dict[int, List[int]] = {}
    for r in _parse_tsv_rows('holy_config.tsv.bytes'):
        eid = _to_int(r.get('entry', '-1'), -1)
        if eid < 0:
            continue
        seals = [_to_int(x, -1) for x in r.get('holyseal', '').split('|') if x.strip().lstrip('-').isdigit()]
        holys[eid] = [s for s in seals if s >= 0]
    if not holys:
        holys = {0: [0, 1, 2, 3, 4, 5, 6, 7]}

    seals_cfg: Dict[int, Dict[str, Any]] = {}
    for r in _parse_tsv_rows('holyseal_config.tsv.bytes'):
        sid = _to_int(r.get('entry', '-1'), -1)
        if sid < 0:
            continue
        seals_cfg[sid] = {
            'entry': sid,
            'relic_level': _to_int(r.get('relic_level', '1'), 1),
            'cost_relic': _to_int(r.get('cost_relic', '0')),
            'cost_gold': _to_int(r.get('cost_glod', '0')),
            'cost_energy_core': _to_int(r.get('cost_enery_core', '0')),
        }
    return holys, seals_cfg


def _load_forge_costs() -> Tuple[Dict[int, int], Dict[int, Dict[str, int]]]:
    item_to_cost: Dict[int, int] = {}
    for r in _parse_tsv_rows('item_config.tsv.bytes'):
        eid = _to_int(r.get('entry', '-1'), -1)
        cost_id = _to_int(r.get('forge_cost_entry', '-1'), -1)
        if eid >= 0 and cost_id >= 0:
            item_to_cost[eid] = cost_id

    costs: Dict[int, Dict[str, int]] = {}
    for r in _parse_tsv_rows('forge_cost_config.tsv.bytes'):
        cid = _to_int(r.get('entry', '-1'), -1)
        if cid >= 0:
            costs[cid] = {
                'cost_tim': _to_int(r.get('cost_tim', '300'), 300),
                'cost_gold': _to_int(r.get('cost_gold', '0')),
                'cost_ore': _to_int(r.get('cost_ore', '0')),
                'cost_wood': _to_int(r.get('cost_wood', '0')),
                'cost_energycore': _to_int(r.get('cost_energycore', '0')),
                'cost_dur': _to_int(r.get('cost_dur', '10'), 10),
            }
    return item_to_cost, costs


BUILD_CONFIGS: Dict[int, List[Dict[str, Any]]] = _load_build_configs()
FORT_SCHEMES: Dict[int, int] = _load_schemes()
HOLY_CONFIGS, HOLY_SEAL_CONFIGS = _load_holy_configs()
ITEM_FORGE_COST_ID, FORGE_COSTS = _load_forge_costs()


def _get_build_cfg(ftype: int, level: int) -> Optional[Dict[str, Any]]:
    for cfg in BUILD_CONFIGS.get(ftype, []):
        if cfg['level'] == level:
            return cfg
    return None


def _make_default_cells(ftype: int, level: int) -> List[Dict[str, Any]]:
    cfg = _get_build_cfg(ftype, level) or {'normal_cell': 0, 'vip_cell': 0}
    normal_cnt = max(0, int(cfg.get('normal_cell', 0)))
    vip_cnt = max(0, int(cfg.get('vip_cell', 0)))
    if normal_cnt == 0 and vip_cnt == 0:
        return []

    cells: List[Dict[str, Any]] = []
    idx = 0
    for _ in range(normal_cnt):
        cells.append({
            'entry': -1,
            'index': idx,
            'cell_type': CELL_NORMAL,
            'user_id': -1,
            'start_time': 0,
            'duration_times': 0,
            'scheme_entry': -1,
            'head_frame_entry': 0,
            'lock_type': CELL_LOCK_CAN_USE,
            'furture_cell_level': level,
        })
        idx += 1
    for _ in range(vip_cnt):
        cells.append({
            'entry': -1,
            'index': idx,
            'cell_type': CELL_VIP,
            'user_id': -1,
            'start_time': 0,
            'duration_times': 0,
            'scheme_entry': -1,
            'head_frame_entry': 0,
            'lock_type': CELL_LOCK_CAN_USE,
            'furture_cell_level': level,
        })
        idx += 1
    # 好友助战位
    cells.append({
        'entry': -1,
        'index': idx,
        'cell_type': CELL_FRIEND,
        'user_id': -1,
        'start_time': 0,
        'duration_times': 0,
        'scheme_entry': -1,
        'head_frame_entry': 0,
        'lock_type': CELL_LOCK_CAN_USE,
        'furture_cell_level': level,
    })
    return cells


def _sync_cells_for_level(bstate: Dict[str, Any], ftype: int) -> None:
    level = int(bstate.get('level', 0))
    target = _make_default_cells(ftype, level)
    old_cells = bstate.get('cells', [])
    if not target:
        bstate['cells'] = []
        return
    # 保留已有工作位上的挂机卡牌
    old_by_idx = {int(c.get('index', i)): c for i, c in enumerate(old_cells)}
    merged: List[Dict[str, Any]] = []
    for cell in target:
        prev = old_by_idx.get(cell['index'])
        if prev and int(prev.get('entry', -1)) >= 0:
            merged.append(dict(prev))
        else:
            merged.append(cell)
    bstate['cells'] = merged


def ensure_home_state() -> Dict[str, Any]:
    """确保 PROGRESS_STATE['home'] 存在并兼容旧存档。"""
    st = battle_data.PROGRESS_STATE
    home = st.get('home')
    if not isinstance(home, dict):
        home = {}
        st['home'] = home

    home.setdefault('ore', 20000)
    home.setdefault('wood', 20000)
    home.setdefault('energy_core', 10000)
    home.setdefault('relic_chip', 5000)

    buildings = home.setdefault('buildings', {})
    default_levels = {
        FORT_HALL: 1,
        FORT_ORE: 1,
        FORT_WOOD: 1,
        FORT_ALCHEMY: 0,
        FORT_RELIC: 0,
        FORT_FORGE: 0,
    }
    for ftype in range(FORT_NUM_MAX):
        k = str(ftype)
        if k not in buildings or not isinstance(buildings[k], dict):
            lv = default_levels[ftype]
            cfg = _get_build_cfg(ftype, lv) or {'entry': 0}
            buildings[k] = {
                'type': ftype,
                'level': lv,
                'build_entry': int(cfg.get('entry', 0)),
                'state': BUILD_STATE_NORMAL,
                'start_time': 0,
                'duration_time': 0,
                'endtime': 0,
                'cells': _make_default_cells(ftype, lv),
                'buffer_id': -1,
                'buffer_starttime': 0,
            }
        else:
            b = buildings[k]
            b.setdefault('type', ftype)
            b.setdefault('level', default_levels[ftype])
            if 'build_entry' not in b:
                cfg = _get_build_cfg(ftype, int(b['level'])) or {'entry': 0}
                b['build_entry'] = int(cfg.get('entry', 0))
            b.setdefault('state', BUILD_STATE_NORMAL)
            b.setdefault('start_time', 0)
            b.setdefault('duration_time', 0)
            b.setdefault('endtime', 0)
            b.setdefault('buffer_id', -1)
            b.setdefault('buffer_starttime', 0)
            if 'cells' not in b:
                b['cells'] = _make_default_cells(ftype, int(b['level']))

    home.setdefault('holy_seals', {})
    forge = home.setdefault('forge', {})
    forge.setdefault('id', -1)
    forge.setdefault('end_time', 0)
    forge.setdefault('durability', 80)
    forge.setdefault('last_dur_update', int(time.time()))
    forge.setdefault('used_items', [])
    return home


def get_user_home_resources() -> Dict[str, int]:
    """供 S2C_GetUserInfo 同步家园资源字段。"""
    home = ensure_home_state()
    return {
        'ore': int(home.get('ore', 0)),
        'wood': int(home.get('wood', 0)),
        'energy_core': int(home.get('energy_core', 0)),
        'relic_chip': int(home.get('relic_chip', 0)),
    }


def _money_info_dict() -> Dict[str, int]:
    home = ensure_home_state()
    return {
        'gold': int(battle_data.PROGRESS_STATE.get('gold', 100000)),
        'ore': int(home.get('ore', 0)),
        'wood': int(home.get('wood', 0)),
        'enery_core': int(home.get('energy_core', 0)),
        'relic_chip': int(home.get('relic_chip', 0)),
    }


def _tick_building_upgrade(bstate: Dict[str, Any], ftype: int, now: int) -> bool:
    """若建筑正在升级且已到结束时间，自动完成升级。"""
    if int(bstate.get('state', 0)) == BUILD_STATE_BUILDING:
        endtime = int(bstate.get('endtime', 0))
        if endtime > 0 and now >= endtime:
            new_lv = int(bstate.get('level', 0)) + 1
            cfg = _get_build_cfg(ftype, new_lv)
            if cfg is not None:
                bstate['level'] = new_lv
                bstate['build_entry'] = int(cfg['entry'])
                _sync_cells_for_level(bstate, ftype)
            bstate['state'] = BUILD_STATE_NORMAL
            bstate['start_time'] = 0
            bstate['duration_time'] = 0
            bstate['endtime'] = 0
            return True
    return False


def _to_fort_base_data(bstate: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'build_entry': int(bstate.get('build_entry', 0)),
        'start_time': int(bstate.get('start_time', 0)),
        'duration_time': int(bstate.get('duration_time', 0)),
        'list': {'cells': list(bstate.get('cells', []))},
        'bufferInfo': {
            'buffer_id': int(bstate.get('buffer_id', -1)),
            'buffer_starttime': int(bstate.get('buffer_starttime', 0)),
        },
    }


def _to_fort_simple(bstate: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'type': int(bstate.get('type', 0)),
        'level': int(bstate.get('level', 0)),
        'state': int(bstate.get('state', BUILD_STATE_NORMAL)),
        'endtime': int(bstate.get('endtime', 0)),
        'data': _to_fort_base_data(bstate),
    }


def _read_session(r: codec.FastBufReader) -> None:
    r.i64()
    r.i32()
    r.i32()


def _pack_s2c(opcode: int, cls_name: str, data: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(cls_name, data)
    return codec.Frame(opcode=opcode, payload=payload).pack()


def _get_player_card_entries() -> List[int]:
    cards = battle_data.PROGRESS_STATE.get('cards', {})
    entries: List[int] = []
    seen = set()
    for cid_str, cstate in cards.items():
        if not str(cid_str).lstrip('-').isdigit():
            continue
        cid = int(cid_str)
        spec = battle_data._get_card_spec(cid)
        entry = int(cstate.get('entry', spec.get('entry', cid))) if isinstance(cstate, dict) else int(spec.get('entry', cid))
        if entry not in seen:
            seen.add(entry)
            entries.append(entry)
    return entries


def _calc_cell_profit(ftype: int, level: int, cell: Dict[str, Any], now: int) -> Dict[str, int]:
    """根据建筑等级与挂机时长计算单工作位收益。"""
    entry = int(cell.get('entry', -1))
    if entry < 0:
        return {'gold': 0, 'ore': 0, 'wood': 0, 'enery_core': 0, 'relic_chip': 0}
    cfg = _get_build_cfg(ftype, level) or {}
    start_time = int(cell.get('start_time', 0))
    duration = max(60, int(cell.get('duration_times', 7200)))
    elapsed = max(60, min(duration, now - start_time)) if start_time > 0 else duration
    mins = max(1, elapsed // 60)
    return {
        'gold': int(cfg.get('per_gold', 0)) * mins,
        'ore': int(cfg.get('per_ore', 0)) * mins,
        'wood': int(cfg.get('per_wood', 0)) * mins,
        'enery_core': int(cfg.get('per_energy', 0)) * mins,
        'relic_chip': int(cfg.get('per_relic', 0)) * mins,
    }


def _apply_profit(profit: Dict[str, int]) -> Dict[str, int]:
    home = ensure_home_state()
    st = battle_data.PROGRESS_STATE
    add_gold = int(profit.get('gold', 0))
    add_ore = int(profit.get('ore', 0))
    add_wood = int(profit.get('wood', 0))
    add_energy = int(profit.get('enery_core', 0))
    add_relic = int(profit.get('relic_chip', 0))

    st['gold'] = int(st.get('gold', 100000)) + add_gold
    home['ore'] = int(home.get('ore', 0)) + add_ore
    home['wood'] = int(home.get('wood', 0)) + add_wood
    home['energy_core'] = int(home.get('energy_core', 0)) + add_energy
    home['relic_chip'] = int(home.get('relic_chip', 0)) + add_relic
    return {
        'add_gold': add_gold,
        'add_ore': add_ore,
        'add_wood': add_wood,
        'add_enery_core': add_energy,
        'add_relic_chip': add_relic,
    }


def _clear_cell(cell: Dict[str, Any]) -> None:
    cell['entry'] = -1
    cell['user_id'] = -1
    cell['start_time'] = 0
    cell['duration_times'] = 0
    cell['scheme_entry'] = -1
    cell['head_frame_entry'] = 0


# ---------- 各协议处理函数 ----------

def build_s2c_fort_simple_list(_payload: bytes = b'') -> bytes:
    home = ensure_home_state()
    now = int(time.time())
    changed = False
    simples = []
    for ftype in range(FORT_NUM_MAX):
        b = home['buildings'][str(ftype)]
        if _tick_building_upgrade(b, ftype, now):
            changed = True
        simples.append(_to_fort_simple(b))
    forge = home['forge']
    can_pick = int(forge.get('id', -1)) >= 0 and now >= int(forge.get('end_time', 0))
    if changed:
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_s2c(2359, 'S2C_FortSimpleList', {
        'result': 0,
        'simples': simples,
        'bPickForgeItem': can_pick,
        'money_info': _money_info_dict(),
    })


def build_s2c_fort_build_init(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()
    home = ensure_home_state()
    now = int(time.time())
    b = home['buildings'].get(str(ftype))
    if not b:
        return _pack_s2c(2361, 'S2C_FortBuildInit', {'result': 1, 'type': ftype, 'data': {}})
    if _tick_building_upgrade(b, ftype, now):
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_s2c(2361, 'S2C_FortBuildInit', {
        'result': 0,
        'type': ftype,
        'data': _to_fort_base_data(b),
    })


def build_s2c_fort_level_up(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()
    home = ensure_home_state()
    st = battle_data.PROGRESS_STATE
    now = int(time.time())
    b = home['buildings'].get(str(ftype))
    if not b:
        return _pack_s2c(2377, 'S2C_FortLevelUp', {'result': 1, 'type': ftype, 'data': {}, 'money_info': _money_info_dict()})

    _tick_building_upgrade(b, ftype, now)
    cur_lv = int(b.get('level', 0))
    next_cfg = _get_build_cfg(ftype, cur_lv + 1)
    if next_cfg is None:
        return _pack_s2c(2377, 'S2C_FortLevelUp', {
            'result': 1, 'type': ftype, 'data': _to_fort_base_data(b), 'money_info': _money_info_dict(),
        })

    hall_lv = int(home['buildings'][str(FORT_HALL)].get('level', 1))
    if ftype != FORT_HALL and hall_lv < int(next_cfg.get('limit_hall_level', 0)):
        return _pack_s2c(2377, 'S2C_FortLevelUp', {
            'result': 1, 'type': ftype, 'data': _to_fort_base_data(b), 'money_info': _money_info_dict(),
        })

    c_gold = int(next_cfg.get('cost_gold', 0))
    c_ore = int(next_cfg.get('cost_ore', 0))
    c_wood = int(next_cfg.get('cost_wood', 0))
    c_energy = int(next_cfg.get('cost_enery_core', 0))
    if (int(st.get('gold', 0)) < c_gold or int(home.get('ore', 0)) < c_ore
            or int(home.get('wood', 0)) < c_wood or int(home.get('energy_core', 0)) < c_energy):
        return _pack_s2c(2377, 'S2C_FortLevelUp', {
            'result': 1, 'type': ftype, 'data': _to_fort_base_data(b), 'money_info': _money_info_dict(),
        })

    st['gold'] = int(st.get('gold', 0)) - c_gold
    home['ore'] = int(home.get('ore', 0)) - c_ore
    home['wood'] = int(home.get('wood', 0)) - c_wood
    home['energy_core'] = int(home.get('energy_core', 0)) - c_energy

    dur = int(next_cfg.get('times', 0))
    if dur <= 0:
        b['level'] = next_cfg['level']
        b['build_entry'] = next_cfg['entry']
        b['state'] = BUILD_STATE_NORMAL
        b['start_time'] = 0
        b['duration_time'] = 0
        b['endtime'] = 0
        _sync_cells_for_level(b, ftype)
    else:
        b['state'] = BUILD_STATE_BUILDING
        b['start_time'] = now
        b['duration_time'] = dur
        b['endtime'] = now + dur

    battle_data.save_progress(st)
    return _pack_s2c(2377, 'S2C_FortLevelUp', {
        'result': 0,
        'type': ftype,
        'data': _to_fort_base_data(b),
        'money_info': _money_info_dict(),
    })


def build_s2c_fort_clear_cd(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()
    home = ensure_home_state()
    st = battle_data.PROGRESS_STATE
    b = home['buildings'].get(str(ftype))
    if not b:
        return _pack_s2c(2385, 'S2C_FortClearCD', {
            'result': 1, 'type': ftype, 'data': {}, 'stone': int(st.get('stone', 0)), 'cost_stone': 0,
        })

    cost_stone = 0
    if int(b.get('state', 0)) == BUILD_STATE_BUILDING:
        now = int(time.time())
        left = max(0, int(b.get('endtime', 0)) - now)
        cost_stone = max(1, (left + 59) // 60)
        if int(st.get('stone', 0)) < cost_stone:
            cost_stone = min(int(st.get('stone', 0)), cost_stone)
        st['stone'] = max(0, int(st.get('stone', 0)) - cost_stone)
        new_lv = int(b.get('level', 0)) + 1
        cfg = _get_build_cfg(ftype, new_lv)
        if cfg is not None:
            b['level'] = new_lv
            b['build_entry'] = int(cfg['entry'])
            _sync_cells_for_level(b, ftype)
        b['state'] = BUILD_STATE_NORMAL
        b['start_time'] = 0
        b['duration_time'] = 0
        b['endtime'] = 0
        battle_data.save_progress(st)

    return _pack_s2c(2385, 'S2C_FortClearCD', {
        'result': 0,
        'type': ftype,
        'data': _to_fort_base_data(b),
        'stone': int(st.get('stone', 0)),
        'cost_stone': cost_stone,
    })


def build_s2c_fort_get_card(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    _ftype = r.i32()
    home = ensure_home_state()

    used_map: Dict[int, int] = {}
    for ft_str, b in home['buildings'].items():
        for cell in b.get('cells', []):
            ce = int(cell.get('entry', -1))
            if ce >= 0 and int(cell.get('user_id', -1)) <= 0:
                used_map[ce] = int(ft_str)

    states = [
        {'card_entry': ce, 'fort_type': used_map.get(ce, -1)}
        for ce in _get_player_card_entries()
    ]
    return _pack_s2c(2369, 'S2C_FortGetCard', {
        'result': 0,
        'list': {'states': states},
    })


def build_s2c_fort_get_friend(_payload: bytes = b'') -> bytes:
    home = ensure_home_state()
    friend_busy: Dict[int, Tuple[int, int, int]] = {}
    for ft_str, b in home['buildings'].items():
        for cell in b.get('cells', []):
            uid = int(cell.get('user_id', -1))
            if uid > 0:
                friend_busy[uid] = (
                    int(cell.get('start_time', 0)),
                    int(cell.get('duration_times', 0)),
                    int(ft_str),
                )

    presets = [
        (20001, '老相好·呆贼', 45, 0),
        (20002, '老相好·劣人', 48, 1),
        (20003, '老相好·大小姐', 50, 2),
    ]
    datas = []
    for uid, name, lv, card_entry in presets:
        st_t, dur_t, ft = friend_busy.get(uid, (0, 0, -1))
        datas.append({
            'userInfo': {
                'id': uid,
                'name': name,
                'level': lv,
                'faction': 1,
                'signature': '一起挖矿吧！',
                'leaderInfo': {'entry': card_entry, 'level': lv},
                'lastOnlineTime': int(time.time()),
                'titleEntry': 0,
                'head_entry': 1,
                'head_frame_entry': 0,
                'qq_vip_type': 0,
            },
            'start_time': st_t,
            'duration_time': dur_t,
            'fort_type': ft,
        })
    return _pack_s2c(2387, 'S2C_FortGetFriend', {
        'result': 0,
        'friendList': {'datas': datas},
    })


def build_s2c_fort_hand_up(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()
    index = r.i32()
    friend_id = r.i64()
    entry = r.i32()
    scheme_entry = r.i32()

    home = ensure_home_state()
    b = home['buildings'].get(str(ftype))
    if not b:
        return _pack_s2c(2371, 'S2C_FortHandUp', {'result': 1, 'type': ftype, 'data': {}})

    now = int(time.time())
    mins = FORT_SCHEMES.get(scheme_entry, 120)
    cells = b.get('cells', [])
    target_cell = next((c for c in cells if int(c.get('index', -1)) == index), None)
    if target_cell is None and 0 <= index < len(cells):
        target_cell = cells[index]
    if target_cell is None:
        return _pack_s2c(2371, 'S2C_FortHandUp', {'result': 1, 'type': ftype, 'data': _to_fort_base_data(b)})

    target_cell['entry'] = entry
    target_cell['user_id'] = friend_id
    target_cell['start_time'] = now
    target_cell['duration_times'] = mins * 60
    target_cell['scheme_entry'] = scheme_entry
    target_cell['lock_type'] = CELL_LOCK_CAN_USE

    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_s2c(2371, 'S2C_FortHandUp', {
        'result': 0,
        'type': ftype,
        'data': _to_fort_base_data(b),
    })


def build_s2c_fort_end_hand_up(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()
    index = r.i32()

    home = ensure_home_state()
    b = home['buildings'].get(str(ftype))
    if not b:
        return _pack_s2c(2405, 'S2C_FortEndHandUp', {
            'result': 1, 'type': ftype, 'data': {}, 'money_info': _money_info_dict(), 'item': [], 'change_info': {},
        })

    now = int(time.time())
    cells = b.get('cells', [])
    target_cell = next((c for c in cells if int(c.get('index', -1)) == index), None)
    if target_cell is None and 0 <= index < len(cells):
        target_cell = cells[index]

    change_info = {'add_gold': 0, 'add_ore': 0, 'add_wood': 0, 'add_enery_core': 0, 'add_relic_chip': 0}
    if target_cell is not None and int(target_cell.get('entry', -1)) >= 0:
        profit = _calc_cell_profit(ftype, int(b.get('level', 1)), target_cell, now)
        change_info = _apply_profit(profit)
        _clear_cell(target_cell)
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack_s2c(2405, 'S2C_FortEndHandUp', {
        'result': 0,
        'type': ftype,
        'data': _to_fort_base_data(b),
        'money_info': _money_info_dict(),
        'item': [],
        'change_info': change_info,
    })


def build_s2c_fort_quick_hand_up(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()

    home = ensure_home_state()
    b = home['buildings'].get(str(ftype))
    if not b:
        return _pack_s2c(2373, 'S2C_FortQuickHandUp', {'result': 1, 'type': ftype, 'data': {}})

    used = set()
    for ob in home['buildings'].values():
        for cell in ob.get('cells', []):
            ce = int(cell.get('entry', -1))
            if ce >= 0 and int(cell.get('user_id', -1)) <= 0:
                used.add(ce)

    avail = [ce for ce in _get_player_card_entries() if ce not in used]
    now = int(time.time())
    mins = FORT_SCHEMES.get(0, 120)
    for cell in b.get('cells', []):
        if int(cell.get('cell_type', 0)) == CELL_FRIEND:
            continue
        if int(cell.get('entry', -1)) < 0 and avail:
            ce = avail.pop(0)
            cell['entry'] = ce
            cell['user_id'] = -1
            cell['start_time'] = now
            cell['duration_times'] = mins * 60
            cell['scheme_entry'] = 0
            cell['lock_type'] = CELL_LOCK_CAN_USE

    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_s2c(2373, 'S2C_FortQuickHandUp', {
        'result': 0,
        'type': ftype,
        'data': _to_fort_base_data(b),
    })


def build_s2c_fort_quick_end_hand_up(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()

    home = ensure_home_state()
    b = home['buildings'].get(str(ftype))
    if not b:
        return _pack_s2c(2375, 'S2C_FortQuickEndHandUp', {
            'result': 1, 'type': ftype, 'data': {}, 'money_info': _money_info_dict(), 'item': [], 'change_info': {},
        })

    now = int(time.time())
    total = {'gold': 0, 'ore': 0, 'wood': 0, 'enery_core': 0, 'relic_chip': 0}
    for cell in b.get('cells', []):
        if int(cell.get('entry', -1)) >= 0:
            p = _calc_cell_profit(ftype, int(b.get('level', 1)), cell, now)
            for k in total:
                total[k] += p[k]
            _clear_cell(cell)

    change_info = _apply_profit(total)
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_s2c(2375, 'S2C_FortQuickEndHandUp', {
        'result': 0,
        'type': ftype,
        'data': _to_fort_base_data(b),
        'money_info': _money_info_dict(),
        'item': [],
        'change_info': change_info,
    })


def build_s2c_fort_profit_info(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    ftype = r.i32()
    index = r.i32()

    home = ensure_home_state()
    b = home['buildings'].get(str(ftype))
    now = int(time.time())
    total = {'gold': 0, 'ore': 0, 'wood': 0, 'enery_core': 0, 'relic_chip': 0}
    if b:
        lv = int(b.get('level', 1))
        for cell in b.get('cells', []):
            if index >= 0 and int(cell.get('index', -1)) != index:
                continue
            if int(cell.get('entry', -1)) >= 0:
                p = _calc_cell_profit(ftype, lv, cell, now)
                for k in total:
                    total[k] += p[k]

    res_map = [
        (RES_ORE, total['ore']),
        (RES_WOOD, total['wood']),
        (RES_ENERGY_CORE, total['enery_core']),
        (RES_RELIC, total['relic_chip']),
        (RES_GOLD, total['gold']),
    ]
    res_info = [
        {'resource_type': rtype, 'limter': False, 'add_resource': val, 'add_real_resource': val}
        for rtype, val in res_map if val > 0
    ]
    return _pack_s2c(2419, 'S2C_FortProfitInfo', {
        'result': 0,
        'type': ftype,
        'index': index,
        'resInfo': res_info,
    })


def _read_refinery_list(r: codec.FastBufReader) -> List[Tuple[int, int, int]]:
    cnt = max(0, r.i16())
    return [(r.i32(), r.i32(), r.i32()) for _ in range(cnt)]


def build_s2c_fort_gem_refinery(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    infos = _read_refinery_list(r)

    items_bag = battle_data.PROGRESS_STATE.setdefault('items', {})
    des_items: List[Dict[str, int]] = []
    out_items: List[Dict[str, int]] = []
    total_cnt = 0
    for entry, num, _remain in infos:
        cur = int(items_bag.get(str(entry), 0))
        use = min(cur, max(0, num))
        if use > 0:
            items_bag[str(entry)] = cur - use
            total_cnt += use
            des_items.append({'entry': entry, 'num': items_bag[str(entry)], 'diff': -use})

    if total_cnt > 0:
        # 产出一枚宝石/高阶精华（复用真实宝石或材料条目 786）
        out_entry = 786
        gain = max(1, total_cnt // 2)
        battle_data._add_item(out_entry, gain)
        out_items.append({'entry': out_entry, 'num': int(items_bag.get(str(out_entry), gain)), 'diff': gain})
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack_s2c(2389, 'S2C_FortGemRefinery', {
        'result': 0,
        'items': out_items,
        'desItems': des_items,
    })


def build_s2c_fort_equip_refinery(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    infos = _read_refinery_list(r)

    home = ensure_home_state()
    items_bag = battle_data.PROGRESS_STATE.setdefault('items', {})
    des_items: List[Dict[str, int]] = []
    total_cnt = 0
    for entry, num, _remain in infos:
        cur = int(items_bag.get(str(entry), 0))
        use = min(cur, max(0, num))
        if use > 0:
            items_bag[str(entry)] = cur - use
            total_cnt += use
            des_items.append({'entry': entry, 'num': items_bag[str(entry)], 'diff': -use})

    add_ore = total_cnt * 200
    add_wood = total_cnt * 200
    add_energy = total_cnt * 100
    home['ore'] = int(home.get('ore', 0)) + add_ore
    home['wood'] = int(home.get('wood', 0)) + add_wood
    home['energy_core'] = int(home.get('energy_core', 0)) + add_energy
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack_s2c(2391, 'S2C_FortEquipRefinery', {
        'result': 0,
        'ore': add_ore,
        'wood': add_wood,
        'energy_core': add_energy,
        'desItems': des_items,
    })


def _get_holy_seals_info(holy_entry: int) -> List[Dict[str, int]]:
    home = ensure_home_state()
    seals_state = home.get('holy_seals', {})
    seal_ids = HOLY_CONFIGS.get(holy_entry, [])
    return [
        {
            'seal_state': int(seals_state.get(str(sid), HOLY_SEAL_ACTIVE)),
            'entry': sid,
        }
        for sid in seal_ids
    ]


def build_s2c_fort_get_holy_infos(_payload: bytes = b'') -> bytes:
    home = ensure_home_state()
    relic_lv = int(home['buildings'][str(FORT_RELIC)].get('level', 0))
    holys = [
        {'entry': hid, 'block': (relic_lv <= 0 and hid > 0)}
        for hid in sorted(HOLY_CONFIGS.keys())
    ]
    first_entry = sorted(HOLY_CONFIGS.keys())[0] if HOLY_CONFIGS else 0
    return _pack_s2c(2403, 'S2C_FortGetHolyInfos', {
        'result': 0,
        'holys': holys,
        'entry': first_entry,
        'infos': _get_holy_seals_info(first_entry),
    })


def build_s2c_fort_get_holy(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    entry = r.i32()
    return _pack_s2c(2401, 'S2C_FortGetHoly', {
        'result': 0,
        'entry': entry,
        'infos': _get_holy_seals_info(entry),
    })


def build_s2c_fort_unlock_holy_seal(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    entry = r.i32()
    holyentry = r.i32()

    home = ensure_home_state()
    st = battle_data.PROGRESS_STATE
    cfg = HOLY_SEAL_CONFIGS.get(holyentry, {'cost_relic': 2000, 'cost_gold': 200000, 'cost_energy_core': 2000})
    c_relic = int(cfg.get('cost_relic', 0))
    c_gold = int(cfg.get('cost_gold', 0))
    c_energy = int(cfg.get('cost_energy_core', 0))

    if (int(home.get('relic_chip', 0)) < c_relic or int(st.get('gold', 0)) < c_gold
            or int(home.get('energy_core', 0)) < c_energy):
        return _pack_s2c(2393, 'S2C_FortUnLockHolySeal', {
            'result': 1,
            'holysealEntry': holyentry,
            'info': _money_info_dict(),
            'holyseals': _get_holy_seals_info(entry),
        })

    home['relic_chip'] = int(home.get('relic_chip', 0)) - c_relic
    st['gold'] = int(st.get('gold', 0)) - c_gold
    home['energy_core'] = int(home.get('energy_core', 0)) - c_energy
    home.setdefault('holy_seals', {})[str(holyentry)] = HOLY_SEAL_REPAIRED
    battle_data.save_progress(st)

    return _pack_s2c(2393, 'S2C_FortUnLockHolySeal', {
        'result': 0,
        'holysealEntry': holyentry,
        'info': _money_info_dict(),
        'holyseals': _get_holy_seals_info(entry),
    })


def build_s2c_get_all_holy_seal(_payload: bytes = b'') -> bytes:
    home = ensure_home_state()
    repaired = [
        int(k) for k, v in home.get('holy_seals', {}).items()
        if int(v) == HOLY_SEAL_REPAIRED
    ]
    return _pack_s2c(2417, 'S2C_GetAllHolySeal', {
        'result': 0,
        'holyseals': sorted(repaired),
    })


def build_s2c_forging_detail(_payload: bytes = b'') -> bytes:
    home = ensure_home_state()
    forge = home['forge']
    b = home['buildings'][str(FORT_FORGE)]
    return _pack_s2c(4103, 'S2C_ForgingDetail', {
        'result': 0,
        'data': _to_fort_base_data(b),
        'ID': int(forge.get('id', -1)),
        'forgingTimEnd': int(forge.get('end_time', 0)),
        'durability': int(forge.get('durability', 80)),
        'lastDurUpdateTim': int(forge.get('last_dur_update', int(time.time()))),
        'usedItems': list(forge.get('used_items', [])),
    })


def build_s2c_forging_item(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    item_id = r.i32()

    home = ensure_home_state()
    st = battle_data.PROGRESS_STATE
    forge = home['forge']
    cost_id = ITEM_FORGE_COST_ID.get(item_id, 1)
    cost = FORGE_COSTS.get(cost_id, {'cost_tim': 300, 'cost_gold': 10000, 'cost_ore': 1000, 'cost_wood': 1000, 'cost_energycore': 1000, 'cost_dur': 20})

    c_gold = int(cost.get('cost_gold', 0))
    c_ore = int(cost.get('cost_ore', 0))
    c_wood = int(cost.get('cost_wood', 0))
    c_energy = int(cost.get('cost_energycore', 0))
    c_dur = int(cost.get('cost_dur', 10))
    dur = int(forge.get('durability', 80))

    if (int(st.get('gold', 0)) < c_gold or int(home.get('ore', 0)) < c_ore
            or int(home.get('wood', 0)) < c_wood or int(home.get('energy_core', 0)) < c_energy
            or dur < c_dur):
        return _pack_s2c(4105, 'S2C_ForgingItem', {
            'result': 1, 'ID': item_id, 'gold': int(st.get('gold', 0)),
            'ore': int(home.get('ore', 0)), 'wood': int(home.get('wood', 0)),
            'energy_core': int(home.get('energy_core', 0)), 'durability': dur,
            'forgingTimEnd': int(forge.get('end_time', 0)),
        })

    st['gold'] = int(st.get('gold', 0)) - c_gold
    home['ore'] = int(home.get('ore', 0)) - c_ore
    home['wood'] = int(home.get('wood', 0)) - c_wood
    home['energy_core'] = int(home.get('energy_core', 0)) - c_energy
    forge['durability'] = dur - c_dur
    forge['id'] = item_id
    forge['end_time'] = int(time.time()) + int(cost.get('cost_tim', 300))
    if item_id not in forge['used_items']:
        forge['used_items'].append(item_id)
    battle_data.save_progress(st)

    return _pack_s2c(4105, 'S2C_ForgingItem', {
        'result': 0,
        'ID': item_id,
        'gold': int(st['gold']),
        'ore': int(home['ore']),
        'wood': int(home['wood']),
        'energy_core': int(home['energy_core']),
        'durability': int(forge['durability']),
        'forgingTimEnd': int(forge['end_time']),
    })


def build_s2c_forging_item_cancel(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    item_id = r.i32()

    home = ensure_home_state()
    st = battle_data.PROGRESS_STATE
    forge = home['forge']
    forge['id'] = -1
    forge['end_time'] = 0
    battle_data.save_progress(st)

    return _pack_s2c(4099, 'S2C_ForgingItemCancel', {
        'result': 0,
        'ID': item_id,
        'gold': int(st.get('gold', 0)),
        'ore': int(home.get('ore', 0)),
        'wood': int(home.get('wood', 0)),
        'energy_core': int(home.get('energy_core', 0)),
        'durability': int(forge.get('durability', 80)),
    })


def build_s2c_pick_forging_item(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    item_id = r.i32()

    home = ensure_home_state()
    forge = home['forge']
    pick_id = int(forge.get('id', -1))
    if pick_id < 0:
        pick_id = item_id
    if pick_id >= 0:
        battle_data._add_item(pick_id, 1)
    forge['id'] = -1
    forge['end_time'] = 0
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    new_num = int(battle_data.PROGRESS_STATE.get('items', {}).get(str(pick_id), 1))
    return _pack_s2c(4101, 'S2C_PickForgingItem', {
        'result': 0,
        'item': {'entry': pick_id, 'num': new_num, 'diff': 1},
    })


def build_s2c_clear_forging_cd(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    item_id = r.i32()

    home = ensure_home_state()
    st = battle_data.PROGRESS_STATE
    forge = home['forge']
    now = int(time.time())
    left = max(0, int(forge.get('end_time', 0)) - now)
    cost_stone = max(1, (left + 59) // 60) if left > 0 else 0
    st['stone'] = max(0, int(st.get('stone', 0)) - min(int(st.get('stone', 0)), cost_stone))
    forge['end_time'] = now
    battle_data.save_progress(st)

    return _pack_s2c(4119, 'S2C_ClearForgingCd', {
        'result': 0,
        'stone': int(st.get('stone', 0)),
        'ID': int(forge.get('id', item_id)),
        'forgingTimEnd': int(forge['end_time']),
        'durability': int(forge.get('durability', 80)),
        'lastDurUpdateTim': int(forge.get('last_dur_update', now)),
    })


_HOME_HANDLERS = {
    2358: build_s2c_fort_simple_list,
    2360: build_s2c_fort_build_init,
    2368: build_s2c_fort_get_card,
    2370: build_s2c_fort_hand_up,
    2372: build_s2c_fort_quick_hand_up,
    2374: build_s2c_fort_quick_end_hand_up,
    2376: build_s2c_fort_level_up,
    2384: build_s2c_fort_clear_cd,
    2386: build_s2c_fort_get_friend,
    2388: build_s2c_fort_gem_refinery,
    2390: build_s2c_fort_equip_refinery,
    2392: build_s2c_fort_unlock_holy_seal,
    2400: build_s2c_fort_get_holy,
    2402: build_s2c_fort_get_holy_infos,
    2404: build_s2c_fort_end_hand_up,
    2416: build_s2c_get_all_holy_seal,
    2418: build_s2c_fort_profit_info,
    4098: build_s2c_forging_item_cancel,
    4100: build_s2c_pick_forging_item,
    4102: build_s2c_forging_detail,
    4104: build_s2c_forging_item,
    4118: build_s2c_clear_forging_cd,
}


def handle_home_packet(opcode: int, payload: bytes) -> Optional[bytes]:
    """路由家园与锻造相关 C2S 协议，未命中返回 None。"""
    fn = _HOME_HANDLERS.get(opcode)
    if fn is None:
        return None
    return fn(payload)
