# 7.42a机制补证：逐主体候选与最小对照

本页由固定补证包展示字段生成，覆盖49条优先缺口和前批48条遗留，共97条、41主体。前四批其余61条仍保留门禁。下列63个对照均未执行；来源补充与候选不等于运行认证或新用户裁定。完整逐行原文、条件、引用与附件见[阶段总结](../mechanics-followup.md)。

## 运行记录的共同要求

开始前核实实际ClientVersion、ServerVersion、Steam build ID及地图SHA，保留原始日志。只有与目标7.42a/6999证据一致的运行才作为目标版本补证；不同版本单独保存，不伪装为6999。记录英雄/技能等级、神杖/魔晶/天赋、施法者与目标直接身份、时间/tick、原始属性或事件以及对照。不得用实体编号或技能槽位猜原生数字ID。阴性结果需要确认施法、目标与日志覆盖成功；不把“未观察到”当作机制不存在。

## 问题索引

| 主体 | 行数 | 计划对照 |
|---|---:|---:|
| abaddon_withering_mist | 2 | 2 |
| huskar_burning_spear | 2 | 2 |
| kez_raptor_dance | 2 | 2 |
| phantom_assassin_stifling_dagger | 3 | 2 |
| riki_smoke_screen | 1 | 1 |
| shredder_reactive_armor | 4 | 3 |
| visage_silent_as_the_grave | 3 | 2 |
| furion_curse_of_the_forest | 1 | 2 |
| furion_spirit_of_the_forest | 1 | 2 |
| meepo_earthbind | 1 | 2 |
| shredder_timber_chain | 1 | 2 |
| visage_gravekeepers_cloak | 2 | 2 |
| abyssal_underlord_dark_portal | 7 | 3 |
| abyssal_underlord_raid_boss | 3 | 2 |
| enigma_malefice | 1 | 2 |
| gem | 2 | 2 |
| life_stealer_infest | 4 | 3 |
| marci_companion_run | 6 | 2 |
| morphling_replicate | 1 | 2 |
| phantom_assassin_phantom_strike | 1 | 2 |
| rapier | 1 | 1 |
| mars_arena_of_blood | 2 | 1 |
| monkey_king_boundless_strike | 1 | 1 |
| monkey_king_jingu_mastery | 2 | 1 |
| omniknight_purification | 2 | 1 |
| omniknight_hammer_of_purity | 6 | 1 |
| omniknight_degen_aura | 3 | 1 |
| omniknight_guardian_angel | 1 | 1 |
| omniknight_martyr | 2 | 1 |
| riki_tricks_of_the_trade | 4 | 1 |
| riki_blink_strike | 4 | 1 |
| riki_innate_backstab | 1 | 1 |
| gyrocopter_flak_cannon | 2 | 1 |
| shadow_shaman_shackles | 1 | 1 |
| snapfire_firesnap_cookie | 6 | 1 |
| sven_wrath_of_god | 1 | 1 |
| naga_siren_eelskin | 2 | 1 |
| primal_beast_colossal | 2 | 1 |
| skadi | 3 | 1 |
| troll_warlord_berserkers_rage | 1 | 1 |
| troll_warlord_battle_trance | 2 | 1 |

## abaddon_withering_mist

原行：`c2dd818ab9c8a64c54f8`, `023b1cfedc31aaaf3dcb`。

新增证据：

完整 KV 把 IsBreakable=1、Innate=1、MaxLevel=1 与 max_heal_reduction_pct/hero_levelup=+1.0 放在同一原生能力定义内；因此成长维度可明确记为英雄升级来源字段，不能再把它误写为技能的多级数组。
新旧 API 均只有最大值的基础数值（40→35），min=10、duration=5，且 min/max 都链接同一个 special_bonus_unique_abaddon_6 +10；没有 hero_levelup 字段。补丁说明明确保留每级+1，但没有给出起算偏移或 HP→减疗的插值公式。
v26 的 break 行 condition_notes 与 heal_reduction 行 quote 均使用固定 HP 阈值，当前两期完整双语描述改为满血最低、随低血量增强且物品伤害不施加。此冲突是历史内容与固定来源不一致，不能说成仅本次40→35造成。

候选修订：

候选将“血量低于某阈值才减疗”改为“非物品伤害命中敌人后施加5秒效果；描述称满血最低、血量越低减疗越强”。基础最大值35、hero_levelup +1、天赋+10分栏保存，不拼成未验证引擎公式；break_sensitive 仅以 IsBreakable=1 为字段证据。

仍缺证据：

尚缺英雄等级起算、减疗曲线、取样时点（伤害前/后HP）、物品与技能混合伤害归因，以及破坏对子效果与已有减疗的影响。原2行及全部阻断保留。

固定引用39项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

无天赋、无回复/技能放大装备；施法者英雄等级1/2/10/30分别固定
目标伤害后血量档100%附近、75%、50%、25%、5%，每次单一技能伤害来源
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

同档目标不受该伤害
同档只接受物品伤害；天赋未选/已选分组

必须记录：

伤害事件来源及时间
伤害前后HP/maxHP
减疗modifier施加/移除时间
同一回复来源的基准/实际恢复量
英雄等级与天赋ID

推论限制：

不能用端点拟合宣称线性
不能从文本零血最大值推实际存活目标可达值
不能从+1字段推level或level-1起算

### 对照2（未执行）

条件与步骤：

新施加减疗与已存在减疗分别观察；施法者破坏开/关
固定相同英雄等级、目标HP档、伤害来源
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

无破坏同伤害
先施加减疗后再破坏，与破坏期间首次攻击分开

必须记录：

破坏起止
减疗起止
新施加是否发生
已有减疗恢复量与时长

推论限制：

IsBreakable或一次不触发不能证明已有减疗被解除
不能推广至亚巴顿其他技能


## huskar_burning_spear

原行：`cc788fca5e2c9914a5eb`, `ceaa6206e064fedca3eb`。

新增证据：

新旧完整 KV 的 burn_damage_max_pct 与 max_health_cost 都位于普通 AbilityValues，未放在命石子块；新API相应 required_facet 为空。可补充“当前普通定义确实含0.6最大生命烧灼参数、2最大生命代价参数”的静态候选，不必依赖被U184排除的 facets_loc。
基础行为由 KV 明确列出 UNIT_TARGET|AUTOCAST|ATTACK、敌方HERO|BASIC、MAGICAL、ENEMIES_NO、SPELL_DISPELLABLE_NO；API原始数字不再单独承担行为解释。
API仍残留Incendiary肉山例外与旧命石说明，且scepter_loc有额外投矛而ability_has_scepter=false。完整基础KV没有该额外投矛参数。残留描述不能被选作当前升级或肉山实现的直接证明。

候选修订：

两行候选明确保留“以沸血之矛进行主动/自动攻击，对敌方单位附加持续伤害并付出生命代价”；将最大生命烧灼记为当前普通定义的参数观察，暂不把命石作为必要条件，也不以残留神杖文字加入基础行。

仍缺证据：

尚缺实际生命代价结算、最大生命烧灼在哪些目标上执行、肉山例外是否仍有效，以及手动/自动攻击和神杖文字的真实实现。U184继续排除命石正面证据。

固定引用42项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

无神杖/魔晶、无命石假设；技能1/4级；普通英雄和普通小兵分开
手动施放与自动施法分别运行；保持攻击力、魔抗和攻击次数一致
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

同状态关闭该攻击附加效果的普通攻击
目标maxHP改变但抗性不变，与施法者当前HP/maxHP独立变化

必须记录：

攻击命令/攻击事件/施法事件
目标burn层数与逐tick伤害
施法者前后当前HP/maxHP
手动/自动模式
目标类别与减益免疫状态

推论限制：

不能由一个目标支持所有HERO/BASIC
不能仅由0.6和2数值推出引擎公式
不能由普通攻击命中推神杖额外投矛

### 对照2（未执行）

条件与步骤：

同一固定客户端/地图，肉山和可控普通目标分别测试；禁止依赖旧命石
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

记录普通目标正向烧灼基线；两组均记录实际抗性和maxHP

必须记录：

肉山对象身份
基础攻击与DoT独立事件
伤害来源ID
burn层数/持续时间
目标抗性与maxHP

推论限制：

肉山总伤害不同不能单独证明百分比组件被关闭
不能把旧Incendiary文字视为已验证当前例外


## kez_raptor_dance

原行：`f3094bee1ae808d5f1cf`, `0d46ed5bd8d5d6d4b681`。

新增证据：

完整新旧 KV 均含 lifesteal_from_creeps=0；该显式开关未在API special_values中展示。它与两期英文notes_loc的“Slashes do not lifesteal from creeps”构成独立静态交叉来源。
illusion_lifesteal_pct=20 与 lifesteal_pct=100均有API/KV；幻象比例与creep开关是两个独立字段，不能继续把二者合写为同一减量条件。
当前desc_loc说固定伤害攻击并增强吸血，KV为物理伤害且AbilityChannelTime=0、CastPoint=1、invuln_period=.2。它不足以证明旧healing分类等同所有伤害回复，也不能把1秒不可控全称无敌。

候选修订：

两行候选引文换为完整当前desc_loc和notes_loc：成功完成施放后斩击带增强吸血；幻象单列20参数；creep不吸血。healing/lifesteal原标签暂不合并或删改，只修订候选来源与目标条件。

仍缺证据：

