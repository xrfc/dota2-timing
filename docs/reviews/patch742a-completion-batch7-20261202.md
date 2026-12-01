# 7.42a 完成复核第七批：交互、全局范围与工程依赖

本批完成97行、30主体的来源与历史条件审阅。已核完整两期API对象、完整KV定义、官方说明上下文及7条工程依赖；没有新增采集、游戏运行验证、训练、用户批准或准入。全部原blocker保留，正式使用、行动复盘、评分、训练与补丁准入均关闭。

本批结果为3行 `source_change_documented`、68行 `scope_context_retained`、26行 `evidence_gap_retained`。这是说明审阅发现的分类，不是解除门禁；其中“记录来源变化”同样可以保留身份或运行证据缺口。27主体完整对象和KV相同；有变化的3主体是Raid Boss中文标题、Spirit Bear神杖转移参数/附注、Phantom Strike攻速数组。

## 固定来源与复验范围

- [逐行审阅JSON](../../reports/patch742a-mechanics-completion-20261202/batch7-assessments.json)，SHA256 `f3083de538ba5366d8628c2e26cff5dd8c333825bb889d38bd5b4d3f95eaa0a2`。
- [本批原始97行选择](../../reports/patch742a-mechanics-completion-20261202/batch7-rows.json)，SHA256 `b6d0849508914bc87c95e96a50f311577bb06db2a9859036c6aef91ad8c77183`。
- [原连续性](../../reports/patch742a-mechanics-20261201/r1/continuity.json)，SHA256 `b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f`。
- [官方7.42a英文说明](../../knowledge/mechanics/reviews/patch-update-2026-12-01/valve-patchnotes-7.42a-english.json)，SHA256 `e0a08c6ceca0fa3d7900d9644f1db0d76a970ae07feeb53b518c30cda13d3770`。
- [固定影响范围](../../knowledge/mechanics/reviews/patch-update-2026-12-01/impact-scope.json)，SHA256 `60c7d706005fd185b31997c1d8a85bb42fa8a1c4a68cad10213c10306eb3cc58`。
- 112个完整API对象、60个完整KV定义及7条原工程proof逐一核对文件/对象/定义SHA。117个读取来源文件的固定哈希见JSON `reviewed_source_inventory`；工程整文件比较另列，历史政策仅作历史。
- 每行保留continuity pointer、baseline SHA、original blockers、condition、basis，以及quotes、condition_notes、applied_user_decision、旧批准与完整 `original_continuity_row`。7工程行还保留升级条件、去重组、proof及unknown。
- U40/U44/U51/U58/U59/U72/U88/U100/U102等旧裁定保持历史身份；本批97行旧patch approval均为false，目标批准也均为false。没有把原 `historical_policy_retained` 当作当前批准。
- JSON按完整对象保留原始数组差异，并以唯一special value名称对齐旧/新索引。Spirit Bear插入新参数造成的后项移位不能当作多项参数变化。未删除命石原文，但未将其用作基础正向机制依据。

## 本批必须保留的边界

- Morph子条目继承神杖追加施法父条件，不能写成Chen、Enchantress、PA、Snapfire、Spirit Breaker或Underlord的原生技能被取消。变成Ogre时禁Multicast也不取消原生Ogre的Multicast。
- Fiend’s Gate Portal子技能数字身份未闭合。Underlord容器覆盖不表示所有技能或Gate本体发生变化，不能用API 865替代子技能；Firestorm、Atrophy Aura及Pit的未变原文各自保留。
- Marci双期API说不触发反射，官方说明却明确列Rebound方向修复。按U182保留官方优先，同时记录矛盾与运行证据缺口；未变文本不能当作反射测试通过。
- Gate三条神杖旧quote写两端各产生深渊，两期API写远端；Raid Boss旧quote/condition写damage reduction，两期原文写physical damage barrier。这些是既存冲突，不归因为本次补丁新增，不悄悄改旧行。
- Spirit Bear新增6秒只针对在德鲁伊与熊灵间转移的神杖，保留商店例外；不是熊灵全技能禁用6秒，也不是attack_leash_range从1100改6。存魂丢落物品的1888/1961缺直接数字身份。
- Phantasm的关联限次和刷新属于Armageddon1910，不是只生成一个幻象；Smoke使中立单位“尝试逃跑”，不能新增fear或强制位移标签。
- Infest的3秒Open Wounds链接保留升级、触发、受益者和未知等级；healing/lifesteal同组去重。全局反射命中来自保守工程依赖传播，不宣称Infest被官方改为可反射。

## 主体与逐行结论

### abyssal_underlord_atrophy_aura（3行）

官方Morph神杖例外中的Fiend’s Gate Portal子技能数字身份未闭合；本主体因Underlord容器被保守覆盖，不能说该技能本体已变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整双语对象与KV未变。
- 破坏禁用降攻击光环及新攻击力获得，不推已有攻击力被删除。

下一验证动作：先补Portal子技能的直接身份与Morph神杖调用归属，再复核与光环状态实际相关的路径。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `b22d5cb25c77d40d716c` / `attack_damage_reduction` | 旧行限定光环内敌方单位的基础攻击力降低且孽主未被破坏；不泛化为总攻击力或全图降攻。 | `scope_context_retained` |
| `7e27f12f0b4f447465c7` / `aura` | 保留周围敌方单位的被动光环及破坏条件，Portal容器命中不能证明光环范围、强度或来源变化。 | `scope_context_retained` |
| `6457615498000fc93fb1` / `break_sensitive` | 原IsBreakable与附注指向降攻击光环失效、停止获得新攻击力；仍不声明清除已有加成。 | `scope_context_retained` |

