# 7.42a 剩余机制复核：第6批（2026-12-02）

本批逐源审阅 **50主体、142行、12英雄上下文**：136行保留作用域上下文，6行保留明确证据缺口。没有新增正式准入、训练/评分权限或7.42a用户批准，原blocker全部保留。

交付：[逐行人工审阅JSON](../../reports/patch742a-mechanics-completion-20261202/batch6-assessments.json)；输入：[固定142行](../../reports/patch742a-mechanics-completion-20261202/batch6-rows.json)。IO五项原值绑定为baseline_row_sha256、continuity_pointer、original_blockers、original_condition、historical_basis，另核对review_id、subject、mechanism身份；完整原行、quotes、condition、condition_notes、basis、applied_user_decision及旧批准均随JSON保存。

## 覆盖与证据边界

人工审阅直接读取两期完整中英API的200个主体对象、100个KV完整定义及12个完整英雄上下文；本体API/KV无字面变化。主体来源加官方说明共73个去重文件，20条去重直接scope note。本批按主体引用共85次scope说明、去重命中20条；机械verification.official_notes_rechecked=92指完整官方scope inventory的全部92条说明重核，不是本批引用次数。77个输入文件含机械闭包所需文件；各计数口径不混同。

原始来源由每主体的api_objects/kv_definitions、notes与英雄上下文标识精确定位；原continuity SHA256为`b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f`。逐行原始历史字段保留并逐项核对。本记录的语义判断是人工审阅意见，SHA与对象一致性检查只证明来源绑定，不能机器证明机制不受影响。

本体未变仍有实际上下文变化：钢毛后背天赋影响刺针触发机会，暗影波距离改变编织施加机会，英雄属性改变资源/站位/攻击机会，活性护甲未命中攻击叠层是其他能力触发变化。逐主体分清这些对象，不把hero-only保守命中等同每个技能都直接变化，也不宣称无间接影响。

U184：残留旧命石不作为正向基础证据。U44：可破坏字段不证明每个子效果都被禁用；战意、斗篷、回光返照、吸血灵魂仅按其明确说明保留细分。历史user basis保留为历史裁定，不能推导本批目标批准；本批原baseline_user_approved_for_patch全部false。

## 明确保留的六行缺口

- `6cdc27068b4e055d0dcb`（furion_curse_of_the_forest / slow）：旧行虽然requires_shard=true，但范围施加/附近树数/迷雾显形与当前双期原始来源的攻击触发、先知和树人独立诅咒不一致。保留旧quote及条件，不能把它们称为7.42a已验证减速机制。
- `46ed94bac292f78e1c5a`（furion_spirit_of_the_forest / break_sensitive）：保留IsBreakable的历史依据，不借此替旧condition_notes背书：当前来源的目标中心范围与旧自身附近/树人无视距离条件不一致，破坏的各子效果也未实测。
- `c132dab816eba978aa98`（meepo_earthbind / reveal）：旧行只以中文支持“受束缚后进入隐身可显形”；英文“Affects invisible units”与中文“不能作用于已经隐身单位”冲突仍在，不能扩成所有隐身状态均可命中显形。
- `audit:shredder_timber_chain:terrain_walk:base`（shredder_timber_chain / terrain_walk）：旧quote仅说明“拉向树木”和路径伤害，没有直接说明可穿越哪些地形；不能把一次牵引位移认证为自由地形行走。旧行保留为证据缺口。
- `05921c9c09b217617525`（visage_gravekeepers_cloak / invulnerable_untargetable）：魔晶当前完整说明支持英雄石像6秒无敌，但旧quote中的“2秒眩晕”是截断片段，不能当完整等级值；该说明也不能额外证明所有不可选中语义。
- `3aad7e260bbcd819d402`（visage_gravekeepers_cloak / stun）：魔晶英雄石像对周围目标眩晕；两期完整来源为0.8/1.0/1.2秒，旧quote“2秒”/“for 0.”截断，不能据其认证当前时长。

其他边界不被上述六行统计掩盖：Kez神杖另一形态冷却措辞分歧不用于认证本行切换自身以外的刷新；Wraith King冷却式critical保留U51定义例外；Meepo掘地历史ID带shard但实际条件是神杖；Visage增益/减益独立，不把“等量”作为守恒公式，佣兽效果不转给英雄。

## 逐主体与逐行审阅

### abaddon_borrowed_time

回光返照本体未变；命中的是魔霭诅咒伤害天赋。整英雄另有无光之盾冷却、凋零迷雾治疗降低及中文说明变化，均不能改写为本技能参数变化。

直接scope为10级魔霭诅咒DPS天赋+25→+20，实际对象abaddon_frostmourne。整英雄另外有凋零迷雾最高治疗降低40→35、无光之盾冷却12/10/8/6→13/11/9/7及其他中文说明变化；不把它们写成回光返照参数变化，也不证明技能组合收益不变。

直接命中的官方说明：

- `/heroes/33/talent_notes/0/note`：Level 10 Talent Curse of Avernus DPS decreased from +25 to +20

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `524ea5a99b66274e609c`<br>applies_strong_dispel<br>context=base; scepter=false; shard=false | **scope_context_retained**：强驱散属于回光返照启动时对自身的效果；可在眩晕中手动启动不等于可在沉默中手动启动，自动触发与手动施放须分开。 | 核对7.42a实际启动事件及启动前后可驱散状态，分别覆盖手动、自动与沉默场景。 |
| `6f614275c32e26be491d`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：保留历史U47及当前双语说明：破坏阻止低血量自动启动，并不等于禁用手动回光返照或已生效的治疗。 | 分别核对破坏下自动阈值、手动施放、已启动持续效果，不把U47旧裁定视为目标版本批准。 |
| `7f265d17f0bee979f2a6`<br>death_prevention<br>context=base; scepter=false; shard=false | **scope_context_retained**：保留U70的历史归类；低血量且技能可用时自动启动与持续期间伤害转治疗构成原依据，不是对所有击杀方式的永久免死。 | 独立核对冷却、自动阈值、伤害结算与可绕过情形，保留历史死亡预防标签而不扩大免死范围。 |
| `7f888fc2eb8cd385bef3`<br>healing<br>context=base; scepter=false; shard=false | **scope_context_retained**：治疗来自生效期间受到的伤害转化；无光之盾在此期间不吸收伤害的说明仍在，其他技能数值变化可能改变实际受伤与治疗机会。 | 核对伤害进入回光返照的实际数值、盾与治疗降低交互，不能从文本未变推出治疗收益连续。 |

### bristleback_hairball

毛团须魔晶；落点对敌人施加一次刺针扫射和两层粘稠鼻液，效果依赖所链接技能。英雄智力与钢毛后背阈值天赋变化保留为上下文。

直接scope含基础智力14→15和25级钢毛后背伤害阈值减少30→35。整英雄API/KV对应智力/魔法资源及bristleback_bristleback的quill_release_threshold天赋；不是尖刺在背被动，也不代表其他技能无间接影响，尤其须保留刺针触发与施法预算联动。

直接命中的官方说明：

