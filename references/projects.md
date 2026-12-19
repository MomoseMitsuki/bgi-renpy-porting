# 从已有 BGI 移植工程查证

按编号、宏名、作用或源码查找时，先查[离线知识库](../assets/bgi-kb/index.html)或按[查询与增补说明](knowledge-base.md)运行命令行。下面保留各工程的布局、手工源码和专项验证入口。

按问题读取下列本机路径。路径可能随清理和版本变化，先检查存在性、当前分支、交接顶部和生成方向。生产工程、源码模板与打包暂存可能不是同一份。旧报告只用于寻找案例。

| 工程与入口 | 优先看的源码和证据 | 可复用的判断 |
|---|---|---|
| `D:\学王 项目移植`，产品 `学王_renpy\game` | `docs/ARCHITECTURE.md`、`COMMAND_CONTRACTS.md`、`UI_GEOMETRY.md`。`tools/convert.py`、`emit.py`、`contracts.py`，持久源码 `src/gakuou_commands_*.py`、`00_statement.rpy`、`16_history.rpy` | 从原封包建清单、命令按族分派、带返回地址的交互步骤、语言映射和真实触控探针。1.535 的 `f_12c` 需查快进状态消费者，用上一句点击锁存会跳过说明板。PSP 追加内容、作品宏和界面表是特例 |
| `E:\命运线上的φ`，产品 `UnmeisenjouNoPhi\game` | `tools/scenario_translation.py`、`audit_calls.py`、`audit_reference_reuse.py`、`emit.py`、`command_inventory.py`、`emission_flow_audit.py`。`game/phi_runtime.py`、`phi_graphics.py`、`13_gestures.rpy`、`phi_swipe.py`、`27_flow.rpy` 与 `reports/gui/README.md` | 对照 1.599 原始源码、受控翻译覆盖、脚本与库统一生成、悬挂调用、颜色命中、流程图解锁、同档双进程复验。手写层就在产品中，`game/generated` 由工具写。`D:\galgame tools\BGI_Tools\UnmeisenjouNoPhi 使用素材\Script` 下 `Include/BSS.h`、`Framework.bsc`、`Product.bsc`、`Slash.bsc` 仅直接证明本作 |
| `E:\移植项目\炼爱秘仪`，产品 `ArcanaAlchemia\game` | `reports/README.md` 指向 `phase1_inventory` 至 `phase6_android`。持久层 `tools/project`、`tools/reference_runtime`，查 `bgi_character_runtime.rpy`、`bgi_mask_runtime.rpy`、`bgi_cutin_runtime.rpy`、`bgi_motion_runtime.rpy`、`bgi_voice_group_runtime.rpy` 和 `tools/check_cutin_transition_pixels.py` | 复合立绘、槽位遮罩、旧帧退休、运动时钟、多路语音和过渡采样。先确认装配与覆盖顺序，历史分章文件不作为新作架构。详见[历史案例](verified-examples.md) |
| `E:\移植项目\宝石心学院\JHA_Renpy` | `game/bgi_statement.rpy`、`BGI_Func.rpy`、`bgi_settings_runtime.rpy`、`bgi_save_thumbnails.rpy`、`bgi_history.rpy`、`screens.rpy`。`docs/自动模式原版BP取证.md`、`文字速度原版BP取证.md` | `python early` 注册语句，解析后冻结字面量，执行时恢复可回滚列表。区分存档前采图、实际写档、自动模式、确认退出和取消。可用[一代坐标表](../assets/jha-tables.json)校准表格验证器 |
| `E:\移植项目\宝石心学院\JHA_Renpy-jha2` | `game/bgi_statement.rpy`，核心在 `game/script/sysgrp/BGI_Func.rpy`、`bgi_rendering.rpy`、`jha2_gui.rpy`。`tools/check_bgifunc_migration.py`、`analyze_rpy_params.py`、`convert_bm.py`，`tests/test_background_waits.py`、`run_mask_transition_sdk.py`、`run_history_virtualization_sdk.py` | 验证预约队列、背景等待、场景切换、缩略图与长历史。等待背景时观察相关对象，检查人物和影片预约未被意外提交。独立测试入口与正式启动隔离。两代需分别核对坐标、逻辑分辨率和文件位置 |

