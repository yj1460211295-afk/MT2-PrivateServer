"""战令补充、副本扫荡/重置/自动战斗、礼包码/碎片兑换/货币商店协议处理模块。"""
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

_TSV_DIR = battle_data._TSV_DIR

OP_OK = 0
OP_ERR = 5
OP_NOT_ENOUGH_GOLD = 103
OP_NOT_ENOUGH_STONE = 104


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
        f.readline()
        for line in f:
            line = line.rstrip('\r\n')
            if not line:
                continue
            cols = line.split('\t')
            if cols and cols[0].strip().lstrip('-').isdigit():
                rows.append(cols)
    return rows


def _empty_battle_reward() -> Dict[str, Any]:
    return {
        'gold': 0,
        'exp': 0,
        'courage': 0,
        'monster_drop': [],
        'cards': [],
        'equips': [],
        'gems': [],
        'freetoy': 0,
        'paytoy': 0,
        'purpletoy': 0,
        'orangetoy': 0,
        'skillbook': 0,
        'superskillbook': 0,
        'wine': 0,
        'gold_key': 0,
        'silver_key': 0,
        'copper_key': 0,
        'need_add_drop_item': False,
        'stone': 0,
        'badge': 0,
        'dropMaterialList': [],
        'dropScrollList': [],
        'phyforce': 0,
        'present': [],
        'components': [],
        'eq': 0,
        'discovery_card': [],
        'items': [],
        'card_exp': 0,
        'outland_coin': 0,
        'add_flame_battle_coin': 0,
        'add_arena_ladder_score': 0,
        'add_contribution': 0,
        'add_lol_arena_score': 0,
        'exp_pool': 0,
        'cross_arena_score': 0,
        'add_championship_badge': 0,
        'pets': [],
        'addfmstone': 0,
        'addjjstone': 0,
        'soulmarks': [],
        'campwar_stone': 0,
        'guild_token': 0,
        'guild_golds': 0,
    }


def _read_session(r: codec.FastBufReader) -> None:
    r.i64()
    r.i32()
    r.i32()


def _read_dup_common(r: codec.FastBufReader) -> Dict[str, int]:
    return {
        'dupEntry': r.i32(),
        'dupType': r.i32(),
        'trenchEntry': r.i32(),
        'battleEntry': r.i32(),
        'stage': r.u8(),
        'grade': r.u8(),
    }


def _apply_player_exp(st: Dict[str, Any], add_exp: int) -> None:
    u_lv = int(st.get('level', 1))
    u_exp = int(st.get('exp', 0)) + max(0, add_exp)
    while u_lv < 99:
        need = battle_data.USER_LV_EXP.get(u_lv, u_lv * 10)
        if u_exp >= need:
            u_exp -= need
            u_lv += 1
            add_phy = battle_data.USER_PHY_TABLE.get(u_lv, {}).get('add', 14)
            st['phyForce'] = int(st.get('phyForce', 60)) + add_phy
        else:
            break
    st['level'] = u_lv
    st['exp'] = u_exp


# ---------------------------------------------------------------------------
# 静态配置表懒加载缓存
# ---------------------------------------------------------------------------
_WO_QUEST_CACHE: Optional[List[Dict[str, Any]]] = None
_WO_CONV_CACHE: Optional[List[Dict[str, Any]]] = None
_WO_PRICE_CACHE: Optional[List[Dict[str, Any]]] = None
_CURRENCY_SHOP_CACHE: Optional[List[Dict[str, Any]]] = None
_CARD_BLESS_CACHE: Optional[Dict[int, Dict[str, Any]]] = None


def _get_wo_quests() -> List[Dict[str, Any]]:
    global _WO_QUEST_CACHE
    if _WO_QUEST_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('battle_pass_quest_config.tsv.bytes'):
            if len(cols) >= 7 and _to_int(cols[2], 0) == 0:
                rows.append({
                    'entry': _to_int(cols[0]),
                    'questId': _to_int(cols[1]),
                    'parameters': max(1, _to_int(cols[5], 1)),
                    'score': max(10, _to_int(cols[6], 100)),
                })
        if not rows:
            rows = [
                {'entry': 0, 'questId': 0, 'parameters': 15, 'score': 100},
                {'entry': 1, 'questId': 1, 'parameters': 50, 'score': 150},
                {'entry': 2, 'questId': 2, 'parameters': 85, 'score': 200},
            ]
        _WO_QUEST_CACHE = rows
    return _WO_QUEST_CACHE


def _get_wo_conversions() -> List[Dict[str, Any]]:
    global _WO_CONV_CACHE
    if _WO_CONV_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('battle_pass_conversion_config.tsv.bytes'):
            if len(cols) >= 9 and _to_int(cols[1], 0) == 0:
                rows.append({
                    'entry': _to_int(cols[0]),
                    'collect_type': _to_int(cols[2], 4),
                    'collect_id': _to_int(cols[3], 3188),
                    'collect_count': max(1, _to_int(cols[4], 10)),
                    'del_after': _to_int(cols[5], 1) != 0,
                    'reward_item': _to_int(cols[6], 2619),
                    'reward_num': max(1, _to_int(cols[7], 1)),
                    'limit': max(1, _to_int(cols[8], 1)),
                })
        if not rows:
            rows = [
                {
                    'entry': 0, 'collect_type': 4, 'collect_id': 3188,
                    'collect_count': 10, 'del_after': True,
                    'reward_item': 2619, 'reward_num': 5, 'limit': 2,
                }
            ]
        _WO_CONV_CACHE = rows
    return _WO_CONV_CACHE