### abyssal_underlord_dark_portal（7行）

官方Morph神杖例外中的Fiend’s Gate Portal子技能数字身份未闭合；本主体因Underlord容器被保守覆盖，不能说该技能本体已变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- API Fiend’s Gate为865，KV另有portal_warp；名称相近不足以认证官方Portal子技能就是865。
- 三条神杖旧quote称两端各召怨念深渊，两期完整API均写仅远端，属于既存引文冲突。
- U51不把Gate本体归为channeled；英雄使用门的持续施法与此历史分类分开。

下一验证动作：先核Portal子技能ID与Morph复制调用；单列神杖远端/两端引文冲突，再设计原生Gate与复制Portal对照，不改旧分类。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `audit:abyssal_underlord_dark_portal:aoe_damage:scepter` / `aoe_damage` | 保留神杖条件及怨念深渊伤害来源；旧quote“两端”与两期scepter_loc“远端”冲突，不能认证两端均有范围伤害。 | `evidence_gap_retained` |
| `audit:abyssal_underlord_dark_portal:displace_other:base` / `displace_other` | 旧行指英雄对门持续施法后到另一端，不是无条件强制搬移；不据portal_warp的CHANNELLED字段给Gate本体新增分类。 | `evidence_gap_retained` |
| `7.42:c056` / `grant_vision` | 旧证据只给神杖shot_vision=100及shot_vision_duration=1.5，不是基础门永久全视野；发射/命中触发与实际覆盖尚未验证。 | `evidence_gap_retained` |
| `audit:abyssal_underlord_dark_portal:ground_zone:scepter` / `ground_zone` | 神杖生成深渊的区域机制保留；“两端各一个”与两期原文仅远端矛盾，不能自行扩大区域。 | `evidence_gap_retained` |
| `audit:abyssal_underlord_dark_portal:root:scepter` / `root` | 缠绕来自神杖关联的怨念深渊；两端/远端冲突保留，同一目标深渊作用间隔也不能省略。 | `evidence_gap_retained` |
| `c989d06692066a02ad9f` / `self_mobility` | 保留两个门、最小间距及自己对门持续施法后传送；创建门不等于立即位移，Portal例外不等于Gate不能使用。 | `evidence_gap_retained` |
| `7.42:c055` / `slow` | 只记录神杖shot_movement_speed_pct=40、shot_slow_duration=2.5，不给基础门无条件减速，不推所有经过门的单位被减速。 | `evidence_gap_retained` |

### abyssal_underlord_firestorm（2行）

官方Morph神杖例外中的Fiend’s Gate Portal子技能数字身份未闭合；本主体因Underlord容器被保守覆盖，不能说该技能本体已变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整对象与KV未变；基础火焰波与魔晶跟随友军模式分开。

下一验证动作：先澄清Portal身份和复制关系；若后续核运行结果，保持基础/魔晶及波次边界。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `90301413c857ec9066cd` / `aoe_damage` | 基础火焰波伤害目标区域敌方单位；魔晶改变施放模式和波次，不是基础范围伤害前提。 | `scope_context_retained` |
| `audit:abyssal_underlord_firestorm:ground_zone:base` / `ground_zone` | 旧claim指目标区域连续火焰波及烧灼，不表示整个持续期每个单位一直受伤，更不证明Portal改变此区域。 | `scope_context_retained` |

### abyssal_underlord_pit_of_malice（3行）

官方Morph神杖例外中的Fiend’s Gate Portal子技能数字身份未闭合；本主体因Underlord容器被保守覆盖，不能说该技能本体已变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整对象与KV未变，同一敌人只按pit_interval再次被缠绕。

下一验证动作：厘清Portal复制与原生Pit关系，再按进入区域、重复进入及间隔核查，不从容器标签认证。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `253b4e4d537c813e13fc` / `aoe_damage` | 敌方单位进入深渊才受伤；区域可命中多个进入者，不等于区域内每帧都伤害。 | `scope_context_retained` |
| `audit:abyssal_underlord_pit_of_malice:ground_zone:base` / `ground_zone` | 区域存在与每个敌人被作用的间隔是两层条件，不因容器覆盖修改区域持续或重复触发。 | `scope_context_retained` |
| `16dc010d7b98c691204a` / `root` | 进入深渊才被缠绕，同一敌人每pit_interval才能再次作用；不等于永久缠绕或Gate基础版自动提供。 | `scope_context_retained` |

### abyssal_underlord_raid_boss（3行）

英文完整对象与KV未变；中文仅special_values/0/heading_loc“最高生命值护盾：”改为“最大生命值护盾：”。官方Morph神杖例外中的Fiend’s Gate Portal子技能数字身份未闭合；本主体因Underlord容器被保守覆盖，不能说该技能本体已变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；完整原始差异保留，不以只选未变字段认证连续。

- 两期desc_loc均写按最大生命值生成Physical Damage Barrier；旧quote/condition_notes仍写Damage Reduction，既存冲突保留。
- 传送后临时移速、物理护盾及经Gate倍率分别保留，不推所有伤害减免。

下一验证动作：核对旧Damage Reduction引文与当前物理护盾；另查Portal身份及传送触发，标题本地化差异不作准入依据。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `ec3e03a5a294a8a824da` / `break_sensitive` | 保留IsBreakable旧依据和旧condition_notes全文；其Damage Reduction与两期Physical Damage Barrier不一致，不据标志推破坏禁用全部护盾、移速及已有状态。 | `evidence_gap_retained` |
| `c5c60221b29ab7606e25` / `damage_block` | 旧quote称承伤降低，两期原文却是按最大生命值计算的物理护盾；不暗改为全伤害减免或已认证护盾结算。 | `evidence_gap_retained` |
| `d459cb44e9075b5ec96d` / `haste` | 传送后临时移速及Gate倍率有文本支持，但同一旧quote的伤害降低冲突保留，不认证所有传送类别与实际增益时长。 | `evidence_gap_retained` |