尚缺实际恢复事件归因、幻象/英雄/召唤物/普通creep边界、回复放大/禁疗/溢出影响，以及打断时是否产生斩击与回复。

固定引用41项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

施法者预留足够缺失HP且无回复放大/抑制、额外吸血或伤害proc
真实英雄、英雄幻象、兵线/中立creep、玩家召唤物分别独立测试；记录实际目标类
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

每组施法前自然回血基线
同一目标类型/护甲下不施法控制；不可把creep与所有非英雄合并

必须记录：

每次斩击目标与类型
伤害和回血的逐事件ID/数值/时间
施法者HP上限/前后HP
自然回血基线
幻象归属与类型

推论限制：

不能把满血时0回血当无吸血
不能从幻象20参数推绝对回血比例已实测
不能从creep开关扩大到建筑/守卫/所有召唤物

### 对照2（未执行）

条件与步骤：

完整施放与施放前/过程中被中断分组；技能等级和目标保持一致
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

无中断同一目标
同样伤害来源但没有斩击的背景回血控制

必须记录：

开始/完成/中断tick
斩击次数
伤害与恢复事件
不可控和无敌状态起止

推论限制：

1秒CastPoint与.2无敌不能互换
有回血不自动证明该事件为攻击吸血或法术吸血分类


## phantom_assassin_stifling_dagger

原行：`906e413b39050ff6384a`, `060b0ebfce87092d6fbf`, `e6b6b1a9658bc34c0ef8`。

新增证据：

两期普通数组均满足按位置计算100+attack_factor=attack_factor_tooltip；新数组分别为[-75,-60,-45,-30]与[25,40,55,70]。这只是来源数列之间可复算的关系，非引擎伤害公式。
同一 special_bonus_unique_phantom_assassin_5 在完整KV/API分别对attack_factor加20、对tooltip加15。新增核对的天赋对象标题使用bonus_attack_factor占位，special_values为空；KV的Bot/Build只是推荐在15级选择该天赋，不能证明实际可学习等级，但这些材料没有第三个独立数值裁决二者。
候选三行的视野/减速/敌方单位施放内容有各自当前note或KV符号依据，均不需要把天赋伤害冲突传播成这些机制已消失，也不能借此解除整体原scope阻断。

候选修订：

保留三行各自条件；把基础两数组与天赋两分支分开记录。天赋未选情况下仅保存数列关系，天赋选中情况下保留+20/+15冲突；不得择取tooltip或标题推实际伤害。视野不填写未给出的视距。

仍缺证据：

实际带/不带天赋伤害、固定攻击/附加攻击效果与护甲结算尚未运行；视野半径、持续与免疫目标的减速/伤害组件也无事件证明。

固定引用46项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

相同英雄等级与技能等级1/2/3/4逐格测试；伤害天赋未选/已选只使用实际可合法达成的组合，可学习等级先由游戏记录确认。
排除暴击及随机攻击效果，保持目标护甲和施法者攻击力稳定
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

相同状态普通攻击的原始伤害记录
同技能等级无天赋对照；不要套用任一伤害公式生成所谓实测值

必须记录：

实际攻击力范围
技能等级/天赋ID
匕首与普通攻击原始伤害事件
护甲/减伤状态
tooltip显示与实际结果分别保存

推论限制：

100+负数成立不证明引擎采用该表示
一次伤害不能择定+20或+15
天赋标题引用不等于数值权威

### 对照2（未执行）

条件与步骤：

两个观察方隔离；行进/命中阶段分别；目标减益免疫开/关
无其他视野源或减速源；目标处于可记录遮挡区
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

无匕首相同位置
非减益免疫目标同条件

必须记录：

弹道坐标/时间
每观察方visibility字段
目标移速基准/变化
slow modifier起止
各组件事件来源

推论限制：

viewer可见不自动等于有效视距认证
伤害命中不能证明减速穿透免疫
单一路径不推所有地形视野


## riki_smoke_screen

原行：`0dd492cfa75e6b123b4f`。

新增证据：

新旧完整KV同为miss_rate 55 60 65 70，双语API同值且无相关bonus；v26旧blind quote的40/50/60/70可精确定位为历史数值引文不一致。
本次官方note与完整KV变更对应冷却15/14/13/12→16/15/14/13，miss_rate并未随之改变。魔晶block_targeting和armor_reduction是另两字段，不能纳入基础致盲条件。
完整KV注明ENEMIES_NO，API描述为烟内敌人攻击落空；这些是静态施加范围材料，不足以证实所有必中、伪随机或免疫交互。

候选修订：

候选仅将blind quote数值改为当前固定来源的55/60/65/70，并保留敌人在烟幕中、基础无魔晶条件；注明这是历史引文修正候选，不是7.42a新增致盲幅度。

仍缺证据：

实际攻击未命中频率、离开烟幕后的应用/清除时间、必中与减益免疫交互仍需运行证据。

固定引用41项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

后续额度获批后预先固定各技能等级的尝试数；基础无魔晶，攻击者无其他致盲/必中
烟内/烟外、免疫开/关、必中开/关分组；记录而不预设随机模型
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

同一攻击者同一目标烟外攻击
烟幕等级1/2/3/4独立；进入和离开边界单独观察

必须记录：

每次attack attempt/result/miss原因
烟幕位置与剩余时间
技能等级
免疫/必中状态
目标回避状态
modifier起止

推论限制：

有限样本命中率不等于参数精确证明
不同原因miss不能都归烟幕
不能从普通攻击推广技能附带攻击


## shredder_reactive_armor

原行：`275e3ecde7d1c2f374f2`, `8ec49feb3a2cb5975858`, `8b64c6b15da1e5814a65`, `0c79f5452c90546153db`。

新增证据：

新API新增miss叠层note，官方note点名闪避、致盲、高坡；完整新旧KV没有miss条件字段，因此执行触发仍缺证。KV明确IsBreakable=1、stacks_per_hero_attack=4，并有可改变该倍数的天赋+1；需要把miss来源与攻击者类型拆开。
旧/新note同时说明破坏阻止新增层而不消除已有层收益；新miss规则不能跳过这一既有条件。每层回复、层数上限和持续时间分别有KV字段，不宜仅观察总HP推断是否叠层。
神杖主动的护盾/延迟爆炸参数全部位于special_bonus_scepter；主动满层与基础被攻击得层是不同触发。原4行不能共用一次miss观测作为各自收益证明。

候选修订：

基础回复/破坏行候选补充“闪避、致盲或高坡未命中攻击也被官方说明纳入得层触发”，同时保留破坏限制；神杖两行继续独立保存主动、满层、护盾及延迟爆炸条件，不自动宣称miss改变或不改变爆炸。

仍缺证据：

需逐miss原因×攻击者类型×破坏状态记录stack变化；神杖主动在破坏下、护盾增长与残余护盾爆炸结算也未验证。

固定引用56项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

无神杖与层数天赋；hero/creep攻击者分开
闪避、致盲、高坡分别造成可识别miss；命中正向对照
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

同攻击者命中
完全没有攻击的自然层数衰减

必须记录：

攻击者单位类型
attempt/result/miss原因
每事件前后stack数量及独立到期时间
生命回复/护甲
技能等级/天赋

推论限制：

有回复不证明新层
不能把所有miss来源统一
hero倍数4不证明幻象与召唤物也按4

### 对照2（未执行）

条件与步骤：

预先有层与零层分组；破坏前/中/后
同一种miss原因与攻击者固定
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

无破坏相同攻击序列
破坏期间无攻击的已有层衰减

必须记录：

break与stack时间线
新增层计数
已有层回复/护甲
层数自然过期

推论限制：

已有层仍回复不等于破坏失效
层数不增加不能推当前层被禁用

### 对照3（未执行）

条件与步骤：

神杖主动；附近敌方英雄0/1/2组；有/无破坏、基础层数分离
保持敌人位置和伤害输入，记录8秒前后事件
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

无神杖或未主动
同残余护盾下无额外攻击序列

必须记录：

主动事件
stack与barrier分别记录
盾吸收/增长/上限
残余护盾与爆炸伤害/目标
敌方英雄数量及距离

推论限制：

护甲减伤不能作护盾
miss得层不能直接证明爆炸收益
参数200+残盾文字不等于实际结算公式验证


## visage_silent_as_the_grave

原行：`8ecbb274dcd736a8f8e3`, `147833f273685fdc74c6`, `01446e96e90f96d8d089`。

新增证据：

完整KV同时给出Innate=1、MaxLevel=1与AbilityCooldown/hero_levelup；旧为45.75和-0.75，新为45.5和-0.5。成长明确附着英雄等级字段，API仅显示基础45.5，不能按技能等级数组或仅比较基础数值判断更快。
KV中的神杖duration/movespeed/bonus_duration/bonus_damage使用带+号增量，而invis使用=1；API values_scepter只给数值，不保留这些操作字符。补充原始操作符能避免将增量当替换总值。
基础描述只给维萨吉飞行和移速；神杖描述另给维萨吉及佣兽隐身至飞行状态丢失。攻击/施法终止飞行的条件与后续攻击加成时段必须分开。

候选修订：

候选把冷却来源拆为基础值与hero_levelup字段，禁止填入未证实的英雄等级总冷却；三行分别保留基础飞行/移速和仅神杖隐身，神杖值保存原+或=操作符而非直接当最终总量。

仍缺证据：

英雄等级起算、实际冷却与减CD交互、哪个主体的攻击/施法结束哪些状态，以及佣兽与英雄隐身同步尚需记录。