def _get_wo_prices() -> List[Dict[str, Any]]:
    global _WO_PRICE_CACHE
    if _WO_PRICE_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('battle_pass_price_config.tsv.bytes'):
            if len(cols) >= 7 and _to_int(cols[1], 0) == 0:
                rows.append({
                    'entry': _to_int(cols[0]),
                    'bp_type': _to_int(cols[2], 1),
                    'pay_type': _to_int(cols[3], 1),
                    'price': _to_int(cols[4], 300),
                    'buy_exp': _to_int(cols[6], 0),
                })
        _WO_PRICE_CACHE = rows
    return _WO_PRICE_CACHE


def _get_currency_shop_goods() -> List[Dict[str, Any]]:
    global _CURRENCY_SHOP_CACHE
    if _CURRENCY_SHOP_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('currency_shop_config.tsv.bytes'):
            if len(cols) >= 10:
                rows.append({
                    'entry': _to_int(cols[0]),
                    'goods_type': _to_int(cols[1], 2),
                    'goods_entry': _to_int(cols[2], 701),
                    'stack': max(1, _to_int(cols[4], 1)),
                    'limit': max(1, _to_int(cols[6], 1)),
                    'cost_type': _to_int(cols[8], 8),
                    'cost_value': max(1, _to_int(cols[9], 100)),
                })
            if len(rows) >= 8:
                break
        if not rows:
            rows = [
                {'entry': 0, 'goods_type': 2, 'goods_entry': 771, 'stack': 1, 'limit': 1, 'cost_type': 8, 'cost_value': 100},
                {'entry': 1, 'goods_type': 2, 'goods_entry': 701, 'stack': 5, 'limit': 3, 'cost_type': 8, 'cost_value': 50},
            ]
        _CURRENCY_SHOP_CACHE = rows
    return _CURRENCY_SHOP_CACHE


def _get_card_bless_configs() -> Dict[int, Dict[str, Any]]:
    global _CARD_BLESS_CACHE
    if _CARD_BLESS_CACHE is None:
        cache: Dict[int, Dict[str, Any]] = {}
        for cols in _read_tsv_rows('card_bless_config.tsv.bytes'):
            if len(cols) >= 4:
                eid = _to_int(cols[0], -1)
                if eid < 0:
                    continue
                chips: List[Tuple[int, int]] = []
                for seg in cols[3].split(','):
                    parts = seg.strip().split('|')
                    if len(parts) >= 2:
                        ce = _to_int(parts[0], -1)
                        cc = max(1, _to_int(parts[1], 40))
                        if ce >= 0:
                            chips.append((ce, cc))
                cache[eid] = {
                    'entry': eid,
                    'card_entry': _to_int(cols[1], 0),
                    'chips': chips or [(710, 40)],
                }
        _CARD_BLESS_CACHE = cache
    return _CARD_BLESS_CACHE


# ---------------------------------------------------------------------------
# 1. WarOrder 补充端点 (8个)
# ---------------------------------------------------------------------------
def build_s2c_pay_stone_war_order(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    st = battle_data.PROGRESS_STATE
    cost = 300
    for p in _get_wo_prices():
        if p['pay_type'] == 1:
            cost = max(0, p['price'])
            break
    stone = int(st.get('stone', 10000))
    if int(st.get('warOrderStoneState', 0)) != 1:
        if stone < cost:
            out = fastbuf_auto.encode_class('S2C_PayStoneWarOrder', {
                'result': OP_NOT_ENOUGH_STONE,
                'stone': stone,
                'totalScore': int(st.get('warOrderScore', 500)),
            })
            return codec.Frame(opcode=4681, payload=out).pack()
        stone -= cost
        st['stone'] = stone
        st['warOrderStoneState'] = 1
        battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_PayStoneWarOrder', {
        'result': OP_OK,
        'stone': int(st.get('stone', 10000)),
        'totalScore': int(st.get('warOrderScore', 500)),
    })
    return codec.Frame(opcode=4681, payload=out).pack()


_WO_BUY_CFG_CACHE: Optional[Dict[int, Dict[str, int]]] = None
_WO_MAX_TIMES_CACHE: Optional[Dict[str, int]] = None


def _get_wo_buy_configs() -> Dict[int, Dict[str, int]]:
    global _WO_BUY_CFG_CACHE
    if _WO_BUY_CFG_CACHE is None:
        cfg: Dict[int, Dict[str, int]] = {}
        for cols in _read_tsv_rows('battle_pass_buy_config.tsv.bytes'):
            if len(cols) >= 5 and _to_int(cols[1], -1) == 0:
                order = _to_int(cols[2], 0)
                cfg[order] = {
                    'exp': max(100, _to_int(cols[3], 100)),
                    'price': max(0, _to_int(cols[4], 500)),
                }
        if not cfg:
            cfg = {
                0: {'exp': 100, 'price': 500},
                1: {'exp': 500, 'price': 2400},
                2: {'exp': 1000, 'price': 4500},
            }
        _WO_BUY_CFG_CACHE = cfg
    return _WO_BUY_CFG_CACHE


