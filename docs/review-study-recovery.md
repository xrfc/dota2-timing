# 中断后恢复开发研究

开发录像准备和 Q17 拟合分别有自己的账本。先确认中断时执行的命令，再从**原研究目录**恢复。开发准备使用已有尝试目录和解析进程锁，Q17 使用父授权旁的拟合账本。两项恢复都可以重复执行。

| 中断点 | 恢复所需证据 | 处理结果 |
|---|---|---|
| 只建了目录，尚未登记尝试 | 比赛状态仍为 `downloaded` | 保留目录及其空间占用。单独执行 `prepare` 才会开始一次尝试。 |
| 已登记 `processing`，解析进程仍持锁，或旧尝试缺少锁 | 研究锁、登记的比赛及尝试路径、原解析进程锁 | 拒绝接管。进程仍工作时等待其退出。旧尝试缺锁时保留现场，需另外核实进程结束。 |
| 已登记，锁已释放，只写了部分产物 | 同一尝试下还没有 `manifest.json` | 原尝试记为 `parse_failed`，保留部分文件。显式 `prepare --retry-failed` 才会新建解析尝试。 |
| 完整 manifest 已落盘，尚未登记完成 | 比赛、分区、协议、录像、元数据、补丁快照与来源一致，capture、frames、projection 的路径及摘要通过 | 正常完成和中断恢复调用同一接纳函数，一次原子替换同时记录 `prepared`、manifest 摘要及尝试历史。已有 manifest 损坏或串场时保留 `processing`，返回错误。 |
| 终态已经提交 | 原登记里的 `prepared` 或 `parse_failed` | 再次恢复跳过该比赛。批次中途停止时，下一次从剩余的 `processing` 继续。 |
| 父研究已开始建模 | 原 `modeling.state`、`run_id` 和历史 | `recover` 返回原状态及被阻止的尝试。早期训练器没有逐拟合检查点，运行状态未决时保留现场。 |
| Q17 已开始某折或最终步骤 | 原授权、封存检查点、代码及输入预检、原拟合账本，已扣费组件和种子均在预登记内 | `recover-q17` 复核已链接的不可变回执。尚未链接回执的步骤按原规则记为 `interrupted_step_no_retry`，保留已扣次数和现场文件。账本中没有的折保持未开始。 |
| 独立验收已经开启、完成、失败，或已有消费标记 | 父研究登记的验收状态与令牌 | 开发恢复关闭，原有一次验收的消费记录继续生效。 |

## 命令

在仓库根运行。下列命令分别对应不同操作。研究已结案时无需重新执行。

```bash
PYTHONPATH=src .venv/bin/python scripts/review_study_recovery.py recover --root data/review-study-742a-20261202
PYTHONPATH=src .venv/bin/python scripts/review_study_recovery.py recover-q17 --root data/review-study-742a-20261202
```

第一条输出本次处理的比赛、因建模而保留的尝试、原建模状态和累计请求数。第二条只读开发输入进行 Q17 原身份预检，输出每个已有步骤的终态和已扣拟合数。即使一次拟合只完成了扣费、来不及写回结果，也保留这笔消费。父账本、Q17 账本或原输出缺失时，恢复命令直接报错。禁止通过重建目录重新获得额度。

开发阶段已获准准备新输入时，显式运行以下命令。若存在未结尝试，先运行上方的 `recover`。目标是累计已准备的开发场数，默认跳过已有终态；`--retry-failed` 仅用于有意重试失败的**解析**。

```bash
PYTHONPATH=src .venv/bin/python scripts/review_study_recovery.py prepare --root data/review-study-742a-20261202 --target 30 --max-seconds 7200
```

## 实现与验收

新编排复用冻结的解析进程、父研究锁和登记格式。新尝试先建立子进程使用的同一把锁，再登记 `processing`。若父进程在启动子进程前中断，恢复可取得该锁。晚到的子进程须重新核对原尝试仍在进行。重投影只可引用同场已登记来源的捕获及帧。已进入建模的父研究关闭开发准备。[准备与接纳实现](../src/dota_items/workflow/review_study_recovery.py)