- `/heroes/32/hero_notes/0/note`：Base Intelligence increased from 14 to 15
- `/heroes/32/talent_notes/0/note`：Level 25 Talent Bristleback Damage Threshold Reduction increased from 30 to 35

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:bristleback_hairball:aoe_damage:shard`<br>aoe_damage<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：魔晶毛团落点范围伤害由一次刺针扫射承接，不能把毛团飞行轨迹或任意范围目标都视为已经命中；原requires_shard=true保留。 | 核对落点、受击目标、刺针等级和原有层数；分别记录手动毛团与钢毛后背触发的刺针。 |
| `audit:bristleback_hairball:armor_reduction:shard`<br>armor_reduction<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：魔晶毛团在命中目标上施加两层粘稠鼻液；减甲取决于鼻液的层数、等级及已有状态，不是独立固定减甲。 | 核对两层施加、已有层数叠加及刷新规则，保留魔晶条件。 |
| `audit:bristleback_hairball:slow:shard`<br>slow<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：减速来自落点施加的两层鼻液；减速与减甲共享链接技能但属于不同结果，不能凭施放毛团即认定目标已受减速。 | 核对毛团到达时目标位置、鼻液减速层数和持续时间，不由智力增加推断控制时长改变。 |

### bristleback_prickly

尖刺在背被动针对朝向背后敌方英雄的输出/减益持续时间加成；它与钢毛后背防御触发技能不是同一对象。

直接scope含基础智力14→15和25级钢毛后背伤害阈值减少30→35。整英雄API/KV对应智力/魔法资源及bristleback_bristleback的quill_release_threshold天赋；不是尖刺在背被动，也不代表其他技能无间接影响，尤其须保留刺针触发与施法预算联动。

直接命中的官方说明：

- `/heroes/32/hero_notes/0/note`：Base Intelligence increased from 14 to 15
- `/heroes/32/talent_notes/0/note`：Level 25 Talent Bristleback Damage Threshold Reduction increased from 30 to 35

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `50c144f8ce1d8314163d`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：IsBreakable字段支持保留“可被破坏”历史条目，但原break_conditions_en为空；无法据此确定伤害加成与减益时长加成在破坏中的逐项行为。 | 按U44边界分别核对背向角度、敌方英雄条件及各子效果的破坏开关，不用字段值证明全部效果失效。 |

### bristleback_quill_spray

刺针扫射的完整对象未变，但钢毛后背25级阈值减少天赋加强会影响被动触发刺针的机会；不能把不同技能视为无关联。

直接scope含基础智力14→15和25级钢毛后背伤害阈值减少30→35。整英雄API/KV对应智力/魔法资源及bristleback_bristleback的quill_release_threshold天赋；不是尖刺在背被动，也不代表其他技能无间接影响，尤其须保留刺针触发与施法预算联动。

直接命中的官方说明：

- `/heroes/32/hero_notes/0/note`：Base Intelligence increased from 14 to 15
- `/heroes/32/talent_notes/0/note`：Level 25 Talent Bristleback Damage Threshold Reduction increased from 30 to 35

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `bf2e747e73b0bbe6390b`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：范围刺针伤害依赖命中与既有刺针层数；单次技能参数未变，不证明由背部受伤阈值驱动的触发次数、叠层或总伤害未变。 | 分别复核主动施放和钢毛后背触发，带上25级天赋、背部伤害阈值及叠层窗口。 |

### bristleback_viscous_nasal_goo

鼻液基础单位目标、叠层减甲和减速文本未变；英雄智力改变魔法资源，后背阈值天赋属于另一能力。

直接scope含基础智力14→15和25级钢毛后背伤害阈值减少30→35。整英雄API/KV对应智力/魔法资源及bristleback_bristleback的quill_release_threshold天赋；不是尖刺在背被动，也不代表其他技能无间接影响，尤其须保留刺针触发与施法预算联动。

直接命中的官方说明：

- `/heroes/32/hero_notes/0/note`：Base Intelligence increased from 14 to 15
- `/heroes/32/talent_notes/0/note`：Level 25 Talent Bristleback Damage Threshold Reduction increased from 30 to 35

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `80bf97baeff9d8ecc7b0`<br>armor_reduction<br>context=base; scepter=false; shard=false | **scope_context_retained**：敌方单位上的鼻液层数决定减甲；多次施放可叠层并刷新持续时间，不能把基础减甲、每层减甲和层数上限混为一个值。 | 核对等级、初始层数、刷新/驱散时刻以及毛团额外施加的来源。 |
| `a2e5bc147f853ec7f6da`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：鼻液减速随叠层增加，减速时长与叠层刷新条件保留；智力增加可改变可施放次数，不能认证实际减速覆盖不变。 | 核对连续施法的魔法预算、叠层和减速到期，分离技能参数与实际控制覆盖。 |
| `8b675b13b8077e5fc933`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：基础鼻液选择敌方单位施放；单位目标归类不等于已核验所有免疫、反射或抵挡情形。 | 核对可选单位类型、有效目标、施放成功及反射/抵挡所需独立机制证据。 |

### bristleback_warpath

战意靠施放技能获得叠层，物品不触发；来源残留命石说明不作为7.42a基础能力正向依据。

直接scope含基础智力14→15和25级钢毛后背伤害阈值减少30→35。整英雄API/KV对应智力/魔法资源及bristleback_bristleback的quill_release_threshold天赋；不是尖刺在背被动，也不代表其他技能无间接影响，尤其须保留刺针触发与施法预算联动。

直接命中的官方说明：

- `/heroes/32/hero_notes/0/note`：Base Intelligence increased from 14 to 15
- `/heroes/32/talent_notes/0/note`：Level 25 Talent Bristleback Damage Threshold Reduction increased from 30 to 35

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `8b5b14685e74ca03ebe2`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：当前双语原文明确破坏阻止获得新层数、现有层数加成继续；不能借此推断别的可破坏技能具有同样保留规则。 | 核对破坏前已持有层数、破坏中新施法与结束后叠层恢复；排除旧命石主动分支。 |
| `fb4cceed955a7f2e5449`<br>haste<br>context=base; scepter=false; shard=false | **scope_context_retained**：移速加成依赖战意层数与持续时间；施放技能而非物品获得层数，旧命石替换攻速或视野分支不扩入此行。 | 核对各层移速和持续时间刷新，并区分智力变化导致的可施放次数与每层移速参数。 |

### centaur_double_edge

双刃剑有目标及周围伤害、力量相关伤害与自损；减速只属于魔晶，生命回复天赋不是该技能自带回复。

直接scope有10级生命回复天赋+4→+4.5与20级奔袭冷却减少25→30秒。API/KV分别更换回复天赋ID/名称及centaur_stampede冷却天赋；马到成功继承当前等级奔袭收益不等于继承其冷却天赋，其他技能自损/生存机会也未认证不变。

直接命中的官方说明：

- `/heroes/30/talent_notes/0/note`：Level 10 Talent Health Regen increased from +4 to +4.5
- `/heroes/30/talent_notes/1/note`：Level 20 Talent Stampede Cooldown Reduction increased from 25s to 30s

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `292a5803f00afca8da7a`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：对目标和小范围附近敌人造成伤害，并对自身造成伤害但不能自杀；力量缩放与范围命中须各自核对。 | 核对目标周围实际命中、力量状态、自损下限和护盾，不把生命回复天赋直接算作技能治疗。 |
| `aa97023c54df92f848e5`<br>slow<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：原魔晶条件保留；英语明确英雄命中触发的减速，不能将中文较宽泛“敌人”推广到所有非英雄。 | 核对拥有魔晶、目标为敌方英雄、减速施加与持续时间，并保留中英目标范围边界。 |
| `64bb52dc098d75e92c8c`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：双刃剑以敌方单位为目标；范围附带伤害不改变原单位目标分类，也不证明所有单位或免疫状态均可施放。 | 核对目标类型和目标有效性，分别观察主目标与周围目标事件。 |

### centaur_hoof_stomp

马蹄践踏先有短暂动作延迟，期间可以移动但被缴械；眩晕和伤害在动作完成时作用于附近敌人。

直接scope有10级生命回复天赋+4→+4.5与20级奔袭冷却减少25→30秒。API/KV分别更换回复天赋ID/名称及centaur_stampede冷却天赋；马到成功继承当前等级奔袭收益不等于继承其冷却天赋，其他技能自损/生存机会也未认证不变。

直接命中的官方说明：

- `/heroes/30/talent_notes/0/note`：Level 10 Talent Health Regen increased from +4 to +4.5
- `/heroes/30/talent_notes/1/note`：Level 20 Talent Stampede Cooldown Reduction increased from 25s to 30s

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `86c5f33f9ce3b59ec235`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：范围伤害取决于动作完成时附近目标；施放起点处于范围内不代表完成时必然命中。 | 核对延迟期间双方移动、最终中心和命中事件，不能把普通动作延迟标成持续施法。 |
| `ae971b6548a7124bc78c`<br>stun<br>context=base; scepter=false; shard=false | **scope_context_retained**：眩晕属于践踏完成时的区域控制，施放中自身缴械不是敌人被缴械或眩晕的证据。 | 核对完成时间、目标位置、眩晕状态起止及免疫，保留生命回复/奔袭天赋的独立作用域。 |

### centaur_return

反击在受到攻击时向攻击者返还伤害；基础量与力量相关量、对建筑折减以及反射类别分别保留。

直接scope有10级生命回复天赋+4→+4.5与20级奔袭冷却减少25→30秒。API/KV分别更换回复天赋ID/名称及centaur_stampede冷却天赋；马到成功继承当前等级奔袭收益不等于继承其冷却天赋，其他技能自损/生存机会也未认证不变。

直接命中的官方说明：

- `/heroes/30/talent_notes/0/note`：Level 10 Talent Health Regen increased from +4 to +4.5
- `/heroes/30/talent_notes/1/note`：Level 20 Talent Stampede Cooldown Reduction increased from 25s to 30s

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `efa506e88f3b95dab5a1`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：IsBreakable=1保留历史可破坏条目；没有细分破坏条件，不能据此判定基础反击、力量加成或天赋分支都一律禁用。 | 按U44原则逐项观察破坏前后有效攻击和反击事件，不以旧字段完成运行时认证。 |
| `5e42ceeb3365d9078bee`<br>damage_return<br>context=base; scepter=false; shard=false | **scope_context_retained**：攻击者受到返还伤害，对防御塔效果折减；反射伤害不再触发反射或吸血，不等于返还全部所受伤害。 | 核对攻击者类型、力量值、反击数值及反射/吸血链，区别受击次数与生命回复天赋收益。 |

### centaur_work_horse

马到成功仅神杖授予，获得当前等级奔袭收益。原始奔袭说明确认践踏伤害、减速及穿越单位；奔袭冷却天赋变化不能自动转给马到成功自身冷却。

直接scope有10级生命回复天赋+4→+4.5与20级奔袭冷却减少25→30秒。API/KV分别更换回复天赋ID/名称及centaur_stampede冷却天赋；马到成功继承当前等级奔袭收益不等于继承其冷却天赋，其他技能自损/生存机会也未认证不变。

直接命中的官方说明：

- `/heroes/30/talent_notes/0/note`：Level 10 Talent Health Regen increased from +4 to +4.5
- `/heroes/30/talent_notes/1/note`：Level 20 Talent Stampede Cooldown Reduction increased from 25s to 30s

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:centaur_work_horse:aoe_damage:scepter`<br>aoe_damage<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：须神杖，伤害来自马到成功期间继承的当前等级奔袭践踏；按奔袭文字每个敌人一次、基于半人马力量，不能把整段路径每帧当一次伤害。 | 核对马到成功激活、奔袭等级、碰撞目标和单目标次数，独立核对其35秒冷却是否受奔袭天赋影响。 |
| `audit:centaur_work_horse:phased:scepter`<br>phased<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：须神杖，奔袭文字支持冲锋期间穿越单位；这不等于可任意穿越地形或树木，也不把载客规则补成无条件基础能力。 | 核对马到成功期间单位碰撞及效果结束，另行验证地形/载客规则，不借奔袭冷却天赋推导继承范围。 |
| `audit:centaur_work_horse:slow:scepter`<br>slow<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：须神杖，减速在践踏敌人时施加，不是持续全图减速光环；当前等级奔袭与命中条件保留。 | 核对实际踩踏、减速起止和同一目标单次规则，区分奔袭施放次数变化与马到成功控制时长。 |

### dazzle_innate_weave

编织通过技能作用叠加护甲变化；暗影波施法距离天赋变化虽属于别的技能，却可能改变编织的施加对象与机会。

直接scope为智力25→23、1级伤害47–53→46–52及暗影波施法距离天赋+125→+100。整英雄API/KV确认智力及暗影波天赋，还记录异界投射魔晶施法/牵绊额外范围250/500→200/450；伤害变化是官方属性派生说明，不伪造独立API原始攻击数值变动。资源、攻击刷新和技能施加范围可能关联本批。

直接命中的官方说明：

- `/heroes/14/hero_notes/0/note`：Base Intelligence reduced from 25 to 23
- `/heroes/14/hero_notes/1/note`：Damage at level 1 decreased from 47-53 to 46-52
- `/heroes/14/talent_notes/0/note`：Level 10 Talent Shadow Wave Cast Range decreased from +125 to +100

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `640857e0251a0c6a76af`<br>armor_reduction<br>context=base; scepter=false; shard=false | **scope_context_retained**：此行是对敌方施加的减甲，不把对友方增甲混入；层数、技能命中与持续时间保留，旧命石强化分支不作为基础依据。 | 核对哪些技能实际命中并施加编织、已有层数及刷新；尤其保留暗影波距离和投射范围变化的联动。 |

### dazzle_poison_touch

剧毒之触以单位选择起始、对多个目标施加物理持续伤害和减速；戴泽本人攻击刷新效果。英雄智力/攻击伤害及其他技能范围变化都属于上下文。

直接scope为智力25→23、1级伤害47–53→46–52及暗影波施法距离天赋+125→+100。整英雄API/KV确认智力及暗影波天赋，还记录异界投射魔晶施法/牵绊额外范围250/500→200/450；伤害变化是官方属性派生说明，不伪造独立API原始攻击数值变动。资源、攻击刷新和技能施加范围可能关联本批。

直接命中的官方说明：