def _get_wo_max_buy_times() -> Dict[str, int]:
    global _WO_MAX_TIMES_CACHE
    if _WO_MAX_TIMES_CACHE is None:
        limits = {'first': 10, 'second': 6, 'third': 6}
        for cols in _read_tsv_rows('battle_pass_variable_config.tsv.bytes'):
            if len(cols) >= 6:
                limits = {
                    'first': max(0, _to_int(cols[3], 10)),
                    'second': max(0, _to_int(cols[4], 6)),
                    'third': max(0, _to_int(cols[5], 6)),
                }
                break
        _WO_MAX_TIMES_CACHE = limits
    return _WO_MAX_TIMES_CACHE


def build_s2c_buy_war_order_level(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    index = r.i32()
    st = battle_data.PROGRESS_STATE
    buy_cfg = _get_wo_buy_configs().get(index, {'exp': 100, 'price': 500})
    add_exp = buy_cfg['exp']
    cost = buy_cfg['price']
    stone = int(st.get('stone', 10000))
    counts = st.setdefault('warOrderBuyLevelCounts', {'first': 0, 'second': 0, 'third': 0})
    limits = _get_wo_max_buy_times()
    slot_key = {0: 'first', 1: 'second', 2: 'third'}.get(index, 'first')

    def _rem(k: str) -> int:
        return max(0, limits[k] - int(counts.get(k, 0)))

    if _rem(slot_key) <= 0:
        out = fastbuf_auto.encode_class('S2C_BuyWarOrderLevel', {
            'result': 12386,  # OpResult_WarOrder_PayStone_Have_No_Times
            'stone': stone,
            'totalScore': int(st.get('warOrderScore', 500)),
            'firstTimes': _rem('first'),
            'secondTimes': _rem('second'),
            'thirdTimes': _rem('third'),
        })
        return codec.Frame(opcode=4689, payload=out).pack()

    if stone < cost:
        out = fastbuf_auto.encode_class('S2C_BuyWarOrderLevel', {
            'result': OP_NOT_ENOUGH_STONE,
            'stone': stone,
            'totalScore': int(st.get('warOrderScore', 500)),
            'firstTimes': _rem('first'),
            'secondTimes': _rem('second'),
            'thirdTimes': _rem('third'),
        })
        return codec.Frame(opcode=4689, payload=out).pack()

    st['stone'] = stone - cost
    st['warOrderScore'] = int(st.get('warOrderScore', 500)) + add_exp
    counts[slot_key] = int(counts.get(slot_key, 0)) + 1
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_BuyWarOrderLevel', {
        'result': OP_OK,
        'stone': int(st['stone']),
        'totalScore': int(st['warOrderScore']),
        'firstTimes': _rem('first'),
        'secondTimes': _rem('second'),
        'thirdTimes': _rem('third'),
    })
    return codec.Frame(opcode=4689, payload=out).pack()


def _claim_war_order_quest(quest_id: int) -> int:
    st = battle_data.PROGRESS_STATE
    claimed = st.setdefault('warOrderQuestClaimed', {})
    if not claimed.get(str(quest_id)):
        add_score = 100
        for q in _get_wo_quests():
            if q['questId'] == quest_id:
                add_score = q['score']
                break
        claimed[str(quest_id)] = True
        st['warOrderScore'] = int(st.get('warOrderScore', 500)) + add_score
        battle_data.save_progress(st)
    return int(st.get('warOrderScore', 500))


