# bgi-renpy-porting

面向 Codex 的 BGI / Buriko / Ethornell 游戏移植技能。目标平台是 Ren'Py 桌面端和离线 Android APK。它把剧情转换、命令取证、原版界面还原、存读档回归和打包验证串成一套工作流程。

仓库附带 **7 个移植工程、2,008 条默认可检索记录** 的离线知识库。遇到同名命令时，可以同时查看各作的参数、效果、实现位置和已知限制。

[技能入口](SKILL.md) · [知识库维护](references/knowledge-base.md) · [工程索引](references/projects.md) · [项目检查表](assets/project-checklist.md)

## 快速开始

**在项目中启用技能前，必须确认原作使用 BGI（Buriko / Ethornell），且移植目标是 Ren'Py。** 例如，其他引擎移植到 Ren'Py 的工程同样有 `.rpy` 文件。即使目录里有 BGI 参考工程或技能调用说明，也要按[当前作品的证据](SKILL.md)判断。任一条件不符或未确认时停用技能，不执行 BGI 工具或自动查库、回写。

### 只查知识库

下载或克隆仓库后，在本机用浏览器打开 [assets/bgi-kb/index.html](assets/bgi-kb/index.html)。页面自带索引，无需启动服务或安装 Ren'Py。GitHub 文件页用于查看源码，交互检索请在下载后使用。

试着搜索 `_PlaySE`，再按工程筛选《奇异恩典》和《魔卡魅恋》。两作都收 6 个参数，但前者在重复次数为 0 时会消费一次性延迟，后者在次数大于 1 时才构造重复队列。再查 `_DrawScene`，两作分别接收 9 项和 7 项，时长的位置也不同。

### 在 Codex 中使用

以下命令适用于 Windows PowerShell。首次安装时，使用有仓库访问权限的 GitHub 账号克隆到本机技能目录。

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
按技能先查 BGI 知识库，再按本作调用点和最终消费者核实。将新命令、函数和已证实的
参数或效果差异按作品版本补录，交接前完成增量重建、来源校验和跨版本回查。
```

如果工程限制全局技能写入，可单独放行 `bgi-renpy-porting/assets/bgi-kb/` 内的知识库数据、快照及检索页。全局目录只读时，按[待合并流程](references/knowledge-base.md)保存证据。技能在移植会话中维护本地知识库，向 GitHub 同步仍需单独提交和推送。

## 知识库覆盖

| 工程 | 检索 ID | 本机 BGI 版本 | 默认记录 |
|---|---|---|---:|
| 学王 | `gakuou` | 1.535.1 | 333 |
| 命运线上的φ | `phi` | 1.599 | 702 |
| 炼爱秘仪 | `arcana` | 1.667 | 115 |
| 宝石心学院一代 | `jha1` | 未确认 | 68 |
| 宝石心学院二代 | `jha2` | 未确认 | 119 |
| 奇异恩典 | `grace` | 1.672.1 | 101 |
| 魔卡魅恋 | `moka` | 1.656.3 | 570 |

上表为首次上传时的快照。当前计数以 `stats` 为准，默认隐藏原导出、分隔项和空入口。记录包含静态实现、调用样本和转换规则，运行验证范围请查看各条证据。

**区分 EXE 版本和 BP 解析配置。** 奇异恩典的 BP 解析配置为 `1.687`，魔卡魅恋为 `1.573`。`--version` 按确认的引擎版本筛选。遇到差异时，先核实本作的参数顺序、单位、默认值、返回值、写回目标和等待行为。

### 命令行检索

在仓库根目录执行。知识库命令使用 Python 3.10+ 标准库，示例在 Windows 上验证。

```powershell
# 查看项目和记录数量
python -B -X utf8 scripts/bgi_kb.py stats

# 按十六进制编号或完整名称跨作品比较
python -B -X utf8 scripts/bgi_kb.py search 0x240 --exact
python -B -X utf8 scripts/bgi_kb.py search _Wait --exact --detail
python -B -X utf8 scripts/bgi_kb.py search _PlaySE --exact --arity 6 --diff

# 查特定工程，或将检索结果交给其他脚本
python -B -X utf8 scripts/bgi_kb.py search SelectPaintingEx --project grace --exact
python -B -X utf8 scripts/bgi_kb.py search _CardSelect --project moka --exact --json
```

初次排查先跨作品查完整名称、编号和别名，再按版本、参数个数或差异标记缩小范围。`--diff` 只显示已标记的差异，`--include-declarations` 可同时查询尚无实现的导出条目。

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
2. 按[维护说明](references/knowledge-base.md)选择提取方式。将实现、参数、差异和证据写入相应配置或[标注文件](assets/bgi-kb/annotations.json)。已有快照和 HTML 由提取器生成。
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

仓库包含技能说明、参考笔记、脚本、测试样例和知识库快照。原游戏、完整移植工程、游戏素材、SDK 与 APK 需另行准备。索引保留本机工程路径、源码位置和文件摘要，对外分享前请复查这些信息。
