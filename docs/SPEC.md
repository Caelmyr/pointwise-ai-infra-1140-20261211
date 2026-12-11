# FV1 设备协议与读出操作

每帧以 `7e` 定界。帧内 `7d 5e` 和 `7d 5d` 对应 `7e`、`7d`，其余转义非法。一个围界可结束当前帧并开始后续帧。空帧跳过，围界前的杂字节忽略。坏帧只记录原带范围及错误，封存时保留未闭合尾段。同一捕获的输入从 0 连续推进。回执允许同请求号、同起点、同字节精确重放。

去转义后帧体是字面 `FV`、版本字节 `01`、大端二字节序号、大端二字节滤片宽度、命令字节、末尾大端二字节 CRC-16/CCITT-FALSE。多项式为 `1021`，初值 `FFFF`，校验覆盖 CRC 前的全部还原字节。可信宽度为 1–512，命令字节最多 4096，单片段输入上限 32768 字节。已部署命令 `00 v` 发出一个字节，`01 d k` 回指距离 `d` 的输出并发出 `k` 字节。命令只能引用本帧，滤片位置从 0 计数。每个输出保留当前命令的原带区间 `wire` 及初始字面命令的原带区间 `literal`；围界和转义使原带坐标不同于还原后的索引。

| 操作 | JSON 字段 |
|---|---|
| 开始、进度、封存 | `begin,capture-state,seal` 用 `capture` |
| 传输、原带读回 | `feed` 用 `capture,request,offset,hex`，`raw-range` 用 `capture,start,length` |
| 帧和滤片 | `report,decode,publish,opcode-summary` 用 `capture,start`；`frame-page` 用 `capture,after,limit`，首游标 -1 |
| 配置、检查环仓 | `declare` 用 `tray,cells,editor,gather`；`cells,all-views` 用 `tray` |
| 挂接 | `mount,layouts` 用 `tray,reader,capture,start`；`mounting` 用 `tray,reader` |
| 读滤片 | `pull` 用 `tray,reader,request,offset,length`；`reader-state` 用 `tray,reader` |
| 编辑、读回票 | `edit` 用 `tray,request,value`；`pull-receipt,edit-receipt` 用 `tray,request` |
| 审读 | `timeline` 用 `owner,after,limit`，首游标 0；`tally` 用 `owner` |

CLI 支持 JSON 字面量、`@文件` 和从标准输入读 `-`。HTTP `POST /actions/<action>` 使用相同 JSON，健康和入口分别为 `GET /healthz`、`GET /routes`。CLI 业务错误退出 2，详情出现在 stderr；HTTP 业务拒绝为 JSON 错误。

`transfer-page` 以 `capture,after,limit` 查传输分段，`feed-receipt` 以 `capture,request` 读取原输送回执。`occupancy` 以 `tray,offset,length` 查询物理格所对应的逻辑位置与交付标记，`projected-window` 以 `tray,reader,offset,length` 查询读出需占用的区间。`reader-summary` 和 `read-activity` 使用 `tray,reader`。
