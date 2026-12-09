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
        self.varint(len(raw))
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
        n = self.varint()
        return self._take(n).decode('utf-8', 'replace')

    def bytes(self) -> bytes:
        n = self.varint()
        return self._take(n)


# ---------------------------------------------------------------- frame

# Layout guess: [total_size u32][version u8][opcode u16][option u8][payload]
# total_size counts the whole frame including the header.
HEADER_LEN = 8
VERSION_DEFAULT = 0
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
        out += total.to_bytes(4, 'little')
        out.append(self.version & 0xFF)
        out += (self.opcode & 0xFFFF).to_bytes(2, 'little')
        out.append(self.option & 0xFF)
        if self.header_len > 8:
            out += b'\x00' * (self.header_len - 8)
        out += self.payload
        return bytes(out)


def parse_frame(data: bytes) -> Frame:
    if len(data) < 8:
        raise ValueError('short frame')
    total = int.from_bytes(data[0:4], 'little')
    version = data[4]
    opcode = int.from_bytes(data[5:7], 'little')
    option = data[7]
    header_len = 8
    if total < header_len or total > len(data):
        raise ValueError('implausible total size: %d (buffer %d)' % (total, len(data)))
    payload = data[header_len:max(header_len, min(total, len(data)))]
    return Frame(opcode=opcode, payload=payload, version=version, option=option, header_len=header_len)


def split_stream(blob: bytes) -> List[Frame]:
    """Parse concatenated frames (server may batch several frames per packet)."""
    frames = []
    pos = 0
    while pos + 8 <= len(blob):
        total = int.from_bytes(blob[pos:pos + 4], 'little')
        if total < 8 or pos + total > len(blob):
            break
        frames.append(parse_frame(blob[pos:pos + total]))
        pos += total
    return frames
