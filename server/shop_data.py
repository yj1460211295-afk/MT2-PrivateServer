"""杂货铺（GoblinShop）、勇气商店（CourageShop）、神秘商店（SecretShop）协议处理与存档持久化."""
import os
import random
import re
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

OP_OK = 0
OP_ERR = 5
OP_NOT_ENOUGH_GOLD = 103
OP_NOT_ENOUGH_STONE = 104

COST_TYPE_GOLD = 1
COST_TYPE_STONE = 2

_FALLBACK_GOBLIN_GOODS: List[Dict[str, Any]] = [
    {'entry': 0, 'goods_type': 2, 'goods_entry': 704, 'name': '碎片-哀木涕', 'min_stack': 3, 'max_stack': 3, 'limit': 5, 'rise_in_price': 22, 'cost_type': 2, 'cost_value': 150},
    {'entry': 1, 'goods_type': 2, 'goods_entry': 705, 'name': '碎片-傻馒', 'min_stack': 3, 'max_stack': 3, 'limit': 5, 'rise_in_price': 22, 'cost_type': 2, 'cost_value': 150},
    {'entry': 2, 'goods_type': 2, 'goods_entry': 706, 'name': '碎片-呆呆', 'min_stack': 3, 'max_stack': 3, 'limit': 5, 'rise_in_price': 22, 'cost_type': 2, 'cost_value': 150},
    {'entry': 3, 'goods_type': 2, 'goods_entry': 707, 'name': '碎片-劣人', 'min_stack': 3, 'max_stack': 3, 'limit': 5, 'rise_in_price': 22, 'cost_type': 2, 'cost_value': 150},
    {'entry': 4, 'goods_type': 2, 'goods_entry': 708, 'name': '碎片-神棍德', 'min_stack': 3, 'max_stack': 3, 'limit': 5, 'rise_in_price': 22, 'cost_type': 2, 'cost_value': 150},
    {'entry': 5, 'goods_type': 2, 'goods_entry': 709, 'name': '碎片-法丝', 'min_stack': 3, 'max_stack': 3, 'limit': 5, 'rise_in_price': 37, 'cost_type': 2, 'cost_value': 720},
    {'entry': 6, 'goods_type': 2, 'goods_entry': 710, 'name': '碎片-沐丝', 'min_stack': 3, 'max_stack': 3, 'limit': 5, 'rise_in_price': 22, 'cost_type': 2, 'cost_value': 150},
    {'entry': 7, 'goods_type': 2, 'goods_entry': 774, 'name': '青铜刀锋', 'min_stack': 1, 'max_stack': 1, 'limit': 3, 'rise_in_price': 600, 'cost_type': 1, 'cost_value': 1400},
    {'entry': 8, 'goods_type': 2, 'goods_entry': 783, 'name': '粗丝线', 'min_stack': 1, 'max_stack': 1, 'limit': 3, 'rise_in_price': 3000, 'cost_type': 1, 'cost_value': 7000},
]

_FALLBACK_COURAGE_GOODS: List[Dict[str, Any]] = [
    {'entry': 0, 'goods_type': 2, 'goods_entry': 774, 'name': '青铜刀锋', 'min_stack': 1, 'max_stack': 1, 'limit': 1, 'rise_in_price': 0, 'cost_type': 1, 'cost_value': 2000},
    {'entry': 1, 'goods_type': 2, 'goods_entry': 775, 'name': '轻型皮革', 'min_stack': 1, 'max_stack': 1, 'limit': 1, 'rise_in_price': 0, 'cost_type': 1, 'cost_value': 2000},
    {'entry': 2, 'goods_type': 2, 'goods_entry': 776, 'name': '亚麻布卷', 'min_stack': 1, 'max_stack': 1, 'limit': 1, 'rise_in_price': 0, 'cost_type': 1, 'cost_value': 2000},
    {'entry': 3, 'goods_type': 2, 'goods_entry': 777, 'name': '细麻线', 'min_stack': 1, 'max_stack': 1, 'limit': 1, 'rise_in_price': 0, 'cost_type': 1, 'cost_value': 2000},
    {'entry': 57, 'goods_type': 2, 'goods_entry': 830, 'name': '碎片-秘银刀锋', 'min_stack': 1, 'max_stack': 1, 'limit': 1, 'rise_in_price': 0, 'cost_type': 2, 'cost_value': 18},
    {'entry': 58, 'goods_type': 2, 'goods_entry': 831, 'name': '碎片-巨兽皮革', 'min_stack': 1, 'max_stack': 1, 'limit': 1, 'rise_in_price': 0, 'cost_type': 2, 'cost_value': 18},
]