def build_s2c_get_quest_war_order_score(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    quest_id = r.i32()
    total_score = _claim_war_order_quest(quest_id)
    out = fastbuf_auto.encode_class('S2C_GetQuestWarOrderScore', {
        'result': OP_OK,
        'totalScore': total_score,
    })
    return codec.Frame(opcode=4691, payload=out).pack()


def build_s2c_get_war_order_quest_lists() -> bytes:
    st = battle_data.PROGRESS_STATE
    claimed = st.get('warOrderQuestClaimed', {})
    quest_items = [
        {
            'questId': q['questId'],
            'process': q['parameters'],
            'isFinished': 1,
            'isGot': 1 if claimed.get(str(q['questId'])) else 0,
        }
        for q in _get_wo_quests()
    ]
    out = fastbuf_auto.encode_class('S2C_GetWarOrderQuestLists', {
        'result': OP_OK,
        'questItems': quest_items,
    })
    return codec.Frame(opcode=4693, payload=out).pack()


def build_s2c_get_war_order_quest_score(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    quest_id = r.i32()
    total_score = _claim_war_order_quest(quest_id)
    out = fastbuf_auto.encode_class('S2C_GetWarOrderQuestScore', {
        'result': OP_OK,
        'totalScore': total_score,
    })
    return codec.Frame(opcode=4695, payload=out).pack()


def _unlock_war_order_paid() -> None:
    st = battle_data.PROGRESS_STATE
    if int(st.get('warOrderPayState', 0)) != 1:
        st['warOrderPayState'] = 1
        st['warOrderScore'] = int(st.get('warOrderScore', 500)) + 200
        battle_data.save_progress(st)


def build_s2c_pay_money_war_order(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    _pay_token = r.string()
    _unlock_war_order_paid()
    st = battle_data.PROGRESS_STATE
    out = fastbuf_auto.encode_class('S2C_PayMoneyWarOrder', {
        'result': OP_OK,
        'totalScore': int(st.get('warOrderScore', 500)),
    })
    return codec.Frame(opcode=4697, payload=out).pack()


def on_pay_war_order_settled(goods_id: str, _buy_count: int = 1) -> None:
    """当直购商品为战令(locojoy.*zhanling*)时，自动解锁豪华战令并加积分。"""
    if 'zhanling' in goods_id:
        _unlock_war_order_paid()


battle_data.set_pay_settled_callback(on_pay_war_order_settled)


def _build_wo_shop_items(bought: Dict[str, int]) -> List[Dict[str, int]]:
    return [
        {
            'war_order_shop_entry': c['entry'],
            'war_order_shop_count': int(bought.get(str(c['entry']), 0)),
        }
        for c in _get_wo_conversions()
    ]


def build_s2c_req_war_order_shop_info() -> bytes:
    st = battle_data.PROGRESS_STATE
    bought = st.get('warOrderShopBought', {})
    token_count = int(st.get('items', {}).get('3188', 0))
    out = fastbuf_auto.encode_class('S2C_ReqWarOrderShopInfo', {
        'result': OP_OK,
        'shopInfo': _build_wo_shop_items(bought),
        'count': token_count,
    })
    return codec.Frame(opcode=4917, payload=out).pack()


def build_s2c_req_war_order_exchange(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    index = r.i32()
    st = battle_data.PROGRESS_STATE
    bought = st.setdefault('warOrderShopBought', {})
    cfg = None
    for c in _get_wo_conversions():
        if c['entry'] == index:
            cfg = c
            break

    if cfg is None:
        out = fastbuf_auto.encode_class('S2C_ReqWarOrderExchange', {
            'result': OP_ERR,
            'index': index,
            'rewards': _empty_battle_reward(),
            'shopInfo': _build_wo_shop_items(bought),
            'items': [],
        })
        return codec.Frame(opcode=4915, payload=out).pack()

    cur_cnt = int(bought.get(str(index), 0))
    if cur_cnt >= cfg['limit']:
        out = fastbuf_auto.encode_class('S2C_ReqWarOrderExchange', {
            'result': OP_ERR,
            'index': index,
            'rewards': _empty_battle_reward(),
            'shopInfo': _build_wo_shop_items(bought),
            'items': [],
        })
        return codec.Frame(opcode=4915, payload=out).pack()

    changed_items: List[Dict[str, int]] = []
    if cfg['del_after'] and cfg['collect_type'] == 4 and cfg['collect_id'] > 0:
        cur_mat = int(st.get('items', {}).get(str(cfg['collect_id']), 0))
        if cur_mat < cfg['collect_count']:
            out = fastbuf_auto.encode_class('S2C_ReqWarOrderExchange', {
                'result': OP_ERR,
                'index': index,
                'rewards': _empty_battle_reward(),
                'shopInfo': _build_wo_shop_items(bought),
                'items': [],
            })
            return codec.Frame(opcode=4915, payload=out).pack()
        new_mat = battle_data.consume_item(cfg['collect_id'], cfg['collect_count'], save=False)
        changed_items.append({'entry': cfg['collect_id'], 'num': new_mat, 'diff': -cfg['collect_count']})

    bought[str(index)] = cur_cnt + 1
    new_rew = battle_data.add_item(cfg['reward_item'], cfg['reward_num'], save=False)
    rew_item = {'entry': cfg['reward_item'], 'num': new_rew, 'diff': cfg['reward_num']}
    changed_items.append(rew_item)
    battle_data.save_progress(st)

    br = _empty_battle_reward()
    br['items'] = [rew_item]
    br['need_add_drop_item'] = True

    out = fastbuf_auto.encode_class('S2C_ReqWarOrderExchange', {
        'result': OP_OK,
        'index': index,
        'rewards': br,
        'shopInfo': _build_wo_shop_items(bought),
        'items': changed_items,
    })
    return codec.Frame(opcode=4915, payload=out).pack()


# ---------------------------------------------------------------------------
# 2. Duplicate Sweep / Reset / Extra 端点 (10个)
# ---------------------------------------------------------------------------
def build_s2c_duplicate_forward(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    cnt_cards = r.i16()
    for _ in range(max(0, cnt_cards)):
        r.i64()
    cnt_relive = r.i16()
    for _ in range(max(0, cnt_relive)):
        r.i64()
    _is_reconnect = r.bool()
    _dragon_assist = r.i16()
    stage = r.i16()

    st = battle_data.PROGRESS_STATE
    st['gold'] = int(st.get('gold', 100000)) + 150
    battle_data.save_progress(st)

    br = _empty_battle_reward()
    br['gold'] = 150
    br['exp'] = 10
    br['need_add_drop_item'] = True

    out = fastbuf_auto.encode_class('S2C_DuplicateForward', {
        'result': OP_OK,
        'isPass': True,
        'isEnd': True,
        'dupData': {'dupEntry': 0, 'dupType': 0, 'trenchEntry': 0, 'battleEntry': 0, 'stage': stage, 'grade': 3},
        'phyForce': int(st.get('phyForce', 120)),
        'gold': int(st['gold']),
        'stone': int(st.get('stone', 10000)),
        'reward': br,
    })
    return codec.Frame(opcode=80, payload=out).pack()


def build_s2c_get_duplicate_reward_info() -> bytes:
    st = battle_data.PROGRESS_STATE
    picked = st.get('dupStarRewards', {})
    reward_list = []
    for dup_entry in sorted(battle_data.DUP_CHAPTER_TRENCHES.keys()):
        entry_info = picked.get(str(dup_entry), {})
        reward_list.append({
            'duplicateEntry': dup_entry,
            'normalStar': list(entry_info.get('normal', [])),
            'eliteStar': list(entry_info.get('elite', [])),
            'nightMareStar': list(entry_info.get('nightmare', [])),
        })
    out = fastbuf_auto.encode_class('S2C_GetDuplicateRewardInfo', {
        'result': OP_OK,
        'rewardInfoList': reward_list,
    })
    return codec.Frame(opcode=786, payload=out).pack()


def build_s2c_duplicate_smash(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    dup_data = _read_dup_common(r)
    times = max(1, min(50, r.i32()))
    use_ticket = r.bool()
    double_exp = r.bool()

    st = battle_data.PROGRESS_STATE
    trench = int(dup_data.get('trenchEntry', 0))
    dup_type = int(dup_data.get('dupType', 0))
    if dup_type == 1:
        battle_data.ensure_elite_daily_state(st)
        st.setdefault('elitePassed', {})[str(trench)] = max(3, int(st.get('elitePassed', {}).get(str(trench), 0)))
        if trench + 1 > int(st.get('eliteProgress', 0)):
            st['eliteProgress'] = trench + 1
        battle_data.consume_elite_trench_times(trench, times, st)
        phy_unit = 12
    else:
        st.setdefault('passed', {})[str(trench)] = max(3, int(st.get('passed', {}).get(str(trench), 0)))
        phy_unit = 6

    phy = int(st.get('phyForce', 120))
    cost_phy = min(phy, phy_unit * times)
    st['phyForce'] = max(0, phy - cost_phy)

    exp_mult = 2 if double_exp else 1
    per_gold = 200
    per_exp = 16 * exp_mult
    st['gold'] = int(st.get('gold', 100000)) + per_gold * times
    _apply_player_exp(st, per_exp * times)

    ticket_item = {'entry': 936, 'num': int(st.get('items', {}).get('936', 0)), 'diff': 0}
    if use_ticket and int(st.get('items', {}).get('936', 0)) >= times:
        new_t = battle_data.consume_item(936, times, save=False)
        ticket_item = {'entry': 936, 'num': new_t, 'diff': -times}

    rewards_list = []
    for _ in range(times):
        dropped_ids = battle_data.roll_trench_drop_items(dup_type, trench)
        drop_items = []
        for eid in dropped_ids:
            new_num = battle_data.add_item(eid, 1, save=False)
            drop_items.append({'entry': eid, 'num': new_num, 'diff': 1})
        br = _empty_battle_reward()
        br['gold'] = per_gold
        br['exp'] = per_exp
        br['card_exp'] = 30
        br['items'] = drop_items
        br['need_add_drop_item'] = True
        rewards_list.append(br)

    battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_DuplicateSmash', {
        'result': OP_OK,
        'dupData': dup_data,
        'times': times,
        'reward': rewards_list,
        'more_reward': _empty_battle_reward(),
        'phyForce': int(st['phyForce']),
        'gold': int(st['gold']),
        'stone': int(st.get('stone', 10000)),
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'ticket': ticket_item,
    })
    return codec.Frame(opcode=896, payload=out).pack()


def build_s2c_duplicate_buy_times_req(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    dup_data = _read_dup_common(r)
    times = max(1, r.i32())
    _use_ticket = r.bool()

    st = battle_data.PROGRESS_STATE
    cost = times * 20
    stone = int(st.get('stone', 10000))
    if stone < cost:
        out = fastbuf_auto.encode_class('S2C_DuplicateBuyTimesReq', {
            'result': OP_NOT_ENOUGH_STONE,
            'dupData': dup_data,
            'times': 0,
            'stone': stone,
        })
        return codec.Frame(opcode=1056, payload=out).pack()

    st['stone'] = stone - cost
    battle_data.ensure_elite_daily_state(st)
    trench = str(dup_data.get('trenchEntry', 0))
    buy_map = st.setdefault('dupBuyTimes', {})
    buy_map[trench] = int(buy_map.get(trench, 0)) + times
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_DuplicateBuyTimesReq', {
        'result': OP_OK,
        'dupData': dup_data,
        'times': buy_map[trench],
        'stone': int(st['stone']),
    })
    return codec.Frame(opcode=1056, payload=out).pack()


def build_s2c_duplicate_buy_smash_times_req() -> bytes:
    st = battle_data.PROGRESS_STATE
    cost = 20
    stone = int(st.get('stone', 10000))
    if stone < cost:
        out = fastbuf_auto.encode_class('S2C_DuplicateBuySmashTimesReq', {
            'result': OP_NOT_ENOUGH_STONE,
            'stone': stone,
        })
        return codec.Frame(opcode=1080, payload=out).pack()

    st['stone'] = stone - cost
    new_num = battle_data.add_item(1200, 10, save=False)
    st['dupSmashBuyTimes'] = int(st.get('dupSmashBuyTimes', 0)) + 1
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_DuplicateBuySmashTimesReq', {
        'result': OP_OK,
        'item': {'entry': 1200, 'num': new_num, 'diff': 10},
        'stone': int(st['stone']),
    })
    return codec.Frame(opcode=1080, payload=out).pack()


def build_s2c_auto_duplicate_begin(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    dup_data = _read_dup_common(r)
    cnt = r.i16()
    card_ids = [r.i64() for _ in range(max(0, cnt))]
    if not card_ids:
        card_ids = [1001, 1002, 1003, 1004]
    combat_resp = battle_data.build_s2c_duplicate_combat({
        'dupData': dup_data,
        'cardPosList': card_ids,
    })
    # 复用 build_s2c_duplicate_combat 生成的 combat_data，直接按 S2C_AutoDuplicateBegin 打包
    attacker_actors = [battle_data._make_hero_actor(cid) for cid in card_ids]
    trench_id = int(dup_data.get('trenchEntry', 0))
    trench_cfg = battle_data.TRENCH_MONSTERS.get(trench_id)
    if trench_cfg:
        wave_cnt = trench_cfg['waves']
        specs = trench_cfg['monsters']
    else:
        wave_cnt = 1
        specs = [
            {'entry': 4, 'hp': 200, 'attack': 18, 'normalSkills': [162], 'defaultSkill': 162, 'activeSkill': -1},
        ]
    wave = {
        'actor': [
            battle_data._make_monster_actor(
                m['entry'], m['hp'], m['attack'],
                m.get('normalSkills'), m.get('defaultSkill', 162), m.get('activeSkill', -1),
                m.get('physicsDefence', 10), m.get('spellDefence', 10),
                m.get('critRate', 500), m.get('critDmg', 15000), m.get('hitRate', 9000),
                m.get('level', 1),
            )
            for m in specs
        ]
    }
    _ = combat_resp
    out = fastbuf_auto.encode_class('S2C_AutoDuplicateBegin', {
        'result': OP_OK,
        'dupData': dup_data,
        'combat_data': {
            'seed': 12345,
            'attacker': {'actor': attacker_actors},
            'defenderList': [wave for _ in range(wave_cnt)],
        },
    })
    return codec.Frame(opcode=1891, payload=out).pack()


def build_s2c_auto_duplicate_end(payload: bytes) -> bytes:
    end_req = battle_data.decode_c2s_duplicate_end(payload)
    is_pass = bool(end_req.get('result', True))
    st = battle_data.PROGRESS_STATE
    if is_pass:
        st['gold'] = int(st.get('gold', 100000)) + 200
        _apply_player_exp(st, 16)
        battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_AutoDuplicateEnd', {
        'result': OP_OK,
        'dupData': {'dupEntry': 0, 'dupType': 0, 'trenchEntry': 0, 'battleEntry': 0, 'stage': 0, 'grade': 3 if is_pass else 0},
        'is_pass': is_pass,
    })
    return codec.Frame(opcode=1893, payload=out).pack()


