"""王座之战 (Throne)、无尽之塔 (Endless)、远古海滩 (AncientBeach) 服务端模块。"""
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

DEFAULT_USER_ID = 10001
DEFAULT_GUILD_ID = 1001
DEFAULT_GUILD_NAME = 'MT2开荒团'
DEFAULT_PLAYER_NAME = 'mt2crack1'

# 补全 opcodes.py 未收录但 il2cpp/dump.cs 存在的 S2C opcode
S2C_THRONEBATTLECHOOSETARGETGUARD = 5266

# EndlessTowerBuffType (dump.cs)
ENDLESS_BUFF_HP = 0
ENDLESS_BUFF_ATTACK = 1
ENDLESS_BUFF_DEFEND = 2

# EndlessTowerMonsterClass_e (dump.cs)
ENDLESS_MONSTER_DEFEND = 0
ENDLESS_MONSTER_ATTACK = 1
ENDLESS_MONSTER_ASSIST = 2

# AncientBeachState (dump.cs)
AB_STATE_CLOSE = 0
AB_STATE_APPLY = 1
AB_STATE_FIGHT = 2
AB_STATE_NONE = 3
AB_STATE_MATCH1 = 4
AB_STATE_AFTER_MATCH1 = 5
AB_STATE_MATCH2 = 6
AB_STATE_AFTER_MATCH2 = 7
AB_STATE_MATCH3 = 8
AB_STATE_FINISH = 9


def _to_int(val: Any, default: int = 0) -> int:
    if isinstance(val, int):
        return val
    s = str(val or '').strip()
    if s and (s.isdigit() or (s.startswith('-') and s[1:].isdigit())):
        return int(s)
    return default


def _parse_tsv_rows(filename: str) -> List[Dict[str, str]]:
    path = os.path.join(battle_data._TSV_DIR, filename)
    if not os.path.exists(path):
        return []
    rows: List[Dict[str, str]] = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        header_line = f.readline()
        if not header_line:
            return []
        raw_cols = header_line.rstrip('\r\n').split('\t')
        col_names: List[str] = []
        for idx, col in enumerate(raw_cols):
            part = col.split('|||')[-1].split('|')[-1]
            name = part.split('(')[0].strip() or f'col_{idx}'
            col_names.append(name)
        for line in f:
            line = line.rstrip('\r\n')
            if not line:
                continue
            vals = line.split('\t')
            row = {col_names[i]: (vals[i] if i < len(vals) else '') for i in range(len(col_names))}
            rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 配置表加载
# ---------------------------------------------------------------------------

def _load_throne_bosses() -> Dict[int, Dict[str, Any]]:
    res: Dict[int, Dict[str, Any]] = {}
    for row in _parse_tsv_rows('throne_boss_config.tsv.bytes'):
        entry = _to_int(row.get('entry'), -1)
        if entry >= 0:
            res[entry] = {
                'entry': entry,
                'boss_type': _to_int(row.get('boss_type'), 1),
                'boss_name': row.get('boss_name', f'Boss_{entry}'),
                'battle_entry': _to_int(row.get('battle_entry'), 2684),
            }
    if not res:
        res = {
            0: {'entry': 0, 'boss_type': 1, 'boss_name': '遗迹守卫', 'battle_entry': 2684},
            1: {'entry': 1, 'boss_type': 2, 'boss_name': '遗迹守卫', 'battle_entry': 2684},
            2: {'entry': 2, 'boss_type': 3, 'boss_name': '远古守卫', 'battle_entry': 2684},
            3: {'entry': 3, 'boss_type': 4, 'boss_name': '远古守卫', 'battle_entry': 2684},
            4: {'entry': 4, 'boss_type': 5, 'boss_name': '大地守卫', 'battle_entry': 2684},
            5: {'entry': 5, 'boss_type': 6, 'boss_name': '大地守卫', 'battle_entry': 2684},
            6: {'entry': 6, 'boss_type': 7, 'boss_name': '火刃剑魔', 'battle_entry': 2686},
            7: {'entry': 7, 'boss_type': 7, 'boss_name': '娜迦女王', 'battle_entry': 2687},
            8: {'entry': 8, 'boss_type': 7, 'boss_name': '地狱咆哮', 'battle_entry': 2688},
            9: {'entry': 9, 'boss_type': 7, 'boss_name': '暗影魔王', 'battle_entry': 2689},
        }
    return res


def _load_throne_vars() -> Dict[str, int]:
    rows = _parse_tsv_rows('throne_variable_config.tsv.bytes')
    if rows:
        r = rows[0]
        return {
            'guess1_gold': _to_int(r.get('guess1_gold'), 100000),
            'guess2_gold': _to_int(r.get('guess2_gold'), 500000),
            'guess3_gold': _to_int(r.get('guess3_gold'), 1000000),
        }
    return {'guess1_gold': 100000, 'guess2_gold': 500000, 'guess3_gold': 1000000}


def _load_endless_buffs() -> Dict[int, Tuple[int, int]]:
    res: Dict[int, Tuple[int, int]] = {}
    for row in _parse_tsv_rows('endless_buff_config.tsv.bytes'):
        entry = _to_int(row.get('entry'), -1)
        if entry >= 0:
            res[entry] = (
                _to_int(row.get('percent_range_lower_limit'), 1000),
                _to_int(row.get('percent_range_upper_limit'), 2000),
            )
    if not res:
        res = {0: (1450, 2250), 1: (1250, 1950), 2: (1300, 2000)}
    return res


def _load_endless_monsters() -> Dict[int, List[Dict[str, int]]]:
    res: Dict[int, List[Dict[str, int]]] = {}
    for cls_idx in (0, 1, 2):
        items: List[Dict[str, int]] = []
        for row in _parse_tsv_rows(f'endless_monster_{cls_idx}_config.tsv.bytes'):
            me = _to_int(row.get('monster_entry'), 0)
            if me > 0:
                items.append({
                    'entry': _to_int(row.get('entry'), 0),
                    'monster_entry': me,
                    'grow_hp': _to_int(row.get('grow_hp'), 1500),
                    'grow_attack': _to_int(row.get('grow_attack'), 600),
                    'grow_pdef': _to_int(row.get('grow_physics_defence'), 800),
                    'grow_sdef': _to_int(row.get('grow_spell_defence'), 800),
                })
        res[cls_idx] = items
    if not res.get(0):
        res[0] = [{'entry': 0, 'monster_entry': 7947, 'grow_hp': 1975, 'grow_attack': 578, 'grow_pdef': 1505, 'grow_sdef': 900}]
    if not res.get(1):
        res[1] = [{'entry': 0, 'monster_entry': 7948, 'grow_hp': 1142, 'grow_attack': 1103, 'grow_pdef': 498, 'grow_sdef': 498}]
    if not res.get(2):
        res[2] = [{'entry': 0, 'monster_entry': 7951, 'grow_hp': 1250, 'grow_attack': 981, 'grow_pdef': 566, 'grow_sdef': 566}]
    return res


