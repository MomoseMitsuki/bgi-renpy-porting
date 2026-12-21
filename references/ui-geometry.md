# UI 数据取证、坐标与命中

## 从各个逆向脚本还原一页界面

**所有 UI 数据都要从本作当前版本实际加载的逆向脚本中取得。** 先查原版、补丁和语言覆盖顺序，分清本次入口与相似的试用版、鉴赏、回想或其他模式。逆向结果应能定位回原文件和指令。扫描器只提供线索，原作源码、宏定义和 OpenBGI 可帮助解释指令，最终要核对本作实际执行的脚本和分支。

1. **从原作列清单。** 从页面的创建、进入、刷新、事件循环和退出查起。遍历关联的系统 BP 反汇编（`._bp → .bpd`）、剧情和库反汇编（如 `._bs → .bsd`）、公共函数、宏展开和数据表引用。把每个控件、条件项、隐藏项、弹窗和提示出现的条件列出。只搜索移植端已有控件会漏掉尚未实现的功能。
2. **跨文件追同一对象。** 按调用点、传参、资源 ID、实例索引和生效时段，串起资源注册、公共控件初始化、页面覆盖、绘制、输入判定、事件处理和返回。记录最终生效的赋值与触发条件。注意 ID 复用、延迟回调、语言切换和二次覆盖。一个脚本里只找到素材名时，继续追使用它的其他脚本。
3. **逐字段取值。** 直接常量记原值和单位。动态值记录脚本中的公式、变量来源、索引范围、条件、取整、边界和坐标变换。若脚本读取图片头、字体度量、语言表或配置项，须同时证明读取指令、实际资源或表项及使用方式。按原规则计算，禁止把测得的一帧结果写死。
4. **核对后再改。** 在项目已有取证表或[检查表](../assets/project-checklist.md#每个界面与输入系统)记录文件、函数或标签、行号或指令偏移，连到对应的 Ren'Py 字段和测试点。重复行可以共用已核实的公式，标明适用范围及例外。修旧页时按相同标准反查现有常量、样式继承及框架默认行为。

| 要还原的内容 | 必须从相关脚本核对的数据 |
|---|---|
| 素材与显示 | 资源名、注册 ID、语言与状态映射、源裁切、目标坐标、基点、宽高、缩放、透明度、层级、裁剪和可见条件 |
| 文字与列表 | 文本来源、字体与回退、字号、颜色、描边、对齐、行距、换行、页数、每页数量、滑块行程、步长、吸附时机及首尾边界 |
| 命中与输入 | 实际热区、透明或色图规则、焦点顺序、禁用条件、按下与松开、拖动取消、滚轮、手势、按键及输入优先级 |
| 状态与反馈 | 初值、进入和返回时恢复、选择与解锁条件、状态切换、动画与等待、提示内容与时机、声音 ID、回调、返回值、变量写回和持久化 |

**缺少依据时**，先查公共初始化、封装参数、间接表、动态加载和补丁分支。引擎默认行为须追溯到本作脚本如何触发，不能用其他版本的默认数值填空。仍缺失或相互冲突的字段记为 `unresolved`，列出已查位置、冲突和下一处要追的调用。旧实现保留现场供比对，不能充当已核实值。只推进证据齐全且不依赖缺项的部分。

截图、叠图、像素差分、运行日志和鼠标或触屏实测用于定位偏差和复验。发现偏差就回查脚本中的赋值、换算和实际分支，禁止按画面挪几个像素、另加补偿或套用其他作品的参数。用户明确要求的额外适配与原作数据分开记录。

原 UI 几何技能的脚本、夹具和案例都在本技能内。下面示例用 PowerShell 及 Python 3，叠图与自测需要 Pillow。`$bp` 指向直接包含 UTF-8 `.bpd` 的目录，`$out` 是新建的诊断目录，`$arc` 为实际图像包，`$images` 为已导出的原尺寸图片目录，`$rpy` 为手写屏幕文件，`$res` 为本作逻辑分辨率字符串，`$name` 为素材原名。使用其他主目录时从当前 `SKILL.md` 的位置解析脚本。

## 先按问题选工具

```powershell
$skill = Join-Path $HOME '.codex\skills\bgi-renpy-porting'
$s = Join-Path $skill 'scripts'
python -X utf8 -B "$s\scan_geometry.py" --bpd-dir $bp --census --out "$out\census.txt"
python -X utf8 -B "$s\query_asset_geometry.py" --bpd-dir $bp --name $name --resolution $res --arc $arc --context 12 --json-out "$out\query.jsonl" --report-out "$out\query.md"
python -X utf8 -B "$s\map_assets_to_coords.py" --bpd-dir $bp --resolution $res --arc $arc --out "$out\map.txt" --jsonl-out "$out\map.jsonl"
```

- **只有游戏文件。** 先按[工具分册](toolchain.md)确认 profile 和有效补丁，解包、解压、反汇编系统程序。`archive unpack --images` 或 `image export` 保留图片头和基点。已有合适 GARbro 与 Image.Convert 时可在空目录使用 [extract_bgi_ui_assets.ps1](../scripts/extract_bgi_ui_assets.ps1)，只处理导出副本，复核转换失败计数。不同包同名资源要单列。
- **只查一个元素。** 直接跑 `query_asset_geometry.py`。允许指定 `--asset-dir` 取 PNG/WebP 尺寸，`--arc` 可省略。保存名称、注册 ID 历史、格式串、循环上下限、源表面、文件和行号。`sys_title_011` 一类旧名称可以只得到 `literal_reference`，继续查对应 `copystack` 和面板设置函数。查不到时检查语言表、旧版指令拼写、动态名称和补丁覆盖。
- **盘点整作。** 批量工具 `--arc` 与 `--asset-dir` 二选一，`--prefix` 可缩小范围。核对“有几何线索 + 仅有引用 + 未匹配 = 过滤后的资源数”。JSONL 是证据行，一图可能多行。分桶守恒不能证明命中了全部控件。目录模式按同名主干归并，重复项回到封包清单。缺少静态引用不能判定可以删图。
- **只有崩溃日志。** 用 [map_trace.py](../scripts/map_trace.py) 的 `--bpd-dir $bp --trace $trace --context 3 --out "$out\trace.txt"`，或给 `--frame title._bp:0x27ce` 等实际程序和 IP。可重复给帧，配合 `--code` 和 `--bpop "$kit\source\bgi_toolkit\asdis\bp\bpop.py"` 解读指令名。支持 `title._bp.bpd` 和 `title.bpd`。用同版反汇编核对 IP 基址、分支和标签，结果只圈定区间。Ren'Py 的异常另从实际生成语句回查来源映射，不把 Python 行号当作 BP 地址。

## 判断指令形态

按界面选择方法，同作可以混用。运行 `--census` 后先确认文件数与已知样本。只有字面量、没有识别出的几何调用时，检查旧输出 `grpN(0xNN)`，不要直接判“本作无坐标”。先用本作能核验的一项校准，再扩大扫描。

| 证据 | 下一步 |
|---|---|
| 连续 `push_word/byte` | `scan_geometry.py --bpd-dir $bp --rects --windows 4` 取调用前的窗口。`--all-windows` 放宽到数组准备。含 dst/src 的序列要取正确参数尾部 |
| `pushx(mode,[...])` | `--vectors --min-values 4` 找相邻轴数组。非负向量模式为 mode+1 个值，负模式可能是标量。核对长度、起点、索引顺序、计数与消费循环 |
| 结构写入 | [dump_record_fields.py](../scripts/dump_record_fields.py) 用 `--bpd-dir $bp --summary` 查字段统计，再给 `--file` 与 `--fields`。在 `link_name_to_coords.py` 中显式指定本作 `--x-field --y-field --id-field` 和 `--resolution`。默认偏移只对应历史样例 |
| 注册与状态组 | [link_name_to_coords.py](../scripts/link_name_to_coords.py) 用 `--bpd-dir $bp --dump-registry` 查注册历史，`--names A,B` 查指定项，`--records --filter 片段 --resolution $res` 看结构候选。区分持久 ID、临时表面及复用时间。检查字符串数组、格式串、拼接、嵌套循环、存在性探测和实际加载 |
| 帮助函数、动态表和面板 | 追调用实参、基址、步长、行列、实际注册个数、状态分支和原点。检查分辨率、条件项、关闭态、范围端点。用运行记录复核命中的脚本分支，无法归属时保持未验证 |

详细证据见[指令语义](engine-rules.md)、[多种编码样例](vendor-profiles.md)、[名称到坐标](name-to-coord-linking.md)、[JHA 历史坐标](jha-verified-map.md)。历史样例中的特定地址、ID、命名、分辨率和默认偏移都需重查。扫描报告里的 `file:L123` 常指文本第 123 行，区别于 BP 标签 `L0007b`。

## 从图到可点击控件

每项记录 `资源名/语言/状态 → 注册位置与时段 → src 及裁切矩形 → 目标对象与变换 → 逻辑屏幕位置 → 实际命中规则 → 动作/返回`。一张图可以供多个不同按钮使用。

- `source_crop` 在原图内部。即使图片恰好与画布同尺寸，也需确认原点、缩放、视口、父级、滚动、动画和实际命中读取方式。`screen_position` 仍需核对宽高、可见性、遮挡和输入优先级。无透明度命中时显式对齐矩形策略。有透明度或专用色图时按原逻辑像素取样。
- 整张正常、悬停、按下、选中、禁用图优先直接绑定 Ren'Py `imagemap` / `hotspot`，不另导出每个裁剪按钮。私有图集在运行时按源矩形取图并独立定位。点击区单独追到输入判定，不能按可见像素或图集边界推定。
- `verified` 只适用于这一行明示的关系。注册名不证明位置，裁切不证明输入。`strong_candidate`、`candidate`、`unresolved` 都需要继续核实。多个可能位置、字段碰巧递减、邻接名称、格式展开、仅靠默认偏移、存在性条件都不能单独确认为热区。

## 实例　《学王》的新游戏按钮

1. 对原 `sysprg.arc` 用 1.535 profile 反汇编。查 `sys_title_011` 可以在 `bitmap.bpd` 的 `L00e97` 一带找到字符串。数组从 `0x700` 加载，首个按钮的 normal 是 `0x703`。原尺寸 PNG 为 202×57。引用和尺寸不足以确定位置。
2. 查 `title.bpd` 的 `L02774`。第一个位置元素是 `0x6a,0xfa`，经索引写入 0xC4 字节的按钮记录，结合窗口原点得到 (106,250)。记录偏移 `+0x30` 的命中位图值为 -1。
3. 对照 OpenBGI `inc/bgi/panel.h` 的 `SpriteButton`、`src/sys/sprpanel.c`、`src/sys/panel.c::Panel_MakeHitObject`、`src/gfx/bmpmgr.c::BmpMgr_GetInfo` 和 `src/gfx/dispobj.c::DispObj_HitTest`。禁用时传 -2，存在有效位图时才建像素掩码。此处 -1 对应无掩码，按本版重实现推得矩形 `106 ≤ x < 308, 250 ≤ y < 307`。
4. 项目旧文档写 alpha，手写 `src/15_ui.rpy` 使用 `focus_mask True`。保留这个冲突作为待实测项。可选矩形内透明点、可见点和矩形外点，对原 PC 与移植版分别记录悬停和点击。在核实前不能把静态推断说成原 PC 实测，也不能据此改动其他按钮。

## 回归

```powershell
python -X utf8 -B "$s\img_dims.py" --dir $images --recursive --resolution $res --names $name
python -X utf8 -B "$s\scan_geometry.py" --bpd-dir $bp --match $rpy --out "$out\match.txt"
python -X utf8 -B "$s\verify_tables.py" --rpy $rpy --spec $spec --out "$out\tables.txt"
python -X utf8 -B "$s\render_geometry_overlay.py" --asset-dir $images --bpd-dir $bp --resolution $res --filter $name --out-dir "$out\overlay"
python -X utf8 -B "$s\selftest.py"
```

`--match` 只识别字面量 hotspot/Crop。`d=0` 是最近窗口四个数字相等，仍需确认同一控件和空间。动态表、投影、不同缩放和屏幕语言表达式另验。`--spec` 传本作公式和数量，省略只列出表。示例见 [JHA 表](../assets/jha-tables.json)。叠图仅支持可解析的整屏状态循环，检查 manifest 中 rendered/skipped 和实际数量，不能把叠图当成新素材。再按[数值复核](verification-protocol.md)和[界面联调](interaction.md)测试可见、禁用、中心与边界的实际输入。