_FALLBACK_SECRET_GOODS: List[Dict[str, Any]] = [
    {'entry': 0, 'goods_type': 2, 'goods_entry': 704, 'name': '碎片-哀木涕', 'min_stack': 5, 'max_stack': 5, 'limit': 5, 'rise_in_price': 37, 'cost_type': 2, 'cost_value': 250},
    {'entry': 1, 'goods_type': 2, 'goods_entry': 705, 'name': '碎片-傻馒', 'min_stack': 5, 'max_stack': 5, 'limit': 5, 'rise_in_price': 37, 'cost_type': 2, 'cost_value': 250},
    {'entry': 2, 'goods_type': 2, 'goods_entry': 706, 'name': '碎片-呆贼', 'min_stack': 5, 'max_stack': 5, 'limit': 5, 'rise_in_price': 37, 'cost_type': 2, 'cost_value': 250},
    {'entry': 3, 'goods_type': 2, 'goods_entry': 707, 'name': '碎片-劣人', 'min_stack': 5, 'max_stack': 5, 'limit': 5, 'rise_in_price': 37, 'cost_type': 2, 'cost_value': 250},
    {'entry': 4, 'goods_type': 2, 'goods_entry': 708, 'name': '碎片-神棍德', 'min_stack': 5, 'max_stack': 5, 'limit': 5, 'rise_in_price': 37, 'cost_type': 2, 'cost_value': 250},
    {'entry': 5, 'goods_type': 2, 'goods_entry': 709, 'name': '碎片-法丝', 'min_stack': 5, 'max_stack': 5, 'limit': 5, 'rise_in_price': 37, 'cost_type': 2, 'cost_value': 250},
]

_SHOP_SPECS: Dict[str, Dict[str, Any]] = {
    'goblin': {
        'prefix': 'goblin_shop_',
        'state_key': 'goblinShop',
        'fallback': _FALLBACK_GOBLIN_GOODS,
        'default_refresh_cost': 50,
        'info_op': 1352,
        'info_cls': 'S2C_GetGoblinShopInfo',
        'buy_op': 1360,
        'buy_cls': 'S2C_GoblinShopBuy',
        'refresh_op': 1362,
        'refresh_cls': 'S2C_GoblinShopRefresh',
        'fix_op': 1376,
        'fix_cls': 'S2C_GoblinShopFix',
        'ticket_op': 2305,
        'ticket_cls': 'S2C_GoblinOpenShopByTicket',
    },
    'courage': {
        'prefix': 'courage_shop_',
        'state_key': 'courageShop',
        'fallback': _FALLBACK_COURAGE_GOODS,
        'default_refresh_cost': 50,
        'info_op': 308,
        'info_cls': 'S2C_GetCourageShopInfo',
        'buy_op': 310,
        'buy_cls': 'S2C_CourageShopBuy',
        'refresh_op': 790,
        'refresh_cls': 'S2C_CourageShopRefresh',
    },
    'secret': {
        'prefix': 'secret_shop_',
        'state_key': 'secretShop',
        'fallback': _FALLBACK_SECRET_GOODS,
        'default_refresh_cost': 100,
        'info_op': 1364,
        'info_cls': 'S2C_GetSecretShopInfo',
        'buy_op': 1366,
        'buy_cls': 'S2C_SecretShopBuy',
        'refresh_op': 1368,
        'refresh_cls': 'S2C_SecretShopRefresh',
        'fix_op': 1378,
        'fix_cls': 'S2C_SecretShopFix',
        'ticket_op': 2307,
        'ticket_cls': 'S2C_SecretOpnShopByTicket',
    },
}

