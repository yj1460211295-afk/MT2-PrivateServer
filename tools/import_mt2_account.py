#!/usr/bin/env python3
"""将官方 MT2 抓包同步帧解码并转换为 MYMT 存档 (server/data/save_10001.json)。

支持的输入格式：
1. 由 tools/capture_mt2_account.py 生成的 JSON 文件（包含 frames 数组，每项含 base64 或 hex）。
2. 纯文本日志，每行包含 base64=xxx 或 hex=xxx，或直接每行一段 Base64 / 十六进制帧。

用法示例：
  python tools/import_mt2_account.py --input out/mt2_official_capture.json
  python tools/import_mt2_account.py --selftest
"""

import argparse
import base64
import json
import os
import shutil
import struct
import sys
import time
import zlib
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_DIR = os.path.join(ROOT_DIR, 'server')
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

import codec  # noqa: E402
from opcodes import OPCODE_NAMES  # noqa: E402

SCHEMA_PATH = os.path.join(SERVER_DIR, 'fastbuf_schema.json')
DEFAULT_SAVE_PATH = os.path.join(SERVER_DIR, 'data', 'save_10001.json')

# 需要关注的核心同步协议
TARGET_CLASS_BY_OPCODE = {
    2: 'S2C_Login',
    8: 'S2C_GetUserInfo',
    16: 'S2C_GetCardBag',
    18: 'S2C_GetEquipmentBag',
    68: 'S2C_GetDuplicateProgress',
    880: 'S2C_GetItemList',
}


def load_schema() -> dict:
    with open(SCHEMA_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


def _read_value(r: codec.FastBufReader, ftype: str, schema: dict, depth: int = 0) -> Any:
    """按 fastbuf_schema.json 递归反序列化 FastBuf 字段。"""
    if depth > 16:
        raise ValueError(f'FastBuf 递归过深: {ftype}')

    enums = set(schema['enums'])
    classes = schema['classes']

    if ftype in ('int', 'Int32'):
        return r.i32()
    if ftype in ('uint', 'UInt32'):
        return r.u32()
    if ftype in ('long', 'Int64'):
        return r.i64()
    if ftype in ('ulong', 'UInt64'):
        return int.from_bytes(r._take(8), 'little', signed=False)
    if ftype in ('short', 'Int16'):
        return r.i16()
    if ftype in ('ushort', 'UInt16'):
        return r.u16()
    if ftype in ('byte', 'Byte'):
        return r.u8()
    if ftype in ('bool', 'Boolean'):
        return r.bool()
    if ftype in ('float', 'Single'):
        return struct.unpack('<f', r._take(4))[0]
    if ftype in ('string', 'String'):
        return r.string()
    if ftype.startswith('List<') and ftype.endswith('>'):
        count = r.i16()
        inner = ftype[5:-1].strip()
        return [_read_value(r, inner, schema, depth + 1) for _ in range(max(0, count))]
    if ftype.endswith('[]'):
        count = r.i16()
        inner = ftype[:-2].strip()
        return [_read_value(r, inner, schema, depth + 1) for _ in range(max(0, count))]
    if ftype in classes or ftype.split('.')[-1] in classes:
        cname = ftype if ftype in classes else ftype.split('.')[-1]
        obj: Dict[str, Any] = {}
        for sub_type, sub_name in classes[cname]:
            obj[sub_name] = _read_value(r, sub_type, schema, depth + 1)
        return obj
    if ftype in enums or ftype.split('.')[-1] in enums:
        return r.i32()
    raise ValueError(f'不支持的 FastBuf 类型: {ftype}')


def decode_class(class_name: str, payload: bytes, schema: dict) -> Dict[str, Any]:
    """将 FastBuf 二进制负载解码为字典。"""
    if class_name not in schema['classes']:
        raise KeyError(f'未知 FastBuf 类: {class_name}')
    r = codec.FastBufReader(payload)
    out: Dict[str, Any] = {}
    for ftype, fname in schema['classes'][class_name]:
        out[fname] = _read_value(r, ftype, schema, 0)
    return out


def unpack_frame_payload(frame: codec.Frame) -> bytes:
    """如存在压缩标记则解压帧负载。"""
    if frame.option & codec.OPTION_COMPRESSED:
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS, 16 + zlib.MAX_WBITS):
            try:
                return zlib.decompress(frame.payload, wbits)
            except zlib.error:
                continue
    return frame.payload