def build_s2c_smash_dup_combat(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    dup_data = _read_dup_common(r)
    smash_count = max(1, min(50, r.i32()))

    st = battle_data.PROGRESS_STATE
    trench = str(dup_data.get('trenchEntry', 0))
    enter_map = st.setdefault('smashDupEnterTimes', {})
    enter_map[trench] = int(enter_map.get(trench, 0)) + smash_count

    st['gold'] = int(st.get('gold', 100000)) + 250 * smash_count
    _apply_player_exp(st, 15 * smash_count)
    battle_data.save_progress(st)

    rewards = []
    for _ in range(smash_count):
        br = _empty_battle_reward()
        br['gold'] = 250
        br['exp'] = 15
        br['need_add_drop_item'] = True
        rewards.append(br)

    out = fastbuf_auto.encode_class('S2C_SmashDupCombat', {
        'result': OP_OK,
        'dupData': dup_data,
        'reward': rewards,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'phyForce': int(st.get('phyForce', 120)),
        'enterTimes': int(enter_map[trench]),
    })
    return codec.Frame(opcode=2311, payload=out).pack()


def build_s2c_smash_dup_condition(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    dup_data = _read_dup_common(r)

    st = battle_data.PROGRESS_STATE
    trench = str(dup_data.get('trenchEntry', 0))
    enter_times = int(st.get('smashDupEnterTimes', {}).get(trench, 0))

    out = fastbuf_auto.encode_class('S2C_SmashDupCondition', {
        'result': OP_OK,
        'dupData': dup_data,
        'star': 3,
        'enterTimes': enter_times,
    })
    return codec.Frame(opcode=2313, payload=out).pack()


# ---------------------------------------------------------------------------
# 3. Gift / Exchange / Shop 端点 (6个)
# ---------------------------------------------------------------------------
def build_s2c_pick_gift(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    gift_code = r.string().strip()

    st = battle_data.PROGRESS_STATE
    picked = st.setdefault('pickedGifts', {})
    if not gift_code or picked.get(gift_code):
        out = fastbuf_auto.encode_class('S2C_PickGift', {
            'result': OP_ERR,
            'giftCode': gift_code,
            'pickCode': '',
        })
        return codec.Frame(opcode=818, payload=out).pack()

    picked[gift_code] = int(time.time())
    st['gold'] = int(st.get('gold', 100000)) + 50000
    st['stone'] = int(st.get('stone', 10000)) + 500
    new_num = battle_data.add_item(2422, 1, save=False)
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_PickGift', {
        'result': OP_OK,
        'giftCode': gift_code,
        'pickCode': gift_code,
        'rewardInfo': {
            'gold': 50000,
            'stone': 500,
            'itemList': [{'entry': 2422, 'num': new_num, 'diff': 1}],
        },
    })
    return codec.Frame(opcode=818, payload=out).pack()


def build_s2c_exchange_card_chip(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    card_chip_index = r.i32()
    bless_entry = r.i32()
    exchange_num = max(1, r.i32())
    card_id = r.i64()

    st = battle_data.PROGRESS_STATE
    bless_map = st.setdefault('cardBless', {})
    cfg = _get_card_bless_configs().get(bless_entry)
    chips_cfg = cfg['chips'] if cfg else [(710, 40), (706, 40)]

    bstate = bless_map.setdefault(str(bless_entry), {
        'chips': {str(ce): 0 for ce, _ in chips_cfg},
        'hasActivite': False,
    })
    target_ce = chips_cfg[card_chip_index][0] if 0 <= card_chip_index < len(chips_cfg) else chips_cfg[0][0]
    bstate['chips'][str(target_ce)] = int(bstate['chips'].get(str(target_ce), 0)) + exchange_num

    # 若背包中存在该碎片则扣减对应数量，否则按万能进度累加
    cur_item = int(st.get('items', {}).get(str(target_ce), 0))
    if cur_item >= exchange_num:
        new_item = battle_data.consume_item(target_ce, exchange_num, save=False)
        ex_item = {'entry': target_ce, 'num': new_item, 'diff': -exchange_num}
    else:
        ex_item = {'entry': target_ce, 'num': cur_item, 'diff': 0}

    chip_list = []
    all_full = True
    for ce, need_cnt in chips_cfg:
        prog = int(bstate['chips'].get(str(ce), 0))
        if prog < need_cnt:
            all_full = False
        chip_list.append({
            'cardchip_entry': ce,
            'cardchip_cost_count': need_cnt,
            'progress': prog,
        })
    bstate['hasActivite'] = all_full
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_ExchangeCardChip', {
        'result': OP_OK,
        'card_chip_index': card_chip_index,
        'bless_entry': bless_entry,
        'exchange_item': ex_item,
        'cardblessinfo': {
            'bless_entry': bless_entry,
            'cardchip_list': chip_list,
            'hasActivite': bool(bstate['hasActivite']),
        },
        'card_id': card_id,
    })
    return codec.Frame(opcode=5014, payload=out).pack()


