"""冰封王座 (FlameBattle) 全流程协议处理器 (1105~1156, 1601, 2308)。"""
import os
import random
import time
from typing import Any, Dict, List, Optional

import battle_data
import codec
import fastbuf_auto
import pvp_data

OP_OK = 0
OP_NOT_ENOUGH_COIN = 18

_FLAME_BOT_NAMES = [
    '暗夜哀木涕', '风暴傻馒', '血精灵劣人', '圣光沐丝', '冰霜法丝',
    '大地神棍德', '烈焰呆呆', '影舞大大姐', '狂暴桶牛', '寒冰巫妖王',
]

_DEFAULT_SHOP_ITEMS = [
    {'slot': 0, 'entry': 704, 'stackCount': 5, 'buyCount': 0, 'cost': 500, 'buyLimit': 1},   # 碎片-哀木涕
    {'slot': 1, 'entry': 705, 'stackCount': 5, 'buyCount': 0, 'cost': 500, 'buyLimit': 1},   # 碎片-傻馒
    {'slot': 2, 'entry': 706, 'stackCount': 5, 'buyCount': 0, 'cost': 500, 'buyLimit': 1},   # 碎片-呆呆
    {'slot': 3, 'entry': 700, 'stackCount': 10, 'buyCount': 0, 'cost': 200, 'buyLimit': 3},  # 魔法泉水
    {'slot': 4, 'entry': 769, 'stackCount': 5, 'buyCount': 0, 'cost': 300, 'buyLimit': 3},   # 小金龙Ⅰ
    {'slot': 5, 'entry': 703, 'stackCount': 5, 'buyCount': 0, 'cost': 800, 'buyLimit': 1},   # 万能碎片
]


def _load_flame_nodes() -> Dict[int, Dict[str, Any]]:
    path = os.path.join(battle_data._TSV_DIR, 'flame_battle_config.tsv.bytes')
    nodes: Dict[int, Dict[str, Any]] = {}
    if not os.path.exists(path):
        return nodes
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if not cols or not cols[0].isdigit():
                continue
            eid = int(cols[0])
            ntype = int(cols[2]) if len(cols) > 2 and cols[2].lstrip('-').isdigit() else (eid % 2)
            coin = int(cols[7]) if len(cols) > 7 and cols[7].lstrip('-').isdigit() else 50
            nodes[eid] = {
                'entry': eid,
                'type': ntype,
                'coin': max(50, coin) if ntype == 1 else 0,
            }
    return nodes


FLAME_NODES: Dict[int, Dict[str, Any]] = _load_flame_nodes()


def _empty_battle_reward() -> Dict[str, Any]:
    return dict(pvp_data._empty_battle_reward())


def _read_session(r: codec.FastBufReader) -> None:
    if len(r.data) - r.pos >= 16:
        r.i64()
        r.i32()
        r.i32()