def load_frames_from_file(path: str) -> List[codec.Frame]:
    """从 JSON 录包或文本日志中提取所有有效帧。"""
    with open(path, 'r', encoding='utf-8') as f:
        raw_text = f.read().strip()

    blobs: List[bytes] = []
    if raw_text.startswith('{') or raw_text.startswith('['):
        data = json.loads(raw_text)
        entries = data.get('frames', data) if isinstance(data, dict) else data
        for item in entries:
            if isinstance(item, str):
                blobs.append(_decode_blob_str(item))
            elif isinstance(item, dict):
                if item.get('base64'):
                    blobs.append(base64.b64decode(item['base64']))
                elif item.get('hex'):
                    blobs.append(bytes.fromhex(item['hex'].replace(' ', '')))
    else:
        for line in raw_text.splitlines():
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            blobs.append(_decode_blob_str(s))

    frames: List[codec.Frame] = []
    for blob in blobs:
        if not blob:
            continue
        frames.extend(codec.split_stream(blob))
    return frames


def _decode_blob_str(text: str) -> bytes:
    s = text.strip()
    cleaned = s.replace(' ', '')
    if len(cleaned) >= 22 and all(c in '0123456789abcdefABCDEF' for c in cleaned):
        return bytes.fromhex(cleaned)
    return base64.b64decode(s)


