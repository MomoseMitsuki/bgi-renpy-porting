# BGI 命令与函数知识库

[本机检索页](../assets/bgi-kb/index.html)独立离线打开，整页自带索引。单击源码名打开文件，复制位置取得绝对路径与行号。路径指向建立快照时的本机，文件浏览器未必自动跳行。跨机器复制目录后，查询仍然可用。重建前按新机器修正工程根目录。

## 每轮移植主动查库和回写

先按[技能入口](../SKILL.md)确认当前作品从 BGI 移植到 Ren'Py。任一条件不符或未确认时，不启动下列自动检索、补录、暂存或重建流程。

开始新作、接手已有移植或修复命令时，主动检索、核对、写入和验证，用户无需单独提出维护要求。仅咨询、只要计划或明确只读时只检索，答复中列出发现。

1. **开工先查。** 查看 `stats`、[工程配置](../assets/bgi-kb/profiles.json)和本项目上轮待合并项。按当前清单去重，分别对编号、完整名称、别名、库包装和底层入口运行 `search 关键词 --exact --include-declarations --limit 0 --json`。首轮不限制作品、版本、参数数或 `--diff`，避免漏掉新差异。无命中时补查模块、作用和调用链。批量查询可一次加载 `catalog`，逐键调用 `query`。
2. **比对本作。** 从原脚本或 BP 调用点，经过转换、标签及包装层，追到最终执行分支。区分原始操作数、中间事件、脚本实参和执行器附加参数。核对类型、顺序、可选项、默认值、单位、值域、标志、返回和写回，再看显示效果、等待、预约、快进、回滚和存读档。相同项数也要查效果。`--diff` 只能检索库里已经标出的差异。
3. **按证据自动处理。** 按下表决定本轮增量。以工程版本 id、`kind` 和完整 `key` 定位，同一入口的多种参数模式保留各自出现条件和样本。不要把别名匹配当成同一实现，也不要用新作覆盖已有作品。首次有可入库证据就登记新作，按下文选择提取方式，无需等到全作完成。

| 发现 | 本轮动作 |
|---|---|
| 新命令、库函数、本作首次确认的实现 | 登记本作的编号、限定名、别名、参数、效果、实现位置和调用样本。保留转换器、包装层和执行器的对应关系 |
| 同名、同编号的参数或效果有差异 | 分别保存本作 `signature`、`effect` 和 `contrast`。在差异里点明对照工程、具体字段或条件和可观察结果。例如两作 `_PlaySE` 都是 6 项，仍需比较首次延迟及重复播放 |
| 原判断修正、支持范围扩大、出现反例 | 更新本作原条目的依据、`warning`、验证范围和回归位置。发行版或补丁改变语义时另建 id，旧版本继续可查 |
| 只看到导出、尚未找到实现或结论冲突 | 已证实的原导出按 `export` 保存，未确认的内容列为待核实并记录现场。已有实现只支持部分模式时标注边界。避免把未验证项列为已实现 |
| 本作记录和证据无变化 | 跳过写入，不重复建条目或仅刷新日期 |

4. **交接前回查。** 将本批证据合并到下文列出的配置、提取来源和标注。更新前重读最新文件，保留并行增量。按本作执行 `build --project` 和 `check --project … --sources`，再从本作和跨作品两个范围精确回查变更项。查明新增、修订、未合并和待复核的条目。确认旧版本仍能找到，重复执行不会增生记录，网页与快照一致。报告这次实际更新和未确认的范围。没有通过校验时先修复再发布，保留上一次可用的索引。

自动回写的范围是 `assets/bgi-kb/` 内的知识库数据和对应检索产物。若全局技能明确只读、来源不完整或写入确实受阻，且允许写项目报告，自动暂存在项目报告目录的 `bgi-kb-pending/<工程id>/`。按下文格式保留配置、记录、标注、来源位置、待核实问题和阻塞原因。下次处理该项目时主动检查并复核，条件具备后合并、验证并在交接中标明已合并项。项目也只读时在答复中说明，不能宣称已入库。

## 在移植中使用

从此技能根目录执行 [bgi_kb.py](../scripts/bgi_kb.py)，Python 3.10+，只需标准库。若不在该目录，改用脚本绝对路径。首次只读检索无需安装 SDK 或加载原游戏。给 Codex 使用时优先用命令行，避免加载整页或整份大型快照。

