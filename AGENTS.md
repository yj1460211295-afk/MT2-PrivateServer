# 多 agent 协作约定

本工程独立于 `D:\MT2`，只做「原客户端 + 自建服务端」。动手前先读本文件。

## 三条硬规则

1. **证据优先**：协议/行为结论必须附证据（真实帧 hex、logcat 行、抓包、dump 行号）。
   推断写进 `docs/` 时标「假设」，不得写进代码冒充事实。
2. **阶段门禁**：按 `docs/B路线施工计划.md` 推进。阶段 0（观测）验收通过前，
   禁止实现任何 `S2C_*` 应答，否则返工。
3. **目录只追加不重写**：`client-src/` 只通过 `tools/` 脚本改；`docs/` 追加小节不删他人结论；
   `dist/`、`build/` 由脚本生成，不手改。

## 目录归属

| 目录 | 归属 | 规则 |
|---|---|---|
| `server/` | 服务端 agent | 自由改，必须带单测 |
| `tools/` | 共用 | 保持命令行兼容 |
| `client-src/` | 客户端 agent | 只用 `tools/build_crack.ps1`、`tools/set_server.py` 改 |
| `docs/` | 所有人 | 追加式 |
| `dist/` `build/` | 产物 | 不手改 |

## 提交前必跑

```powershell
cd D:\MT2-PrivateServer
python -m unittest discover -s server\tests
python server\stub_server.py --port 18082 --selftest
powershell -ExecutionPolicy Bypass -File tools\build_crack.ps1   # 改了客户端才需要
```

- 提交信息：`<阶段>: <做了什么> (<证据>)`，例 `m1: 帧头按真机首帧修正为 10 字节 (logcat 12:03:11)`。
- 阶段完成打 tag：`m0`…`m6`。

## 给新 agent 的第一句话

```text
读 D:\MT2-PrivateServer\README.md、STATUS.md、AGENTS.md、docs\B路线施工计划.md。
从阶段 0 开始，先看有没有 out\logcat_*.txt（没有就让用户抓）。
产出 docs\observed_urls.md 与 docs\frame_format.md，验收通过后再写服务端代码。
```