def convert_decoded_to_save(
    decoded_packets: Dict[str, Dict[str, Any]],
    base_save: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """将解码后的官方包数据映射为 MYMT save_10001.json 格式。"""
    save: Dict[str, Any] = dict(base_save) if base_save else {
        'normalProgress': 0,
        'passed': {},
        'level': 1,
        'exp': 0,
        'gold': 100000,
        'stone': 10000,
        'phyForce': 120,
        'cards': {},
        'items': {},
        'vipGiftBought': {},
        'settledOrders': [],
        'vipExp': 0,
        'chargedProducts': [],
        'totalRechargeYuan': 0,
        'totalRechargeCount': 0,
        'rechargeHistory': [],
    }

    if 'S2C_GetUserInfo' in decoded_packets:
        u = decoded_packets['S2C_GetUserInfo'].get('userInfo', {})
        if u:
            save['level'] = int(u.get('level', save.get('level', 1)))
            save['exp'] = int(u.get('exp', save.get('exp', 0)))
            save['gold'] = int(u.get('gold', save.get('gold', 0)))
            save['stone'] = int(u.get('stone', save.get('stone', 0)))
            save['phyForce'] = int(u.get('phyForce', save.get('phyForce', 120)))
            np = int(u.get('normalProgress', 0))
            if np > 0:
                save['normalProgress'] = np
            vip_level = u.get('vip_level', {}) or {}
            vip_value = int(vip_level.get('vip_value', 0) or vip_level.get('change_stone', 0) or 0)
            if vip_value > 0:
                save['vipExp'] = vip_value
            elif int((u.get('vip_data') or {}).get('vip_lv', 0)) > 0:
                save['vipExp'] = int(u['vip_data']['vip_lv']) * 1000

    if 'S2C_GetDuplicateProgress' in decoded_packets:
        dp = decoded_packets['S2C_GetDuplicateProgress']
        np = int(dp.get('normalProgress', 0))
        if np >= 0:
            save['normalProgress'] = np

    # 根据 normalProgress 补齐已通关星级映射
    np_val = int(save.get('normalProgress', 0))
    if np_val > 0:
        passed = dict(save.get('passed', {}))
        for idx in range(np_val):
            passed.setdefault(str(idx), 3)
        save['passed'] = passed

    if 'S2C_GetCardBag' in decoded_packets:
        card_list = decoded_packets['S2C_GetCardBag'].get('cardList', [])
        if card_list:
            new_cards: Dict[str, Dict[str, Any]] = {}
            # 避开 1001~1004 默认 starter 映射，确保 battle_data._get_card_spec 按 entry 精确查表
            next_cid = 2001
            for card in card_list:
                info = card.get('cardInfo', {}) or {}
                entry = int(info.get('entry', 0))
                if entry <= 0:
                    continue
                skills_raw = info.get('skillInfo', []) or []
                skills = [1, 1, 1, 1]
                for idx, sk in enumerate(skills_raw):
                    pos = int(sk.get('skillPos', idx))
                    lv = int(sk.get('skillLevel', sk.get('level', 1)))
                    if 0 <= pos < 4:
                        skills[pos] = lv
                    elif idx < 4:
                        skills[idx] = lv
                new_cards[str(next_cid)] = {
                    'entry': entry,
                    'level': int(info.get('level', 1)),
                    'curExp': int(info.get('curExp', 0)),
                    'skills': skills,
                    'quality': int(info.get('quality', 0)),
                    'starLv': int(info.get('starLv', 0)),
                }
                next_cid += 1
            if new_cards:
                save['cards'] = new_cards

    if 'S2C_GetItemList' in decoded_packets:
        item_list = decoded_packets['S2C_GetItemList'].get('itemList', [])
        if item_list:
            new_items: Dict[str, int] = {}
            for item in item_list:
                entry = int(item.get('entry', 0))
                num = int(item.get('num', 0))
                if entry >= 0 and num > 0:
                    new_items[str(entry)] = num
            if new_items:
                save['items'] = new_items

    return save


def backup_existing_save(save_path: str) -> Optional[str]:
    """备份原有存档为 save_10001.bak.json（若已存在则附带时间戳）。"""
    if not os.path.exists(save_path):
        return None
    bak_path = os.path.join(os.path.dirname(save_path), 'save_10001.bak.json')
    if os.path.exists(bak_path):
        ts = time.strftime('%Y%m%d_%H%M%S')
        bak_path = os.path.join(os.path.dirname(save_path), f'save_10001.bak_{ts}.json')
    shutil.copy2(save_path, bak_path)
    return bak_path


def parse_and_import(input_path: str, output_path: str, do_backup: bool = True) -> Tuple[Dict[str, Any], Optional[str]]:
    schema = load_schema()
    frames = load_frames_from_file(input_path)
    decoded: Dict[str, Dict[str, Any]] = {}

    for fr in frames:
        cname = TARGET_CLASS_BY_OPCODE.get(fr.opcode)
        if not cname:
            continue
        payload = unpack_frame_payload(fr)
        decoded[cname] = decode_class(cname, payload, schema)

    if not decoded:
        raise ValueError(f'在 {input_path} 中未解析到任何 S2C 核心同步帧 (opcodes: {list(TARGET_CLASS_BY_OPCODE)})')

    base_save = None
    if os.path.exists(output_path):
        with open(output_path, 'r', encoding='utf-8') as f:
            base_save = json.load(f)

    new_save = convert_decoded_to_save(decoded, base_save=base_save)
    bak_path = backup_existing_save(output_path) if do_backup else None

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(new_save, f, ensure_ascii=False, indent=2)

    return new_save, bak_path


def run_selftest() -> None:
    """构造模拟官方同步帧并验证解码与转换链路（不修改正式存档）。"""
    import fastbuf_auto

    schema = load_schema()
    f_user = codec.Frame(
        opcode=8,
        payload=fastbuf_auto.encode_class('S2C_GetUserInfo', {
            'result': 0,
            'isShenHeFu': False,
            'userInfo': {
                'name': '官方测试账号',
                'level': 45,
                'exp': 12345,
                'gold': 9876543,
                'stone': 8888,
                'phyForce': 150,
                'normalProgress': 28,
                'vip_level': {'vip_value': 12000},
            },
        }),
    )
    f_cards = codec.Frame(
        opcode=16,
        payload=fastbuf_auto.encode_class('S2C_GetCardBag', {
            'result': 0,
            'cardList': [
                {
                    'card_id': 5991479389983,
                    'cardInfo': {
                        'entry': 15,
                        'level': 45,
                        'curExp': 500,
                        'skillInfo': [
                            {'skillPos': 0, 'skillLevel': 45},
                            {'skillPos': 1, 'skillLevel': 40},
                            {'skillPos': 2, 'skillLevel': 35},
                            {'skillPos': 3, 'skillLevel': 30},
                        ],
                        'quality': 4,
                        'starLv': 5,
                    },
                },
                {
                    'card_id': 5991479389984,
                    'cardInfo': {
                        'entry': 24,
                        'level': 44,
                        'curExp': 200,
                        'skillInfo': [
                            {'skillPos': 0, 'skillLevel': 44},
                            {'skillPos': 1, 'skillLevel': 44},
                        ],
                        'quality': 4,
                        'starLv': 4,
                    },
                },
            ],
        }),
    )
    f_items = codec.Frame(
        opcode=880,
        payload=fastbuf_auto.encode_class('S2C_GetItemList', {
            'result': 0,
            'itemList': [
                {'entry': 700, 'num': 99, 'diff': 0},
                {'entry': 936, 'num': 250, 'diff': 0},
            ],
        }),
    )
    f_dup = codec.Frame(
        opcode=68,
        payload=fastbuf_auto.encode_class('S2C_GetDuplicateProgress', {
            'result': 0,
            'normalProgress': 32,
        }),
    )

    decoded = {}
    for fr in (f_user, f_cards, f_items, f_dup):
        cname = TARGET_CLASS_BY_OPCODE[fr.opcode]
        decoded[cname] = decode_class(cname, fr.payload, schema)

    save = convert_decoded_to_save(decoded)
    assert save['level'] == 45
    assert save['gold'] == 9876543
    assert save['stone'] == 8888
    assert save['phyForce'] == 150
    assert save['vipExp'] == 12000
    assert save['normalProgress'] == 32
    assert len(save['passed']) == 32
    assert len(save['cards']) == 2
    assert save['cards']['2001']['entry'] == 15
    assert save['cards']['2001']['skills'] == [45, 40, 35, 30]
    assert save['items'] == {'700': 99, '936': 250}
    print('[SELFTEST PASS] FastBuf 解码与 MYMT 存档转换校验通过！')


def main() -> None:
    parser = argparse.ArgumentParser(description='将官方 MT2 抓包帧转换为 MYMT 存档')
    parser.add_argument('--input', '-i', help='抓包文件路径 (JSON 或文本帧日志)')
    parser.add_argument('--output', '-o', default=DEFAULT_SAVE_PATH, help='输出存档路径')
    parser.add_argument('--no-backup', action='store_true', help='跳过备份原有存档')
    parser.add_argument('--selftest', action='store_true', help='运行编解码自测（不修改正式存档）')
    args = parser.parse_args()

    if args.selftest:
        run_selftest()
        return

    if not args.input:
        parser.error('必须指定 --input 或使用 --selftest')

    new_save, bak_path = parse_and_import(args.input, args.output, do_backup=not args.no_backup)
    print(f'转换完成 -> {args.output}')
    if bak_path:
        print(f'原存档已备份 -> {bak_path}')
    print(
        f"摘要: lv={new_save['level']} gold={new_save['gold']} stone={new_save['stone']} "
        f"phyForce={new_save['phyForce']} normalProgress={new_save['normalProgress']} "
        f"cards={len(new_save['cards'])} items={len(new_save['items'])}"
    )


if __name__ == '__main__':
    main()
