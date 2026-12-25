# 从原始输入到可追溯的证据

## 先认版本和有效输入

- 读当前项目配置、工作区改动、游戏 EXE 版本资源、补丁说明与原始目录。分别列出原封包、补丁包、散文件、汉化注入记录、工程覆盖、已导出的缓存。按本作的加载器、包内顺序、搜索路径与覆盖策略判定每个逻辑资源最终来自哪里。碰到多个同名文件时记录所有候选和胜出依据。引擎读的是哪个名称，必须追到加载处。
- 封包清单记录文件摘要、条目序号、原名、偏移、长度、压缩、解码后摘要、覆盖来源。保留路径和大小写，检查 Windows 可读而 Android 按原名找不到的资源。图片、声音、特效、库和系统脚本都纳入清单。不要只按译文目录统计原作内容。
- 同版源码可用时从本作调用方、宏、声明、表与最终消费者入手，再对照发行的字节码。实发版有差异时确认语言包或版本是否改变逻辑。仅有二进制时以本版本反汇编、调用数据流和原作运行证据为准。记录实际证据到文件、函数、标签或地址以及对应版本。反编译 C 易合并表、搞错函数归属和下标。
- 工具、原始素材和参考工程作为只读输入。把临时文件、导出和对照报告指向项目允许的独立目录。Windows 下路径常有空格、中文和方括号，用 `-LiteralPath`。避免在原目录运行会写日志、存档、缓存或改名的流程。

## 没有原版 EXE 时先查 OpenBGI

确认当前项目为 BGI 移植到 Ren'Py 后，优先读取本作原版 EXE 的版本资源。缺少原版 EXE 时，先查 OpenBGI。

