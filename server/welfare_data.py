"""Welfare (FundationPanel) protocol builders and persistence backed by game TSV tables."""
import datetime
import os
import time
from typing import Any, Dict, List, Tuple

import battle_data
import codec
import fastbuf_auto

_TSV_DIR = battle_data._TSV_DIR

# FundationMgr reward state constants (from il2cpp/dump.cs FundationMgr)
FUND_STATE_LOCK = 1
FUND_STATE_AVAILABLE = 16
FUND_STATE_GOT = 17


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


def _to_int(val: str, default: int = 0) -> int:
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def _parse_reward_str(spec: str) -> List[Tuple[int, int, int]]:
    """Parse reward string like '3|-1|50#4|1325|2' into [(type, entry, count), ...]."""
    out: List[Tuple[int, int, int]] = []
    if not spec or spec == '-1':
        return out
    for seg in spec.split('#'):
        parts = seg.split('|')
        if len(parts) >= 3:
            rtype = _to_int(parts[0], -1)
            rid = _to_int(parts[1], -1)
            rcnt = _to_int(parts[2], 0)
            if rtype > 0 and rcnt > 0:
                out.append((rtype, rid, rcnt))
    return out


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


def _grant_rewards(
    triples: List[Tuple[int, int, int]],
    st: Dict[str, Any],
    multiplier: int = 1,
) -> Dict[str, Any]:
    """Apply [(type, entry, count), ...] to PROGRESS_STATE and return summary dict."""
    br = _empty_battle_reward()
    add_gold = 0
    add_stone = 0
    add_phy = 0
    items_by_entry: Dict[int, Dict[str, int]] = {}

    for rtype, rid, rcnt in triples:
        cnt = rcnt * multiplier
        if cnt <= 0:
            continue
        if rtype == 1:  # phyForce
            st['phyForce'] = int(st.get('phyForce', 60)) + cnt
            add_phy += cnt
            br['phyforce'] += cnt
        elif rtype == 2:  # gold
            st['gold'] = int(st.get('gold', 100000)) + cnt
            add_gold += cnt
            br['gold'] += cnt
        elif rtype == 3:  # stone
            st['stone'] = int(st.get('stone', 10000)) + cnt
            add_stone += cnt
            br['stone'] += cnt
        elif rtype in (4, 5) and rid > 0:  # item / fallback item
            new_num = battle_data.add_item(rid, cnt, save=False)
            if rid in items_by_entry:
                items_by_entry[rid]['num'] = new_num
                items_by_entry[rid]['diff'] += cnt
            else:
                items_by_entry[rid] = {'entry': rid, 'num': new_num, 'diff': cnt}

    items = list(items_by_entry.values())
    br['items'] = [dict(it) for it in items]
    br['need_add_drop_item'] = bool(items or add_gold or add_stone or add_phy)

    return {
        'gold_added': add_gold,
        'stone_added': add_stone,
        'phy_added': add_phy,
        'items': items,
        'battle_reward': br,
    }


# ---------------------------------------------------------------------------
# Config loaders
# ---------------------------------------------------------------------------

_FUND_REWARD_FILES = {
    0: 'fund_level_reward_config.tsv.bytes',
    1: 'fund_duplicate_reward_config.tsv.bytes',
    2: 'fund_elite_reward_config.tsv.bytes',
    3: 'fund_dark_reward_config.tsv.bytes',
    4: 'fund_dark_e_reward_config.tsv.bytes',
}

_FUND_WELFARE_FILES = {
    0: 'fund_level_allserver_config.tsv.bytes',
    1: 'fund_duplicate_allserver_config.tsv.bytes',
    2: 'fund_elite_allserver_config.tsv.bytes',
    3: 'fund_dark_allserver_config.tsv.bytes',
    4: 'fund_dark_e_allserver_config.tsv.bytes',
}


def _load_fund_tables() -> Tuple[Dict[int, List[Dict[str, Any]]], Dict[int, List[Dict[str, Any]]]]:
    rewards_by_type: Dict[int, List[Dict[str, Any]]] = {}
    welfare_by_type: Dict[int, List[Dict[str, Any]]] = {}
    for ftype, fn in _FUND_REWARD_FILES.items():
        items: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows(fn):
            items.append({
                'entry': _to_int(cols[0]),
                'condition': _to_int(cols[1]) if len(cols) > 1 else 0,
                'common': (_to_int(cols[3]), _to_int(cols[4]), _to_int(cols[5])) if len(cols) > 5 else (0, -1, 0),
                'luxury': (_to_int(cols[6]), _to_int(cols[7]), _to_int(cols[8])) if len(cols) > 8 else (0, -1, 0),
            })
        rewards_by_type[ftype] = items
    for ftype, fn in _FUND_WELFARE_FILES.items():
        witems: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows(fn):
            rlist = []
            if len(cols) > 4:
                rlist.append((_to_int(cols[2]), _to_int(cols[3]), _to_int(cols[4])))
            if len(cols) > 7:
                rlist.append((_to_int(cols[5]), _to_int(cols[6]), _to_int(cols[7])))
            witems.append({
                'entry': _to_int(cols[0]),
                'buy_number': _to_int(cols[1]) if len(cols) > 1 else 0,
                'rewards': [r for r in rlist if r[0] > 0 and r[2] > 0],
            })
        welfare_by_type[ftype] = witems
    return rewards_by_type, welfare_by_type


def _load_daily_gifts() -> Dict[int, Dict[str, Any]]:
    res: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('daily_gift_charge_config.tsv.bytes'):
        eid = _to_int(cols[0])
        res[eid] = {
            'entry': eid,
            'reset_period': _to_int(cols[1]) if len(cols) > 1 else 1,
            'recharge_num': _to_int(cols[2]) if len(cols) > 2 else 0,
            'productid': cols[3].strip() if len(cols) > 3 else '-1',
            'rewards': _parse_reward_str(cols[4]) if len(cols) > 4 else [],
            'max_sell_count': max(1, _to_int(cols[5], 1)) if len(cols) > 5 else 1,
        }
    return res


def _load_month_cards() -> Dict[int, Dict[str, Any]]:
    res: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('month_card_config.tsv.bytes'):
        eid = _to_int(cols[0])
        res[eid] = {
            'entry': eid,
            'month_type': _to_int(cols[1]) if len(cols) > 1 else 1,
            'continue_time': _to_int(cols[3], 2592000) if len(cols) > 3 else 2592000,
            'productid': cols[5].strip() if len(cols) > 5 else '-1',
            'price': _to_int(cols[6], 0) if len(cols) > 6 else 0,
            'buy_reward': _parse_reward_str(cols[7]) if len(cols) > 7 else [],
            'daily_reward': _parse_reward_str(cols[8]) if len(cols) > 8 else [(3, -1, 100)],
            'vip_exp': _to_int(cols[11], 0) if len(cols) > 11 else 0,
        }
    return res


def _load_fund_buy_common() -> Dict[int, Dict[str, Any]]:
    """加载 fund_buy_common_config.tsv.bytes，按 fund_type 映射购买配置。"""
    res: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('fund_buy_common_config.tsv.bytes'):
        buy_type = _to_int(cols[6], 0) if len(cols) > 6 else 0
        if buy_type != 1:
            continue
        ftype = _to_int(cols[5], -1) if len(cols) > 5 else -1
        if ftype < 0:
            continue
        rewards: List[Tuple[int, int, int]] = []
        for idx in (7, 10, 13):
            if len(cols) > idx + 2:
                rt, rid, rcnt = _to_int(cols[idx], -1), _to_int(cols[idx + 1], -1), _to_int(cols[idx + 2], 0)
                if rt > 0 and rcnt > 0:
                    rewards.append((rt, rid, rcnt))
        res[ftype] = {
            'entry': _to_int(cols[0]),
            'productid': cols[1].strip() if len(cols) > 1 else '',
            'price': _to_int(cols[2], 0) if len(cols) > 2 else 0,
            'fund_type': ftype,
            'rewards': rewards,
        }
    return res