- `/heroes/14/hero_notes/0/note`：Base Intelligence reduced from 25 to 23
- `/heroes/14/hero_notes/1/note`：Damage at level 1 decreased from 47-53 to 46-52
- `/heroes/14/talent_notes/0/note`：Level 10 Talent Shadow Wave Cast Range decreased from +125 to +100

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `67b4a5cf1cd9278e4c90`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：锥形区域可命中多个目标并造成持续伤害；选择主目标与最终多目标命中分开，不等于固定圆形地面持续区域。 | 核对目标数量、方向、实际命中和持续伤害事件，避免把基础攻击伤害变化直接改写为毒伤参数。 |
| `790f2c7a7c349c8ab0d6`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：减速被戴泽本人的后续攻击刷新并增强；攻击机会、资源与站位可能受英雄属性变化影响，不能由本体未变认证覆盖不变。 | 核对施加、戴泽本人攻击刷新、减速叠加与到期，排除其他单位攻击被错误计作刷新。 |
| `b9b74a5ce572e08f5dd2`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：保留U103的历史单位目标裁定，同时承认后续锥形多目标效果；单位目标不代表只影响一个单位。 | 核对初始选择目标与附带命中清单，独立验证目标有效性、抵挡和反射，而不新增目标版本批准。 |

### dazzle_shallow_grave

薄葬保护友方英雄生命不低于1并有持续期效果；斧王淘汰之刃例外保留。智力改变魔法资源不等于保护规则改写。

直接scope为智力25→23、1级伤害47–53→46–52及暗影波施法距离天赋+125→+100。整英雄API/KV确认智力及暗影波天赋，还记录异界投射魔晶施法/牵绊额外范围250/500→200/450；伤害变化是官方属性派生说明，不伪造独立API原始攻击数值变动。资源、攻击刷新和技能施加范围可能关联本批。

直接命中的官方说明：

- `/heroes/14/hero_notes/0/note`：Base Intelligence reduced from 25 to 23
- `/heroes/14/hero_notes/1/note`：Damage at level 1 decreased from 47-53 to 46-52
- `/heroes/14/talent_notes/0/note`：Level 10 Talent Shadow Wave Cast Range decreased from +125 to +100

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `c15b4af503b114a7b858`<br>death_prevention<br>context=base; scepter=false; shard=false | **scope_context_retained**：原条件是受薄葬保护的友方英雄在持续期内不会因通常伤害降至1以下；不推广为任意单位、无限期无敌或可以挡住淘汰之刃。 | 核对友方英雄目标、持续时间、伤害与击杀例外，以及降低魔法资源后的实际可施放性。 |

### enigma_black_hole

命中的是憎恶伤害天赋，非黑洞伤害；基础黑洞、神杖外围牵引与持续施法阶段不能相互替换。

唯一直接scope为20级憎恶伤害天赋+30→+25，实际对象enigma_demonic_conversion的eidolon_bonus_damage。三项本体不是憎恶召唤；该对象区分只说明已知来源归属，不证明团战协同、打断和输出机会不受影响。

直接命中的官方说明：

- `/heroes/8/talent_notes/0/note`：Level 20 Talent Eidolon Damage decreased from +30 to +25

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `31437ac1940494fa9184`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：保留U72的黑洞范围伤害归类；持续期间伤害与神杖额外最大生命值伤害分开，不把憎恶天赋减益算入黑洞基础数值。 | 核对黑洞范围、有效持续时间、伤害类型和神杖条件，保留中断导致的伤害差异。 |
| `5b4e4b531192f8215f79`<br>channeled<br>context=base; scepter=false; shard=false | **scope_context_retained**：黑洞明确需要持续施法；控制和伤害的持续取决于施法未中断，不能仅由标称持续时间认定完整执行。 | 核对施法开始、中断/结束与黑洞有效时段，并排查控制状态和自身操作。 |
| `40d6a0938c5d81ec2187`<br>displace_other<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：神杖增加较大外围范围的额外牵引，原文强调该外围牵引不打断；不能把基础黑洞的完整眩晕套到所有被外围拉动单位。 | 分别核对外围牵引半径、移动轨迹、未打断说明和核心控制，保留requires_scepter=true。 |
| `audit:enigma_black_hole:displace_other:base`<br>displace_other<br>context=base; scepter=false; shard=false | **scope_context_retained**：基础黑洞核心区域将敌方拉向中心；这与神杖大范围牵引是不同条件的行，不能合并扩大基础作用范围。 | 核对无神杖核心区域内的位移轨迹和持续施法阶段，不借外围参数补全基础轨迹。 |
| `audit:enigma_black_hole:ground_zone:base`<br>ground_zone<br>context=base; scepter=false; shard=false | **scope_context_retained**：黑洞是地面区域效果，但是否持续取决于施法过程；不能认为放下后即独立存在完整标称时长。 | 核对区域中心、半径、持续施法终止与区域结束时刻。 |
| `audit:enigma_black_hole:stun:base`<br>stun<br>context=base; scepter=false; shard=false | **scope_context_retained**：核心区域中的移动、攻击和施法限制支持原眩晕归类；外围神杖牵引没有同等控制证明。 | 核对核心命中、目标免疫和控制状态起止，分开记录核心眩晕与外围非打断移动。 |

### enigma_event_horizon

事件视界对附近且远离谜团的单位施加移速惩罚；憎恶天赋属于不同召唤能力。

唯一直接scope为20级憎恶伤害天赋+30→+25，实际对象enigma_demonic_conversion的eidolon_bonus_damage。三项本体不是憎恶召唤；该对象区分只说明已知来源归属，不证明团战协同、打断和输出机会不受影响。

直接命中的官方说明：

- `/heroes/8/talent_notes/0/note`：Level 20 Talent Eidolon Damage decreased from +30 to +25

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:enigma_event_horizon:aura:base`<br>aura<br>context=base; scepter=false; shard=false | **scope_context_retained**：光环范围以谜团为中心且存在“远离谜团”移动方向条件，不能当作所有附近单位始终减速。 | 核对谜团与目标相对位置、移动方向和进入/离开范围时状态。 |
| `c364ebbb2c1ae90146f6`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：原IsBreakable字段保留，但没有完整break_conditions；无法仅凭可破坏标志认证光环移除、现有减速消失或恢复时机。 | 按U44边界分别核对破坏时光环应用、现有状态和恢复，不把憎恶天赋变化归入本体。 |
| `audit:enigma_event_horizon:slow:base`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：只有范围内远离谜团的移动满足原描述减速条件，靠近、静止或越界不能自动同算。 | 以相对方向和半径核对减速事件，独立验证等级相关惩罚与状态抗性/移速结算。 |

### enigma_midnight_pulse

午夜凋零是固定区域持续伤害，按当前生命值而非最大生命值计入百分比部分；区域内树木被摧毁。

唯一直接scope为20级憎恶伤害天赋+30→+25，实际对象enigma_demonic_conversion的eidolon_bonus_damage。三项本体不是憎恶召唤；该对象区分只说明已知来源归属，不证明团战协同、打断和输出机会不受影响。

直接命中的官方说明：

- `/heroes/8/talent_notes/0/note`：Level 20 Talent Eidolon Damage decreased from +30 to +25

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `d0ca528cdbffb8d3b315`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：范围内持续伤害包括基础量与当前生命值比例部分，多个凋零不叠加；不能将憎恶天赋伤害或最大生命值公式混入。 | 核对目标进入/离开、当前生命值采样和多实例重叠，保留实际持续时间证据缺口。 |
| `audit:enigma_midnight_pulse:ground_zone:base`<br>ground_zone<br>context=base; scepter=false; shard=false | **scope_context_retained**：固定地面区域持续存在并对区内敌人作用；空间覆盖不是由“本体文本未变”就证明一致。 | 核对中心、半径、有效时段和目标轨迹，区别其区域独立持续与黑洞持续施法。 |
| `20ec537dfa4f864266fc`<br>tree_destroy<br>context=base; scepter=false; shard=false | **scope_context_retained**：原文支持区域内摧毁树木，但这不验证录像树ID、动态树或跨build对应表。 | 独立核对实际区域树木消失事件及树身份来源，保持6993全表兼容门禁。 |

### furion_curse_of_the_forest

旧quote和condition_notes是主动范围诅咒、树数决定减速及迷雾显形；两期完整API/KV实际为魔晶被动，由先知/树人攻击施加各自诅咒。两期本体相同也不能消除此历史条件冲突。

唯一直接scope为10级自然之怒基础伤害天赋+25→+30，API/KV对应furion_wrath_of_nature。不是发芽、自然感召或青森诅咒的参数变化；仍须分别检查旧条件与当前双期来源是否本已冲突。

直接命中的官方说明：

- `/heroes/15/talent_notes/0/note`：Level 10 Talent Wrath of Nature Base Damage increased from +25 to +30

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `6cdc27068b4e055d0dcb`<br>slow<br>context=base; scepter=false; shard=true | **evidence_gap_retained**：旧行虽然requires_shard=true，但范围施加/附近树数/迷雾显形与当前双期原始来源的攻击触发、先知和树人独立诅咒不一致。保留旧quote及条件，不能把它们称为7.42a已验证减速机制。 | 先以原始来源重建攻击触发、两类施加者及诅咒叠加/时长的候选条件，再独立核实并走历史事实修订流程；不直接覆写旧行。 |

### furion_force_of_nature

自然感召将范围内树木转化为树人，数量受可用树木限制；自然之怒伤害天赋与此召唤本体不同。

唯一直接scope为10级自然之怒基础伤害天赋+25→+30，API/KV对应furion_wrath_of_nature。不是发芽、自然感召或青森诅咒的参数变化；仍须分别检查旧条件与当前双期来源是否本已冲突。

直接命中的官方说明：

- `/heroes/15/talent_notes/0/note`：Level 10 Talent Wrath of Nature Base Damage increased from +25 to +30

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:furion_force_of_nature:summons:base`<br>summons<br>context=base; scepter=false; shard=false | **scope_context_retained**：本体支持树木转化为可控制树人，但树人数量取决于范围内树木；旧命石强力树人/数量替换不得作为基础证明。 | 核对施放区域实际可用树木、生成数量与单位身份，保留树ID跨build与旧命石排除边界。 |

### furion_spirit_of_the_forest

可破坏字段未变，但旧条件描述先知附近树木、树人无视距离提供加成；当前双期描述改以攻击目标附近树木/树人为中心，存在历史条件冲突。

唯一直接scope为10级自然之怒基础伤害天赋+25→+30，API/KV对应furion_wrath_of_nature。不是发芽、自然感召或青森诅咒的参数变化；仍须分别检查旧条件与当前双期来源是否本已冲突。

直接命中的官方说明：

- `/heroes/15/talent_notes/0/note`：Level 10 Talent Wrath of Nature Base Damage increased from +25 to +30

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `46ed94bac292f78e1c5a`<br>break_sensitive<br>context=base; scepter=false; shard=false | **evidence_gap_retained**：保留IsBreakable的历史依据，不借此替旧condition_notes背书：当前来源的目标中心范围与旧自身附近/树人无视距离条件不一致，破坏的各子效果也未实测。 | 先核对加成围绕攻击目标计算的范围与施加者，再分别验证破坏禁用项；旧条件须经独立事实修订，不能自动宣布非影响。 |

