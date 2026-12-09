"""MT2 wire format: frame header + FastBuf primitives.

Status: hypothesis layer. The frame layout below is derived from SocketMgr
fields (HeaderSize / OpcodeType / version / option / PackageOptionMaskCompress)
and the client log format

    [NetMessage: Size={0}, TotalSize:{1}, Version={2}, OpCode={3} Conent:{4}]

It must be validated against a real captured frame (docs/frame_format.md).
Everything here is pure functions so the parser can be corrected without
touching handlers.

FastBuf: field order equals the C# class field declaration order in
il2cpp/dump.cs. Primitives are little-endian; strings are varint length +
UTF-8; collections are varint count + elements.
"""
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ---------------------------------------------------------------- varint

def put_uvarint(out: bytearray, value: int) -> None:
    if value < 0:
        raise ValueError('uvarint from negative')
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            return


def get_uvarint(data: bytes, pos: int = 0, limit: int = 10) -> Tuple[int, int]:
    value = 0
    shift = 0
    for i in range(limit):
        if pos + i >= len(data):
            raise ValueError('truncated varint')
        b = data[pos + i]
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, pos + i + 1
        shift += 7
    raise ValueError('varint too long')


def put_zigzag(out: bytearray, value: int) -> None:
    put_uvarint(out, (value << 1) ^ (value >> 63) if value < 0 else value << 1)


def get_zigzag(data: bytes, pos: int = 0) -> Tuple[int, int]:
    v, pos = get_uvarint(data, pos)
    return (v >> 1) ^ -(v & 1), pos


# ---------------------------------------------------------------- primitives

class FastBufWriter:
    def __init__(self) -> None:
        self.buf = bytearray()

    def u8(self, v: int) -> 'FastBufWriter':
        if not 0 <= v <= 0xFF:
            raise ValueError('u8 out of range')
        self.buf.append(v)
        return self

    def bool(self, v: bool) -> 'FastBufWriter':
        self.buf.append(1 if v else 0)
        return self

    def i16(self, v: int) -> 'FastBufWriter':
        self.buf += int(v).to_bytes(2, 'little', signed=True)
        return self

    def u16(self, v: int) -> 'FastBufWriter':
        if not 0 <= v <= 0xFFFF:
            raise ValueError('u16 out of range')
        self.buf += int(v).to_bytes(2, 'little', signed=False)
        return self

    def i32(self, v: int) -> 'FastBufWriter':
        self.buf += int(v).to_bytes(4, 'little', signed=True)
        return self

    def u32(self, v: int) -> 'FastBufWriter':
        self.buf += int(v).to_bytes(4, 'little', signed=False)
        return self

    def i64(self, v: int) -> 'FastBufWriter':
        self.buf += int(v).to_bytes(8, 'little', signed=True)
        return self

    def varint(self, v: int) -> 'FastBufWriter':
        put_uvarint(self.buf, v)
        return self

    def string(self, s: Optional[str]) -> 'FastBufWriter':
        raw = b'' if s is None else s.encode('utf-8')
        self.u16(len(raw))
        self.buf += raw
        return self

    def bytes(self, b: bytes) -> 'FastBufWriter':
        self.varint(len(b))
        self.buf += b
        return self

    def getvalue(self) -> bytes:
        return bytes(self.buf)


class FastBufReader:
    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.data = data
        self.pos = pos

    def _take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise ValueError('truncated buffer')
        chunk = self.data[self.pos:self.pos + n]
        self.pos += n
        return chunk

    def u8(self) -> int:
        return self._take(1)[0]

    def bool(self) -> bool:
        return self.u8() != 0

    def i16(self) -> int:
        return int.from_bytes(self._take(2), 'little', signed=True)

    def u16(self) -> int:
        return int.from_bytes(self._take(2), 'little', signed=False)

    def i32(self) -> int:
        return int.from_bytes(self._take(4), 'little', signed=True)

    def u32(self) -> int:
        return int.from_bytes(self._take(4), 'little', signed=False)

    def i64(self) -> int:
        return int.from_bytes(self._take(8), 'little', signed=True)

    def varint(self) -> int:
        v, self.pos = get_uvarint(self.data, self.pos)
        return v

    def string(self) -> str:
        n = self.u16()
        return self._take(n).decode('utf-8', 'replace')

    def bytes(self) -> bytes:
        n = self.varint()
        return self._take(n)


# ---------------------------------------------------------------- frame

# Verified against captured C2S_Login frame (docs/frame_format.md):
# [option u8][version u32 LE][total_size u32 LE][opcode u16 LE][payload]
HEADER_LEN = 11
VERSION_DEFAULT = 0x00020A01
OPTION_NONE = 0
OPTION_COMPRESSED = 1  # matches PackageOptionMaskCompress being a mask bit