def _load_login_fund_buy_config() -> Dict[int, Dict[str, Any]]:
    """加载 fund_buy_sign_in_config.tsv.bytes，按 entry(0/1) 映射签到基金付费档位。"""
    res: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('fund_buy_sign_in_config.tsv.bytes'):
        eid = _to_int(cols[0])
        res[eid] = {
            'entry': eid,
            'productid': cols[1].strip() if len(cols) > 1 else '',
            'price': _to_int(cols[2], 0) if len(cols) > 2 else 0,
            'rewards': _parse_reward_str(cols[3]) if len(cols) > 3 else [],
            'vip_exp': _to_int(cols[4], 0) if len(cols) > 4 else 0,
        }
    return res


def _load_login_fund_table() -> Dict[int, Dict[int, List[List[Tuple[int, int, int]]]]]:
    """Map month -> day -> [tier0_triples, tier1_triples, tier2_triples]."""
    by_month: Dict[int, Dict[int, List[List[Tuple[int, int, int]]]]] = {}
    for cols in _read_tsv_rows('fund_config.tsv.bytes'):
        month = _to_int(cols[1], 1) if len(cols) > 1 else 1
        day = _to_int(cols[2], 1) if len(cols) > 2 else 1
        tiers: List[List[Tuple[int, int, int]]] = []
        for idx in (3, 4, 5):
            tiers.append(_parse_reward_str(cols[idx]) if len(cols) > idx else [])
        by_month.setdefault(month, {})[day] = tiers
    return by_month


def _load_sign_rewards(month: int) -> List[Dict[str, Any]]:
    """按 0-based 月份索引 (0..11) 加载 sign_reward_{idx}_config.tsv.bytes。"""
    idx = max(0, month - 1)
    fn = f'sign_reward_{idx}_config.tsv.bytes'
    rows = _read_tsv_rows(fn)
    if not rows:
        rows = _read_tsv_rows('sign_reward_config.tsv.bytes')
    out: List[Dict[str, Any]] = []
    for cols in rows:
        triples: List[Tuple[int, int, int]] = []
        gold_base = _to_int(cols[1], -1) if len(cols) > 1 else -1
        stone = _to_int(cols[2], -1) if len(cols) > 2 else -1
        rtype = _to_int(cols[3], -1) if len(cols) > 3 else -1
        rparam1 = _to_int(cols[4], -1) if len(cols) > 4 else -1
        rparam2 = _to_int(cols[5], -1) if len(cols) > 5 else -1
        vip_lv = _to_int(cols[6], 0) if len(cols) > 6 else 0
        if gold_base > 0:
            triples.append((2, -1, gold_base))
        if stone > 0:
            triples.append((3, -1, stone))
        if rtype > 0 and rparam2 > 0:
            triples.append((rtype, rparam1, rparam2))
        out.append({'entry': _to_int(cols[0]), 'triples': triples, 'vip_double_lv': vip_lv})
    return out


def _load_customizing_table() -> Dict[int, Dict[str, Any]]:
    res: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('customized_rewards_config.tsv.bytes'):
        eid = _to_int(cols[0])
        choices = [_parse_reward_str(cols[i]) for i in range(2, 7) if len(cols) > i and cols[i] != '-1']
        res[eid] = {
            'entry': eid,
            'direct': _parse_reward_str(cols[1]) if len(cols) > 1 else [],
            'choices': choices,
            'price': _to_int(cols[7], 0) if len(cols) > 7 else 0,
            'limit': max(1, _to_int(cols[8], 1)) if len(cols) > 8 else 1,
            'productid': cols[9].strip() if len(cols) > 9 else '-1',
        }
    return res


def _load_hero_gift_table(filename: str) -> Dict[int, Dict[str, Any]]:
    res: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows(filename):
        eid = _to_int(cols[0])
        res[eid] = {
            'entry': eid,
            'hero_id': _to_int(cols[1], 0) if len(cols) > 1 else 0,
            'condition': cols[3].strip() if len(cols) > 3 else '',
            'free': _parse_reward_str(cols[4]) if len(cols) > 4 else [],
            'pay': _parse_reward_str(cols[5]) if len(cols) > 5 else [],
            'price': _to_int(cols[6], 0) if len(cols) > 6 else 0,
            'limit': max(1, _to_int(cols[7], 1)) if len(cols) > 7 else 1,
            'productid': cols[8].strip() if len(cols) > 8 else '-1',
        }
    return res


def _load_lottery_gift_table() -> Dict[int, Dict[str, Any]]:
    res: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('lottery_gift_config.tsv.bytes'):
        eid = _to_int(cols[0])
        res[eid] = {
            'entry': eid,
            'price': _to_int(cols[1], 0) if len(cols) > 1 else 0,
            'productid': cols[2].strip() if len(cols) > 2 else '-1',
            'rewards': _parse_reward_str(cols[3]) if len(cols) > 3 else [],
            'limit': max(1, _to_int(cols[4], 1)) if len(cols) > 4 else 1,
        }
    return res


FUND_REWARDS, FUND_WELFARE = _load_fund_tables()
FUND_BUY_COMMON = _load_fund_buy_common()
LOGIN_FUND_BUY = _load_login_fund_buy_config()
DAILY_GIFTS = _load_daily_gifts()
MONTH_CARDS = _load_month_cards()
LOGIN_FUND_TABLE = _load_login_fund_table()
CUSTOMIZING_TABLE = _load_customizing_table()
HERO_STAR_TABLE = _load_hero_gift_table('hero_star_config.tsv.bytes')
HERO_QUAL_TABLE = _load_hero_gift_table('hero_quality_config.tsv.bytes')
LOTTERY_GIFT_TABLE = _load_lottery_gift_table()


def _bit_popcount(mask: int, limit: int) -> int:
    """统计 [0, limit) 范围内置位 bit 数量。"""
    cnt = 0
    for i in range(max(0, limit)):
        if (mask >> i) & 1:
            cnt += 1
    return cnt


def _set_next_bit(mask: int, limit: int) -> Tuple[int, bool]:
    """将 [0, limit) 范围内最低未置位 bit 设为 1。"""
    for i in range(max(0, limit)):
        if ((mask >> i) & 1) == 0:
            return mask | (1 << i), True
    return mask, False


def _welfare_state() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    return st.setdefault('welfare', {})


def _today_str() -> str:
    return datetime.date.today().isoformat()


def _decode_session_prefix(payload: bytes) -> codec.FastBufReader:
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    return r


# ---------------------------------------------------------------------------
# 1. Fund System (4726 / 4728 / 4864 / 4936)
# ---------------------------------------------------------------------------

def _fund_progress_value(ftype: int) -> int:
    st = battle_data.PROGRESS_STATE
    if ftype == 0:
        return int(st.get('level', 1))
    if ftype in (1, 3):  # 副本基金 / 黑暗基金
        return int(st.get('normalProgress', 0))
    if ftype in (2, 4):  # 精英副本基金 / 黑暗精英基金
        return int(st.get('eliteProgress', 0))
    return int(st.get('level', 1))