```powershell
python -B -X utf8 scripts/bgi_kb.py stats
python -B -X utf8 scripts/bgi_kb.py search 0x02c2 --exact
python -B -X utf8 scripts/bgi_kb.py search f_MoveBustshotEx --exact --detail
python -B -X utf8 scripts/bgi_kb.py search _PlaySE --exact --arity 7
python -B -X utf8 scripts/bgi_kb.py search "滑切" --project phi --kind native
python -B -X utf8 scripts/bgi_kb.py search "预约" --diff --limit 8 --json
python -B -X utf8 scripts/bgi_kb.py search framework._BS --exact --include-declarations
python -B -X utf8 scripts/bgi_kb.py search _Wait --exact --diff
python -B -X utf8 scripts/bgi_kb.py search SelectPaintingEx --project grace --exact --detail
python -B -X utf8 scripts/bgi_kb.py search _CardSelect --project moka --exact --detail
python -B -X utf8 scripts/bgi_kb.py search 0x240 --version 1.656.3 --exact
```

- 编号与函数名分别查。例如比较 `f_140` 和 `f_PrintMessage`，再追到各自调用方。`--exact` 匹配编号、完整符号、命名空间末段、登记别名或模块限定名，忽略大小写。中文、源码名和多个空格分隔的词用普通查询。`--limit 0` 显示全部。`--version 1.599` 用已确认的版本字符串筛选。
- 每作的 `id`、版本依据、工程根和适配方式在 [profiles.json](../assets/bgi-kb/profiles.json)。缺原版 EXE 时先查 [OpenBGI](toolchain.md#没有原版-exe-时先查-openbgi)，无可靠匹配时保留空值，按工程和摘要追踪。`jha1` 与 `jha2` 分开检索。
- 先对照参数顺序、单位、可选字段、返回和指针写回。再查队列提交范围、等待、输入、回滚、读档和解锁。记录一条目标作品正例和一条会揭露差异的反例。缺少支持的模式继续报出来源。只有本作真实结果能证明该模式可用。
- 快照中没有源文件正文、素材和整条对话。查询会显示本机路径。用外部工具分享前检查路径和笔记内容。不把知识库、测试文件或其他作品实现打包进游戏。

## 记录 OpenBGI 版本依据

优先用本作原版 EXE。未取得时，按[版本核对流程](toolchain.md#没有原版-exe-时先查-openbgi)匹配样本。查阅[工程配置](../assets/bgi-kb/profiles.json)中的 `snow` 实例。

- `engine` 填版本表同一行的完整构建号。`version_source` 指向本机版本表的 `路径#行号`。若只查到线上表，在项目允许的证据目录保存该提交的原表。不同提交的行号可能不同。
- `openbgi.executable`、`product` 和 `compat` 与对应行逐列核对。`profile` 取自同一产品的 OpenBGI 运行配置，未查到就省略。`url` 填上游版本表的固定提交链接和 `#L行号`，手动核对上游与本机目标行。`version_note` 说明来源、版本限制和验证范围。只有直接核过本作原件才使用 `version_exe`。
- 选用 `--version` 或网页版本筛选时使用完整构建号。检索结果标明 OpenBGI 样本。只知道配置号、兼容值或 Ren'Py 版号时，`engine` 仍为 `null`，在备注写明已查范围。

有完整源码时按正常流程重建并校验。若只有**已有无版本快照**和版本表，可以单独补版本。以下操作要求命令、标注、工程根与其他配置均未变化。在 `profiles.json` 填好上述依据后运行，`snow` 仅作示例。

```powershell
python -B -X utf8 scripts/bgi_kb.py build --project snow --openbgi-only
python -B -X utf8 scripts/bgi_kb.py check --project snow
python -B -X utf8 scripts/bgi_kb.py search _Selection --version 1.659.2 --exact --detail
```

该模式核对本机版本表的程序名、产品名、构建号及已填的兼容值，保留原命令、日期和来源摘要，更新快照与网页。它不会联网验证链接或重查移植源码。记录未核实项，恢复源码后运行完整 `build --project` 和 `check --project … --sources`。取得本作 EXE 后复核样本，将版本依据改为本机证据，保留历史引用，移除样本标记后完整重建。

## 如何读证据

| 类别 | 定位方法与计数边界 |
|---|---|
| `native` | 学王按 graphics、system、message、audio、scene、总表的实际优先级，φ 优先 graphics。解析 ARITY 和 execute 分支，独立扫描生成调用的参数个数并对账。静态调用数为 0 的分支单列。`modes` 的三项为从 1 开始的参数位置、动态调用处数和不同字面值数 |
| `control` | 查生成器和转换清单。学王和 φ 分列转换为原生 call、jump 或 return 的四种编号。奇异恩典也收录转换器处理的栈指令、选择、标志和图鉴。魔卡魅恋另列初始化和脚本入口解析 |
| `function` | 学王与 φ 的非 main 库入口，记录生成位置、能追到的原始定义、声明或 IR 类型及直接 call 位置。IR 中 arg0 等为占位参数。数字为声明长度，不据此推断必填项数 |
| `handler` | 炼爱秘仪按 init 优先级追字典、更新、单项赋值和已知字面量工厂，保留整条注册链及逐行相同的持久模板。宝石两作查具名处理函数和外层包装。直接调用只计选定脚本行的 bgi 或显式 bgi_dispatch，内部列表调用、动态转发和解包线索分开 |
| `export`、`separator`、`empty` | 只有原导出证据、分隔名称、已复查的空入口。默认不计入参考实现。可用 `--kind export` 等查看 |

### 奇异恩典和魔卡魅恋的取证口径

| 工程 | 本机 EXE | BP 解析配置 | 本次索引 |
|---|---|---|---|
| `grace` 奇异恩典 | 1.672.1 | `tools/disasm.py` 选用 1.687 | 68 项运行层处理与 33 项转换逻辑 |
| `moka` 魔卡魅恋 | 1.656.3 | `port.config.json` 选用 1.573 | 372 个库函数、190 项处理与 8 项初始化或控制流 |

这两个工程用 `version_exe` 指向本机文件，只读核验 UTF-16LE 版本字符串并记录偏移和文件摘要。`bp_engine` 和 `bp_source` 单独保存解析配置。这两作的 `--version` 和网页版本筛选使用本机 EXE 版本。普通全文搜索可查 BP 解析配置。快照只需保留版本依据，索引不包含 EXE 内容。

- **奇异恩典**　以 `game/chapters` 下实际生成的章节为准，逐章对比 36 份中间事件与 80,585 条 `grace` 语句的命令顺序，再对照 `reports/story_audit.json` 检查次数和长度。以首跳目标界定正文，单独解析尾部 `f_0f7` 入口表。817 处选择、跳转或标志等中间事件另计。`f_PrintMessage` 的 6 项中间事件被重组为 4 项运行参数。`SelectPaintingEx` 的 25 项只代表当前观测。图鉴生成另核对 138 条注册记录。转换器、库调用和最终执行可能描述同一段代码，不将各层次数相加。
- **魔卡魅恋**　按 `tools/local_story.py` 的入口改名规则比对 275 份脚本的安装摘要。82,269 条 `bgi` 语句涉及 151 个名称。另列可定位的内嵌表达式、具名执行器和库标签调用，未反推动态调用次数。注册表静态展开 520 条合同，对应 171 种操作。合并同一入口的合同、执行分支和 265 个框架转发标签，单独保留 5 个仅见于表达式的名称、52 个独立库或初始化入口以及 3 条控制流规则。10 项关闭的诊断、2 个纯返回标签和 72 个分隔标签默认隐藏。`COMMAND_GAPS` 的内容随条目显示，部分段落同时描述适用范围和未完成项。
- **比较时**　`_Wait` 在奇异恩典收 2 项，仅第 1 项传给暂停函数。魔卡魅恋收 1 项，写回结果另有 `_WaitReturnValued`。两作 `_PlaySE` 都收 6 项，首条延迟和重复播放规则仍有差异。`grp_::f_240`、`grp__f_240` 和 `0x240` 可用于定位候选。命名空间和版本仍需逐项确认。
- **参数和次数**　`arg0` 等未命名位置不推断用途。魔卡魅恋只把 `argN` 计为库标签脚本入参，跳过默认局部变量、源文件与行号。`calls: null` 表示转换后无法把普通控制流唯一归因给原命令。静态直接调用为 0 仅表示没有找到所扫描语法的调用点。

两作的[只读提取器](../scripts/bgi_extra_ports.py)和[魔卡魅恋合同解析器](../scripts/bgi_moka_tables.py)按工程约定读取源文件，不导入游戏模块。两个工程可一次增量重建。

```powershell
python -B -X utf8 scripts/bgi_kb.py build --project grace --project moka
python -B -X utf8 scripts/bgi_kb.py check --sources
python -B -X utf8 scripts/test_bgi_kb.py
```

### 差异标记

`参数数不同` 来自候选的声明或观测长度集合。`解包字段不同` 来自变量名和顺序。二者都是调查线索。同样的效果可能使用不同字段，字段相同也可能具有不同副作用。统计数是静态位置，不代表出现频率或已运行次数。

`人工差异` 记录人工比对过的具体行为，`历史复查` 来自 φ 早期的 70 项复用审计。旧判断保留日期背景，不能替代当前源码或 SDK 验证。`用途` 只是按作品限定的中文主题。`静态线索` 和 `trace` 来自语法节点，可能含条件路径，不能保证运行时执行，更不能据相同名称自动跨作品绑定。`unpack` 可能对应去除可选尾参后的内部形状。未知长度保留空值。

推荐反例包括 `f_138` 的自动播放与快进分组，`_Wait` 的第二项，`_MoveBS` 对 `f_MoveBustshotEx` 的标志取反，`f_408` 的目录上限。检验预约时让两个目标都已有排队动作，再提交其中一个，观察另一目标是否仍在队列及下一句的进入时机。

## 增补新作或修订现有作品

1. 确定可写范围。在 [profiles.json](../assets/bgi-kb/profiles.json) 检查是否已有本作同版本配置。有则沿用，首次登记或发行版、补丁改变命令合同时分配独立 `id`。EXE 版本与 BP 解析配置分别记录。
2. 选择能忠实反映本作的方式。`named` 适用于顶层 init python 函数与字面量 bgi 语句。`handlers` 适用于能静态追到的 bgi_handlers 注册表。`aot` 需要与学王、φ 相同的目录、清单、生成语句和 ARITY/execute 结构，按当前作品分派次序配置 `dispatch`。`scripts` 与 `calls` 相对 game，排除测试、翻译副本与临时输出。输入有宏展开、动态注册、不同 init 命名空间或新语法时，改用手工记录或扩展[只读提取器](../scripts/bgi_extract.py)，核对注册全集，不能按猜测自动导入。
3. 不同架构可从 `manual` 开始。参考下面两段数据，替换成本作事实。一条记录只指向一个工程内的入口。`source` 取相对工程根路径加 `#行号`。`links` 或 `evidence` 可附原声明、具体分支和测试。版本号须有可核验的 `version_source` 或上文所述 `version_exe`，未知就用 `null`。已有自动提取器的工程从真实源码重建，标注只能补充已有入口。不要为了补一条记录替换整个工程的提取方式。
4. 人工修订放入 [annotations.json](../assets/bgi-kb/annotations.json)，按项目 id 和完整 key 保存。必要时用 `kind/key` 限定。可填 `effect`、`contrast`、`signature`、`arity`、`links`、`tags`、`warning`、`reviewed`。保留未核对字段，标明静态、主机、SDK、触摸或设备证据。不要手工改 snapshots 或 index.html。既有项目的[主题表](../assets/bgi-kb/topics.json)限定到明确的作品，新作品单独核对后再加入。
5. 在技能根目录执行下方单作更新。先审核差异、源码位置和调用计数。标注来源文件发生变化时会显示待复核。比对新源码后改正内容和行号，或仅在证据仍成立时更新 `reviewed` 日期。检查通过再把结论记入项目交接。技能更新后保留 profiles、annotations、manual、snapshots 和配套脚本。

示例工程对象，可放入 profiles 列表。

```json
{"id":"sample_v1","title":"待替换的作品名","engine":null,"version_note":"待核对原版 EXE","root":"E:/移植项目/示例","game":"game","adapter":"manual"}
```

相应的 `assets/bgi-kb/manual/sample_v1.json` 记录格式示例。下列数据仅演示结构，不能作为真实取证。

```json
[{"kind":"handler","key":"_Example","aliases":["Example"],"arity":2,"signature":"slot, wait","effect":"在此填写本作实际写回和等待行为","contrast":"在此填写与旧作的具体差异","source":"game/example.rpy#12","evidence":[["回归用例","tests/test_example.py#8"]],"status":"仅静态核对"}]
```

```powershell
python -B -X utf8 scripts/bgi_kb.py build --project sample_v1
python -B -X utf8 scripts/bgi_kb.py check --project sample_v1 --sources
python -B -X utf8 scripts/bgi_kb.py search _Example --project sample_v1 --exact --detail
python -B -X utf8 scripts/bgi_kb.py search _Example --exact --detail --limit 0
python -B -X utf8 scripts/test_bgi_kb.py
```

`build --project` 只重扫选中的工程，使用其他工程已保存的快照生成整页，无需其源码在线。`build` 全量重扫。`render` 仅重建页面。`check` 核对快照结构、引用与网页一致性，`--sources` 另查已登记文件的 SHA-256 和行号范围。新增文件、改变匹配范围、变更提取逻辑或 init 顺序后须重新扫描。来源变化、未定位注册或合同冲突应先调查，不能只修改数字消除提示。