固定引用47项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

英雄等级1/2/10/30，技能保持唯一等级；无减CD、刷新或冷却加速来源
神杖开/关独立组
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

相邻英雄等级对照
同等级无其他施法和状态改变

必须记录：

英雄等级/技能等级
施法tick/冷却开始结束
HUD值与服务端剩余CD分开
神杖状态

推论限制：

不得由45.5和-.5自行生成实测总CD
单一等级不能判定成长起算
基础数值降低不等于所有等级CD缩短

### 对照2（未执行）

条件与步骤：

英雄和佣兽实体分别记录；有/无神杖
英雄攻击/施法、佣兽攻击、自然结束分别触发
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

保持不攻击不施法
无神杖基础飞行

必须记录：

各实体坐标/飞行状态/移速
各观察方visibility与invisibility状态
终止事件发起者
加伤buff独立起止

推论限制：

观察可见不自动证明隐身状态消失
一次飞越不能扩为全图地形通行
不能将飞行时段和后续加伤时段合并


## furion_curse_of_the_forest

原行：`6cdc27068b4e055d0dcb`。

新增证据：

当前完整KV明确PASSIVE、IsGrantedByShard=1，目标HERO|BASIC；所有参数为duration5、先知DPS24/slow10、树人DPS12/slow5，不含旧quote的range/radius或树木数量字段。
两期双语完整描述均为攻击触发，每个攻击者独立持续时间、同一攻击者刷新、不同攻击者可叠加。静态材料可支持具体修订候选，而不是继续把旧范围施加/树数/迷雾显形混入。
v26旧quote仍为范围内敌方英雄及树数版本；这是跨来源历史冲突，本次Furion官方note仅涉及另一个技能的10级天赋，不能据该note宣称本技能刚改版。

候选修订：

候选保留魔晶条件，改写触发为“先知或树人的攻击施加各自诅咒；同攻击者刷新，跨攻击者叠加”；去掉当前减速条目中未获支持的范围自动施加、按附近树数和迷雾显形叙述；不新增reveal标签。

仍缺证据：

真实触发点是攻击发出/命中/伤害何时、不同攻击者叠加数值方式、同类树人来源识别与驱散/免疫仍需事件验证。

固定引用35项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

魔晶开/关；先知、树人A、树人B逐个与组合攻击
错开攻击时间并在5秒窗口内仅重复其中一个攻击者
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

有魔晶但不攻击
只重复同一攻击者；无魔晶相同攻击

必须记录：

攻击者实体ID/owner
每个诅咒modifier源及起止
逐tick伤害
目标移速及刷新时间
驱散事件

推论限制：

同源刷新不等于额外叠层
同一owner不等于同一attacker
不能从两攻击者结果推出任意数量线性叠加

### 对照2（未执行）

条件与步骤：

固定攻击者与技能状态，目标旁无树/多树对照；hero与普通creep分开
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

未被攻击的邻近敌人
相同目标已受攻击但树数不同

必须记录：

攻击及诅咒目标列表
树/树人来源与位置
诅咒持续/移速
目标单位类型

推论限制：

一次未出现范围效果不能证明任何半径永不存在
不观察到显形不能给完整隐身规则裁定


## furion_spirit_of_the_forest

原行：`46ed94bac292f78e1c5a`。

新增证据：

补充完整KV的radius_base/value=300、hero_levelup=+10、affected_by_aoe_increase=1；API只展示300。既不能用固定300做所有英雄等级边界，也不能假定固定radius完全覆盖旧条件。
两期完整双语描述将树木与树人的参照点明确为攻击目标，notes指出树人也围绕自身攻击目标计算，树精卫士不提供加成。旧自身附近/树人无视距离条件可提出具体替换候选。
IsBreakable=1保留，但它仅是整个能力的静态标记；不提供攻击者是树人时破坏作用主体、已有伤害buff或英雄/召唤物组件的执行证据。

候选修订：

break行的condition_notes候选改为“基础被动围绕被攻击目标的树木/树人产生攻击加成；树人也拥有该能力；树精卫士排除”；半径300与英雄成长+10、AoE标记单列，仍不写总半径公式。

仍缺证据：

需目标中心与攻击者中心对照、范围随等级/AoE增长的边界、树人与英雄破坏各影响哪一组件、基础伤害定义与倍率执行。

固定引用37项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

保持攻击者/目标距离可控，树只靠攻击者或只靠目标两种镜像布局
英雄等级1/2/10/30；AoE增强有/无分组；天然树、发芽树、树人和树精卫士分别
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

没有树或树人的目标
相同树数但仅改变与目标距离

必须记录：

攻击者和目标坐标
每棵树/树人身份与距离
英雄等级/AoE物品
攻击基础伤害与实际事件
目标护甲

推论限制：

不能由300字段推所有等级半径
攻击伤害不同不单独证明数树中心
树精卫士外观不可当树人

### 对照2（未执行）

条件与步骤：

先知攻击和树人攻击分开；破坏仅施于先知/仅施于树人（若可合法施加）
同一目标、树布局与等级
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

无破坏对照
与有破坏者不同的另一攻击者同时存在

必须记录：

破坏的目标/来源/起止
每次攻击者身份
基础伤害/实际伤害
buff与树人数

推论限制：

英雄破坏效果不能推广到树人
不可施加某状态不能当能力免疫证明


## meepo_earthbind

原行：`c132dab816eba978aa98`。

新增证据：

完整KV只有POINT|AOE、ENEMIES_NO、duration2、radius220等，未发现显式隐身目标或真视控制字段。因而脚本优先级不能通过未出现的字段替任一语言背书。
英文notes_loc断言影响隐身单位并显形；中文同一索引区分束缚后隐身与已隐身。两个固定时期均存在这一冲突，旧condition_notes的保守范围有直接历史来源。
真击天赋字段true_strike只在天赋bonus下出现，不能把它解释为视觉显形的替代证据。

候选修订：

候选引文同时保留完整中英文冲突，条件先维持旧的“受束缚后进入隐身”范围；把“已隐身时是否可受影响”和“是否可被某观察方看见”拆成两个待验命题。

仍缺证据：

缺施放前已隐身/束缚后隐身的独立时间轴、modifier命中与观察方可见性、外部真视及迷雾影响。

固定引用36项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

目标施放前已隐身；无眼/粉/宝石/外部真视；目标点可独立固定
网施法方与第三方分别记录visibility
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

同位置未隐身目标
相同隐身目标但不施放网

必须记录：

隐身开始tick
网命中与root modifier
各观察方visibility
技能/目标单位ID
外部检测来源清单

推论限制：

可施放地面网不代表已命中隐身者
root或伤害事件不等于显形
一个观察方可见不能推所有方

### 对照2（未执行）

条件与步骤：

先命中未隐身目标，再在root持续内施加可用隐身状态
保持无其他检测，记录实际是否成功进入隐身
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

root结束后相同隐身操作
无root相同隐身来源

必须记录：

root与invisibility起止
隐身施加成功/失败
每观察方可见性
驱散/免疫状态

推论限制：

隐身施加失败不能算显形成功
两秒参数不等于实际有效显形时长


## shredder_timber_chain

原行：`audit:shredder_timber_chain:terrain_walk:base`。

新增证据：

完整KV明确POINT|ROOT_DISABLES，API完整描述只说嵌入第一棵碰到的树并牵引过去。可补出“有锚点、沿轨迹、受缠绕禁用”的操作约束，仍没有自由地形通行字段。
KV把chain_radius=90、伤害radius=225、cast range与speed列为独立参数；不能把225当树捕获宽度，也不能从点目标/位移归类推自由移动。
天赋对cast range与speed均为+75%，原字面符号保留；未采用残留碎木命石描述。

候选修订：

terrain_walk行只提出限定语候选：该来源支持命中首棵树后的牵引位移，不能单凭引文认证自由地形行走；继续保留既有派生行和原缺证门禁，等待各类地形路径验证。

仍缺证据：

缺路径碰撞、高低地/不可走格/树墙的可穿越类别、锚树被砍/移动中控制中断和树身份映射。无证据支持全局导航替换。

固定引用33项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

固定7.42a地图，在平地、坡/高地、不可走区域分开选短路径
每条路径记录首棵交会树与更远树；无碎木命石假设
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

相同路径无可命中树
同距离可行走平地；与纯步行命令分开

必须记录：

施法点/链轨迹/英雄逐tickXYZ
锚树原生ID或明确实体信息
map/source版本
碰撞/中断事件
前后grid位置

推论限制：

一次牵引跨越不能推广自由terrain_walk
不得按最近坐标或数组下标认树ID
不认证6993跨build树表

### 对照2（未执行）

条件与步骤：

施放前已缠绕与牵引中才缠绕分开；锚树保留/在链到达前移除分开
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

无缠绕且锚树存在
施法失败与成功后中断分别观察

必须记录：

命令接受/施法开始
root起止
树存活/移除时点
链命中与英雄位移起止

推论限制：

ROOT_DISABLES不能直接推牵引中根状态行为
无位移不能单独判断地形阻塞


## visage_gravekeepers_cloak

原行：`05921c9c09b217617525`, `3aad7e260bbcd819d402`。

新增证据：