@dataclass
class Frame:
    opcode: int
    payload: bytes = b''
    version: int = VERSION_DEFAULT
    option: int = OPTION_NONE
    header_len: int = HEADER_LEN

    def pack(self) -> bytes:
        total = self.header_len + len(self.payload)
        out = bytearray()
        out.append(self.option & 0xFF)
        out += (self.version & 0xFFFFFFFF).to_bytes(4, 'little')
        out += total.to_bytes(4, 'little')
        out += (self.opcode & 0xFFFF).to_bytes(2, 'little')
        if self.header_len > HEADER_LEN:
            out += b'\x00' * (self.header_len - HEADER_LEN)
        out += self.payload
        return bytes(out)


def parse_frame(data: bytes) -> Frame:
    if len(data) < HEADER_LEN:
        raise ValueError('short frame')
    option = data[0]
    version = int.from_bytes(data[1:5], 'little')
    total = int.from_bytes(data[5:9], 'little')
    opcode = int.from_bytes(data[9:11], 'little')
    header_len = HEADER_LEN
    if total < header_len or total > len(data):
        raise ValueError('implausible total size: %d (buffer %d)' % (total, len(data)))
    payload = data[header_len:total]
    return Frame(opcode=opcode, payload=payload, version=version, option=option, header_len=header_len)


def split_stream(blob: bytes) -> List[Frame]:
    """Parse concatenated frames (server may batch several frames per packet)."""
    frames = []
    pos = 0
    while pos + HEADER_LEN <= len(blob):
        total = int.from_bytes(blob[pos + 5:pos + 9], 'little')
        if total < HEADER_LEN or pos + total > len(blob):
            break
        frames.append(parse_frame(blob[pos:pos + total]))
        pos += total
    return frames


OP_C2S_LOGIN = 1
OP_S2C_LOGIN = 2
OP_C2S_REGISTER = 3
OP_S2C_REGISTER = 4
OP_C2S_GETUSERINFO = 7
OP_S2C_GETUSERINFO = 8
OP_C2S_GETCARDBAG = 9
OP_S2C_GETCARDBAG = 16
OP_C2S_GETEQUIPMENTBAG = 17
OP_S2C_GETEQUIPMENTBAG = 18
OP_C2S_GETCOURAGESHOPINFO = 307
OP_S2C_GETCOURAGESHOPINFO = 308
OP_C2S_GETGUILDDUPINFO = 1573
OP_S2C_GETGUILDDUPINFO = 1574


def decode_c2s_login(payload: bytes) -> dict:
    r = FastBufReader(payload)
    return {
        'account_id': r.i64(),
        'account_name': r.string(),
        'mac': r.string(),
        'platform': r.i32(),
        'token': r.string(),
        'sessionId': r.string(),
        'childPlatform': r.i32(),
        'device_os_type': r.i32(),
        'device_type': r.string(),
        'idfa': r.string(),
        'idfv': r.string(),
        'use_macaddr_login': r.bool(),
        'channel_id': r.string(),
        'server_id': r.i32(),
        'plat_info': r.i32(),
        'status': r.i32(),
        'os_version': r.string(),
        'os': r.string(),
        'scene': r.string(),
    }


def encode_s2c_login(
    userid: int = 10001,
    key: int = 123456,
    protocol_key: int = 0,
    server_time: int = 0,
    time_zone: int = 8,
    newbie: int = 0,
    account_name: str = 'mt2crack1',
    version: str = '2.10.1',
    result: int = 0,
) -> bytes:
    w = FastBufWriter()
    w.i32(result)
    w.i64(userid)
    w.i32(key)
    w.i32(protocol_key)
    w.u32(server_time)
    w.i32(time_zone)
    w.i32(newbie)
    w.string(account_name)
    w.string(version)
    return Frame(opcode=OP_S2C_LOGIN, payload=w.getvalue()).pack()