def _load_endless_stage_rewards() -> List[List[Tuple[int, int]]]:
    res: List[List[Tuple[int, int]]] = []
    for row in _parse_tsv_rows('endless_stage_reward_config.tsv.bytes'):
        ids = [_to_int(x) for x in row.get('item_entry_list', '').split('|') if x.strip()]
        nums = [_to_int(x, 1) for x in row.get('item_num_list', '').split('|') if x.strip()]
        pairs = [(ids[i], nums[i] if i < len(nums) else 1) for i in range(len(ids)) if ids[i] > 0]
        if pairs:
            res.append(pairs)
    if not res:
        res = [[(2768, 2), (2761, 200), (2770, 160)]]
    return res


def _load_ancient_beach_bosses() -> Dict[int, Dict[str, int]]:
    res: Dict[int, Dict[str, int]] = {}
    for row in _parse_tsv_rows('ancient_beach_boss_config.tsv.bytes'):
        entry = _to_int(row.get('entry'), -1)
        if entry >= 0:
            res[entry] = {
                'hp': max(10000, _to_int(row.get('hp'), 38936) * 20),
                'attack': max(200, _to_int(row.get('attack'), 220)),
                'pdef': max(50, _to_int(row.get('physics_defence'), 392)),
                'sdef': max(50, _to_int(row.get('spell_defence'), 392)),
            }
    if not res:
        res = {
            0: {'hp': 778720, 'attack': 220, 'pdef': 392, 'sdef': 392},
            1: {'hp': 778720, 'attack': 220, 'pdef': 392, 'sdef': 392},
            2: {'hp': 746400, 'attack': 244, 'pdef': 380, 'sdef': 380},
        }
    return res


def _load_ancient_beach_rewards() -> Dict[str, List[int]]:
    rows = _parse_tsv_rows('ancient_beach_reward_config.tsv.bytes')
    if rows:
        r = rows[0]
        def _split_ids(k: str) -> List[int]:
            return [_to_int(x) for x in r.get(k, '').split('|') if x.strip().isdigit()]
        return {
            'match1': _split_ids('match1_win_reward') or [2807],
            'match2': _split_ids('match2_win_reward') or [2807],
            'final': _split_ids('final_battle_reward') or [2815],
            'kill_def': _split_ids('kill_defanse_reward') or [2810, 2816],
        }
    return {'match1': [2807], 'match2': [2807], 'final': [2815], 'kill_def': [2810, 2816]}


THRONE_BOSSES = _load_throne_bosses()
THRONE_VARS = _load_throne_vars()
ENDLESS_BUFF_RANGES = _load_endless_buffs()
ENDLESS_MONSTERS = _load_endless_monsters()
ENDLESS_STAGE_REWARDS = _load_endless_stage_rewards()
AB_BOSSES = _load_ancient_beach_bosses()
AB_REWARDS = _load_ancient_beach_rewards()


# ---------------------------------------------------------------------------
# 通用编解码与战斗构造工具
# ---------------------------------------------------------------------------

def _rem(r: codec.FastBufReader) -> int:
    return len(r.data) - r.pos


def _read_session(payload: bytes) -> Tuple[codec.FastBufReader, int]:
    r = codec.FastBufReader(payload)
    uid = DEFAULT_USER_ID
    if len(payload) >= 16:
        raw_uid = r.i64()
        r.i32()
        r.i32()
        if raw_uid > 0:
            uid = raw_uid
    return r, uid


def _safe_read_battle_back(r: codec.FastBufReader) -> Dict[str, Any]:
    """安全解码 BattleBack (bool result, ulong damage_amount, int deaths, int time, ...)。"""
    res = True
    dmg = 0
    deaths = 0
    dur = 10
    if _rem(r) >= 1:
        res = r.bool()
    if _rem(r) >= 8:
        dmg = int.from_bytes(r._take(8), 'little', signed=False)
    if _rem(r) >= 4:
        deaths = r.i32()
    if _rem(r) >= 4:
        dur = r.i32()
    return {'result': res, 'damage_amount': dmg, 'deaths': deaths, 'time': dur}


def _default_card_ids() -> List[int]:
    cards = battle_data.PROGRESS_STATE.get('cards', {})
    cids = [int(k) for k in cards.keys() if str(k).isdigit()]
    cids.sort()
    return cids[:5] if cids else [1001, 1002, 1003, 1004]


def _resolve_card_id(val: int) -> int:
    cards = battle_data.PROGRESS_STATE.get('cards', {})
    if str(val) in cards:
        return val
    cid = battle_data._find_card_id_by_entry(val)
    if cid > 0 and str(cid) in cards:
        return cid
    for k in cards:
        if str(k).isdigit():
            return int(k)
    return 1001


def _build_card_brief_by_id(cid: int) -> Dict[str, Any]:
    spec = battle_data._get_card_spec(cid)
    cs = battle_data.PROGRESS_STATE.get('cards', {}).get(str(cid), {})
    return {
        'entry': int(spec['entry']),
        'level': int(cs.get('level', 1)),
        'quality': int(cs.get('quality', 1)),
        'starLv': int(cs.get('starLv', 1)),
        'arousalStarLv': int(cs.get('arousalStarLv', 0)),
        'reserve': 0,
    }


def _build_updated_cards(cids: List[int]) -> List[Dict[str, Any]]:
    now = int(time.time())
    out: List[Dict[str, Any]] = []
    for cid in cids:
        spec = battle_data._get_card_spec(cid)
        out.append(battle_data._build_card_dict(cid, spec, now))
    return out


