# 轻量一号位赛后体检卡与双场录像闭环试点决定（2026-12-23）

用户明确授权下一阶段采用“阶段 A ＋ 阶段 C”并行最小闭环：

1. **阶段 A（轻量“一号位赛后体检卡”）**：不重启路线 A 完整模型训练、不改变 U166 暂缓状态，在路线 B 独立子包 `src/dota_items/data/carry_checkup/`、`src/dota_items/workflow/carry_checkup.py` 与薄 CLI `scripts/carry_checkup.py` 中落地四维赛后体检（补刀→经济→塔伤转化漏斗、BKB/防御装顺位、首件大件与英雄生态位、1–10 级关键加点与房间强度分层），并输出自包含单场与批量 HTML/JSON 报告。
2. **阶段 C（2 场个人近期真实录像离线桥接试点）**：授权下载并离线解析用户近期 2 场真实录像（1 场赢局巨魔 + 1 场败局小鱼人），仅保存于本地未跟踪 `data/`，不入库、不推送、不触碰 60 场独立验收封存。
3. **不修改既有冻结交付**：保持 `docs/acceptance/decision-progression-20261220-007/manifest.json` 绑定的全部源码（含 `scripts/review_casebook.py`）逐字节不变；不擅自更改 `.venv` 与 `pyproject.toml` 依赖版本。

## 试点实测关键发现

- 在 20 场本地脱敏结算批量回测中，体检卡完整复现高代价失误分布（推进转化低 11 场、高阵亡拖垮节奏 10 场、高补刀低 GPM 8 场、跨分段高压组排 5 场、缺 BKB 5 场且 0 胜 5 负、巨魔前 10 级缺近战斧 3 场等）。
- 在 2 场真实录像离线试点中，实测两场录像构建版本为 Valve `7046` 与 `7049`，而仓库为 build `6999` 锁定的 `gem-dota==0.10.0` 在开局 tick `3822` / `4448` 处触发 `BufferReadError`。桥接模块 `sources/carry_replay_pilot.py` 已显式返回 `decoder_incompatible` 结构化回执，拒绝用残缺解析伪造时间线数值。
- **后续待决**：若需完整解出 build `7046` / `7049` 的 10 分钟补刀、精确出装秒数与 15–35 分钟阵亡窗口，需由用户单独授权新建独立解析虚拟环境（例如在未跟踪 `.venv-replay-latest` 中安装较新版本 `gem-dota`，保持主 `.venv` 与 `pyproject.toml` 6999 锁定环境不变）。