两期完整双语shard_loc确为0.8/1.0/1.2秒、375范围、60/100/140伤害和6秒无敌；v26“2秒”与“for 0.”是截断引文，现可给出完整候选替换。
补读同一英雄KV的visage_stone_form_self_cast及visage_summon_familiars_stone_form：二者均MaxLevel3且DependentOnAbility=visage_summon_familiars，并保留同组三档眩晕/伤害及stone_duration6；相比之下Cloak为MaxLevel4且仅列魔晶恢复/CD/耗魔。可确定不能按斗篷4级数组下标直接套用3档。
这些相邻定义的存在和自施放命名不等于已证明魔晶英雄主动实际调用哪个执行路径。API文字支持无敌，但没有明确“不可被选中”的独立声明。

候选修订：

候选把两行旧截断quote替换为完整shard_loc；保留requires_shard=true和英雄主动语境。眩晕3档与佣兽技能依赖只做来源关联，尚不写斗篷等级→时长映射；无敌与不可选中分开保留证据缺口。

仍缺证据：

魔晶英雄主动与佣兽/自施放命令的实体身份、等级取值规则、实际眩晕/6秒无敌、可选中性及恢复发生时点仍需运行记录。

固定引用45项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

区分英雄持魔晶主动、英雄self_cast命令和佣兽Stone Form；记录真实施法实体和技能ID
斗篷等级1..4与Summon Familiars等级0/1/2/3（仅合法可达到组合）分别
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

未持魔晶英雄
同场佣兽落地与英雄主动分开；固定目标状态抗性/距离

必须记录：

施法实体ID/owner与abilityID
英雄/斗篷/召唤佣兽技能等级
目标眩晕起止与伤害
目标距离/状态抗性
执行路径可见字段

推论限制：

相邻KV同值不证明调用同执行路径
不能把0.8/1/1.2按斗篷四级截断或重复映射
无魔晶施法失败不能证明佣兽技能不存在

### 对照2（未执行）

条件与步骤：

英雄魔晶石像期间与结束前后，分别尝试单位目标选择/施放、攻击和区域伤害
记录双方视角与实际状态，不以光标显示作唯一证据
需要实际可用、身份可核验的精确7.42a游戏环境，并在有效的既有用户授权范围内执行；本用例尚未执行。

对照：

同一目标石像前后
同一伤害源打可正常承伤目标

必须记录：

无敌状态起止
命令目标解析/拒绝原因
被选中/被锁定与实际伤害
回血发生时间
实体可见性

推论限制：

零伤害不证明不可被选中
不可见不等于不可选中
6秒文字不代表所有延迟/无敌判定均已实测


## abyssal_underlord_dark_portal

原行：`audit:abyssal_underlord_dark_portal:aoe_damage:scepter`, `audit:abyssal_underlord_dark_portal:displace_other:base`, `7.42:c056`, `audit:abyssal_underlord_dark_portal:ground_zone:scepter`, `audit:abyssal_underlord_dark_portal:root:scepter`, `c989d06692066a02ad9f`, `7.42:c055`。

新增证据：

两期中英API scepter_loc均为远端传送门召唤怨念深渊；7.42a游戏英文localization也写furthermost，第三条静态来源可支撑修正“两端”旧引文。
API本体直接绑定id865/name=abyssal_underlord_dark_portal；完整KV另有hidden、UNIT_TARGET、CHANNELLED的abyssal_underlord_portal_warp定义，不能把两者合并。
官方Morph父条目明确神杖额外施法例外，子条目只写Fiend’s Gate Portal；现有127英雄API无该子技能直接数字对象，selected game-files也未给该定义ID。
shot_vision=100/1.5秒、shot_slow_duration=2.5与shot_movement_speed_pct=40的神杖参数存在，但参数不能证明实际发射、命中或视野效果已发生。

候选修订：

三条aoe_damage/ground_zone/root的候选引文改为“持神杖时在远端传送门召唤怨念深渊”；保留原两端引文在历史包，不自动改机制归类或批准。
把scope说明写为Morph神杖Portal交互身份待补；其他Underlord技能仅保守容器命中，不宣称Gate本体或所有技能都变。

仍缺证据：

Portal子技能数字ID及官方子条目与该定义的直接映射仍缺；API865不能替代。
哪端实际生成Pit、视野/减速触发及传送中断仍无运行证据；U51历史不记Gate为channeled不可由隐藏子技能字段推翻。

固定引用14项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

未来可执行环境须有7.42a/6999完整版本证据；原生Underlord与Morph分别在场；先无神杖再有神杖。
创建一对相距至少1500的门，列出施法者及门实体上每个技能的内部name与由受支持原生/序列化接口直接读取的数值ID。
对门进行一次传送交互，再以Morph复制相关能力执行同一操作；保存关联实体与调用链。
先验证所用ID读取接口的字段含义；若只能读实体编号或技能槽位，记录缺项并停止数字绑定。

对照：

普通Fiend’s Gate本体API已绑定865；Portal子技能ID保持未知。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
owner_entity_handle
owner_classname
ability_internal_name
raw_numeric_id_field_name
raw_numeric_id_value
source_interface
order_target
cast_parent_id
portal_entity_handles

推论限制：

名称与数字必须来自同一直接对象；不可用数组序号、技能栏槽位、实体编号、图标或865近似替代。
即使取得Portal数字ID，也只解决身份，不认证Morph追加施法、整套Underlord技能或所有版本兼容。

### 对照2（未执行）

条件与步骤：

Underlord固定等级，无相关天赋；两门固定位置，分别放置敌方英雄及普通小兵。
分别在近端/远端边缘及中心进入范围，记录Pit实体/修饰器、伤害与root事件。
同一敌人离开再进入，保留触发间隔；不要只凭视觉特效计数。

对照：

同样布置无神杖；有神杖为实验组。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
portal_side
portal_position
pit_entity_handle
damage_source
damage_event_id
modifier_name
root_start_end
reentry_interval

推论限制：

仅测试阵营/等级/物品状态；不扩为所有目标或Gate基本版也有Pit。

### 对照3（未执行）

条件与步骤：

敌方英雄在门周边受控位置；具有可复核战争迷雾/隐身状态；无额外视野来源。
分别观察有神杖门是否产生射击或修饰器，记录命中与慢速。
将真实可见状态与几何半径区分，记录源实体和有效时段。

对照：

无神杖及范围外目标；同tick记录已知视野源。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
shot_event
vision_source
vision_observed
invisibility_state
slow_modifier
movement_speed_before_after
modifier_duration
target_distance

推论限制：

静态100/1.5/40/2.5不是观测结果；单次可见不认证全图视距或隐身揭示。


## abyssal_underlord_raid_boss

原行：`ec3e03a5a294a8a824da`, `c5c60221b29ab7606e25`, `d459cb44e9075b5ec96d`。

新增证据：

两期完整API描述及游戏本地化均为按友方最大生命值给物理伤害屏障，另给移速；不存在本批证据支持把它称为泛化的承伤降低。
KV明确IsBreakable=1，但未定义破坏分别禁用新护盾、已有护盾、移速或传送触发的时序。
新补充：KV barrier_max_health_pct有hero_levelup +0.25，bonus_ms有hero_levelup +0.5；API只显示8.5/9.5及天赋+5，不能把基值当全等级常数或自行按等级偏移求最终值。

候选修订：

damage_block旧quote及haste共用quote候选改成“友方英雄传送后临时获得基于其最大生命值的物理伤害屏障和移速；经Fiend’s Gate为源文字中的倍率情境”。
break_sensitive的condition_notes同步提出文字候选勘正，但不改变IsBreakable历史basis、不认证具体破坏范围；增补KV成长来源缺口。

仍缺证据：

伤害结算先后、护盾刷新/叠加、天赋与成长偏移未观测；不能从Physical Damage Barrier文字给出最终吸收公式。
Portal身份仍影响复制路径，不能把Gate倍率推广到所有传送；Break对已有/新生状态的影响未知。

固定引用8项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

Underlord与受益友军固定无天赋；友军最大生命值分别1000/2000；Underlord至少两个明确等级。
记录传送前后护盾与移速，分别施加可明确归属的物理、魔法、纯粹伤害。
对每个受益者单独记录最大生命值、实际吸收和生命损失，结束后重置状态。

对照：

同一友军不传送；普通TP传送与Fiend’s Gate传送分别做对照。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
teleport_source
beneficiary_max_hp
barrier_before_after
raw_damage_type
raw_damage
health_loss
move_speed
talent_state
buff_start_end

推论限制：

必须隔离护甲/魔抗/其他护盾；不能由一次伤害反推所有吸收顺序或把API8.5/9.5当所有等级最终值。

### 对照2（未执行）

条件与步骤：

同上，选择固定一类传送，无其他伤害减免。
按三个时序记录是否生成护盾、已有护盾是否消失、移速是否改变。

对照：

无破坏、传送前施加破坏、护盾生成后施加破坏。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
break_source
break_start_end
barrier_creation_time
barrier_remaining
move_speed_before_after

推论限制：

IsBreakable不预设三个组件都关闭；只对观测到的阶段作候选限定。


## enigma_malefice

原行：`audit:enigma_malefice:summons:shard`。

新增证据：

API英文shard_loc直接限定enemy Hero targets、each Malefice stun且Eidolons will not multiply；中文及本地化同范围，KV eidolon_spawns_per_tick基础0/魔晶+1。
整英雄双语JSON每语言仅Demonic Summoning的eidolon_bonus_damage天赋30→25；Malefice完整对象与KV未变。故可将整文件漂移具体定位为相关召唤物伤害天赋，不将其当未知文件缺失。
独立Demonic Summoning给split_attack_count=6；可作为后续普通Eidolon阳性对照，不可据此称Malefice召唤物运行已验。