def encode_s2c_get_user_info(
    name: str = 'mt2crack1',
    level: int = 1,
    gold: int = 100000,
    stone: int = 10000,
    phy_force: int = 120,
    max_phy_force: int = 120,
    battle_power: int = 1000,
    result: int = 0,
    is_shen_he_fu: bool = False,
) -> bytes:
    w = FastBufWriter()
    w.i32(result)
    w.bool(is_shen_he_fu)

    # User (TypeDefIndex: 9515)
    w.string(name)
    w.i32(1)                  # face
    w.i32(level)
    w.i32(0)                  # titleEntry
    w.i32(0)                  # exp
    w.i32(phy_force)
    w.i32(max_phy_force)
    w.i32(0).i32(0)           # Token: token, token_pass_time
    w.i32(battle_power)
    w.i32(0)                  # FactionType
    w.i64(gold)
    w.i32(stone)
    for _ in range(9):        # courage..passTime
        w.i32(0)
    w.string('')              # signature
    w.i32(0)                  # eq
    for _ in range(3):        # VipData
        w.i32(0)
    for _ in range(19):       # VipLevel
        w.i32(0)
    for _ in range(6):        # registrationCount..goldKey
        w.i32(0)
    w.string('')              # myInviteCode
    w.bool(False)             # bUseInviteCode
    for _ in range(16):       # phyforce_buy_times..dup_smash_times
        w.i32(0)
    w.string('')              # charge_product_id_list
    for _ in range(7):        # qq_vip_type..zero_profile_time
        w.i32(0)
    w.string('')              # zero_profile_reason
    w.i32(0)                  # mask_chat_time
    w.string('')              # mask_chat_reason
    w.i32(0)                  # frozen_time
    w.string('')              # frozen_reason
    for _ in range(11):       # auto_equip_lv_up_count..refreshSecretCount
        w.i32(0)
    w.i16(0)                  # UserLimitFuncData.data (empty list)
    for _ in range(8):        # goblinShopOpenTime..refreshLoLArenaShopCount
        w.i32(0)
    for _ in range(7):        # redpackage_enable..new_dungeons_smash_switch
        w.bool(False)
    for _ in range(3):        # qqvip_gift_state..epicweapon_can_rob_times
        w.i32(0)
    w.i64(0).i64(0)           # exp_pool, exp_pool_limit
    for _ in range(11):       # temple_badge..is_open_cross_battle
        w.i32(0)
    w.bool(False).bool(False) # qq_bind_group_enable, wx_bind_group_enable
    for _ in range(9):        # ore..championship_badge
        w.i32(0)
    w.bool(False).bool(False) # isnew_guildbattle, is_banshu
    for _ in range(3):        # wish_reward_times..enshrine_flag
        w.i32(0)
    w.u8(0).u8(0)             # first_nickname, login_gift_daynum
    w.i32(0).i32(0)           # login_gift_mark, server_start_time
    w.bool(False)             # weixin_pc_rewarded
    w.i32(0).i32(0)           # weixin_gold_enjoy, guide_dot_step

    # NewServerGiftInfo
    w.i32(0).i32(0).i16(0).i32(0).i32(0).i32(0).i64(0).i64(0)
    # FirstChargeState
    w.i16(0).i32(0).i32(0).i16(0)
    # LimitGiftInfos
    w.i16(0)
    # ArenaRankGiftInfo
    w.i16(0).i32(0).i32(0)
    # BossRankGiftInfo
    w.i16(0).i32(0).i32(0)
    # PoleBossInfo
    w.i32(0).i16(0)
    # items (List<LocojoyActivityItem>)
    w.i16(0)
    # war_order_open_mark
    w.bool(False)
    # GuildBattleData
    w.i32(0).i32(0)
    # game_circle_reward_mark, fmcount, jjcount
    w.i32(0).i64(0).i64(0)
    # campwar_stone..refreshCampWarShopTime
    w.i32(0).i32(0).i32(0)
    # guildtoken, guildgolds
    w.i64(0).i64(0)
    # guildgoldcd..refreshGuildCoinShopTime
    w.i32(0).i32(0).i32(0).i32(0)

    return Frame(opcode=OP_S2C_GETUSERINFO, payload=w.getvalue()).pack()


def encode_s2c_get_guild_dup_info(result: int = 0) -> bytes:
    w = FastBufWriter()
    w.i32(result)
    w.i16(0)  # guildDupStatusInfo (empty list)
    return Frame(opcode=OP_S2C_GETGUILDDUPINFO, payload=w.getvalue()).pack()


def encode_s2c_get_card_bag(result: int = 0) -> bytes:
    w = FastBufWriter()
    w.i32(result)
    w.i16(0).i16(0).i16(0).i16(0)  # cardList, cardEquipSlots, equips, camp_attrs
    return Frame(opcode=OP_S2C_GETCARDBAG, payload=w.getvalue()).pack()


def encode_s2c_get_equipment_bag(result: int = 0) -> bytes:
    w = FastBufWriter()
    w.i32(result)
    w.i16(0)  # equipList
    return Frame(opcode=OP_S2C_GETEQUIPMENTBAG, payload=w.getvalue()).pack()


def encode_s2c_get_courage_shop_info(result: int = 0) -> bytes:
    w = FastBufWriter()
    w.i32(result)
    w.i16(0)  # itemList
    return Frame(opcode=OP_S2C_GETCOURAGESHOPINFO, payload=w.getvalue()).pack()
