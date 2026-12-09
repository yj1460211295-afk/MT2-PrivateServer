#!/usr/bin/env python3
"""mitmproxy 录制插件：自动捕获官方 MT2 登录及背包同步二进制帧。

用法（需配合 mitmdump）：
  C:\\Users\\Administrator\\mitmproxy-venv\\Scripts\\mitmdump.exe -p 8888 -s tools/capture_mt2_account.py

说明：
- 仅记录 MT2 业务下行响应帧（/ransmit.cgi 的 Base64 响应体及 TCP 流中的 11 字节帧头数据包）。
- 捕获结果保存至 out/mt2_official_capture.json。
- 收到 S2C_GETUSERINFO(8) 与 S2C_GETCARDBAG(16) 后即可执行：
    python tools/import_mt2_account.py -i out/mt2_official_capture.json
"""

import base64
import json
import os
import sys
import time
from typing import Dict, List

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_DIR = os.path.join(ROOT_DIR, 'server')
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

import codec  # noqa: E402
from opcodes import OPCODE_NAMES  # noqa: E402

OUT_PATH = os.path.join(ROOT_DIR, 'out', 'mt2_official_capture.json')
CORE_OPCODES = {2, 8, 16, 18, 68, 96, 880}


class MT2CaptureAddon:
    def __init__(self) -> None:
        self.frames: List[Dict[str, object]] = []
        self.seen_opcodes: set = set()
        os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)

    def _record_blob(self, blob: bytes, source: str) -> None:
        parsed = codec.split_stream(blob)
        if not parsed:
            return
        changed = False
        for fr in parsed:
            if fr.opcode not in CORE_OPCODES:
                continue
            name = OPCODE_NAMES.get(fr.opcode, f'OP_{fr.opcode}')
            raw = fr.pack()
            self.frames.append({
                'time': int(time.time()),
                'source': source,
                'opcode': fr.opcode,
                'name': name,
                'len': len(raw),
                'base64': base64.b64encode(raw).decode('ascii'),
            })
            self.seen_opcodes.add(fr.opcode)
            changed = True
            print(f'[MT2-Capture] 捕获 {name}({fr.opcode}) len={len(raw)} 来自 {source}')

        if changed:
            with open(OUT_PATH, 'w', encoding='utf-8') as f:
                json.dump({'frames': self.frames}, f, ensure_ascii=False, indent=2)
            if {8, 16}.issubset(self.seen_opcodes):
                print(
                    f'[MT2-Capture] 已收齐核心账号与卡牌数据！'
                    f'请运行: python tools/import_mt2_account.py -i "{OUT_PATH}"'
                )

    def response(self, flow) -> None:
        url = flow.request.pretty_url
        if 'ransmit.cgi' not in url:
            return
        content = (flow.response.content or b'').strip()
        if not content:
            return
        try:
            blob = base64.b64decode(content, validate=True)
        except Exception:
            blob = content
        self._record_blob(blob, f'http:{flow.request.host}')

    def tcp_message(self, flow) -> None:
        msg = flow.messages[-1]
        if msg.from_client:
            return
        self._record_blob(msg.content, f'tcp:{flow.server_conn.address[0]}')


addons = [MT2CaptureAddon()]