### 奇异恩典与魔卡魅恋

| 工程与入口 | 优先看的源码和证据 | 可复用的判断 |
|---|---|---|
| `E:\移植项目\奇异恩典`，产品 `AmazingGraceML\game`，索引 `grace` | `tools/disasm.py`、`tools/story.py`、`disassembly/*.json`、`reports/story_audit.json` 和 `reports/runtime_reuse.md`。从 `00play.rpy` 的 `ag_dispatch` 追到 `runtime/visual.rpy`、`effects.rpy`、`particles.rpy` 和 `ui/screens.rpy` | 本机 EXE 1.672.1，BP 解析配置 1.687。比较原始操作数、转换器中间事件和实际 `grace` 语句。`f_PrintMessage` 会重组参数。画作选择、工作区 0、一次性延迟、预约和雪粒子都要核对本作消费者 |
| `D:\moka`，产品 `MagicalCharming\game`，索引 `moka` | `port.config.json`、`tools/story_ir.py`、`tools/convert_scripts.py`、`tools/local_story.py`。从 `python-packages/moka_bgi/core.py` 追到 `bgi_runtime.rpy`、`bgi_audio.rpy`、`local_story/framework.rpy`、`product.rpy`、`cardselect.rpy`、`yuzuriha.rpy` 及 `docs/` | 本机 EXE 1.656.3，BP 解析配置 1.573。分别检查合同、转发层、专用缓冲区执行器、表达式读写和库标签。`_BS` 的预约位在第 16 项，`_BSP` 插入该位。`_CardSelect` 按任务号分派。检查卡牌 GF2、输出缓冲和返回值 |

## 判断一个函数能否迁移

1. **先取目标全集。** 把调用方、包装层、库导出、原生编号、实际参数和控制流分别建索引。遇到 `_Draw…` 之类名字，先沿宏和注册表追到最终实现。工具生成的名字、同名 Python 函数、别名、已转换为 Ren'Py 原生跳转的调用要分列。
2. **逐个参考追分派。** 查 `ARITY`、`bgi_handlers` 初值和后续更新、`init` 顺序、装饰器、别名、转发表和实际实现。优先静态读取 AST 和明确的字面量，不在当前环境加载他作的 init。看不到动态覆盖就写未知。参数数量要区分一个 `params` 容器、注入的 state/backend 与脚本实际参数。
3. **比较同一组字段。** 目标来源、输入顺序与类型、缺省、值域、位标志、地址/写回、返回、资源和坐标、队列与提交、阻塞、跳过、退出、存读档、依赖以及验收证据。来源不足时列出下一处要查的消费者。
4. **按证据归类。** 同名异参先拆适配层。同参异义只共享已证明相同的机制。同名同参但缺行为证据仍属候选。目标有独有机制则独立实现。直接复用要能说明依赖、行为和本作正反例。多工程重叠按目标命令去重，报告分母和未知数。
5. **优先补共享缺口。** 依据目标实际调用频次、阻断性和共用依赖排序。命令注册齐全后继续查未覆盖的实参、未接通资源和不完整的并发路径。

## 其他会话给出的检验问题

- 《恋想关系》的计划区分同名候选与实测复用。遇到 Doosle、CHART 等专有系统，先画出入口、解锁、输入、失败与返回，再评估通用框架的覆盖。规划数字不能迁给另一作。
- 《魔卡魅恋》的 GUI 与运行层可分别工作。卡片选择要在真实选择前存档、读档改选、核对分支，不能只验静态按钮。命令全部注册后仍要排查并发预约和后段资源。
- 《奇异恩典》的 Logo 语音、界面淡入淡出、滚动与画作选择各自有时序。以原作读取的开关、音频结束和实际手势复验，不统一套用某个毫秒数。
- 《命运线上的φ》的重复闪现可由连续触发表情特效导致。先将录像时间点对齐来源、角色和触发次数，再决定是否属于丢层或重复提交。