def _pack_s2c(opcode: int, cls_name: str, data: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(cls_name, data)
    return codec.Frame(opcode=opcode, payload=payload).pack()


def _player_info() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    return {
        'name': str(st.get('name', DEFAULT_PLAYER_NAME)),
        'level': int(st.get('level', 1)),
        'head': int(st.get('headEntry', 1)),
        'head_frame': int(st.get('headFrameEntry', 0)),
        'guild_id': int(st.get('guildId', DEFAULT_GUILD_ID)),
        'guild_name': str(st.get('guildName', DEFAULT_GUILD_NAME)),
    }


# ---------------------------------------------------------------------------
# 1. 王座之战 (Throne)
# ---------------------------------------------------------------------------

def _get_throne_state() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE.setdefault('throne', {})
    guard_entries = sorted(e for e, v in THRONE_BOSSES.items() if v['boss_type'] < 7) or [0, 1, 2, 3, 4, 5]
    throne_entries = sorted(e for e, v in THRONE_BOSSES.items() if v['boss_type'] == 7)[:4] or [6, 7, 8, 9]
    st.setdefault('phase', 2)
    st.setdefault('chosen_guard_boss', guard_entries[0])
    st.setdefault('guard_entries', guard_entries)
    st.setdefault('throne_entries', throne_entries)
    st.setdefault('guard_formations', {})
    st.setdefault('throne_formations', {})
    st.setdefault('guard_hurt', {})
    st.setdefault('throne_hurt', {})
    st.setdefault('throne_left_times', {str(e): 3 for e in throne_entries})
    st.setdefault('guesses', [])
    st.setdefault('last_combat', {'battle_type': 0, 'boss_entry': guard_entries[0], 'formation_index': 0})
    return st


def _decode_throne_formation(r: codec.FastBufReader) -> Dict[str, Any]:
    if _rem(r) < 14:
        return {
            'throne_entry': 0, 'boss_entry': 0, 'type': 0,
            'index': 0, 'pet_entry': -1, 'card_entry': _default_card_ids(),
            'create_time': int(time.time()),
        }
    throne_entry = r.i16()
    boss_entry = r.i16()
    ftype = r.i16()
    index = r.i16()
    pet_entry = r.i32()
    cnt = r.i16()
    cards = [r.i32() for _ in range(max(0, min(cnt, 20))) if _rem(r) >= 4]
    create_time = r.u32() if _rem(r) >= 4 else int(time.time())
    return {
        'throne_entry': throne_entry,
        'boss_entry': boss_entry,
        'type': ftype,
        'index': index,
        'pet_entry': pet_entry,
        'card_entry': cards or _default_card_ids(),
        'create_time': create_time,
    }


def _decode_throne_combat_end(r: codec.FastBufReader) -> Dict[str, Any]:
    form_idx = r.i16() if _rem(r) >= 2 else 0
    boss_entry = r.i16() if _rem(r) >= 2 else 0
    bb = _safe_read_battle_back(r)
    return {'formation_index': form_idx, 'boss_entry': boss_entry, 'battle_back': bb}


def _throne_guild_info(boss_entry: int, hurt: int, ranking: int = 1) -> Dict[str, Any]:
    p = _player_info()
    return {
        'ranking': ranking,
        'boss_entry': boss_entry,
        'server_id': 1,
        'guild_id': p['guild_id'],
        'guild_head_entry': 1,
        'guild_name': p['guild_name'],
        'guild_mem_count': 15,
        'hurt': max(0, int(hurt)),
    }


def _throne_member_info(uid: int, hurt: int, ranking: int = 1) -> Dict[str, Any]:
    p = _player_info()
    return {
        'ranking': ranking,
        'user_id': uid,
        'player_name': p['name'],
        'player_level': p['level'],
        'player_head_entry': p['head'],
        'player_frame_entry': p['head_frame'],
        'hurt': max(0, int(hurt)),
    }


def _throne_build_target_formations(formations_map: Dict[str, List[Dict[str, Any]]], boss_entry: int) -> List[Dict[str, Any]]:
    items = formations_map.get(str(boss_entry), [])
    out: List[Dict[str, Any]] = []
    for f in items:
        cids = [_resolve_card_id(int(x)) for x in f.get('card_entry', [])] or _default_card_ids()
        out.append({
            'boss_entry': int(f.get('boss_entry', boss_entry)),
            'index': int(f.get('index', 0)),
            'cardInfos': [_build_card_brief_by_id(cid) for cid in cids],
            'petInfo': {'petEntry': int(f.get('pet_entry', -1)), 'petLevel': 1, 'petStar': 1},
            'hurt': int(f.get('hurt', 0)),
            'create_time': int(f.get('create_time', int(time.time()))),
        })
    return out


def _throne_save_formation(st: Dict[str, Any], key: str, form: Dict[str, Any]) -> None:
    b_key = str(form['boss_entry'])
    fmap = st[key].setdefault(b_key, [])
    idx = int(form.get('index', 0))
    entry = {
        'boss_entry': int(form['boss_entry']),
        'index': idx,
        'pet_entry': int(form.get('pet_entry', -1)),
        'card_entry': list(form.get('card_entry', [])),
        'hurt': 0,
        'create_time': int(form.get('create_time', int(time.time()))),
    }
    for i, old in enumerate(fmap):
        if int(old.get('index', -1)) == idx:
            entry['hurt'] = int(old.get('hurt', 0))
            fmap[i] = entry
            break
    else:
        fmap.append(entry)


def _throne_build_combat_crew(boss_entry: int, card_entries: List[int]) -> Dict[str, Any]:
    cids = [_resolve_card_id(int(x)) for x in card_entries] if card_entries else _default_card_ids()
    attackers = [battle_data._make_hero_actor(cid) for cid in cids]
    boss_cfg = THRONE_BOSSES.get(boss_entry, {'entry': boss_entry, 'boss_type': 1})
    is_king = boss_cfg.get('boss_type', 1) == 7
    hp = 120000 if is_king else 60000
    atk = 350 if is_king else 220
    mon = battle_data._make_monster_actor(
        entry=7947 + (boss_entry % 5),
        hp=hp,
        attack=atk,
        normal_skills=[162],
        default_skill=162,
        active_skill=-1,
        physics_def=120,
        spell_def=120,
        level=60,
    )
    return {
        'seed': int(time.time()) & 0x7FFFFFFF,
        'attacker': {'actor': attackers},
        'defenderList': [{'actor': [mon]}],
    }


def _handle_throne(opcode: int, payload: bytes) -> Optional[bytes]:
    r, uid = _read_session(payload)
    st = _get_throne_state()

    if opcode == 5255:  # C2S_THRONEBATTLEINFO
        chosen = int(st['chosen_guard_boss'])
        guard_infos = [
            {'boss_entry': e, 'guild_num': 1 if e == chosen else 0, 'is_choose_this_guard': (e == chosen)}
            for e in st['guard_entries']
        ]
        guard_top = [_throne_guild_info(e, st['guard_hurt'].get(str(e), 0), 1) for e in st['guard_entries'][:3]]
        t0 = st['throne_entries'][0]
        throne_top = _throne_guild_info(t0, st['throne_hurt'].get(str(t0), 0), 1)
        return _pack_s2c(5256, 'S2C_ThroneBattleInfo', {
            'result': 0,
            'phase': int(st['phase']),
            'guard_guild_sign_up_info': guard_infos,
            'guard_guild_top_info': guard_top,
            'throne_guild_top_info': throne_top,
            'throne_boss_entry': list(st['throne_entries']),
        })

    if opcode == 5257:  # C2S_THRONEBATTLEGUARDINFO
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['chosen_guard_boss'])
        chosen = int(st['chosen_guard_boss'])
        hurt = int(st['guard_hurt'].get(str(boss_entry), 0))
        return _pack_s2c(5264, 'S2C_ThroneBattleGuardInfo', {
            'result': 0,
            'boss_entry': boss_entry,
            'is_can_challenge': True,
            'is_guild_office': True,
            'is_choose_this_guard': (boss_entry == chosen),
            'is_choose_guard': (chosen >= 0),
            'guild_info': [_throne_guild_info(boss_entry, hurt, 1)],
        })

    if opcode == 5265:  # C2S_THRONEBATTLECHOOSETARGETGUARD
        boss_entry = r.i16() if _rem(r) >= 2 else 0
        st['chosen_guard_boss'] = boss_entry
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        guard_infos = [
            {'boss_entry': e, 'guild_num': 1 if e == boss_entry else 0, 'is_choose_this_guard': (e == boss_entry)}
            for e in st['guard_entries']
        ]
        return _pack_s2c(S2C_THRONEBATTLECHOOSETARGETGUARD, 'S2C_ThroneBattleChooseTargetGuard', {
            'result': 0,
            'boss_entry': boss_entry,
            'guard_guild_sign_up_info': guard_infos,
        })

    if opcode == 5267:  # C2S_THRONEBATTLESETGUARDFORMATION
        form = _decode_throne_formation(r)
        _throne_save_formation(st, 'guard_formations', form)
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(5268, 'S2C_ThroneBattleSetGuardFormation', {'result': 0})

    if opcode == 5269:  # C2S_THRONEBATTLEGETGUARDFORMATION
        target_uid = r.i64() if _rem(r) >= 8 else uid
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['chosen_guard_boss'])
        return _pack_s2c(5270, 'S2C_ThroneBattleGetGuardFormation', {
            'result': 0,
            'target_user_id': target_uid,
            'throne_battle_target_formation': _throne_build_target_formations(st['guard_formations'], boss_entry),
        })

    if opcode == 5271:  # C2S_THRONEBATTLEGUARDCOMBATBEGIN
        form = _decode_throne_formation(r)
        _throne_save_formation(st, 'guard_formations', form)
        st['last_combat'] = {
            'battle_type': 0,
            'boss_entry': int(form['boss_entry']),
            'formation_index': int(form['index']),
            'card_entry': list(form['card_entry']),
        }
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(5272, 'S2C_ThroneBattleGuardCombatBegin', {
            'result': 0,
            'combat_data': _throne_build_combat_crew(form['boss_entry'], form['card_entry']),
        })

    if opcode == 5273:  # C2S_THRONEBATTLEGUARDCOMBATEND
        is_practice = r.bool() if _rem(r) >= 1 else False
        ce = _decode_throne_combat_end(r)
        boss_entry = int(ce['boss_entry'])
        hurt = max(1000, int(ce['battle_back']['damage_amount']))
        if not is_practice:
            st['guard_hurt'][str(boss_entry)] = int(st['guard_hurt'].get(str(boss_entry), 0)) + hurt
            for f in st['guard_formations'].get(str(boss_entry), []):
                if int(f.get('index', 0)) == int(ce['formation_index']):
                    f['hurt'] = int(f.get('hurt', 0)) + hurt
            battle_data.save_progress(battle_data.PROGRESS_STATE)
        total_hurt = int(st['guard_hurt'].get(str(boss_entry), hurt))
        cids = [_resolve_card_id(int(x)) for x in st['last_combat'].get('card_entry', [])] or _default_card_ids()
        return _pack_s2c(5376, 'S2C_ThroneBattleGuardCombatEnd', {
            'result': 0,
            'boss_entry': boss_entry,
            'hurt': hurt,
            'total_hurt': total_hurt,
            'my_guild_member_ranking': 1,
            'cards': _build_updated_cards(cids),
            'guard_guild_top_info': [_throne_guild_info(boss_entry, total_hurt, 1)],
        })

    if opcode == 5377:  # C2S_THRONEBATTLETHRONEINFO
        left_info = [
            {'boss_entry': e, 'left_times': int(st['throne_left_times'].get(str(e), 3))}
            for e in st['throne_entries']
        ]
        return _pack_s2c(5378, 'S2C_ThroneBattleThroneInfo', {
            'result': 0,
            'is_can_challenge': True,
            'is_guild_office': True,
            'is_can_guess': True,
            'left_time_info': left_info,
        })

    if opcode == 5379:  # C2S_THRONEBATTLESETTHRONEFORMATION
        form = _decode_throne_formation(r)
        _throne_save_formation(st, 'throne_formations', form)
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(5380, 'S2C_ThroneBattleSetThroneFormation', {'result': 0})

    if opcode == 5381:  # C2S_THRONEBATTLEGETTHRONEFORMATION
        target_uid = r.i64() if _rem(r) >= 8 else uid
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['throne_entries'][0])
        return _pack_s2c(5382, 'S2C_ThroneBattleGetThroneFormation', {
            'result': 0,
            'target_user_id': target_uid,
            'throne_battle_target_formation': _throne_build_target_formations(st['throne_formations'], boss_entry),
        })

    if opcode == 5383:  # C2S_THRONEBATTLETHRONECOMBATBEGIN
        form = _decode_throne_formation(r)
        _throne_save_formation(st, 'throne_formations', form)
        st['last_combat'] = {
            'battle_type': 1,
            'boss_entry': int(form['boss_entry']),
            'formation_index': int(form['index']),
            'card_entry': list(form['card_entry']),
        }
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(5384, 'S2C_ThroneBattleThroneCombatBegin', {
            'result': 0,
            'combat_data': _throne_build_combat_crew(form['boss_entry'], form['card_entry']),
        })

    if opcode == 5385:  # C2S_THRONEBATTLETHRONECOMBATEND
        is_practice = r.bool() if _rem(r) >= 1 else False
        ce = _decode_throne_combat_end(r)
        boss_entry = int(ce['boss_entry'])
        hurt = max(1500, int(ce['battle_back']['damage_amount']))
        if not is_practice:
            st['throne_hurt'][str(boss_entry)] = int(st['throne_hurt'].get(str(boss_entry), 0)) + hurt
            cur_left = int(st['throne_left_times'].get(str(boss_entry), 3))
            st['throne_left_times'][str(boss_entry)] = max(0, cur_left - 1)
            for f in st['throne_formations'].get(str(boss_entry), []):
                if int(f.get('index', 0)) == int(ce['formation_index']):
                    f['hurt'] = int(f.get('hurt', 0)) + hurt
            battle_data.save_progress(battle_data.PROGRESS_STATE)
        total_hurt = int(st['throne_hurt'].get(str(boss_entry), hurt))
        cids = [_resolve_card_id(int(x)) for x in st['last_combat'].get('card_entry', [])] or _default_card_ids()
        return _pack_s2c(5392, 'S2C_ThroneBattleThroneCombatEnd', {
            'result': 0,
            'boss_entry': boss_entry,
            'hurt': hurt,
            'total_hurt': total_hurt,
            'my_guild_member_ranking': 1,
            'cards': _build_updated_cards(cids),
            'throne_guild_top_info': _throne_guild_info(boss_entry, total_hurt, 1),
        })

    if opcode == 5393:  # C2S_THRONEBATTLEGUARDGUILDRANKING
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['chosen_guard_boss'])
        hurt = int(st['guard_hurt'].get(str(boss_entry), 0))
        return _pack_s2c(5394, 'S2C_ThroneBattleGuardGuildRanking', {
            'result': 0,
            'guild_ranking': [_throne_guild_info(boss_entry, hurt, 1)],
            'boss_entry': boss_entry,
        })

    if opcode == 5395:  # C2S_THRONEBATTLEGUARDGUILDMEMBERRANKING
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['chosen_guard_boss'])
        hurt = int(st['guard_hurt'].get(str(boss_entry), 0))
        return _pack_s2c(5396, 'S2C_ThroneBattleGuardGuildMemberRanking', {
            'result': 0,
            'guild_member_ranking': [_throne_member_info(uid, hurt, 1)],
            'boss_entry': boss_entry,
        })

    if opcode == 5397:  # C2S_THRONEBATTLETHRONEGUILDRANKING
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['throne_entries'][0])
        hurt = int(st['throne_hurt'].get(str(boss_entry), 0))
        my_rank = _throne_guild_info(boss_entry, hurt, 1)
        return _pack_s2c(5398, 'S2C_ThroneBattleThroneGuildRanking', {
            'result': 0,
            'guild_ranking': [my_rank],
            'my_guild_ranking': my_rank,
            'boss_entry': boss_entry,
        })

    if opcode == 5399:  # C2S_THRONEBATTLETHRONEGUILDMEMBERRANKING
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['throne_entries'][0])
        hurt = int(st['throne_hurt'].get(str(boss_entry), 0))
        return _pack_s2c(5400, 'S2C_ThroneBattleThroneGuildMemberRanking', {
            'result': 0,
            'guild_member_ranking': [_throne_member_info(uid, hurt, 1)],
            'boss_entry': boss_entry,
        })

    if opcode == 5401:  # C2S_THRONEBATTLEGUESSOPTION
        return _pack_s2c(5408, 'S2C_ThroneBattleGuessOption', {
            'result': 0,
            'guess_info': list(st['guesses']),
        })

    if opcode == 5409:  # C2S_THRONEBATTLEGUESS
        boss_entry = r.i16() if _rem(r) >= 2 else int(st['throne_entries'][0])
        guild_id = r.i64() if _rem(r) >= 8 else DEFAULT_GUILD_ID
        tap_pos = r.i16() if _rem(r) >= 2 else 1
        cost_map = {1: THRONE_VARS['guess1_gold'], 2: THRONE_VARS['guess2_gold'], 3: THRONE_VARS['guess3_gold']}
        cost = cost_map.get(tap_pos, THRONE_VARS['guess1_gold'])
        cur_gold = int(battle_data.PROGRESS_STATE.get('gold', 100000))
        if cur_gold >= cost:
            battle_data.PROGRESS_STATE['gold'] = cur_gold - cost
        st['guesses'].append({
            'throne_entry': 0,
            'guild_id': guild_id,
            'boss_entry': boss_entry,
            'tap_position': tap_pos,
            'status': 0,
            'create_time': int(time.time()),
        })
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(5410, 'S2C_ThroneBattleGuess', {
            'result': 0,
            'guess_info': list(st['guesses']),
            'gold': int(battle_data.PROGRESS_STATE.get('gold', 0)),
        })

    if opcode == 5411:  # C2S_THRONEBATTLEHALLOFAME
        p = _player_info()
        return _pack_s2c(5412, 'S2C_ThroneBattleHallOfFame', {
            'result': 0,
            'hall_of_fame': [{
                'throne_entry': 0,
                'server_id': 1,
                'guild_name': p['guild_name'],
                'guild_head_entry': 1,
                'month': int(time.strftime('%m')),
            }],
        })

    if opcode == 5413:  # C2S_THRONEBATTLEPRACTICECOMBATBEGIN
        form = _decode_throne_formation(r)
        st['last_combat'] = {
            'battle_type': 2,
            'boss_entry': int(form['boss_entry']),
            'formation_index': int(form['index']),
            'card_entry': list(form['card_entry']),
        }
        return _pack_s2c(5414, 'S2C_ThroneBattlePracticeCombatBegin', {
            'result': 0,
            'combat_data': _throne_build_combat_crew(form['boss_entry'], form['card_entry']),
        })

    if opcode == 5415:  # C2S_THRONEBATTLEPRACTICECOMBATEND
        ce = _decode_throne_combat_end(r)
        hurt = max(1000, int(ce['battle_back']['damage_amount']))
        cids = [_resolve_card_id(int(x)) for x in st['last_combat'].get('card_entry', [])] or _default_card_ids()
        return _pack_s2c(5416, 'S2C_ThroneBattlePracticeCombatEnd', {
            'result': 0,
            'boss_entry': int(ce['boss_entry']),
            'hurt': hurt,
            'cards': _build_updated_cards(cids),
        })

    return None