候选修订：

候选工程说明保留“持魔晶，对敌方英雄每次眩晕生成不可再分裂的Eidolon”，并将dependency_changed解释细化为已定位天赋值差异；不删除原blocker。
历史proof的condition_narrowing_proposed仍是文字/字段工程证据，不改成当前用户审批或实际游戏执行。

仍缺证据：

Malefice生成的Eidolon等级、伤害继承、天赋作用及不可分裂实际结果仍未知。
英雄/普通小兵目标区分与真实眩晕次数需事件记录；仅KV+1不能推出对所有目标都召唤。

固定引用10项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

固定Malefice等级，无眩晕次数/伤害天赋；敌方英雄与普通小兵分别为目标。
单次施放，逐tick记录眩晕事件及新生成Eidolon，按父施法ID归因。

对照：

无魔晶同目标；有魔晶为实验组。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
target_unit_type
stun_event_id
spawn_event_id
spawned_entity_handle
spawn_owner
spawn_ability_parent
spawn_count

推论限制：

小兵没有召唤一次不证明所有非英雄类都排除；同一实体不能重复计作多次生成。

### 对照2（未执行）

条件与步骤：

分别保留一只普通Demonic Summoning Eidolon和一只Malefice魔晶Eidolon；相同技能等级，目标不会死亡。
逐次记录至少6次成功命中及之后1次，区分攻击尝试与成功攻击。
记录新实体出生、原实体继承及攻击伤害面板/事件；变更天赋后重建召唤物。

对照：

普通Eidolon作6次成功攻击分裂阳性对照；天赋未选/选择+25分组。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
spawn_origin
successful_attack_count
child_spawn_event
eidolon_base_damage
damage_event
talent_value

推论限制：

split_attack_count=6来自普通召唤能力；不得自动套用为Malefice代码，不能以面板值代替最终伤害。


## gem

原行：`f712a652f2d473a3bac4`, `001413a7a6c8514451d5`。

新增证据：

固定本地化Summon Lone Druid明确德鲁伊倒下时丢Divine Rapier/Gem，且熊灵神杖冷却期间不保命；与官方存魂前丢物语义相符，可收窄到熊灵神杖存魂上下文。
该KV定义是NO_TARGET、IsGrantedByScepter=1，并提供summon_lockout=0.5、attack_leash_range_tooltip=1300；这些是提示字段，不是1961/1888数字映射。
宝石API直接绑定item_gem/id30，主动300/4秒、被动900配合友方视野及信使禁用分别有原文。

候选修订：

候选措辞为“宝石在德鲁伊进入熊灵存魂情境前掉落的官方说明，与本地化和神杖子技能上下文一致；数字身份仍待直证”。
显形/真视旧行不新增范围或地面永久主动效果；仅新增持有者/掉落阶段待验证条件。

仍缺证据：

官方hero_id1961与ability_id1888仍未直接对应内部名；不能改成hero80或item30。
物品离身与视野源失效的准确时刻、地面与拾取后的效果未知。

固定引用11项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

未来固定7.42a/6999；熊灵存活且与德鲁伊在源码提示1300以内，熊灵持可用神杖，远离商店；分别持宝石/圣剑。
直接记录熊灵实体类别、技能内部名和受支持接口的数字ID，不使用HeroID_t/实体编号代替官方hero_id1961。
记录德鲁伊生命归零、存魂状态建立、物品从库存移除、地面物品生成、重召的tick顺序。
单列神杖近商店转移例外；若未取得官方1961/1888与内部名的直接共同来源，保留数字缺口。

对照：

熊灵无神杖；神杖刚转移冷却中；同样生命归零条件。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
bear_classname
bear_unit_numeric_id_namespace
storage_ability_name
storage_ability_numeric_id
item_internal_name
item_entity_handle
inventory_owner
drop_event_tick
storage_begin_tick
druid_death_event
scepter_cooldown
distance_to_shop

推论限制：

官方patchnote数字可能属于其数据命名空间，不得用运行时实体编号或英雄80强配。
语义匹配只支持上下文；单次落地不认证所有所有权/拾取/视野规则。

### 对照2（未执行）

条件与步骤：

原宝石持有者、友方有/无普通视野各设置隐身目标和眼；主动冷却可用。
分别记录主动范围内实际显形及被动友方视野要求；掉落前后使用相同目标记录。

对照：

持有、存魂掉落到地面、另一英雄拾取及信使持有分开；同一位置且无其他真视。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
item_owner
item_ground_position
active_cast_tick
target_visible_to_team
ordinary_vision_sources
true_sight_sources
courier_state

推论限制：

仅检实际可见性，不用半径几何代替视野；掉落事件不自动证明地面仍提供同等效果。


## life_stealer_infest

原行：`7.42:life_stealer_infest:healing:shard`, `7.42:life_stealer_infest:lifesteal:shard`, `7.42:life_stealer_infest:slow:shard`, `8804d4b34b90572aa12b`。

新增证据：

两期整英雄英文与中文文件各自字节相同；当前文本直接支持魔晶爆炸给伤害范围敌人3秒Open Wounds，普通敌方/中立小兵可寄生，敌方英雄需神杖。
KV dot_duration基础0/魔晶+3；Open Wounds自身duration字段为7，slow_steps有8个值且附注说每秒一阶。新增勘误：第7批及followups将8个阶段写成“8秒曲线”不准确，不能由数组长度推出时长。
Open Wounds说明恢复给予造成伤害的友军；Infest healing/lifesteal原工程去重组相同，应保持同一恢复事件。
全局反射标签来自工程机制依赖的保守传播；官方反射条目未点名Infest，U100只能保留为历史经验，不是新补丁测试。

候选修订：

只在新补证记录更正“独立Open Wounds的8秒曲线”为“独立Open Wounds duration=7，减速8阶段；实际阶段边界未验”，旧包保留。
保留3秒链接的等级/强度/伤害来源未知，不从独立7秒或8阶段移植参数；保留基础敌非英雄/神杖敌英雄目标条件及共同恢复去重组。
可把依赖说明改成完整源字节连续、scope为保守传播的候选解释，不删除engineering blocker。

仍缺证据：

3秒链接实际取Open Wounds哪级/何种恢复率及减速阶段，是否与血液DOT事件区分，仍需运行证据。
格挡/反射、减益免疫及每类目标可选性不能只用CUSTOM/SpellImmunity字段裁定。

固定引用15项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

固定Infest等级；Open Wounds分别未学习、1级、4级；魔晶有/无；无恢复增幅与治疗天赋。
以爆炸覆盖单一敌方英雄，按0/1/2/3秒附近记录modifier剩余时间与移动速度。
在指定时刻由一名友军造成可归属物理伤害，另轮改为魔法伤害；记录其生命恢复及事件ID。
将宿主爆炸、血液DOT、Open Wounds恢复分别归因，healing/lifesteal不得重复汇总同事件。

对照：

同样爆炸不持魔晶；独立施放Open Wounds作文本能力对照，不作为3秒链接预设。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
open_wounds_level
modifier_name
modifier_start_end
modifier_remaining
slow_sample_tick
move_speed
damage_source
damage_type
damage_event_id
healing_event_id
healing_beneficiary
health_before_after
deduplication_group

推论限制：

不根据8个数组元素认定8秒，也不按独立技能等级直接假设链接等级；采样不足保留未知。

### 对照2（未执行）

条件与步骤：

固定技能等级，无神杖/有神杖；敌方普通小兵、中立、远古、敌方英雄逐类选择。
记录是否允许下达施法、是否实际进入宿主及失败原因；神杖状态单独改变。

对照：

同类友方英雄/小兵作为目标差异对照；每次清空先前Infest状态。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
target_team
target_classname
target_ancient_flag
order_accepted
cast_success
host_entity
failure_reason

推论限制：

指令接受不等于寄生成功；个别单位结果不推广为全部单位。

### 对照3（未执行）

条件与步骤：

只选择前一目标用例已证明可施放的敌方目标；神杖条件固定。
每轮记录格挡消耗、是否产生反射施法/新宿主、原施法是否生效。

对照：

无防护、仅林肯、仅莲花、仅减益免疫各自单变量。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
defense_state
spell_block_consumed
reflected_cast_event
new_cast_owner
host_entity
immunity_state

推论限制：

U100不是本轮预设通过；不能从没有视觉副本就断定不会反射。


## marci_companion_run

原行：`da1ebf1817e23c5760a4`, `0347d085f462d605889f`, `566fcac3721f07d29c3f`, `7ff5e9f484bc39875ccd`, `325ca9fd964842ea9da2`, `audit:marci_companion_run:terrain_walk:base`。

新增证据：

不触发反射的句子不仅在API中英notes_loc/1，也在固定游戏英文localization Note1；因此不能将矛盾只解释为API缓存过期。
官方全局明确Rebound属于被反射后反向的矢量技能；U182支持官方优先，但其具体反射触发条件/路径未写明。
KV为UNIT_TARGET|VECTOR_TARGETING、基础FRIENDLY，并有ShardUpgrade；正文魔晶才允许敌方目标及玛西自身加速。基础友军施法不能直接作为对敌反射有效性的测试。
多样施法正文已包含携友军，Rooted/Leashed例外也在非命石附注；无需借旧facet文字建立基础正向证据。

候选修订：

