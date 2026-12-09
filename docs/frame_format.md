# 帧格式（待真机验证）

状态：**假设**，等待阶段 0 的真实首帧修正。当前代码 `server/codec.py` 按这里实现。

## 待填证据

- [ ] 首帧来源：`out/logcat_*.txt` 时间戳 / 长度 / opcode 日志行
- [ ] 首帧 hex（完整）
- [ ] 是否存在压缩（`PackageOptionMaskCompress` 命中）
- [ ] `HeaderSize` 实际值（客户端静态字段，可从 dump.cs 读初值或运行时日志判断）

## 当前假设

```
[total_size u32 LE][version u8][opcode u16 LE][option u8][payload ...]
total_size 含 8 字节头
option bit0 = 包体压缩（LZO/LZMA）
```

依据：

- `SocketMgr` 字段：`HeaderSize`、`SendingOpCode`(`OpcodeType`)、`version`、`option`、`PackageOptionMaskCompress`
- 客户端日志：`[NetMessage: Size={0}, TotalSize:{1}, Version={2}, OpCode={3} Conent:{4}]`

## 验证方法

1. 抓到首帧后，把 hex 贴到 `server/tests/test_codec.py` 增加回归用例。
2. 若 `total_size` 与实际帧长不符，先怀疑 `HeaderSize`（4/8/12）与字段顺序。
3. 若解析出的 opcode 不在 `OpcodeType` 合理范围（对照 `dump.cs` 的枚举值），换字节序或偏移。
4. 压缩包体判断：解 LZO/LZMA 后若首字节是合法 FastBuf 结构，即命中压缩位。

## 修正记录

| 日期 | 修改 | 证据 |
|---|---|---|
| 2026-12-09 | 初版假设 | 无（静态推断） |