# ---------------------------------------------------------------------------
# 2. 无尽之塔 (Endless)
# ---------------------------------------------------------------------------

def _gen_endless_monsters(floor: int) -> List[Dict[str, int]]:
    out: List[Dict[str, int]] = []
    for cls_idx in (ENDLESS_MONSTER_DEFEND, ENDLESS_MONSTER_ATTACK, ENDLESS_MONSTER_ASSIST):
        pool = ENDLESS_MONSTERS[cls_idx]
        idx = (max(1, floor) - 1) % len(pool)
        out.append({'type': cls_idx, 'entry': pool[idx]['entry']})
    return out


def _get_endless_state() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE.setdefault('endless', {})
    st.setdefault('isStarted', False)
    st.setdefault('floor', 1)
    st.setdefault('remainTimes', 3)
    st.setdefault('historyTopFloor', 1)
    st.setdefault('historyTopRank', 1)
    st.setdefault('dailyRank', 1)
    st.setdefault('rewardFloor', 0)
    st.setdefault('smashIndex', 0)
    st.setdefault('buffList', [
        {'type': ENDLESS_BUFF_HP, 'value': 0},
        {'type': ENDLESS_BUFF_ATTACK, 'value': 0},
        {'type': ENDLESS_BUFF_DEFEND, 'value': 0},
    ])
    st.setdefault('newBuffList', [])
    st.setdefault('usedCardList', [])
    if not st.get('monsterList'):
        st['monsterList'] = _gen_endless_monsters(int(st['floor']))
    return st


