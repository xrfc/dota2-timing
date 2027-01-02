# 去过度哈希瘦身决定（2026-12-31）

用户明确批准对仓库进行“去过度哈希瘦身”，将机器学习实验必需的数据/模型哈希与过度工程化的源码逐文件哈希彻底区分开来：

1. **保留真正必要的 ML 纪律哈希**：
   - 数据集划分与 60 场独立验收封存边界哈希；
   - 外部游戏快照（如 `7.41f` / `7.42a`）及仍被代码与测试引用的 69 份公开指标/数据基线（保留于 `docs/acceptance/`）；
   - 正式冻结模型的权重与元数据哈希。
2. **退役普通源码的逐文件 SHA-256 清单锁**：
   - 源码版本交由 Git commit 管理，功能回归交由行为级单元测试（如 `tests/test_decision_public_delivery.py`）兜底，不再额外维护逐文件源码字节 SHA-256 manifest；
   - 退役 `scripts/verify_decision_delivery.py` 与 `tests/test_decision_delivery_verifier.py`，并将 `docs/acceptance/decision-progression-20261215-001` 至 `20261220-007` 等 8 个源码清单目录归档至 `docs/archive/acceptance/`；
   - 后续新功能（F1–F3、轻量赛后体检卡、Windows 兼容演进等）一律不再引入源码指纹锁。
3. **归档不再被代码/测试引用的历史验收回执**：
   - 将 `docs/acceptance/` 中 82 份无代码/测试引用的历史验收回执一并归档至 `docs/archive/acceptance/`（连同上述 8 个清单目录共归档 90 项，`docs/acceptance/` 从 159 项收敛至 69 项），并同步更新维护文档中的相对链接。
4. **不变项**：
   - 不改动数据口径、模型权重、正式机制知识库（`7.41f`）、U166 暂缓状态与 60 场独立验收封存状态。
