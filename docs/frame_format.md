# 帧格式（阶段 0/1 已实证）

状态：**已实证**，由真机首帧 `C2S_Login`（`server/ws_frames.log:33`）逐字节验证。

## 实证证据

- 首帧来源：`server/ws_frames.log:33`（`16:23:25 HTTP POST /ransmit.cgi?serverId=1&userid=0 184 bytes: decoded_len=138`）
- 对应客户端日志：`logcat_20261209_161928.txt:23447`（`SocketMgr:RequestLogin`）
- 完整 138 字节 hex：
  `00 01 0a 02 00 8a 00 00 00 01 00 00 00 00 00 00 00 00 00 09 00 6d 74 32 63 72 61 63 6b 31 24 00 64 35 66 34 36 63 63 65 2d 62 34 30 31 2d 39 66 33 61 2d 37 30 32 32 2d 65 38 34 36 31 65 37 31 31 66 38 31 01 00 00 00 00 00 01 00 30 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 0a 00 32 30 36 37 30 30 37 30 30 31 01 00 00 00 00 00 00 00 02 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00`

## 真实帧头格式（11 字节）

```
offset 0     (1B, u8):     option      (0x00 = 无压缩; bit0 = PackageOptionMaskCompress)
offset 1..4  (4B, u32 LE): version     (0x00020a01 = 2.10.1)
offset 5..8  (4B, u32 LE): total_size  (138 = 0x8a，含 11 字节帧头的总长度)
offset 9..10 (2B, u16 LE): opcode      (1 = OpcodeType.C2S_LOGIN)
offset 11..  (N bytes):    payload     (FastBuf 序列化数据)
```

## FastBuf 编码实证

- 整数与布尔：小端定长（`bool` 1B、`i32`/`u32` 4B LE、`i64` 8B LE）。
- **字符串**：`u16 LE` 字节长度前缀 + UTF-8（非 varint；空串为 `00 00`）。
  - 例：`09 00 6d 74 32 63 72 61 63 6b 31` -> `"mt2crack1"`
  - 例：`24 00 64 35 66 ...` -> `"d5f46cce-b401-9f3a-7022-e8461e711f81"`（36B）
  - 例：`01 00 30` -> `"0"`（1B）

## 修正记录

| 日期 | 修改 | 证据 |
|---|---|---|
| 2026-12-09 | 初版假设（8 字节头 + varint string） | 无（静态推断） |
| 2026-12-09 | 修正为 11 字节头（`option+version+total+opcode`）+ `u16 LE` 字符串前缀 | `ws_frames.log:33` 真机 `C2S_Login` 首帧 |