_CACHE: Dict[str, Dict[str, Any]] = {}


def _to_int(val: str, default: int = 0) -> int:
    s = (val or '').strip()
    if s and (s.isdigit() or (s[0] == '-' and s[1:].isdigit())):
        return int(s)
    return default


def _split_ints(val: str) -> List[int]:
    return [int(x) for x in re.split(r'[|,]', (val or '').strip()) if x.strip().isdigit()]


def _read_tsv_rows(filename: str) -> List[List[str]]:
    path = os.path.join(battle_data._TSV_DIR, filename)
    if not os.path.exists(path):
        return []
    rows: List[List[str]] = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for idx, line in enumerate(f):
            if idx == 0:
                continue
            s = line.rstrip('\r\n')
            if not s:
                continue
            rows.append(s.split('\t'))
    return rows


def _load_shop_tables(shop_kind: str) -> Dict[str, Any]:
    if shop_kind in _CACHE:
        return _CACHE[shop_kind]
    spec = _SHOP_SPECS[shop_kind]
    prefix = spec['prefix']
    fallback = spec['fallback']

    goods: Dict[int, Dict[str, Any]] = {}
    for c in _read_tsv_rows(prefix + 'config.tsv.bytes'):
        if len(c) < 10:
            continue
        entry = _to_int(c[0], -1)
        if entry < 0:
            continue
        min_s = max(1, _to_int(c[4], 1))
        max_s = max(min_s, _to_int(c[5], min_s))
        goods[entry] = {
            'entry': entry,
            'goods_type': _to_int(c[1], 2),
            'goods_entry': _to_int(c[2], 704),
            'name': c[3],
            'min_stack': min_s,
            'max_stack': max_s,
            'limit': max(1, _to_int(c[6], 1)),
            'rise_in_price': max(0, _to_int(c[7], 0)),
            'cost_type': _to_int(c[8], COST_TYPE_STONE),
            'cost_value': max(1, _to_int(c[9], 100)),
        }
    if not goods:
        goods = {g['entry']: dict(g) for g in fallback}

    pools: Dict[int, Tuple[List[int], int]] = {}
    for c in _read_tsv_rows(prefix + 'pool_config.tsv.bytes'):
        if len(c) < 3:
            continue
        pid = _to_int(c[0], -1)
        items = _split_ints(c[1])
        weight = max(1, _to_int(c[2], 1))
        if pid >= 0 and items:
            pools[pid] = (items, weight)

    sets: Dict[int, List[int]] = {}
    for c in _read_tsv_rows(prefix + 'set_config.tsv.bytes'):
        if len(c) < 2:
            continue
        sid = _to_int(c[0], -1)
        pids = _split_ints(c[1])
        if sid >= 0 and pids:
            sets[sid] = pids

    schemes: List[Dict[str, List[int]]] = []
    for c in _read_tsv_rows(prefix + 'scheme_config.tsv.bytes'):
        if len(c) < 7:
            continue
        schemes.append({
            'lv1': _split_ints(c[1]),
            'lv2': _split_ints(c[2]),
            'lv3': _split_ints(c[3]),
            'lv4': _split_ints(c[4]),
            'lv5': _split_ints(c[5]),
            'lv6': _split_ints(c[6]),
        })

    tiers: List[Dict[str, int]] = []
    for c in _read_tsv_rows(prefix + 'refresh_config.tsv.bytes'):
        if len(c) < 4:
            continue
        tiers.append({
            'count': max(0, _to_int(c[1], 0)),
            'cost_type': _to_int(c[2], COST_TYPE_STONE),
            'cost_value': max(0, _to_int(c[3], spec['default_refresh_cost'])),
        })
    tiers.sort(key=lambda x: x['count'])
    if not tiers:
        tiers = [{'count': 0, 'cost_type': COST_TYPE_STONE, 'cost_value': spec['default_refresh_cost']}]

    tbl = {
        'goods': goods,
        'pools': pools,
        'sets': sets,
        'schemes': schemes,
        'tiers': tiers,
    }
    _CACHE[shop_kind] = tbl
    return tbl


