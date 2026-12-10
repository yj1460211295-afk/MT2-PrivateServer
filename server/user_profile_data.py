"""玩家基础信息修改协议处理（头像、头像框、昵称、签名、称号、符石购买体力）."""
import datetime
from typing import Any, Dict, Optional

import battle_data
import codec
import fastbuf_auto


def _skip_session(payload: bytes) -> Optional[codec.FastBufReader]:
    """跳过 16 字节 Session 头（userid: i64, key: i32, protocolKey: i32）."""
    if len(payload) < 16:
        return None
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    return r


def _pack_auto(s2c_opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(class_name, overrides)
    return codec.Frame(opcode=s2c_opcode, payload=payload).pack()


def build_s2c_set_head(payload: bytes) -> bytes:
    """处理 C2S_SETHEAD(1027)：解析 headEntry 并持久化到 PROGRESS_STATE."""
    head_entry = int(battle_data.PROGRESS_STATE.get('headEntry', 1))
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        head_entry = r.i32()
        battle_data.PROGRESS_STATE['headEntry'] = head_entry
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(1028, 'S2C_SetHead', {'result': 0, 'headEntry': head_entry})


def build_s2c_change_head_frame(payload: bytes) -> bytes:
    """处理 C2S_CHANGEHEADFRAME(1639)：解析 headFrameEntry 并持久化."""
    frame_entry = int(battle_data.PROGRESS_STATE.get('headFrameEntry', 0))
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 2:
        frame_entry = r.i16()
        battle_data.PROGRESS_STATE['headFrameEntry'] = frame_entry
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return _pack_auto(1640, 'S2C_ChangeHeadFrame', {'result': 0, 'headFrameEntry': frame_entry})


def build_s2c_req_head_frame_list() -> bytes:
    """处理 C2S_REQHEADFRAMELIST(1637)：返回头像框列表."""
    cur_frame = int(battle_data.PROGRESS_STATE.get('headFrameEntry', 0))
    frames = []
    if cur_frame > 0:
        frames.append({
            'headFrameEntry': cur_frame,
            'bActive': True,
            'currProgress': 1,
            'totalProgress': 1,
        })
    return _pack_auto(1638, 'S2C_GetHeadFrameList', {'result': 0, 'headFrame': frames})


def build_s2c_modify_nickname(payload: bytes) -> bytes:
    """处理 C2S_MODIFYNICKNAME(295)：更新玩家昵称并持久化."""
    st = battle_data.PROGRESS_STATE
    name = str(st.get('name', 'mt2crack1'))
    step = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            new_name = r.string()
            if len(payload) - r.pos >= 4:
                step = r.i32()
            if new_name:
                name = new_name
                st['name'] = name
                battle_data.save_progress(st)
        except ValueError:
            pass
    return _pack_auto(296, 'S2C_ModifyNickName', {
        'result': 0,
        'name': name,
        'stone': int(st.get('stone', 10000)),
        'cdTime': 0,
        'step': step,
        'first_nickname': 0,
    })


def build_s2c_set_signature(payload: bytes) -> bytes:
    """处理 C2S_SETSIGNATURE(291)：更新个性签名并持久化."""
    st = battle_data.PROGRESS_STATE
    sig = str(st.get('signature', ''))
    r = _skip_session(payload)
    if r is not None:
        try:
            sig = r.string()
            st['signature'] = sig
            battle_data.save_progress(st)
        except ValueError:
            pass
    return _pack_auto(292, 'S2C_SetSignature', {'result': 0, 'signature': sig})


def build_s2c_set_user_title(payload: bytes) -> bytes:
    """处理 C2S_SETUSERTITLE(313)：更新玩家称号并持久化."""
    st = battle_data.PROGRESS_STATE
    title_entry = int(st.get('titleEntry', 0))
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        title_entry = r.i32()
        st['titleEntry'] = title_entry
        battle_data.save_progress(st)
    return _pack_auto(320, 'S2C_SetUserTitle', {
        'result': 0,
        'cur_title': title_entry,
        'title_time': 0,
    })


def build_s2c_runestone_purchase(payload: bytes) -> bytes:
    """处理 C2S_RUNESTONEPURCHASE(305 -> 306)：符石购买体力等."""
    st = battle_data.PROGRESS_STATE
    ptype = 0
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        ptype = r.i32()
        if len(payload) - r.pos >= 4:
            _param = r.i32()

    status = battle_data.get_phyforce_buy_status(st)
    cur_times = status['phyforce_buy_times']
    max_times = status['max_phy_buy_times']
    cost = status['buy_phy_cost']
    cur_stone = int(st.get('stone', 10000))
    cur_phy = int(st.get('phyForce', 120))

    if ptype == 0:  # RunestonePurchaseType.E_RPT_PhyForce
        if cur_times >= max_times:
            return _pack_auto(306, 'S2C_RunestonePurchase', {
                'result': 1301,  # OpResult_Not_Enough_Buy_Phyforce_Times
                'type': ptype,
                'stone': cur_stone,
                'phyForce': cur_phy,
                'phyforce_buy_times': cur_times,
                'max_phy_buy_times': max_times,
                'buy_phy_cost': cost,
            })
        if cur_stone < cost:
            return _pack_auto(306, 'S2C_RunestonePurchase', {
                'result': 111,  # OpResult_Not_Enough_Stone
                'type': ptype,
                'stone': cur_stone,
                'phyForce': cur_phy,
                'phyforce_buy_times': cur_times,
                'max_phy_buy_times': max_times,
                'buy_phy_cost': cost,
            })
        new_stone = cur_stone - cost
        new_phy = cur_phy + battle_data.PHYFORCE_BUY_AMOUNT
        new_times = cur_times + 1
        st['stone'] = new_stone
        st['phyForce'] = new_phy
        st['phyForceBuyTimes'] = new_times
        st['phyForceBuyDate'] = datetime.date.today().isoformat()
        try:
            import huodong_data
            huodong_data._record_stone_consumed(st, cost)
        except Exception:
            pass
        battle_data.save_progress(st)
        return _pack_auto(306, 'S2C_RunestonePurchase', {
            'result': 0,
            'type': ptype,
            'stone': new_stone,
            'phyForce': new_phy,
            'phyforce_buy_times': new_times,
            'max_phy_buy_times': max_times,
            'buy_phy_cost': battle_data.get_phy_buy_cost(new_times),
        })

    return _pack_auto(306, 'S2C_RunestonePurchase', {
        'result': 0,
        'type': ptype,
        'stone': cur_stone,
        'phyForce': cur_phy,
        'phyforce_buy_times': cur_times,
        'max_phy_buy_times': max_times,
        'buy_phy_cost': cost,
    })


def handle_user_profile_packet(opcode: int, payload: bytes) -> Optional[bytes]:
    """统一分发玩家基础信息修改相关请求，未命中返回 None."""
    if opcode == 305:
        return build_s2c_runestone_purchase(payload)
    if opcode == 1027:
        return build_s2c_set_head(payload)
    if opcode == 1639:
        return build_s2c_change_head_frame(payload)
    if opcode == 1637:
        return build_s2c_req_head_frame_list()
    if opcode == 295:
        return build_s2c_modify_nickname(payload)
    if opcode == 291:
        return build_s2c_set_signature(payload)
    if opcode == 313:
        return build_s2c_set_user_title(payload)
    return None