把“API与官方矛盾”修订候选细化为“API和游戏本地化的旧无反射句均与官方修复冲突”；记录官方优先，不声明已复验成功。
旧haste候选说明拆分：基础加速给起跳友军，魔晶才使玛西也加速；不改旧base条件或自动新增升级事实。

仍缺证据：

是魔晶对敌反射、普通友军路径、特殊复制还是其他分支，现有资料未说明；不能通过技能flag猜。
反射后原始/副本落点、携带对象、眩晕与移速对象的真实对应未验。

固定引用9项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

固定玛西等级和技能等级、固定起点/目标/选择方向；先持魔晶以允许对敌施法。
先确认每次目标是否合法并区分施法失败与反射缺失。
记录原向量与真正产生副本的向量，分别记录施法归属及跳跃落点；若没有副本，不伪造方向。

对照：

同一敌方目标无防护、仅莲花、仅Counterspell；另留无魔晶对友军成功施法基线。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
shard_owned
cast_mode
target_team
defense_state
order_accepted
original_direction
reflected_cast_event
reflected_owner
reflected_direction
jump_landing_position
impact_targets

推论限制：

官方句子说明方向规则不等于每种条件都反射；仅在副本存在时比较方向，不能用数组或最近实体猜归属。

### 对照2（未执行）

条件与步骤：

基础友军目标，普通施法/多样施法分别执行；友军无状态、Rooted、Leashed分组。
记录玛西和友军各自位置、携带是否成功及加速modifier来源。
最后落点伤害/眩晕对象单独记录，不与起跳加速目标合并。

对照：

同位置同对象普通施法；持魔晶后单独核玛西自身加速。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
ally_rooted
ally_leashed
caster_position
ally_position
carried
speed_buff_owner
speed_buff_source
damage_targets
stun_targets

推论限制：

不因旧quote混合两段把基础玛西自身加速当已确认；不使用废弃facet赋予效果。


## morphling_replicate

原行：`0dba6399710fa947dc5d`。

新增证据：

完整英雄双语源字节未变；API目标敌方、不可自选、只有自身持相应物品才复制升级技能均明确。
官方追加施法排除属于Morph持神杖时的复制过程，另明确Morph变Ogre不能Multicast；不表示原生Ogre或原生被列举技能失效。
Portal子技能只有名字上下文，直接数字绑定未补；工程enemy_target支撑不能替代其身份。

候选修订：

候选工程说明分成“敌方目标文本支撑保持”“复制额外施法例外已按官方记录”“Portal身份/反射等未知”三部分，不以整文件相同解除门禁。
保留历史U100只作为旧格挡/反射经验；目标分类不推副本行为。

仍缺证据：

每项被列举复制技能如何被阻止追加、有效目标选择和副本衰减尚未观测。
Morph本身格挡/反射及PortalID仍缺运行/直接身份资料。

固定引用6项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

目标敌方英雄持/不持神杖或魔晶，Morph自身相应物品持/不持分开。
记录Morph是否成功、复制技能内部名和升级可用状态，不从对方持物品推自身获得升级。

对照：

Morph对自己下单为拒绝基线；敌方英雄普通形态为成功基线。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
source_hero
source_inventory
morph_inventory
copied_ability_names
copied_upgrade_state
cast_success

推论限制：

仅证明这组目标与升级情境，不认证所有目标或每个复制技能可用。

### 对照2（未执行）

条件与步骤：

Morph持神杖，逐项复制官方七项能力；先取得Portal直接身份再测试该项。
记录普通施法及每个额外副本是否出现、施法归属、目标与次数。
另单列Morph-as-Ogre与原生Ogre的Multicast，不把两者合并。

对照：

同Morph无神杖；每个能力的原生英雄作为对照。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
morphed_hero
copied_ability_id_name_pair
base_cast_event
echo_cast_events
echo_count
multicast_events
target_selection

推论限制：

七项例外不能扩为全部复制禁用；Portal未绑定时该项标缺证不猜ID；不把同名事件重复计数。


## phantom_assassin_phantom_strike

原行：`c4c9a19f3fd010964b01`。

新增证据：

明确文字勘误：双期API special_values/0/name和KV键都是bonus_attack_speed；第7批r2仅subject.finding更正，行assessment与followups仍有attack_speed_bonus错误。
正确数值仍为80/120/160/200→75/100/125/150，字段名更正不改变数值或准入。
完整英雄依赖每语言12数值叶变化：Phantom Strike四项和Stifling Dagger正负展示两组八项；不是12个独立新机制。
目标文本friendly or enemy与CUSTOM字段一起保留；KV SpellImmunity ENEMIES_YES是来源标记，不等于所有单位类型实际可选。

候选修订：

新说明统一写bonus_attack_speed，并引用API name和完整KV；原r2包及followups保持原字节，用本阶段勘误记录承接。
工程依赖差异可逐项定位，但target_scope=friendly_or_enemy_unit和未证交互仍保留，不因参数勘误关闭工程阻断。

仍缺证据：

目标白名单、减益免疫/反射以及传送成功边界未执行；CUSTOM不能独自证明全部类型。
攻速天赋+60、持续时间及实际攻击事件的总效果未认证；Morph追加施法例外另受官方范围限制。

固定引用10项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

固定技能等级，无天赋；友方英雄、敌方英雄、普通小兵各单目标；只改变目标免疫状态。
记录下单是否合法、技能是否消耗充能、位移是否完成及攻速buff对象。

对照：

无免疫状态；不装备反射/格挡，先避免同时变化。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
target_team
target_classname
debuff_immunity_state
order_accepted
charges_before_after
teleport_end
attack_speed_modifier

推论限制：

字段ENEMIES_YES不能替代结果；失败需分目标非法、缠绕限制、距离和免疫，不泛化所有单位。

### 对照2（未执行）

条件与步骤：

逐技能等级1至4，无攻速天赋，固定基础攻击速度及目标，使用正确键bonus_attack_speed。
分别记录基础攻速、buff数值和实际攻击间隔，变化天赋后须独立一组。

对照：

友方目标用于“传送成功但非攻击敌人增益”对照；敌方目标为实验组。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
special_value_name
special_value_raw
base_attack_speed
attack_speed_modifier
attack_interval
buff_duration

推论限制：

参数75/100/125/150不是最终攻击间隔；不得把正确拼写本身算运行验证。


## rapier

原行：`b3242358887d6a773fbf`。

新增证据：

官方和固定游戏本地化一致描述德鲁伊存魂前丢Divine Rapier；子技能KV为熊灵神杖授予，语义上下文已收窄但1888/1961未绑定。
圣剑API直接id133/name=item_rapier；25%技能增强开关、重复圣剑不叠加、所有权及信使不可拾取均为独立条件。

候选修订：

候选说明保留“可用且技能增强模式”前提，并补存魂掉落可能中断持有的上下文，不把所有权限制删掉。
数字身份未知与物品本身身份已知分开；不能用item133或德鲁伊80补全1888/1961。

仍缺证据：

存魂掉落与增强失效的精确顺序、返还/敌方拾取后可用性，以及继承状态仍无事件。
只据文本不能把丢落前25%技能增强沿用到地面或每个新持有者。

固定引用11项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

先满足bear-direct-identity-and-storage同一版本/存魂条件；原持有者用技能增强模式，只有一把圣剑。
记录inventory→地面→拾取的实体与所有权状态，记录技能增强modifier或同条件技能伤害。
保持目标抗性、伤害源和原生技能等级固定；别把最终伤害差全归圣剑。

对照：

无存魂普通死亡；存魂前后；原主、其友军、敌军拾取分别独立。

必须记录：

client_version
server_version
steam_build_id
map_sha256
hero_level
ability_name
ability_numeric_id_if_directly_observed
ability_level
scepter_shard_talents
game_time
tick
actor_entity_handle
target_entity_handle
item_entity_handle
original_owner
current_holder
usable_state
toggle_mode
drop_tick
storage_tick
spell_amp_modifier
raw_damage_source
target_resistance

推论限制：

数值25不能自动推广到每个拾取状态；不检验重复圣剑叠加，本例不形成所有权新规则。


## mars_arena_of_blood

原行：`audit:mars_arena_of_blood:healing:scepter`, `audit:mars_arena_of_blood:mana_gain:scepter`。

新增证据：

神杖段明确敌人在竞技场内死亡才触发，Mars及圈内友军恢复生命与魔法；不是施法即发生。
API arena_kill_buff_heal_pct基础0、神杖35；旧两行保留requires_scepter=true但摘录没有完整触发前提。

候选修订：

保留旧quote，追加“持有神杖、竞技场内敌人死亡、Mars与圈内友军受益”的条件候选；不把敌人擅自缩为敌方英雄。

仍缺证据：

小兵死亡、Mars在圈外及多个死亡叠加的实际行为仍待运行，不由文本认证。

固定引用39项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

神杖有/无
敌方英雄/小兵死亡
死亡点圈内/外
Mars和友军各在圈内/外

对照：

只施法无死亡
保持受益者缺血/缺蓝量一致

必须记录：

death_entity_type
death_position
arena_id
beneficiary_position
hp_delta
mana_delta
buff_stacks

推论限制：

按死者与受益者身份分别核；一次触发不推广到所有敌人。


## monkey_king_boundless_strike

原行：`2514a6ca94a0eb37034c`。

新增证据：

当前双语魔晶段写target position/目标地点，旧位移quote写金箍棒末端。
英文alt-cast段写instead，中文只写落点附近伤害；不能认定沿棒与落点的乾坤之跃伤害同时发生。