def _build_endless_info_dict(st: Dict[str, Any]) -> Dict[str, Any]:
    floor = max(1, int(st.get('floor', 1)))
    return {
        'isStarted': bool(st.get('isStarted', False)),
        'floor': floor,
        'remainTimes': int(st.get('remainTimes', 3)),
        'historyTopFloor': max(floor, int(st.get('historyTopFloor', 1))),
        'historyTopRank': int(st.get('historyTopRank', 1)),
        'buffList': list(st.get('buffList', [])),
        'newBuffList': list(st.get('newBuffList', [])),
        'dailyRank': int(st.get('dailyRank', 1)),
        'rewardFloor': int(st.get('rewardFloor', 0)),
        'usedCardList': list(st.get('usedCardList', [])),
        'monsterList': list(st.get('monsterList', [])),
        'monsterBonusPct': (floor - 1) * 5,
    }


def _handle_endless(opcode: int, payload: bytes) -> Optional[bytes]:
    r, _uid = _read_session(payload)
    st = _get_endless_state()

    if opcode == 4640:  # C2S_GETENDLESSINFO
        return _pack_s2c(4641, 'S2C_GetEndlessInfo', {
            'result': 0,
            'info': _build_endless_info_dict(st),
        })

    if opcode == 4642:  # C2S_ENDLESSCOMBATSTART
        cnt = r.i16() if _rem(r) >= 2 else 0
        cids = [r.i64() for _ in range(max(0, min(cnt, 20))) if _rem(r) >= 8]
        cids = [_resolve_card_id(c) for c in cids] if cids else _default_card_ids()
        st['isStarted'] = True
        st['last_cards'] = cids

        buff_map = {int(b['type']): int(b['value']) for b in st['buffList']}
        attackers = []
        used_cards = []
        for cid in cids:
            actor = battle_data._make_hero_actor(cid)
            actor['maxHp'] = int(actor['maxHp'] * (10000 + buff_map.get(ENDLESS_BUFF_HP, 0)) / 10000)
            actor['curHp'] = actor['maxHp']
            actor['attack'] = int(actor['attack'] * (10000 + buff_map.get(ENDLESS_BUFF_ATTACK, 0)) / 10000)
            actor['physicsDefence'] = int(actor['physicsDefence'] * (10000 + buff_map.get(ENDLESS_BUFF_DEFEND, 0)) / 10000)
            actor['spellDefence'] = int(actor['spellDefence'] * (10000 + buff_map.get(ENDLESS_BUFF_DEFEND, 0)) / 10000)
            attackers.append(actor)
            used_cards.append({'cardId': cid, 'hp': actor['curHp'], 'maxHp': actor['maxHp']})
        st['usedCardList'] = used_cards

        floor = max(1, int(st.get('floor', 1)))
        defenders = []
        for m in st['monsterList']:
            pool = ENDLESS_MONSTERS.get(int(m['type']), ENDLESS_MONSTERS[0])
            spec = next((x for x in pool if x['entry'] == int(m['entry'])), pool[0])
            hp = max(300, spec['grow_hp'] * floor // 2)
            atk = max(30, spec['grow_attack'] * floor // 10)
            pdef = max(10, spec['grow_pdef'] * floor // 15)
            sdef = max(10, spec['grow_sdef'] * floor // 15)
            defenders.append(battle_data._make_monster_actor(
                entry=spec['monster_entry'], hp=hp, attack=atk,
                physics_def=pdef, spell_def=sdef, level=min(99, floor),
            ))

        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4643, 'S2C_EndlessCombatStart', {
            'result': 0,
            'combat_data': {
                'seed': int(time.time()) & 0x7FFFFFFF,
                'attacker': {'actor': attackers},
                'defenderList': [{'actor': defenders}],
            },
        })

    if opcode == 4644:  # C2S_ENDLESSCOMBATEND
        bb = _safe_read_battle_back(r)
        is_win = bool(bb['result'])
        floor = max(1, int(st.get('floor', 1)))
        add_gold = 500 * floor if is_win else 0
        add_stone = 10 + floor * 2 if is_win else 0
        add_exp = 50 if is_win else 0
        add_exp_pool = 100 * floor if is_win else 0

        if is_win:
            st['floor'] = floor + 1
            if floor > int(st.get('historyTopFloor', 1)):
                st['historyTopFloor'] = floor
            st['rewardFloor'] = floor
            st['monsterList'] = _gen_endless_monsters(st['floor'])
            battle_data.PROGRESS_STATE['gold'] = int(battle_data.PROGRESS_STATE.get('gold', 100000)) + add_gold
            battle_data.PROGRESS_STATE['stone'] = int(battle_data.PROGRESS_STATE.get('stone', 10000)) + add_stone
            battle_data.PROGRESS_STATE['exp'] = int(battle_data.PROGRESS_STATE.get('exp', 0)) + add_exp
        else:
            st['remainTimes'] = max(0, int(st.get('remainTimes', 3)) - 1)
            st['isStarted'] = False

        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4645, 'S2C_EndlessCombatEnd', {
            'result': 0,
            'isWin': is_win,
            'info': _build_endless_info_dict(st),
            'reward': {'gold': add_gold, 'stone': add_stone, 'exp': add_exp, 'exp_pool': add_exp_pool},
            'level': int(battle_data.PROGRESS_STATE.get('level', 1)),
            'gold': int(battle_data.PROGRESS_STATE.get('gold', 100000)),
            'stone': int(battle_data.PROGRESS_STATE.get('stone', 10000)),
            'exp': int(battle_data.PROGRESS_STATE.get('exp', 0)),
            'exp_pool': add_exp_pool,
        })

    if opcode == 4648:  # C2S_ENDLESSREWARDPICK
        floor = max(1, int(st.get('floor', 1)))
        idx = (floor - 1) % len(ENDLESS_STAGE_REWARDS)
        pairs = ENDLESS_STAGE_REWARDS[idx]
        item_list = []
        for entry, num in pairs:
            battle_data.add_item(entry, num, save=False)
            item_list.append({'entry': entry, 'num': num, 'diff': num})
        st['rewardFloor'] = 0
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4649, 'S2C_EndlessRewardPick', {
            'result': 0,
            'itemList': item_list,
        })

    if opcode == 4656:  # C2S_ENDLESSBUFFLEVELUP
        btype = r.i32() if _rem(r) >= 4 else ENDLESS_BUFF_HP
        lo, hi = ENDLESS_BUFF_RANGES.get(btype, (1000, 2000))
        delta = (lo + hi) // 2
        cur_buff = None
        for b in st['buffList']:
            if int(b['type']) == btype:
                b['value'] = int(b['value']) + delta
                cur_buff = dict(b)
                break
        if cur_buff is None:
            cur_buff = {'type': btype, 'value': delta}
            st['buffList'].append(cur_buff)
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4657, 'S2C_EndlessBuffLevelUp', {
            'result': 0,
            'curBuff': cur_buff,
            'buffList': list(st['buffList']),
        })

    if opcode == 4674:  # C2S_ENDLESSSMASH
        top = max(1, int(st.get('historyTopFloor', 1)))
        cur_idx = int(st.get('smashIndex', 0)) + 1
        if cur_idx > top:
            cur_idx = top
        st['smashIndex'] = cur_idx
        add_gold = 400 * cur_idx
        add_stone = 15
        battle_data.PROGRESS_STATE['gold'] = int(battle_data.PROGRESS_STATE.get('gold', 100000)) + add_gold
        battle_data.PROGRESS_STATE['stone'] = int(battle_data.PROGRESS_STATE.get('stone', 10000)) + add_stone
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4675, 'S2C_EndlessSmash', {
            'result': 0,
            'reward': {'gold': add_gold, 'stone': add_stone},
            'curIndex': cur_idx,
        })

    return None