def _ensure_fund_state(ftype: int) -> Dict[str, Any]:
    wf = _welfare_state()
    funds = wf.setdefault('funds', {})
    fstate = funds.setdefault(str(ftype), {
        'isOpen': 1,
        'isBuy': 0,
        'welfareNumber': 10,
        'baseGot': [],
        'buyGot': [],
        'welfareGot': [],
    })
    # 确保全部 5 种基金（含 80 级黑暗/黑暗精英基金）在服务端均处于开放状态，由客户端按等级展示
    fstate['isOpen'] = 1
    return fstate


def _compute_fund_arrays(ftype: int) -> Tuple[int, int, int, List[int], List[int], List[int]]:
    fstate = _ensure_fund_state(ftype)
    is_open = int(fstate.get('isOpen', 1))
    is_buy = int(fstate.get('isBuy', 0))
    welfare_num = int(fstate.get('welfareNumber', 10))
    progress = _fund_progress_value(ftype)

    base_got = set(fstate.get('baseGot', []))
    buy_got = set(fstate.get('buyGot', []))
    welfare_got = set(fstate.get('welfareGot', []))

    base_arr: List[int] = []
    buy_arr: List[int] = []
    for idx, row in enumerate(FUND_REWARDS.get(ftype, [])):
        cond_ok = progress >= row['condition']
        if idx in base_got:
            base_arr.append(FUND_STATE_GOT)
        elif cond_ok:
            base_arr.append(FUND_STATE_AVAILABLE)
        else:
            base_arr.append(FUND_STATE_LOCK)

        if idx in buy_got:
            buy_arr.append(FUND_STATE_GOT)
        elif is_buy and cond_ok:
            buy_arr.append(FUND_STATE_AVAILABLE)
        else:
            buy_arr.append(FUND_STATE_LOCK)

    welfare_arr: List[int] = []
    for idx, wrow in enumerate(FUND_WELFARE.get(ftype, [])):
        if idx in welfare_got:
            welfare_arr.append(FUND_STATE_GOT)
        elif welfare_num >= wrow['buy_number']:
            welfare_arr.append(FUND_STATE_AVAILABLE)
        else:
            welfare_arr.append(FUND_STATE_LOCK)

    return is_open, is_buy, welfare_num, base_arr, buy_arr, welfare_arr


def build_s2c_get_fund_state() -> bytes:
    """Build S2C_GetFundState(4727)."""
    d: Dict[str, Any] = {'result': 0}
    prefixes = [
        (0, 'levelWelfareNumber', 'levelFundIsOpen', 'levelFundIsBuy', 'levelFundGot', 'levelFundBase', 'levelFundBuy', 'levelFundWelfare'),
        (1, 'fubenWelfareNumber', 'fubenFundIsOpen', 'fubenFundIsBuy', 'fubenFundGot', 'fubenFundBase', 'fubenFundBuy', 'fubenFundWelfare'),
        (2, 'jingyingWelfareNumber', 'jingyingFundIsOpen', 'jingyingFundIsBuy', 'jingyingFundGot', 'jingyingFundBase', 'jingyingFundBuy', 'jingyingFundWelfare'),
        (3, 'heianWelfareNumber', 'heianFundIsOpen', 'heianFundIsBuy', 'heianFundGot', 'heianFundBase', 'heianFundBuy', 'heianFundWelfare'),
        (4, 'heliteWelfareNumber', 'heliteFundIsOpen', 'heliteFundIsBuy', 'heliteFundGot', 'heliteFundBase', 'heliteFundBuy', 'heliteFundWelfare'),
    ]
    for ftype, wn_k, open_k, buy_k, got_k, base_k, bbuy_k, wel_k in prefixes:
        is_open, is_buy, wnum, base_arr, buy_arr, wel_arr = _compute_fund_arrays(ftype)
        d[wn_k] = wnum
        d[open_k] = is_open
        d[buy_k] = is_buy
        d[got_k] = sum(1 for x in base_arr if x == FUND_STATE_GOT)
        d[base_k] = base_arr
        d[bbuy_k] = buy_arr
        d[wel_k] = wel_arr
    out = fastbuf_auto.encode_class('S2C_GetFundState', d)
    return codec.Frame(opcode=4727, payload=out).pack()


def _collect_fund_reward(ftype: int, sub_type: int, idx: int) -> List[Tuple[int, int, int]]:
    wf = _welfare_state()
    fstate = wf.setdefault('funds', {}).setdefault(str(ftype), {
        'isOpen': 1 if ftype in (0, 1, 2) else 0,
        'isBuy': 0,
        'welfareNumber': 10,
        'baseGot': [],
        'buyGot': [],
        'welfareGot': [],
    })
    _, _, _, base_arr, buy_arr, wel_arr = _compute_fund_arrays(ftype)
    if sub_type == 0:
        if idx < 0 or idx >= len(base_arr) or base_arr[idx] != FUND_STATE_AVAILABLE:
            return []
        fstate.setdefault('baseGot', []).append(idx)
        r = FUND_REWARDS[ftype][idx]['common']
        return [r] if r[0] > 0 and r[2] > 0 else []
    if sub_type == 1:
        if idx < 0 or idx >= len(buy_arr) or buy_arr[idx] != FUND_STATE_AVAILABLE:
            return []
        fstate.setdefault('buyGot', []).append(idx)
        r = FUND_REWARDS[ftype][idx]['luxury']
        return [r] if r[0] > 0 and r[2] > 0 else []
    if sub_type == 2:
        if idx < 0 or idx >= len(wel_arr) or wel_arr[idx] != FUND_STATE_AVAILABLE:
            return []
        fstate.setdefault('welfareGot', []).append(idx)
        return list(FUND_WELFARE[ftype][idx]['rewards'])
    return []


def build_s2c_get_fund_rewards(payload: bytes) -> bytes:
    """Handle C2S_GetFundRewards(4728) -> S2C_GetFundRewards(4729)."""
    r = _decode_session_prefix(payload)
    rewards_type = r.i32()
    rewards_index = r.i32()
    ftype = rewards_type // 3
    sub_type = rewards_type % 3

    st = battle_data.PROGRESS_STATE
    triples = _collect_fund_reward(ftype, sub_type, rewards_index)
    if not triples:
        out = fastbuf_auto.encode_class('S2C_GetFundRewards', {'result': 5, 'rewardsIndex': rewards_index})
        return codec.Frame(opcode=4729, payload=out).pack()

    summary = _grant_rewards(triples, st)
    battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_GetFundRewards', {
        'result': 0,
        'rewardsIndex': rewards_index,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 60)),
        'cardList': [],
        'itemList': summary['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=4729, payload=out).pack()


def build_s2c_get_fund_buy_rewards(payload: bytes) -> bytes:
    """Handle C2S_GetFundBuyRewards(4864) -> S2C_GetFundBuyRewards(4865)."""
    r = _decode_session_prefix(payload)
    ftype = r.i32()
    st = battle_data.PROGRESS_STATE
    fstate = _ensure_fund_state(ftype)
    items: List[Dict[str, int]] = []
    if not fstate.get('isBuy', 0):
        fstate['isBuy'] = 1
        fstate['welfareNumber'] = int(fstate.get('welfareNumber', 10)) + 1
        buy_cfg = FUND_BUY_COMMON.get(ftype)
        if buy_cfg and buy_cfg.get('rewards'):
            summary = _grant_rewards(buy_cfg['rewards'], st)
            items = summary['items']
    battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_GetFundBuyRewards', {
        'result': 0,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 60)),
        'cardList': [],
        'itemList': items,
        'newTitle': [],
    })
    return codec.Frame(opcode=4865, payload=out).pack()


