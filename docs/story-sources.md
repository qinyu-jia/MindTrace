# MindTrace 手记素材线索

## 属性与规则 · 《旷野之息》

[《旷野之息》的诞生（中文字幕，chaplinsw）从 05:13.3 看起](https://www.bilibili.com/video/BV1Ek4y1z7Cr?t=313.3)

作者记得约 05:14 开始演示点火。进度条预览显示这里是俯视像素原型，附近还有开发者访谈。若要找成品中的点火画面，可从 [05:55](https://www.bilibili.com/video/BV1Ek4y1z7Cr?t=355) 继续看，约 06:10 可见火光。待确认是否完整拍到点草、产生上升气流、开滑翔帆升空。尚未定剪辑点。

## 人物与对局素材

- 《矮人要塞》已选定 Zulban 的人物概览。[原图](story-assets/dwarf-fortress-original.png) · [裁去黑边和底部字幕的网页图](story-assets/dwarf-fortress.png)。可读到性格、需求与近期感受。
- 战锤四神漫画。已找到 Mick19988 的《Advice》，见下方。新版在第五格前只摘「把帝皇也加上吧（」。优先辨认作者记忆中的那张，放在手记首次提及四种长期意图之后。
- 《暗黑地牢》Virtue。压力到顶时美德触发的瞬间，配帝皇与金光的讨论。可选。
- MindTrace 实跑。回声想起医疗包，记忆从第 7 槽移到第 4 槽。回放定位 20261220-011310-97d4a6，P2，tic 175，记忆页。截图前核对。

## 从世界到角色 · GDC 2017

《Change and Constant: Breaking Conventions with The Legend of Zelda: Breath of the Wild》演讲录像，[22:28 玩法组合](https://www.bilibili.com/video/BV1akJazkEmh?t=1348)。[原始截图](story-assets/gdc17-2228-original.png) · [讲者及幻灯片](story-assets/gdc17-2228.png)

[39:43 化学引擎](https://www.bilibili.com/video/BV1akJazkEmh?t=2383)。物理引擎按规则计算运动，化学引擎按规则计算状态。[原始截图](story-assets/gdc17-3943-original.png) · [讲者及幻灯片](story-assets/gdc17-3943.png)

[45:12.7 草地与滑翔帆演示](https://www.bilibili.com/video/BV1akJazkEmh?t=2712.7)。已从本地 30060315897-1-192.mp4 核对草地起火、开伞和升空的连续画面。第一幕选用 [全屏无声版](story-assets/zelda-updraft.mp4)（45:11.37–45:21.04，含投掷火把，前 110 帧裁取分屏中的游戏画面），另存 [封面帧](story-assets/zelda-updraft.jpg) 和 [有声上下文版](story-assets/gdc17-updraft-context.mp4)（45:11.65–45:21.04）。全屏部分保留 GDC 标识。[旧短版](story-assets/zelda-updraft-short.mp4) 从 45:15.14 开始。

幻灯片在 Situation 和 Goal 之间列出 Player Action × Field × Object。可放在塞尔达示例之后，引出我们自己的问题「如果连玩家的下一步也交给角色自己决定呢？」

### 战锤漫画 · 已找到《Advice》

已核对 [Reddit 转载](https://www.reddit.com/r/Grimdank/comments/13znuv1/advice_by_mick19988/) 与用户截图一致。[完整五格漫画](story-assets/mick19988-advice.jpg)（1170 × 1805）。四神各自安慰同一个人，帝皇以“JUST MAN UP”收尾，构成反讽。

以下保留寻找过程。

[《神的力量》汉化图](story-assets/mick19988-reference.jpg) 仅供比对画风。目标是每格分别出现一位混沌神的四格，尚未确认标题、台词、语言和排列。署名 [@Mick19988](https://x.com/Mick19988)，[Mick’s Comic](https://www.patreon.com/mickcomics)。英文搜索可试 Khorne、Nurgle、Tzeentch、Slaanesh 和 Chaos Gods。

[Icons of Chaos](story-assets/mick19988-icons-of-chaos.png) 已排除，供构图比对。黑底四格，上排色孽、纳垢，下排恐虐、奸奇。目标画面同样每格一神，配色、顺序和是否有台词尚不确定。

最新辨认依据（作者回忆，非逐字台词）：四神分别说到「变化」「勇气」等，结尾帝皇出现，净化心灵。可能有额外尾格或续图。优先核对结尾，版式不限于 2×2。英文检索可尝试 change / courage / bravery / Emperor / cleanse / purify。

## 新版手记使用记录

[独立页面](../neoevo/mindtrace.html) 使用 M 版字标。第二次镜像的示意图裁自 [DOOM Eternal 的 Steam 库宣传图](https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/782330/library_hero.jpg)，并非游戏实录。人物数值取自 20261220-011310-97d4a6 的 manifest.json，P2 回声。
[网页录像](story-assets/echo.mp4) 由同场 P2.jpgs 以 17.5 fps 转码为 H.264，无音轨。检查 P1.gz 第 85 条与 P2.gz 第 88 条记录，均指向 Medikit@-320,-236。旧有工作台深链接需要本地服务。

## 内嵌回放
手记使用 neoevo/replay 中的只读工作台。比赛来自 20261220-011310-97d4a6，沿用 web/ 的渲染、时间线和决策面板。首个视角默认回声第 175 刻。各选手的 JPEG 画面在首次选择时从本地载入，无需服务。网页分享时保留相对目录，包括 web/ui.css 与 web/mark.svg。需要重新导出时将 esbuild 放入 PATH，执行 python tools/story_replay.py。导出器不会启动比赛。