# ---------------------------------------------------------------------------
# 3. 远古海滩 (AncientBeach)
# ---------------------------------------------------------------------------

def _get_ab_state() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE.setdefault('ancient_beach', {})
    b0 = AB_BOSSES[0]['hp']
    b1 = AB_BOSSES[1]['hp']
    b2 = AB_BOSSES[2]['hp']
    st.setdefault('state', AB_STATE_APPLY)
    st.setdefault('entry', 0)
    st.setdefault('hasApply', False)
    st.setdefault('startTime', int(time.time()) - 60)
    st.setdefault('lastChangeStateTime', int(time.time()))
    st.setdefault('selfFormation', _default_card_ids())
    st.setdefault('groupId', 1)
    st.setdefault('groupPos', 0)
    st.setdefault('isAttacker', True)
    st.setdefault('isDefeatedInMatch1', False)
    st.setdefault('isDefeatedInMatch2', False)
    st.setdefault('isDefeatedInMatch3', False)
    st.setdefault('alreadyAttackInMatch3', False)
    st.setdefault('boss1Hp', b0)
    st.setdefault('boss2Hp', b1)
    st.setdefault('boss3Hp', b2)
    st.setdefault('rewardList', [])
    st.setdefault('enemyDefeated', {'1': [], '2': [], '3': []})
    st.setdefault('combatRecords', [])
    return st