### furion_sprout

发芽围绕目标位置造树并给范围视野；地形限制按U89保留，不能改成缠绕、束缚或全局树身份认证。

唯一直接scope为10级自然之怒基础伤害天赋+25→+30，API/KV对应furion_wrath_of_nature。不是发芽、自然感召或青森诅咒的参数变化；仍须分别检查旧条件与当前双期来源是否本已冲突。

直接命中的官方说明：

- `/heroes/15/talent_notes/0/note`：Level 10 Talent Wrath of Nature Base Damage increased from +25 to +30

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `b649f22596a67cd0c9a9`<br>grant_vision<br>context=base; scepter=false; shard=false | **scope_context_retained**：视野来自发芽树圈区域的来源说明，不等于已验证所有遮挡、夜间有效视距或隐形显形；造树与视野是不同事实。 | 核对视野提供者、区域与持续时段，独立检查遮挡和观察者视角，不从特效推导可见目标。 |
| `audit:furion_sprout:mobility_lock:base`<br>terrain<br>context=base; scepter=false; shard=false | **scope_context_retained**：U89将此行保留为造树地形机制；树圈可影响通路但不是必然缠绕或禁用所有位移，旧mobility_lock标识不改写历史裁定。 | 核对树圈生成、可通行缺口、砍树和穿树/位移例外，保留原terrain机制与旧ID。 |
| `be0d95543a57660db386`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：发芽可对单位或地面位置施放，单位目标归类不排除地面方式；旧命石回血/吃树分支不作为基础依据。 | 核对实际施放方式、有效目标及树圈中心，不由单位目标推导法术抵挡/反射结果。 |

### furion_teleportation

传送在施法完成后移动至目标位置；被打断不消耗魔法/冷却的原说明和缠绕禁用条件保留。

唯一直接scope为10级自然之怒基础伤害天赋+25→+30，API/KV对应furion_wrath_of_nature。不是发芽、自然感召或青森诅咒的参数变化；仍须分别检查旧条件与当前双期来源是否本已冲突。

直接命中的官方说明：

- `/heroes/15/talent_notes/0/note`：Level 10 Talent Wrath of Nature Base Damage increased from +25 to +30

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `560bfc401835405fb331`<br>self_mobility<br>context=base; scepter=false; shard=false | **scope_context_retained**：基础传送需完成施法；目的地双方可见特效不等于授予目的地视野。自然之怒天赋变化不直接改动传送，但不能由此证明实战抵达机会不变。 | 核对施法开始、打断或完成、缠绕状态和最终位置；特效可见与视野获取分别验证。 |

### kez_echo_slash

回音重斩属于长刀形态，直线范围内两次攻击附带短减速并毁树；智力改变施放资源，飞镖伤害变化属于另一技能。

直接scope含智力20→18及成长1.7→1.9，API/KV对应属性与魔法资源；整英雄另有kez_talon_toss伤害60/120/180/240→80/140/200/260和猛禽之舞中文补译。不能因本批武器技能对象未变认证形态循环、资源和连招结果不变。

直接命中的官方说明：

- `/heroes/37/hero_notes/0/note`：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`：Intelligence gain increased from 1.7 to 1.9

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `25abbff94fa02fd63f09`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：长刀形态的两次区域攻击有时间间隔，不能把一次施放算作所有目标两次必然命中；来源强调并非普通分裂攻击。 | 分别核对两次攻击时点、位置、命中与攻击效果，保留形态和资源条件。 |
| `12707a51acba6c7feef7`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：减速施加于实际受到对应斩击的目标且持续很短，不能等同整段技能间隔始终控制目标。 | 核对两次命中各自减速起止和刷新，结合目标移动而不只取标称范围。 |
| `173567d02a46d573f168`<br>tree_destroy<br>context=base; scepter=false; shard=false | **scope_context_retained**：斩击区域可以摧毁树木；形态、方向和有效区域仍需核对，不能用技能说明证明树ID映射。 | 核对两次斩击区域与树木消失事件，单独提供动态树及跨build身份依据。 |

### kez_falcon_rush

天隼冲击是双钗形态的追击状态，穿单位、突进与减速抗性各有持续条件；并不授予自由地形通行。

直接scope含智力20→18及成长1.7→1.9，API/KV对应属性与魔法资源；整英雄另有kez_talon_toss伤害60/120/180/240→80/140/200/260和猛禽之舞中文补译。不能因本批武器技能对象未变认证形态循环、资源和连招结果不变。

直接命中的官方说明：

- `/heroes/37/hero_notes/0/note`：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`：Intelligence gain increased from 1.7 to 1.9

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `311957e27ab488741475`<br>phased<br>context=base; scepter=false; shard=false | **scope_context_retained**：穿越单位属于激活追击状态，不能将其扩大为穿树、穿悬崖或无视所有碰撞。 | 核对状态生效/结束时的单位碰撞，地形通行另取证。 |
| `audit:kez_falcon_rush:self_mobility:base`<br>self_mobility<br>context=base; scepter=false; shard=false | **scope_context_retained**：追击在朝敌方单位攻击时冲向目标，建筑不适用；重复攻击的伤害/物品效能折减不能省略。 | 核对形态、激活状态、非建筑目标及追击轨迹，并区分普通移动与技能突进。 |
| `06a5de3d0fd2e0f5a126`<br>slow_resistance<br>context=base; scepter=false; shard=false | **scope_context_retained**：减速抗性仅在技能状态持续时提供；不是移速固定、免疫减速或永久被动。 | 核对状态内外受减速后的实际移速与抗性，保留持续时段。 |

### kez_grappling_claw

钩爪可选择单位或树木并牵引自身；命中单位的减速与抵达后攻击并非树木目标同样具备。

直接scope含智力20→18及成长1.7→1.9，API/KV对应属性与魔法资源；整英雄另有kez_talon_toss伤害60/120/180/240→80/140/200/260和猛禽之舞中文补译。不能因本批武器技能对象未变认证形态循环、资源和连招结果不变。

直接命中的官方说明：

- `/heroes/37/hero_notes/0/note`：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`：Intelligence gain increased from 1.7 to 1.9

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:kez_grappling_claw:self_mobility:base`<br>self_mobility<br>context=base; scepter=false; shard=false | **scope_context_retained**：钩爪命中目标后拉近自身，缠绕禁用条件保留；树木锚点和敌方单位锚点需要分开。 | 核对合法目标、钩爪到达、牵引轨迹及中断/缠绕，不以飞行特效替代位移事件。 |
| `169f4a2dd389208a7345`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：减速对被钩爪命中的敌方单位生效，不把树木锚点也视为受减速的单位；抵达攻击是后续事件。 | 核对碰撞目标类型、减速起止和牵引完成后的攻击，不混算目标与施法者状态。 |
| `c0b284d96d6c570035a7`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：原行支持单位目标模式，但同时存在树木目标模式；旧U31/U33目标相关边界不能借此被反射/抵挡结论覆盖。 | 分别核对敌方单位和树木选择规则，以及法术抵挡/反射的独立证据。 |

### kez_kazurai_katana

影武长刀依靠长刀攻击/技能施加流血；主动刺击、魔晶吸血与背后刺击眩晕各自保留条件。

直接scope含智力20→18及成长1.7→1.9，API/KV对应属性与魔法资源；整英雄另有kez_talon_toss伤害60/120/180/240→80/140/200/260和猛禽之舞中文补译。不能因本批武器技能对象未变认证形态循环、资源和连招结果不变。

直接命中的官方说明：

- `/heroes/37/hero_notes/0/note`：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`：Intelligence gain increased from 1.7 to 1.9

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `44ed9a73e019cca42fa1`<br>attack_modifier<br>context=base; scepter=false; shard=false | **scope_context_retained**：长刀攻击或指定技能施加可叠流血，不能把流血当普攻即时伤害或无条件覆盖双钗形态。 | 核对施加来源、流血层数、持续伤害与形态切换后状态延续。 |
| `audit:kez_kazurai_katana:bash:shard`<br>bash<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：原bash行只在魔晶后背面主动刺击触发眩晕的条件下成立，不是每次普攻都有概率击晕。 | 核对魔晶、主动刺击、背面角度及实际眩晕事件，区别基础流血。 |
| `dd1273dc9511ae6230fe`<br>lifesteal<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：魔晶主动刺击提供吸血，普通长刀流血不因该行获得吸血；非英雄相关回复折减与目标类型须保留。 | 核对魔晶、刺击命中、吸血来源和目标类别，独立计算伤害与回复。 |
| `audit:kez_kazurai_katana:root:base`<br>root<br>context=base; scepter=false; shard=false | **scope_context_retained**：主动刺击的缠绕限制目标移动和转身，不能把基础流血本身标为缠绕。 | 核对刺击期间目标移动/朝向限制、持续时段和免疫，不推广给全部攻击。 |
| `da5f323dc9657b012f01`<br>stun<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：眩晕要求魔晶且从目标背面刺击；背面角度与主动施放不能从简单命中事件省略。 | 核对施法时及命中时朝向、魔晶状态与控制起止。 |
| `dbe992d08f4750cf96d8`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：主动刺击以敌方单位为目标，基础攻击触发流血并不是同一单位目标施法动作。 | 核对主动施法目标与普通攻击事件，保留目标有效性及抵挡/反射的独立证据缺口。 |

### kez_ravens_veil

渡鸦之纱对自身提供驱散、隐身和移速，对附近敌方英雄施加标记与视野降低；旧命石延长隐身说明不作为基础证据。

直接scope含智力20→18及成长1.7→1.9，API/KV对应属性与魔法资源；整英雄另有kez_talon_toss伤害60/120/180/240→80/140/200/260和猛禽之舞中文补译。不能因本批武器技能对象未变认证形态循环、资源和连招结果不变。

直接命中的官方说明：

- `/heroes/37/hero_notes/0/note`：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`：Intelligence gain increased from 1.7 to 1.9

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `9928b3c2f681327327f3`<br>applies_basic_dispel<br>context=base; scepter=false; shard=false | **scope_context_retained**：弱驱散在自身施放时发生，不能把周围敌人的标记或视野降低理解成对敌驱散。 | 核对施放前后自身可弱驱散状态，排除强驱散或对敌驱散的越界归类。 |
| `ccddb7e2e265e98e6cbc`<br>haste<br>context=base; scepter=false; shard=false | **scope_context_retained**：移速加成属于渡鸦之纱自身状态，攻击/技能与状态结束条件须保留；不从隐身等同最大移速。 | 核对加速起止、攻击/施法解除及实际移速，排除旧命石延时分支。 |
| `f4d4cd9fba1b58888bef`<br>invisibility<br>context=base; scepter=false; shard=false | **scope_context_retained**：自身隐身有持续上限并被攻击或施法结束；烟雾对敌英雄的视野降低不是施法者对所有侦测免疫。 | 核对隐身状态、解除事件和反隐条件，保留命石残留排除。 |
| `ea6685531031a2fdfbb8`<br>reduce_vision<br>context=base; scepter=false; shard=false | **scope_context_retained**：附近敌方英雄被烟雾影响时视野降低，目标类型、范围及短持续时间不能省略，也不等于让其所有单位失明。 | 核对实际命中的敌方英雄、视距变化及持续时间，独立检查录像有效视野。 |