### antimage_counterspell（1行）

官方全局条目改变被反射的矢量技能方向，使其与初始方向相反；只涉及反射情境，Dead Shot是既有行为例子，不是新增变更。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 主动格挡/反射与被动魔抗、魔晶复制体分开。
- 旧quote“所有”未经过本批异常矩阵验证。

下一验证动作：按主动窗口分别核Nightmare、Rebound、Walrus Kick原始/反射方向、目标与例外，保留Marci文本矛盾。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `8645534f779abf2a8d27` / `spell_reflect` | 旧行仅主动反制窗口内的指向技能反弹；新方向语义可能改变落点/行走方向，API/KV未变不能证明所有技能都成功反弹。 | `scope_context_retained` |

### bane_nightmare（5行）

官方全局条目改变被反射的矢量技能方向，使其与初始方向相反；只涉及反射情境，Dead Shot是既有行为例子，不是新增变更。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整API/KV未变；U88是历史机制归类，不是引擎CHANNELLED命令锁定的实测。
- 首秒无敌、受伤唤醒例外、直接攻击转移及多样施法站定各有条件。

下一验证动作：按正常/多样施法、原始/反射及敌友目标核方向与状态；U88沿用历史身份，不形成新批准。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `audit:bane_nightmare:channeled:base` / `channeled` | U88接受channeled是项目历史分类；“使目标沉睡”与持续效果不证明施法者持续占用引擎施法条，反射修复不自动改裁定。 | `scope_context_retained` |
| `audit:bane_nightmare:forced_action:base` / `hypnotize` | 目标朝选定方向行走，多样施法可站定；新反向只针对反射矢量，不改变正常选向事实。 | `scope_context_retained` |
| `66eb2daa396ee9d70c16` / `invulnerable_untargetable` | 只在噩梦第一秒无敌，不能把整段睡眠当无敌，方向修复不认证无敌时序。 | `scope_context_retained` |
| `bba8181fa3bbcdf47709` / `sleep` | 保留敌友英雄、可站定及祸乱之源自身伤害不唤醒等条件；反射方向不等于睡眠/唤醒/转移已全部验证。 | `scope_context_retained` |
| `66c83fd19d03f7870d8d` / `unit_target_spell` | 敌友英雄分类保留；目标阵营与矢量方向不同层，不由分类推全部格挡/反射/免疫组合。 | `scope_context_retained` |

### chaos_knight_phantasm（4行）

官方1910对应Armageddon：Phantasm施放刷新它，每次Phantasm仅能使用它一次。Phantasm完整双语对象/KV未变；一次限制属于子技能，不是幻象数量或Phantasm自身次数。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- Armageddon和Phantasm的状态生命周期、刷新与幻象控制未执行。
- 基础幻象、神杖全球友军幻象及概率额外幻象分开。

下一验证动作：将Armageddon1910与Phantasm5429状态分开，后续核一次使用及下次施放重置，不从限次推幻象数量变化。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `e44c64c9bf47c900d723` / `applies_basic_dispel` | 仅表示施放Phantasm的弱驱散；子技能刷新规则不直接证明驱散类别或例外变化。 | `scope_context_retained` |
| `acd236f8c445f46590ba` / `illusions` | 基础Phantasm生成混沌骑士幻象；每次Phantasm一次限制属于Armageddon，不能误读为只生成一个幻象。 | `scope_context_retained` |
| `ef844c73cf4f01b4a226` / `illusions` | 神杖条件保留：施放时全球友军幻象与混沌骑士产生幻象时概率额外幻象是两种触发，子技能限次不能替代其概率/数量条件。 | `scope_context_retained` |
| `fee22ca7c44ce05ef406` / `invulnerable_untargetable` | 只在施放Phantasm的invuln_duration窗口无敌，不属于Armageddon全程；刷新说明不认证闪避时序。 | `scope_context_retained` |

### chen_holy_persuasion（4行）

官方条目是Morph神杖额外施法例外，须继承父条目条件；不表示原英雄这项技能被删除、无法施放或取消普通效果。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 控制敌方/中立小兵获金钱；远古需魔晶，不把Enchant的经验收益套入。
- 自身召回受控小兵与对敌控制属于不同模式。

下一验证动作：分开Chen原生与Morph神杖复制模式，对受控单位上限、远古条件及延迟传送/取消核查。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `7.42:c039` / `displace_other` | 对自身施法后召回其受控小兵，保留延迟及受敌方英雄/单位伤害取消条件，不是任意敌人立即传送。 | `scope_context_retained` |
| `2a62e2195b704870fc49` / `economy` | 控制敌方小兵或中立生物获一定比例击杀金钱，远古需魔晶，不改成经验收益。 | `scope_context_retained` |
| `604721f64673de1acc42` / `summons` | 项目把接管小兵列作summons，不等于凭空新造单位；敌方/中立小兵、上限和远古魔晶条件保留。 | `scope_context_retained` |
| `b4dd067193a945a44cc9` / `unit_target_spell` | 按模式含可劝化敌方/中立小兵及自身召回，不能由字段推出可指向任意敌方英雄。 | `scope_context_retained` |

### enchantress_enchant（5行）