def build_s2c_get_one_key_fund_rewards(payload: bytes) -> bytes:
    """Handle C2S_GetOneKeyFundRewards(4936) -> S2C_GetOneKeyFundRewards(4937)."""
    r = _decode_session_prefix(payload)
    ftype = r.i32()
    st = battle_data.PROGRESS_STATE
    _, _, _, base_arr, buy_arr, wel_arr = _compute_fund_arrays(ftype)
    all_triples: List[Tuple[int, int, int]] = []
    for idx, val in enumerate(base_arr):
        if val == FUND_STATE_AVAILABLE:
            all_triples.extend(_collect_fund_reward(ftype, 0, idx))
    for idx, val in enumerate(buy_arr):
        if val == FUND_STATE_AVAILABLE:
            all_triples.extend(_collect_fund_reward(ftype, 1, idx))
    for idx, val in enumerate(wel_arr):
        if val == FUND_STATE_AVAILABLE:
            all_triples.extend(_collect_fund_reward(ftype, 2, idx))

    if not all_triples:
        out = fastbuf_auto.encode_class('S2C_GetOneKeyFundRewards', {
            'result': 5, 'fund_type': ftype, 'reward': _empty_battle_reward(),
        })
        return codec.Frame(opcode=4937, payload=out).pack()

    summary = _grant_rewards(all_triples, st)
    battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_GetOneKeyFundRewards', {
        'result': 0,
        'fund_type': ftype,
        'reward': summary['battle_reward'],
    })
    return codec.Frame(opcode=4937, payload=out).pack()


# ---------------------------------------------------------------------------
# 2. Monthly SignIn (385 -> 386)
# ---------------------------------------------------------------------------

def get_registration_info() -> Tuple[int, int]:
    """Return (registrationCount, registrationReward: 0=can sign, 1=signed today)."""
    wf = _welfare_state()
    sign = wf.get('signIn', {})
    count = int(sign.get('count', 0))
    signed_today = 1 if sign.get('lastDate') == _today_str() else 0
    return count, signed_today


def build_s2c_registration() -> bytes:
    """Handle C2S_Registration(385) -> S2C_Registration(386)."""
    st = battle_data.PROGRESS_STATE
    wf = _welfare_state()
    sign = wf.setdefault('signIn', {'count': 0, 'lastDate': ''})
    today = _today_str()
    if sign.get('lastDate') == today:
        out = fastbuf_auto.encode_class('S2C_Registration', {
            'result': 5,
            'registrationDays': int(sign.get('count', 0)),
        })
        return codec.Frame(opcode=386, payload=out).pack()

    day_idx = int(sign.get('count', 0))
    month = datetime.date.today().month
    table = _load_sign_rewards(month)
    row = table[day_idx] if day_idx < len(table) else (table[-1] if table else {'triples': [(3, -1, 50)], 'vip_double_lv': 0})

    vip_lv = battle_data._get_vip_level(int(st.get('vipExp', 0)))
    req_vip = int(row.get('vip_double_lv', 0))
    mult = 2 if (req_vip > 0 and vip_lv >= req_vip) else 1

    summary = _grant_rewards(row['triples'], st, multiplier=mult)
    sign['count'] = day_idx + 1
    sign['lastDate'] = today
    battle_data.save_progress(st)

    # ActorData.UpdateRegistrationData 对 gold/stone 调用 set_Gold/set_Stone（最新总量），itemList/itemListForVip 使用最新总量 Item.num
    if mult == 2:
        base_items = [
            {'entry': it['entry'], 'num': it['num'], 'diff': max(1, it['diff'] // 2)}
            for it in summary['items']
        ]
        vip_items = [dict(it) for it in base_items]
    else:
        base_items = summary['items']
        vip_items = []

    out = fastbuf_auto.encode_class('S2C_Registration', {
        'result': 0,
        'registrationDays': sign['count'],
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'badge': 0,
        'newCardList': [],
        'newEquipList': [],
        'gemInfo': [],
        'itemList': base_items,
        'newCardListForVip': [],
        'itemListForVip': vip_items,
    })
    return codec.Frame(opcode=386, payload=out).pack()


# ---------------------------------------------------------------------------
# 3. SignIn Funds (4932 -> 4933, 4934 -> 4935)
# ---------------------------------------------------------------------------

def _normalize_login_fund(wf: Dict[str, Any]) -> Dict[str, Any]:
    """确保 loginFund.cur_reward 为长度 3 的 bitmask 列表 [免费档, 档位1, 档位2]，并同步已支付档位。"""
    today_day = datetime.date.today().day
    lf = wf.setdefault('loginFund', {
        'login_mark': today_day,
        'reward_masks': [0, 0, 0],
        'cur_reward': [0, 0, 0],
        'cur_buy_one': True,
        'cur_buy_two': False,
    })
    charged = set(battle_data.PROGRESS_STATE.get('chargedProducts', []))
    buy_one = bool(lf.get('cur_buy_one', True)) or ('locojoy.wechat.fund.sign.in.1' in charged)
    buy_two = bool(lf.get('cur_buy_two', False)) or ('locojoy.wechat.fund.sign.in.2' in charged)
    lf['cur_buy_one'] = buy_one
    lf['cur_buy_two'] = buy_two
    lf['login_mark'] = max(int(lf.get('login_mark', 1)), today_day)

    raw_masks = lf.get('reward_masks')
    if isinstance(raw_masks, list) and len(raw_masks) >= 3:
        masks = [int(raw_masks[0]), int(raw_masks[1]), int(raw_masks[2])]
    else:
        masks = [0, 0, 0]
        old_list = lf.get('cur_reward', [])
        if isinstance(old_list, list):
            for d in old_list:
                di = _to_int(d, 0)
                if 1 <= di <= 31:
                    bit = 1 << (di - 1)
                    masks[0] |= bit
                    if buy_one:
                        masks[1] |= bit
                    if buy_two:
                        masks[2] |= bit
    lf['reward_masks'] = masks
    lf['cur_reward'] = list(masks)
    return lf


def build_s2c_req_user_login_fund_info() -> bytes:
    """Handle C2S_ReqUserLoginFundInfo(4932) -> S2C_ReqUserLoginFundInfo(4933)."""
    wf = _welfare_state()
    lf = _normalize_login_fund(wf)
    out = fastbuf_auto.encode_class('S2C_ReqUserLoginFundInfo', {
        'result': 0,
        'login_mark': int(lf['login_mark']),
        'cur_reward': list(lf['reward_masks']),
        'cur_buy_one': bool(lf['cur_buy_one']),
        'cur_buy_two': bool(lf['cur_buy_two']),
    })
    return codec.Frame(opcode=4933, payload=out).pack()


def build_s2c_req_user_login_fund_reward(payload: bytes) -> bytes:
    """Handle C2S_ReqUserLoginFundReward(4934) -> S2C_ReqUserLoginFundReward(4935)."""
    r = _decode_session_prefix(payload)
    day = r.i32()
    st = battle_data.PROGRESS_STATE
    wf = _welfare_state()
    lf = _normalize_login_fund(wf)
    masks = list(lf['reward_masks'])
    buy_one = bool(lf['cur_buy_one'])
    buy_two = bool(lf['cur_buy_two'])

    unlocked_tiers = [0]
    if buy_one:
        unlocked_tiers.append(1)
    if buy_two:
        unlocked_tiers.append(2)

    bit_idx = day - 1
    claim_tiers: List[int] = []
    if 1 <= day <= min(31, int(lf['login_mark'])):
        for t in unlocked_tiers:
            if (masks[t] & (1 << bit_idx)) == 0:
                claim_tiers.append(t)

    if not claim_tiers:
        out = fastbuf_auto.encode_class('S2C_ReqUserLoginFundReward', {
            'result': 5,
            'day': day,
            'reward': _empty_battle_reward(),
            'cur_reward': masks,
            'cur_buy_one': buy_one,
            'cur_buy_two': buy_two,
        })
        return codec.Frame(opcode=4935, payload=out).pack()

    month = datetime.date.today().month
    day_tiers = LOGIN_FUND_TABLE.get(month, LOGIN_FUND_TABLE.get(1, {})).get(
        day, [[(3, -1, 50)], [], []]
    )
    triples: List[Tuple[int, int, int]] = []
    for t in claim_tiers:
        masks[t] |= (1 << bit_idx)
        if t < len(day_tiers):
            triples.extend(day_tiers[t])

    summary = _grant_rewards(triples, st)
    lf['reward_masks'] = masks
    lf['cur_reward'] = list(masks)
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_ReqUserLoginFundReward', {
        'result': 0,
        'day': day,
        'reward': summary['battle_reward'],
        'cur_reward': masks,
        'cur_buy_one': buy_one,
        'cur_buy_two': buy_two,
    })
    return codec.Frame(opcode=4935, payload=out).pack()


