# -*- coding: utf-8 -*-
"""公共直购与充值结算模块。

统一收口所有直购/充值入口：
- C2S_ReqPayOrderId(569 -> 576)
- C2S_ReqQueryOrderId(577 -> 578)
- C2S_QueryTxBalance(1061 -> 1062)
- 战令、节日礼包、限时礼包、福利直购等商品表加载、订单解析、结算发奖与多回调分发
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import codec
import fastbuf_auto


DEFAULT_FALLBACK_GOODS_ID = 'locojoy.immt.d.chs.6'

# 多模块结算回调注册表：(goods_id, buy_count) -> None
_PAY_SETTLED_CALLBACKS: List[Callable[[str, int], None]] = []


@dataclass
class ParsedPayOrder:
    order_id: str
    goods_id: str
    buy_count: int
    is_reusable: bool = False


@dataclass
class SettleResult:
    added_stone: int
    vip_exp_added: int
    already_settled: bool
    goods_id: str


def register_pay_callback(callback: Optional[Callable[[str, int], None]], *, replace: bool = False) -> None:
    """注册订单结算后的联动回调；默认支持多模块共存，不互相覆盖。"""
    if replace:
        _PAY_SETTLED_CALLBACKS.clear()
    if callback is not None and callback not in _PAY_SETTLED_CALLBACKS:
        _PAY_SETTLED_CALLBACKS.append(callback)


def clear_pay_callbacks() -> None:
    _PAY_SETTLED_CALLBACKS.clear()


def _parse_reward_triples(expr: str) -> List[Tuple[int, int, int]]:
    out: List[Tuple[int, int, int]] = []
    if not expr or expr == '-1':
        return out
    for part in expr.split('#'):
        segs = part.strip().split('|')
        if len(segs) < 3:
            continue
        try:
            rt = int(segs[0])
            rid = int(segs[1])
            cnt = int(segs[2])
        except ValueError:
            continue
        if rt > 0 and cnt > 0:
            out.append((rt, rid, cnt))
    return out


def _split_rewards(triples: List[Tuple[int, int, int]]) -> Tuple[int, int, List[Tuple[int, int]]]:
    """拆分为 (立即符石, 金币, [(item_id, count), ...])。"""
    stones = 0
    gold = 0
    items: List[Tuple[int, int]] = []
    for rt, rid, cnt in triples:
        if rt == 3:
            stones += cnt
        elif rt == 2:
            gold += cnt
        elif rid > 0:
            items.append((rid, cnt))
    return stones, gold, items


def load_extra_pay_products(tsv_dir: str) -> Dict[str, Dict[str, Any]]:
    """补充加载战令、节日礼包、限时礼包、连充等尚未在 pay_order_config 中的直购商品。"""
    prods: Dict[str, Dict[str, Any]] = {}
    if not tsv_dir or not os.path.isdir(tsv_dir):
        return prods

    # 1) battle_pass_charge_config.tsv.bytes (战令直购)
    p_bp = os.path.join(tsv_dir, 'battle_pass_charge_config.tsv.bytes')
    if os.path.exists(p_bp):
        with open(p_bp, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 6 and c[3].strip():
                    pid = c[3].strip()
                    price = int(c[4]) if c[4].lstrip('-').isdigit() else 0
                    pts = int(c[5]) if c[5].lstrip('-').isdigit() else 0
                    bonus = int(c[6]) if c[6].lstrip('-').isdigit() else 0
                    prods.setdefault(pid, {
                        'price': max(0, price),
                        'points': max(0, pts),
                        'bonus': max(0, bonus),
                        'items': [],
                        'gold': 0,
                        'no_first_double': True,
                    })

    # 2) festival_gift_config.tsv.bytes (节日直购礼包)
    p_fest = os.path.join(tsv_dir, 'festival_gift_config.tsv.bytes')
    if os.path.exists(p_fest):
        with open(p_fest, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 4 and c[3].strip():
                    pid = c[3].strip()
                    price = int(c[1]) if c[1].lstrip('-').isdigit() else 0
                    stones, gold, items = _split_rewards(_parse_reward_triples(c[4].strip()))
                    prods.setdefault(pid, {
                        'price': max(0, price),
                        'points': stones,
                        'bonus': 0,
                        'items': items,
                        'gold': gold,
                        'no_first_double': True,
                    })

    # 3) time_limit_gift_config.tsv.bytes (限时特惠直购礼包)
    p_tlg = os.path.join(tsv_dir, 'time_limit_gift_config.tsv.bytes')
    if os.path.exists(p_tlg):
        with open(p_tlg, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 8 and c[7].strip():
                    pid = c[7].strip()
                    price = int(c[5]) if c[5].lstrip('-').isdigit() else 0
                    stones, gold, items = _split_rewards(_parse_reward_triples(c[8].strip()))
                    prods.setdefault(pid, {
                        'price': max(0, price),
                        'points': stones,
                        'bonus': 0,
                        'items': items,
                        'gold': gold,
                        'no_first_double': True,
                    })

    # 4) limit_gift_config.tsv.bytes (限时弹窗直购礼包)
    p_lg = os.path.join(tsv_dir, 'limit_gift_config.tsv.bytes')
    if os.path.exists(p_lg):
        with open(p_lg, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                if len(c) > 25 and c[10].strip():
                    pid = c[10].strip()
                    price = int(c[8]) if c[8].lstrip('-').isdigit() else 0
                    triples: List[Tuple[int, int, int]] = []
                    for base in (11, 14, 17, 20, 23):
                        try:
                            rt = int(c[base])
                            rid = int(c[base + 1])
                            cnt = int(c[base + 2])
                        except ValueError:
                            continue
                        if rt > 0 and cnt > 0:
                            triples.append((rt, rid, cnt))
                    stones, gold, items = _split_rewards(triples)
                    prods.setdefault(pid, {
                        'price': max(0, price),
                        'points': stones,
                        'bonus': 0,
                        'items': items,
                        'gold': gold,
                        'no_first_double': True,
                    })

    # 5) tencent_charge_continue_config.tsv.bytes (连充档位)
    p_cc = os.path.join(tsv_dir, 'tencent_charge_continue_config.tsv.bytes')
    if os.path.exists(p_cc):
        with open(p_cc, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                c = line.rstrip('\r\n').split('\t')
                price_val = int(c[3]) if len(c) > 3 and c[3].strip().lstrip('-').isdigit() else 6
                price_val = max(1, price_val)
                for col in c:
                    val = col.strip()
                    if val.startswith('locojoy.'):
                        prods.setdefault(val, {
                            'price': price_val,
                            'points': price_val * 10,
                            'bonus': 0,
                            'items': [],
                            'gold': 0,
                            'no_first_double': True,
                        })
                        break

    return prods


def parse_pay_token(
    pay_token: str,
    orders_state: Dict[str, Dict[str, Any]],
    pay_products: Dict[str, Dict[str, Any]],
    *,
    fallback_goods_id: str = DEFAULT_FALLBACK_GOODS_ID,
) -> ParsedPayOrder:
    """统一解析客户端回传的 payToken / orderId。

    支持格式：
    1) ORD|<goodsId>|<buyCount>|<ts>|<orderKey>
    2) <goodsId>|<createTime> (GameSDK.pay 统一回调格式)
    3) <goodsId> (已知商品 ID)
    4) orders_state 中已记录的 orderId
    5) 固定渠道号/ext 占位符 (如 '2067007001') -> 标记 is_reusable=True, order_id=''
    """
    if not pay_token:
        return ParsedPayOrder(order_id='', goods_id='', buy_count=1, is_reusable=False)

    if pay_token.startswith('ORD|'):
        parts = pay_token.split('|')
        goods_id = parts[1] if len(parts) > 1 else ''
        buy_count = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
        return ParsedPayOrder(order_id=pay_token, goods_id=goods_id, buy_count=max(1, buy_count), is_reusable=False)

    if pay_token in orders_state:
        oinfo = orders_state[pay_token]
        return ParsedPayOrder(
            order_id=pay_token,
            goods_id=str(oinfo.get('goodsId', '')),
            buy_count=max(1, int(oinfo.get('buyCount', 1))),
            is_reusable=False,
        )

    if '|' in pay_token:
        goods_id = pay_token.split('|', 1)[0]
        # GameSDK.pay() 回传的 <goodsId>|<createTime> 中 createTime 为角色创建时间常量，
        # 同一商品每次点击都会产生相同字符串，因此不能写入 settledOrders 去重（否则终身只能买一次）。
        return ParsedPayOrder(order_id='', goods_id=goods_id, buy_count=1, is_reusable=True)

    if pay_token in pay_products:
        return ParsedPayOrder(order_id='', goods_id=pay_token, buy_count=1, is_reusable=True)

    # 兼容固定渠道号 ext（如 "2067007001"）：不写入 settledOrders，避免后续点击卡死遮罩
    return ParsedPayOrder(order_id='', goods_id=fallback_goods_id, buy_count=1, is_reusable=True)


def settle_direct_purchase(
    order_id: str,
    goods_id: str,
    *,
    buy_count: int = 1,
    add_points: int = 0,
    progress_state: Dict[str, Any],
    pay_products: Dict[str, Dict[str, Any]],
    add_item_fn: Callable[..., Any],
    save_fn: Callable[[Dict[str, Any]], None],
) -> SettleResult:
    """公共直购结算方法：统一处理幂等查重、发钻/金币/道具、VIP经验、充值记录、多回调分发与持久化。"""
    settled = progress_state.setdefault('settledOrders', [])
    if order_id and order_id in settled:
        return SettleResult(added_stone=0, vip_exp_added=0, already_settled=True, goods_id=goods_id)

    buy_count = max(1, int(buy_count))
    cp = progress_state.setdefault('chargedProducts', [])
    prod = pay_products.get(goods_id)
    if prod:
        base_pts = int(prod.get('points', 60))
        bonus_pts = int(prod.get('bonus', 0))
        price_yuan = int(prod.get('price', max(1, base_pts // 10))) * buy_count
        if prod.get('no_first_double'):
            total_stone = (base_pts + bonus_pts) * buy_count
        elif goods_id and goods_id not in cp:
            total_stone = base_pts * 2 * buy_count
        else:
            total_stone = (base_pts + bonus_pts) * buy_count

        extra_gold = int(prod.get('gold', 0)) * buy_count
        if extra_gold > 0:
            progress_state['gold'] = int(progress_state.get('gold', 0)) + extra_gold

        for iid, icnt in prod.get('items', []):
            add_item_fn(iid, icnt * buy_count, save=False)
    else:
        total_stone = max(60, int(add_points))
        price_yuan = max(1, total_stone // 10)

    vip_add = price_yuan * 10
    progress_state['stone'] = int(progress_state.get('stone', 10000)) + total_stone
    progress_state['vipExp'] = int(progress_state.get('vipExp', 0)) + vip_add
    progress_state['totalRechargeYuan'] = int(progress_state.get('totalRechargeYuan', 0)) + price_yuan
    today_str = time.strftime('%Y-%m-%d')
    if progress_state.get('dailyRechargeDate') != today_str:
        progress_state['dailyRechargeDate'] = today_str
        progress_state['dailyRechargeYuan'] = price_yuan
    else:
        progress_state['dailyRechargeYuan'] = int(progress_state.get('dailyRechargeYuan', 0)) + price_yuan
    progress_state['totalRechargeCount'] = int(progress_state.get('totalRechargeCount', 0)) + 1
    hist = progress_state.setdefault('rechargeHistory', [])
    hist.append({
        'time': int(time.time()),
        'goodsId': goods_id,
        'yuan': price_yuan,
        'stone': total_stone,
        'vipExp': vip_add,
    })
    if len(hist) > 50:
        del hist[:-50]
    if goods_id and goods_id not in cp:
        cp.append(goods_id)
    if order_id:
        settled.append(order_id)
        if len(settled) > 200:
            del settled[:-100]

    if goods_id:
        for cb in list(_PAY_SETTLED_CALLBACKS):
            cb(goods_id, buy_count)

    save_fn(progress_state)
    return SettleResult(added_stone=total_stone, vip_exp_added=vip_add, already_settled=False, goods_id=goods_id)


def handle_req_pay_order_id(payload: bytes, orders_state: Dict[str, Dict[str, Any]]) -> bytes:
    """统一处理 C2S_ReqPayOrderId(569 -> 576)。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    _platform = r.i32()
    goods_id = r.string()
    buy_count = max(1, r.i32())
    _channel_id = r.i32()
    _device_id = r.string()
    order_key = r.i32()

    order_id = f"ORD|{goods_id}|{buy_count}|{int(time.time() * 1000)}|{order_key}"
    orders_state[order_id] = {'goodsId': goods_id, 'buyCount': buy_count}

    out = fastbuf_auto.encode_class('S2C_ReqPayOrderId', {
        'result': 0,
        'orderId': order_id,
        'goodsId': goods_id,
        'orderKey': order_key,
    })
    return codec.Frame(opcode=576, payload=out).pack()