def build_s2c_get_shop_status_info() -> bytes:
    now = int(time.time())
    st = battle_data.PROGRESS_STATE
    goblin_fixed = bool(st.get('goblinShop', {}).get('fixed', False))
    secret_fixed = bool(st.get('secretShop', {}).get('fixed', False))
    out = fastbuf_auto.encode_class('S2C_GetShopStatusInfo', {
        'result': OP_OK,
        'goblinShopOpenTime': now - 60,
        'goblinShopDuration': -1 if goblin_fixed else 86400,
        'secretShopOpenTime': now - 60,
        'secretShopDuration': -1 if secret_fixed else 86400,
    })
    return codec.Frame(opcode=2185, payload=out).pack()


def _ensure_currency_shop_items(st: Dict[str, Any]) -> List[Dict[str, int]]:
    shop = st.setdefault('currencyShop', {})
    items = shop.get('items')
    if not items:
        goods = _get_currency_shop_goods()
        items = [
            {
                'slot': idx,
                'entry': g['entry'],
                'stackCount': g['stack'],
                'buyCount': 0,
                'cost': g['cost_value'],
                'buyLimit': g['limit'],
            }
            for idx, g in enumerate(goods)
        ]
        shop['items'] = items
        shop.setdefault('refreshCount', 0)
        battle_data.save_progress(st)
    return items