官方条目是Morph神杖额外施法例外，须继承父条目条件；不表示原英雄这项技能被删除、无法施放或取消普通效果。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 英雄分支驱散减速，非英雄分支有限期控制并给经验，不是支配英雄。
- 基础控制和神杖多控分开，不能把Morph神杖条件赋给原生基础技能。

下一验证动作：按英雄/非英雄及原生/复制分别核，保留期限、经验及多控升级条件。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `a7d3c2935a4cc9507c6b` / `applies_basic_dispel` | 弱驱散属于对敌方英雄施放的分支，控制小兵分支不自动套用相同驱散对象/效果。 | `scope_context_retained` |
| `31aa49f6713aeab572bf` / `economy` | 控制非英雄获得xp_gain_pct经验，不是金钱收益或控制英雄的收益。 | `scope_context_retained` |
| `61882e5da9145eef51f9` / `slow` | 敌方英雄被驱散并减速slow_duration，攻击距离利益另列；复制例外不删除原生减速。 | `scope_context_retained` |
| `283710ee47807de4c17f` / `summons` | 可转化非英雄控制持续dominate_duration，神杖才允许同时多控；与Morph神杖追加施法条件分开。 | `scope_context_retained` |
| `fcf1c4a714e71df7a7f5` / `unit_target_spell` | 保留敌方英雄/可转化非英雄条件与两种结果，字段不认证所有单位、免疫和反射组合。 | `scope_context_retained` |

### enigma_malefice（3行）

Malefice完整双语对象/KV未变；英雄容器命中的是20级Eidolon伤害天赋+30→+25。工程完整英雄依赖每语言仅abilities/1/special_values/6/bonuses/0/value变化。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 魔晶召唤工程证据限定enemy_hero、each_malefice_stun、Eidolon且can_multiply=false，原无实际游戏执行。
- 不把Eidolon天赋变更称作Malefice眩晕间隔、目标或召唤机制直接变化。

下一验证动作：按工程条件复核有无天赋、敌方英雄/小兵、每次眩晕产物及不可分裂；先复验来源，事件留待后续有界验证。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `948d246833ab62d6d1b2` / `stun` | 基础按tick_rate重复眩晕文本未变，英雄容器的虚灵体伤害天赋变化不证明眩晕次数/时长变化。 | `scope_context_retained` |
| `audit:enigma_malefice:summons:shard` / `summons` | 只承接魔晶、每次对敌方英雄眩晕产生不能分裂Eidolon的旧工程条件；整英雄依赖天赋变更，原unknown保留，不提升7.42a准入。 | `evidence_gap_retained` |
| `a247b64952b1613bc0b9` / `unit_target_spell` | 基础敌方目标分类未变，不以天赋变化推所有单位目标规则，也不以对象同字面认证免疫/反射。 | `scope_context_retained` |

### gem（2行）

完整英文物品对象与KV未变；官方德鲁伊存魂前丢落Everlasting物品涉及Gem，但1888/1961数字身份未直接闭合。

重读两期完整英文物品对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 主动300范围4秒与被动900范围加友方视野分开，信使禁用。
- 丢落/拾取影响持有与可用性，静态参数不等于有效视野。

下一验证动作：先补存魂子技能数字身份与丢落时序，再按物品持有者、地面状态和主动/被动核视野。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `f712a652f2d473a3bac4` / `reveal` | 保留主动穿迷雾显形及被动配合友方视野的两种条件，存魂前丢落可能改变持有者，但本轮无实际视野事件。 | `evidence_gap_retained` |
| `001413a7a6c8514451d5` / `true_sight` | 旧行是主动300范围真视且信使禁用，不能扩大为落地宝石永久主动真视；存魂身份缺口保留。 | `evidence_gap_retained` |

### life_stealer_infest（4行）

Infest完整对象/KV及整英雄中英JSON两期未变。4工程行的全局反射scope来自依赖mechanism集合的保守传播，不是官方直接说Infest变得可反射。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 历史claim-key/answers只保留旧政策，不是7.42a审批；U100也非当前运行实测。
- 魔晶爆炸附3秒Open Wounds的等级、强度和伤害来源未证；healing/lifesteal是同一恢复事件，沿用去重组。
- 基础可选敌非英雄、敌英雄需神杖分开；CUSTOM/零值不能认证全单位目标。

下一验证动作：区分全局反射直接受影响能力和工程依赖保守传播；补链接等级/强度/伤害来源与去重，目标和格挡/反射另设验证矩阵。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `7.42:life_stealer_infest:healing:shard` / `healing` | 魔晶爆炸给伤害范围内敌人施加3秒Open Wounds，恢复受益者是伤害该敌人的友军；与lifesteal同effect_identity/去重组，不能计算第二次治疗，等级和强度仍未知。 | `evidence_gap_retained` |
| `7.42:life_stealer_infest:lifesteal:shard` / `lifesteal` | 这是爆炸附加Open Wounds共享伤害恢复，不是永久给噬魂鬼吸血；与healing同组去重，伤害类型及施加等级仍未知。 | `evidence_gap_retained` |
| `7.42:life_stealer_infest:slow:shard` / `slow` | 来自魔晶爆炸的3秒Open Wounds链接，不能无证据把独立Open Wounds的8秒曲线、等级、强度复制给此3秒效果。 | `evidence_gap_retained` |
| `8804d4b34b90572aa12b` / `unit_target_spell` | 保留enemy_creep_base_enemy_hero_requires_scepter；U100仅历史格挡/反射经验，不从CUSTOM或来源未变认证所有单位、免疫与反射交互。 | `evidence_gap_retained` |

### lone_druid_entangle（4行）

