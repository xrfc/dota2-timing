# 复盘研究前三项架构债：版本、身份与推理边界

2026-12-08后续授权与真实运行接入见[Q17](review-q17.md)。本文记录工程版接口完成时的边界。

2026 年 12 月 7 日，[用户授权](decisions/2026-12-07-review-study-architecture.md)先处理 [AD1–AD3](development-review-2026-12-07.md#3-架构债清单与完成标准)，保留冻结来源与研究结果，当时暂不启动新训练。研究选择见 [Q17 当时的预案](review-742a-study.md#下一轮实验具体方案2026-12-07待确认)及[后续执行结果](review-q17.md#开发结果与失败复盘)。

12月9日后续工程见[AD4 研究中断恢复](review-study-recovery.md)，涵盖正常准备与中断共用的接纳函数、原预算及拟合账本。

## 1. 交付边界

新增版本与原链并存，未原地改写 `review_study.py` 协议、旧账本、旧模型／工作流／报告／CLI。新增入口只提供协议检查、只读版本视图、候选编排、可信数值工件和合成集成检查。它没有接管140场研究、原60场验收或旧B5页面，也没有创建真实兼容矩阵记录。旧26来源及原337场研究证据继续保留。

| 架构债 | 工程实现 | 尚未取得的资格 |
|---|---|---|
| AD1 协议与复合候选 | 精确版本分派、不可自增权限的父研究视图、两阶段／校准候选规格与实际编排 | 新研究协议批准、真实预算消费和研究工作流接入仍需Q17及后续显式集成 |
| AD2 冻结身份耦合 | 模型生产、消费者、展示分别记录；真实字节校验；展示可重新绑定；验收组合仍整体摘要 | 旧真实模型迁移、新消费者真实等价证据及真实矩阵登记未执行 |
| AD3 训练与推理依赖 | 数值前向独立模块；拟合按显式调用惰性加载；树后端通过明确回调传入 | 不承诺任意树后端无sklearn；新数值候选效果未测试 |

上述“工程完成”指接口和合成验收出口，不表示旧链已经退役、下一轮研究已经执行或模型效果改善。AD4–AD8继续按计划独立处理。

## 2. 模块与公开API

所有新模块登记为路线B `awareness / active`。contracts仅使用标准库；data不导入modeling/workflow；modeling不导入data/workflow；唯一集成编排放在workflow。

| 模块 | 职责与入口 |
|---|---|
| [contracts.review_study_versions](../src/dota_items/contracts/review_study_versions.py) | `protocol_spec`、`resolve_protocol`、`candidate_spec`、`training_plan`、`fit_counts`；精确协议、组件、折与种子 |
| [data.review_study_versions](../src/dota_items/data/review_study_versions.py) | `read_versioned_study`只读；`engineering_study_documents`返回合成视图文档字节，不写账本 |
| [contracts.review_study_bindings](../src/dota_items/contracts/review_study_bindings.py) | `TrustedConsumers`、`PresentationIdentity`、`bind_review`、`rebind_presentation`、`freeze_evaluation` |
| [modeling.awareness.review_study_artifacts](../src/dota_items/modeling/awareness/review_study_artifacts.py) | `write_bundle`、`read_bundle`、`predict_bundle`、`rebind_bundle`，保持身份与实际字节一致 |
| [modeling.awareness.review_study_inference](../src/dota_items/modeling/awareness/review_study_inference.py) | `validate_state`、`make_state`、`predict`、`raw_scores`、显式内存旧状态转换；不读工件或训练 |
| [modeling.awareness.review_study_candidates](../src/dota_items/modeling/awareness/review_study_candidates.py) | `fit_candidate`、`cross_validate_candidate`；注入learner、按比赛嵌套拟合、预算与失败传播 |
| [modeling.awareness.review_study_training](../src/dota_items/modeling/awareness/review_study_training.py) | `NumericalLearner`提供显式数值拟合适配及内存树后端；本轮通过替身检查调用，不运行新研究拟合 |
| [workflow.review_study_engineering](../src/dota_items/workflow/review_study_engineering.py) | `synthetic_check`连接协议、构造状态、可信读取、预测、展示修订和组合摘要 |

### AD1：版本与共同研究身份

旧 `review-study-742a/1`描述必须与原协议完全一致，不能只凭schema相同就接纳。新 `review-study-engineering/2`明确标记 `real_training_allowed=false`、`independent_evaluation_allowed=false`，记录候选建议，不把建议当作用户研究决定。未知版本、协议字段／摘要不符均拒绝。

只读调用为 `read_versioned_study(root, authority_path=..., authority_sha256=...)`。授权文件和摘要须来自调用方独立可信配置；不能从待读目录自报的摘要推导信任。v1核验授权根、真实协议及当前账本；v2通过固定父引用和父账本检查点读取同一预算、同一验收身份。子目录不能声明自己的计数器或验收状态。父计数、已登记比赛和验收消费不得相对检查点回退；`started/completed/failed`不会因另开run变为未用。读取期间文件漂移拒绝。

`engineering_study_documents`只生成四份文档字节供测试临时目录使用，不登记真实授权。快照仅是观察，不是锁、事务或训练／验收许可；本轮没有实现新的真实预算消费器。

### AD1：候选与训练编排

保留mean/tree/sequence规格，另为 `income_neutral_30`登记 `two_stage_tree`，为 `risk_death_30`登记 `calibrated_sequence`。规格包含组件角色、固定轮数、内层折、原始分数需求和工程状态；伪造或修改规格拒绝。

- 两阶段收入：在所有已知标签上拟合“是否有野怪收入”，在正收入子集拟合金额；预测为两者乘积，两个阶段都按行动条件输入。五折共10次组件拟合，最终2次；不足支持量或任一组件失败使完整候选失败。
- 校准死亡风险：每个外层训练池内重新按比赛三折产生原始logit，再拟合Sigmoid，并在整个外层训练池重拟合基础序列。外层验证比赛不参加任何拟合。五折共20次序列、5次校准；最终完整开发池按同样结构执行4次序列、1次校准。
- 校准不接收全局OOF分数；未知标签保留统计并排除拟合，不能填零；折、种子和次数由同一契约提供。调用轨迹记录组件、训练比赛、样本数、种子和迭代上限。
- `cross_validate_candidate`返回各折诊断、预测及整体工程资格，不自动选择赢家、不声称达到统计门槛。低层拟合函数不代替用户授权或真实运行账本。

本轮验证使用假learner记录谁被用于拟合、评分和校准。数值拟合适配保留可用实现，但没有借工程检查训练真实数据或生成新的研究结果。

### AD2：身份与可信读取

沿用[既有身份契约](../src/dota_items/contracts/artifact_versions.py)，不另造宽松兼容规则。`review-study-artifact/2`包含独立生产者代码／环境身份、实际模型payload和manifest摘要、由精确协议派生的任务／特征／标签／划分身份。数值状态使用JSON，树模型仅在JSON中引用backend ID；后端字节单独绑定摘要。

写入只接受新目录，最后写manifest。读取验证实际manifest、model、protocol及全部后端字节，验证完成前不调用后端解码／预测器。没有隐式pickle/joblib加载；树预测回调明确接收已核验、保留在内存中的字节。`LoadedBundle.state`返回独立副本。

消费者兼容登记来自独立摘要固定的registry；其证据字节必须匹配同一模型、协议、程序、环境、目标和用途，还受支持时间／撤销状态限制。预期模型、协议、消费者身份和registry摘要来自调用方独立可信配置；当前消费者的实际代码／环境由调用方核验，不从bundle自报值取信。合成入口的代码摘要覆盖前向、工件读取及相关契约模块。此验证证明证据绑定与完整性，不证明任意外部声明的验证结论属实；真实登记仍须实际等价证据和批准。`REAL_COMPATIBILITY_MATRIX`保持为空。

展示身份单列代码、资源、结论规则。`rebind_bundle`不调用fit，也不改变模型字节；若消费者改变，必须找到新的精确登记。换特征、任务、模型、协议、目标或用途不能冒充展示修订。独立验收前仍须固定 `freeze_evaluation`的完整组合摘要；该函数只是绑定，不开启验收、不重置一次消费记录。

### AD3：数值前向与训练隔离

推理状态严格校验字段、维度、数值范围和后端引用；序列和校准只做数值前向。`predict`读取决策时特征和必要的候选行动，不读取未来target。原始logit为公开接口，供校准编排使用。

`NumericalLearner`在显式拟合调用内部才导入旧数值拟合或优化器；旧被冻结数值文件不修改。树消费者需自行提供与登记环境一致的后端读取／预测器；不能仅凭backend ID授权任意反序列化。内存旧状态转换不包含文件读取、训练或兼容登记，也未用于真实旧模型迁移。

## 3. 命令与复验

在仓库根使用现有环境：

```bash
PYTHONPATH=src .venv/bin/python scripts/review_study_engineering.py protocol
PYTHONPATH=src .venv/bin/python scripts/review_study_engineering.py protocol --version review-study-742a/1
PYTHONPATH=src .venv/bin/python scripts/review_study_engineering.py self-check --destination reports/review-engineering-example-001
```

第三条目标目录必须不存在，已有目录拒绝覆盖；失败后保留已写文件供检查，重试使用新的目录。合成检查没有study/model输入参数，不访问真实账本、录像或冻结模型。它写出构造状态、合成消费者登记／证据及`receipt.json`，只证明这个fixture的接口连通。其验证时间固定为fixture中的2026-12-07，不是长期有效的真实消费者许可。

专项测试包括 `test_review_study_versions.py`、`test_review_study_versions_io.py`、`test_review_study_bindings.py`、`test_review_study_artifacts.py`、`test_review_study_inference.py`、`test_review_study_candidates.py`、`test_review_study_training.py`、`test_review_study_engineering.py`。模型专项与跨层专项已分别登记；最终仍串行执行 `scripts/check.py --scope all`，核对前后文件指纹。

## 4. 验证记录与后续

2026-12-08已通过[组合验收与保留性收据](archive/acceptance/review-study-architecture-20261208.json)：新增164项工程测试，连同架构／scope／文档专项共211项通过；串行全量 **5119项pytest、22项unittest、Ruff与全部Node检查通过**，耗时300.46秒，10191个跟踪及未跟踪文件在验收期间无漂移。全量后仅补验收摘要与文档，不再改源码／测试；文档链接／索引再作专项复验。

原9723项源码／脚本／测试／知识清单中，脚本导航1项按文档授权更新，其余9722项逐字节不变；另两处既有工程文件仅修改架构登记和检查scope。现有研究账本／协议／模型／报告11248项摘要全部不变，原冻结摘要仍为`3977a9dcad2610f844a96d056546c80907b6860b58d98a92199f3af2e6f0556b`。核对只读取字节和封存元数据，没有反序列化真实模型、读取验收录像、迁移工件或新增兼容记录，60场仍为`sealed`。

独立复核修正并回归了数值边界：树后端非有限值、序列计算／收入反缩放和校准溢出均明确拒绝，不能先截断成零或概率端点而掩盖错误；合法有限负收入仍按公式截零。构造状态CLI的6项组合检查通过：预测值、模型字节／身份保留、展示与标签扰动不改预测、完整组合摘要改变、未登记消费者拒绝。本地详细日志位于`reports/review-study-architecture-20261207-001/`；本轮没有改页面，未新增真实浏览器或模型效果验收。

AD1–AD3 验收时，Q17 的两个候选、研究协议及原 60 场用途需要另行评审。后续已登记真实运行账本与生产者，完成有界开发对照和[失败复盘](review-q17.md#开发结果与失败复盘)。原 60 场未开启。模型效果与行动建议仍需单独验证。
