# 炼爱秘仪：可追溯案例

这些是定位参考，不是供新游戏直接复制的固定参数。记录整理于 2026-10-22。

另见 [献给蔚蓝之海的新娘：本对话失误与证据](bride-lessons.md)，补充统一转换、整体透明度、Ruby、选项存档、字体、真实回想及原生加载图。两作合同保持分离。

## 本机项目

| 用途 | 2026-10-22 历史路径，现行位置见[工程索引](projects.md) |
|---|---|
| 当前项目根目录 | `E:/移植项目/炼爱秘仪` |
| 原游戏 | 根目录下 `【PC】炼爱秘仪` |
| 产品 | 根目录下 `ArcanaAlchemia` |
| 持久源码 | 根目录下 `tools/project`、`tools/reference_runtime` |
| 同社参考移植 | `D:/yizhi/HarukaAonoHanayomeni` |
| 本案例验证 SDK | `D:/yizhi/renpy-8.5.3-sdk` |

新项目的目录与 SDK 必须重新发现；不要用当前命令覆盖别的游戏。

## 耳朵差分错误

原作段落：`chapter_00com_09.rpy`，消息 `000065`，调用 `_BS_P` 的末尾覆盖值为 `2`。

已确认的这一框架合同，以下全部从零编号：

| 入口 | 资源尺寸 | 扩展差分覆盖 |
|---|---|---|
| `_BS_P` | `params[24]` | `params[26]` |
| `_BS` | `params[24]` | `params[27]` |
| `_DBS_P` | `params[18]` | `params[19]` |

此外 `_BS_P[23]` 是倍率；`_BS[25]` 是调度标志；`_BS[26]` 是遮罩参数。`_BS` 转 `_BS_P` 时不能把调度标志带进遮罩位。

证据链：Framework 的 `_BS_P → _BS → _CBS/_DBS`，工作变量 79，再到 Product 的扩展层选择。相关反汇编在 `reports/phase1_inventory/disassembly/data01000` 的 Framework/Product 文件中。下标适用于经该证据链核实的框架，不能仅凭宏名相同就复用。

错误资源：`L_fin_1_d_1fx11`。正确资源：`M_fin_1_d_1fx12`。随后普通表情应恢复 `M_fin_1_d_1fx11`，并保持相应位置与倍率。

两组资源画布都为 1600×1300，只有内容范围变化，所以“画布宽高没变”不足以检测这次错误。

实现参考：`tools/reference_runtime/bgi_character_runtime.rpy` 的 `bgi_character_definition` 与调度方法；同目录 mask/cutin/motion 的其他入口也需保持一致。

测试：`tools/tests/character_extension_check.rpy`。报告：`reports/phase4_project/ui_check/20261021-203905-touch/validation.json`。

## 人物框闪全身与退场残影

原作段落：`chapter_00com_20.rpy`，消息 `000034 → 000035 → 000036 → 000037`。

旧实现的震动渲染器持有人物定义，却每帧查询实时的 `bgi_mask_links` 和源槽位。`_FBS` 或 `_DrawScene` 清掉数据后，旧 Dissolve 仍在显示同一 dynamic displayable，因而出现未裁切的全身。

修复是捕获、退休视图及源数据，保证旧画面不受清表和槽位复用影响；不是把 mask 判定分支删掉，也不是让全身先显示再盖住。

实现参考：

- `tools/reference_runtime/bgi_mask_runtime.rpy`：capture、retire、snapshot picture。
- `tools/reference_runtime/bgi_motion_runtime.rpy`：quake 的 mask view，以及 motion 的文件遮罩。
- `tools/project/arcana_runtime.rpy`：替换 mask 之前退休旧视图。

原脚本在该段正常展示 `bg_DOT_G`。保留原作背景，只修正退场生命周期，不能把该素材批量去绿。

测试：`tools/tests/cutin_transition_check.rpy`、`tools/check_cutin_transition_pixels.py`。报告：`reports/phase4_project/ui_check/20261021-211613-touch/validation.json`。三段真实转场分别捕获 30、30、24 帧；另有清人物、清背景、清源、重置和复用的前后像素检查。

## CG 与鉴赏 BGM

CG 页面实现参考：`tools/project/arcana_screens.rpy` 的 `arcana_extra`。该案例每页 12 项，按分类目录取页数，再裁剪原素材页码按钮集合。12 是该作品布局，不是通用常量。

背景音乐参考：`tools/project/arcana_ui_runtime.rpy` 的 `arcana_music_pause_background`、`arcana_play_music`、`arcana_music_stop`。首次试听记录各背景频道暂停状态，换曲保留原快照，停止和退出恢复。

报告：`reports/phase4_project/gallery_bgm_fix.md`。该修复明确纠正过一次错误方案：不能在进入整个鉴赏界面时就暂停标题 BGM。

## 语音重播：参考代码仍须审查

记录整理时：

- `tools/project/arcana_completion.rpy` 有历史语音快照和 `arcana_history_voices(entry)` 判定，历史按钮根据条目语音显示。
- `tools/project/arcana_screens.rpy` 的当前对话框 `arcana_voice_replay` 仍存在无条件构建按钮的写法。
- `tools/reference_runtime/bgi_voice_group_runtime.rpy` 维护语音组归属；`arcana_ui_runtime.rpy` 还处理普通 voice 入口。

这些位置只作为诊断入口。不能把“历史有判断”推成“当前句也正确”，不能宣称无语音按钮问题已由本知识整理任务修复。需要按手册的有声/无声序列逐句验收。

## tip、开场与 APK

原素材 tip 入口在 `tools/project/arcana_screens.rpy` 的 tip/notify/quick controls。该 SDK 的默认 skip_indicator screen 已覆盖为空，只保留右上原素材快进提示；不要仅假定设置一个配置布尔值就能隐藏所有默认 screen。

开场证据与范围：`reports/phase4_project/opening_restoration.md`。该报告仅对已有比对范围作结论，不声称所有开场帧都与原作逐帧完全一致。

上一轮共享修复的全路线报告：`reports/phase5_playback/full-audit-cutin-ear-final.json`，四条完整路线共 134 个不同章节通过。该结果不能代替新游戏、新改动或未覆盖 GUI 的测试。

打包校验：`reports/phase6_android/apk_verification.json`。根目录当时最终文件名为 `炼爱秘仪 内测版 v0.1.4.apk`，而内部版本仍是 0.1.0。这是“文件名不能证明 APK 版本”的实际例子，后续打包应主动核对，不能继续靠改名管理版本。

本轮只编写知识与技能，未修改该游戏运行时、修复语音按钮或重新打包，也未重新进行安卓实机验证。