官方神杖在德鲁伊与熊灵间转移会失效6秒；API补充商店附近例外。另存魂前丢落圣剑/宝石的1888/1961数字身份仍未闭合，不把1961认作英雄80。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整对象/KV未变；英雄需叠层，非英雄仅施放缠绕，攻击强化对敌方英雄叠层。
- 神杖取消被缠绕时保护与范围不能从转移说明泛化。

下一验证动作：先核熊灵身份及转移神杖升级窗口，再按英雄叠层/非英雄施放核缠绕，保留U72旧范围归类。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `475274378777b6d4fcf7` / `aoe_damage` | U72旧行限定施放可缠绕区域内多个敌非英雄并持续伤害，英雄仍需层数；不把多只单位各自攻击当范围伤害新依据。 | `scope_context_retained` |
| `audit:lone_druid_entangle:attack_modifier:base` / `attack_modifier` | 强化期间攻击敌方英雄加层数，不把非英雄普通攻击当相同叠层；神杖6秒失效不等于基础攻击强化关闭。 | `scope_context_retained` |
| `18dccdf2ed967a3ed4df` / `reveal` | 只在敌方单位已被缠绕时显形，不扩为周围永久真视，存魂条目不证明范围/持续变化。 | `scope_context_retained` |
| `7349e52000dbfb77106f` / `root` | 英雄达到层数与非英雄施放时触发分开，缠绕可驱散；神杖转移期不能默认升级保护/层数规则持续有效。 | `scope_context_retained` |

### lone_druid_savage_roar（3行）

官方神杖在德鲁伊与熊灵间转移会失效6秒；API补充商店附近例外。另存魂前丢落圣剑/宝石的1888/1961数字身份仍未闭合，不把1961认作英雄80。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整对象/KV未变；基础敌人恐惧与魔晶友军驱散/移速攻速分开。
- 被缠绕者不能移动，两实体共享冷却与魔晶复制施放条件另保留。

下一验证动作：先补熊灵身份，区分德鲁伊/熊灵施法者、魔晶及神杖冷却，再核基础恐惧与友军升级各自触发。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `5bf2637d3c45f5cc0252` / `applies_basic_dispel` | requires_shard=true必须保留；弱驱散及附近友军增益属于魔晶升级，不扩成基础效果。 | `scope_context_retained` |
| `50aa3fa65238155e267e` / `fear` | 旧user_spot_check支持敌人朝自己基地逃跑，被缠绕者不能移动；敌人逃跑加速不等于友军haste。 | `scope_context_retained` |
| `ada2633dca8420825c98` / `haste` | 仅魔晶施法者附近友军的移动/攻击速度加成，不和基础恐惧目标的加速合并。 | `scope_context_retained` |

### lone_druid_spirit_bear（1行）

新增双语notes_loc/5：神杖转移6秒且近商店例外；新增special_values/8 scepter_gained_cooldown=[6]和KV值6。数组后项整体后移，不是attack_leash_range从1100变6。官方神杖在德鲁伊与熊灵间转移会失效6秒；API补充商店附近例外。另存魂前丢落圣剑/宝石的1888/1961数字身份仍未闭合，不把1961认作英雄80。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；完整原始差异保留，不以只选未变字段认证连续。

- 基础可装备物品的熊灵与其自身神杖/魔晶升级分开。
- 存魂1888/1961仅有名称/本地化上下文，商店距离、冷却和丢落时序均未实测。

下一验证动作：保留6秒参数与商店例外，先补子技能身份，再核近/远商店转移、神杖冷却及存魂丢落；不解释成全部技能禁用。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `05927dbef062d90d3614` / `summons` | 基础熊灵可装备物品，离主人过远不能攻击、死亡反噬；6秒只限定转移神杖可用性且有商店例外，不是熊灵及全套技能失效6秒。 | `source_change_documented` |

### lone_druid_spirit_link（3行）

官方神杖在德鲁伊与熊灵间转移会失效6秒；API补充商店附近例外。另存魂前丢落圣剑/宝石的1888/1961数字身份仍未闭合，不把1961认作英雄80。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整对象/KV未变，Break明确禁用共享吸血，不是所有基础移速。
- 神杖改连友军、熊灵恐惧及自持神杖例外为升级情境，不能给基础行无条件继承。

下一验证动作：按连线双方、破坏与神杖持有/转移窗口核共享恢复，保留基础/神杖连线区分，不扩大禁用范围。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `ef78e74c04ed02de3882` / `break_sensitive` | 原附注明确Break disables the shared lifesteal，不扩大为基础移速和全部连线效果失效。 | `scope_context_retained` |
| `be8bdccf10fea0d5cdaa` / `haste` | 基础德鲁伊与熊灵双方移速保留；转移神杖6秒不直接证明此基础加成关闭。 | `scope_context_retained` |
| `5c1f9fb6b68349a5b491` / `lifesteal` | 德鲁伊与熊灵共享一定比例吸血，破坏禁用共享；与神杖改连友军和治疗交换分别保留，不推重复恢复事件。 | `scope_context_retained` |

### lotus_orb（1行）

官方全局条目改变被反射的矢量技能方向，使其与初始方向相反；只涉及反射情境，Dead Shot是既有行为例子，不是新增变更。

重读两期完整英文物品对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 只重施大多数指向法术，盾目标仍承受原法术；中立物品指向技能不触发。
- 反射不是格挡；是否反射和反射方向分别核。

下一验证动作：按护盾时段核三项矢量技能原法术及副本，保留例外与Rebound矛盾，不以反射概括免伤。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `2ab782b380d8165f7685` / `spell_reflect` | 旧行明确most targeted spells且仍受原伤害；方向修复不把Lotus变格挡，不认证所有指向技能都复制。 | `scope_context_retained` |

