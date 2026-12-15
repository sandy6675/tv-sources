# tv-sources

个人 TVBox / 影视仓订阅聚合：多仓名单为固定池，每天从各线路筛选优质站点（去重、测活、剔除成人向）合并为精选单仓。所有 jsDelivr 地址改写为 `gcore.jsdelivr.net`，电视不开 VPN 也能直连。

## 订阅地址（填进影视仓/TVBox）

- 点播精选单仓（推荐，打开直接进站点列表）：`https://gcore.jsdelivr.net/gh/sandy6675/tv-sources@main/subscriptions/vod_single.json`
- 点播（多仓，备胎）：`https://gcore.jsdelivr.net/gh/sandy6675/tv-sources@main/subscriptions/vod.json`
- 直播：`https://gcore.jsdelivr.net/gh/sandy6675/tv-sources@main/subscriptions/live.json`

## 说明

- 点播名单优先排列含瓜子、荐片、Bilibili 系列站点的配置，其余按测活响应时间排序。响应时间为 GitHub 服务器视角，仅作参考，不代表家庭宽带速度；电视上可用影视仓自带测速再挑。
- 直播含央视、卫视、地方、咪咕、国际、港台等分组；港台组（凤凰、TVB、HOY、RTHK、now、三立、东森、TVBS 等）从上游列表自动提取。国外及部分港台频道有地域限制、国内直连不上，属已知问题，不保证可连。
- 维护策略：多仓名单为固定输入池、不每日更新；每天北京时间 05:40 从池中线路拆站点、去重、测活，只更新精选单仓（直播顺带刷新）。测活报告见 `subscriptions/report.json`。
- 本仓库不存储任何视频内容，仅整理公开订阅地址，供个人学习使用。
