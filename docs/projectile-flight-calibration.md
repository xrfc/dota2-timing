# 用新录像校准远程普攻弹道

一号位能否赶上补刀，首先取决于几个可分别核验的时间量。本轮先问一个较窄的问题：在发射包中读取源与目标位置和弹速，用距离除以弹速，能多准确地估计到同一弹道**显式销毁**的时间？命中、伤害和最后一击各需独立证据。工程样本使用各玩家的英雄对线兵发射的普攻；不能据此推断一号位玩家决策质量。

## 预登记

从 OpenDota 公开职业比赛列表中固定 10 个 ID，更早的 4 场开发、随后 6 场验证。开发含一场此前已解析的冒烟样本。此批选择偏向公开职业赛且可能有重复战队，不能代表一般天梯。下载失败的比赛保留在原分母。只取列表提供的 Valve 录像来源，下载、元数据及逐次事件在忽略的本地目录。原 60 场保持封存。选场见[计划](../configs/replay/projectile-flight-plan-001.json)，判定阈值见[校准协议](../configs/replay/projectile-flight-calibration-v1.json)。

每场至少 20 个可用终点，且至少覆盖该场 70% 的合资格发射。先在开发比赛按场估计中位时间偏差，再在验证比赛与未经校准的距离／弹速和开发固定中位时长比较。六场都要改善，两种基线的比赛等权平均 MAE 各至少下降 10 ms，平均 P90 不退化，且每场各自满足 100 ms MAE、200 ms P90 的上限。这些是提前设定的工程判据。

## 复验命令

```bash
export PYTHONPATH=src
root=data/projectile-calibration-001
.venv/bin/python scripts/download_projectile_replays.py configs/replay/projectile-flight-plan-001.json --root "$root"
# 构建已登记的兼容包后使用；下面以一场开发赛为例
PYTHONPATH=data/replay-pilot-2026-10-22/compat-v1:src .venv/bin/python scripts/extract_projectile_flights.py --archive "$root/demos/9133506103.dem.bz2" --match 9133506103 --output "$root/observations/9133506103.json"
```

固定解析环境见[重建说明](review-study-recovery.md#ad5-固定解析环境的重建与预检)。下载使用同一清单可恢复；原提取收据保留，重跑时使用新输出路径。

## 首批下载与身份核对

10 个预定 ID 中有 9 场取得完整录像，其中开发 3/4、验证 6/6。缺失的开发场 9133317760 的公布链接重试后仍返回 HTTP 404。以录像内嵌比赛 ID、十个玩家槽位的英雄和队伍、比赛胜方及游戏状态时钟对照 OpenDota：三场开发录像均通过。两场 build 7023 与元数据时长完全相同，一场 build 7024 相差 1 秒。此处保留混合版本和下载缺失。

三场开发赛共识别 2,032 次远程英雄对线兵的普攻发射（433、1,002、597），对应到同一弹道显式销毁的可用样本为 0。另一路逐包扫描三场全部类型的追踪弹道销毁包，分别只收到 7、0、0 条。首批结果支持“该终点覆盖不足”；无法从这批观测计算飞行时长的误差或校准系数。包内实体位置取发射回调时已收到的最近坐标。以 597 发的那场为例，292 发的消息接收比包中发射标记晚一个 30 Hz tick；比较的时间起点须随结果一同解释。

另行登记[同目标伤害提示工程方案](../configs/replay/projectile-damage-proxy-pilot-v1.json)。它要求实体、控制者、物理伤害日志及实际 HP 下降相互吻合，候选配对独立于预测时长。覆盖检查沿用全部合资格发射作分母；模型适用性还取决于同一版本、可观测样本数与比赛级对照。

## 直接观察半秒后的兵线状态

另一个可以直接核对的问题是：从收到发射消息起，经过 15 个未暂停的 30 Hz 游戏 tick，同一只线兵是否已经死亡？活体要有同一实体身份和正血量，死亡要有明确状态；实体消失、索引复用、时钟空档或边界不清都单列未知。目标可以同时受到其他英雄、小兵或塔的伤害。

检查真实标签前已登记[独立工程协议](../configs/replay/launch-creep-survival-v1.json)。只用发射时最近一次已处理的目标血量比例，按四个固定区间估计半秒内死亡的概率，与开发集固定死亡率比较。先在三场开发赛逐场留一，使用比赛等权 Brier 分数和校准误差。满足预设的支持量与改进门槛后才固定模型，开启另外六场的这个终点；弹道销毁与伤害代理各按原有规则处理。

工程中发现录像的网络 tick 与消息内嵌时间可受暂停影响。首版伤害代理使用未扣暂停的 tick 来对齐战斗日志，三场仅配出 21/2,032。开发赛中按未暂停时间核对了同包伤害候选，发现原来存在固定的暂停偏移。这项对时修正单独复验，保留原收据。另一个读取差异来自采样频率：30 Hz 是游戏模拟时钟；一场录像中的相邻网络包通常相差两个 tick。半秒落在包之间时，要核对前后的实体与生命状态。包边界跨过死亡或同包内先后不明，都要保留未知。

修正暂停偏移后，三场伤害代理分别覆盖 23/433、29/1,002、21/597，合计 73/2,032（3.59%）。三场都低于预登记的 50%，因此这个代理的验证阶段也没有启动。

### 重跑覆盖检查与半秒存活校准

```bash
export PYTHONPATH=data/replay-pilot-2026-10-22/compat-v1:src
root=data/projectile-calibration-001
.venv/bin/python scripts/audit_projectile_development.py --root "$root" --output reports/development-identity-new.json
for mid in 9133148857 9133326955 9133506103; do
  .venv/bin/python scripts/audit_projectile_damage_proxy.py --root "$root" --plan "$root/plan.json" --match "$mid"
  .venv/bin/python scripts/observe_creep_survival.py --root "$root" --match "$mid" --output "$root/survival-15/$mid.json"
done
.venv/bin/python scripts/calibrate_projectile_flights.py coverage --root "$root"
.venv/bin/python scripts/calibrate_projectile_flights.py proxy-coverage --root "$root"
.venv/bin/python scripts/calibrate_creep_survival.py develop --root "$root"
```

先按上文的单场提取命令把三场开发录像分别写入 observations/。对已有的首版发射文件，`extract_projectile_flights.py --compare <原观测> --output <新回执>` 可从原件重建与核对。生存检查可从登记原件直接重建发射锚点。只有生存开发门槛通过、模型已冻结，才对该协议的六个验证 ID 使用生存提取命令，最后执行 `scripts/calibrate_creep_survival.py validate --root "$root"`。运行目录和原始逐例文件保存在本机。
