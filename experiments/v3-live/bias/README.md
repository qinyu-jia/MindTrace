# 证据偏差审计 · square-product/2

只读已提交的个人轨迹与观察者档案。每组、每人每场和事件定位分别见 [summary.csv](summary.csv)、
[rounds.csv](rounds.csv)、[cases.csv](cases.csv)。原始分数与欲望保留内部量纲，欲望乘 100 后才是界面读数。
空白表示缺失、未评价或不适用，分母为零时比例也留空。各计数描述给定生涯，同一人的相邻时刻不独立。
cases 的 tic 为感知采样刻，episode 为该帧的结算序号，从 0 开始。topic 各自抽取证据，不能把所有行相加当作经历总数。

## 下界与离线假设

hunts 中只取结果为「未完成」的 failed。failed_unknown 的 R 为空，不计作零。
failed_evaluated 排除观察期间目标换命、引擎证据缺失或清单异常、观察者合计小于私人下界的冲突项，
分别记为 observer_cross_life、observer_missing 和 observer_inconsistent。剩余 observer_checked 才进入离线比较。
按同一攻击者和目标自经历开始至结算，累计观察者原始 damage.effective。负值为缺失标志，整段排除。开端为事件则含起始采样，
开端为行动则从下一采样开始。区间内没有同对象伤害记录且引擎记录完整时作零。
damage_samples 逐条列出采样刻/实扣 HP。hp_mismatch 是合计和私人下界不等的条数。

只在这里用观察者数据，代入未完成回报 0.8 × min(HP/100, 1)²。
固定该次结算的原欲望、投入、支持、代价及学习率，独立按 /2 公式重算。
score_flip、delta_flip 分别统计评价分和截断后变化量严格异号的次数，零与非零之间转换不计。
flip_rate 的分母为 observer_checked。替代分数 alt_score 和替代变化 alt_delta 仅描述该条对证据的敏感性，
不代表角色知道全局真相，也没有向后推演比赛。

## 实发与攻击指令

shot_frames 按有实发反馈的采样计，同采样多发只计一次。shot_unpaired 排除首帧及换命断点。
shot_no_command 为上一采样没有提交攻击的次数。tracking_no_command 是其中同时向某对象接近或追踪，
且满足原版身体投入门槛的次数。将该对象与本命最近一次已提交攻击的瞄准对象比较，
tracking_same、tracking_switched、tracking_unknown、tracking_no_prior 分别表示相同、切换、
瞄准对象不可判和没有较早攻击。switched_rate 只除以前两类之和。瞄准对象来自交火候选的焦点，
其他攻击则要求瞄准坐标与当时唯一可见敌人精确对应。此处不推定弹丸实际归属。

zero_scored 是未完成且 R 确为零的段。zero_no_submit 是从起始指令到结算前都没有对该目标提交攻击，
且段内不存在未知瞄准对象的段。zero_unknown_target 单列无法判定者。zero_no_submit_negative 计负评价，
未必都让欲望下降，零边界会截断。此检查不能排除段外早发射的弹丸。

## 变化与重新获得武器

change_net 是所有已评价「改善」的有符号实际变化量之和。按新增可用武器槽、净增护甲、
净增弹药、其他的先后次序互斥归类，每条经历只计一次。混合收益按此优先级整条归入，
未拆算各物品的边际收益。weapon_net、armor_net、ammo_net、other_net 加总应等于 change_net。
各 share 分母均为 change_net，因有负项，比例可能超过 1。

reborn_weapon 包括本场第 2 条及以后生命获得任一新增可用武器槽。repeat_weapon 进一步要求
至少一个槽在本场同一人先前生命中已有新增记录。二者是 weapon 的嵌套子集，不能相加。
lives 和 respawns 分别为采样到的生命数和重生次数。净差无法确认拾取物身份，也不能由此推断死亡获益。

## 支持错位与撤离对象

med_routes 含医疗路线的未评记录。med_evaluated 中，med_zero_i 为求生参与度等于零，
med_improve_support 要求该段至少一次实际移向同一医疗对象的直接补给候选带正的改善意图分。
med_support_zero_i 是两者交集，med_rate 分母为 med_evaluated。仅顺路经过不视为直接支持。

escape_routes 取存有对手对象的求生撤离段，以实际通过移动门槛的「安全」候选观察对象集合。
escape_rate 为 escape_multi 除以 escape_routes。仅已评价者另见 escape_multi_evaluated 与 escape_evaluated。
多个对象表示段内撤离焦点变动，不证明其中任何一人造成了本段代价。
