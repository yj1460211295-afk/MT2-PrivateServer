# 运行时观测 URL（阶段 0 已实证）

从真机 logcat（`out/logcat_20261209_160504.txt`、`out/logcat_20261209_161928.txt`）与服务端日志（`server/ws_frames.log`）提取。

## 客户端拉起链路

| 次序 | 请求 | 结果 | 证据 |
|---|---|---|---|
| 1 | `GET <RoleServerURL>` (`/plt/67/users/?open_id=mt2crack1&channel_id=206700700`) | 官方 200 (`code: 1001`) / 本地 200 | `logcat_20261209_160504.txt:13391` |
| 2 | `GET <ServerListURL>/67/2.10.1/206700700/?t=<rand>` | 官方 200 (28,588B) / 本地 200 | `logcat_20261209_160504.txt:13994` |
| 3 | `GET <NoticeUrl>` (`GameConfigInfo.NoticeUrl`) | 若为空报 `Malformed URL` | `logcat_20261209_161928.txt:14446` |
| 4 | `POST <HttpHost>` (`/ransmit.cgi?serverId=1&userid=0`) | 发 Base64 编码二进制帧（184B -> 138B） | `ws_frames.log:33` |
| 5 | `GET <AssetbundleUrl>AssetBundleList.txt` | 官方 200 可直连 | 2026-12-09 实测 |

## 资源清单

- 清单完整 URL：`https://update-a.locojoy.com/MT2_S/guanfang/dataAndroid2.10.1/StreamingAssets/AssetBundleList.txt`
- 实际 `ResPath`：`https://update-a.locojoy.com/MT2_S/guanfang/dataAndroid2.10.1/StreamingAssets/`（注：`Settings.txt` 内静态值已过期，运行时会按版本号拼接）

## 登录传输通道（`HttpAdapt` 首包）

- 首包通道：`POST /ransmit.cgi?serverId=1&userid=0`（HTTP 请求体与响应体均为 Base64 编码二进制帧）
- 首帧 hex（138 字节，完整）：
  `00 01 0a 02 00 8a 00 00 00 01 00 00 00 00 00 00 00 00 00 09 00 6d 74 32 63 72 61 63 6b 31 24 00 64 35 66 34 36 63 63 65 2d 62 34 30 31 2d 39 66 33 61 2d 37 30 32 32 2d 65 38 34 36 31 65 37 31 31 66 38 31 01 00 00 00 00 00 01 00 30 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 0a 00 32 30 36 37 30 30 37 30 30 31 01 00 00 00 00 00 00 00 02 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00`
- 首帧长度：138 字节（Base64 184 字节）

## 阶段 0 阻塞排查结论

- [x] `serverlist` 真实路径为 `/<gameId>/<version>/<channel>/?t=...`，返回 `{"GameConfigInfo":..., "GameServerInfo":[...]}`，其中 `S=2` 表示推荐服
- [x] `POST /ransmit.cgi` 期望返回 **Base64 编码的二进制帧**（`S2C_Login`），返回 JSON 会触发 `HttpAdapt` `FormatException`