# ---------------------------------------------------------------------------
# 4. Month Card (1065 -> 1072, 4866 -> 4867)
# ---------------------------------------------------------------------------

def _get_month_card_list() -> List[Dict[str, Any]]:
    wf = _welfare_state()
    mc = wf.setdefault('monthCards', {})
    now = int(time.time())
    res: List[Dict[str, Any]] = []
    for entry in sorted(MONTH_CARDS.keys()) or [0, 1]:
        item = mc.setdefault(str(entry), {
            'month_card_entry': entry,
            'month_card_over_time': now + int(MONTH_CARDS.get(entry, {}).get('continue_time', 2592000)),
            'month_card_sign_time': 0,
        })
        res.append({
            'month_card_entry': int(item['month_card_entry']),
            'month_card_over_time': int(item['month_card_over_time']),
            'month_card_sign_time': int(item['month_card_sign_time']),
        })
    return res


def build_s2c_req_month_card_data() -> bytes:
    """Handle C2S_ReqMonthCardData(1065) -> S2C_ReqMonthCardData(1072)."""
    out = fastbuf_auto.encode_class('S2C_ReqMonthCardData', {
        'result': 0,
        'data': _get_month_card_list(),
    })
    return codec.Frame(opcode=1072, payload=out).pack()


def build_s2c_req_month_card_daily_reward(payload: bytes) -> bytes:
    """Handle C2S_ReqMonthCardDialyReward(4866) -> S2C_ResMonthCardDialyReward(4867)."""
    r = _decode_session_prefix(payload)
    entry = r.i32()
    st = battle_data.PROGRESS_STATE
    _get_month_card_list()
    wf = _welfare_state()
    mc = wf.setdefault('monthCards', {})
    item = mc.get(str(entry))
    now = int(time.time())
    if item is None or int(item.get('month_card_over_time', 0)) < now:
        out = fastbuf_auto.encode_class('S2C_ResMonthCardDialyReward', {
            'result': 5,
            'data': {'month_card_entry': entry, 'month_card_over_time': 0, 'month_card_sign_time': 0},
            'reward': _empty_battle_reward(),
        })
        return codec.Frame(opcode=4867, payload=out).pack()

    last_sign = int(item.get('month_card_sign_time', 0))
    if last_sign > 0 and datetime.date.fromtimestamp(last_sign) == datetime.date.today():
        out = fastbuf_auto.encode_class('S2C_ResMonthCardDialyReward', {
            'result': 5,
            'data': dict(item),
            'reward': _empty_battle_reward(),
        })
        return codec.Frame(opcode=4867, payload=out).pack()

    triples = MONTH_CARDS.get(entry, {}).get('daily_reward', [(3, -1, 100)])
    summary = _grant_rewards(triples, st)
    item['month_card_sign_time'] = now
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_ResMonthCardDialyReward', {
        'result': 0,
        'data': dict(item),
        'reward': summary['battle_reward'],
    })
    return codec.Frame(opcode=4867, payload=out).pack()


# ---------------------------------------------------------------------------
# 5. Daily / Week / Month Gifts (4882 -> 4883, 4880 -> 4881)
# ---------------------------------------------------------------------------

def _daily_gift_period_key(reset_period: int) -> str:
    today = datetime.date.today()
    if reset_period <= 1:
        return today.isoformat()
    if reset_period == 7:
        iso = today.isocalendar()
        return f'{iso[0]}-W{iso[1]:02d}'
    return f'{today.year}-{today.month:02d}'


def _reset_expired_daily_gifts(wf: Dict[str, Any]) -> Dict[str, int]:
    dg = wf.setdefault('dailyGifts', {})
    dgr = wf.setdefault('dailyGiftsReset', {})
    for eid, cfg in DAILY_GIFTS.items():
        key = _daily_gift_period_key(int(cfg['reset_period']))
        seid = str(eid)
        if dgr.get(seid) != key:
            if seid in dg and int(dg[seid]) != 0 and seid in dgr:
                dg[seid] = 0
            dgr[seid] = key
    return dg


def build_s2c_user_daily_gift_info() -> bytes:
    """Handle C2S_UserDailyGiftInfo(4882) -> S2C_UserDailyGiftInfo(4883)."""
    wf = _welfare_state()
    dg = _reset_expired_daily_gifts(wf)
    pending_map = wf.setdefault('dailyGiftsPendingClaim', {})
    gifts = []
    for eid, cfg in sorted(DAILY_GIFTS.items()):
        cnt = int(dg.get(str(eid), 0))
        max_cnt = int(cfg['max_sell_count'])
        remaining = max(0, max_cnt - cnt)
        pending_cnt = int(pending_map.get(str(eid), 0))
        claimed = max(0, min(cnt, max_cnt) - max(0, pending_cnt))
        gifts.append({
            'giftId': eid,
            'buy_cycle': int(cfg['reset_period']),
            'buy_count': remaining,
            'buy_flags': (1 << claimed) - 1,
        })
    day_start = int(time.mktime(datetime.date.today().timetuple()))
    out = fastbuf_auto.encode_class('S2C_UserDailyGiftInfo', {
        'result': 0,
        'start_time': day_start,
        'gifts': gifts,
    })
    return codec.Frame(opcode=4883, payload=out).pack()