def _ab_npc_enemies(st: Dict[str, Any]) -> List[Dict[str, Any]]:
    enemies: List[Dict[str, Any]] = []
    npc_specs = [
        (30001, 0, '潮汐守卫者', 12500, 35, 0),
        (30002, 1, '深海祭司', 14200, 38, 1),
        (30003, 2, '远古巨兽', 16800, 42, 3),
    ]
    d1 = set(st['enemyDefeated'].get('1', []))
    d2 = set(st['enemyDefeated'].get('2', []))
    d3 = set(st['enemyDefeated'].get('3', []))
    for uid, pos, name, power, lv, head in npc_specs:
        enemies.append({
            'userId': uid,
            'groupPos': pos,
            'isAttacker': not bool(st.get('isAttacker', True)),
            'name': name,
            'arenaRank': pos + 1,
            'power': power,
            'level': lv,
            'head': head,
            'headFrame': 0,
            'isDefeatedInMatch1': pos in d1,
            'isDefeatedInMatch2': pos in d2,
            'isDefeatedInMatch3': pos in d3,
            'beAttackedByPos': -1,
            'beAttackedCd': 0,
            'cardList': [
                {'entry': head, 'level': lv, 'quality': 2, 'starLv': 2, 'arousalStarLv': 0, 'curHp': 5000, 'hpPct': 100},
                {'entry': (head + 1) % 7, 'level': lv, 'quality': 2, 'starLv': 2, 'arousalStarLv': 0, 'curHp': 4500, 'hpPct': 100},
            ],
            'petInfoList': [],
        })
    return enemies


def _ab_read_card_pos_list(r: codec.FastBufReader) -> List[int]:
    cnt = r.i16() if _rem(r) >= 2 else 0
    return [r.i64() for _ in range(max(0, min(cnt, 20))) if _rem(r) >= 8]


def _ab_build_combat(st: Dict[str, Any], card_ids: List[int], match_no: int, is_attacker: bool) -> Dict[str, Any]:
    cids = [_resolve_card_id(c) for c in card_ids] if card_ids else [_resolve_card_id(c) for c in st['selfFormation']]
    attackers = [battle_data._make_hero_actor(cid) for cid in cids]
    boss_idx = 2 if is_attacker and match_no == 3 else (0 if match_no == 1 else 1)
    bcfg = AB_BOSSES.get(boss_idx, AB_BOSSES[0])
    hp = 6000 + match_no * 4000
    atk = bcfg['attack']
    mon1 = battle_data._make_monster_actor(
        entry=7947 + match_no, hp=hp, attack=atk,
        physics_def=bcfg['pdef'] // 4, spell_def=bcfg['sdef'] // 4, level=30 + match_no * 10,
    )
    mon2 = battle_data._make_monster_actor(
        entry=7948 + match_no, hp=hp - 1000, attack=atk,
        physics_def=bcfg['pdef'] // 4, spell_def=bcfg['sdef'] // 4, level=30 + match_no * 10,
    )
    return {
        'seed': int(time.time()) & 0x7FFFFFFF,
        'attacker': {'actor': attackers},
        'defenderList': [{'actor': [mon1, mon2]}],
    }