def _get_goods_map(shop_kind: str = 'goblin') -> Dict[int, Dict[str, Any]]:
    return _load_shop_tables(shop_kind)['goods']


def _lv_key(level: int) -> str:
    if level <= 54:
        return 'lv1'
    if level <= 84:
        return 'lv2'
    if level <= 94:
        return 'lv3'
    if level <= 109:
        return 'lv4'
    if level <= 114:
        return 'lv5'
    return 'lv6'


def _pick_refresh_cost(shop_kind: str, refresh_count: int) -> Tuple[int, int]:
    tiers = _load_shop_tables(shop_kind)['tiers']
    chosen = tiers[0]
    for t in tiers:
        if refresh_count >= t['count']:
            chosen = t
        else:
            break
    return chosen['cost_type'], chosen['cost_value']


def _generate_shop_items(shop_kind: str, level: int = 1) -> List[Dict[str, int]]:
    tbl = _load_shop_tables(shop_kind)
    goods_map = tbl['goods']
    pools_map = tbl['pools']
    sets_map = tbl['sets']
    schemes = tbl['schemes']
    fallback = _SHOP_SPECS[shop_kind]['fallback']

    chosen_entries: List[int] = []
    used_entries = set()
    lk = _lv_key(level)

    for sc in schemes:
        set_ids = sc.get(lk, [])
        if not set_ids:
            continue
        sid = random.choice(set_ids)
        pool_ids = sets_map.get(sid, [])
        if not pool_ids:
            continue
        pid = random.choice(pool_ids)
        pool_entry = pools_map.get(pid)
        if not pool_entry:
            continue
        candidates = [eid for eid in pool_entry[0] if eid in goods_map and eid not in used_entries]
        if not candidates:
            candidates = [eid for eid in pool_entry[0] if eid in goods_map]
        if not candidates:
            continue
        eid = random.choice(candidates)
        used_entries.add(eid)
        chosen_entries.append(eid)

    if not chosen_entries:
        chosen_entries = [g['entry'] for g in fallback if g['entry'] in goods_map]
    if not chosen_entries:
        chosen_entries = list(goods_map.keys())[:8]

    items: List[Dict[str, int]] = []
    for slot, eid in enumerate(chosen_entries):
        cfg = goods_map[eid]
        stack = random.randint(cfg['min_stack'], cfg['max_stack'])
        items.append({
            'slot': slot,
            'entry': eid,
            'stackCount': stack,
            'buyCount': 0,
            'cost': cfg['cost_value'],
            'buyLimit': cfg['limit'],
        })
    return items


def _ensure_shop(shop_kind: str, st: Dict[str, Any]) -> Dict[str, Any]:
    state_key = _SHOP_SPECS[shop_kind]['state_key']
    shop = st.setdefault(state_key, {})
    if not shop.get('items'):
        level = int(st.get('level', 1))
        shop['items'] = _generate_shop_items(shop_kind, level)
        shop.setdefault('refreshCount', 0)
        shop.setdefault('fixed', False)
        battle_data.save_progress(st)
    return shop


def _read_session(r: codec.FastBufReader) -> None:
    if len(r.data) - r.pos >= 16:
        r.i64()
        r.i32()
        r.i32()


def _build_currency_info(st: Dict[str, Any]) -> Dict[str, int]:
    return {
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'currency': int(st.get('currencyCoin', 5000)),
    }


def _build_shop_info(shop_kind: str) -> bytes:
    spec = _SHOP_SPECS[shop_kind]
    st = battle_data.PROGRESS_STATE
    shop = _ensure_shop(shop_kind, st)
    out = fastbuf_auto.encode_class(spec['info_cls'], {
        'result': OP_OK,
        'itemList': shop['items'],
    })
    return codec.Frame(opcode=spec['info_op'], payload=out).pack()