def build_s2c_req_user_daily_gift(payload: bytes) -> bytes:
    """Handle C2S_ReqUserDailyGift(4880) -> S2C_ReqUserDailyGift(4881)."""
    r = _decode_session_prefix(payload)
    gift_entry = r.i32()
    gift_count = r.i32()
    eff_count = gift_count if gift_count > 0 else 1
    st = battle_data.PROGRESS_STATE
    cfg = DAILY_GIFTS.get(gift_entry)
    wf = _welfare_state()
    dg = _reset_expired_daily_gifts(wf)
    cur = int(dg.get(str(gift_entry), 0))
    pending_map = wf.setdefault('dailyGiftsPendingClaim', {})
    pending_cnt = int(pending_map.get(str(gift_entry), 0))
    if pending_cnt > 0 and cfg is not None:
        # 1061 直购已发奖并记入 dailyGifts，客户端紧接着发 4880 核销时返回成功且不重复发奖
        pending_map[str(gift_entry)] = max(0, pending_cnt - eff_count)
        battle_data.save_progress(st)
        remaining = max(0, int(cfg['max_sell_count']) - cur)
        out = fastbuf_auto.encode_class('S2C_ReqUserDailyGift', {
            'result': 0,
            'gift_entry': gift_entry,
            'gift_count': remaining,
            'rewards': _empty_battle_reward(),
        })
        return codec.Frame(opcode=4881, payload=out).pack()

    if cfg is None or cur + eff_count > int(cfg['max_sell_count']):
        remaining_err = max(0, int(cfg['max_sell_count']) - cur) if cfg is not None else 0
        out = fastbuf_auto.encode_class('S2C_ReqUserDailyGift', {
            'result': 5, 'gift_entry': gift_entry, 'gift_count': remaining_err, 'rewards': _empty_battle_reward(),
        })
        return codec.Frame(opcode=4881, payload=out).pack()

    summary = _grant_rewards(cfg['rewards'], st, multiplier=eff_count)
    dg[str(gift_entry)] = cur + eff_count
    battle_data.save_progress(st)
    remaining = max(0, int(cfg['max_sell_count']) - dg[str(gift_entry)])
    out = fastbuf_auto.encode_class('S2C_ReqUserDailyGift', {
        'result': 0,
        'gift_entry': gift_entry,
        'gift_count': remaining,
        'rewards': summary['battle_reward'],
    })
    return codec.Frame(opcode=4881, payload=out).pack()


# ---------------------------------------------------------------------------
# 6. Private Customize (4946 -> 4947, 4948 -> 4949, 4950 -> 4951)
# ---------------------------------------------------------------------------

def build_s2c_req_customizing_gift_info() -> bytes:
    """Handle C2S_ReqCustomizingGiftInfo(4946) -> S2C_ReqCustomizingGiftInfo(4947)."""
    wf = _welfare_state()
    cm = wf.setdefault('customizing', {})
    infos = []
    for eid in sorted(CUSTOMIZING_TABLE.keys()):
        item = cm.setdefault(str(eid), {'buy_number': 0, 'buy_reward': 0, 'index_list': []})
        infos.append({
            'gift_entry': eid,
            'buy_number': int(item.get('buy_number', 0)),
            'buy_reward': int(item.get('buy_reward', 0)),
            'reset_time': 0,
            'index_list': list(item.get('index_list', [])),
        })
    out = fastbuf_auto.encode_class('S2C_ReqCustomizingGiftInfo', {
        'result': 0,
        'user_id': 10001,
        'customizing_info': infos,
    })
    return codec.Frame(opcode=4947, payload=out).pack()


def build_s2c_req_customizing_select(payload: bytes) -> bytes:
    """Handle C2S_ReqCustomizingSelect(4948) -> S2C_ReqCustomizingSelect(4949)."""
    r = _decode_session_prefix(payload)
    entry = r.i32()
    n = max(0, r.i16())
    idx_list = [r.i32() for _ in range(n)]
    wf = _welfare_state()
    item = wf.setdefault('customizing', {}).setdefault(str(entry), {'buy_number': 0, 'buy_reward': 0, 'index_list': []})
    item['index_list'] = idx_list
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    out = fastbuf_auto.encode_class('S2C_ReqCustomizingSelect', {
        'result': 0,
        'entry': entry,
        'index_list': idx_list,
    })
    return codec.Frame(opcode=4949, payload=out).pack()


def build_s2c_req_customizing_reward(payload: bytes) -> bytes:
    """Handle C2S_ReqCustomizingReward(4950) -> S2C_ReqCustomizingReward(4951)."""
    r = _decode_session_prefix(payload)
    entry = r.i32()
    n = max(0, r.i16())
    idx_list = [r.i32() for _ in range(n)]
    st = battle_data.PROGRESS_STATE
    cfg = CUSTOMIZING_TABLE.get(entry)
    wf = _welfare_state()
    item = wf.setdefault('customizing', {}).setdefault(str(entry), {'buy_number': 0, 'buy_reward': 0, 'index_list': []})

    ok = False
    if cfg is not None:
        limit = int(cfg['limit'])
        buy_mask = int(item.get('buy_number', 0))
        rew_mask = int(item.get('buy_reward', 0))
        bought_cnt = _bit_popcount(buy_mask, limit)
        claimed_cnt = _bit_popcount(rew_mask, limit)
        is_free = int(cfg.get('price', 0)) == 0 or cfg.get('productid', '-1') == '-1'
        if is_free and claimed_cnt < limit:
            new_buy_mask, _ = _set_next_bit(buy_mask, limit)
            new_rew_mask, ok = _set_next_bit(rew_mask, limit)
            if ok:
                item['buy_number'] = new_buy_mask
                item['buy_reward'] = new_rew_mask
        elif not is_free and bought_cnt > claimed_cnt and claimed_cnt < limit:
            new_rew_mask, ok = _set_next_bit(rew_mask, limit)
            if ok:
                item['buy_reward'] = new_rew_mask

    if not ok:
        out = fastbuf_auto.encode_class('S2C_ReqCustomizingReward', {
            'result': 5,
            'user_id': 10001,
            'customizing_info': {
                'gift_entry': entry,
                'buy_number': int(item.get('buy_number', 0)),
                'buy_reward': int(item.get('buy_reward', 0)),
                'reset_time': 0,
                'index_list': idx_list or list(item.get('index_list', [])),
            },
            'reward': _empty_battle_reward(),
        })
        return codec.Frame(opcode=4951, payload=out).pack()

    triples = list(cfg['direct'])
    for sel in (idx_list or item.get('index_list', [])):
        if 0 <= sel < len(cfg['choices']):
            triples.extend(cfg['choices'][sel])
    summary = _grant_rewards(triples, st)
    if idx_list:
        item['index_list'] = idx_list
    battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_ReqCustomizingReward', {
        'result': 0,
        'user_id': 10001,
        'customizing_info': {
            'gift_entry': entry,
            'buy_number': int(item['buy_number']),
            'buy_reward': int(item['buy_reward']),
            'reset_time': 0,
            'index_list': list(item.get('index_list', [])),
        },
        'reward': summary['battle_reward'],
    })
    return codec.Frame(opcode=4951, payload=out).pack()


# ---------------------------------------------------------------------------
# 7. Hero Star / Quality Gifts (4952/4960, 4962/4964)
# ---------------------------------------------------------------------------