### marci_companion_run（6行）

官方全局条目改变被反射的矢量技能方向，使其与初始方向相反；只涉及反射情境，Dead Shot是既有行为例子，不是新增变更。 双期API notes_loc/1仍写Does not trigger spell reflect，与官方明确列Rebound形成来源矛盾；完整KV不提供执行结果。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 按U182保留官方优先，同时记录矛盾，不声称反射已实测。
- 基础友军起跳；魔晶才允许敌人且使玛西自身加速；多样施法不能携带Rooted或Leashed友军。
- 旧haste引文混合基础友军加速与魔晶自身加速，不能把升级部分纳入base。

下一验证动作：把Rebound列为证据缺口：核官方反射路径，再按基础/魔晶、多样施法、敌友及Lotus/Counterspell分别验证方向/落点。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `da1ebf1817e23c5760a4` / `aoe_damage` | 基础友军起跳后伤害终点敌人；魔晶改变目标和伤害，不是基础范围伤害前提，反射矛盾使落点更不能凭未变对象认证。 | `evidence_gap_retained` |
| `0347d085f462d605889f` / `displace_other` | U72限定alt-cast携带目标友军，Rooted/Leashed例外保留；反射修复不保证携带原施法者或反射目标。 | `evidence_gap_retained` |
| `566fcac3721f07d29c3f` / `haste` | 基础加速给起跳友军；魔晶才让玛西也加速且可对敌，旧quote并列两段不能越过base条件，同时保留反射矛盾。 | `evidence_gap_retained` |
| `7ff5e9f484bc39875ccd` / `self_mobility` | U40据完整正文确认玛西自身跃迁，初段可被躲避；方向及终点未测，不凭旧附注取消历史位移分类。 | `evidence_gap_retained` |
| `325ca9fd964842ea9da2` / `stun` | 眩晕作用于完成跳跃后的最终落地点敌人，反射方向可能改变命中集合，同数值不证明覆盖相同。 | `evidence_gap_retained` |
| `audit:marci_companion_run:terrain_walk:base` / `terrain_walk` | 描述跃向目标再到终点的技能路径，不是常驻自由穿地形；目标可躲避与反射矛盾均保留。 | `evidence_gap_retained` |

### morphling_adaptive_strike_agi（3行）

官方改动限定Morph的神杖额外施法及变成Ogre时的Multicast；英雄容器覆盖不证明自身基础技能参数改变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整对象/KV未变；敏捷伤害和力量控制尺度分开，力量比敏捷高50%取最大击退/眩晕。

下一验证动作：先澄清复制列表及Portal身份；自身Adaptive Strike按属性比例和敌方目标核，不用容器标签自动判变。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `2cea6ef0fb197e2b87e3` / `displace_other` | 敌方单位击退距离按力量，力量高于敏捷50%取最大；神杖复制例外不直接证明此数值变化。 | `scope_context_retained` |
| `866c69480f27bea0b36c` / `stun` | 眩晕按力量/敏捷比例且有最大条件，不省略比例或由他项复制改动推出固定眩晕。 | `scope_context_retained` |
| `5a99c722e8a044a58a2a` / `unit_target_spell` | 保留基础敌方单位目标，不把Morph其他技能CUSTOM或反射历史规则套给本技能。 | `scope_context_retained` |

### morphling_replicate（2行）

官方明确Morph变成Ogre时不再允许Multicast，神杖在列举技能上不再追加施法；父条目和7子条目须共同保留。完整对象/KV和整英雄JSON未变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 基础技能复制不等于复制大招、所有被动或免费升级；Morph自身需相应神杖/魔晶。
- Portal子技能ID仍未闭合，不以API865代替。
- 工程enemy_target只支持目标范围，U100格挡/反射经验非当前实测。

下一验证动作：分原生英雄、Morph复制、Morph持升级与变Ogre状态，补Portal身份及例外，不从target_scope顺便认证反射。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `audit:morphling_replicate:spell_steal:base` / `spell_steal` | 旧行仅获得基础技能，普通复制仍保留；禁用的是变Ogre时Multicast及列举技能的神杖追加，不是全部复制消失。 | `scope_context_retained` |
| `0dba6399710fa947dc5d` / `unit_target_spell` | 保留enemy_target与不可自选的文本；整英雄字节一致不能绕过复制例外、Portal身份及格挡/反射/免疫未知。 | `evidence_gap_retained` |

### morphling_waveform（4行）

官方改动限定Morph的神杖额外施法及变成Ogre时的Multicast；英雄容器覆盖不证明自身基础技能参数改变。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 波浪期间无敌、路径伤害、自位移分别保留，来源未变不认证边界及复制状态。

下一验证动作：分清自身Waveform和复制技能归属，再核路径、波浪窗口及命中，不扩成无条件无敌。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `ce2e7250da55f2d62d41` / `aoe_damage` | 只对波浪前进路径敌人伤害，不是全图或任意终点外范围；复制例外无直接本体变更声明。 | `scope_context_retained` |
| `977f8adced29326b12b6` / `invulnerable_untargetable` | 无敌仅during Waveform，不覆盖前后摇或Morph全部变形时间。 | `scope_context_retained` |
| `audit:morphling_waveform:self_mobility:base` / `self_mobility` | 基础化浪前进是自身移动，不等于复制位移额外施法；容器覆盖仅保留待核关系。 | `scope_context_retained` |
| `audit:morphling_waveform:terrain_walk:base` / `terrain_walk` | 只在波浪路径和技能状态内，不泛化常驻穿地形或所有复制技能可通行。 | `scope_context_retained` |