### kez_shodo_sai

双钗普通攻击的概率暴击、主动定向招架及攻击被标记目标的保证效果不同；招架不是全方向无条件减伤。

直接scope含智力20→18及成长1.7→1.9，API/KV对应属性与魔法资源；整英雄另有kez_talon_toss伤害60/120/180/240→80/140/200/260和猛禽之舞中文补译。不能因本批武器技能对象未变认证形态循环、资源和连招结果不变。

直接命中的官方说明：

- `/heroes/37/hero_notes/0/note`：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`：Intelligence gain increased from 1.7 to 1.9

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:kez_shodo_sai:attack_modifier:base`<br>attack_modifier<br>context=base; scepter=false; shard=false | **scope_context_retained**：攻击被标记目标与普通概率暴击构成不同分支，不能认为任何一次双钗攻击都带眩晕。 | 核对形态、标记来源与消耗、该次攻击实际触发的效果。 |
| `audit:kez_shodo_sai:bash:base`<br>bash<br>context=base; scepter=false; shard=false | **scope_context_retained**：原bash依据攻击标记目标触发的控制，须有有效标记；主动招架反制攻击者与后续攻击不是同一事件。 | 核对标记产生、攻击命中、标记消耗和控制起止，排除无标记攻击。 |
| `8b18a1eff9621f1f1a10`<br>critical<br>context=base; scepter=false; shard=false | **scope_context_retained**：普通攻击概率暴击与标记目标保证暴击分开，天赋/魔晶增强标记不替代基础条件。 | 核对标记与随机触发路径及暴击倍率，勿将一次成功触发推广为所有攻击保证暴击。 |
| `audit:kez_shodo_sai:damage_block:base`<br>damage_block<br>context=base; scepter=false; shard=false | **scope_context_retained**：主动招架只覆盖朝向扇区并伴随自身缴械/锁定朝向；不能据此认证背后攻击、法术或所有伤害均被挡。 | 核对朝向、攻击来源角度、招架时段和伤害类型，分别记录格挡与反制眩晕。 |
| `ff8f0c62748d6c1b064f`<br>stun<br>context=base; scepter=false; shard=false | **scope_context_retained**：招架敌方英雄攻击会反制眩晕并标记；之后攻击标记目标也有独立控制条件，不能混成恒定全体眩晕。 | 分别核对主动招架反制和标记消耗攻击的眩晕时点、目标与持续时间。 |

### kez_switch_weapons

切换长刀/双钗分别产生首击与移速收益；神杖刷新本技能冷却，与双语对另一形态技能冷却的不同措辞严格分开。

直接scope含智力20→18及成长1.7→1.9，API/KV对应属性与魔法资源；整英雄另有kez_talon_toss伤害60/120/180/240→80/140/200/260和猛禽之舞中文补译。不能因本批武器技能对象未变认证形态循环、资源和连招结果不变。

直接命中的官方说明：

- `/heroes/37/hero_notes/0/note`：Base Intelligence decreased from 20 to 18
- `/heroes/37/hero_notes/1/note`：Intelligence gain increased from 1.7 to 1.9

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:kez_switch_weapons:attack_modifier:base`<br>attack_modifier<br>context=base; scepter=false; shard=false | **scope_context_retained**：切入长刀后的首次长刀攻击或技能有额外伤害，不能把双钗短移速或所有后续攻击都视为同一攻击强化。 | 核对切换方向、首次攻击/技能标记和消耗，区别后续攻击；共享冷却及神杖刷新另行验证。 |
| `5f393d1493d438a4c004`<br>cooldown_reset<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：神杖说明最后一句支持施放武器技能后刷新“切换武器自身”冷却；英文与中文对另一形态技能已有冷却的句子存在边界差异，本行不认证后者。 | 核对神杖下武器技能施放与切换武器冷却归零；另一形态技能免进冷却/结束冷却须另建对照证据。 |
| `11cc63c3995ae3f35781`<br>haste<br>context=base; scepter=false; shard=false | **scope_context_retained**：切入双钗后的短时间自身移速收益与切入长刀的首击收益不同；不是任意切换持续加速。 | 核对切换方向、增益起止及重复切换刷新，区分基础效果与神杖冷却循环。 |

### lina_dragon_slave

龙破斩是沿方向传播的范围伤害；英文“channels breath”叙述不是持续施法能力的单独证据。

直接scope含力量20→21及敏捷成长2.4→2.6，API/KV对应英雄属性；整英雄另有lina_flame_cloak魔抗35→40、持续7→8。英雄存活、攻击时机和其他技能状态会影响施法机会，不能归入本批基础伤害或控制参数。

直接命中的官方说明：

- `/heroes/5/hero_notes/0/note`：Base Strength increased from 20 to 21
- `/heroes/5/hero_notes/1/note`：Agility gain increased from 2.4 to 2.6

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:lina_dragon_slave:aoe_damage:base`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：火焰波沿路径命中敌人，区域伤害不等于单位目标法术；来源 notes 的抵挡/反射说明保留但不替代实测。 | 核对波路径、宽度、速度与实际命中；勿从描述中的channel词新增持续施法标签。 |

### lina_fiery_soul

炽魂由技能命中敌人获得攻速/移速叠层，物品不触发；英雄属性及腾焰斗篷神杖技能变化可能改变战斗机会。

直接scope含力量20→21及敏捷成长2.4→2.6，API/KV对应英雄属性；整英雄另有lina_flame_cloak魔抗35→40、持续7→8。英雄存活、攻击时机和其他技能状态会影响施法机会，不能归入本批基础伤害或控制参数。

直接命中的官方说明：

- `/heroes/5/hero_notes/0/note`：Base Strength increased from 20 to 21
- `/heroes/5/hero_notes/1/note`：Agility gain increased from 2.4 to 2.6

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `11147bbb88e19fa33bfd`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：IsBreakable支持历史可破坏行，但没有本技能详细破坏说明；不能把战意的“保留旧层”规则直接借给炽魂。 | 分别核对破坏中新层生成、已有层加成和刷新，按U44保留逐子效果缺口。 |
| `badd66edf937df62d485`<br>haste<br>context=base; scepter=false; shard=false | **scope_context_retained**：移速依赖技能命中敌人形成的炽魂层数和持续时间，施放但未命中或使用物品不能直接计层。 | 核对技能命中、层数上限与刷新，再区分英雄属性/其他技能变化造成的输出机会差异。 |

### lina_laguna_blade

神灭斩基础是敌方单位目标；魔晶带来炽魂层数的说明不改变本行基础条件，残留命石重复文字不单独作证。

直接scope含力量20→21及敏捷成长2.4→2.6，API/KV对应英雄属性；整英雄另有lina_flame_cloak魔抗35→40、持续7→8。英雄存活、攻击时机和其他技能状态会影响施法机会，不能归入本批基础伤害或控制参数。

直接命中的官方说明：

- `/heroes/5/hero_notes/0/note`：Base Strength increased from 20 to 21
- `/heroes/5/hero_notes/1/note`：Agility gain increased from 2.4 to 2.6

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `1dfaf50342974337f410`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：目标选择与短延迟后伤害生效分开；目标可能在延迟期间获得规避条件。基础单位目标行不要求魔晶。 | 核对目标有效性、伤害延迟、免疫/规避和反射抵挡，魔晶额外炽魂另记录。 |

### lina_light_strike_array

光击阵是延迟生效的地面区域，伤害、眩晕与毁树须在相同事件中分别核对。

直接scope含力量20→21及敏捷成长2.4→2.6，API/KV对应英雄属性；整英雄另有lina_flame_cloak魔抗35→40、持续7→8。英雄存活、攻击时机和其他技能状态会影响施法机会，不能归入本批基础伤害或控制参数。

直接命中的官方说明：

- `/heroes/5/hero_notes/0/note`：Base Strength increased from 20 to 21
- `/heroes/5/hero_notes/1/note`：Agility gain increased from 2.4 to 2.6

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `dc839d2ee81cc1e65faa`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：延迟后区域爆发伤害不保证施放时位于范围内的单位最终命中；英雄力量与敏捷变化不是本体伤害值变动。 | 核对施放点、延迟、最终命中和伤害事件，保留实际区域覆盖缺口。 |
| `02424320a1d2b74bf02d`<br>stun<br>context=base; scepter=false; shard=false | **scope_context_retained**：眩晕由延迟完成时区域命中触发，不是选择单位即控制；免疫和目标移动仍影响结果。 | 核对目标在生效时位置、控制状态与持续时间，分离施法阶段。 |
| `432e679a53604a702dbd`<br>tree_destroy<br>context=base; scepter=false; shard=false | **scope_context_retained**：区域内毁树属于来源所述基础效果；不验证树实体编号与原生树ID，也不自动包含范围外树。 | 核对爆发时实际消失树木及空间范围，保持跨build树身份门禁。 |

### meepo_earthbind

地之束缚的区域缠绕说明一致，但对已隐身单位的适用范围中英冲突原本已被condition_notes指出，不能用两期文本相同消除。

直接scope含基础移速310→305、敏捷成长2.1→2.0；整英雄另有分则能成经验惩罚时间5→10及搬运/投掷中文补译。不能把主英雄属性对所有分身/幻象的继承视为已证，地形位置、攻击触发和各单位施法状态分别保留。

直接命中的官方说明：

- `/heroes/25/hero_notes/0/note`：Base Movement Speed decreased from 310 to 305
- `/heroes/25/hero_notes/1/note`：Agility gain decreased from 2.1 to 2.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `c132dab816eba978aa98`<br>reveal<br>context=base; scepter=false; shard=false | **evidence_gap_retained**：旧行只以中文支持“受束缚后进入隐身可显形”；英文“Affects invisible units”与中文“不能作用于已经隐身单位”冲突仍在，不能扩成所有隐身状态均可命中显形。 | 分别核对先中网后隐身与先隐身后落网，记录是否命中、是否显形和视野来源；保留原双语冲突。 |
| `1d51343a9e137b10321d`<br>root<br>context=base; scepter=false; shard=false | **scope_context_retained**：原缠绕针对落点附近有效敌方单位，排除减益免疫和肉山；显形争议不能被当作缠绕已覆盖所有隐身目标。 | 核对目标状态、落点范围、缠绕起止及免疫，对已隐身目标单独保留争议。 |