def build_s2c_get_currency_shop_info() -> bytes:
    st = battle_data.PROGRESS_STATE
    items = _ensure_currency_shop_items(st)
    out = fastbuf_auto.encode_class('S2C_GetCurrencyShopInfo', {
        'result': OP_OK,
        'itemList': items,
    })
    return codec.Frame(opcode=2131, payload=out).pack()


def _build_currency_info(st: Dict[str, Any]) -> Dict[str, int]:
    return {
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'currency': int(st.get('currencyCoin', 5000)),
    }


def build_s2c_currency_shop_buy(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    slot = r.i32()
    shop_entry = r.i32()
    _cost = r.i32()

    st = battle_data.PROGRESS_STATE
    items = _ensure_currency_shop_items(st)
    target = None
    for it in items:
        if it['slot'] == slot or it['entry'] == shop_entry:
            target = it
            break

    if target is None or int(target['buyCount']) >= int(target['buyLimit']):
        out = fastbuf_auto.encode_class('S2C_CurrencyShopBuy', {
            'result': OP_ERR,
            'buyResult': {
                'slot': slot,
                'shopEntry': shop_entry,
                'buyCount': int(target['buyCount']) if target else 0,
                'currency_info': _build_currency_info(st),
                'shopItem': target or {},
            },
        })
        return codec.Frame(opcode=2133, payload=out).pack()

    goods_cfg = None
    for g in _get_currency_shop_goods():
        if g['entry'] == target['entry']:
            goods_cfg = g
            break
    goods_entry = goods_cfg['goods_entry'] if goods_cfg else 701
    cost_val = int(target['cost'])
    stone = int(st.get('stone', 10000))
    if stone < cost_val:
        out = fastbuf_auto.encode_class('S2C_CurrencyShopBuy', {
            'result': OP_NOT_ENOUGH_STONE,
            'buyResult': {
                'slot': slot,
                'shopEntry': target['entry'],
                'buyCount': int(target['buyCount']),
                'currency_info': _build_currency_info(st),
                'shopItem': target,
            },
        })
        return codec.Frame(opcode=2133, payload=out).pack()

    st['stone'] = stone - cost_val
    target['buyCount'] = int(target['buyCount']) + 1
    new_num = battle_data.add_item(goods_entry, int(target['stackCount']), save=False)
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_CurrencyShopBuy', {
        'result': OP_OK,
        'buyResult': {
            'slot': target['slot'],
            'shopEntry': target['entry'],
            'buyCount': int(target['buyCount']),
            'item': {'entry': goods_entry, 'num': new_num, 'diff': int(target['stackCount'])},
            'currency_info': _build_currency_info(st),
            'shopItem': target,
        },
    })
    return codec.Frame(opcode=2133, payload=out).pack()