### ogre_magi_multicast（1行）

官方限制when morphed into Ogre Magi的Multicast；原生Ogre完整API/KV未变，不能写原生Multicast被取消。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- U44仅历史确认可破坏，未逐组件实测禁用范围，当前批准仍false。
- 指向技能/物品多重、力量影响及复制能力获取分层。

下一验证动作：分开原生Ogre和Morph-as-Ogre；破坏具体范围另留缺口，U44不当补丁审批。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `e8de4559d26cf3e85b66` / `break_sensitive` | 保留U44和针对指向技能/物品的condition_notes；官方只排除Morph变身，不证明原生各多重施法/力量概率组件的破坏行为。 | `scope_context_retained` |

### phantom_assassin_phantom_strike（3行）

双语special_values/0 bonus_attack_speed从80/120/160/200改75/100/125/150，完整KV同变；另属Morph神杖追加施法例外。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；完整原始差异保留，不以只选未变字段认证连续。

- AbilityCharges=2和敌友传送文字未变，不证明实战收益无影响。
- 工程整英雄每语言12数值叶变化：本体4项及Stifling Dagger正负展示两数组8项，不可只检本体。

下一验证动作：按充能、敌友目标和攻击敌方时攻速分开；复验全部工程依赖，Morph情境另核，实际目标/反射/免疫未通过。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `2966d3ead42e9058acea` / `charges` | KV仍有AbilityCharges=2，攻速降低不等于充能改变；2次充能也不证明Morph神杖追加允许。 | `source_change_documented` |
| `5342c583d7689ff5798f` / `self_mobility` | 友敌单位传送条件保留，攻击敌方才获攻速；数组变化和位移分类分开，落点/免疫/追击收益未验。 | `source_change_documented` |
| `c4c9a19f3fd010964b01` / `unit_target_spell` | 保留friendly_or_enemy_unit；整英雄依赖有本体和匕首变化，CUSTOM/零值及未变文字不认证所有单位、免疫与反射。 | `evidence_gap_retained` |

### rapier（1行）

英文物品对象/KV未变；存魂前丢落圣剑条目有1888/1961身份缺口，不能当新通用死亡或持有规则。

重读两期完整英文物品对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 可用所有权、技能增强开关与多把不叠加是前提。
- 存魂前丢落不等于全体持有者技能增强取消，拾取/转移事件未验。

下一验证动作：补存魂数字身份与丢落阶段，再按所有权、拾取可用状态和开关核25%技能增强。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `b3242358887d6a773fbf` / `spell_amp` | 保留可用且切到25%技能增强、多把不叠加；存魂前丢落影响可用性，但时点和状态继承尚未证明。 | `evidence_gap_retained` |

### smoke_of_deceit（2行）

官方新增Smoke作用时伤害中立生物使其尝试逃跑；完整物品对象/KV未变，attempt to flee不是已裁定fear或displace_other。

重读两期完整英文物品对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- U59仍是历史隐身分类，逃跑AI路径/持续/取消和破雾交互未证。
- 攻击及近敌英雄/塔破雾保留，不推每种伤害都不破雾或都立即破雾。

下一验证动作：分攻击/技能伤害、破雾前后和中立受控状态，保留新文字关系；无事件前不新增fear或野怪路径规则。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `433db0e0de6a675f18ee` / `haste` | 旧加速给范围内友方玩家控制单位且有持续，新中立逃跑不等于给野怪同一加速，更不能预测路径。 | `scope_context_retained` |
| `adbfdd2c755c69bf84d1` / `invisibility` | U59旧隐身归类及攻击/近敌英雄塔解除条件保留，新关系不证明伤害与破雾先后或所有伤害来源。 | `scope_context_retained` |

### snapfire_gobble_up（2行）

官方条目是Morph神杖额外施法例外，须继承父条目条件；不表示原英雄这项技能被删除、无法施放或取消普通效果。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 两行requires_scepter=true，unit_target的context=base也不能删神杖。
- U51明确可吞敌方小兵；旧quote/condition_notes不确定措辞保留为历史，不伪装新批准。
- 吞入及后续Spit Out位移分阶段。

下一验证动作：保留U51，核神杖、敌方小兵/友方英雄及吞入/吐出阶段；Morph神杖例外单列。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `audit:snapfire_gobble_up:displace_other:scepter` / `displace_other` | 需神杖，吞小兵或友方英雄后经Spit Out移动；不能省略吐出阶段或扩大为吞任意敌英雄。 | `scope_context_retained` |
| `251928b0c922f222fa95` / `unit_target_spell` | U51已澄清敌方小兵可吞；保留旧不确定quote，CUSTOM本身仍不足以证明所有单位目标，神杖前提始终true。 | `scope_context_retained` |

### spirit_breaker_charge_of_darkness（9行）

官方条目是Morph神杖额外施法例外，须继承父条目条件；不表示原英雄这项技能被删除、无法施放或取消普通效果。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 完整对象/KV未变，加速、穿地形/单位、Greater Bash各有阶段。
- 目标死亡重新找目标及共享目标视野不等于全图侦察。
- U58允许确定触发归bash，不要求概率，但不是本补丁运行审批。