def _build_shop_buy(shop_kind: str, payload: bytes) -> bytes:
    spec = _SHOP_SPECS[shop_kind]
    r = codec.FastBufReader(payload)
    _read_session(r)
    slot = r.i32() if len(payload) - r.pos >= 4 else 0
    shop_entry = r.i32() if len(payload) - r.pos >= 4 else 0
    _client_cost = r.i32() if len(payload) - r.pos >= 4 else 0

    st = battle_data.PROGRESS_STATE
    shop = _ensure_shop(shop_kind, st)
    items: List[Dict[str, int]] = shop['items']

    target: Optional[Dict[str, int]] = None
    for it in items:
        if int(it.get('slot', -1)) == slot:
            target = it
            break
    if target is None:
        for it in items:
            if int(it.get('entry', -1)) == shop_entry:
                target = it
                break

    if target is None or int(target.get('buyCount', 0)) >= int(target.get('buyLimit', 1)):
        out = fastbuf_auto.encode_class(spec['buy_cls'], {
            'result': OP_ERR,
            'buyResult': {
                'slot': slot,
                'shopEntry': shop_entry,
                'buyCount': int(target['buyCount']) if target else 0,
                'cardList': [],
                'item': {'entry': 0, 'num': 0, 'diff': 0},
                'currency_info': _build_currency_info(st),
                'shopItem': target or {},
            },
        })
        return codec.Frame(opcode=spec['buy_op'], payload=out).pack()

    goods_map = _get_goods_map(shop_kind)
    cfg = goods_map.get(int(target['entry']))
    goods_entry = int(cfg['goods_entry']) if cfg else 704
    cost_type = int(cfg['cost_type']) if cfg else COST_TYPE_STONE
    rise_in_price = int(cfg['rise_in_price']) if cfg else 0
    actual_cost = int(target['cost'])

    if cost_type == COST_TYPE_GOLD:
        cur_gold = int(st.get('gold', 100000))
        if cur_gold < actual_cost:
            out = fastbuf_auto.encode_class(spec['buy_cls'], {
                'result': OP_NOT_ENOUGH_GOLD,
                'buyResult': {
                    'slot': int(target['slot']),
                    'shopEntry': int(target['entry']),
                    'buyCount': int(target['buyCount']),
                    'cardList': [],
                    'item': {'entry': goods_entry, 'num': 0, 'diff': 0},
                    'currency_info': _build_currency_info(st),
                    'shopItem': dict(target),
                },
            })
            return codec.Frame(opcode=spec['buy_op'], payload=out).pack()
        st['gold'] = cur_gold - actual_cost
    else:
        cur_stone = int(st.get('stone', 10000))
        if cur_stone < actual_cost:
            out = fastbuf_auto.encode_class(spec['buy_cls'], {
                'result': OP_NOT_ENOUGH_STONE,
                'buyResult': {
                    'slot': int(target['slot']),
                    'shopEntry': int(target['entry']),
                    'buyCount': int(target['buyCount']),
                    'cardList': [],
                    'item': {'entry': goods_entry, 'num': 0, 'diff': 0},
                    'currency_info': _build_currency_info(st),
                    'shopItem': dict(target),
                },
            })
            return codec.Frame(opcode=spec['buy_op'], payload=out).pack()
        st['stone'] = cur_stone - actual_cost

    stack = max(1, int(target.get('stackCount', 1)))
    target['buyCount'] = int(target.get('buyCount', 0)) + 1
    if rise_in_price > 0:
        target['cost'] = actual_cost + rise_in_price

    new_num = battle_data.add_item(goods_entry, stack, save=False)
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class(spec['buy_cls'], {
        'result': OP_OK,
        'buyResult': {
            'slot': int(target['slot']),
            'shopEntry': int(target['entry']),
            'buyCount': int(target['buyCount']),
            'cardList': [],
            'item': {'entry': goods_entry, 'num': new_num, 'diff': stack},
            'currency_info': _build_currency_info(st),
            'shopItem': dict(target),
        },
    })
    return codec.Frame(opcode=spec['buy_op'], payload=out).pack()


