# 运行时观测 URL（待填）

从真机 logcat 抓到的真实请求地址。填完这份表才能做资源镜像与服务端对齐。

## 客户端拉起链路

| 次序 | 请求 | 结果 | 证据 |
|---|---|---|---|
| 1 | `GET <ServerListURL>` | | |
| 2 | `GET <RoleServerURL>` | | |
| 3 | `WS <WebSocketHost>` | | |
| 4 | `GET <AssetbundleUrl>AssetBundleList.txt?t=` | | |
| 5 | `GET <AssetbundleUrl><bundle>` | | |

## 资源清单

- 清单完整 URL：
- 清单条目数：
- 单条 bundle 样例 URL：
- 总大小估算：

## WebSocket

- 握手 URL：
- 首帧 hex：
- 首帧长度：
- 连接结果（101 / 断开 / 超时）：

## 失败点结论

- [ ] 卡在 serverlist 解析
- [ ] 卡在 WS 握手
- [ ] 卡在资源下载
- [ ] 其它：