def build_s2c_currency_shop_refresh(payload: bytes) -> bytes:
    r = codec.FastBufReader(payload)
    _read_session(r)
    _use_ticket = r.bool()

    st = battle_data.PROGRESS_STATE
    stone = int(st.get('stone', 10000))
    if stone < 20:
        items = _ensure_currency_shop_items(st)
        out = fastbuf_auto.encode_class('S2C_CurrencyShopRefresh', {
            'result': OP_NOT_ENOUGH_STONE,
            'refreshCount': int(st.get('currencyShop', {}).get('refreshCount', 0)),
            'currencyInfo': _build_currency_info(st),
            'itemList': items,
        })
        return codec.Frame(opcode=2135, payload=out).pack()

    st['stone'] = stone - 20
    shop = st.setdefault('currencyShop', {})
    shop['refreshCount'] = int(shop.get('refreshCount', 0)) + 1
    shop['items'] = []
    items = _ensure_currency_shop_items(st)

    out = fastbuf_auto.encode_class('S2C_CurrencyShopRefresh', {
        'result': OP_OK,
        'refreshCount': int(shop['refreshCount']),
        'currencyInfo': _build_currency_info(st),
        'itemList': items,
    })
    return codec.Frame(opcode=2135, payload=out).pack()


# ---------------------------------------------------------------------------
# 统一分发入口
# ---------------------------------------------------------------------------
HANDLED_OPCODES = {
    # WarOrder 补充
    4680,  # C2S_PAYSTONEWARORDER
    4688,  # C2S_BUYWARORDERLEVEL
    4690,  # C2S_GETQUESTWARORDERSCORE
    4692,  # C2S_GETWARORDERQUESTLISTS
    4694,  # C2S_GETWARORDERQUESTSCORE
    4696,  # C2S_PAYMONEYWARORDER
    4914,  # C2S_REQWARORDEREXCHANGE
    4916,  # C2S_REQWARORDERSHOPINFO
    # Duplicate 扫荡/重置/自动战斗
    73,    # C2S_DUPLICATEFORWARD
    785,   # C2S_GETDUPLICATEREWARDINFO
    889,   # C2S_DUPLICATESMASH
    1049,  # C2S_DUPLICATEBUYTIMESREQ
    1079,  # C2S_DUPLICATEBUYSMASHTIMESREQ
    1890,  # C2S_AUTODUPLICATEBEGIN
    1892,  # C2S_AUTODUPLICATEEND
    2310,  # C2S_SMASHDUPCOMBAT
    2312,  # C2S_SMASHDUPCONDITION
    # Gift / Exchange / Shop
    817,   # C2S_PICKGIFT
    5013,  # C2S_EXCHANGECARDCHIP
    2184,  # C2S_GETSHOPSTATUSINFO
    2130,  # C2S_GETCURRENCYSHOPINFO
    2132,  # C2S_CURRENCYSHOPBUY
    2134,  # C2S_CURRENCYSHOPREFRESH
}


def handle_misc_play_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    if opcode == 4680:
        return build_s2c_pay_stone_war_order(payload)
    if opcode == 4688:
        return build_s2c_buy_war_order_level(payload)
    if opcode == 4690:
        return build_s2c_get_quest_war_order_score(payload)
    if opcode == 4692:
        return build_s2c_get_war_order_quest_lists()
    if opcode == 4694:
        return build_s2c_get_war_order_quest_score(payload)
    if opcode == 4696:
        return build_s2c_pay_money_war_order(payload)
    if opcode == 4914:
        return build_s2c_req_war_order_exchange(payload)
    if opcode == 4916:
        return build_s2c_req_war_order_shop_info()
    if opcode == 73:
        return build_s2c_duplicate_forward(payload)
    if opcode == 785:
        return build_s2c_get_duplicate_reward_info()
    if opcode == 889:
        return build_s2c_duplicate_smash(payload)
    if opcode == 1049:
        return build_s2c_duplicate_buy_times_req(payload)
    if opcode == 1079:
        return build_s2c_duplicate_buy_smash_times_req()
    if opcode == 1890:
        return build_s2c_auto_duplicate_begin(payload)
    if opcode == 1892:
        return build_s2c_auto_duplicate_end(payload)
    if opcode == 2310:
        return build_s2c_smash_dup_combat(payload)
    if opcode == 2312:
        return build_s2c_smash_dup_condition(payload)
    if opcode == 817:
        return build_s2c_pick_gift(payload)
    if opcode == 5013:
        return build_s2c_exchange_card_chip(payload)
    if opcode == 2184:
        return build_s2c_get_shop_status_info()
    if opcode == 2130:
        return build_s2c_get_currency_shop_info()
    if opcode == 2132:
        return build_s2c_currency_shop_buy(payload)
    if opcode == 2134:
        return build_s2c_currency_shop_refresh(payload)
    return None