### meepo_geomancy

地卜术按各米波所处环境给树旁回复、陆地移速、水中攻击减速，并有共享/叠加语境；属性与分身经验惩罚变化不能省略。

直接scope含基础移速310→305、敏捷成长2.1→2.0；整英雄另有分则能成经验惩罚时间5→10及搬运/投掷中文补译。不能把主英雄属性对所有分身/幻象的继承视为已证，地形位置、攻击触发和各单位施法状态分别保留。

直接命中的官方说明：

- `/heroes/25/hero_notes/0/note`：Base Movement Speed decreased from 310 to 305
- `/heroes/25/hero_notes/1/note`：Agility gain decreased from 2.1 to 2.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:meepo_geomancy:attack_modifier:base`<br>attack_modifier<br>context=base; scepter=false; shard=false | **scope_context_retained**：水中环境的攻击减速是攻击效果分支，树旁回复与陆地移速不属于同一触发；各分身环境共享不等于所有单位继承。 | 核对攻击者所处地形、分身身份、命中与减速施加，并独立核对共享规则。 |
| `40fda798b5ac344fc362`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：可破坏字段保留，但未证明树旁回复、陆地加速和水中攻击减速各自如何被破坏或在分身间传播。 | 按U44分别核对各环境子效果及主身/分身破坏状态，不从统一字段推全效果结论。 |
| `4ca362a8405b4c4e9335`<br>healing<br>context=base; scepter=false; shard=false | **scope_context_retained**：树旁持续生命回复是环境加成，非攻击瞬间治疗；范围与各米波位置关系不能省略，也不验证树ID。 | 核对附近树木、距离、主身/分身的回复变化及离开范围后的状态。 |
| `e85629c71ad13e8f7bfe`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：攻击减速要求对应水中环境与有效攻击，不能当作全时全图光环；基础移动速度下调可能改变接近/攻击机会。 | 核对攻击者地形、命中目标、减速持续及叠层/共享条件。 |

### meepo_petrify

掘地的实际旧condition是神杖，尽管一条历史ID带shard后缀；本次按原condition保留，不能按ID文字重写条件。

直接scope含基础移速310→305、敏捷成长2.1→2.0；整英雄另有分则能成经验惩罚时间5→10及搬运/投掷中文补译。不能把主英雄属性对所有分身/幻象的继承视为已证，地形位置、攻击触发和各单位施法状态分别保留。

直接命中的官方说明：

- `/heroes/25/hero_notes/0/note`：Base Movement Speed decreased from 310 to 305
- `/heroes/25/hero_notes/1/note`：Agility gain decreased from 2.1 to 2.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `1ded141b4ca97ab1b964`<br>applies_basic_dispel<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：需要神杖，施放掘地时对自身施加弱驱散；缠绕禁用与4秒遁地过程保留，不泛化为任意时刻解控。 | 核对神杖、缠绕限制、施放时弱驱散及控制剩余项。 |
| `audit:meepo_petrify:healing:shard`<br>healing<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：历史ID后缀shard不改变requires_scepter=true；回复在掘地持续期间发生，不是瞬间回复全部生命。 | 核对神杖授予、遁地持续过程与逐时回复量，保留历史ID而不误标魔晶条件。 |
| `4d75fdf84cc7416548d4`<br>invulnerable_untargetable<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：神杖遁地期间自身无敌且不可选中，持续时段与进入/退出过程不可省略；其他米波不因本行自动获得同状态。 | 核对实际施法单位身份、状态边界与退出后可选中性，分别记录主身和分身。 |

### meepo_poof

忽悠经施法后移向另一个米波/自身或可用幻象，在起点与终点造成范围伤害；描述中的channeling不自动新增持续施法标签。

直接scope含基础移速310→305、敏捷成长2.1→2.0；整英雄另有分则能成经验惩罚时间5→10及搬运/投掷中文补译。不能把主英雄属性对所有分身/幻象的继承视为已证，地形位置、攻击触发和各单位施法状态分别保留。

直接命中的官方说明：

- `/heroes/25/hero_notes/0/note`：Base Movement Speed decreased from 310 to 305
- `/heroes/25/hero_notes/1/note`：Agility gain decreased from 2.1 to 2.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `2fa6587ff4230cfa24c1`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：伤害分别发生于离开与到达区域，两个位置、目标集合与时点可能不同；不能将全体米波同时忽悠当单次保证双倍伤害。 | 核对每个施法单位的起终点、施法完成与各次命中，保留分身经验和站位上下文。 |
| `f3308f6ea0d8cb0aa5ca`<br>self_mobility<br>context=base; scepter=false; shard=false | **scope_context_retained**：位移要求施法完成和有效目的目标，支持自身/其他米波/幻象的原说明保留；多样施法批量命令不证明分身状态自动完全一致。 | 核对施法单位、目标身份、完成/中断和最终坐标；不把普通施法时间按描述词误标为持续施法。 |

### meepo_ransack

洗劫按攻击盗取固定生命并回复其他米波，对非英雄效果折减；不是按攻击伤害百分比吸血。

直接scope含基础移速310→305、敏捷成长2.1→2.0；整英雄另有分则能成经验惩罚时间5→10及搬运/投掷中文补译。不能把主英雄属性对所有分身/幻象的继承视为已证，地形位置、攻击触发和各单位施法状态分别保留。

直接命中的官方说明：

- `/heroes/25/hero_notes/0/note`：Base Movement Speed decreased from 310 to 305
- `/heroes/25/hero_notes/1/note`：Agility gain decreased from 2.1 to 2.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:meepo_ransack:attack_modifier:base`<br>attack_modifier<br>context=base; scepter=false; shard=false | **scope_context_retained**：攻击命中触发生命盗取，施加者、目标类别和其他米波获得回复的关系必须保留；不是单独施放技能。 | 核对每次攻击、目标英雄/非英雄类型及对应生命变化。 |
| `0861ae154e50f0f3202e`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：IsBreakable字段支持历史条目，但未实测攻击者破坏如何影响其盗取及其他米波的回复接收。 | 按U44分别核对主身/分身的破坏状态、盗取触发与远端回复，不推断统一开关传播。 |
| `309bd56fa1ca2113a91b`<br>healing<br>context=base; scepter=false; shard=false | **scope_context_retained**：其他米波按盗取量回复，回复与攻击者本体受益不能混写；非英雄折减及回复增幅相关说明保留。 | 核对攻击者与每个接收回复的米波身份、盗取量和回复量，区别攻击频率变化。 |
| `audit:meepo_ransack:lifesteal:base`<br>lifesteal<br>context=base; scepter=false; shard=false | **scope_context_retained**：保留旧lifesteal归类，但来源是固定生命盗取而非攻击伤害百分比；敏捷成长变化可改变触发频率，不直接改变单次固定值。 | 核对单次盗取数值、非英雄折减及实际攻击次数，避免用通用百分比吸血公式套算。 |

### shredder_chakram

锯齿飞轮有飞出/返回路径伤害与停留区域伤害、按缺失生命比例减速和毁树；本次官方英雄说明实为活性护甲未命中攻击叠层变化。

官方hero note实际是活性护甲触发变化：因闪避、致盲或高坡未命中的攻击现在仍叠层。整英雄双语API新增此note，完整KV无字面变化；对象是shredder_reactive_armor，不是本批六技能。本体未变仍不能认证生存/施法机会与联动收益不变。

直接命中的官方说明：

- `/heroes/31/hero_notes/0/note`：Attacks that miss Timbersaw (due to evasion, blindness, or uphill disadvantage) now provide Reactive Armor stacks

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `c8b92d47570408bbaf1f`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：路径经过与停留区域持续伤害是不同阶段；飞轮存在时自身不能攻击且耗魔，不能把区域存续视为无限制。 | 核对各阶段命中、魔法耗尽/距离导致返回和持续伤害时段，另保留活性护甲生存变化。 |
| `audit:shredder_chakram:ground_zone:base`<br>ground_zone<br>context=base; scepter=false; shard=false | **scope_context_retained**：停留的飞轮形成持续区域，但耗魔、施法者距离和返回命令会终止；轨迹段不等同静止地面区域。 | 核对飞轮中心、停留阶段、返回触发和目标进出。 |
| `c28be5be630ea02530f5`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：减速随目标缺失生命值比例变化，不是所有目标固定同一比例；目标血量时序不可省略。 | 核对目标缺失生命、减速结算时刻及区域停留，避免用常量代替动态关系。 |
| `79c49751d5a13002f9e5`<br>tree_destroy<br>context=base; scepter=false; shard=false | **scope_context_retained**：飞轮可破坏路径及作用区域相关树木；源说明不证明每个录像树ID或所有阶段同样覆盖。 | 按飞出/停留/返回阶段核对实际毁树事件及身份，保留树映射门禁。 |

### shredder_exposure_therapy

暴露疗法靠毁树返还魔法，与活性护甲的受攻击叠层是两套触发；天赋额外生命收益不能冒充基础回复。

官方hero note实际是活性护甲触发变化：因闪避、致盲或高坡未命中的攻击现在仍叠层。整英雄双语API新增此note，完整KV无字面变化；对象是shredder_reactive_armor，不是本批六技能。本体未变仍不能认证生存/施法机会与联动收益不变。

直接命中的官方说明：

- `/heroes/31/hero_notes/0/note`：Attacks that miss Timbersaw (due to evasion, blindness, or uphill disadvantage) now provide Reactive Armor stacks

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `4838c3ce00b15dceaaec`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：IsBreakable字段未提供细分说明；不能直接断言破坏禁用所有毁树魔法收益或天赋生命分支。 | 按U44分别核对毁树触发、等级相关返魔和天赋分支的破坏行为。 |
| `de5d04076add77f8f92a`<br>mana_gain<br>context=base; scepter=false; shard=false | **scope_context_retained**：魔法收益要求伐木机摧毁树木，按等级相关量计算；不是活性护甲叠层或站在树旁就回魔。 | 核对毁树归因、树数、等级及魔法变化，保持6993树身份未认证边界。 |

### shredder_flamethrower

喷火装置须魔晶，前方区域使敌人持续受伤和减速；对建筑伤害折减不等于建筑也受到相同移动减速。

官方hero note实际是活性护甲触发变化：因闪避、致盲或高坡未命中的攻击现在仍叠层。整英雄双语API新增此note，完整KV无字面变化；对象是shredder_reactive_armor，不是本批六技能。本体未变仍不能认证生存/施法机会与联动收益不变。

直接命中的官方说明：