Q17 恢复沿用原训练器的锁顺序、开发输入预检、扣费键和回执读取规则。先验证所有已登记步骤的扣费，再逐个核验或关闭已有步骤。恢复过程不调度训练、不产生晋级结论。未链接的结果文件可供核查，只有账本里绑定摘要的回执可以复用。[Q17 恢复实现](../src/dota_items/workflow/review_q17_recovery.py) · [原拟合协议与结果](review-q17.md)

专项测试在临时授权目录模拟进程中断、锁占用、回执损坏、重投影、冻结训练和消费后重入。覆盖新旧准备入口的交接、缺失账本、Q17 扣费后中断、回执写入但尚未链接、连续两次恢复和未开始折。它验证恢复语义，模型效果仍以原开发及独立验收记录为准。[中断回归](../tests/test_review_study_recovery.py) · [本轮授权](decisions/2026-12-09-study-recovery.md)

## AD5 固定解析环境的重建与预检

`prepare` 在研究锁内为每个可启动的开发尝试单独预检。它先检查封存状态、建模状态和未结尝试，再以解析子进程相同的解释器、工作目录和包搜索顺序运行只读探针。成功后才建尝试目录、登记 `processing`、启动解析。预检失败时错误会指出缺失路径、摘要、依赖或回调。修复环境后可以重试，账本和剩余额度仍是原值。`recover` 可以在解析环境缺失时核对已经落盘的回执。

### 在另一台机器上复建

使用本仓库的相同提交、Linux 或 WSL、Python 3.11 或 3.12。已有项目环境先运行预检。新机器可用项目安装命令 `python -m pip install -e '.[dev,replay,data]'` 准备依赖。五个精确版本覆盖 Gem、protobuf、zstandard、python-snappy 和 cramjam。项目的 replay 安装组会选取这些版本，预检按 6999 的独立版本清单复核。解释器具体补丁版本列在预检回执中。

