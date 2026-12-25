# 独立最新解析环境与一号位录像桥接深化决定（2026-12-25）

用户明确授权以下两项操作与下一阶段开发方向（模块 A → F2）：

1. **合入并推送 12 月 23 日两个分支**：将 `antigravity/carry-review-priorities-20261223` 与 `antigravity/carry-checkup-pilot-20261223` 合并至本地 `main`（`a35ccaf`）并推送至 `origin/main` 作为统一基线。
2. **授权新建独立未跟踪解析虚拟环境（`.venv-replay-latest`）**：在不改动主 `.venv`（build `6999` 锁定的 `gem-dota==0.10.0`）与 `pyproject.toml` 的前提下，新建 `.venv-replay-latest`（写入 `.gitignore`）安装新版 `gem-dota`，用于通过受控子进程桥接离线解析本地 2 场个人 `7046`/`7049` 真实录像，并在 `data/carry_checkup/` 中补齐 10 分钟/节点补刀净值、关键装精确完成秒数与 15–35 分钟高代价阵亡事前上下文及 HTML 渲染。

## 边界说明

- 主 `.venv`、`pyproject.toml`、`60` 场独立验收封存、正式知识（仍为 7.41f）及路线 A 暂缓状态（U166）均保持不变。
- 个人录像、账号信息与实测报告仅留本地未跟踪路径，不入库、不推送。
- 后续功能开发从 `main` 切出独立功能分支推进，不直接向 `main` 提交新开发代码。
