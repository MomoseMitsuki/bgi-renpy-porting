# bgi-renpy-porting

面向 Codex 的 BGI / Buriko / Ethornell 游戏移植技能。目标平台是 Ren'Py 桌面端和离线 Android APK。它把剧情转换、命令取证、原版界面还原、存读档回归和打包验证串成一套工作流程。

随仓库提供的[离线知识库](assets/bgi-kb/index.html)覆盖 **11 个移植工程、2,982 条默认可检索记录**。可以按名称、别名或指令编号对比各作的参数、效果、源码位置和已知限制。

[技能入口](SKILL.md) · [知识库覆盖](#知识库覆盖) · [UI 取证](#从逆向脚本还原-ui) · [知识库维护](references/knowledge-base.md) · [工程索引](references/projects.md) · [项目检查表](assets/project-checklist.md)

## 快速开始

**在项目中启用技能前，必须确认原作使用 BGI（Buriko / Ethornell），且移植目标是 Ren'Py。** 例如，其他引擎移植到 Ren'Py 的工程同样有 `.rpy` 文件。即使目录里有 BGI 参考工程或技能调用说明，也要按[当前作品的证据](SKILL.md)判断。任一条件不符或未确认时停用技能，不执行 BGI 工具或自动查库、回写。

### 只查知识库

下载或克隆仓库后，在本机用浏览器打开 [assets/bgi-kb/index.html](assets/bgi-kb/index.html)。页面自带索引，无需启动服务或安装 Ren'Py。GitHub 文件页用于查看源码，交互检索请在下载后使用。

试着搜索 `_StopSE`。下面两作都只接收一个参数，停止方式却不同。再查 `_PlaySE` 和 `_DrawScene`，可以看到参数个数和顺序也会变化。

| 命令 | Animal☆Panic | 雪境迷途遇仙踪 |
|---|---|---|
| `_StopSE` | 槽号 0 至 7，指定通道淡出 300 毫秒 | 立即停止，负槽号停止全部八路音效 |
| `_PlaySE` | 6 项，第 5 项为 0 时取出并清除一次性延迟 | 7 项，重复 1 至 8 次，第 7 项指定首次延迟 |
| `_DrawScene` | 9 项，时长在第 8 项 | 7 项，时长在第 2 项 |

### 在 Codex 中使用

以下命令适用于 Windows PowerShell。首次安装时可直接克隆公开仓库，无需登录 GitHub。

```powershell
$skill = Join-Path $HOME '.codex\skills\bgi-renpy-porting'
git clone https://github.com/MomoseMitsuki/bgi-renpy-porting.git "$skill"
Set-Location -LiteralPath $skill
Start-Process -FilePath (Join-Path $skill 'assets\bgi-kb\index.html')
```

已有同名目录时先检查现有文件，尤其是本机补录的知识库条目。若已从本仓库克隆，可先在技能目录运行 `git status`，保存本地修改后再运行 `git pull --ff-only`。

在目标游戏工程开启新的 Codex 会话，可以先做一次只读评估。

```text
请先只读核实本作是否从 BGI 移植到 Ren'Py。任一条件不符或未确认时停用此技能。
两项确认后用 $bgi-renpy-porting 评估当前工程。先确认原作版本、中文输入和补丁优先级，
再查知识库，对照实际脚本列出缺失命令、同名函数差异和需要验证的交互。
本轮只做分析，不改工程文件。
```

要让后续会话自动使用这套流程，可将下面的约定写入**目标项目**的 `AGENTS.md`。

```markdown
每次开始或继续移植任务，先只读确认原作使用 BGI，且移植目标是 Ren'Py。
任一项不符或未确认时，停用本技能，不启动 BGI 查库和回写流程。
两项均确认后，必须调用 $bgi-renpy-porting 并阅读其 SKILL.md。
缺少本作原版 EXE 时，先查 OpenBGI 版本表。记录完整构建号、样本来源及未核实项，无法匹配则留空。
按技能先查 BGI 知识库，再按本作调用点和最终消费者核实。将新命令、函数和已证实的
参数或效果差异按作品版本补录，交接前完成增量重建、来源校验和跨版本回查。
所有 UI 数据必须逐项取自本作当前版本生效的各个逆向脚本。记录调用点、取值依据和
最终使用位置。缺少脚本依据时标明未验证，禁止凭截图、框架默认值或其他作品猜填。
```

如果工程限制全局技能写入，可单独放行 `bgi-renpy-porting/assets/bgi-kb/` 内的知识库数据、快照及检索页。全局目录只读时，按[待合并流程](references/knowledge-base.md)保存证据。技能在移植会话中维护本地知识库，向 GitHub 同步仍需单独提交和推送。

## 知识库覆盖

| 工程 | 检索 ID | BGI 引擎版本 | 默认记录 |
|---|---|---|---:|
| 学王 | `gakuou` | 1.535.1 | 333 |
| 命运线上的φ | `phi` | 1.599 | 702 |
| 炼爱秘仪 | `arcana` | 1.667 | 115 |
| 宝石心学院一代 | `jha1` | 未确认 | 68 |
| 宝石心学院二代 | `jha2` | 未确认 | 119 |
| 奇异恩典 | `grace` | 1.672.1 | 106 |
| 魔卡魅恋 | `moka` | 1.656.3 | 570 |
| 恋想关系（PC 汉化版） | `rensou_16101_cn` | 1.610.1 | 418 |
| Animal☆Panic | `animalpanic` | 未确认 | 218 |
| 雪境迷途遇仙踪 | `snow` | [1.659.2](https://github.com/Cytlan/openbgi/blob/e6e9e24790d72ed3c4162092062f7425e82223ab/docs/dev/versions.md#L36)（OpenBGI 样本） | 113 |
| 恋之童谣 | `kodomo_16163` | 1.616.3 | 220 |

以上为 2026-12-26 的发布快照。`stats` 显示本地最新计数。默认检索隐藏原导出、分隔项和空入口，运行验证范围以每条记录的证据为准。

《恋想关系》、Animal☆Panic、《雪境迷途遇仙踪》和《恋之童谣》采用[手工录入](assets/bgi-kb/manual/)。自动计数栏为 0 时也可能已有静态调用样本，请查看正文和证据。Animal☆Panic 与《雪境迷途遇仙踪》依据移植源码静态核对，未实跑。

### 本次补录

- **《恋之童谣》新增 220 条。** 包括 54 条原生命令、133 个库函数和 33 条控制流记录。查 `_InSelection`、`_ExSelection` 和 `slct::f_16f` 可分别看到选项数据、结果写回与操作音的依据。查 `logwnd._bp` 可对照历史翻页、语音重播和选项回跳。
- **《奇异恩典》新增 5 条。** [提取器](scripts/bgi_extra_ports.py)单独统计 `selectlib` 中的选择指令和工作槽写入。库内静态调用点与章节分派次数分开统计。查 `slct::f_16a` 可追到 `SelectPaintingEx` 如何保留原始选项编号。
- **《恋想关系》新增 1 条。** `scrmsg.L059e9` 记录合声的角色归属与音量计算，并关联正文、语音和转盘测试位置。
- **《学王》和《魔卡魅恋》补充已有条目。** 前者补充等待、对话框与快捷键的条件，后者补充卡牌演出、图层交接、历史回跳和语音恢复。

《学王》保留 2026-12-25 的历史快照。引用中的 `build/contracts/gakuou-bgi-1535`、`src` 和报告路径对应当时的构建工程。仅有发布目录时仍可离线查库，部分源码跳转和完整来源复核需要原构建目录。

### 缺少原版 EXE 时怎么查版本

优先核对本作原版 EXE。没有原件时，技能会先查 [OpenBGI 游戏清单](https://github.com/Cytlan/openbgi#games)和[引擎版本表](https://github.com/Cytlan/openbgi/blob/main/docs/dev/versions.md)，通过原名、产品名和程序名核对作品。匹配后记录完整构建号和来源，多个候选无法区分时留空。拿到对应发行版的 EXE 后再复核。详见[查版本](references/toolchain.md#没有原版-exe-时先查-openbgi)和[补录依据](references/knowledge-base.md#记录-openbgi-版本依据)。

以《雪境迷途遇仙踪》为例，OpenBGI 收录的 `madokino.exe` 引擎构建为 **1.659.2**，[运行配置](https://github.com/Cytlan/openbgi/blob/e6e9e24790d72ed3c4162092062f7425e82223ab/src/core/version.c#L217)为 `1.659`，兼容值为 `1.72`。命令行和离线页按 `1.659.2` 筛选，并标明 OpenBGI 样本。当前尚未核对这份中文移植对应的 EXE。

BP 解析配置单独记录。例如《奇异恩典》用 `1.687` 解析 BP，《魔卡魅恋》用 `1.573`。移植前仍须检查本作的参数顺序、单位、默认值、返回值、写回目标和等待行为。

### 命令行检索

在仓库根目录执行。知识库命令使用 Python 3.10+ 标准库，示例在 Windows 上验证。

```powershell
# 查看项目和记录数量
python -B -X utf8 scripts/bgi_kb.py stats

# 按十六进制编号或完整名称跨作品比较
python -B -X utf8 scripts/bgi_kb.py search 0x240 --exact
python -B -X utf8 scripts/bgi_kb.py search _Wait --exact --detail
python -B -X utf8 scripts/bgi_kb.py search _PlaySE --exact --arity 6 --diff
python -B -X utf8 scripts/bgi_kb.py search _StopSE --exact --diff

# 分别查看立绘参数、延迟音效和选项写回
python -B -X utf8 scripts/bgi_kb.py search _BS --project rensou_16101_cn --exact --detail
python -B -X utf8 scripts/bgi_kb.py search 0x18e --project animalpanic --exact --detail
python -B -X utf8 scripts/bgi_kb.py search _Selection --project snow --version 1.659.2 --exact --detail

# 对照选择库的编号映射、选项结果和合声处理
python -B -X utf8 scripts/bgi_kb.py search slct::f_16a --project grace --exact --detail
python -B -X utf8 scripts/bgi_kb.py search _ExSelection --project kodomo_16163 --version 1.616.3 --exact --detail
python -B -X utf8 scripts/bgi_kb.py search scrmsg.L059e9 --project rensou_16101_cn --exact --detail

# 查特定工程，或将检索结果交给其他脚本
python -B -X utf8 scripts/bgi_kb.py search SelectPaintingEx --project grace --exact
python -B -X utf8 scripts/bgi_kb.py search _CardSelect --project moka --exact --json
```

初次排查先跨作品查完整名称、编号和别名，再按版本、参数个数或差异标记缩小范围。`--diff` 只显示已标记的差异，`--include-declarations` 会同时检索默认隐藏的条目。遇到 `f_IsVoicePlaying` 这样的名称要追到实际调用点，Animal☆Panic 的 `0x18e` 接收 6 项参数，用来预约延迟音效。

## 从逆向脚本还原 UI

**所有 UI 数据都要从当前作品、当前版本实际加载的逆向脚本中取得。** 新做页面和修复旧页面都按[逐字段取证流程](references/ui-geometry.md#从各个逆向脚本还原一页界面)执行。

1. **先清点原作界面。** 核实补丁和语言覆盖顺序。从页面入口追到公共控件、素材注册、绘制、输入和返回分支，列全隐藏项、状态和触发条件。
2. **按字段记录依据。** 在[项目检查表](assets/project-checklist.md#每个界面与输入系统)中关联脚本文件、函数、行号或指令偏移、原值与单位、Ren'Py 落点和测试点。动态值保留公式、输入及边界。图集裁切、屏幕绘制位置与点击热区分别核对。
3. **分别验收显示和操作。** [历史记录与字体选择](references/interaction.md#历史记录与字体选择的滚动步长)各自核实行距、`step`、按钮与滚轮每次移动量、拖动吸附时机和首尾边界。截图与实机操作用于复核。缺少脚本依据的字段保持未验证，不能凭目测或套用旧工程数值补齐。

## 移植时查哪一份资料

| 当前任务 | 参考资料 |
|---|---|
| 确认版本、解包、反汇编、中文补丁及证据顺序 | [工具与来源](references/toolchain.md) |
| 全量转换剧情与库、核对调用守恒、处理预约和等待 | [转换与运行层](references/runtime.md) · [调用核对脚本](scripts/audit_emission.py) |
| 从素材名追查热区、图集源矩形和屏幕坐标 | [UI 取证](references/ui-geometry.md) · [坐标查询脚本](scripts/query_asset_geometry.py) |
| 还原选择、手势、对话框、存读档、历史和回想 | [界面与玩法](references/interaction.md) |
| 排查遮罩、立绘、语音、注音与演出时序问题 | [故障手册](references/guide.md) |
| 同档复验、桌面播放、触摸与 Android 构建 | [复现与发布](references/verification.md) · [检查表](assets/project-checklist.md) |

可以用仓库里的样例验证 UI 坐标扫描器。

```powershell
python -B -X utf8 scripts/scan_geometry.py --bpd-dir assets/selftest --census --out "$env:TEMP\bgi-geometry-census.txt"
```

## 增补新作和验证

1. 在 [profiles.json](assets/bgi-kb/profiles.json) 核对工程 ID、版本和源文件位置。发行版改变命令语义时使用独立 ID，保留旧版本记录。
2. 按[维护说明](references/knowledge-base.md)选择提取方式。自动提取的工程在[标注文件](assets/bgi-kb/annotations.json)中补充差异和证据。手工录入的工程使用 `assets/bgi-kb/manual/<工程 ID>.json`。快照和 HTML 由提取器生成。
3. 只重建本次更新的工程，再核对源码位置和跨作品检索结果。下面以 `grace` 为例，需要本机能读取该工程的源文件。

```powershell
python -B -X utf8 scripts/bgi_kb.py build --project grace
python -B -X utf8 scripts/bgi_kb.py check --project grace --sources
python -B -X utf8 scripts/bgi_kb.py search _DrawScene --exact --detail
```

**换机器时**，离线快照仍可查询。源码跳转、重新提取和 `--sources` 校验依赖本机路径。先确认目标工程与版本，再修改对应的 `root`、`game` 及其他绝对路径并重建。只有快照时可直接做下面的离线检查。

```powershell
python -B -X utf8 scripts/bgi_kb.py check
python -B -X utf8 scripts/test_bgi_kb.py

# UI 叠图与完整工具自检需要 Pillow
python -m pip install Pillow
python -B -X utf8 scripts/selftest.py
```

## 外部工具与数据范围

根据工程需要另行准备 [BGI Toolkit](https://github.com/Lite0812/bgi_toolkit)、[OpenBGI](https://github.com/Cytlan/openbgi)、[Bgi_asdis](https://github.com/KlparetlR/Bgi_asdis)、[GARbro](https://github.com/morkt/GARbro) 和 [Ren'Py](https://github.com/renpy/renpy)。具体用途与版本选择见[工具分册](references/toolchain.md)。

仓库包含技能说明、参考笔记、脚本、测试样例和知识库快照。原游戏、完整移植工程、游戏素材、SDK 与 APK 需另行准备。公开索引保留生成时的工程路径、源码位置和文件摘要。提交新快照前请复查路径与内容，避免加入个人信息、凭据或游戏原件。