原料是 PyPI 的 `gem_dota-0.10.0-py3-none-any.whl`，SHA-256 为 `d92f629a5e8f36a461df037894d9bb28dded3d3e30ff55f3aa4be9a068f497e0`。构建脚本复制已安装的 0.10.0 来源，应用其登记的 fixed8 修复和 64 位 match ID 修复。离线机器可以预备相同 wheel 和适配其 Python／平台的依赖。[发行来源](https://pypi.org/project/gem-dota/0.10.0/) · [修补脚本与上游提交](../scripts/build_replay_compat.py)

在仓库根运行下面的命令可以用新目录复验，无需研究授权文件或录像。

```bash
mkdir -p reports
trial=$(mktemp -d reports/ad5-rebuild.XXXXXX)
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/build_replay_compat.py --output "$trial/compat-v1"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python scripts/review_study_recovery.py preflight --compat "$trial/compat-v1"
```

新版准备入口沿用冻结 worker 的固定位置。在干净检出上，将构建命令的输出设为 `data/replay-pilot-2026-10-22/compat-v1` 即可就位。输出目录须尚未存在。对本机已有目录只运行下面第一条命令。第二条运行合成回归。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python scripts/review_study_recovery.py preflight
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_review_study_environment.py tests/test_review_study_decoder.py tests/test_replay_compat.py tests/test_review_study_recovery.py
```

### 身份与证据范围

| 核验层级 | 可复核的证据 |
|---|---|
| Gem 来源与实际导入 | 复用原身份检查。manifest SHA-256 须为 `3f6e9ee2c222869adce45c6dfef757e719c9576bfdde82927e76d6868c47403d`，190 个 Python 文件逐项命中，`gem` 及 `gem.parser` 指向本次指定的固定目录。另逐项核对 102 个包资源。解释器生成的字节码缓存不计入源包比较。[资源清单](../configs/replay/compat-v1-resources.json) |
| 依赖与回调 | 回执列出五个发行包的实际版本。以空输入构造 Gem 基类，核验 ServerInfo、SendTables、包末、tick 开始、战斗日志、parse 六个调用入口，以及待处理 ServerInfo 的初始状态。合成解码另验证回调调用和 20 位 mana 量化。[版本清单](../configs/replay/6999-requirements.txt) |
| 预检能确认的 build | 按已登记 SHA-256 读取游戏文件镜像的 steam.inf，ClientVersion 与 ServerVersion 必须各出现一次且等于适配器支持的 6999。回执只填目标 build，单场观察值为 null。[版本来源及提交](../knowledge/game-files/snapshots/2026-12-01/manifest.json) |
| 单场录像身份 | 只有 worker 读取原生 ServerInfo 才能从 game_dir 取得该场 build。冻结解码器先核对初始消息，再用 SendTables 构建 schema，记录确定性序列化 ServerInfo 与 SendTables 载荷的摘要。两遍捕获必须一致。错误 build 在这一阶段会留下解析尝试记录。[解码实现](../src/dota_items/sources/review_study_decoder.py) |

本机以现有 .venv 和另行下载、核对 SHA-256 后解开的公开 wheel 分别在新目录重建。两次均与冻结目录的 293 个文件逐项相等，含 manifest、190 个 Python 文件和 102 个资源。固定目录与重建目录的预检均通过。专项涵盖其他安装路径、包缺失、源码／资源／清单漂移、依赖、回调和错误 build，以及失败前后合成账本及存储计数。Linux CI 从约束安装的依赖重建到临时目录，运行同一预检及 6999 合成解码。旧固定目录在干净检出上缺失时，仅其本机专项跳过；重建分支必须通过。具体提交的 CI 结果见草稿 PR 检查。

解析器和目标 build 来源可随代码重建。真实准备还依赖已授权研究目录、原登记及引用路径、对应录像、元数据和补丁快照。原研究 140 场开发已完成，60 场独立验收封存；本轮验收使用合成输入。AD5 接线基于 [AD4 草稿 #79](https://github.com/xrfc/dota2-timing/pull/79) 的原提交 `d6c1b70`。

### 冻结调用与合成接口检查

12 月 16 日维护 D10。这里记录旧接口的实际调用顺序，供新生产者或依赖版本出现时逐项核验。测试只创建临时合成目录和虚构实体。没有复用研究尝试、原始录像、身份凭据或开发结果。

| 边界 | 当前能复验的内容 | 仍需另行处理的情况 |
|---|---|---|
| [旧准备函数](../scripts/capture_map_runtime.py) | 按位置返回规格、来源、地标、压缩包或原始文件路径、兼容目录、包内文件摘要、依赖版本。树探针和补丁证据脚本动态加载它，使用最后四项。用同一合成来源检验发布、读回和拒绝。 | 新生产者确需共用时再引入具名返回值和适配器，分别复核旧版身份、产物和拒绝路径。冻结文件保留。 |
| [显式 v2](../src/dota_items/sources/gem_capture_v3_review_v2.py) | 在独立解释器导入临时复建的 Gem。用合成 tick 替代读取，调用原有实体选择和坐标换算。核对重映射的资源下标、队内槽位、非英雄句柄、同秒去重、完整坐标取整及缺坐标返回空值。 | 依赖变化时先在隔离环境复核接口语义和包身份。没有打开录像，不能声称新旧录像解析等价。 |
| [行动模型](action-model-migration-design.md) | 用既有 M1 分层和制品测试验证按能力匹配、拒绝未登记组合。真实兼容矩阵仍为空，尚无登记可据此接入。 | 训练编排、制品迁移和应用接入按 M2–M4 分开取证。新增真实用途、训练和独立验收须另行决定。 |

在仓库根目录复验。需要已有项目环境和固定的解析依赖。测试自行在临时目录重建兼容包，不安装依赖。

```bash
PYTHONPATH=src .venv/bin/python -B -m pytest -q \
  tests/test_capture_map_runtime.py tests/test_capture_tree_probe.py \
  tests/test_patch_evidence_io.py tests/test_patch_evidence_producers.py \
  tests/test_patch_capture_receipt.py tests/test_review_study_environment.py \
  tests/test_review_entrypoint_transition.py tests/test_model_action_architecture.py \
  tests/test_artifact_versions.py tests/test_review_study_artifacts.py
```

专项从 182 项扩到 186 项，全部通过。逐对调换七个返回值，原单项测试漏掉 21 种中的 6 种，补齐断言后 21 种均能发现。补丁证据脚本在成功时可以读回合成发布物，兼容包在运行中变化或样例被截断时拒绝发布。最初夹具提前挂入实体管理器，导致回调注册失败，按注册后提供实体的顺序修正。再分别改错位置、资源下标、英雄选择和缺失值，四种错误均被新测试识别。26 份历史源码与 7 个显式入口在原路径复核摘要通过。