- `/heroes/31/hero_notes/0/note`：Attacks that miss Timbersaw (due to evasion, blindness, or uphill disadvantage) now provide Reactive Armor stacks

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `a1a38a9a20591ba95107`<br>slow<br>context=base; scepter=false; shard=true | **scope_context_retained**：原context=base但requires_shard=true须保留；减速作用于被前方火焰命中的有效敌人，不能因为建筑可受伤就证明建筑可减速。 | 核对魔晶、朝向、目标类型、命中及减速起止，不把context文字覆盖真实升级条件。 |

### shredder_timber_chain

伐木锯链以首个命中树木为锚牵引自身并伤害路径敌人；旧terrain_walk行只引牵引文字，尚不足以独立证明地形通行范围。

官方hero note实际是活性护甲触发变化：因闪避、致盲或高坡未命中的攻击现在仍叠层。整英雄双语API新增此note，完整KV无字面变化；对象是shredder_reactive_armor，不是本批六技能。本体未变仍不能认证生存/施法机会与联动收益不变。

直接命中的官方说明：

- `/heroes/31/hero_notes/0/note`：Attacks that miss Timbersaw (due to evasion, blindness, or uphill disadvantage) now provide Reactive Armor stacks

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `20258400b88249d79608`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：伤害针对牵引过程中路径上的敌人，须锯链命中树木并实际移动；不会因施放方向上有敌人就保证伤害。 | 核对首棵锚点树、牵引轨迹和碰到的敌方单位，排除旧命石碎木额外伤害分支。 |
| `audit:shredder_timber_chain:self_mobility:base`<br>self_mobility<br>context=base; scepter=false; shard=false | **scope_context_retained**：锯链命中第一棵树后牵引自己，缠绕禁用条件保留；树被破坏或锚点无效的结果不能由文本未变确定。 | 核对树锚点、命中时刻、位移及中断，独立确认树实体和原生ID。 |
| `audit:shredder_timber_chain:terrain_walk:base`<br>terrain_walk<br>context=base; scepter=false; shard=false | **evidence_gap_retained**：旧quote仅说明“拉向树木”和路径伤害，没有直接说明可穿越哪些地形；不能把一次牵引位移认证为自由地形行走。旧行保留为证据缺口。 | 以独立地形/碰撞证据核对悬崖、树木、建筑等通行限制，再评估此标签条件；不自动删除或升级旧事实。 |

### shredder_whirling_death

死亡旋风对附近敌人伤害并砍树，英雄属性削减和每树额外伤害各有条件；活性护甲更新属于另一触发机制。

官方hero note实际是活性护甲触发变化：因闪避、致盲或高坡未命中的攻击现在仍叠层。整英雄双语API新增此note，完整KV无字面变化；对象是shredder_reactive_armor，不是本批六技能。本体未变仍不能认证生存/施法机会与联动收益不变。

直接命中的官方说明：

- `/heroes/31/hero_notes/0/note`：Attacks that miss Timbersaw (due to evasion, blindness, or uphill disadvantage) now provide Reactive Armor stacks

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `b451395e3385a60c88fb`<br>aoe_damage<br>context=base; scepter=false; shard=false | **scope_context_retained**：范围基础伤害、毁树附加伤害及敌方英雄属性削减不是同一个量；万能英雄比例也不能从单一固定属性扣减推导。 | 核对命中目标类型、英雄属性类别和实际砍树数，分开记录各伤害/属性事件。 |
| `5b55a6c0c7d2abf882d3`<br>tree_destroy<br>context=base; scepter=false; shard=false | **scope_context_retained**：旋风附近毁树是原基础效果，砍树数量可影响后续伤害与暴露疗法返魔；本体未变不证明联动收益不变。 | 核对区域内真实毁树数、归因和返魔/附加伤害，保留树身份与几何覆盖缺口。 |

### skeleton_king_hellfire_blast

冥火爆击先造成控制和伤害，再有持续伤害/减速；敏捷成长与白骨护卫耗魔变化为英雄上下文。

直接scope为敏捷成长1.7→1.5；整英雄还记录skeleton_king_bone_guard耗魔70/80/90/100→70/85/100/115。不能把主动白骨护卫耗魔转给重生死亡召唤，也不能认证攻击触发、吸血或冥魂持续收益不受属性改变影响。

直接命中的官方说明：

- `/heroes/12/hero_notes/0/note`：Agility gain decreased from 1.7 to 1.5

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `972aac35756cd90267d2`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：减速属于命中后的效果阶段，不能替代初始眩晕，也不能根据白骨护卫耗魔改写本技能减速数值。 | 核对投射物命中、眩晕后减速时段和持续伤害，保留目标有效性。 |
| `9f4bb59cdb550482e25b`<br>stun<br>context=base; scepter=false; shard=false | **scope_context_retained**：初始命中造成眩晕，后续减速阶段不等同持续眩晕；免疫、抵挡和躲避需独立核对。 | 核对有效命中和眩晕起止，区分投射物飞行与控制生效。 |
| `65dc0f5c5bd928813839`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：冥火爆击以敌方单位为目标，附带阶段不改变其施法类型；基础单位目标不证明所有目标状态可用。 | 核对目标选择、投射物到达与抵挡/反射，不把敏捷成长变化误认为法术类型变化。 |

### skeleton_king_mortal_strike

本命一击基础是冷却式暴击，魔晶攻击诅咒是另一分支。U51对critical分类的历史决定必须保留，不能按概率暴击定义自动推翻。

直接scope为敏捷成长1.7→1.5；整英雄还记录skeleton_king_bone_guard耗魔70/80/90/100→70/85/100/115。不能把主动白骨护卫耗魔转给重生死亡召唤，也不能认证攻击触发、吸血或冥魂持续收益不受属性改变影响。

直接命中的官方说明：

