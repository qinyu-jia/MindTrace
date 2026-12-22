# 复核路线

从项目根目录运行。先保留 matches 及其 .careers 账本、engine/bin、项目环境与本目录。不要在原记录上手改初值。所有下列读取都来自已完成的对局。报告命令会更新相应研究输出文件，不会更改比赛。

## 归档

| 组 | 账本 | 来源 |
|---|---|---|
| 原始 V2 | 8cd25335163547c2 | 前夜 hub100，沿用缺 life_baseline 时的旧规则 |
| 修复 V2 | d07c0c537ef541f8 | 本轮 100 场 |
| V3 · 0 | 49085923a584440c | 归因 2，100 场 |
| V3 · 15 | 7ec2d4b884d844b9 | 归因 2，100 场 |
| V3 · 0 | 5094983ab63d4330 | 归因 3，10 场 |
| V3 · 15 | 14dfdb1e13704279 | 归因 3，10 场 |

对应的比赛编号见 [rounds.csv](report/rounds.csv) 和 [复验表](revision/report/rounds.csv)。各生涯间 UID 不共用，场内换座使用本生涯的 UID。三组新百局在独立进程同时跑，验证与分析也会占用资源，墙钟时间不宜当成模型速度的精确排名。

## 验证和研究命令

以下示例用 PowerShell。完整决策复算使用录制时的 Linux Python 3.12。Windows Python 3.11 可运行工作台、统计及单元测试。WSL 的 orjson 3.13.0 用于加速读取，未改变录制编码。

```powershell
.venv\Scripts\python -X utf8 -m pytest -q
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m pytest -q
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.verify_series_v3 v3-15
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.verify_series_v3 v3-0
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.verify_series_v3 v2
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.verify_series_v3 v3-15 --revision-check --through 10
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.verify_series_v3 v3-0 --revision-check --through 10

.venv\Scripts\python -X utf8 -m tools.report_v3 --career 7ec2d4b884d844b9 --career 49085923a584440c --career d07c0c537ef541f8 --career 8cd25335163547c2 --through 100 --workers 4
.venv\Scripts\python -X utf8 -m tools.report_v3 --career 14dfdb1e13704279 --career 5094983ab63d4330 --through 10 --out experiments/v3-live/revision/report
.venv\Scripts\python -X utf8 -m tools.audit_engine_v3 --career 7ec2d4b884d844b9 --through 100 --output experiments/v3-live/report/engine-15.json
.venv\Scripts\python -X utf8 -m tools.audit_engine_v3 --career 49085923a584440c --through 100 --output experiments/v3-live/report/engine-0.json
.venv\Scripts\python -X utf8 -m tools.audit_bias_v3 --career 7ec2d4b884d844b9 --career 49085923a584440c --through 100 --workers 4 --output experiments/v3-live/bias
.venv\Scripts\python -X utf8 -m tools.stress_v3
.venv\Scripts\python -X utf8 -m tools.zero_kills_v3

wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.intervene_v3 --career 7ec2d4b884d844b9 --career 49085923a584440c --rounds 1 10 25 50 75 --workers 4 --label sample75
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.intervene_v3 --career 7ec2d4b884d844b9 --career 49085923a584440c --rounds 100 --workers 4 --label last
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.intervene_v3 --career 7ec2d4b884d844b9 --career 49085923a584440c --rounds 10 20 30 40 --modes observed freeze --search --label video
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.intervene_v3 --single 20261221-125903-2e1762 P1 489 0
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.beacon_v3
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -X utf8 -m tools.fixed_v3 --career 7ec2d4b884d844b9 --career 49085923a584440c
```

首次采样分歧后停止的各对照存有逐人逐局 trials.json。首次分歧是获胜候选的目标类别、战术、目标、焦点、开火、途经、目的地或瞄准发生变化，位置比较保留 9 位小数。另比较同帧身体指令，容差 1e−9。发生分歧之前，使用归档已提交动作及身体报告，未把选择后的信息喂回同帧。单次撤销搜索只扫描冻结当前局更新后出现分歧者，搜索范围截至首次冻结分歧，不能据此统计所有因果事件的发生率。

fixed_v3 是另一种固定输入比较。替代个体从首局起锁在出生值，按稳定身份传下自己的意图和记忆，继续读取原赛感知、身体反馈与缺席线索。在运动分歧后仅比较相同输入上的函数输出，不能推论真实后续。每人每局第一处分歧列只指本局。

## 实跑与独立环境

运行阶段使用 tools.hundred 的 --study v2、--study v3-0、--study v3-15 三个独立进程，归因 3 另加 --revision-check --through 10。每组对已完成轮次只读，续局验证前后快照、引擎、地图与源码摘要。用同名命令不会覆盖完整的百局。要另做实验可用工作台新建生涯。若需从头运行同一版批量研究，请在另一个项目副本解压相应包到 mindtrace 目录，并使用空的 matches 及独立输出。保持引擎、地图和种子相同也不保证多人同步模拟逐帧相同。

[校准源码](pilot/before.zip)、[正式源码](source-2.zip)、[复验源码](revision/source-3.zip) 均只含当时的 mindtrace 模块，按文件名排序、依次散列文件名与原始字节，已核对 SHA-256 与清单。归因 3 复验时从独立目录载入，将引擎依赖和归档根指回项目，避免影响另一批采集。交付时只对回放目录缓存容量另作调整。工作台的浏览器测试需 Playwright Core 和 Edge，入口见 [UI](../../docs/v3/UI.md)，另可执行 node tests/beacon.cjs。
