# live-bot-map（本机工程）

机器人活地图：本机扫描 `/home/box/agent-data/agents`，生成脱敏 `status.json`，静态页托管在 GitHub Pages。

- 仓库：https://github.com/benyexi/live-bot-map
- 生产页：https://benyexi.github.io/live-bot-map/
- Feed：https://benyexi.github.io/live-bot-map/status.json

## 隐私

公开页与 feed **只**含：机器人 `id`、`name`、`cluster`（及分组元数据、计数）。  
不含：职责、活动、状态、last_seen、例行动态、个人姓名、对话内容与路径。

```bash
./refresh.sh
```