def _hero_gift_list(state_key: str, table: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    wf = _welfare_state()
    hg = wf.setdefault(state_key, {})
    res: List[Dict[str, Any]] = []
    for eid in sorted(table.keys()):
        item = hg.setdefault(str(eid), {'buy_number': 0, 'buy_reward': 0, 'free_reward': 0})
        res.append({
            'gift_entry': eid,
            'buy_number': int(item.get('buy_number', 0)),
            'buy_reward': int(item.get('buy_reward', 0)),
            'reset_time': 0,
            'free_reward': int(item.get('free_reward', 0)),
        })
    return res


def _handle_hero_gift_reward(
    payload: bytes,
    state_key: str,
    table: Dict[int, Dict[str, Any]],
    resp_class: str,
    resp_opcode: int,
) -> bytes:
    r = _decode_session_prefix(payload)
    entry = r.i32()
    rtype = r.i32()  # 0=free, 1=pay
    st = battle_data.PROGRESS_STATE
    cfg = table.get(entry)
    wf = _welfare_state()
    item = wf.setdefault(state_key, {}).setdefault(str(entry), {'buy_number': 0, 'buy_reward': 0, 'free_reward': 0})

    ok = False
    triples: List[Tuple[int, int, int]] = []
    if cfg is not None:
        if rtype == 0 and (int(item.get('free_reward', 0)) & 1) == 0:
            triples = cfg['free']
            item['free_reward'] = int(item.get('free_reward', 0)) | 1
            ok = True
        elif rtype != 0:
            limit = int(cfg['limit'])
            buy_mask = int(item.get('buy_number', 0))
            rew_mask = int(item.get('buy_reward', 0))
            if _bit_popcount(buy_mask, limit) > _bit_popcount(rew_mask, limit):
                new_rew_mask, ok = _set_next_bit(rew_mask, limit)
                if ok:
                    item['buy_reward'] = new_rew_mask
                    triples = cfg['pay']

    if not ok:
        out = fastbuf_auto.encode_class(resp_class, {
            'result': 5,
            'user_id': 10001,
            'info': {'gift_entry': entry, 'buy_number': int(item.get('buy_number', 0)), 'buy_reward': int(item.get('buy_reward', 0)), 'reset_time': 0, 'free_reward': int(item.get('free_reward', 0))},
            'reward': _empty_battle_reward(),
        })
        return codec.Frame(opcode=resp_opcode, payload=out).pack()

    summary = _grant_rewards(triples, st)
    battle_data.save_progress(st)
    out = fastbuf_auto.encode_class(resp_class, {
        'result': 0,
        'user_id': 10001,
        'info': {
            'gift_entry': entry,
            'buy_number': int(item.get('buy_number', 0)),
            'buy_reward': int(item.get('buy_reward', 0)),
            'reset_time': 0,
            'free_reward': int(item.get('free_reward', 0)),
        },
        'reward': summary['battle_reward'],
    })
    return codec.Frame(opcode=resp_opcode, payload=out).pack()


def build_s2c_req_hero_star_info() -> bytes:
    out = fastbuf_auto.encode_class('S2C_ReqHeroStarInfo', {
        'result': 0, 'user_id': 10001, 'hero_star_info': _hero_gift_list('heroStar', HERO_STAR_TABLE),
    })
    return codec.Frame(opcode=4953, payload=out).pack()


def build_s2c_req_hero_star_reward(payload: bytes) -> bytes:
    return _handle_hero_gift_reward(payload, 'heroStar', HERO_STAR_TABLE, 'S2C_ReqHeroStarReward', 4961)


def build_s2c_req_hero_qual_info() -> bytes:
    out = fastbuf_auto.encode_class('S2C_ReqHeroQualInfo', {
        'result': 0, 'user_id': 10001, 'hero_qual_info': _hero_gift_list('heroQual', HERO_QUAL_TABLE),
    })
    return codec.Frame(opcode=4963, payload=out).pack()


def build_s2c_req_hero_qual_reward(payload: bytes) -> bytes:
    return _handle_hero_gift_reward(payload, 'heroQual', HERO_QUAL_TABLE, 'S2C_ReqHeroQualReward', 4965)


# ---------------------------------------------------------------------------
# 8. Charge Rebate (4930 -> 4931) & Lottery Gift (5017 -> 5120, 5121 -> 5122)
# ---------------------------------------------------------------------------

def build_s2c_req_user_charge_heap() -> bytes:
    """Handle C2S_ReqUserChargeHeap(4930) -> S2C_ReqUserChargeHeap(4931)."""
    st = battle_data.PROGRESS_STATE
    now = int(time.time())
    vip_exp = int(st.get('vipExp', 0))
    total_yuan = int(st.get('totalRechargeYuan', vip_exp // 10))
    out = fastbuf_auto.encode_class('S2C_ReqUserChargeHeap', {
        'result': 0,
        'charge_heap': total_yuan,
        'over_time': now + 86400 * 30,
        'reward_time': now + 86400 * 31,
        'return_stone': max(vip_exp, total_yuan * 10),
        'stop_time': now + 86400 * 32,
    })
    return codec.Frame(opcode=4931, payload=out).pack()


def build_s2c_req_lottery_gift_info() -> bytes:
    """Handle C2S_ReqLotteryGiftInfo(5017) -> S2C_ReqLotteryGiftInfo(5120)."""
    wf = _welfare_state()
    lg = wf.setdefault('lotteryGifts', {})
    infos = []
    for eid in sorted(LOTTERY_GIFT_TABLE.keys()):
        item = lg.setdefault(str(eid), {'buy_number': 0, 'buy_reward': 0})
        infos.append({
            'gift_entry': eid,
            'buy_number': int(item.get('buy_number', 0)),
            'buy_reward': int(item.get('buy_reward', 0)),
            'reset_time': 0,
        })
    out = fastbuf_auto.encode_class('S2C_ReqLotteryGiftInfo', {
        'result': 0, 'user_id': 10001, 'lottery_gift_info': infos,
    })
    return codec.Frame(opcode=5120, payload=out).pack()


def build_s2c_req_lottery_gift_reward(payload: bytes) -> bytes:
    """Handle C2S_ReqLotteryGiftReward(5121) -> S2C_ReqLotteryGiftReward(5122)."""
    r = _decode_session_prefix(payload)
    entry = r.i32()
    _rtype = r.i32()
    st = battle_data.PROGRESS_STATE
    cfg = LOTTERY_GIFT_TABLE.get(entry)
    wf = _welfare_state()
    item = wf.setdefault('lotteryGifts', {}).setdefault(str(entry), {'buy_number': 0, 'buy_reward': 0})
    if cfg is None or int(item.get('buy_number', 0)) >= int(cfg['limit']):
        out = fastbuf_auto.encode_class('S2C_ReqLotteryGiftReward', {
            'result': 5,
            'user_id': 10001,
            'info': {'gift_entry': entry, 'buy_number': int(item.get('buy_number', 0)), 'buy_reward': int(item.get('buy_reward', 0)), 'reset_time': 0},
            'reward': _empty_battle_reward(),
        })
        return codec.Frame(opcode=5122, payload=out).pack()

    summary = _grant_rewards(cfg['rewards'], st)
    item['buy_number'] = int(item.get('buy_number', 0)) + 1
    item['buy_reward'] = 1
    battle_data.save_progress(st)
    out = fastbuf_auto.encode_class('S2C_ReqLotteryGiftReward', {
        'result': 0,
        'user_id': 10001,
        'info': {'gift_entry': entry, 'buy_number': item['buy_number'], 'buy_reward': 1, 'reset_time': 0},
        'reward': summary['battle_reward'],
    })
    return codec.Frame(opcode=5122, payload=out).pack()


# ---------------------------------------------------------------------------
# 9. Payment Callback Linkage (1061 / 577 -> Welfare Unlock & Grant)
# ---------------------------------------------------------------------------

def _split_stone_and_other_rewards(triples: List[Tuple[int, int, int]]) -> Tuple[int, List[Tuple[int, int, int]]]:
    stones = 0
    others: List[Tuple[int, int, int]] = []
    for rt, rid, cnt in triples:
        if rt == 3 and cnt > 0:
            stones += cnt
        elif rt > 0 and cnt > 0:
            others.append((rt, rid, cnt))
    return stones, others


def get_welfare_pay_products() -> Dict[str, Dict[str, Any]]:
    """汇总全部福利直购商品的价格与立即获得符石数，供 battle_data.PAY_PRODUCTS 使用。"""
    prods: Dict[str, Dict[str, Any]] = {}
    for cfg in LOGIN_FUND_BUY.values():
        pid = cfg.get('productid', '')
        if pid and pid != '-1':
            stones, _ = _split_stone_and_other_rewards(cfg.get('rewards', []))
            prods[pid] = {'price': int(cfg['price']), 'points': stones, 'bonus': 0, 'items': [], 'no_first_double': True}
    for cfg in FUND_BUY_COMMON.values():
        pid = cfg.get('productid', '')
        if pid and pid != '-1':
            stones, _ = _split_stone_and_other_rewards(cfg.get('rewards', []))
            prods[pid] = {'price': int(cfg['price']), 'points': stones, 'bonus': 0, 'items': [], 'no_first_double': True}
    for cfg in MONTH_CARDS.values():
        pid = cfg.get('productid', '')
        if pid and pid != '-1':
            stones, _ = _split_stone_and_other_rewards(cfg.get('buy_reward', []))
            prods[pid] = {'price': int(cfg['price']), 'points': stones, 'bonus': 0, 'items': [], 'no_first_double': True}
    for cfg in DAILY_GIFTS.values():
        pid = cfg.get('productid', '')
        if pid and pid != '-1':
            prods[pid] = {'price': int(cfg['recharge_num']), 'points': 0, 'bonus': 0, 'items': [], 'no_first_double': True}
    for cfg in CUSTOMIZING_TABLE.values():
        pid = cfg.get('productid', '')
        if pid and pid != '-1':
            prods[pid] = {'price': int(cfg['price']), 'points': 0, 'bonus': 0, 'items': [], 'no_first_double': True}
    for cfg in list(HERO_STAR_TABLE.values()) + list(HERO_QUAL_TABLE.values()):
        pid = cfg.get('productid', '')
        if pid and pid != '-1' and pid not in prods:
            prods[pid] = {'price': int(cfg['price']), 'points': 0, 'bonus': 0, 'items': [], 'no_first_double': True}
    for cfg in LOTTERY_GIFT_TABLE.values():
        pid = cfg.get('productid', '')
        if pid and pid != '-1':
            prods[pid] = {'price': int(cfg['price']), 'points': 0, 'bonus': 0, 'items': [], 'no_first_double': True}
    return prods


def _unlock_hero_gift_by_product(state_key: str, table: Dict[int, Dict[str, Any]], goods_id: str) -> bool:
    matched = [cfg for cfg in table.values() if cfg.get('productid') == goods_id]
    if not matched:
        return False
    wf = _welfare_state()
    hg = wf.setdefault(state_key, {})
    owned_heroes = {int(c.get('entry', 0)) for c in battle_data.PROGRESS_STATE.get('cards', []) if isinstance(c, dict)}
    candidates = [cfg for cfg in matched if int(cfg.get('hero_id', 0)) in owned_heroes]
    if not candidates:
        candidates = matched
    changed = False
    for cfg in candidates:
        seid = str(cfg['entry'])
        item = hg.setdefault(seid, {'buy_number': 0, 'buy_reward': 0, 'free_reward': 0})
        new_mask, ok = _set_next_bit(int(item.get('buy_number', 0)), int(cfg['limit']))
        if ok:
            item['buy_number'] = new_mask
            changed = True
    return changed


def on_pay_product_settled(goods_id: str, buy_count: int = 1) -> None:
    """在 1061(C2S_QUERYTXBALANCE) 或 577(C2S_REQQUERYORDERID) 结算后联动更新对应福利状态与奖励。"""
    st = battle_data.PROGRESS_STATE
    wf = _welfare_state()

    # 1) 签到基金 (locojoy.wechat.fund.sign.in.1 / .2)
    for eid, cfg in LOGIN_FUND_BUY.items():
        if cfg.get('productid') == goods_id:
            lf = _normalize_login_fund(wf)
            if eid == 0:
                lf['cur_buy_one'] = True
            elif eid == 1:
                lf['cur_buy_two'] = True
            _, others = _split_stone_and_other_rewards(cfg.get('rewards', []))
            if others:
                _grant_rewards(others, st, multiplier=buy_count)
            return

    # 2) 5 种成长基金 (level / duplicate / elite / dark / dark.elite)
    for ftype, cfg in FUND_BUY_COMMON.items():
        if cfg.get('productid') == goods_id:
            fstate = _ensure_fund_state(ftype)
            if not fstate.get('isBuy', 0):
                fstate['isBuy'] = 1
                fstate['welfareNumber'] = int(fstate.get('welfareNumber', 10)) + 1
            _, others = _split_stone_and_other_rewards(cfg.get('rewards', []))
            if others:
                _grant_rewards(others, st, multiplier=buy_count)
            return

    # 3) 月卡 / 周卡 (locojoy.wechat.new.week.1 / .month.1)
    for eid, cfg in MONTH_CARDS.items():
        if cfg.get('productid') == goods_id:
            _get_month_card_list()
            mc = wf.setdefault('monthCards', {})
            now = int(time.time())
            item = mc.setdefault(str(eid), {
                'month_card_entry': eid,
                'month_card_over_time': now,
                'month_card_sign_time': 0,
            })
            base_t = max(now, int(item.get('month_card_over_time', now)))
            item['month_card_over_time'] = base_t + int(cfg.get('continue_time', 2592000)) * buy_count
            _, others = _split_stone_and_other_rewards(cfg.get('buy_reward', []))
            if others:
                _grant_rewards(others, st, multiplier=buy_count)
            return

    # 4) 每日 / 每周 / 每月礼包
    for eid, cfg in DAILY_GIFTS.items():
        if cfg.get('productid') == goods_id:
            dg = _reset_expired_daily_gifts(wf)
            cur = int(dg.get(str(eid), 0))
            if cur + buy_count <= int(cfg['max_sell_count']):
                _grant_rewards(cfg.get('rewards', []), st, multiplier=buy_count)
                dg[str(eid)] = cur + buy_count
                pending_map = wf.setdefault('dailyGiftsPendingClaim', {})
                pending_map[str(eid)] = int(pending_map.get(str(eid), 0)) + buy_count
            return

    # 5) 私人定制
    for eid, cfg in CUSTOMIZING_TABLE.items():
        if cfg.get('productid') == goods_id:
            cm = wf.setdefault('customizing', {})
            item = cm.setdefault(str(eid), {'buy_number': 0, 'buy_reward': 0, 'index_list': []})
            new_mask, ok = _set_next_bit(int(item.get('buy_number', 0)), int(cfg['limit']))
            if ok:
                item['buy_number'] = new_mask
            return

    # 6) 英雄星级 / 品质礼包
    if _unlock_hero_gift_by_product('heroStar', HERO_STAR_TABLE, goods_id):
        return
    if _unlock_hero_gift_by_product('heroQual', HERO_QUAL_TABLE, goods_id):
        return

    # 7) 超级召唤礼包
    for eid, cfg in LOTTERY_GIFT_TABLE.items():
        if cfg.get('productid') == goods_id:
            lg = wf.setdefault('lotteryGifts', {})
            item = lg.setdefault(str(eid), {'buy_number': 0, 'buy_reward': 0})
            cur = int(item.get('buy_number', 0))
            if cur + buy_count <= int(cfg['limit']):
                _grant_rewards(cfg.get('rewards', []), st, multiplier=buy_count)
                item['buy_number'] = cur + buy_count
                item['buy_reward'] = 1
            return


def _register_pay_hooks() -> None:
    for pid, meta in get_welfare_pay_products().items():
        battle_data.PAY_PRODUCTS.setdefault(pid, meta)
    battle_data.set_pay_settled_callback(on_pay_product_settled)


_register_pay_hooks()