1. **锁定作品。** 用发行商资料核对中日文标题，在 [OpenBGI 游戏清单](https://github.com/Cytlan/openbgi#games)查原名、罗马字和产品名。对照手头的原程序名、启动脚本或产品名记录，区分本篇、续作、体验版、重制版和语言版本。
2. **核对完整构建号。** 在本机 `docs/dev/versions.md`（旧版 `docs/versions.md`）按 `Executable` 和 `Product name` 找同一行，查不到就查[上游版本表](https://github.com/Cytlan/openbgi/blob/main/docs/dev/versions.md)。只将 `Engine version (build)` 用作引擎版本。`Compat` 是兼容值，[配置映射](https://github.com/Cytlan/openbgi/blob/main/src/core/version.c)给出 OpenBGI 的运行配置。同一配置可能供多个构建共用。
3. **保留依据。** 在[知识库](knowledge-base.md#记录-openbgi-版本依据)记录样本、产品名、版本表文件和行号、固定提交链接及发行版差异。作品能唯一对应但本地发行版未核实时，标明“OpenBGI 样本”。找不到对应行、多个构建无法消歧或证据冲突时，保留候选和原因，`engine` 留空。不要按年代、厂商或相似命令猜测。
4. **拿到原件后复核。** 以本作 EXE 和实际脚本为准。与样本不符时保留原引用并记录差异，发行版引起语义变化时另建工程 ID。命令实现和 UI 字段仍须独立取证。

《雪境迷途遇仙踪》对应 [`madokino.exe` 样本](https://github.com/Cytlan/openbgi/blob/e6e9e24790d72ed3c4162092062f7425e82223ab/docs/dev/versions.md#L36)，产品名 `MadoiShirokinoKamikakushi`。引擎构建为 `1.659.2`，[运行配置](https://github.com/Cytlan/openbgi/blob/e6e9e24790d72ed3c4162092062f7425e82223ab/src/core/version.c#L217)为 `1.659`，兼容值为 `1.72`。

## 缺少本机工具时从哪里获取

| 用途 | 上游仓库与下载 | 恢复时核对 |
|---|---|---|
| 剧情、库、BP、封包和 BM | [BGI Toolkit](https://github.com/Lite0812/bgi_toolkit) · [发布包](https://github.com/Lite0812/bgi_toolkit/releases) | Windows 预编译包完整解压，保留 `_internal`。检查 `BGI_Toolkit_cli.exe --help` 和本作实际需要的子命令 |
| 查 C 实现、版本差异和执行路径 | [OpenBGI](https://github.com/Cytlan/openbgi) · [发布包](https://github.com/Cytlan/openbgi/releases) | 查消费者要保留源码。文档目录可能随版本搬迁，可按 `versions.md`、`scncmds.c` 和下文符号搜索 |
| 旧工程的脚本汇编与反汇编 | [Bgi_asdis](https://github.com/KlparetlR/Bgi_asdis) | 对照旧工程采用的版本、脚本类型和输出格式 |
| 旧工程的资源浏览与转换 | [GARbro](https://github.com/morkt/GARbro) · [发布包](https://github.com/morkt/GARbro/releases) | 运行旧导入脚本前确认是否另需兼容的 `GARbro.Console.exe` 和 `Image.Convert.exe` |
| Ren'Py 源码和 SDK | [Ren'Py](https://github.com/renpy/renpy) · [8.5.3 SDK](https://www.renpy.org/release/8.5.3) | 8.5.3 是 φ 的本机基线。其他项目按各自记录选 SDK |

另见[宝石心学院两作公开工程](https://github.com/KlparetlR/JHA-RenPy_Public)的 `JHA1`、`JHA2` 和导入说明。对照本机工程时区分分支、许可和素材要求。

这些链接用于找回工具。复现旧结果时先看项目记录的版本、提交或文件摘要。若取不到原副本，抽查一份本作剧情和一份系统 BP，核对入口、参数、分支与资源引用后再批量转换。

## 本机 BGI Toolkit

本机根目录为 `D:\galgame tools\BGI_Tools\BGI_Toolkit`。先核实文件存在和 `--help`，不同副本的输出后缀与指令命名可能有差异。`BGI_Toolkit_cli.exe` 依赖同目录运行环境。源码入口为 `source/bgi_toolkit/cli.py`。若已有可复用反汇编，先比对版本与摘要。

以下是 PowerShell 命令示例，先把 `$pc`、`$exe`、`$arc`、`$out` 设为本作目录、原版程序路径、实际封包和新输出目录。`$profile` 从报告核实后指定。只执行当前任务需要的行，每一步检查 `$LASTEXITCODE`、输出数量、错误清单与代表条目。

```powershell
$kit = 'D:\galgame tools\BGI_Tools\BGI_Toolkit'
$cli = Join-Path $kit 'BGI_Toolkit_cli.exe'
& $cli bp-engine $pc --bp-exe $exe --json
& $cli archive list $arc
& $cli archive unpack $arc -o "$out\unpacked"
& $cli disasm "$out\unpacked" --bp-engine $profile --encoding utf-8 -o "$out\disasm"
```

- `archive list` 在此版本把列表写到控制台。保存可复核索引用解包清单或技能脚本的 `--list --out`。注意控制台代码页，持久文件实际解码后再检查名称。
- `bp-engine` 需要目标路径。检查 `confidence`、`evidence`、版本和指针标签布局。版本字符串不能按小数比较。剧情脚本格式 `--script-version auto/v0/v1` 与 BP 的 `--bp-engine` 分开选择。对历史版本、相对分支和 `f_07e` 歧义，核对实际地址、调用目标和字符串引用。切换 profile 后重新生成相关证据。
- `._bp → .bpd` 用于系统与指令取证。剧情与库以内容和入口识别，`._bs` 等转 `.bsd`。必要时检查 `inspect`、`disasm --help`、`decompile --help` 的 `--ir`、`--format c` 和适用的 BSD `--format rpy`。检查未知节点、导入、分支、符号与调用数，现成输出仅在满足项目的语义和恢复要求后使用。中文混合区按[运行层分册](runtime.md)分字段处理。
- `archive unpack --images` 可同时导出图片及头信息。单独查看 `image export`、`bm info/export`、`audio info/export`、`db`、`sdc`、`dsc` 子命令，分别核实参数和保存元数据。区分原文件、去封装数据和转码产物。原动画定义、GDB 和 DB 表各自有用途，不能把原 PC 存档自动当作移植端存档。
- **图片与声音。** 图像记录宽高、基点、透明、差分关系和颜色用途。若格式有基点有效标志，分别测试未指定和显式 `(0, 0)`，前者的默认原点由绘制入口决定。BW 核实循环区间、采样率与声道，勿把采样点直接当毫秒。若将参数写入成品图片或音频，用运行层的读取函数回读，检查转码或优化后是否丢失。
- **BM 动画。** 核对帧顺序、时长、循环、基点、合成与结束行为。若脚本控制单帧，保留逐帧控制能力。只需连续播放且能还原透明度时，可将每帧左半幅设为彩色画面、右半幅设为同步灰度遮罩，转码后用 Ren'Py 的 `Movie` 启用 `side_mask=True` 播放。按文件内容确认编码，在目标平台的明暗背景上检查半透明边缘、循环接缝和结束帧。由颜色推算的透明度须注明近似并对照原版。
- **BM 循环与结束。** 按原作脚本和动画定义确定播放次数及结束画面。[Ren'Py 的 `Movie`](https://www.renpy.org/doc/html/movie.html#Movie) 默认 `loop=True`。一次性动画显式设置 `loop=False`。例如，并排遮罩动画播完后需停在末帧时，用 `Movie(play=path, side_mask=True, loop=False, keep_last_frame=True)`。若播完应消失，保持 `keep_last_frame=False`，并检查 `image` 或 `group` 是否让画面残留。验收时观察播放结束后的画面，确认没有意外重播、消失或残留。
- 封包以魔数识别。`PackFile    ` 每条 32 字节、名称区 16 字节，`BURIKO ARC20` 每条 128 字节、名称区 96 字节。两者头均 16 字节，偏移相对索引末尾，名字按第一个 NUL 截止。依据 `archive_tool.py::read_archive` 和 OpenBGI `src/core/arcread.c`。同一作品可以混用。例如 φ 的 `sysprg.arc` 为 PackFile，`sysgrp.arc` 为 ARC20。禁止按 16 字符前缀合并资源，连续性只辅助检查。技能内 [unpack_bgi_arc.py](../scripts/unpack_bgi_arc.py) 用 `--arc 路径 --list` 只读索引，`--out-dir 新目录 --only ._bp` 复制原始载荷，遇到同名或压缩条目需要完整解包时改用 Toolkit。

## 查 OpenBGI 时跟踪消费者

本机 `D:\galgame tools\BGI_Tools\openbgi-main` 是分版本的 C 重实现。先读[对应的版本表](#没有原版-exe-时先查-openbgi)和 `inc/bgi/version.h`。以数值、参数出栈、分支和写回核对 Toolkit 名称。`src/vm/opset.c` 与各 `ops_*.c` 注册表有版本门槛。对照样本时明确引擎版本、未实现分支和实测范围。

| 待核实问题 | 搜索入口 |
|---|---|
| 场景指令、框架包装、间接调用 | `docs/scenario.md`、`src/scn/scncmds.c`、`src/vm/userop.c`。同时查本作系统 BP、库与包含文件 |
| BP 算术、指针、调度、条件跳转 | `docs/vm.md`、`src/vm/ops_base.c`、`ops_ext*.c`、`thread.c`、`sched.c` |
| 图像、基点、合层、BM、特效 | `src/vm/ops_gfx*.c` → `src/gfx/bmpops.c`、`sprite.c`、`compositor.c`、`bmseq.c`、`effector.c` |
| 面板、鼠标、按住、等待、文字 | `docs/panel_system.md`、`src/sys/panel.c`、`sprpanel.c`、`input.c`、`src/wait/wait*.c` |
| 语音、BGM、影片、历史和保存 | `docs/sound.md`、`src/vm/ops_snd.c`、`src/snd`、`src/gfx/movie.c`、`src/sysobj/history.c`、`flags.c` |
| 补丁优先级、封包索引、资源路径 | `src/core/arc.c`、`arcread.c`、`loadfile.c`。同时检查本作的启动注册和补丁加载代码 |

例如 Toolkit 的 `grp1_surface_create_and_blit` 对应 BP `90 1F`，从 `src/vm/ops_gfx0.c::Opcode_Gfx0_BmpCloneRect` 核对。工具名的数字与 C 文件后缀未必相同。遇到 `grp1(0xNN)` 等旧输出，用对应版本重新反汇编或先核 opcode 映射，避免整批扫描返回空结果。