候选修订：

保留requires_shard=true及alt-cast前提，候选把位移存在、精确落点、乾坤之跃替代范围分开。

仍缺证据：

实际可达位置、地形修正和替代伤害范围未执行核验，不扩大另外四条基础机制。

固定引用39项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

魔晶有/无
alt-cast开/关
短距/最远点
敌人分别在路径和落点

对照：

普通棒击
固定乾坤之跃等级与目标抗性

必须记录：

cast_target_position
landing_position
damage_ability_id
victim_position
damage_time

推论限制：

不得把动画末端当目标或把单个缺失事件当机制不存在。


## monkey_king_jingu_mastery

原行：`a0f3b6edd97a6fc1364b`, `b98d9cb3f97685b19ed9`。

新增证据：

当前中英描述写达到所需攻击次数，KV required_hits=4、降低次数天赋=-1；charges=4是获得的强化攻击次数。
IsBreakable=1且notes明确破坏阻止新层、已有层加成仍生效。旧quote字符串2不构成当前字段值证据。

候选修订：

lifesteal候选条件写按天赋状态达到所需次数；break行补字段及新层/已有层说明，旧引文保留历史身份。

仍缺证据：

天赋应用、棒击计数、刷新、破坏时点未运行；不重裁可破坏分类。

固定引用43项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

次数天赋有/无
同一敌方英雄
破坏施加在0层/已有层/强化后

对照：

普通攻击与棒击分别计数
相同条件无破坏

必须记录：

required_hits
target_stack_count
charged_attacks
lifesteal_delta
break_state

推论限制：

四次不能泛化天赋状态；分别测获得层数与已有强化攻击。


## omniknight_purification

原行：`61301c830a5a51e4ac9d`, `70b1f3ba252f6653b610`。

新增证据：

英雄57 agi_gain为1.7→1.5，agi_base15及一级damage53–63未变；洗礼原描述和技能定义未变。
heal90/160/230/300、radius260保留；魔晶延迟3秒65%重复施法是另一升级条件。

候选修订：

两条候选只解释原友方治疗与被治疗目标附近范围伤害的存在；不删除scope blocker、不声称整体收益连续。

仍缺证据：

建议尚未进入正式消费者/准入；属性对施法机会等间接路径未证明无影响。

固定引用60项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

固定技能等级
魔晶有/无
敌人距被治疗者259/261
只改变英雄属性输入

对照：

同样目标缺血量与敌人抗性
无魔晶单次效果

必须记录：

target_entity
heal_delta
victim_position
damage_event
recast_time

推论限制：

仅核原谓词及条件，不推整体DPS或治疗效率。


## omniknight_hammer_of_purity

原行：`7029481b549a6c7eb1eb`, `1c0f948162e6d260cf87`, `f292d3b0a154035bc0ec`, `audit:omniknight_hammer_of_purity:lifesteal:base`, `f5a8f83fc59e587a654d`, `f2136996ac190ba19044`。

新增证据：

完整描述把纯粹伤害绑定base damage，并按damage dealt的40%在4秒内回复；notes明确非英雄按creep lifesteal factor降低回复。
ATTACK/UNIT_TARGET、IsBreakable1、movement_slow75、duration0.2保留；敏捷成长下降仍可能影响攻击频率。

候选修订：

六条分别保留窄谓词；治疗/吸血候选补伤害驱动、延迟恢复和非英雄缩减，保留U47及两标签旧分类。

仍缺证据：

damage dealt口径、非英雄缩减系数、破坏组件与间接攻击频率未证；不把两标签计为两次恢复。

固定引用72项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

英雄/小兵目标
破坏前后
基础伤害与属性分别改变

对照：

无强化普通攻击
同一伤害事件只记录一次回血

必须记录：

attack_event_id
base_damage
damage_dealt
heal_ticks
target_type
break_state

推论限制：

事件去重与标签保留分开；字段连续不证明破坏具体范围。


## omniknight_degen_aura

原行：`f1be9eae6fb25fee7cef`, `ab831c4f79f3927654a4`, `6255aff372e0878243f4`。

新增证据：

notes写不影响减益免疫单位；speed_bonus11、radius325与范围天赋+150、linger1保留。
完整KV IsBreakable1与敏捷成长1.7→1.5分属不同字段。

候选修订：

三条候选限定范围内非减益免疫敌人的光环/减速与字段可破坏，天赋距离和脱离残留分别记录。

仍缺证据：

实际边界、免疫切换、破坏禁用恢复及残留未执行；历史破坏依据不升级为运行证据。

固定引用56项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

距离324/326
范围天赋有/无
减益免疫开/关
破坏开/关

对照：

固定基础移速
退出光环前后

必须记录：

distance
debuff_state
move_speed
linger_time
break_state

推论限制：

不能从属性note与字段分离推出全局无影响。


## omniknight_guardian_angel

原行：`audit:omniknight_guardian_angel:damage_block:base`。

新增证据：

基础描述为附近友军物理伤害免疫，radius700；神杖另赋全图、建筑与恢复放大。
敏捷成长note不改这些字段，但不是所有物理事件运行认证。

候选修订：

保留damage_block旧分类与基础附近条件；神杖能力单列，不更改原scope blocker。

仍缺证据：

物理攻击/技能及建筑适用矩阵未测，建议未转成批准。

固定引用60项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

基础/神杖
友方英雄/建筑
距离699/701
物理攻击/物理技能/魔法伤害

对照：

无守护天使
固定原始伤害和抗性

必须记录：

damage_type
damage_source
target_type
buff_present
damage_applied

推论限制：

一个物理攻击案例不认证全部物理来源，也不重裁分类。


## omniknight_martyr

原行：`80fc6cc7bad75fe79f8f`, `949bfed2d0b954a9dba6`。

新增证据：

描述分别给减益免疫、magic_resist60和额外回复；base_hpregen8/12/16/20、duration5及天赋+1保留。
目标为友方；敏捷成长变化不等于这些效果不存在或收益完全不变。

候选修订：

分别保留减益免疫与生命恢复窄谓词，明确效果期间及60魔抗，不扩为完全无敌。

仍缺证据：

减益穿透、解除与回复结算未执行，范围建议未授予目标补丁准入。

固定引用52项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

效果有效/失效
技能等级固定
天赋有/无
不同免疫穿透效果

对照：

相同目标基础回复
同一魔法伤害来源

必须记录：

buff_start_end
debuff_applied
magic_damage
hp_regen

推论限制：

减益免疫不等于不受伤害。


## riki_tricks_of_the_trade

原行：`c869bc1eb918af888815`, `421eadd1b2aeec0d765c`, `56be806b0dc2b10ead01`, `audit:riki_tricks_of_the_trade:invulnerable_untargetable:base`。

新增证据：

描述fixed attack damage，但base_attack_damage_pct有+15天赋；attack_damage25/50/75/100、interval_targets2、attack_count4不能证明完整输出与敏捷无关。
神杖文本they及scepter_movespeed15需定位受益实体；原无敌行只引用phases out，未给运行状态。

候选修订：

四条分别保持AOE、持续施法、神杖加速、无敌/不可选取旧谓词；把天赋数值、受益者和状态推断分开登记。

仍缺证据：

天赋/背刺组合、神杖加速受益者和可选取/受伤状态仍须观测；不整体宣告属性note无影响。

固定引用73项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

神杖有/无
藏入友军/独立施法
伤害天赋有/无
固定等级改变敏捷

对照：

同一敌人与位置
正面普通攻击与背后攻击单列

必须记录：

attack_event
attack_damage
backstab_component
host_entity
move_speed_host
move_speed_riki
targetable
damage_taken
channel_time

推论限制：

伤害相同不证明无敌；加速代词不代替实体身份。


## riki_blink_strike

原行：`audit:riki_blink_strike:attack_modifier:base`, `5a67628d3653f0541b5f`, `6e048bf97500ad1661b9`, `4c3b3d12268fa524a4c9`。

新增证据：

英雄原字段agi_base30→26、一级damage52–56→48–52；技能bonus_damage25/35/45/55、slow0.75、slow_pct_tooltip100未变。
双语描述敌方目标才减速并攻击；API target_team4/target_type128保留原值，不套旧项目枚举。

候选修订：

四条只解释额外攻击存在、位移、敌方减速、单位目标；总伤害/背刺和枚举解码列为排除范围。

仍缺证据：

落点、攻击分量、合法目标和枚举映射未运行证实；基础伤害下降不能解释为总攻击未变。

固定引用57项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

敌方/友方合法单位
正面/背面初始朝向
固定等级改变敏捷
天赋有/无

对照：

普通攻击与Blink后攻击分开
固定目标抗性

必须记录：

target_entity
team
cast_result
landing_position
damage_components
slow_start_end

推论限制：

位移存在与总伤害分开，不以动画猜背刺身份。


## riki_innate_backstab

原行：`audit:riki_innate_backstab:attack_modifier:base`。

新增证据：

敏捷30→26直接影响旧quote的敏捷倍率输入；damage_multiplier0.55与天赋+0.3保留，因此原scope blocker不得暗中缩窄。
notes写反补友军30%效力，幻象有背刺动画但无bonus damage；bonus_potency10是另一分量。

候选修订：

候选将背后附加攻击存在与敏捷倍率数值关系分开，保留旧含倍率引文；未补足关系前不应用范围缩窄。

仍缺证据：