def _pack(opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(class_name, overrides)
    return codec.Frame(opcode=opcode, payload=payload).pack()


def _make_target_for_stage(stage_idx: int, player_lv: int, mode: int) -> Dict[str, Any]:
    lv = max(1, player_lv + (stage_idx // 2) - 2 + (3 if mode == 1 else 0))
    quality = min(6, 1 + stage_idx // 3)
    star_lv = min(5, 1 + stage_idx // 3)
    hero_entries = [0, 1, 3, 6, 4, 5, 7, 8, 9, 10]
    chosen = [hero_entries[(stage_idx + i) % len(hero_entries)] for i in range(5)]
    cards = []
    power = 0
    for e in chosen:
        hp = 1000 + (lv - 1) * 200 + quality * 180 + star_lv * 220
        cards.append({
            'card_entry': e,
            'card_lv': min(255, lv),
            'card_starlv': star_lv,
            'card_quality': quality,
            'card_arousal_starlv': 0,
            'card_cur_energy': 0,
            'card_cur_hp': hp,
            'card_max_hp': hp,
            'card_peak_level': 0,
        })
        power += 400 + lv * 60 + quality * 80
    return {
        'nick_name': _FLAME_BOT_NAMES[stage_idx % len(_FLAME_BOT_NAMES)],
        'head_entry': chosen[0] + 1,
        'lv': lv,
        'team_power': power,
        'head_frame': 0,
        'target_card_list': cards,
        'petInfoList': [],
    }


def _generate_targets(player_lv: int, mode: int) -> List[Dict[str, Any]]:
    return [_make_target_for_stage(i, player_lv, mode) for i in range(10)]


def _ensure_flame_state(state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE if state is None else state
    today = time.strftime('%Y-%m-%d')
    fb = st.setdefault('flameBattle', {})
    if fb.get('daily_date') != today:
        fb['daily_date'] = today
        fb['surplus_reset_count'] = 1
    fb.setdefault('surplus_reset_count', 1)
    fb.setdefault('cur_refresh_count', 0)
    fb.setdefault('cur_node', 0)
    fb.setdefault('last_reset_node', 0)
    fb.setdefault('battle_mode', 0)
    fb.setdefault('self_data_list', [])
    if not fb.get('target_data_list') or len(fb['target_data_list']) < 10:
        lv = int(st.get('level', 10))
        fb['target_data_list'] = _generate_targets(lv, int(fb.get('battle_mode', 0)))
    fb.setdefault('shop_items', [dict(x) for x in _DEFAULT_SHOP_ITEMS])
    fb.setdefault('shop_refresh_count', 0)
    st.setdefault('flame_battle_coin', 0)
    return fb


def _build_flame_info_dict(fb: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'time': int(time.time()),
        'surplus_reset_count': int(fb.get('surplus_reset_count', 1)),
        'cur_refresh_count': int(fb.get('cur_refresh_count', 0)),
        'cur_node': int(fb.get('cur_node', 0)),
        'last_reset_node': int(fb.get('last_reset_node', 0)),
        'self_data_list': list(fb.get('self_data_list', [])),
        'target_data_list': list(fb.get('target_data_list', [])),
        'battle_mode': int(fb.get('battle_mode', 0)),
    }


def build_s2c_get_flame_battle_info() -> bytes:
    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    return _pack(1106, 'S2C_GetFlameBattleInfo', {
        'result': OP_OK,
        'flame_battle_info': _build_flame_info_dict(fb),
    })


def build_s2c_flame_battle_start(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    cnt = r.i16() if len(r.data) - r.pos >= 2 else 0
    card_ids = [r.i64() for _ in range(max(0, min(10, cnt)))]
    if not card_ids:
        card_ids = [1001, 1002, 1003, 1004]

    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    self_by_entry = {int(x['card_entry']): x for x in fb.get('self_data_list', [])}
    attackers = []
    for cid in card_ids:
        actor = battle_data._make_hero_actor(cid)
        prev = self_by_entry.get(int(actor['entry']))
        if prev is not None and int(prev.get('card_cur_hp', 0)) > 0:
            actor['curHp'] = min(int(actor['maxHp']), int(prev['card_cur_hp']))
            actor['energy'] = int(prev.get('card_cur_energy', 0))
        attackers.append(actor)

    cur_node = int(fb.get('cur_node', 0))
    stage_idx = max(0, min(9, cur_node // 2))
    targets = fb.get('target_data_list', [])
    t_info = targets[stage_idx] if stage_idx < len(targets) else _make_target_for_stage(stage_idx, int(st.get('level', 10)), int(fb.get('battle_mode', 0)))
    defenders = []
    for tc in t_info.get('target_card_list', []):
        hp = int(tc.get('card_cur_hp', 0))
        if hp <= 0:
            continue
        actor = pvp_data._make_bot_actor(
            int(tc['card_entry']),
            int(tc['card_lv']),
            int(tc['card_quality']),
            int(tc['card_starlv']),
        )
        actor['curHp'] = hp
        actor['maxHp'] = int(tc.get('card_max_hp', hp))
        actor['energy'] = int(tc.get('card_cur_energy', 0))
        defenders.append(actor)
    if not defenders:
        defenders = [pvp_data._make_bot_actor(0, 10, 1, 1)]

    return _pack(1108, 'S2C_FlameBattleStart', {
        'result': OP_OK,
        'combat_data': {
            'seed': random.randint(10000, 99999),
            'attacker': {'actor': attackers},
            'defenderList': [{'actor': defenders}],
        },
        'battle_mode': int(fb.get('battle_mode', 0)),
    })


def _read_flame_back_list(r: codec.FastBufReader) -> List[Dict[str, int]]:
    if len(r.data) - r.pos < 2:
        return []
    cnt = r.i16()
    out = []
    for _ in range(max(0, min(20, cnt))):
        out.append({
            'card_entry': r.u16(),
            'card_cur_energy': r.u16(),
            'card_cur_hp': r.u32(),
            'card_max_hp': int.from_bytes(r._take(8), 'little', signed=False),
        })
    return out


def build_s2c_flame_battle_end(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    win = r.bool() if len(r.data) - r.pos >= 1 else True
    if len(r.data) - r.pos >= 8:
        r._take(8)  # damage_amount
    if len(r.data) - r.pos >= 8:
        r.i32(); r.i32()  # deaths, time
    if len(r.data) - r.pos >= 2:
        sc_cnt = r.i16()
        for _ in range(max(0, sc_cnt)):
            if len(r.data) - r.pos >= 12:
                r._take(12)
    if len(r.data) - r.pos >= 4:
        r.u32()  # end_time

    self_back = _read_flame_back_list(r)
    target_back = _read_flame_back_list(r)

    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    if self_back:
        fb['self_data_list'] = self_back

    cur_node = int(fb.get('cur_node', 0))
    if win and cur_node < 20:
        # 当前节点若是战斗节点(偶数)，胜利后推进到对应的宝箱节点(奇数)
        if cur_node % 2 == 0:
            cur_node += 1
            fb['cur_node'] = cur_node
        fb['last_reset_node'] = max(int(fb.get('last_reset_node', 0)), cur_node)
    elif target_back and cur_node % 2 == 0:
        stage_idx = max(0, min(9, cur_node // 2))
        targets = fb.get('target_data_list', [])
        if stage_idx < len(targets):
            hp_map = {x['card_entry']: x for x in target_back}
            for tc in targets[stage_idx].get('target_card_list', []):
                b = hp_map.get(int(tc['card_entry']))
                if b is not None:
                    tc['card_cur_hp'] = b['card_cur_hp']
                    tc['card_cur_energy'] = b['card_cur_energy']

    battle_data.save_progress(st)
    return _pack(1110, 'S2C_FlameBattleEnd', {
        'result': OP_OK,
        'battle_result': bool(win),
        'cur_node': int(fb['cur_node']),
    })


def build_s2c_gain_flame_battle_reward() -> bytes:
    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    cur_node = int(fb.get('cur_node', 0))
    node_cfg = FLAME_NODES.get(cur_node, {'coin': 100})
    add_coin = int(node_cfg.get('coin', 100)) or 100
    add_gold = 5000 + cur_node * 1000
    drop_eid = random.choice([704, 705, 706, 700, 769])
    new_num = battle_data.add_item(drop_eid, 2, save=False)

    st['flame_battle_coin'] = int(st.get('flame_battle_coin', 0)) + add_coin
    st['gold'] = int(st.get('gold', 100000)) + add_gold
    if cur_node % 2 == 1 and cur_node < 20:
        cur_node += 1
        fb['cur_node'] = cur_node
    fb['last_reset_node'] = max(int(fb.get('last_reset_node', 0)), cur_node)
    battle_data.save_progress(st)

    br = _empty_battle_reward()
    br['gold'] = add_gold
    br['add_flame_battle_coin'] = add_coin
    br['items'] = [{'entry': drop_eid, 'num': new_num, 'diff': 2}]
    br['need_add_drop_item'] = True

    return _pack(1112, 'S2C_GainFlameBattleReward', {
        'result': OP_OK,
        'cur_node': int(fb['cur_node']),
        'reward': br,
        'flamebattleCoin': int(st['flame_battle_coin']),
        'gold': int(st['gold']),
    })


def build_s2c_refresh_flame_battle_target() -> bytes:
    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    cur_node = int(fb.get('cur_node', 0))
    stage_idx = max(0, min(9, cur_node // 2))
    new_target = _make_target_for_stage(stage_idx, int(st.get('level', 10)), int(fb.get('battle_mode', 0)))
    fb['target_data_list'][stage_idx] = new_target
    fb['cur_refresh_count'] = int(fb.get('cur_refresh_count', 0)) + 1
    battle_data.save_progress(st)

    return _pack(1120, 'S2C_RefreshFlameBattleTarget', {
        'result': OP_OK,
        'flamebattleCoin': int(st.get('flame_battle_coin', 0)),
        'target_index': stage_idx,
        'target_data': new_target,
    })


def build_s2c_reset_flame_battle(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    _use_ticket = r.bool() if len(r.data) - r.pos >= 1 else False
    mode = r.i32() if len(r.data) - r.pos >= 4 else 0

    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    if int(fb.get('surplus_reset_count', 0)) > 0:
        fb['surplus_reset_count'] = int(fb['surplus_reset_count']) - 1
    fb['last_reset_node'] = max(int(fb.get('last_reset_node', 0)), int(fb.get('cur_node', 0)))
    fb['cur_node'] = 0
    fb['cur_refresh_count'] = 0
    fb['self_data_list'] = []
    fb['battle_mode'] = max(0, mode)
    fb['target_data_list'] = _generate_targets(int(st.get('level', 10)), fb['battle_mode'])
    battle_data.save_progress(st)

    return _pack(1122, 'S2C_ResetFlameBattle', {
        'result': OP_OK,
        'flamebattleCoin': int(st.get('flame_battle_coin', 0)),
        'flame_battle_info': _build_flame_info_dict(fb),
        'ticket': {'entry': -1, 'num': 0, 'diff': 0},
    })


def build_s2c_get_flame_battle_shop_info() -> bytes:
    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    return _pack(1124, 'S2C_GetFlameBattleShopInfo', {
        'result': OP_OK,
        'itemList': list(fb.get('shop_items', [])),
    })


def build_s2c_flame_battle_shop_buy(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    slot = r.i32() if len(r.data) - r.pos >= 4 else 0
    shop_entry = r.i32() if len(r.data) - r.pos >= 4 else 0
    _cost = r.i32() if len(r.data) - r.pos >= 4 else 0

    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    items = fb.get('shop_items', [])
    chosen = next((x for x in items if int(x['slot']) == slot), items[0] if items else None)
    if chosen is None:
        return _pack(1126, 'S2C_FlameBattleShopBuy', {'result': OP_NOT_ENOUGH_COIN})

    price = int(chosen.get('cost', 100))
    coin = int(st.get('flame_battle_coin', 0))
    if coin < price:
        return _pack(1126, 'S2C_FlameBattleShopBuy', {'result': OP_NOT_ENOUGH_COIN})

    st['flame_battle_coin'] = coin - price
    chosen['buyCount'] = int(chosen.get('buyCount', 0)) + 1
    eid = int(chosen.get('entry', shop_entry or 704))
    cnt = int(chosen.get('stackCount', 1))
    new_num = battle_data.add_item(eid, cnt, save=False)
    battle_data.save_progress(st)

    return _pack(1126, 'S2C_FlameBattleShopBuy', {
        'result': OP_OK,
        'buyResult': {
            'slot': int(chosen['slot']),
            'currencyInfo': {'currencyType': 10, 'value': int(st['flame_battle_coin'])},
            'items': [{'entry': eid, 'num': new_num, 'diff': cnt}],
        },
    })


def build_s2c_flame_battle_shop_refresh() -> bytes:
    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    fb['shop_items'] = [dict(x, buyCount=0) for x in _DEFAULT_SHOP_ITEMS]
    fb['shop_refresh_count'] = int(fb.get('shop_refresh_count', 0)) + 1
    battle_data.save_progress(st)

    return _pack(1144, 'S2C_FlameBattleShopRefresh', {
        'result': OP_OK,
        'refreshCount': int(fb['shop_refresh_count']),
        'currencyInfo': {'currencyType': 10, 'value': int(st.get('flame_battle_coin', 0))},
        'itemList': list(fb['shop_items']),
        'ticket': {'entry': -1, 'num': 0, 'diff': 0},
    })


def build_s2c_flame_battle_smash() -> bytes:
    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    cur_node = int(fb.get('cur_node', 0))
    target_node = max(cur_node, min(19, int(fb.get('last_reset_node', 10))))
    rewards = []
    for node in range(cur_node, target_node + 1):
        if node % 2 == 1:
            add_coin = int(FLAME_NODES.get(node, {}).get('coin', 100)) or 100
            add_gold = 5000 + node * 1000
            drop_eid = random.choice([704, 705, 706, 700, 769])
            new_num = battle_data.add_item(drop_eid, 2, save=False)
            st['flame_battle_coin'] = int(st.get('flame_battle_coin', 0)) + add_coin
            st['gold'] = int(st.get('gold', 100000)) + add_gold
            br = _empty_battle_reward()
            br['gold'] = add_gold
            br['add_flame_battle_coin'] = add_coin
            br['items'] = [{'entry': drop_eid, 'num': new_num, 'diff': 2}]
            br['need_add_drop_item'] = True
            rewards.append({'node': node, 'reward': br})

    fb['cur_node'] = min(20, target_node + 1)
    battle_data.save_progress(st)

    return _pack(1602, 'S2C_FlameBattleSmash', {
        'result': OP_OK,
        'cur_node': int(fb['cur_node']),
        'gold': int(st['gold']),
        'reward': rewards,
    })


def build_s2c_flame_battle_change_mode(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    mode = r.i32() if len(r.data) - r.pos >= 4 else 0

    st = battle_data.PROGRESS_STATE
    fb = _ensure_flame_state(st)
    fb['battle_mode'] = max(0, mode)
    if int(fb.get('cur_node', 0)) == 0:
        fb['target_data_list'] = _generate_targets(int(st.get('level', 10)), fb['battle_mode'])
    battle_data.save_progress(st)

    return _pack(2309, 'S2C_FlameBattleChangeMode', {
        'result': OP_OK,
        'flame_battle_info': _build_flame_info_dict(fb),
    })


def handle_flame_battle_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    if opcode == 1105:
        return build_s2c_get_flame_battle_info()
    if opcode == 1107:
        return build_s2c_flame_battle_start(payload)
    if opcode == 1109:
        return build_s2c_flame_battle_end(payload)
    if opcode == 1111:
        return build_s2c_gain_flame_battle_reward()
    if opcode == 1113:
        return build_s2c_refresh_flame_battle_target()
    if opcode == 1121:
        return build_s2c_reset_flame_battle(payload)
    if opcode == 1123:
        return build_s2c_get_flame_battle_shop_info()
    if opcode == 1125:
        return build_s2c_flame_battle_shop_buy(payload)
    if opcode == 1143:
        return build_s2c_flame_battle_shop_refresh()
    if opcode == 1155:
        return _pack(1156, 'S2C_GetFlameBattleTargetStatus', {'result': OP_OK, 'status': True})
    if opcode == 1601:
        return build_s2c_flame_battle_smash()
    if opcode == 2308:
        return build_s2c_flame_battle_change_mode(payload)
    return None
