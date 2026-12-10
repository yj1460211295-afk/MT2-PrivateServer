"""Starter hero bag and dungeon combat/settlement builders backed by game TSV tables."""
import datetime
import json
import os
import random
import threading
import time
from typing import Any, Dict, List, Tuple

import codec
import fastbuf_auto
import pay_common
from player_resources import spend_resources
from player_store import PlayerStore

_SAVE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'save_10001.json')
_DEFAULT_SAVE_PATH = os.path.abspath(_SAVE_PATH)
_DB_PATH = os.path.abspath(os.environ.get(
    'MT2_DB_PATH', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'mt2.sqlite3')
))
_PLAYER_STORE_USER_ID = 10001
STATE_LOCK = threading.RLock()
_STATE_WRITE_BATCH = threading.local()
_TSV_CANDIDATES = [
    r'D:\MT2\downloaded-resources\extracted-config-tables',
    r'D:\MT2\singleplayer\Assets\StreamingAssets\ConfigTables',
]
_TSV_DIR = next((p for p in _TSV_CANDIDATES if os.path.isdir(p)), _TSV_CANDIDATES[0])


def _load_trench_monsters() -> Dict[int, Dict[str, Any]]:
    """Load monster waves & wave counts per normal trench from extracted TSV tables."""
    trench_path = os.path.join(_TSV_DIR, 'trench_normal_config.tsv.bytes')
    mon_path = os.path.join(_TSV_DIR, 'monster_config.tsv.bytes')
    if not (os.path.exists(trench_path) and os.path.exists(mon_path)):
        return {}
    monsters: Dict[int, Dict[str, Any]] = {}
    with open(mon_path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if not cols or not cols[0].isdigit():
                continue
            eid = int(cols[0])
            ns_raw = cols[4] if len(cols) > 4 else '162'
            ns = [int(x) for x in ns_raw.split('|') if x.lstrip('-').isdigit()] or [162]
            ds = int(cols[5]) if len(cols) > 5 and cols[5].lstrip('-').isdigit() else ns[0]
            ac = int(cols[6]) if len(cols) > 6 and cols[6].lstrip('-').isdigit() else -1
            hp_s = cols[25] if len(cols) > 25 else '200'
            hp = int(hp_s.split('|')[0]) if hp_s and hp_s.split('|')[0].isdigit() else 200
            atk = int(cols[26]) if len(cols) > 26 and cols[26].isdigit() else 18
            pdef = int(cols[27]) if len(cols) > 27 and cols[27].isdigit() else 10
            sdef = int(cols[28]) if len(cols) > 28 and cols[28].isdigit() else 10
            crit = int(cols[31]) if len(cols) > 31 and cols[31].isdigit() else 500
            cdmg = int(cols[32]) if len(cols) > 32 and cols[32].isdigit() else 15000
            hit = int(cols[34]) if len(cols) > 34 and cols[34].isdigit() else 9000
            mlv = int(cols[50]) if len(cols) > 50 and cols[50].isdigit() else 1
            monsters[eid] = {
                'entry': eid, 'hp': max(100, hp), 'attack': max(10, atk),
                'physicsDefence': max(0, pdef), 'spellDefence': max(0, sdef),
                'critRate': crit, 'critDmg': cdmg, 'hitRate': hit, 'level': max(1, mlv),
                'normalSkills': ns, 'defaultSkill': ds, 'activeSkill': ac,
            }
    res: Dict[int, Dict[str, Any]] = {}
    with open(trench_path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if not cols or not cols[0].isdigit():
                continue
            tid = int(cols[0])
            bf_raw = cols[6] if len(cols) > 6 else '0|1|2'
            wave_cnt = max(1, len([x for x in bf_raw.split('|') if x.strip()]))
            desc = cols[18] if len(cols) > 18 else ''
            mids = [int(x) for x in desc.split('|') if x.isdigit()]
            if mids:
                res[tid] = {
                    'waves': wave_cnt,
                    'monsters': [monsters[m] for m in mids if m in monsters],
                }
    return res


TRENCH_MONSTERS: Dict[int, Dict[str, Any]] = _load_trench_monsters()


def _load_trench_drops() -> Dict[Tuple[int, int], List[int]]:
    """从普通/精英关卡表加载每关的可掉落道具 entry 列表（dorp_desc_type==4）。"""
    drops: Dict[Tuple[int, int], List[int]] = {}
    for dup_type, fname in ((0, 'trench_normal_config.tsv.bytes'), (1, 'trench_elite_config.tsv.bytes')):
        path = os.path.join(_TSV_DIR, fname)
        if not os.path.exists(path):
            continue
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                cols = line.rstrip('\r\n').split('\t')
                if not cols or not cols[0].isdigit() or len(cols) <= 20:
                    continue
                tid = int(cols[0])
                types = [x.strip() for x in cols[19].split('|')] if cols[19].strip() else []
                entries = [x.strip() for x in cols[20].split('|')] if cols[20].strip() else []
                item_ids: List[int] = []
                for idx, e_str in enumerate(entries):
                    if not e_str.lstrip('-').isdigit():
                        continue
                    eid = int(e_str)
                    dtype = types[idx] if idx < len(types) else '4'
                    if eid >= 0 and dtype == '4':
                        item_ids.append(eid)
                if item_ids:
                    drops[(dup_type, tid)] = item_ids
    return drops


TRENCH_DROPS: Dict[Tuple[int, int], List[int]] = _load_trench_drops()


def roll_trench_drop_items(dup_type: int, trench: int) -> List[int]:
    """为单次扫荡/关卡结算抽取至少 1 个该关卡配置的掉落道具。"""
    pool = TRENCH_DROPS.get((int(dup_type), int(trench)))
    if not pool:
        pool = TRENCH_DROPS.get((0, int(trench))) or [774, 775]
    picked = [random.choice(pool)]
    if len(pool) > 1 and random.random() < 0.5:
        picked.append(random.choice(pool))
    return picked


def _load_dup_chapters(col_idx: int = 2) -> Dict[int, set]:
    path = os.path.join(_TSV_DIR, 'duplicate_config.tsv.bytes')
    chapters: Dict[int, set] = {}
    if not os.path.exists(path):
        if col_idx == 4:
            return {0: set(range(0, 6)), 1: set(range(6, 11))}
        return {0: set(range(0, 10)), 1: set(range(10, 20))}
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if cols and cols[0].isdigit() and len(cols) > col_idx:
                did = int(cols[0])
                tids = {int(x) for x in cols[col_idx].split('|') if x.isdigit()}
                if tids:
                    chapters[did] = tids
    return chapters


def _load_elite_limits() -> Dict[int, int]:
    path = os.path.join(_TSV_DIR, 'trench_elite_config.tsv.bytes')
    limits: Dict[int, int] = {}
    if not os.path.exists(path):
        return limits
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if len(cols) > 14 and cols[0].isdigit() and cols[14].lstrip('-').isdigit():
                lim = int(cols[14])
                if lim > 0:
                    limits[int(cols[0])] = lim
    return limits


ELITE_DAILY_DEFAULT_LIMIT = 3
DUP_CHAPTER_TRENCHES: Dict[int, set] = _load_dup_chapters(2)
DUP_ELITE_TRENCHES: Dict[int, set] = _load_dup_chapters(4)
ELITE_TRENCH_LIMITS: Dict[int, int] = _load_elite_limits()


def ensure_elite_daily_state(state: Dict[str, Any] = None) -> Dict[str, Any]:
    st = PROGRESS_STATE if state is None else state
    today = time.strftime('%Y-%m-%d')
    if st.get('eliteDailyDate') != today:
        st['eliteDailyDate'] = today
        st['eliteUsedToday'] = {}
        st['dupBuyTimes'] = {}
    st.setdefault('eliteProgress', 0)
    st.setdefault('elitePassed', {})
    st.setdefault('eliteUsedToday', {})
    st.setdefault('dupBuyTimes', {})
    return st


def get_elite_trench_remain(trench: int, state: Dict[str, Any] = None) -> Tuple[int, int, int]:
    st = ensure_elite_daily_state(state)
    limit = ELITE_TRENCH_LIMITS.get(int(trench), ELITE_DAILY_DEFAULT_LIMIT)
    used = int(st.get('eliteUsedToday', {}).get(str(trench), 0))
    buy_times = int(st.get('dupBuyTimes', {}).get(str(trench), 0))
    remain = max(0, limit * (1 + buy_times) - used)
    grade = int(st.get('elitePassed', {}).get(str(trench), 0))
    return remain, grade, buy_times


def consume_elite_trench_times(trench: int, count: int = 1, state: Dict[str, Any] = None) -> None:
    st = ensure_elite_daily_state(state)
    used_map = st.setdefault('eliteUsedToday', {})
    key = str(trench)
    used_map[key] = int(used_map.get(key, 0)) + max(0, int(count))


def _load_lv_table(filename: str) -> Dict[int, int]:
    path = os.path.join(_TSV_DIR, filename)
    table: Dict[int, int] = {}
    if not os.path.exists(path):
        return table
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if len(cols) >= 3 and cols[1].isdigit() and cols[2].lstrip('-').isdigit():
                lv, need = int(cols[1]), int(cols[2])
                if lv >= 1 and need > 0:
                    table[lv] = need
    return table


def _load_user_phy_table() -> Dict[int, Dict[str, int]]:
    path = os.path.join(_TSV_DIR, 'user_lv_up_config.tsv.bytes')
    table: Dict[int, Dict[str, int]] = {}
    if not os.path.exists(path):
        return table
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if len(cols) >= 9 and cols[1].isdigit():
                lv = int(cols[1])
                pmax = int(cols[3]) if cols[3].isdigit() else 60 + lv
                padd = int(cols[8]) if cols[8].isdigit() else 14
                if lv >= 1:
                    table[lv] = {'max': pmax, 'add': padd}
    return table


USER_LV_EXP = _load_lv_table('user_lv_up_config.tsv.bytes')
CARD_LV_EXP = _load_lv_table('card_lv_up_config.tsv.bytes')
USER_PHY_TABLE = _load_user_phy_table()


def get_max_phy_force(level: int) -> int:
    return USER_PHY_TABLE.get(level, {}).get('max', 59 + level)


def _get_card_equips(cstate: Dict[str, Any], spec: Dict[str, Any]) -> List[Dict[str, int]]:
    """读取卡牌 6 件装备状态，未持久化时回退到卡牌初始装备与当前等级/品质。"""
    lv = int(cstate.get('level', 1))
    quality = int(cstate.get('quality', 1))
    raw_equips = cstate.get('equips')
    if isinstance(raw_equips, list) and len(raw_equips) == 6:
        return [
            {
                'part': int(eq.get('part', p)),
                'entry': int(eq.get('entry', spec['equips'][p])),
                'quality': int(eq.get('quality', quality)),
                'lv': int(eq.get('lv', lv)),
            }
            for p, eq in enumerate(raw_equips)
        ]
    return [
        {'part': p, 'entry': eq_entry, 'quality': quality, 'lv': lv}
        for p, eq_entry in enumerate(spec['equips'])
    ]


def _ensure_card_equips(cstate: Dict[str, Any], spec: Dict[str, Any]) -> List[Dict[str, int]]:
    equips = _get_card_equips(cstate, spec)
    cstate['equips'] = equips
    return equips


def _get_card_equip_slots(cstate: Dict[str, Any]) -> List[Dict[str, int]]:
    """读取卡牌 6 个装备位凝练等级与经验。"""
    lv = int(cstate.get('level', 1))
    raw_slots = cstate.get('equipSlots')
    if isinstance(raw_slots, list) and len(raw_slots) == 6:
        return [
            {'level': int(s.get('level', lv)), 'exp': int(s.get('exp', 0))}
            for s in raw_slots
        ]
    return [{'level': lv, 'exp': 0} for _ in range(6)]


def _ensure_card_equip_slots(cstate: Dict[str, Any]) -> List[Dict[str, int]]:
    slots = _get_card_equip_slots(cstate)
    cstate['equipSlots'] = slots
    return slots


def _build_card_dict(cid: int, spec: Dict[str, Any], now: int) -> Dict[str, Any]:
    cstate = PROGRESS_STATE.get('cards', {}).get(str(cid), {'level': 1, 'curExp': 0})
    lv = int(cstate.get('level', 1))
    cur_exp = int(cstate.get('curExp', 0))
    star_lv = int(cstate.get('starLv', 1))
    quality = int(cstate.get('quality', 1))
    skill_lvs = cstate.get('skills', [1, 1, 1, 1])
    equips = _get_card_equips(cstate, spec)
    skills = [{'skillPos': idx, 'skillLevel': int(skill_lvs[idx]) if idx < len(skill_lvs) else 1} for idx in range(4)]
    suffixes = [{'part': p, 'dayTimes': 0, 'Exp': 0, 'attrInfo': []} for p in range(6)]
    return {
        'card_id': cid,
        'cardInfo': {
            'entry': spec['entry'],
            'level': lv,
            'curExp': cur_exp,
            'skillInfo': skills,
            'quality': quality,
            'starLv': star_lv,
            'createTime': now,
        },
        'equipInfo': equips,
        'equipSuffix': suffixes,
    }


DEFAULT_ITEMS: Dict[str, int] = {
    '700': 20,   # 魔法泉水
    '701': 10,   # 魔法药剂
    '702': 5,    # 魔法奶酪
    '769': 10,   # 小金龙Ⅰ
    '770': 5,    # 小金龙Ⅱ
    '936': 50,   # 扫荡券
    '2422': 10,  # 小体力卡
    '2423': 5,   # 中体力卡
    '703': 30,   # 万能碎片
    '704': 20,   # 碎片-哀木涕
    '705': 20,   # 碎片-傻馒
    '706': 20,   # 碎片-呆呆
    '774': 15,   # 青铜刀锋
    '775': 15,   # 轻型皮革
    '856': 5,    # 金钥匙
    '857': 10,   # 银钥匙
    '1226': 10,  # 普通召唤单抽券
    '1227': 2,   # 普通召唤十抽券
    '0': 2,      # 侍从胸甲
    '1': 2,      # 兵士披风
    '2': 2,      # 步兵护腿
}


def _default_progress_state() -> Dict[str, Any]:
    default_cards = {str(cid): {'level': 1, 'curExp': 0} for cid in (1001, 1002, 1003, 1004)}
    return {
        'normalProgress': 0,
        'passed': {},
        'level': 1,
        'exp': 0,
        'gold': 100000,
        'stone': 10000,
        'phyForce': 120,
        'name': 'mt2crack1',
        'headEntry': 1,
        'headFrameEntry': 0,
        'signature': '',
        'titleEntry': 0,
        'eliteProgress': 0,
        'elitePassed': {},
        'eliteUsedToday': {},
        'dupBuyTimes': {},
        'cards': default_cards,
        'items': dict(DEFAULT_ITEMS),
    }


def _normalize_progress_state(data: Dict[str, Any]) -> Dict[str, Any]:
    default_cards = {str(cid): {'level': 1, 'curExp': 0} for cid in (1001, 1002, 1003, 1004)}
    data.setdefault('level', 1)
    data.setdefault('exp', 0)
    data.setdefault('gold', 100000)
    data.setdefault('stone', 10000)
    data.setdefault('phyForce', 120)
    data.setdefault('name', 'mt2crack1')
    data.setdefault('headEntry', 1)
    data.setdefault('headFrameEntry', 0)
    data.setdefault('signature', '')
    data.setdefault('titleEntry', 0)
    data.setdefault('eliteProgress', 0)
    data.setdefault('elitePassed', {})
    data.setdefault('eliteUsedToday', {})
    data.setdefault('dupBuyTimes', {})
    data.setdefault('cards', default_cards)
    if 'items' not in data:
        data['items'] = dict(DEFAULT_ITEMS)
    return data


def _load_legacy_progress(path: str) -> Dict[str, Any]:
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return _normalize_progress_state(data)
        except Exception:
            pass
    return _default_progress_state()


_PLAYER_STORE = PlayerStore(_DB_PATH)


def load_progress() -> Dict[str, Any]:
    # Tests and local tooling historically override _SAVE_PATH to exercise the
    # JSON compatibility path. The production path imports JSON into SQLite once.
    if os.path.abspath(_SAVE_PATH) != _DEFAULT_SAVE_PATH:
        return _load_legacy_progress(_SAVE_PATH)
    data = _PLAYER_STORE.load_player_state(_PLAYER_STORE_USER_ID, _SAVE_PATH)
    return _normalize_progress_state(data) if data is not None else _default_progress_state()


def save_progress(state: Dict[str, Any]) -> None:
    if os.path.abspath(_SAVE_PATH) != _DEFAULT_SAVE_PATH:
        os.makedirs(os.path.dirname(_SAVE_PATH), exist_ok=True)
        with open(_SAVE_PATH, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        return
    if getattr(_STATE_WRITE_BATCH, 'active', False):
        _STATE_WRITE_BATCH.state = state
        _STATE_WRITE_BATCH.dirty = True
        return
    _PLAYER_STORE.save_player_state(_PLAYER_STORE_USER_ID, state)


def begin_progress_batch() -> None:
    _STATE_WRITE_BATCH.active = True
    _STATE_WRITE_BATCH.dirty = False
    _STATE_WRITE_BATCH.state = None
    _STATE_WRITE_BATCH.committed = False


def commit_progress_batch() -> bool:
    if not getattr(_STATE_WRITE_BATCH, 'active', False):
        return False
    if not getattr(_STATE_WRITE_BATCH, 'dirty', False):
        return False
    state = _STATE_WRITE_BATCH.state
    _PLAYER_STORE.save_player_state(_PLAYER_STORE_USER_ID, state)
    _STATE_WRITE_BATCH.dirty = False
    _STATE_WRITE_BATCH.committed = True
    return True


def discard_progress_batch() -> None:
    if getattr(_STATE_WRITE_BATCH, 'active', False):
        _STATE_WRITE_BATCH.dirty = False
        _STATE_WRITE_BATCH.state = None


def end_progress_batch() -> None:
    _STATE_WRITE_BATCH.active = False
    _STATE_WRITE_BATCH.dirty = False
    _STATE_WRITE_BATCH.state = None
    _STATE_WRITE_BATCH.committed = False


PROGRESS_STATE: Dict[str, Any] = load_progress()

STARTER_HEROES: Dict[int, Dict[str, Any]] = {
    1001: {
        'entry': 0,  # 哀木涕
        'equips': (252, 0, 1, 2, 3, 4),
        'normalSkills': [3, 1, 4, 3],
        'defaultSkill': 3,
        'activeSkill': 0,
        'foremostSkill': 2,
        'prewarSkill': 402,
        'prewarSkill2': 656,
    },
    1002: {
        'entry': 1,  # 傻馒
        'equips': (497, 175, 176, 177, 178, 179),
        'normalSkills': [43, 43, 41, 43, 41],
        'defaultSkill': 43,
        'activeSkill': 40,
        'foremostSkill': 910,
        'prewarSkill': 42,
        'prewarSkill2': 409,
    },
    1003: {
        'entry': 3,  # 劣人
        'equips': (413, 105, 106, 107, 108, 109),
        'normalSkills': [405, 21, 23, 23, 21],
        'defaultSkill': 23,
        'activeSkill': 20,
        'foremostSkill': -1,
        'prewarSkill': -1,
        'prewarSkill2': 843,
    },
    1004: {
        'entry': 6,  # 沐丝
        'equips': (679, 210, 211, 212, 213, 214),
        'normalSkills': [36, 38, 36, 1322],
        'defaultSkill': 38,
        'activeSkill': 35,
        'foremostSkill': 693,
        'prewarSkill': 694,
        'prewarSkill2': -1,
    },
}


def build_card_bag_payload() -> bytes:
    cards = []
    slots = []
    now = int(time.time())
    for cid, spec in STARTER_HEROES.items():
        cstate = PROGRESS_STATE.get('cards', {}).get(str(cid), {'level': 1, 'curExp': 0})
        cdict = _build_card_dict(cid, spec, now)
        cards.append(cdict)
        slots.append({
            'cardEntry': spec['entry'],
            'parts': _get_card_equip_slots(cstate),
        })
    return fastbuf_auto.encode_class('S2C_GetCardBag', {
        'cardList': cards,
        'cardEquipSlots': slots,
    })


def _make_skill_lvs(skills: List[int], lv: int) -> List[Dict[str, int]]:
    seen = set()
    out = []
    for sid in skills:
        if sid >= 0 and sid not in seen:
            seen.add(sid)
            out.append({'entry': sid, 'level': lv})
    return out


def _make_hero_actor(cid: int) -> Dict[str, Any]:
    spec = _get_card_spec(cid)
    cstate = PROGRESS_STATE.get('cards', {}).get(str(cid), {'level': 1, 'curExp': 0})
    lv = int(cstate.get('level', 1))
    star_lv = int(cstate.get('starLv', 1))
    hp = 1000 + (lv - 1) * 200
    atk = 75 + (lv - 1) * 18
    all_skills = list(spec['normalSkills']) + [
        spec['activeSkill'], spec['foremostSkill'],
        spec['prewarSkill'], spec['prewarSkill2'], spec['defaultSkill'],
    ]
    return {
        'isCard': True,
        'curHp': hp,
        'radius': 0.5,
        'entry': spec['entry'],
        'canMove': True,
        'hate': 1,
        'level': lv,
        'quality': 1,
        'starlv': star_lv,
        'maxHp': hp,
        'attack': atk,
        'physicsDefence': 8 + (lv - 1) * 2,
        'spellDefence': 8 + (lv - 1) * 2,
        'critRate': 1000,
        'critDmg': 15000,
        'hitRate': 10000,
        'beHealMod': 10000,
        'healMod': 10000,
        'attackSpeed': 1.0,
        'energyRecover': 50,
        'energyRecoverOnAttack': 100,
        'energyMod': 10000,
        'normalSkills': list(spec['normalSkills']),
        'activeSkill': spec['activeSkill'],
        'foremostSkill': spec['foremostSkill'],
        'prewarSkill': spec['prewarSkill'],
        'prewarSkill2': spec['prewarSkill2'],
        'prewarSkill3': -1,
        'prewarSkill4': -1,
        'backupSkill': -1,
        'defaultSkill': spec['defaultSkill'],
        'skillLvList': _make_skill_lvs(all_skills, lv),
        'version': 1,
    }


def _make_monster_actor(entry: int, hp: int, attack: int,
                        normal_skills: List[int] = None,
                        default_skill: int = 162,
                        active_skill: int = -1,
                        physics_def: int = 10,
                        spell_def: int = 10,
                        crit_rate: int = 500,
                        crit_dmg: int = 15000,
                        hit_rate: int = 9000,
                        level: int = 1) -> Dict[str, Any]:
    return {
        'isCard': False,
        'curHp': hp,
        'radius': 0.5,
        'entry': entry,
        'canMove': True,
        'hate': 1,
        'level': level,
        'quality': 1,
        'starlv': 1,
        'maxHp': hp,
        'attack': attack,
        'physicsDefence': physics_def,
        'spellDefence': spell_def,
        'critRate': crit_rate,
        'critDmg': crit_dmg,
        'hitRate': hit_rate,
        'beHealMod': 10000,
        'healMod': 10000,
        'attackSpeed': 1.0,
        'energyRecover': 0,
        'energyRecoverOnAttack': 80,
        'energyMod': 10000,
        'normalSkills': list(normal_skills or [162]),
        'activeSkill': active_skill,
        'foremostSkill': -1,
        'prewarSkill': -1,
        'prewarSkill2': -1,
        'prewarSkill3': -1,
        'prewarSkill4': -1,
        'backupSkill': -1,
        'defaultSkill': default_skill,
        'skillLvList': _make_skill_lvs(list(normal_skills or [162]) + [active_skill, default_skill], level),
        'version': 1,
    }


def decode_c2s_duplicate_combat(payload: bytes) -> Dict[str, Any]:
    r = codec.FastBufReader(payload)
    r.i64()  # userid
    r.i32()  # key
    r.i32()  # protocolKey
    dup_data = {
        'dupEntry': r.i32(),
        'dupType': r.i32(),
        'trenchEntry': r.i32(),
        'battleEntry': r.i32(),
        'stage': r.u8(),
        'grade': r.u8(),
    }
    cnt = r.i16()
    card_ids = [r.i64() for _ in range(cnt)]
    friend_id = r.i64()
    start_time = r.u32()
    step = r.i32()
    return {
        'dupData': dup_data,
        'cardPosList': card_ids,
        'friendUserId': friend_id,
        'start_time': start_time,
        'step': step,
    }


def build_s2c_duplicate_combat(req: Dict[str, Any]) -> bytes:
    cids = req.get('cardPosList') or [1001, 1002, 1003, 1004]
    attacker_actors = [_make_hero_actor(cid) for cid in cids]
    trench_id = int(req.get('dupData', {}).get('trenchEntry', 0))
    trench_cfg = TRENCH_MONSTERS.get(trench_id)
    if trench_cfg:
        wave_cnt = trench_cfg['waves']
        specs = trench_cfg['monsters']
    else:
        wave_cnt = 3
        specs = [
            {'entry': 4, 'hp': 200, 'attack': 18, 'normalSkills': [162], 'defaultSkill': 162, 'activeSkill': -1},
            {'entry': 5, 'hp': 182, 'attack': 16, 'normalSkills': [162], 'defaultSkill': 162, 'activeSkill': -1},
        ]
    wave = {
        'actor': [
            _make_monster_actor(
                m['entry'], m['hp'], m['attack'],
                m.get('normalSkills'), m.get('defaultSkill', 162), m.get('activeSkill', -1),
                m.get('physicsDefence', 10), m.get('spellDefence', 10),
                m.get('critRate', 500), m.get('critDmg', 15000), m.get('hitRate', 9000),
                m.get('level', 1),
            )
            for m in specs
        ]
    }
    payload = fastbuf_auto.encode_class('S2C_DuplicateCombat', {
        'result': 0,
        'dupData': req['dupData'],
        'combat_data': {
            'seed': 12345,
            'attacker': {'actor': attacker_actors},
            'defenderList': [wave for _ in range(wave_cnt)],
        },
        'phyForce': 114,
        'gold': 100000,
        'stone': 10000,
        'step': req.get('step', 0),
    })
    return codec.Frame(opcode=66, payload=payload).pack()


def decode_c2s_duplicate_end(payload: bytes) -> Dict[str, Any]:
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    res = r.bool()
    dmg = int.from_bytes(r._take(8), 'little')
    deaths = r.i32()
    duration = r.i32()
    return {'result': res, 'damage_amount': dmg, 'deaths': deaths, 'time': duration}


def build_s2c_duplicate_end(last_dup: Dict[str, Any], passed: bool = True,
                            combat_cards: List[int] = None, *, result: int = 0) -> bytes:
    passed = passed and result == 0
    dup_out = dict(last_dup)
    dup_out['grade'] = 3 if passed else 0
    updated_cards = []
    if passed:
        trench = int(dup_out.get('trenchEntry', 0))
        dup_type = int(dup_out.get('dupType', 0))
        if dup_type == 1:
            ensure_elite_daily_state(PROGRESS_STATE)
            PROGRESS_STATE.setdefault('elitePassed', {})[str(trench)] = 3
            if trench + 1 > int(PROGRESS_STATE.get('eliteProgress', 0)):
                PROGRESS_STATE['eliteProgress'] = trench + 1
            consume_elite_trench_times(trench, 1, PROGRESS_STATE)
            phy_cost = 12
        else:
            PROGRESS_STATE.setdefault('passed', {})[str(trench)] = 3
            if trench + 1 > int(PROGRESS_STATE.get('normalProgress', 0)):
                PROGRESS_STATE['normalProgress'] = trench + 1
            phy_cost = 6

        # Player XP & leveling
        u_lv = int(PROGRESS_STATE.get('level', 1))
        u_exp = int(PROGRESS_STATE.get('exp', 0)) + 16
        while u_lv < 99:
            need = USER_LV_EXP.get(u_lv, u_lv * 10)
            if u_exp >= need:
                u_exp -= need
                u_lv += 1
                add_phy = USER_PHY_TABLE.get(u_lv, {}).get('add', 14)
                PROGRESS_STATE['phyForce'] = int(PROGRESS_STATE.get('phyForce', 60)) + add_phy
            else:
                break
        PROGRESS_STATE['level'] = u_lv
        PROGRESS_STATE['exp'] = u_exp
        PROGRESS_STATE['gold'] = int(PROGRESS_STATE.get('gold', 100000)) + 200
        PROGRESS_STATE['phyForce'] = max(0, int(PROGRESS_STATE.get('phyForce', 120)) - phy_cost)

        # Card XP & leveling (capped at player level)
        now = int(time.time())
        cids = combat_cards or [1001, 1002, 1003, 1004]
        cards_state = PROGRESS_STATE.setdefault('cards', {})
        for cid in cids:
            cs = cards_state.setdefault(str(cid), {'level': 1, 'curExp': 0})
            c_lv = int(cs.get('level', 1))
            c_exp = int(cs.get('curExp', 0)) + 30
            while c_lv < u_lv:
                need = CARD_LV_EXP.get(c_lv, c_lv * 20)
                if c_exp >= need:
                    c_exp -= need
                    c_lv += 1
                else:
                    break
            cs['level'] = c_lv
            cs['curExp'] = c_exp
            updated_cards.append(_build_card_dict(cid, _get_card_spec(cid), now))

        save_progress(PROGRESS_STATE)

    payload = fastbuf_auto.encode_class('S2C_DuplicateEndReq', {
        'result': result,
        'dupData': dup_out,
        'reward': {
            'gold': 200 if passed else 0,
            'exp': 16 if passed else 0,
            'card_exp': 30 if passed else 0,
        },
        'grade': 3 if passed else 0,
        'is_pass': passed,
        'level': int(PROGRESS_STATE.get('level', 1)),
        'exp': int(PROGRESS_STATE.get('exp', 0)),
        'phyForce': int(PROGRESS_STATE.get('phyForce', 120)),
        'cards': updated_cards,
    })
    return codec.Frame(opcode=354, payload=payload).pack()


def build_s2c_duplicate_progress() -> bytes:
    payload = fastbuf_auto.encode_class('S2C_GetDuplicateProgress', {
        'result': 0,
        'normalProgress': int(PROGRESS_STATE.get('normalProgress', 0)),
        'eliteProgress': int(PROGRESS_STATE.get('eliteProgress', 0)),
    })
    return codec.Frame(opcode=68, payload=payload).pack()


def build_s2c_duplicate_remain(dup_type: int = 0, dup_entry: int = 0) -> bytes:
    if dup_type == 1:
        st = ensure_elite_daily_state(PROGRESS_STATE)
        allowed = DUP_ELITE_TRENCHES.get(dup_entry)
        if allowed:
            trench_ids = sorted(allowed)
        else:
            keys = set(st.get('elitePassed', {}).keys()) | set(st.get('eliteUsedToday', {}).keys()) | set(st.get('dupBuyTimes', {}).keys())
            trench_ids = sorted(int(k) for k in keys if str(k).lstrip('-').isdigit())
        remain_list = []
        for tid in trench_ids:
            remain, grade, buy_times = get_elite_trench_remain(tid, st)
            remain_list.append({'entry': tid, 'remain': remain, 'grade': grade, 'buy_times': buy_times})
    elif dup_type == 17:
        remain_list = []
    else:
        allowed = DUP_CHAPTER_TRENCHES.get(dup_entry)
        remain_list = [
            {'entry': int(k), 'remain': -1, 'grade': int(v), 'buy_times': 0}
            for k, v in PROGRESS_STATE.get('passed', {}).items()
            if allowed is None or int(k) in allowed
        ]
    payload = fastbuf_auto.encode_class('S2C_GetDuplicateRemain', {
        'result': 0,
        'dupType': dup_type,
        'dupEntry': dup_entry,
        'remainList': remain_list,
    })
    return codec.Frame(opcode=70, payload=payload).pack()


def build_s2c_pick_duplicate_reward(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    dup_entry = r.i32()
    dup_type = r.i32()
    pick_star = r.i32()
    bonus_gold = 5000
    bonus_stone = 200
    PROGRESS_STATE['gold'] = int(PROGRESS_STATE.get('gold', 100000)) + bonus_gold
    PROGRESS_STATE['stone'] = int(PROGRESS_STATE.get('stone', 10000)) + bonus_stone
    reward_items = []
    for eid in (0, 1, 2):
        new_num = add_item(eid, 2, save=False)
        reward_items.append({'entry': eid, 'num': new_num, 'diff': 2})
    save_progress(PROGRESS_STATE)
    out = fastbuf_auto.encode_class('S2C_PickDuplicateReward', {
        'result': 0,
        'duplicateEntry': dup_entry,
        'duplicateType': dup_type,
        'pickStar': pick_star,
        'gold': bonus_gold,
        'stone': bonus_stone,
        'itemList': reward_items,
    })
    return codec.Frame(opcode=788, payload=out).pack()


def build_s2c_get_skill_point() -> bytes:
    pts = int(PROGRESS_STATE.get('skillPoint', 10))
    payload = fastbuf_auto.encode_class('S2C_GetSkillPoint', {
        'result': 0,
        'skillPoint': {
            'totalPoint': pts,
            'passTime': 0,
            'maxPoint': 10,
            'buyCount': 0,
        },
    })
    return codec.Frame(opcode=916, payload=payload).pack()


def _load_hero_pool() -> Dict[int, Dict[str, Any]]:
    path = os.path.join(_TSV_DIR, 'card_config.tsv.bytes')
    pool: Dict[int, Dict[str, Any]] = {}
    if not os.path.exists(path):
        return pool
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if len(cols) > 65 and cols[0].isdigit():
                eid = int(cols[0])
                equips = tuple(int(cols[c]) if cols[c].lstrip('-').isdigit() else 0 for c in range(15, 21))
                ns = [int(x) for x in cols[63].split('|') if x.lstrip('-').isdigit()] or [3]
                ds = int(cols[64]) if cols[64].lstrip('-').isdigit() else ns[0]
                ac = int(cols[65]) if cols[65].lstrip('-').isdigit() else -1
                pool[eid] = {
                    'entry': eid, 'equips': equips, 'normalSkills': ns,
                    'defaultSkill': ds, 'activeSkill': ac,
                    'foremostSkill': int(cols[66]) if len(cols) > 66 and cols[66].lstrip('-').isdigit() else -1,
                    'prewarSkill': int(cols[67]) if len(cols) > 67 and cols[67].lstrip('-').isdigit() else -1,
                    'prewarSkill2': int(cols[68]) if len(cols) > 68 and cols[68].lstrip('-').isdigit() else -1,
                }
    return pool


HERO_POOL: Dict[int, Dict[str, Any]] = _load_hero_pool()


def _load_lottery_options() -> Dict[int, Dict[str, int]]:
    path = os.path.join(_TSV_DIR, 'lottery_card_option_config.tsv.bytes')
    opts: Dict[int, Dict[str, int]] = {}
    if not os.path.exists(path):
        return opts
    pool_options = {}
    pool_path = os.path.join(_TSV_DIR, 'lottery_card_config.tsv.bytes')
    if os.path.exists(pool_path):
        with open(pool_path, 'r', encoding='utf-8', errors='replace') as stream:
            next(stream, None)
            for line in stream:
                cols = line.rstrip('\r\n').split('\t')
                if len(cols) < 14 or not cols[0].isdigit():
                    continue
                tickets = cols[13].split('|')
                for index, option in enumerate(cols[7].split('|')):
                    if option.isdigit():
                        ticket = tickets[index] if index < len(tickets) else '-1'
                        pool_options[int(option)] = (
                            int(cols[0]), int(ticket) if ticket.isdigit() else -1)
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if len(cols) >= 9 and cols[0].isdigit():
                oid = int(cols[0])
                stone = int(cols[4]) if cols[4].isdigit() else 0
                gold = int(cols[5]) if cols[5].isdigit() else 0
                cnt = int(cols[6]) if cols[6].isdigit() else 1
                drop_id = int(cols[7]) if cols[7].lstrip('-').isdigit() else -1
                last_drop = int(cols[8]) if cols[8].lstrip('-').isdigit() else -1
                opts[oid] = {
                    'stone': max(0, stone), 'gold': max(0, gold), 'count': max(1, cnt),
                    'drop': drop_id, 'last_drop': last_drop if last_drop >= 0 else drop_id,
                    'lottery_entry': pool_options.get(oid, (-1, -1))[0],
                    'ticket_entry': pool_options.get(oid, (-1, -1))[1],
                    'free_cd': int(cols[21]) if len(cols) > 21 and cols[21].isdigit() else 0,
                    'day_free_count': int(cols[22]) if len(cols) > 22 and cols[22].isdigit() else 0,
                }
    return opts


def _load_drop_tables():
    schemes: Dict[int, List[int]] = {}
    groups: Dict[int, Any] = {}
    pools: Dict[int, Any] = {}
    s_path = os.path.join(_TSV_DIR, 'drop_scheme_config.tsv.bytes')
    g_path = os.path.join(_TSV_DIR, 'drop_group_config.tsv.bytes')
    p_path = os.path.join(_TSV_DIR, 'drop_pool_config.tsv.bytes')
    if os.path.exists(s_path):
        with open(s_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) >= 4 and c[0].isdigit():
                    schemes[int(c[0])] = [int(x) for x in c[3].split('|') if x.isdigit()]
    if os.path.exists(g_path):
        with open(g_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) >= 3 and c[0].isdigit():
                    w = int(c[1]) if c[1].isdigit() else 1
                    pids = [int(x) for x in c[2].split('|') if x.isdigit()]
                    groups[int(c[0])] = (max(1, w), pids)
    if os.path.exists(p_path):
        with open(p_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) >= 4 and c[0].isdigit():
                    dtype = int(c[1]) if c[1].lstrip('-').isdigit() else 22
                    items = [int(x) for x in c[2].split('|') if x.isdigit()]
                    num = int(c[3]) if c[3].isdigit() else 1
                    pools[int(c[0])] = (dtype, items, max(1, num))
    return schemes, groups, pools


def _load_hero_shards() -> Dict[int, int]:
    shards: Dict[int, int] = {}
    ex_path = os.path.join(_TSV_DIR, 'card_ex_config.tsv.bytes')
    if os.path.exists(ex_path):
        with open(ex_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 3 and c[1].isdigit() and c[3].lstrip('-').isdigit():
                    item_id = int(c[3])
                    if item_id > 0:
                        shards.setdefault(int(c[1]), item_id)

    card_names: Dict[str, int] = {}
    c_path = os.path.join(_TSV_DIR, 'card_config.tsv.bytes')
    i_path = os.path.join(_TSV_DIR, 'item_config.tsv.bytes')
    if os.path.exists(c_path):
        with open(c_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 2 and c[0].isdigit():
                    card_names[c[2].strip()] = int(c[0])
    if os.path.exists(i_path):
        with open(i_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 10 and c[0].isdigit() and c[10] == '3' and c[1].startswith('碎片-'):
                    hname = c[1][3:].strip()
                    if hname in card_names:
                        shards.setdefault(card_names[hname], int(c[0]))
    return shards


LOTTERY_OPTIONS: Dict[int, Dict[str, int]] = _load_lottery_options()
DROP_SCHEMES, DROP_GROUPS, DROP_POOLS = _load_drop_tables()
HERO_SHARDS: Dict[int, int] = _load_hero_shards()


def _add_item(entry: int, num: int) -> None:
    if entry < 0 or num <= 0:
        return
    items = PROGRESS_STATE.setdefault('items', {})
    items[str(entry)] = int(items.get(str(entry), 0)) + int(num)


def _get_card_spec(cid: int) -> Dict[str, Any]:
    if cid in STARTER_HEROES:
        return STARTER_HEROES[cid]
    cstate = PROGRESS_STATE.get('cards', {}).get(str(cid), {})
    entry = int(cstate.get('entry', 0))
    return HERO_POOL.get(entry, STARTER_HEROES[1001])


def build_card_bag_payload_v2() -> bytes:
    cards = []
    slots = []
    now = int(time.time())
    cards_state = PROGRESS_STATE.get('cards', {})
    for cid_str in cards_state:
        cid = int(cid_str)
        spec = _get_card_spec(cid)
        cstate = PROGRESS_STATE.get('cards', {}).get(str(cid), {'level': 1, 'curExp': 0})
        cdict = _build_card_dict(cid, spec, now)
        cards.append(cdict)
        slots.append({
            'cardEntry': spec['entry'],
            'parts': _get_card_equip_slots(cstate),
        })
    return fastbuf_auto.encode_class('S2C_GetCardBag', {
        'cardList': cards,
        'cardEquipSlots': slots,
    })


def get_lottery_free_status(option_entry: int, now: int = None) -> Dict[str, Any]:
    now = int(time.time()) if now is None else int(now)
    opt = LOTTERY_OPTIONS.get(option_entry, {})
    usage = PROGRESS_STATE.get('lotteryFree', {}).get(str(option_entry), {})
    today = time.strftime('%Y-%m-%d', time.localtime(now))
    used = int(usage.get('used', 0)) if usage.get('date') == today else 0
    remain = max(0, int(opt.get('day_free_count', 0)) - used)
    # BoostRecruit.FreeTime, libil2cpp.so:0x120da98-0x120dae8 compares
    # free_cd to server time, then subtracts to get countdown seconds.
    return {
        'entry': option_entry, 'end_time': 0,
        'free_cd': int(usage.get('ready_at', 0)) if remain else -1,
        'free_count': remain, 'used_free': used > 0,
    }


def _lottery_response(lottery_entry: int, option_entry: int, is_cost_niudan: bool,
                      is_free: bool, step: int, result: int, rewards: list,
                      ticket: dict = None) -> bytes:
    status = get_lottery_free_status(option_entry)
    out = fastbuf_auto.encode_class('S2C_DrawLotteryCard', {
        'result': result, 'lotteryEntry': lottery_entry, 'optionEntry': option_entry,
        'isCostNiudan': is_cost_niudan, 'rewardList': rewards,
        'gold': int(PROGRESS_STATE.get('gold', 0)),
        'stone': int(PROGRESS_STATE.get('stone', 0)), 'isFree': is_free,
        'freeCd': status['free_cd'], 'free_count': status['free_count'],
        'itemList': [], 'ticket': ticket or {'entry': -1, 'num': 0, 'diff': 0},
        'step': step, 'progress': 0, 'gold_week_num': 0,
    })
    return codec.Frame(opcode=278, payload=out).pack()


def build_s2c_draw_lottery_card(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    lottery_entry = r.i32()
    option_entry = r.i32()
    is_cost_niudan = r.bool()
    is_free = r.bool()
    use_ticket = r.bool()
    step = r.i32()

    now = int(time.time())
    opt = LOTTERY_OPTIONS.get(option_entry)
    result = 0
    ticket = None
    free_status = get_lottery_free_status(option_entry, now)
    # OpResult values: il2cpp/dump.cs:433392-433394, 434065.
    if opt is None or opt['lottery_entry'] != lottery_entry:
        result = 1202
    elif is_cost_niudan or (is_free and use_ticket):
        result = 12488
    elif is_free:
        if free_status['free_count'] <= 0 or free_status['free_cd'] > now:
            result = 1201
    elif use_ticket:
        entry = opt['ticket_entry']
        result = spend_resources(PROGRESS_STATE, items={entry: 1}) if entry >= 0 else 12488
        if result == 0:
            ticket = {'entry': entry, 'num': int(PROGRESS_STATE['items'].get(str(entry), 0)), 'diff': -1}
    else:
        result = spend_resources(PROGRESS_STATE, stone=opt['stone'], gold=opt['gold'])
    if result:
        return _lottery_response(lottery_entry, option_entry, is_cost_niudan,
                                 is_free, step, result, [])
    if is_free:
        quota = int(opt['day_free_count'])
        PROGRESS_STATE.setdefault('lotteryFree', {})[str(option_entry)] = {
            'date': time.strftime('%Y-%m-%d', time.localtime(now)),
            'used': quota - free_status['free_count'] + 1,
            'ready_at': now + int(opt['free_cd']),
        }
    count = opt['count']
    pool_entries = list(HERO_POOL.keys()) or [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    cards_state = PROGRESS_STATE.setdefault('cards', {})
    owned_entries = {
        int(v.get('entry', STARTER_HEROES[int(k)]['entry'] if int(k) in STARTER_HEROES else -1))
        for k, v in cards_state.items()
    }

    reward_list = []
    for i in range(count):
        scheme_id = opt.get('last_drop', -1) if (count == 10 and i == 9) else opt.get('drop', -1)
        gids = [g for g in DROP_SCHEMES.get(scheme_id, []) if g in DROP_GROUPS]
        if gids:
            weights = [DROP_GROUPS[g][0] for g in gids]
            chosen_gid = random.choices(gids, weights=weights, k=1)[0]
            pids = [p for p in DROP_GROUPS[chosen_gid][1] if p in DROP_POOLS]
            dtype, entries, num = DROP_POOLS[random.choice(pids)] if pids else (1, pool_entries, 1)
            picked = random.choice(entries) if entries else random.choice(pool_entries)
        else:
            dtype, picked, num = (1, random.choice(pool_entries), 1) if (i % 3 == 0 or count == 1) else (22, 704, 1)

        if dtype == 1:
            eid = picked
            if eid not in owned_entries:
                new_cid = max([int(k) for k in cards_state.keys()] + [1004]) + 1
                cards_state[str(new_cid)] = {'entry': eid, 'level': 1, 'curExp': 0, 'skills': [1, 1, 1, 1]}
                owned_entries.add(eid)
                cdict = _build_card_dict(new_cid, HERO_POOL.get(eid, STARTER_HEROES[1001]), now)
                reward_list.append({
                    'card': {'newCard': [cdict], 'newItem': []},
                    'item': {'entry': -1, 'num': 0, 'diff': 0},
                    'stone': 0,
                })
            else:
                shard_id = HERO_SHARDS.get(eid, 704)
                shard_num = 7
                _add_item(shard_id, shard_num)
                reward_list.append({
                    'card': {'newCard': [], 'newItem': [{'entry': shard_id, 'num': shard_num, 'diff': 0}]},
                    'item': {'entry': -1, 'num': 0, 'diff': 0},
                    'stone': 0,
                })
        else:
            _add_item(picked, num)
            reward_list.append({
                'card': {'newCard': [], 'newItem': []},
                'item': {'entry': picked, 'num': num, 'diff': 0},
                'stone': 0,
            })

    save_progress(PROGRESS_STATE)
    return _lottery_response(lottery_entry, option_entry, is_cost_niudan,
                             is_free, step, 0, reward_list, ticket)


def _load_item_meta() -> Dict[int, Dict[str, int]]:
    path = os.path.join(_TSV_DIR, 'item_config.tsv.bytes')
    meta: Dict[int, Dict[str, int]] = {}
    if not os.path.exists(path):
        return meta
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if not cols or not cols[0].isdigit():
                continue
            eid = int(cols[0])
            itype = int(cols[10]) if len(cols) > 10 and cols[10].lstrip('-').isdigit() else 0
            sell_type = int(cols[14]) if len(cols) > 14 and cols[14].lstrip('-').isdigit() else 0
            sell_price = int(cols[15]) if len(cols) > 15 and cols[15].lstrip('-').isdigit() else 50
            param0 = int(cols[19]) if len(cols) > 19 and cols[19].lstrip('-').isdigit() else 0
            meta[eid] = {
                'type': itype,
                'sell_type': sell_type,
                'sell_price': max(1, sell_price),
                'param0': param0,
            }
    return meta


ITEM_META: Dict[int, Dict[str, int]] = _load_item_meta()


def _load_item_choose_config() -> Dict[int, List[Tuple[int, int, int]]]:
    """加载 item_choose_config.tsv.bytes，返回 {choose_id: [(reward_type, entry, num), ...]}。"""
    path = os.path.join(_TSV_DIR, 'item_choose_config.tsv.bytes')
    choices_map: Dict[int, List[Tuple[int, int, int]]] = {}
    if not os.path.exists(path):
        return choices_map
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if len(cols) < 2 or not cols[0].lstrip('-').isdigit():
                continue
            cid = int(cols[0])
            entries: List[Tuple[int, int, int]] = []
            for seg in cols[1].split('#'):
                parts = seg.split('|')
                if len(parts) == 3:
                    try:
                        entries.append((int(parts[0]), int(parts[1]), int(parts[2])))
                    except ValueError:
                        continue
            choices_map[cid] = entries
    return choices_map


ITEM_CHOOSE_CONFIG: Dict[int, List[Tuple[int, int, int]]] = _load_item_choose_config()


def add_item(entry: int, num: int = 1, save: bool = True) -> int:
    if entry < 0 or num <= 0:
        return 0
    items = PROGRESS_STATE.setdefault('items', {})
    key = str(entry)
    new_num = int(items.get(key, 0)) + int(num)
    items[key] = new_num
    if save:
        save_progress(PROGRESS_STATE)
    return new_num


def consume_item(entry: int, num: int = 1, save: bool = True) -> int:
    items = PROGRESS_STATE.setdefault('items', {})
    key = str(entry)
    cur = int(items.get(key, 0))
    if cur <= 0 or num <= 0:
        return max(0, cur)
    rem = max(0, cur - int(num))
    if rem == 0:
        items.pop(key, None)
    else:
        items[key] = rem
    if save:
        save_progress(PROGRESS_STATE)
    return rem


def build_s2c_get_item_list() -> bytes:
    items_state = PROGRESS_STATE.get('items', {})
    item_list = [
        {'entry': int(k), 'num': int(v), 'diff': 0}
        for k, v in sorted(items_state.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0)
        if str(k).lstrip('-').isdigit() and int(v) > 0
    ]
    payload = fastbuf_auto.encode_class('S2C_GetItemList', {
        'result': 0,
        'itemList': item_list,
    })
    return codec.Frame(opcode=880, payload=payload).pack()


def build_s2c_get_bag_item_alter() -> bytes:
    payload = fastbuf_auto.encode_class('S2C_GetBagItemAlter', {
        'result': 0,
        'activetimes': [],
    })
    return codec.Frame(opcode=2421, payload=payload).pack()


def build_s2c_sell_item(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    cnt = r.i16()
    updated_items = []
    gain_gold = 0
    for _ in range(cnt):
        entry = r.i32()
        num = r.i32()
        _diff = r.i32()
        cur = int(PROGRESS_STATE.get('items', {}).get(str(entry), 0))
        sell_cnt = min(cur, max(0, num))
        rem = consume_item(entry, sell_cnt, save=False)
        price = ITEM_META.get(entry, {}).get('sell_price', 100)
        gain_gold += price * sell_cnt
        updated_items.append({'entry': entry, 'num': rem, 'diff': -sell_cnt})
    PROGRESS_STATE['gold'] = int(PROGRESS_STATE.get('gold', 100000)) + gain_gold
    save_progress(PROGRESS_STATE)
    out = fastbuf_auto.encode_class('S2C_SellItem', {
        'result': 0,
        'gold': int(PROGRESS_STATE['gold']),
        'items': updated_items,
        'stone': int(PROGRESS_STATE.get('stone', 10000)),
    })
    return codec.Frame(opcode=884, payload=out).pack()


MAX_USER_EXP_POOL_LIMIT = 99999999
DEFAULT_EXP_POOL = 100000


def get_exp_pool_status(state: Dict[str, Any] = None) -> Dict[str, int]:
    """获取玩家英雄经验池数值与上限（对应 FastBuf.User.exp_pool / exp_pool_limit）."""
    st = PROGRESS_STATE if state is None else state
    cur = max(0, int(st.get('expPool', DEFAULT_EXP_POOL)))
    return {
        'exp_pool': min(cur, MAX_USER_EXP_POOL_LIMIT),
        'exp_pool_limit': MAX_USER_EXP_POOL_LIMIT,
    }


def build_s2c_use_item(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    item_entry = r.i32()
    use_num = max(1, r.i32())
    _card_id = r.i64()
    _part = r.i32()
    select_index = r.i32()
    cur = int(PROGRESS_STATE.get('items', {}).get(str(item_entry), 0))
    actual = min(cur, use_num) if cur > 0 else 0
    meta = ITEM_META.get(item_entry, {})
    itype = meta.get('type', 0)
    param0 = meta.get('param0', 0)
    if itype == 4 and actual > 0:
        cur_pool = max(0, int(PROGRESS_STATE.get('expPool', DEFAULT_EXP_POOL)))
        if cur_pool >= MAX_USER_EXP_POOL_LIMIT:
            out_err = fastbuf_auto.encode_class('S2C_UseItem', {
                'result': 1,
                'useItem': {'entry': item_entry, 'num': cur, 'diff': 0},
                'gold': int(PROGRESS_STATE.get('gold', 100000)),
                'changeCard': [],
                'reward': {
                    'gold': 0,
                    'exp': 0,
                    'stone': 0,
                    'phyforce': 0,
                    'exp_pool': 0,
                    'need_add_drop_item': False,
                    'items': [],
                },
                'phy': int(PROGRESS_STATE.get('phyForce', 120)),
                'consumeItem': {'entry': -1, 'num': 0, 'diff': 0},
            })
            return codec.Frame(opcode=882, payload=out_err).pack()
    rem = consume_item(item_entry, actual, save=False)
    reward_gold = 0
    reward_stone = 0
    reward_phyforce = 0
    reward_exp = 0
    reward_exp_pool = 0
    reward_items: List[Dict[str, int]] = []
    if actual > 0:
        if itype == 4:  # ItemCategory_Exp 魔法泉水/药剂/奶酪/松露等
            cur_pool = max(0, int(PROGRESS_STATE.get('expPool', DEFAULT_EXP_POOL)))
            gain_pool = max(1, param0) * actual
            new_pool = min(MAX_USER_EXP_POOL_LIMIT, cur_pool + gain_pool)
            actual_gain = max(0, new_pool - cur_pool)
            PROGRESS_STATE['expPool'] = new_pool
            reward_exp_pool += actual_gain
        elif itype == 5:  # 小金龙等金币道具
            gain_gold = max(1000, param0) * actual
            PROGRESS_STATE['gold'] = int(PROGRESS_STATE.get('gold', 100000)) + gain_gold
            reward_gold += gain_gold
        elif itype == 21:  # 体力卡
            gain_phy = max(20, param0) * actual
            PROGRESS_STATE['phyForce'] = int(PROGRESS_STATE.get('phyForce', 120)) + gain_phy
            reward_phyforce += gain_phy
        elif itype == 33:  # ItemCategory_SelfSelectGift 自选礼包
            choices = ITEM_CHOOSE_CONFIG.get(param0, [])
            if 0 <= select_index < len(choices):
                ctype, cid, cnum = choices[select_index]
                total_gain = max(1, cnum) * actual
                if ctype == 4:  # IconResItemType.Item
                    new_num = add_item(cid, total_gain, save=False)
                    reward_items.append({'entry': cid, 'num': new_num, 'diff': total_gain})
                elif ctype == 2:  # IconResItemType.Gold
                    PROGRESS_STATE['gold'] = int(PROGRESS_STATE.get('gold', 100000)) + total_gain
                    reward_gold += total_gain
                elif ctype == 3:  # IconResItemType.Stone
                    PROGRESS_STATE['stone'] = int(PROGRESS_STATE.get('stone', 10000)) + total_gain
                    reward_stone += total_gain
                elif ctype == 1:  # IconResItemType.Phyforce
                    PROGRESS_STATE['phyForce'] = int(PROGRESS_STATE.get('phyForce', 120)) + total_gain
                    reward_phyforce += total_gain
                elif ctype == 5:  # IconResItemType.Exp
                    PROGRESS_STATE['exp'] = int(PROGRESS_STATE.get('exp', 0)) + total_gain
                    reward_exp += total_gain
    save_progress(PROGRESS_STATE)
    has_reward = bool(reward_items or reward_gold or reward_stone or reward_phyforce or reward_exp or reward_exp_pool)
    out = fastbuf_auto.encode_class('S2C_UseItem', {
        'result': 0,
        'useItem': {'entry': item_entry, 'num': rem, 'diff': -actual},
        'gold': int(PROGRESS_STATE.get('gold', 100000)),
        'changeCard': [],
        'reward': {
            'gold': reward_gold,
            'exp': reward_exp,
            'stone': reward_stone,
            'phyforce': reward_phyforce,
            'exp_pool': reward_exp_pool,
            'need_add_drop_item': has_reward,
            'items': reward_items,
        },
        'phy': int(PROGRESS_STATE.get('phyForce', 120)),
        'consumeItem': {'entry': -1, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=882, payload=out).pack()


def _load_card_combine_rules() -> Dict[int, Dict[str, int]]:
    init_stars: Dict[int, int] = {}
    c_path = os.path.join(_TSV_DIR, 'card_config.tsv.bytes')
    if os.path.exists(c_path):
        with open(c_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 55 and c[0].isdigit() and c[55].isdigit():
                    init_stars[int(c[0])] = int(c[55])
    rules: Dict[int, Dict[str, int]] = {}
    ex_path = os.path.join(_TSV_DIR, 'card_ex_config.tsv.bytes')
    if os.path.exists(ex_path):
        with open(ex_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 5 and c[1].isdigit() and c[2].isdigit() and c[3].isdigit() and c[4].isdigit():
                    ce = int(c[1])
                    star = int(c[2])
                    if ce not in rules or star == init_stars.get(ce, 1):
                        rules[ce] = {
                            'item_entry': int(c[3]),
                            'need_num': max(1, int(c[4])),
                            'star': star,
                        }
    return rules


CARD_COMBINE_RULES: Dict[int, Dict[str, int]] = _load_card_combine_rules()


def build_s2c_item_machining(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    mtype = r.i32()
    entry = r.i32()
    count = max(1, r.i32())

    new_cards_out: List[Dict[str, Any]] = []
    change_items: List[Dict[str, int]] = []

    if mtype == 0:
        rule = CARD_COMBINE_RULES.get(entry, {})
        shard_entry = rule.get('item_entry', HERO_SHARDS.get(entry, 704))
        need_num = rule.get('need_num', 10) * count
        cur_shards = int(PROGRESS_STATE.get('items', {}).get(str(shard_entry), 0))
        actual = min(cur_shards, need_num) if cur_shards > 0 else 0
        rem = consume_item(shard_entry, actual, save=False)
        change_items.append({'entry': shard_entry, 'num': rem, 'diff': -actual})

        cards_state = PROGRESS_STATE.setdefault('cards', {})
        owned_entries = {
            STARTER_HEROES[int(k)]['entry'] if int(k) in STARTER_HEROES else int(v.get('entry', 0))
            for k, v in cards_state.items()
        }
        now = int(time.time())
        if entry not in owned_entries:
            new_cid = max([int(k) for k in cards_state.keys()] + [1004]) + 1
            star_lv = int(rule.get('star', 1))
            cards_state[str(new_cid)] = {
                'entry': entry,
                'level': 1,
                'curExp': 0,
                'starLv': star_lv,
                'skills': [1, 1, 1, 1],
            }
            cdict = _build_card_dict(new_cid, HERO_POOL.get(entry, STARTER_HEROES[1001]), now)
            new_cards_out.append({'newCard': [cdict], 'newItem': []})
        else:
            # Duplicate synthesis fallback: grant shards as item reward
            new_cards_out.append({'newCard': [], 'newItem': [{'entry': shard_entry, 'num': 7, 'diff': 0}]})
            add_item(shard_entry, 7, save=False)

    save_progress(PROGRESS_STATE)
    out = fastbuf_auto.encode_class('S2C_ItemMachining', {
        'result': 0,
        'gold': int(PROGRESS_STATE.get('gold', 100000)),
        'newCard': new_cards_out,
        'changeItems': change_items,
    })
    return codec.Frame(opcode=898, payload=out).pack()


def _load_card_evolve_rules() -> Dict[tuple, Dict[str, int]]:
    rules: Dict[tuple, Dict[str, int]] = {}
    ex_path = os.path.join(_TSV_DIR, 'card_ex_config.tsv.bytes')
    if os.path.exists(ex_path):
        with open(ex_path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 17 and c[1].isdigit() and c[2].isdigit() and c[3].isdigit() and c[5].lstrip('-').isdigit():
                    ce = int(c[1])
                    star = int(c[2])
                    need_num = int(c[5])
                    need_gold = int(c[17]) if c[17].lstrip('-').isdigit() else 10000
                    if need_num > 0:
                        rules[(ce, star)] = {
                            'item_entry': int(c[3]),
                            'need_num': need_num,
                            'need_gold': max(0, need_gold),
                        }
    return rules


CARD_EVOLVE_RULES: Dict[tuple, Dict[str, int]] = _load_card_evolve_rules()


def build_s2c_req_card_evolve(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    card_id = r.i64()

    cards_state = PROGRESS_STATE.setdefault('cards', {})
    cstate = cards_state.setdefault(str(card_id), {'level': 1, 'curExp': 0})
    spec = _get_card_spec(card_id)
    entry = int(spec['entry'])
    cur_star = int(cstate.get('starLv', 1))
    rule = CARD_EVOLVE_RULES.get((entry, cur_star), {})
    shard_entry = rule.get('item_entry', HERO_SHARDS.get(entry, 704))
    need_num = rule.get('need_num', 20)
    need_gold = rule.get('need_gold', 10000)

    cur_shards = int(PROGRESS_STATE.get('items', {}).get(str(shard_entry), 0))
    actual = min(cur_shards, need_num) if cur_shards > 0 else 0
    rem = consume_item(shard_entry, actual, save=False)
    PROGRESS_STATE['gold'] = max(0, int(PROGRESS_STATE.get('gold', 100000)) - need_gold)
    cstate['starLv'] = min(5, cur_star + 1)
    save_progress(PROGRESS_STATE)

    cdict = _build_card_dict(card_id, spec, int(time.time()))
    out = fastbuf_auto.encode_class('S2C_ReqCardEvolve', {
        'result': 0,
        'cardInfo': cdict,
        'gold': int(PROGRESS_STATE['gold']),
        'changeItems': [{'entry': shard_entry, 'num': rem, 'diff': -actual}],
    })
    return codec.Frame(opcode=32, payload=out).pack()


def _load_pay_products() -> Dict[str, Dict[str, Any]]:
    products: Dict[str, Dict[str, Any]] = {
        # 内置官方兜底表，确保无外部目录时也能按档位正确发钻与统计金额
        'locojoy.immt.d.chs.1': {'price': 6, 'points': 60, 'bonus': 0, 'items': []},
        'locojoy.immt.d.chs.2': {'price': 30, 'points': 300, 'bonus': 15, 'items': []},
        'locojoy.immt.d.chs.3': {'price': 98, 'points': 980, 'bonus': 80, 'items': []},
        'locojoy.immt.d.chs.4': {'price': 198, 'points': 1980, 'bonus': 240, 'items': []},
        'locojoy.immt.d.chs.5': {'price': 328, 'points': 3280, 'bonus': 600, 'items': []},
        'locojoy.immt.d.chs.6': {'price': 648, 'points': 6480, 'bonus': 1620, 'items': []},
    }
    p1 = os.path.join(_TSV_DIR, 'pay_order_config.tsv.bytes')
    if os.path.exists(p1):
        with open(p1, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 6 and c[2].strip():
                    pid = c[2].strip()
                    price = int(c[3]) if c[3].lstrip('-').isdigit() else 0
                    pts = int(c[4]) if c[4].lstrip('-').isdigit() else 0
                    bonus = int(c[5]) if c[5].lstrip('-').isdigit() else 0
                    products[pid] = {'price': max(0, price), 'points': max(0, pts), 'bonus': max(0, bonus), 'items': []}
    p2 = os.path.join(_TSV_DIR, 'pay_order_add_config.tsv.bytes')
    if os.path.exists(p2):
        with open(p2, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 8 and c[2].strip():
                    pid = c[2].strip()
                    price = int(c[3]) if c[3].lstrip('-').isdigit() else 0
                    iid = int(c[7]) if c[7].lstrip('-').isdigit() else -1
                    icnt = int(c[8]) if c[8].lstrip('-').isdigit() else 0
                    entry = products.setdefault(pid, {'price': max(0, price), 'points': max(60, price * 10), 'bonus': 0, 'items': []})
                    if iid >= 0 and icnt > 0:
                        entry['items'].append((iid, icnt))
    p3 = os.path.join(_TSV_DIR, 'offline_pay_order_config.tsv.bytes')
    if os.path.exists(p3):
        with open(p3, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 3 and c[1].strip():
                    pid = c[1].strip()
                    price = int(c[2]) if c[2].lstrip('-').isdigit() else 0
                    pts = int(c[3]) if c[3].lstrip('-').isdigit() else 0
                    products.setdefault(pid, {'price': max(0, price), 'points': max(0, pts), 'bonus': 0, 'items': []})
    for pid, meta in pay_common.load_extra_pay_products(_TSV_DIR).items():
        products.setdefault(pid, meta)
    return products


PAY_PRODUCTS: Dict[str, Dict[str, Any]] = _load_pay_products()
ORDERS_STATE: Dict[str, Dict[str, Any]] = {}


def set_pay_settled_callback(callback) -> None:
    """注册订单结算后的联动回调（通过 pay_common 支持多模块共存）。"""
    pay_common.register_pay_callback(callback)


def build_s2c_req_pay_order_id(payload: bytes) -> bytes:
    return pay_common.handle_req_pay_order_id(payload, ORDERS_STATE)


def _build_vip_level_dict(vip_exp: int, vip_lv: int, change_stone: int = 0) -> Dict[str, Any]:
    """构造 VipLevel FastBuf 字典。"""
    phy_status = get_phyforce_buy_status(PROGRESS_STATE, vip_lv=vip_lv)
    return {
        'change_stone': change_stone,
        'vip_value': vip_exp,
        'level': vip_lv,
        'dup_smash_times': 50,
        'phyforce_buy_times': phy_status['phyforce_buy_times'],
        'max_phy_buy_times': phy_status['max_phy_buy_times'],
        'buy_phy_cost': phy_status['buy_phy_cost'],
        'void_tower': 5,
        'dungeons_1_times': 5,
        'dungeons_2_times': 5,
        'add_skill_point_max': 10,
        'shake_gold_count': 20,
        'buyAttackCount': 10,
        'attackCount': 10,
        'auto_equip_lv_up_count': 10,
        'surplus_reset_count': 5,
        'cur_refresh_count': 10,
        'buyLoLAttackCount': 10,
        'attackLoLCount': 10,
    }


def _settle_order(order_id: str, goods_id: str, buy_count: int = 1, add_points: int = 0) -> int:
    """委托 pay_common.settle_direct_purchase 统一结算直购订单并返回本次发放符石数。"""
    res = pay_common.settle_direct_purchase(
        order_id,
        goods_id,
        buy_count=buy_count,
        add_points=add_points,
        progress_state=PROGRESS_STATE,
        pay_products=PAY_PRODUCTS,
        add_item_fn=add_item,
        save_fn=save_progress,
    )
    return res.added_stone


def build_s2c_req_query_order_id(payload: bytes) -> bytes:
    return pay_common.handle_req_query_order_id(
        payload,
        progress_state=PROGRESS_STATE,
        orders_state=ORDERS_STATE,
        pay_products=PAY_PRODUCTS,
        settle_fn=_settle_order,
        build_vip_level_fn=_build_vip_level_dict,
        get_vip_level_fn=_get_vip_level,
    )


def build_s2c_query_tx_balance(payload: bytes) -> bytes:
    """处理 C2S_QueryTxBalance(1061)：委托 pay_common 统一结算并返回 isChange=1 与原 payToken。"""
    return pay_common.handle_query_tx_balance(
        payload,
        progress_state=PROGRESS_STATE,
        orders_state=ORDERS_STATE,
        pay_products=PAY_PRODUCTS,
        settle_fn=_settle_order,
        build_vip_level_fn=_build_vip_level_dict,
        get_vip_level_fn=_get_vip_level,
    )


def build_s2c_can_pay_flag() -> bytes:
    """处理 C2S_Can_Pay_Flag(1800 -> 1801)。"""
    return pay_common.handle_can_pay_flag()


def build_s2c_get_buy_goods_list() -> bytes:
    """处理 C2S_GetBuyGoodsList(4664 -> 4665)。"""
    return pay_common.handle_get_buy_goods_list(PROGRESS_STATE)


# VIP 特权礼包商品表（来自官方 tencent_activity_gf_config entry=4116 / tencent_store_config / tencent_reward_schema_config）
VIP_GIFT_COMMODITIES: List[Dict[str, Any]] = [
    {'id': 851, 'stone': 50, 'name': 'vip1特权礼包', 'tips': '0|1228|1#0|2969|1#0|2422|1'},
    {'id': 852, 'stone': 100, 'name': 'vip2特权礼包', 'tips': '0|1228|2#0|2969|2#0|2422|1'},
    {'id': 853, 'stone': 300, 'name': 'vip3特权礼包', 'tips': '0|1228|3#0|2977|1#0|2422|1'},
    {'id': 854, 'stone': 500, 'name': 'vip4特权礼包', 'tips': '0|1228|4#0|2977|2#0|2422|1'},
    {'id': 855, 'stone': 1000, 'name': 'vip5特权礼包', 'tips': '0|1228|5#0|2985|3#0|2424|1'},
    {'id': 856, 'stone': 1500, 'name': 'vip6特权礼包', 'tips': '0|1229|1#0|2985|5#0|2424|2'},
    {'id': 857, 'stone': 2000, 'name': 'vip7特权礼包', 'tips': '0|1229|2#0|2997|2#0|2424|2'},
    {'id': 858, 'stone': 2500, 'name': 'vip8特权礼包', 'tips': '0|3170|10#0|2997|3#0|3168|2'},
    {'id': 859, 'stone': 3000, 'name': 'vip9特权礼包', 'tips': '0|3170|15#0|3005|2#0|3168|2'},
    {'id': 860, 'stone': 3500, 'name': 'vip10特权礼包', 'tips': '0|3170|20#0|3005|3#0|3168|2'},
    {'id': 861, 'stone': 4888, 'name': 'vip11特权礼包', 'tips': '3|723|10#0|3065|6#0|1325|30'},
    {'id': 862, 'stone': 5888, 'name': 'vip12特权礼包', 'tips': '3|723|30#0|3073|6#0|1326|1'},
    {'id': 863, 'stone': 6888, 'name': 'vip13特权礼包', 'tips': '3|723|40#0|3081|6#0|2421|50'},
    {'id': 864, 'stone': 7888, 'name': 'vip14特权礼包', 'tips': '3|723|40#0|3089|6#0|2771|100'},
    {'id': 865, 'stone': 8888, 'name': 'vip15特权礼包', 'tips': '3|723|50#0|3097|6#0|2413|300'},
    {'id': 866, 'stone': 9888, 'name': 'vip16特权礼包', 'tips': '3|723|100#0|3105|6#0|3152|1'},
    {'id': 893, 'stone': 16888, 'name': 'svip1特权礼包', 'tips': '0|3113|6#3|723|200#0|4353|1'},
    {'id': 894, 'stone': 28888, 'name': 'svip2特权礼包', 'tips': '0|3121|6#0|4357|20#0|1317|100'},
    {'id': 895, 'stone': 58888, 'name': 'svip3特权礼包', 'tips': '0|3121|10#0|4357|60#0|4354|1'},
    {'id': 896, 'stone': 88888, 'name': 'svip4特权礼包', 'tips': '0|3121|20#0|4357|80#0|4162|1'},
    {'id': 897, 'stone': 128888, 'name': 'svip5特权礼包', 'tips': '0|4175|7#0|4357|80#0|4355|1'},
    {'id': 898, 'stone': 158888, 'name': 'svip6特权礼包', 'tips': '0|3153|1#0|4357|100#0|4325|1'},
    {'id': 899, 'stone': 188888, 'name': 'svip7特权礼包', 'tips': '0|1279|300#0|4357|200#0|4356|1'},
]
_VIP_GIFT_BY_ID: Dict[int, Dict[str, Any]] = {c['id']: c for c in VIP_GIFT_COMMODITIES}


_VIP_EXP_THRESHOLDS = [
    0, 10, 100, 300, 500, 1000, 2000, 3000, 5000, 7000, 10000,
    15000, 20000, 40000, 80000, 150000, 250000, 350000, 500000,
    650000, 800000, 1000000, 1500000,
]


def _get_vip_level(vip_exp: int) -> int:
    """按官方 vip_config.tsv 经验阈值计算 VIP 等级（0..22）。"""
    exp = max(0, int(vip_exp))
    lv = 0
    for idx, req in enumerate(_VIP_EXP_THRESHOLDS):
        if exp >= req:
            lv = idx
        else:
            break
    return lv


PHYFORCE_BUY_AMOUNT = 120


def _load_vip_phy_max_times() -> Dict[int, int]:
    """从 vip_config.tsv.bytes 加载各 VIP 等级每日体力购买上限."""
    default_map = {
        0: 5, 1: 8, 2: 11, 3: 14, 4: 17, 5: 20, 6: 23, 7: 25, 8: 27, 9: 29, 10: 30,
        11: 31, 12: 32, 13: 33, 14: 34, 15: 35, 16: 36, 17: 36, 18: 36, 19: 37,
    }
    path = os.path.join(_TSV_DIR, 'vip_config.tsv.bytes')
    if not os.path.exists(path):
        return default_map
    table: Dict[int, int] = {}
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            c = line.rstrip('\r\n').split('\t')
            if len(c) > 2 and c[0].lstrip('-').isdigit() and c[2].lstrip('-').isdigit():
                table[int(c[0])] = max(0, int(c[2]))
    return table or default_map


def _load_phy_buy_cost_table() -> Dict[int, int]:
    """从 tencent_buyphy_price_config.tsv.bytes (或 buy_cost_config) 加载体力购买符石价格表."""
    default_map = {
        0: 50, 1: 50, 2: 50, 3: 50, 4: 50, 5: 50, 6: 50,
        7: 100, 8: 100, 9: 100, 10: 100,
        11: 150, 12: 150, 13: 150,
        14: 200, 15: 200, 16: 200, 17: 200,
        18: 250, 19: 250, 20: 250,
    }
    path = os.path.join(_TSV_DIR, 'tencent_buyphy_price_config.tsv.bytes')
    if os.path.exists(path):
        table: Dict[int, int] = {}
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 1 and c[0].lstrip('-').isdigit() and c[1].lstrip('-').isdigit():
                    table[int(c[0])] = max(0, int(c[1]))
        if table:
            return table
    path2 = os.path.join(_TSV_DIR, 'buy_cost_config.tsv.bytes')
    if os.path.exists(path2):
        table2: Dict[int, int] = {}
        with open(path2, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 4 and c[0].lstrip('-').isdigit() and c[4].lstrip('-').isdigit():
                    table2[int(c[0])] = max(0, int(c[4]))
        if table2:
            return table2
    return default_map


_VIP_PHY_MAX_TIMES: Dict[int, int] = _load_vip_phy_max_times()
_PHY_BUY_COST_TABLE: Dict[int, int] = _load_phy_buy_cost_table()


def get_max_phy_buy_times(vip_lv: int) -> int:
    if vip_lv in _VIP_PHY_MAX_TIMES:
        return _VIP_PHY_MAX_TIMES[vip_lv]
    if not _VIP_PHY_MAX_TIMES:
        return 5
    max_k = max(_VIP_PHY_MAX_TIMES)
    return _VIP_PHY_MAX_TIMES[max_k] if vip_lv > max_k else _VIP_PHY_MAX_TIMES[min(_VIP_PHY_MAX_TIMES)]


def get_phy_buy_cost(buy_times: int) -> int:
    idx = max(0, int(buy_times))
    if idx in _PHY_BUY_COST_TABLE:
        return _PHY_BUY_COST_TABLE[idx]
    if not _PHY_BUY_COST_TABLE:
        return 50
    return _PHY_BUY_COST_TABLE[max(_PHY_BUY_COST_TABLE)]


def get_phyforce_buy_status(state: Dict[str, Any] = None, vip_lv: int = None) -> Dict[str, int]:
    """获取今日体力购买状态（含跨天自动重置）."""
    st = PROGRESS_STATE if state is None else state
    today = datetime.date.today().isoformat()
    if st.get('phyForceBuyDate') != today:
        st['phyForceBuyDate'] = today
        st['phyForceBuyTimes'] = 0
    buy_times = max(0, int(st.get('phyForceBuyTimes', 0)))
    if vip_lv is None:
        vip_lv = _get_vip_level(int(st.get('vipExp', 0)))
    return {
        'phyforce_buy_times': buy_times,
        'max_phy_buy_times': get_max_phy_buy_times(vip_lv),
        'buy_phy_cost': get_phy_buy_cost(buy_times),
    }


def _build_vip_commodity(cfg: Dict[str, Any], bought_map: Dict[str, int], vip_lv: int) -> Dict[str, Any]:
    """构造单条 TencentStoreCommodity 结构；不到 VIP 等级时 flag=1(NOT_FINISH)。"""
    cid = cfg['id']
    req_vip = int(cfg.get('req_vip', 1))
    bought = int(bought_map.get(str(cid), 0))
    remain = max(0, 1 - bought)
    if remain <= 0:
        flag = 3  # E_UNIREWARD_FLAG_HAVE_DRAW
    elif vip_lv < req_vip:
        flag = 1  # E_UNIREWARD_FLAG_NOT_FINISH
    else:
        flag = 2  # E_UNIREWARD_FLAG_CAN_DRAW
    return {
        'commodityId': cid,
        'flag': flag,
        'costStone': cfg['stone'],
        'costGold': -1,
        'oldStonePrice': -1,
        'purchaseCountOfDay': -1,
        'purchaseCount': remain,
        'serverPurCntOfDay': -1,
        'serverPurCnt': -1,
        'name': cfg['name'],
        'describe': '',
        'tips_describe': cfg['tips'],
        'subTimeEnable': False,
        'start_time': 0,
        'duration': 0,
        'cd_time': 0,
        'offlineexp': 0,
        'stone_price_config': str(cfg['stone']),
    }


for _idx, _cfg in enumerate(VIP_GIFT_COMMODITIES, start=1):
    _cfg['req_vip'] = _idx


def build_s2c_get_activity_data(act_class_type: int) -> bytes:
    """构造 S2C_GetActivityData(1088) 应答；actClassType=4 返回 VIP 特权礼包活动。"""
    datas: List[Dict[str, Any]] = []
    if act_class_type == 4:
        bought_map = PROGRESS_STATE.get('vipGiftBought', {})
        vip_lv = _get_vip_level(int(PROGRESS_STATE.get('vipExp', 0)))
        commodies = [_build_vip_commodity(c, bought_map, vip_lv) for c in VIP_GIFT_COMMODITIES]
        datas.append({
            'activity_type': 4,  # e_tencent_activity_shop_package
            'activity_entry': 4116,
            'activity_unid': 2104221467,
            'start_time': 1600000000,
            'duration': 2000000000,
            'cd_time': 0,
            'activity_name': 'vip礼包',
            'activity_brief': '',
            'show_use_pic': False,
            'background_img': '',
            'detial_img': '',
            'activity_describe': [],
            'sort_priority': 1,
            'is_new': False,
            'dayParameter': 0,
            'parameter': 0,
            'subActRewards': [],
            'commodies': commodies,
            'roulette_cfgs': [],
            'targetRewards': [],
            'fundPrice': 0,
            'fundStatus': 0,
            'show_lucky': False,
            'url': '',
            'chargeidentity': '',
            'chargeremain': 0,
        })
    out = fastbuf_auto.encode_class('S2C_GetActivityData', {
        'result': 0,
        'actClassType': act_class_type,
        'datas': datas,
    })
    return codec.Frame(opcode=1088, payload=out).pack()


def build_s2c_tx_buy_store_item(payload: bytes) -> bytes:
    """处理 C2S_TXBuyStoreItem(1077) 购买 VIP 特权礼包。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    item_entry_id = r.i32()
    count = max(1, r.i32())
    _cost_type = r.i32()

    cfg = _VIP_GIFT_BY_ID.get(item_entry_id)
    bought_map = PROGRESS_STATE.setdefault('vipGiftBought', {})
    rewards: List[Dict[str, Any]] = []
    vip_lv = _get_vip_level(int(PROGRESS_STATE.get('vipExp', 0)))

    if cfg is None:
        return codec.Frame(opcode=1078, payload=fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {'result': 1})).pack()

    # 校验 VIP 等级与限购次数
    if vip_lv < int(cfg.get('req_vip', 1)) or int(bought_map.get(str(item_entry_id), 0)) >= 1:
        return codec.Frame(opcode=1078, payload=fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {'result': 1})).pack()

    cost_stone = int(cfg['stone']) * count
    cur_stone = int(PROGRESS_STATE.get('stone', 10000))
    if cur_stone < cost_stone:
        return codec.Frame(opcode=1078, payload=fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {'result': 1})).pack()

    PROGRESS_STATE['stone'] = cur_stone - cost_stone
    bought_map[str(item_entry_id)] = int(bought_map.get(str(item_entry_id), 0)) + count

    # 解析 tips_describe 中的道具并入库（格式: "affixType|id|num#..."）
    for seg in cfg['tips'].split('#'):
        parts = seg.split('|')
        if len(parts) == 3:
            atype, rid, rcnt = int(parts[0]), int(parts[1]), int(parts[2]) * count
            if atype == 0:  # AffixType_Card / 通用物品或礼包按道具入库
                add_item(rid, rcnt, save=False)
                rewards.append({'type': atype, 'entry': rid, 'count': rcnt})
            elif atype == 3:  # AffixType_Gold
                PROGRESS_STATE['gold'] = int(PROGRESS_STATE.get('gold', 100000)) + rcnt
                rewards.append({'type': atype, 'entry': rid, 'count': rcnt})

    save_progress(PROGRESS_STATE)
    out = fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {
        'result': 0,
        'commodityInfo': _build_vip_commodity(cfg, bought_map, vip_lv),
        'rewards': rewards,
        'final_rewards': {'gold': int(PROGRESS_STATE.get('gold', 100000)), 'stone': int(PROGRESS_STATE.get('stone', 10000))},
    })
    return codec.Frame(opcode=1078, payload=out).pack()


def _load_break_equip_rules() -> Dict[int, Dict[str, Any]]:
    """加载 break_equip_config.tsv.bytes：equip_entry -> 突破后装备、金币与材料消耗。"""
    rules: Dict[int, Dict[str, Any]] = {}
    path = os.path.join(_TSV_DIR, 'break_equip_config.tsv.bytes')
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) >= 10 and c[1].lstrip('-').isdigit() and c[2].lstrip('-').isdigit():
                    eq_entry = int(c[1])
                    next_entry = int(c[2])
                    cost_gold = int(c[3]) if c[3].lstrip('-').isdigit() else 0
                    req_items: List[Tuple[int, int]] = []
                    for idx in (4, 6, 8):
                        iid = int(c[idx]) if c[idx].lstrip('-').isdigit() else -1
                        inum = int(c[idx + 1]) if c[idx + 1].lstrip('-').isdigit() else 0
                        if iid >= 0 and inum > 0:
                            req_items.append((iid, inum))
                    rules[eq_entry] = {
                        'break_equip_entry': next_entry,
                        'cost_gold': max(0, cost_gold),
                        'items': req_items,
                    }
    return rules


def _load_equip_slot_up_rules() -> Dict[Tuple[int, int], Dict[str, int]]:
    """加载 card_equip_slot_config.tsv.bytes：(part, level) -> 升级所需经验、材料与金币。"""
    rules: Dict[Tuple[int, int], Dict[str, int]] = {}
    path = os.path.join(_TSV_DIR, 'card_equip_slot_config.tsv.bytes')
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) >= 18 and c[1].isdigit() and c[2].isdigit():
                    part = int(c[1])
                    lv = int(c[2])
                    rules[(part, lv)] = {
                        'refine_exp': int(c[3]) if c[3].isdigit() else 50,
                        'need_item_entry': int(c[15]) if c[15].lstrip('-').isdigit() else -1,
                        'need_item_num': int(c[16]) if c[16].lstrip('-').isdigit() else 0,
                        'need_gold': int(c[17]) if c[17].lstrip('-').isdigit() else 0,
                    }
    return rules


BREAK_EQUIP_RULES: Dict[int, Dict[str, Any]] = _load_break_equip_rules()
EQUIP_SLOT_UP_RULES: Dict[Tuple[int, int], Dict[str, int]] = _load_equip_slot_up_rules()


def _deduct_gold(cost: int) -> Tuple[bool, int]:
    """扣减金币，不足时保持原余额不变并返回 (False, cur_gold)。"""
    cur_gold = int(PROGRESS_STATE.get('gold', 100000))
    if cost <= 0:
        PROGRESS_STATE['gold'] = cur_gold
        return True, cur_gold
    if cur_gold < cost:
        return False, cur_gold
    new_gold = cur_gold - cost
    PROGRESS_STATE['gold'] = new_gold
    return True, new_gold


def _apply_equip_break(card_id: int, part: int) -> Tuple[int, List[Dict[str, int]], Dict[str, Any]]:
    """执行单件装备突破，扣减金币与材料并持久化，返回 (result, changed_items, card_dict)。"""
    cards_state = PROGRESS_STATE.setdefault('cards', {})
    cstate = cards_state.setdefault(str(card_id), {'level': 1, 'curExp': 0})
    spec = _get_card_spec(card_id)
    equips = _ensure_card_equips(cstate, spec)
    changed_items: List[Dict[str, int]] = []
    result = 0

    if 0 <= part < len(equips):
        eq = equips[part]
        rule = BREAK_EQUIP_RULES.get(int(eq['entry']))
        if rule is not None:
            ok, _ = _deduct_gold(int(rule['cost_gold']))
            if not ok:
                result = 1
            else:
                for iid, need_num in rule['items']:
                    cur_num = int(PROGRESS_STATE.get('items', {}).get(str(iid), 0))
                    actual = min(cur_num, need_num) if cur_num > 0 else 0
                    rem = consume_item(iid, actual, save=False)
                    if actual > 0:
                        changed_items.append({'entry': iid, 'num': rem, 'diff': -actual})
                eq['entry'] = int(rule['break_equip_entry'])
                eq['quality'] = min(10, int(eq.get('quality', 1)) + 1)
                save_progress(PROGRESS_STATE)

    cdict = _build_card_dict(card_id, spec, int(time.time()))
    return result, changed_items, cdict


def build_s2c_equip_break(payload: bytes) -> bytes:
    """处理 C2S_EquipBreak(885)：扣减金币与材料、更新装备品质/ID 并回传最新金币余额。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    card_id = r.i64()
    part = r.i32()
    step = r.i32()

    result, changed_items, cdict = _apply_equip_break(card_id, part)
    out = fastbuf_auto.encode_class('S2C_EquipBreak', {
        'result': result,
        'gold': int(PROGRESS_STATE.get('gold', 100000)),
        'CardInfo': cdict,
        'items': changed_items,
        'step': step,
    })
    return codec.Frame(opcode=886, payload=out).pack()


def build_s2c_equip_break_quick(payload: bytes) -> bytes:
    """处理 C2S_EquipBreakQuick(1653)：一键装备突破并回传最新金币余额。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    card_id = r.i64()
    part = r.i32()

    result, changed_items, cdict = _apply_equip_break(card_id, part)
    out = fastbuf_auto.encode_class('S2C_EquipBreakQuick', {
        'result': result,
        'gold': int(PROGRESS_STATE.get('gold', 100000)),
        'CardInfo': cdict,
        'items': changed_items,
    })
    return codec.Frame(opcode=1654, payload=out).pack()


def _equip_lv_up_cost(cur_lv: int) -> int:
    return max(100, (int(cur_lv) + 1) * 100)


def _upgrade_equip_part(eq: Dict[str, int], max_lv: int, auto_full: bool) -> bool:
    """尝试对单件装备升级（单次或升至上限），返回是否因金币不足中断。"""
    cur_lv = int(eq.get('lv', 1))
    if cur_lv >= max_lv:
        return False
    steps = (max_lv - cur_lv) if auto_full else 1
    for _ in range(steps):
        cost = _equip_lv_up_cost(cur_lv)
        ok, _ = _deduct_gold(cost)
        if not ok:
            return True
        cur_lv += 1
        eq['lv'] = cur_lv
    return False


def build_s2c_equip_lv_up(payload: bytes) -> bytes:
    """处理 C2S_EquipLvUp(887)：单件装备升级/自动升级，扣金币并回传最新金币余额。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    card_id = r.i64()
    part = r.i32()
    b_auto = r.bool()

    cards_state = PROGRESS_STATE.setdefault('cards', {})
    cstate = cards_state.setdefault(str(card_id), {'level': 1, 'curExp': 0})
    spec = _get_card_spec(card_id)
    equips = _ensure_card_equips(cstate, spec)
    max_lv = max(1, int(cstate.get('level', 1)))

    gold_not_enough = False
    if 0 <= part < len(equips):
        gold_not_enough = _upgrade_equip_part(equips[part], max_lv, b_auto)
        save_progress(PROGRESS_STATE)

    cdict = _build_card_dict(card_id, spec, int(time.time()))
    out = fastbuf_auto.encode_class('S2C_EquipLvUp', {
        'result': 0,
        'bAuto': b_auto,
        'bGoldNotEnough': gold_not_enough,
        'gold': int(PROGRESS_STATE.get('gold', 100000)),
        'CardInfo': cdict,
        'auto_equip_lv_up_count': int(PROGRESS_STATE.get('auto_equip_lv_up_count', 10)),
    })
    return codec.Frame(opcode=888, payload=out).pack()


def build_s2c_one_key_equip_lv_up(payload: bytes) -> bytes:
    """处理 C2S_OneKeyEquipLvUp(1059)：一键升级卡牌全部 6 件装备，扣金币并回传最新余额。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    card_id = r.i64()

    cards_state = PROGRESS_STATE.setdefault('cards', {})
    cstate = cards_state.setdefault(str(card_id), {'level': 1, 'curExp': 0})
    spec = _get_card_spec(card_id)
    equips = _ensure_card_equips(cstate, spec)
    max_lv = max(1, int(cstate.get('level', 1)))

    for eq in equips:
        if _upgrade_equip_part(eq, max_lv, auto_full=True):
            break
    save_progress(PROGRESS_STATE)

    cdict = _build_card_dict(card_id, spec, int(time.time()))
    out = fastbuf_auto.encode_class('S2C_OneKeyEquipLvUp', {
        'result': 0,
        'gold': int(PROGRESS_STATE.get('gold', 100000)),
        'CardInfo': cdict,
    })
    return codec.Frame(opcode=1060, payload=out).pack()


def _find_card_id_by_entry(card_entry: int) -> int:
    for cid_str, cstate in PROGRESS_STATE.get('cards', {}).items():
        cid = int(cid_str)
        if int(_get_card_spec(cid)['entry']) == int(card_entry):
            return cid
    return 1001


def build_s2c_equip_slot_up(payload: bytes) -> bytes:
    """处理 C2S_EquipSlotUp(4612)：装备槽位强化，扣金币/材料并回传最新金币余额。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    card_entry = r.i32()
    part = r.i16()
    req_exp = r.i32()
    target_level = r.i16()

    cid = _find_card_id_by_entry(card_entry)
    cards_state = PROGRESS_STATE.setdefault('cards', {})
    cstate = cards_state.setdefault(str(cid), {'level': 1, 'curExp': 0})
    slots = _ensure_card_equip_slots(cstate)
    changed_item = {'entry': -1, 'num': 0, 'diff': 0}
    result = 0

    if 0 <= part < len(slots):
        slot = slots[part]
        cur_lv = int(slot.get('level', 1))
        rule = EQUIP_SLOT_UP_RULES.get((part, cur_lv))
        need_gold = rule['need_gold'] if rule else 40000
        ok, _ = _deduct_gold(need_gold)
        if not ok:
            result = 1
        else:
            if rule and rule['need_item_entry'] >= 0 and rule['need_item_num'] > 0:
                iid = rule['need_item_entry']
                need_num = rule['need_item_num']
                cur_num = int(PROGRESS_STATE.get('items', {}).get(str(iid), 0))
                actual = min(cur_num, need_num) if cur_num > 0 else 0
                rem = consume_item(iid, actual, save=False)
                changed_item = {'entry': iid, 'num': rem, 'diff': -actual}
            slot['level'] = max(cur_lv + 1, int(target_level)) if target_level > cur_lv else cur_lv + 1
            slot['exp'] = max(0, req_exp)
            save_progress(PROGRESS_STATE)

    out = fastbuf_auto.encode_class('S2C_EquipSlotUp', {
        'result': result,
        'crite_param': 1,
        'info': {'cardEntry': card_entry, 'parts': slots},
        'gold': int(PROGRESS_STATE.get('gold', 100000)),
        'item': changed_item,
        'targetLevel': target_level,
    })
    return codec.Frame(opcode=4613, payload=out).pack()