等级/天赋/物品敏捷、角度、幻象、反补与物品效力执行关系未知。

固定引用61项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

额外敏捷有/无
背面/正面
本体/幻象
敌人/反补友军
天赋有/无

对照：

同目标护甲
分别记录基础与附加攻击伤害

必须记录：

agility_total
relative_facing
source_entity_type
bonus_damage
deny_flag
talent_state
item_potency

推论限制：

动画和总伤害差不能代替独立附加伤害证据。


## gyrocopter_flak_cannon

原行：`3366bea3e838d5e55a61`, `audit:gyrocopter_flak_cannon:cleave:base`。

新增证据：

两期英文around it与中文目标附近仍不形成一致圆心定义；notes仅说主攻击距离不变。
副攻击允许降低效力的attack modifiers，但排除Lifesteal和Critical Strike；不能直接类推普通近战分裂。

候选修订：

AOE/旧cleave分类保留，候选把圆心未知和副攻击排除项单列，不把旧目标周围用于地图半径消费者。

仍缺证据：

圆心、附加攻击身份和特效效力尚未运行；不重裁旧cleave分类。

固定引用40项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

施法者与主目标拉开
副目标只在候选圆之一/交集/外部
次数未耗尽
有/无吸血暴击

对照：

不开Flak
主攻击合法

必须记录：

caster_position
primary_target_position
secondary_position
attack_record_id
damage_source
lifesteal_event
critical_flag

推论限制：

交集目标命中不能区分圆心。


## shadow_shaman_shackles

原行：`31ec8223ed3d5758b599`。

新增证据：

神杖双语段允许友军和群蛇守卫，明确Allied units are not disabled。
旧stun行U52决定保留；当前来源支持追加被控制对象为敌方的条件候选。

候选修订：

stun候选附敌方控制目标；友方/蛇棒是升级辐射苍穹震击载体，不否认U52分类。

仍缺证据：

友方距离、断链、辐射事件与控制持续实际关系尚未核验。

固定引用48项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

神杖有/无
敌方英雄/友方英雄/群蛇守卫
ally_break_range内/外

对照：

友方无施法
敌方基础枷锁

必须记录：

target_entity_type
channel_time
movement_allowed
attack_allowed
stun_modifier
ether_shock_event

推论限制：

可作为目标不等于受眩晕，控制与AOE载体分开。


## snapfire_firesnap_cookie

原行：`1b47d6771ce1c732be02`, `audit:snapfire_firesnap_cookie:displace_other:base`, `10e8c5a87c2632a2d62b`, `b8f0179e6a46c57cc389`, `a950e159a34cab1c1dd0`, `audit:snapfire_firesnap_cookie:terrain_walk:base`。

新增证据：

KV普通冷却18/17/16/15→17/16/15/14；AbilityCharges基础0、额外充能天赋+2、恢复21/19/17/15不变；API也保留该天赋。
jump_height257、jump_horizontal_distance425和self_cast_delay0.3不是任意地形可达证明；魔晶target_heal175独立于落地伤害/眩晕。
U57已接受自身位移，原条件备注仍疑问小莫迪身份是历史残留，不重复裁定。

候选修订：

六行共享可用时刻候选拆普通冷却/天赋充能两路径；自身位移补U57、terrain_walk保留待证、治疗requires_shard=true不变。

仍缺证据：

充能消费与恢复计时、地形碰撞/跨越未执行；参数不能开放全图可达能力。

固定引用65项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

额外充能天赋有/无
魔晶有/无
自身/友方
平地/悬崖/树/建筑

对照：

无天赋单次施法
固定等级和起点

必须记录：

charges_before_after
cooldown_end
charge_restore_end
target_entity
jump_path
landing_position
heal_event
stun_event

推论限制：

普通冷却不替代充能；一次越障不认证任意地形。


## sven_wrath_of_god

原行：`ea48148a8a42a9c7126d`。

新增证据：

API仅基值0.15和current_bonus_damage_tooltip0；KV为value0.08→0.15、hero_levelup0.02→0.01，API无成长字段。
KV动态显示dynamic_value=true，所以API0不能当无伤害加成。官方note+KV也没有给等级起算/舍入执行语义。

候选修订：

候选分基值三源、成长note+KV及API缺维度；IsBreakable字段独立引用，不计算等级L总伤害。

仍缺证据：

成长起点、力量来源、取整和破坏加攻关系需对照。

固定引用36项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

等级1/2/3及高等级
力量固定/仅力量变化
破坏有/无

对照：

无额外被动
同等级固定力量

必须记录：

hero_level
strength_total
base_attack_damage
bonus_attack_damage
break_state

推论限制：

先识别起算再讨论公式，静态0不是实时值。


## naga_siren_eelskin

原行：`64c11def15895d5fe6e9`, `1e9247460912e9655999`。

新增证据：

API基值4→5、radius900→1200及天赋+3；KV另有两期不变hero_levelup0.1，API未提供该维度。
原文每个其他娜迦没有给所有幻象/克隆来源计数规则，IsBreakable1不说明本体和附近来源各自影响。

候选修订：

两行候选保留成长、单位身份和破坏范围，禁止把5写为无等级/天赋/单位条件的最终闪避。

仍缺证据：

成长起点、幻象计数、边界、叠加与伪随机口径未证。

固定引用37项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

等级1/2/3
天赋有/无
0/1/2个附近单位
不同幻象/克隆
距离1199/1201
本体/来源分别破坏

对照：

无附近娜迦
固定攻击者命中能力

必须记录：

source_entity_identity
distance
evasion_display
miss_events
break_target
hero_level

推论限制：

优先独立闪避状态；短命中序列不能反证闪避。


## primal_beast_colossal

原行：`b594dce77cc2e1603cdc`, `e508371d842a282a8e44`。

新增证据：

current_slow_resistance/current_aoe为dynamic_value=true，API0不能作实时状态。
base_slow_resist10、hp_per_threshold100、aoe_per_threshold0.5保留；每阈值抗性1→0.75，无floor/叠加/上限执行公式。

候选修订：

两行候选分基础值、阈值系数、动态占位与破坏未知组件，不生成未经验证的取整公式。

仍缺证据：

生命边界连续性、叠加、上限和破坏组件仍未证。

固定引用48项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

最大生命在相邻100阈值下/等于/上
破坏有/无
其他减速抗性有/无

对照：

同一减速
基础移速固定

必须记录：

max_health
slow_resistance_display
effective_move_speed
aoe_display
break_state

推论限制：

边界对照识别模型，显示0或标志不等于执行。


## skadi

原行：`audit:skadi:attack_slow:item`, `b3fb210d5160471afc78`, `70c1ed32fadd612d1c9d`。

新增证据：

两期英文API/KV移动减速-20/-40，只有slow旧quote写-25/-50，非7.42a新减速改动。
attack_slow与heal_reduction旧quote攻击速度-25%/回复降低50数值匹配；API is_percentage=false与模板百分号并存，KV参数带apply_effectiveness1。

候选修订：

仅slow补-20/-40候选引文；另外两条只登记单位/效力待证，不称其为另外两条移动减速冲突。

仍缺证据：

攻击速度单位、近远程受击者身份、物品效力和持续结算未运行确认。

固定引用26项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

近战/远程受击者
不同基础攻速
物品效力有/无
命中后0/3秒

对照：

无Skadi攻击
同其他移速/恢复参数

必须记录：

target_attack_type
move_speed
attack_speed_total
attack_interval
health_restore_amount
item_potency
debuff_start_end

推论限制：

从对照判单位，数字一致不等于单位语义已定。


## troll_warlord_berserkers_rage

原行：`c9b54a71e7ad30afe50c`。

新增证据：

两期描述区分近战诱捕/自身移速、远程残废伤害/双减速；notes与旧break_conditions_en为空。
IsBreakable1和U44存在，U44原档明确未运行游戏未逐组核对，不支持全组件禁用推断。

候选修订：

只为break行建分形态组件待核表，保留已定可破坏分类；其余五行不重标同一冲突。

仍缺证据：

诱捕、额外移速、残废伤害/双减速分别是否受破坏、旧debuff是否保留仍需运行。

固定引用46项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

近战/远程
施加破坏在触发前/已有debuff后
固定等级

对照：

无破坏同序列
足够样本或受控随机种子

必须记录：

form
bonus_move_speed
ensnare_proc
maim_proc
damage_event
move_slow
attack_slow
debuff_persistence

推论限制：

总体标志不填全部组件，短序列不触发不证明禁用。


## troll_warlord_battle_trance

原行：`67c4f04a8aafa1268b03`, `c369a97a09d616e0584d`。

新增证据：

两期双语描述与KV为status resistance15/20/25，旧haste/lifesteal quote写slow resistance。
U183已明确删减速抗性、加状态抗性；c079旧批准true原样保留，不能转为7.42a批准。

候选修订：

仅两条旧引文追加当前完整原文候选，旧quote和U183留存；不恢复已排除slow_resistance。

仍缺证据：

属于旧引文维护，不重复请求机制裁定；运行抗性与攻击状态仍未认证。

固定引用41项；完整字段与条件见补证包及原始附件。

### 对照1（未执行）

条件与步骤：

专注有/无
攻击中/无目标
各等级
同一控制与减速来源

对照：

相同其他抗性
固定来源等级

必须记录：

status_resistance
disable_duration
attack_state
move_speed
lifesteal_event

推论限制：

攻击中不被减速不能复活slow_resistance条目，旧批准只属7.42。