def handle_req_query_order_id(
    payload: bytes,
    *,
    progress_state: Dict[str, Any],
    orders_state: Dict[str, Dict[str, Any]],
    pay_products: Dict[str, Dict[str, Any]],
    settle_fn: Callable[..., int],
    build_vip_level_fn: Callable[[int, int, int], Dict[str, Any]],
    get_vip_level_fn: Callable[[int], int],
) -> bytes:
    """统一处理 C2S_ReqQueryOrderId(577 -> 578)。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    _platform = r.i32()
    order_id = r.string()
    add_points = r.i32()

    parsed = parse_pay_token(order_id, orders_state, pay_products, fallback_goods_id=order_id)
    eff_order_id = order_id if order_id else parsed.order_id
    eff_goods_id = parsed.goods_id or order_id
    total_stone = settle_fn(eff_order_id, eff_goods_id, buy_count=parsed.buy_count, add_points=add_points)

    vip_exp = int(progress_state.get('vipExp', 0))
    vip_lv = get_vip_level_fn(vip_exp)
    cp_list = '|'.join(progress_state.get('chargedProducts', []))

    out = fastbuf_auto.encode_class('S2C_ReqQueryOrderId', {
        'result': 0,
        'orderId': order_id,
        'stone': int(progress_state.get('stone', 10000)),
        'addPoints': total_stone,
        'vip_data': {'vip_lv': vip_lv, 'vip_1_time': 0, 'vip_2_time': 0},
        'vip_level': build_vip_level_fn(vip_exp, vip_lv, change_stone=total_stone),
        'phyforce_buy_times': 0,
        'fristChargeReward': 1,
        'charge_product_id_list': cp_list,
    })
    return codec.Frame(opcode=578, payload=out).pack()


def handle_query_tx_balance(
    payload: bytes,
    *,
    progress_state: Dict[str, Any],
    orders_state: Dict[str, Dict[str, Any]],
    pay_products: Dict[str, Dict[str, Any]],
    settle_fn: Callable[..., int],
    build_vip_level_fn: Callable[[int, int, int], Dict[str, Any]],
    get_vip_level_fn: Callable[[int], int],
) -> bytes:
    """统一处理 C2S_QueryTxBalance(1061 -> 1062)。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    _open_key = r.string()
    pay_token = r.string()

    added = 0
    is_change = 0
    resp_token = ''
    if pay_token:
        parsed = parse_pay_token(pay_token, orders_state, pay_products)
        added = settle_fn(parsed.order_id, parsed.goods_id, buy_count=parsed.buy_count, add_points=0)
        # 只要客户端携带非空 payToken 发起查单，均返回 isChange=1 与原 payToken，
        # 确保 ReciveQueryTxBalance 调用 PayMgr.FinishAndUnlockPayUI() 立即关闭等待遮罩。
        is_change = 1
        resp_token = pay_token

    vip_exp = int(progress_state.get('vipExp', 0))
    vip_lv = get_vip_level_fn(vip_exp)
    out = fastbuf_auto.encode_class('S2C_QueryTxBalance', {
        'result': 0,
        'balance': int(progress_state.get('stone', 10000)),
        'vip_level': build_vip_level_fn(vip_exp, vip_lv, change_stone=added),
        'phyForce': int(progress_state.get('phyForce', 120)),
        'gold': int(progress_state.get('gold', 100000)),
        'isChange': is_change,
        'payToken': resp_token,
    })
    return codec.Frame(opcode=1062, payload=out).pack()


def handle_can_pay_flag() -> bytes:
    """统一处理 C2S_Can_Pay_Flag(1800 -> 1801)，允许客户端直购/支付。"""
    out = fastbuf_auto.encode_class('S2C_Can_Pay_Flag', {
        'result': 0,
        'flag': 1,
        'discounttype': '',
        'discounturl': '',
    })
    return codec.Frame(opcode=1801, payload=out).pack()


def handle_get_buy_goods_list(progress_state: Dict[str, Any]) -> bytes:
    """统一处理 C2S_GetBuyGoodsList(4664 -> 4665)，返回已购买商品 ID 列表(竖线分隔)。"""
    goods_ls = '|'.join(progress_state.get('chargedProducts', []))
    out = fastbuf_auto.encode_class('S2C_GetBuyGoodsList', {
        'result': 0,
        'goodsLs': goods_ls,
    })
    return codec.Frame(opcode=4665, payload=out).pack()