def _build_shop_refresh(shop_kind: str, payload: bytes) -> bytes:
    spec = _SHOP_SPECS[shop_kind]
    r = codec.FastBufReader(payload)
    _read_session(r)
    _use_ticket = r.bool() if len(payload) - r.pos >= 1 else False

    st = battle_data.PROGRESS_STATE
    shop = _ensure_shop(shop_kind, st)
    cur_count = int(shop.get('refreshCount', 0))
    cost_type, cost_value = _pick_refresh_cost(shop_kind, cur_count)

    if cost_type == COST_TYPE_GOLD:
        cur_gold = int(st.get('gold', 100000))
        if cur_gold < cost_value:
            out = fastbuf_auto.encode_class(spec['refresh_cls'], {
                'result': OP_NOT_ENOUGH_GOLD,
                'refreshCount': cur_count,
                'currencyInfo': _build_currency_info(st),
                'itemList': shop['items'],
                'ticket': {'entry': 0, 'num': 0, 'diff': 0},
            })
            return codec.Frame(opcode=spec['refresh_op'], payload=out).pack()
        st['gold'] = cur_gold - cost_value
    else:
        cur_stone = int(st.get('stone', 10000))
        if cur_stone < cost_value:
            out = fastbuf_auto.encode_class(spec['refresh_cls'], {
                'result': OP_NOT_ENOUGH_STONE,
                'refreshCount': cur_count,
                'currencyInfo': _build_currency_info(st),
                'itemList': shop['items'],
                'ticket': {'entry': 0, 'num': 0, 'diff': 0},
            })
            return codec.Frame(opcode=spec['refresh_op'], payload=out).pack()
        st['stone'] = cur_stone - cost_value

    shop['refreshCount'] = cur_count + 1
    shop['items'] = _generate_shop_items(shop_kind, int(st.get('level', 1)))
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class(spec['refresh_cls'], {
        'result': OP_OK,
        'refreshCount': int(shop['refreshCount']),
        'currencyInfo': _build_currency_info(st),
        'itemList': shop['items'],
        'ticket': {'entry': 0, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=spec['refresh_op'], payload=out).pack()


def _build_shop_fix(shop_kind: str, payload: bytes) -> bytes:
    spec = _SHOP_SPECS[shop_kind]
    r = codec.FastBufReader(payload)
    _read_session(r)
    _use_ticket = r.bool() if len(payload) - r.pos >= 1 else False

    st = battle_data.PROGRESS_STATE
    shop = _ensure_shop(shop_kind, st)
    cur_stone = int(st.get('stone', 10000))
    fix_cost = 680 if shop_kind == 'goblin' else 980

    if not shop.get('fixed'):
        if cur_stone < fix_cost:
            out = fastbuf_auto.encode_class(spec['fix_cls'], {
                'result': OP_NOT_ENOUGH_STONE,
                'stone': cur_stone,
                'ticket': {'entry': 0, 'num': 0, 'diff': 0},
            })
            return codec.Frame(opcode=spec['fix_op'], payload=out).pack()
        st['stone'] = cur_stone - fix_cost
        shop['fixed'] = True
        battle_data.save_progress(st)

    out = fastbuf_auto.encode_class(spec['fix_cls'], {
        'result': OP_OK,
        'stone': int(st.get('stone', 10000)),
        'ticket': {'entry': 0, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=spec['fix_op'], payload=out).pack()


def _build_open_shop_by_ticket(shop_kind: str, payload: bytes) -> bytes:
    spec = _SHOP_SPECS[shop_kind]
    r = codec.FastBufReader(payload)
    _read_session(r)

    st = battle_data.PROGRESS_STATE
    _ensure_shop(shop_kind, st)

    out = fastbuf_auto.encode_class(spec['ticket_cls'], {
        'result': OP_OK,
        'ticket': {'entry': 0, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=spec['ticket_op'], payload=out).pack()


def build_s2c_get_goblin_shop_info() -> bytes:
    return _build_shop_info('goblin')


def build_s2c_goblin_shop_buy(payload: bytes) -> bytes:
    return _build_shop_buy('goblin', payload)


def build_s2c_goblin_shop_refresh(payload: bytes) -> bytes:
    return _build_shop_refresh('goblin', payload)


def build_s2c_goblin_shop_fix(payload: bytes) -> bytes:
    return _build_shop_fix('goblin', payload)


def build_s2c_goblin_open_shop_by_ticket(payload: bytes) -> bytes:
    return _build_open_shop_by_ticket('goblin', payload)


def build_s2c_get_courage_shop_info() -> bytes:
    return _build_shop_info('courage')


def build_s2c_courage_shop_buy(payload: bytes) -> bytes:
    return _build_shop_buy('courage', payload)


def build_s2c_courage_shop_refresh(payload: bytes) -> bytes:
    return _build_shop_refresh('courage', payload)


def build_s2c_get_secret_shop_info() -> bytes:
    return _build_shop_info('secret')


def build_s2c_secret_shop_buy(payload: bytes) -> bytes:
    return _build_shop_buy('secret', payload)


def build_s2c_secret_shop_refresh(payload: bytes) -> bytes:
    return _build_shop_refresh('secret', payload)


def build_s2c_secret_shop_fix(payload: bytes) -> bytes:
    return _build_shop_fix('secret', payload)


def build_s2c_secret_open_shop_by_ticket(payload: bytes) -> bytes:
    return _build_open_shop_by_ticket('secret', payload)


_VIP_SHOP_CACHE: Optional[Dict[int, Dict[str, Any]]] = None
_FALLBACK_VIP_SHOP: List[Dict[str, Any]] = [
    {'entry': idx, 'max_buy_times': 2, 'rewards': [(1895, max(1, 10 - idx)), (1932, 200)], 'cost_type': COST_TYPE_STONE, 'cost_value': idx + 1}
    for idx in range(18)
]


def _get_vip_shop_map() -> Dict[int, Dict[str, Any]]:
    global _VIP_SHOP_CACHE
    if _VIP_SHOP_CACHE is None:
        cfg: Dict[int, Dict[str, Any]] = {}
        for c in _read_tsv_rows('vip_shop_config.tsv.bytes'):
            if len(c) < 8:
                continue
            entry = _to_int(c[0], -1)
            if entry < 0:
                continue
            item_ids = _split_ints(c[2])
            item_nums = _split_ints(c[3])
            rewards = [
                (iid, item_nums[i] if i < len(item_nums) else 1)
                for i, iid in enumerate(item_ids)
            ]
            cfg[entry] = {
                'entry': entry,
                'max_buy_times': max(1, _to_int(c[1], 1)),
                'rewards': rewards,
                'cost_type': _to_int(c[6], COST_TYPE_STONE),
                'cost_value': max(1, _to_int(c[7], 1)),
            }
        if not cfg:
            cfg = {x['entry']: dict(x) for x in _FALLBACK_VIP_SHOP}
        _VIP_SHOP_CACHE = cfg
    return _VIP_SHOP_CACHE


def _build_vip_shop_data_dict(st: Dict[str, Any]) -> Dict[str, Any]:
    bought = st.get('vipShopBought', {})
    cfg_map = _get_vip_shop_map()
    return {
        'items': [
            {'item_entry': entry, 'item_buy_count': int(bought.get(str(entry), 0))}
            for entry in sorted(cfg_map.keys())
        ]
    }


def build_s2c_vip_shop_data_rep() -> bytes:
    st = battle_data.PROGRESS_STATE
    out = fastbuf_auto.encode_class('S2C_VipShopDataRep', {
        'result': OP_OK,
        'data': _build_vip_shop_data_dict(st),
    })
    return codec.Frame(opcode=4151, payload=out).pack()


def build_s2c_vip_shop_buy(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    entry = r.i32() if len(payload) - r.pos >= 4 else 0

    st = battle_data.PROGRESS_STATE
    cfg = _get_vip_shop_map().get(entry)
    if cfg is None:
        out = fastbuf_auto.encode_class('S2C_VipShopBuy', {
            'result': OP_ERR,
            'entry': entry,
            'items': {'items': []},
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'data': _build_vip_shop_data_dict(st),
        })
        return codec.Frame(opcode=4153, payload=out).pack()

    bought = st.setdefault('vipShopBought', {})
    cur_buy = int(bought.get(str(entry), 0))
    if cur_buy >= int(cfg['max_buy_times']):
        out = fastbuf_auto.encode_class('S2C_VipShopBuy', {
            'result': OP_ERR,
            'entry': entry,
            'items': {'items': []},
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'data': _build_vip_shop_data_dict(st),
        })
        return codec.Frame(opcode=4153, payload=out).pack()

    cost_val = int(cfg['cost_value'])
    if int(cfg['cost_type']) == COST_TYPE_GOLD:
        cur_gold = int(st.get('gold', 100000))
        if cur_gold < cost_val:
            out = fastbuf_auto.encode_class('S2C_VipShopBuy', {
                'result': OP_NOT_ENOUGH_GOLD,
                'entry': entry,
                'items': {'items': []},
                'gold': cur_gold,
                'stone': int(st.get('stone', 10000)),
                'data': _build_vip_shop_data_dict(st),
            })
            return codec.Frame(opcode=4153, payload=out).pack()
        st['gold'] = cur_gold - cost_val
    else:
        cur_stone = int(st.get('stone', 10000))
        if cur_stone < cost_val:
            out = fastbuf_auto.encode_class('S2C_VipShopBuy', {
                'result': OP_NOT_ENOUGH_STONE,
                'entry': entry,
                'items': {'items': []},
                'gold': int(st.get('gold', 100000)),
                'stone': cur_stone,
                'data': _build_vip_shop_data_dict(st),
            })
            return codec.Frame(opcode=4153, payload=out).pack()
        st['stone'] = cur_stone - cost_val

    bought[str(entry)] = cur_buy + 1
    granted: List[Dict[str, int]] = []
    for iid, cnt in cfg['rewards']:
        new_num = battle_data.add_item(iid, cnt, save=False)
        granted.append({'entry': iid, 'num': new_num, 'diff': cnt})
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_VipShopBuy', {
        'result': OP_OK,
        'entry': entry,
        'items': {'items': granted},
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'data': _build_vip_shop_data_dict(st),
    })
    return codec.Frame(opcode=4153, payload=out).pack()


HANDLED_OPCODES = {
    # GoblinShop
    1351,  # C2S_GETGOBLINSHOPINFO
    1353,  # C2S_GOBLINSHOPBUY
    1361,  # C2S_GOBLINSHOPREFRESH
    1369,  # C2S_GOBLINSHOPFIX
    2304,  # C2S_GOBLINOPENSHOPBYTICKET
    # CourageShop
    307,   # C2S_GETCOURAGESHOPINFO
    309,   # C2S_COURAGESHOPBUY
    789,   # C2S_COURAGESHOPREFRESH
    # SecretShop
    1363,  # C2S_GETSECRETSHOPINFO
    1365,  # C2S_SECRETSHOPBUY
    1367,  # C2S_SECRETSHOPREFRESH
    1377,  # C2S_SECRETSHOPFIX
    2306,  # C2S_SECRETOPNSHOPBYTICKET
    # VipShop
    4150,  # C2S_VIPSHOPDATAREP
    4152,  # C2S_VIPSHOPBUY
}


def handle_shop_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    # GoblinShop
    if opcode == 1351:
        return build_s2c_get_goblin_shop_info()
    if opcode == 1353:
        return build_s2c_goblin_shop_buy(payload)
    if opcode == 1361:
        return build_s2c_goblin_shop_refresh(payload)
    if opcode == 1369:
        return build_s2c_goblin_shop_fix(payload)
    if opcode == 2304:
        return build_s2c_goblin_open_shop_by_ticket(payload)
    # CourageShop
    if opcode == 307:
        return build_s2c_get_courage_shop_info()
    if opcode == 309:
        return build_s2c_courage_shop_buy(payload)
    if opcode == 789:
        return build_s2c_courage_shop_refresh(payload)
    # SecretShop
    if opcode == 1363:
        return build_s2c_get_secret_shop_info()
    if opcode == 1365:
        return build_s2c_secret_shop_buy(payload)
    if opcode == 1367:
        return build_s2c_secret_shop_refresh(payload)
    if opcode == 1377:
        return build_s2c_secret_shop_fix(payload)
    if opcode == 2306:
        return build_s2c_secret_open_shop_by_ticket(payload)
    # VipShop
    if opcode == 4150:
        return build_s2c_vip_shop_data_rep()
    if opcode == 4152:
        return build_s2c_vip_shop_buy(payload)
    return None