def _ab_pct(cur: int, max_hp: int) -> int:
    if max_hp <= 0:
        return 0
    return max(0, min(100, int(cur * 100 // max_hp)))


def _handle_ancient_beach(opcode: int, payload: bytes) -> Optional[bytes]:
    r, _uid = _read_session(payload)
    st = _get_ab_state()

    if opcode == 4454:  # C2S_ANCIENTBEACH_APPLY
        cids = _ab_read_card_pos_list(r)
        if cids:
            st['selfFormation'] = [_resolve_card_id(c) for c in cids]
        st['hasApply'] = True
        st['state'] = AB_STATE_MATCH1
        st['lastChangeStateTime'] = int(time.time())
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4455, 'S2C_AncientBeach_Apply', {'result': 0})

    if opcode == 4456:  # C2S_ANCIENTBEACH_GETINFO
        need_enemy = r.bool() if _rem(r) >= 1 else True
        b0, b1, b2 = AB_BOSSES[0]['hp'], AB_BOSSES[1]['hp'], AB_BOSSES[2]['hp']
        p = _player_info()
        allied = [{
            'userId': DEFAULT_USER_ID,
            'groupPos': int(st['groupPos']),
            'isAttacker': bool(st['isAttacker']),
            'name': p['name'],
            'arenaRank': 1,
            'power': 20000,
            'level': p['level'],
            'head': p['head'],
            'headFrame': p['head_frame'],
            'isDefeatedInMatch1': bool(st['isDefeatedInMatch1']),
            'isDefeatedInMatch2': bool(st['isDefeatedInMatch2']),
            'isDefeatedInMatch3': bool(st['isDefeatedInMatch3']),
            'beAttackedByPos': -1,
            'beAttackedCd': 0,
            'cardList': [],
            'petInfoList': [],
        }]
        return _pack_s2c(4457, 'S2C_AncientBeach_GetInfo', {
            'result': 0,
            'state': int(st['state']),
            'entry': int(st['entry']),
            'hasApply': bool(st['hasApply']),
            'startTime': int(st['startTime']),
            'lastChangeStateTime': int(st['lastChangeStateTime']),
            'selfFormation': list(st['selfFormation']),
            'groupId': int(st['groupId']),
            'groupPos': int(st['groupPos']),
            'isAttacker': bool(st['isAttacker']),
            'isDefeatedInMatch1': bool(st['isDefeatedInMatch1']),
            'isDefeatedInMatch2': bool(st['isDefeatedInMatch2']),
            'isDefeatedInMatch3': bool(st['isDefeatedInMatch3']),
            'alreadyAttackInMatch3': bool(st['alreadyAttackInMatch3']),
            'buffAttacker': 0,
            'buffDefender': 0,
            'buffBoss': 0,
            'buffBossEx': 0,
            'boss1Hp': int(st['boss1Hp']),
            'boss2Hp': int(st['boss2Hp']),
            'boss3Hp': int(st['boss3Hp']),
            'boss1HpPct': _ab_pct(int(st['boss1Hp']), b0),
            'boss2HpPct': _ab_pct(int(st['boss2Hp']), b1),
            'boss3HpPct': _ab_pct(int(st['boss3Hp']), b2),
            'combatCd': 0,
            'rewardList': list(st['rewardList']),
            'enemyList': _ab_npc_enemies(st) if need_enemy else [],
            'alliedList': allied,
        })

    if opcode == 4610:  # C2S_ANCIENTBEACH_GETSIMPLEINFO
        stype = r.i32() if _rem(r) >= 4 else 0
        _group_id = r.i32() if _rem(r) >= 4 else 1
        _is_atk = r.bool() if _rem(r) >= 1 else True
        _target_state = r.i32() if _rem(r) >= 4 else int(st['state'])
        enemies = [
            {'userId': e['userId'], 'groupPos': e['groupPos'], 'beAttackedByPos': -1, 'beAttackedCd': 0}
            for e in _ab_npc_enemies(st)
        ]
        return _pack_s2c(4611, 'S2C_AncientBeach_GetSimpleInfo', {
            'result': 0,
            'type': stype,
            'state': int(st['state']),
            'enemyList': enemies,
            'combatRecordList': list(st.get('combatRecords', [])),
        })

    if opcode == 4464:  # C2S_ANCIENTBEACH_SETDEFENSEFORMATION
        cids = _ab_read_card_pos_list(r)
        if cids:
            st['selfFormation'] = [_resolve_card_id(c) for c in cids]
            battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4465, 'S2C_AncientBeach_SetDefenseFormation', {'result': 0})

    # Combat Start opcodes
    combat_start_map = {
        4466: (4467, 'S2C_AncientBeach_Match1_AttackerCombat', 1, True, True),
        4468: (4469, 'S2C_AncientBeach_Match1_DefenderCombat', 1, False, False),
        4470: (4471, 'S2C_AncientBeach_Match2_AttackerCombat', 2, True, True),
        4472: (4473, 'S2C_AncientBeach_Match2_DefenderCombat', 2, False, False),
        4500: (4501, 'S2C_AncientBeach_Match3_AttackerCombat', 3, True, False),
        4502: (4503, 'S2C_AncientBeach_Match3_DefenderCombat', 3, False, True),
    }
    if opcode in combat_start_map:
        s2c_op, s2c_cls, match_no, is_atk, has_idx = combat_start_map[opcode]
        attack_idx = r.i32() if (has_idx and _rem(r) >= 4) else 0
        cids = _ab_read_card_pos_list(r)
        st['last_combat'] = {'match': match_no, 'is_attacker': is_atk, 'attack_idx': attack_idx}
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(s2c_op, s2c_cls, {
            'result': 0,
            'combat_data': _ab_build_combat(st, cids, match_no, is_atk),
            'battleId': match_no * 10 + (1 if is_atk else 2),
        })

    # Combat End opcodes
    combat_end_map = {
        4480: (4481, 'S2C_AncientBeach_Match1_AttackerCombatEnd', 1, True),
        4482: (4483, 'S2C_AncientBeach_Match1_DefenderCombatEnd', 1, False),
        4484: (4485, 'S2C_AncientBeach_Match2_AttackerCombatEnd', 2, True),
        4486: (4487, 'S2C_AncientBeach_Match2_DefenderCombatEnd', 2, False),
        4504: (4505, 'S2C_AncientBeach_Match3_AttackerCombatEnd', 3, True),
        4608: (4609, 'S2C_AncientBeach_Match3_DefenderCombatEnd', 3, False),
    }
    if opcode in combat_end_map:
        s2c_op, s2c_cls, match_no, is_atk = combat_end_map[opcode]
        bb = _safe_read_battle_back(r)
        is_win = bool(bb['result'])
        dmg = max(5000, int(bb['damage_amount']))
        add_gold = 1000 * match_no if is_win else 200
        reward_items: List[Dict[str, int]] = []

        if is_win:
            battle_data.PROGRESS_STATE['gold'] = int(battle_data.PROGRESS_STATE.get('gold', 100000)) + add_gold
            last_idx = int(st.get('last_combat', {}).get('attack_idx', 0))
            defeated = st['enemyDefeated'].setdefault(str(match_no), [])
            if last_idx not in defeated:
                defeated.append(last_idx)

            if match_no == 1:
                st['boss1Hp'] = max(0, int(st['boss1Hp']) - dmg)
                if st['state'] < AB_STATE_MATCH2:
                    st['state'] = AB_STATE_MATCH2
                for rid in AB_REWARDS['match1']:
                    if rid not in st['rewardList']:
                        st['rewardList'].append(rid)
                    reward_items.append({'entry': rid, 'num': 1, 'diff': 1})
            elif match_no == 2:
                st['boss2Hp'] = max(0, int(st['boss2Hp']) - dmg)
                if st['state'] < AB_STATE_MATCH3:
                    st['state'] = AB_STATE_MATCH3
                for rid in AB_REWARDS['match2']:
                    if rid not in st['rewardList']:
                        st['rewardList'].append(rid)
                    reward_items.append({'entry': rid, 'num': 1, 'diff': 1})
            elif match_no == 3:
                st['alreadyAttackInMatch3'] = True
                st['boss3Hp'] = max(0, int(st['boss3Hp']) - dmg)
                st['state'] = AB_STATE_FINISH
                for rid in AB_REWARDS['final']:
                    if rid not in st['rewardList']:
                        st['rewardList'].append(rid)
                    reward_items.append({'entry': rid, 'num': 1, 'diff': 1})

            st['combatRecords'].append({
                'pos': int(st['groupPos']),
                'state': int(st['state']),
                'killerPos': last_idx,
                'killerId': DEFAULT_USER_ID,
            })

        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(s2c_op, s2c_cls, {
            'result': 0,
            'isWin': is_win,
            'reward': {'gold': add_gold, 'items': reward_items},
        })

    if opcode == 4488:  # C2S_ANCIENTBEACH_PICKREWARD
        picks = list(st.get('rewardList', [])) or list(AB_REWARDS['final'])
        items: List[Dict[str, int]] = []
        for entry in picks:
            battle_data.add_item(int(entry), 1, save=False)
            items.append({'entry': int(entry), 'num': 1, 'diff': 1})
        add_gold = 5000
        battle_data.PROGRESS_STATE['gold'] = int(battle_data.PROGRESS_STATE.get('gold', 100000)) + add_gold
        st['rewardList'] = []
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        return _pack_s2c(4489, 'S2C_AncientBeach_PickReward', {
            'result': 0,
            'reward': {'gold': add_gold, 'items': items},
        })

    return None


# ---------------------------------------------------------------------------
# 统一调度入口
# ---------------------------------------------------------------------------

THRONE_OPCODES = {
    5255, 5257, 5265, 5267, 5269, 5271, 5273,
    5377, 5379, 5381, 5383, 5385,
    5393, 5395, 5397, 5399,
    5401, 5409, 5411, 5413, 5415,
}

ENDLESS_OPCODES = {
    4640, 4642, 4644, 4648, 4656, 4674,
}

ANCIENT_BEACH_OPCODES = {
    4454, 4456, 4464,
    4466, 4468, 4470, 4472,
    4480, 4482, 4484, 4486,
    4488, 4500, 4502, 4504,
    4608, 4610,
}

HANDLED_OPCODES = THRONE_OPCODES | ENDLESS_OPCODES | ANCIENT_BEACH_OPCODES


def handle_tower_beach_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    if opcode in THRONE_OPCODES:
        return _handle_throne(opcode, payload)
    if opcode in ENDLESS_OPCODES:
        return _handle_endless(opcode, payload)
    if opcode in ANCIENT_BEACH_OPCODES:
        return _handle_ancient_beach(opcode, payload)
    return None