下一验证动作：分原生冲刺/Morph追加，按加速、经过、终点及死亡重定向核边界，重击伤害控制需其关联来源与事件。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `audit:spirit_breaker_charge_of_darkness:aoe_damage:base` / `aoe_damage` | 经过敌方单位与目标受Greater Bash，是关联效果来源，不能只凭Charge值推最终伤害。 | `scope_context_retained` |
| `f84c099e556df0aee8dc` / `bash` | U58允许技能确定触发bash，经过/抵达条件保留，复制追加取消不删除原生bash。 | `scope_context_retained` |
| `6f69668e79f2304f998a` / `grant_vision` | 只获得并共享锁定目标视野，不是沿途全图有效视野；重选/遮挡未核。 | `scope_context_retained` |
| `e0d6acb10bbfe51b045a` / `haste` | 从最小额外移速经windup_time达到最大，不是按键即最大或常驻加速。 | `scope_context_retained` |
| `audit:spirit_breaker_charge_of_darkness:phased:base` / `phased` | 穿单位只在冲刺中，结束后碰撞与路径不能长期豁免。 | `scope_context_retained` |
| `0ea999f9519205bbbf82` / `self_mobility` | 向敌方目标冲刺，有加速及终止/重定向，不是无条件传送，也不复制追加次数。 | `scope_context_retained` |
| `f65b62e8e2f835eb3313` / `stun` | Greater Bash与stun_duration限定经过/抵达触发，实际时长、免疫和叠加未核。 | `scope_context_retained` |
| `audit:spirit_breaker_charge_of_darkness:terrain_walk:base` / `terrain_walk` | 冲刺中可穿树/悬崖/单位，不泛化结束后自由穿越或每条路径成功。 | `scope_context_retained` |
| `281194b7594f6745f9f3` / `unit_target_spell` | 基础敌方目标，死亡重选是后续状态，不证明任意单位、反射及免疫组合。 | `scope_context_retained` |

### spirit_breaker_planar_pocket（1行）

官方条目是Morph神杖额外施法例外，须继承父条目条件；不表示原英雄这项技能被删除、无法施放或取消普通效果。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- requires_shard=true不因context=base消失；可选敌友英雄但仅重定向裂魂人敌人施放的法术。
- 重定向不是反射/追加施法，距离过远断开保留。

下一验证动作：区分目标阵营、施法者阵营与承受者，再核魔晶和断链距离；不说原生Pocket不能重定向。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `704bf8f05db03f967670` / `unit_target_spell` | 魔晶解锁后可选敌友英雄，后续只把裂魂人敌方施放的法术转给自己，不能把重定向叫反射或复制。 | `scope_context_retained` |

### tusk_walrus_kick（5行）

官方全局条目改变被反射的矢量技能方向，使其与初始方向相反；只涉及反射情境，Dead Shot是既有行为例子，不是新增变更。

重读两期完整中英文技能对象与完整KV定义，核对文件/对象/定义SHA；主体逐字段相同。

- 5行都requires_scepter=true，4个context=base也保留神杖。
- 直接踢中目标的控制和落地区域英雄伤害分开。
- U102历史林肯/莲花与unit_target分类不替代7.42a方向实测。

下一验证动作：按神杖、正常/反射绘制方向、最近敌人选择、直接目标及落地区域核查；U102保持历史身份。 本轮未执行这些运行验证。

| review_id / mechanism | 本行条件与边界 | 审阅结果 |
| --- | --- | --- |
| `258a2a43e0b316a65b6b` / `aoe_damage` | 只针对落地区域search_radius内敌方英雄，需神杖；不扩大给所有小兵或沿飞行路径伤害。 | `scope_context_retained` |
| `audit:tusk_walrus_kick:displace_other:scepter` / `displace_other` | 踢最近敌方单位向绘制方向，需神杖；反射方向相反有官方文字，但实际选择目标和落点未验。 | `scope_context_retained` |
| `0a39308ad5b967818b19` / `slow` | 慢速限直接被踢中的敌人，不能因落点伤害就给附近所有目标减速。 | `scope_context_retained` |
| `6cfaa0a31e0f932d7d1b` / `stun` | 眩晕属直接踢中目标，需神杖；方向变动不证明时长、免疫及落地顺序连续。 | `scope_context_retained` |
| `2e7ff05056c51147635e` / `unit_target_spell` | 保留U102历史林肯/莲花归类，不从UNIT_TARGET/VECTOR字段推新的反射矩阵，神杖及指定方向保留。 | `scope_context_retained` |

## 7条工程行的承接范围

| 主体 / 行数 | 整文件依赖复核 | 保留限制 |
| --- | --- | --- |
| Enigma Malefice / 1 | 整英雄双语JSON每语言仅Eidolon天赋30→25；Malefice对象/KV未变；旧Claude文件只作历史政策 | 魔晶、敌方英雄、每次眩晕、Eidolon且不可分裂；原证据没有游戏执行 |
| Infest / 4 | 整英雄双语JSON字节相同；三链接行的claim-key/answers仅旧政策 | 3秒Open Wounds未知等级/强度/伤害来源，恢复同组去重；基础敌非英雄/神杖敌英雄；反射只保守scope |
| Morph / 1 | 整英雄双语JSON字节相同，官方复制/多重例外仍命中 | 仅enemy_target文字支撑；Portal身份及格挡、反射、免疫未知 |
| Phantom Strike / 1 | 整英雄每语言12数值叶变化：本体4项、Stifling Dagger两数组8项 | friendly_or_enemy_unit条件保留，不能凭CUSTOM或局部未变绕开完整依赖 |

后续按反射方向、Morph复制例外、德鲁伊物品/存魂、工程链接等主题合并验证，不把97行改成97个用户问题。现有来源能说明的变化已记录；数字身份、实际运行和旧引文冲突分别保留。本批不执行后续采集，也不更改旧准入或用户决定。
