"""Schema-driven FastBuf default serializer using fastbuf_schema.json."""
import json
import os
import re
from typing import Any, Dict, Optional

import codec
from opcodes import OPCODE_NAMES

_SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fastbuf_schema.json')
_SCHEMA: Optional[dict] = None
_NAME_TO_OP: Dict[str, int] = {name: op for op, name in OPCODE_NAMES.items()}


def _load_schema() -> dict:
    global _SCHEMA
    if _SCHEMA is None:
        with open(_SCHEMA_PATH, 'r', encoding='utf-8') as f:
            schema = json.load(f)
        schema['enums'] = frozenset(schema['enums'])
        _SCHEMA = schema
    return _SCHEMA


def _write_value(w: codec.FastBufWriter, ftype: str, val: Any, schema: dict, depth: int = 0) -> None:
    if depth > 16:
        raise ValueError('FastBuf recursion too deep: %s' % ftype)

    enums = schema['enums']
    classes = schema['classes']

    if ftype in ('int', 'Int32'):
        w.i32(0 if val is None else int(val))
    elif ftype in ('uint', 'UInt32'):
        w.u32(0 if val is None else int(val))
    elif ftype in ('long', 'Int64'):
        w.i64(0 if val is None else int(val))
    elif ftype in ('ulong', 'UInt64'):
        w.buf += int(0 if val is None else val).to_bytes(8, 'little', signed=False)
    elif ftype in ('short', 'Int16'):
        w.i16(0 if val is None else int(val))
    elif ftype in ('ushort', 'UInt16'):
        w.u16(0 if val is None else int(val))
    elif ftype in ('byte', 'Byte'):
        w.u8(0 if val is None else int(val))
    elif ftype in ('bool', 'Boolean'):
        w.bool(bool(val) if val is not None else False)
    elif ftype in ('float', 'Single'):
        import struct
        w.buf += struct.pack('<f', 0.0 if val is None else float(val))
    elif ftype in ('string', 'String'):
        w.string('' if val is None else str(val))
    elif ftype.startswith('List<') and ftype.endswith('>'):
        items = val if isinstance(val, list) else []
        w.i16(len(items))
        inner = ftype[5:-1].strip()
        for item in items:
            _write_value(w, inner, item, schema, depth + 1)
    elif ftype.endswith('[]'):
        items = val if isinstance(val, list) else []
        w.i16(len(items))
        inner = ftype[:-2].strip()
        for item in items:
            _write_value(w, inner, item, schema, depth + 1)
    elif ftype in classes or ftype.split('.')[-1] in classes:
        cname = ftype if ftype in classes else ftype.split('.')[-1]
        sub_ov = val if isinstance(val, dict) else {}
        for sub_type, sub_name in classes[cname]:
            _write_value(w, sub_type, sub_ov.get(sub_name), schema, depth + 1)
    elif ftype in enums or ftype.split('.')[-1] in enums:
        w.i32(0 if val is None else int(val))
    else:
        raise ValueError('Unsupported FastBuf type: %s' % ftype)


def encode_class(class_name: str, overrides: Optional[Dict[str, Any]] = None) -> bytes:
    schema = _load_schema()
    if class_name not in schema['classes']:
        raise KeyError('Unknown FastBuf class: %s' % class_name)
    w = codec.FastBufWriter()
    ov = overrides or {}
    for ftype, fname in schema['classes'][class_name]:
        _write_value(w, ftype, ov.get(fname), schema)
    return w.getvalue()


_ALIAS_S2C_CLASS = {
    4741: 'S2C_GetDailyQuestActivityState',
    4743: 'S2C_GetDailyQuestActivityRewards',
}


def find_s2c_for_c2s(c2s_opcode: int) -> Optional[int]:
    c2s_name = OPCODE_NAMES.get(c2s_opcode, '')
    if not c2s_name.startswith('C2S_'):
        return None
    schema = _load_schema()
    mapped = schema['s2c_opcode_class']
    cand_name = 'S2C_' + c2s_name[4:]
    s2c_op = _NAME_TO_OP.get(cand_name)
    if s2c_op is not None and (str(s2c_op) in mapped or s2c_op in _ALIAS_S2C_CLASS):
        return s2c_op
    # Fallback: next opcode if it is S2C_ and mapped
    nxt = c2s_opcode + 1
    if OPCODE_NAMES.get(nxt, '').startswith('S2C_') and (str(nxt) in mapped or nxt in _ALIAS_S2C_CLASS):
        return nxt
    return None


def encode_auto_response(c2s_opcode: int, overrides: Optional[Dict[str, Any]] = None) -> Optional[bytes]:
    s2c_op = find_s2c_for_c2s(c2s_opcode)
    if s2c_op is None:
        return None
    schema = _load_schema()
    cls_name = _ALIAS_S2C_CLASS.get(s2c_op) or schema['s2c_opcode_class'][str(s2c_op)]
    payload = encode_class(cls_name, overrides=overrides)
    return codec.Frame(opcode=s2c_op, payload=payload).pack()
