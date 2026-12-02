# 7.42a安装资源身份补证

## 本阶段与原补证的关系

2026-12-02用户继续开发，接续[固定前阶段总结](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/mechanics-followup.md)的49条优先＋48条前批遗留。97行／41主体／63个计划对照保留；本阶段选择其中Portal/Bear数字身份问题，不重做427条审阅，不将来源补证计为运行用例通过。原[连续性队列](patch742a-mechanics-continuity.md)及正式知识入口不改动。

从最新origin/main独立开发，未引入待合并#69–#72的生产实现。#72固定附件用于界定问题与行关联；本轮生成新独立身份包，不覆盖其“当时未找到”的历史结论。

## 来源与观察

只读访问本机`D:\SteamLibrary\steamapps\common\dota 2 beta`，安装元数据仍为ClientVersion/ServerVersion 6999、Steam build 27041011，清单StateFlags=4。当前steam.inf与用户先前树表ZIP中的原文件逐字节相同，SHA256为`07b10264df6b49ad4dd9125b222da495dcd7591c6b2b3f8fd1ec7e51f6b58594`。这是安装元数据与所选资源的关联证据；没有启动引擎，不证明当前运行搜索路径、实际加载的技能或游戏行为。

VPK目录包含388773条，完整目录SHA256为`9f174fd7447dac4665985092b24bf5af3f2e2af060f8a7d7e3bbef8379cf57bc`。本轮读取7个成员：完整技能ID表、单位表、英雄索引、德鲁伊／孽主／维萨吉三个英雄文件、英文技能本地化。其中三份英雄文件和英文技能本地化与12月1日镜像只差CRLF/LF，显式换行转换后相同；另外三份注册／索引／单位表不在旧镜像中。这不能推广成全部132份镜像与安装相同。每个成员记录完整SHA256、CRC32、预载长度、archive index、offset及length；同时固定所涉及的完整分卷SHA256，并在发布前重读。只保存所选成员到本地新目录，没有全包解压。

| 问题 | 本轮新增静态证据 | 仍未解决 |
|---|---|---|
| Bear能力1888 | `DOTAAbilityIDs/UnitAbilities/Locked`将1888直接映射到`lone_druid_spirit_bear_summon_druid`；单位`npc_dota_lone_druid_bear1`的Ability4明确引用该内部名 | 补丁父层hero_id1961没有直接桥；德鲁伊HeroID80不能替代它；存魂和掉落顺序未实测 |
| 跨域同名 | 同一内部名在`ItemAbilities/Locked`另登记1876 | 只保留资源中的两个命名域，不能推断1876为当前可用物品或运行技能ID |
| Portal | Gate本体865和`abyssal_underlord_portal_warp`842各有注册；隐藏子技能定义可独立定位 | 原补丁只有Portal文字、无数字；所选英文技能本地化没有portal_warp标题，无法把原文直接认证为842；Morph追加施法排除仍未知 |
| Visage | 四个关联技能的资源ID与定义可独立记录，供下一轮采集识别 | 英雄／佣兽的实际等级、升级显示、施法与冷却执行映射仍待运行证据 |

身份注册不等于实体编号、句柄、技能槽序号或数组下标。定义位于英雄文件下只说明词法位置；熊灵单位技能槽是另一条明确的静态关联证据。Portal单位空技能槽也不能证明引擎不会动态添加能力。数字身份只补齐Bear能力这一段；完整原说明身份问题关闭0项、运行对照执行0项、原队列移除0行。

[原行关联附件](../knowledge/mechanics/reviews/patch742a-resource-identity-20261202/followup-links.json)保留完整原行，未应用修订。本轮直接关联#72的11行：Gate七行、Morph复制一行、Gem两行、Rapier一行；原说明的宽作用域还包含旧排除与其他机制，不能将其全算作已解决。U51对Gate旧持续施法行的裁定不因隐藏子技能含CHANNELLED而重裁。

## 接口与复验

- 共享`sources.vpk_reader`只读VPK v2，返回不可变目录和精确成员字节；有界解析、路径／重复项检查、预载＋正文CRC、并发漂移检查。参考开源主项目[ValvePython/vpk](https://github.com/ValvePython/vpk/blob/master/vpk/__init__.py)和[ValvePak](https://github.com/ValveResourceFormat/ValvePak)。当前环境没有可直接复用的已安装读取库，因此使用标准库实现，不增加依赖。没有校验发布者RSA签名或分卷内部MD5表；SHA与CRC不等于发行者签名认证。
- 共享`data.resource_identity`复用无损KeyValues tokenizer，精确路径查询拒绝重复歧义，保留UnitAbilities／ItemAbilities命名域及原说明父层数字；只生成静态观察。
- `data.resource_identity_io`固定7个成员、官方说明SHA和生产源码，分别提供`publish_identity`与`verify_identity`。CLI只收参数；输出新目录使用原子不覆盖发布。Steam清单只写出appid、StateFlags、installdir、buildid四字段和原文件SHA，不输出账号字段。

```bash
# 只读Windows安装，输出必须是尚不存在的本地项目目录
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/inspect_resource_identity.py \
  --installation '/mnt/d/SteamLibrary/steamapps/common/dota 2 beta' \
  --output data/patch742a-resource-identity-20261202/capture-r1

# 离线复验所选原字节、结构观察、能力门禁及生产源码
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/inspect_resource_identity.py \
  --verify data/patch742a-resource-identity-20261202/capture-r1 \
  --packet-sha256 d507d1ae14089ce3d32bc0ea817300bef845d70ba66f3d2ad20becbe8807c419

# 同时复验当前安装：在上条命令再加 --installation '<安装目录>'
```

离线模式需要外部固定的identity.json摘要；它能复算所选成员与全部观察，但不能凭已记录的清单／VPK摘要独立恢复原安装。当前安装复验模式（无网络）重新读取原元数据、目录与所选分卷并逐项比对；Steam更新后应失败，不能绕过哈希失配。原始成员留在忽略的data目录，公开身份包只保存摘录、结构引用和摘要，不分发VPK。干净克隆不具备本地来源，不能声称可独立完成真实安装复验。

## 验收与下一步

验收记录位于[本轮验收](acceptance/resource-identity-742a-20261202.json)，公开机器记录位于[身份包](../knowledge/mechanics/reviews/patch742a-resource-identity-20261202/identity.json)。专项覆盖真实格式的合成VPK、分域ID、重复引用、摘要漂移、门禁篡改、安装更新和发布前变化；最终串行全量验收含文件指纹。串行全量4549项pytest、22项unittest及Ruff／格式／Node通过，10117文件前后无漂移。140项新增专项已通过，真实CLI离线与安装复验通过，错误SHA负例拒绝。独立IO审查通过；额外语义复核因服务额度未完成，主执行者已逐项核对11条原行、4个case关联及身份边界。没有UI变更。

下一阶段先实现Marci/Visage的最小只读运行记录器及严格接收器，再按固定版本和正反对照取得运行证据。Portal原文绑定、Bear1961父层身份继续保留，不能用更多静态摘录替代运行观测。游戏启动受既有本机规则约束，本轮只处理安装文件。正式知识仍7.41f、26冻结来源和原337场评分状态保持不变；数据范围、段位、标签、特征、划分、模型及指标均未改变。