- `/heroes/12/hero_notes/0/note`：Agility gain decreased from 1.7 to 1.5

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:skeleton_king_mortal_strike:attack_modifier:shard`<br>attack_modifier<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：须魔晶，攻击诅咒在延迟后造成额外纯粹伤害并有与吸血灵魂吸血的说明；基础暴击不是该诅咒。 | 核对魔晶、诅咒施加/到期伤害及吸血归因，区分敏捷变化影响的攻击次数。 |
| `eb685d12e121ce8f5955`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：可破坏字段存在，但没有明确基础冷却暴击与魔晶诅咒各自禁用条件；不推断所有子效果统一关闭。 | 按U44分别验证基础暴击可用性、冷却及魔晶诅咒在破坏下的行为。 |
| `5771c7a201888f104de7`<br>critical<br>context=base; scepter=false; shard=false | **scope_context_retained**：旧quote曾指出冷却式攻击不符合概率式定义，但U51已保留critical分类；本次保留此历史裁定与定义边界，不当成7.42a新批准。 | 核对冷却就绪时的暴击攻击与冷却中普通攻击，说明其冷却制而非随机概率制，若改词表需另行决策。 |

### skeleton_king_reincarnation

重生须死亡时满足技能冷却与资源条件；死亡附近减速和召骷髅是独立结果，不能由旧命石重复文字替代当前基础说明。

直接scope为敏捷成长1.7→1.5；整英雄还记录skeleton_king_bone_guard耗魔70/80/90/100→70/85/100/115。不能把主动白骨护卫耗魔转给重生死亡召唤，也不能认证攻击触发、吸血或冥魂持续收益不受属性改变影响。

直接命中的官方说明：

- `/heroes/12/hero_notes/0/note`：Agility gain decreased from 1.7 to 1.5

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `a97f1e72583304de73c2`<br>respawn<br>context=base; scepter=false; shard=false | **scope_context_retained**：死亡后重生恢复生命与魔法，冷却/魔法条件及先于不朽盾的原说明保留；冥魂形态后的死亡并非又一次可重生。 | 核对真实死亡、资源、冷却、不朽盾优先级与复活事件，区分延迟死亡的冥魂形态。 |
| `01240ff80c81a3d608bf`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：死亡触发对附近敌人的减速有范围与时段，不能认为地图上所有敌人或任何复活事件都触发。 | 核对死亡位置、范围内目标与减速起止，分别处理是否实际触发重生。 |
| `audit:skeleton_king_reincarnation:summons:base`<br>summons<br>context=base; scepter=false; shard=false | **scope_context_retained**：当前基础文字和KV支持死亡附近敌方英雄相关骷髅生成；旧命石重复或诅咒刷新分支不作为额外依据。 | 核对敌方英雄数量、生成的骷髅身份/数量及召唤触发，区分主动白骨护卫技能。 |

### skeleton_king_vampiric_spirit

吸血灵魂的自身吸血、自身延迟死亡、神杖友方英雄冥魂光环与复活计时调整各有独立条件；不能把冥魂形态当第二次重生。

直接scope为敏捷成长1.7→1.5；整英雄还记录skeleton_king_bone_guard耗魔70/80/90/100→70/85/100/115。不能把主动白骨护卫耗魔转给重生死亡召唤，也不能认证攻击触发、吸血或冥魂持续收益不受属性改变影响。

直接命中的官方说明：

- `/heroes/12/hero_notes/0/note`：Agility gain decreased from 1.7 to 1.5

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `02703e2af6711eef5ff1`<br>aura<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：神杖才将范围内友方英雄纳入冥魂效果，基础自身被动不是对所有友军持续吸血光环。 | 核对神杖、友方英雄、范围及死亡时状态，排除非英雄与无神杖情形。 |
| `882b94363f9138001953`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：当前说明明确破坏禁用被动吸血，不禁用冥魂形态；不能从IsBreakable将延迟死亡与友军神杖效果一起关掉。 | 分别核对破坏下攻击吸血、自身死亡转形态及神杖友军事件，保持逐子效果边界。 |
| `audit:skeleton_king_vampiric_spirit:death_prevention:base`<br>death_prevention<br>context=base; scepter=false; shard=false | **scope_context_retained**：自身本应死亡时转冥魂，持续结束仍会死亡；触发重生的死亡不进入此分支，也不能在冥魂后再重生。 | 核对重生可用状态、转形态和最终死亡，保留击杀归属与延迟死亡区别。 |
| `audit:skeleton_king_vampiric_spirit:death_prevention:scepter`<br>death_prevention<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：须神杖，范围内友方英雄致死后转冥魂；这是延迟死亡，不是所有友军永久免死或额外复活。 | 核对神杖光环范围、友方英雄致死、冥魂时长与最终死亡。 |
| `8870dd6483a9a588d574`<br>haste<br>context=base; scepter=false; shard=false | **scope_context_retained**：自身冥魂形态提供移速/攻击速度收益；旧quote含友方描述不消除本行基础条件，友军获得须另有神杖。 | 核对自身冥魂状态、移速加成与结束，神杖友军另建同条件观察。 |
| `b9bf6111d67cf582544a`<br>lifesteal<br>context=base; scepter=false; shard=false | **scope_context_retained**：基础被动攻击吸血按自身攻击与等级相关比例触发，破坏禁用该部分；冥魂光环不是基础给全队吸血。 | 核对攻击伤害、吸血量、等级和破坏状态，区分魔晶诅咒的额外吸血链。 |
| `b0c848b87a3cac881932`<br>respawn<br>context=base; scepter=false; shard=false | **scope_context_retained**：U65旧裁定支持冥魂持续时间抵扣复活计时，而不是冥魂结束立即复活；不能改写为重生技能效果。 | 核对致死时复活计时、冥魂持续和最终剩余计时，保留U65历史依据但不新增目标批准。 |
| `audit:skeleton_king_vampiric_spirit:terrain_walk:base`<br>terrain_walk<br>context=base; scepter=false; shard=false | **scope_context_retained**：自由路径属于自身冥魂形态，不能推到平时移动或所有位移技能。 | 核对自身形态时段内实际树木/地形通行与状态结束后的限制。 |
| `audit:skeleton_king_vampiric_spirit:terrain_walk:scepter`<br>terrain_walk<br>context=scepter_upgrade; scepter=true; shard=false | **scope_context_retained**：神杖范围内友方英雄转冥魂后取得对应自由路径；需同时满足升级、友方英雄与死亡转形态。 | 核对神杖来源、受益者和形态期间地形移动，排除无神杖友军。 |

### visage_grave_chill

黄泉颤抖降低目标移速/攻速并给自身和附近佣兽加成；增益与减益独立驱散，不能把“等量”理解成实际数值永远守恒。

直接scope为智力成长2.9→2.6及每级伤害成长3.1→3.0；后者为官方派生说明，不伪称独立API成长字段全覆盖。整英雄另有visage_silent_as_the_grave冷却45.75−0.75/级→45.5−0.5/级，不把其API首值下降误说成各级变快；本批英雄能力与佣兽能力对象必须区分。

直接命中的官方说明：

- `/heroes/27/hero_notes/0/note`：Intelligence gain decreased from 2.9 to 2.6
- `/heroes/27/hero_notes/1/note`：Damage gain per level decreased from 3.1 to 3.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `audit:visage_grave_chill:attack_slow:base`<br>attack_slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：攻速降低作用于被命中的目标，自己和附近佣兽的攻速提升是独立增益；一方驱散不保证另一方消失。 | 核对目标攻击速度减益、驱散及持续时段，独立记录受益单位增益。 |
| `87c46b19f97932cbfa7c`<br>haste<br>context=base; scepter=false; shard=false | **scope_context_retained**：移速提升给自身及范围内佣兽；来源明确增益不取决于目标最终损失量且分别驱散，不能把旧“等量”当守恒公式。 | 核对自身/佣兽范围、增益施加与驱散，分别测目标减速和己方加速。 |
| `audit:visage_grave_chill:slow:base`<br>slow<br>context=base; scepter=false; shard=false | **scope_context_retained**：减速只属于目标所受减益，不等于对范围内所有敌人施加光环；与攻速降低和佣兽增益须分开。 | 核对有效目标、减速值和单独驱散，不用英雄智力成长变化改写本体参数。 |
| `f55e17f0341a3ff58ca7`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：原技能对敌方单位施放，同时将收益分给自身/附近佣兽；不能将受益佣兽当作施法目标。 | 核对初始目标、有效命中及范围内受益者，保留抵挡/反射独立核验。 |

### visage_gravekeepers_cloak

基础斗篷层数减伤及佣兽范围共享、魔晶英雄石像形态不同；旧两行quote把0.8/1.0/1.2截断成“2”或“0.”，必须保留证据缺口。

直接scope为智力成长2.9→2.6及每级伤害成长3.1→3.0；后者为官方派生说明，不伪称独立API成长字段全覆盖。整英雄另有visage_silent_as_the_grave冷却45.75−0.75/级→45.5−0.5/级，不把其API首值下降误说成各级变快；本批英雄能力与佣兽能力对象必须区分。

直接命中的官方说明：

- `/heroes/27/hero_notes/0/note`：Intelligence gain decreased from 2.9 to 2.6
- `/heroes/27/hero_notes/1/note`：Damage gain per level decreased from 3.1 to 3.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `de2d7534a58e1187c3da`<br>aoe_damage<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：须魔晶，维萨吉自身石像主动对周围375区域造成60/100/140伤害；不是被动斗篷受到伤害就自动造成范围伤害。 | 核对魔晶、主动施放主体、落地/生效时点及周围受击者，区别佣兽石像技能。 |
| `audit:visage_gravekeepers_cloak:aura:base`<br>aura<br>context=base; scepter=false; shard=false | **scope_context_retained**：基础斗篷按维萨吉现有层数保护范围内佣兽，受益对象是佣兽而非所有友军；层数和距离不可省略。 | 核对施法者层数、佣兽身份/距离与共享减伤，勿将英雄属性变化自动继承给佣兽。 |
| `5c18a6d7c8c88dd645f7`<br>break_sensitive<br>context=base; scepter=false; shard=false | **scope_context_retained**：当前双语明确破坏阻止获得新层数，但现有层数加成不失效；这不等于魔晶主动也被禁用。 | 分别核对旧层保留、新层恢复与魔晶主动施放，维持逐子效果边界。 |
| `a21820793ab04c0c5693`<br>damage_block<br>context=base; scepter=false; shard=false | **scope_context_retained**：斗篷按层数降低伤害，并在足够的玩家来源非自身伤害后失层；不是固定格挡任何伤害或无敌。 | 核对来源归属、最小伤害阈值、层数消耗/恢复及佣兽共享，不把文本barrier等同所有护盾机制。 |
| `audit:visage_gravekeepers_cloak:healing:shard`<br>healing<br>context=shard_upgrade; scepter=false; shard=true | **scope_context_retained**：魔晶英雄石像主动最多恢复指定生命比例，回复与6秒无敌共同出现但不是被动斗篷常驻治疗。 | 核对魔晶、主动状态、回复时序与上限，区别佣兽石像的快速回复。 |
| `05921c9c09b217617525`<br>invulnerable_untargetable<br>context=shard_upgrade; scepter=false; shard=true | **evidence_gap_retained**：魔晶当前完整说明支持英雄石像6秒无敌，但旧quote中的“2秒眩晕”是截断片段，不能当完整等级值；该说明也不能额外证明所有不可选中语义。 | 保留旧引文并补录完整0.8/1.0/1.2眩晕、6秒无敌原文，再独立核对无敌与可选中性，不自动改历史quote。 |
| `3aad7e260bbcd819d402`<br>stun<br>context=shard_upgrade; scepter=false; shard=true | **evidence_gap_retained**：魔晶英雄石像对周围目标眩晕；两期完整来源为0.8/1.0/1.2秒，旧quote“2秒”/“for 0.”截断，不能据其认证当前时长。 | 用完整原文与实际等级/主动事件核对眩晕持续时间，保留旧quote冲突并另走事实修订。 |

### visage_soul_assumption

灵魂超度选择敌方目标释放积攒伤害，附近英雄受伤形成能量有来源和阈值限制；旧命石金币分支不作为基础证据。

直接scope为智力成长2.9→2.6及每级伤害成长3.1→3.0；后者为官方派生说明，不伪称独立API成长字段全覆盖。整英雄另有visage_silent_as_the_grave冷却45.75−0.75/级→45.5−0.5/级，不把其API首值下降误说成各级变快；本批英雄能力与佣兽能力对象必须区分。

直接命中的官方说明：

- `/heroes/27/hero_notes/0/note`：Intelligence gain decreased from 2.9 to 2.6
- `/heroes/27/hero_notes/1/note`：Damage gain per level decreased from 3.1 to 3.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `ec2558966ed94a656186`<br>unit_target_spell<br>context=base; scepter=false; shard=false | **scope_context_retained**：基础单位目标法术的能量来自符合条件的附近英雄伤害；自身伤害、灵魂超度自身伤害及不合阈值事件不能随意计入。 | 核对目标选择、能量层数来源/时窗和发射命中，区分英雄伤害成长与本技能能量规则。 |

### visage_summon_familiars

召唤的是受控盲眼佣兽，石像眩晕/无敌属于佣兽而非英雄本体。U86历史作用对象裁定保留，旧命石自动攻击分支不加入。

直接scope为智力成长2.9→2.6及每级伤害成长3.1→3.0；后者为官方派生说明，不伪称独立API成长字段全覆盖。整英雄另有visage_silent_as_the_grave冷却45.75−0.75/级→45.5−0.5/级，不把其API首值下降误说成各级变快；本批英雄能力与佣兽能力对象必须区分。

直接命中的官方说明：

- `/heroes/27/hero_notes/0/note`：Intelligence gain decreased from 2.9 to 2.6
- `/heroes/27/hero_notes/1/note`：Damage gain per level decreased from 3.1 to 3.0

| review_id / 机制 / 原条件 | 审阅意见 | 下一核验动作 |
| --- | --- | --- |
| `ee70ccb03c6e661f5cfb`<br>invulnerable_untargetable<br>context=base; scepter=false; shard=false | **scope_context_retained**：U86将佣兽石像形态中的无敌作为召唤物事实；不能转授维萨吉，也不能仅由invulnerable词证明所有不可选中规则。 | 核对具体佣兽身份、石像期间状态与可选中性，区分魔晶英雄石像。 |
| `e652aae3fe69ef1f256a`<br>stun<br>context=base; scepter=false; shard=false | **scope_context_retained**：U86保留的是佣兽落地石像的周围眩晕，召唤动作本身不等于立即眩晕敌方。 | 核对佣兽石像施放、落地、周围目标与控制时长，区分召唤与子技能事件。 |
| `e1b590ff2b12cbda9f91`<br>summons<br>context=base; scepter=false; shard=false | **scope_context_retained**：新施放替换已有佣兽，数量和范围增益条件保留；基础多样施法召回与残留命石自动攻击/跟随不得混为同一分支。 | 核对新旧佣兽实体、替换死亡、召回时不能行动的时段及受控状态，不自动推英雄属性继承。 |

## 本阶段验收与未完成事项

- 完整142个review_id与输入逐一对应，IO五项原值绑定、三项身份及完整原行相等；所有原始quote、condition、condition_notes、basis、applied_user_decision、旧批准与blockers保持原值。
- 50主体全部具有具体条件审阅与下一核验动作；outcome只使用scope_context_retained/evidence_gap_retained，本批未给主体内变更发source_change_documented。
- target_user_approval、target_user_approved_for_patch、formal_use_allowed、action_review_allowed、training_allowed、scoring_allowed、patch_admission_allowed、mechanics_admitted、reuse_eligible、runtime_verified、semantic_nonimpact_certified全部false。
- 本阶段不宣称完成运行时验证、树身份跨build认证、视野有效性、分身/幻象继承或所有破坏子效果；表中后续动作均未执行。
- 发布/严格读回、整批组合与全量测试由主任务统一进行；本文件不冒充这些尚待集成的验收。
