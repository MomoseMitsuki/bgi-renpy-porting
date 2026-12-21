# JHA 历史坐标样本

下方按旧版 bp2_out 的文本行号记录。当前工程请从[工程索引](projects.md)定位。样本中的 d=0 仅表示数值重合，不能单独证明命中语义和全覆盖。

Profile: **A (literal-push)**, composition = imagemap with full-screen 1280×720
state sheets.

## Result

After porting, **every bytecode-derivable hotspot and `Crop` reconciles at
`d = 0`**, and 3 items are declared unsourced.

## Ported (bytecode → port)

| Location | Hand-traced (before) | Bytecode (after) |
|---|---|---|
| `main_menu` ×7 | `(1070, 40+92k, 192, 88)` | `(1071, 41+92k, 190, 86)` |
| `quick_menu` text keys ×5 | `(614,692,44,19)` … | `(610,687,51,28) (664,687,53,28) (719,687,68,28) (789,687,65,28) (856,687,73,28)` |
| `quick_menu` icon keys ×6 | `(940,688,26,25)` … | `(939,687,28,28) (967,687,28,28) (995,687,28,28) (1023,687,28,28) (1051,687,28,28) (1079,687,28,28)` |
| `confirm` yes/no | h = 31 | **h = 33** |
| `gallery` BGM three keys | `(748,67,53,21) (840,67,56,21) (922,67,76,21)` | `(735,63,81,28) (828,63,81,28) (921,63,81,28)` — equal width 81, pitch 93 |
| `gallery` back / quit | `(866,675,154,45) (1025,675,154,45)` | `(866,675,154,25) (1026,675,154,25)` |
| `file_slots` quick / auto page | `(751,52,75,38) (833,52,75,38)` | `(757,64,70,20) (839,64,70,20)` |
| `slot_rects` (10 save cells) | `53/291/531/769/1009`, `112/381`, `218×259` | **`51+239k`, `113+267m`, `221×259`** |
| `episode_rects` (16) | `y = 115+67m`, `517×55` | **`x = 80+600*(i%2)`, `y = 114+68*(i//2)`, `520×56`** |
| `gallery_bgm_page1/2` (20 + 8) | `58/551`, `y = 108+56m`, `482×41` | **`x = 59+490*(i%2)`, `y = 107+56*(i//2)`, `484×43`** |
| history jump / voice `Crop` | `(1055,68,92,35) (958,68,92,35)` | `(1056,69,90,33) (958,69,90,33)` |

The last four are formula-derived; their ported tables carry a citation comment
naming the helper call or bytecode formula.

## Historical numerical matches

Recheck these against the current build's disassembly before using them.

`navigation` ×6 `(152+160k, 661, 154, 25)`; `page_rects` `(333+51k, 52, 47, 38)`;
save/load/copy/delete `(928/1004/1080/1156, 48, 70, 40)`;
settings apply/reset `(952,48,129,40) (1097,48,129,40)`;
history scroll keys `(1168,133,40,26) (1168,571,40,26) (994,686,152,25)`;
history thumb `Crop((1174,511,28,28))`;
`episode` back/quit `(866,675,154,25) (1026,675,154,25)`;
`gallery` page tabs `(241+152i, 52, 136, 38)`; `gallery` sidebar `(1066, 74*(i+1), 173, 64)`.

## Historical values without script evidence

The following values document gaps in an older port. They are unverified.
Trace the relevant scripts before using any of them for implementation or testing.

| Element | Rect | Why |
|---|---|---|
| settings tabs ×3 | `(333,52,128,38) (477,52,111,38) (604,52,273,38)` | no literal `x = 477 / 604` exists anywhere at `y = 52`; the `SGCnf000000` sheet yields only 4 rects, none on the tab row |
| skip / auto indicator | `pos (900, 15)` | `push_word(0x384)` occurs nowhere in any `.bpd` |

## Bytecode landmarks used

| Call site | Bytecode file:line | Rect |
|---|---|---|
| `confirm` yes / no | `bitmap.bpd:233 / 241` | `(473,461,151,33) (666,461,151,33)` |
| page tabs | `bitmap.bpd:2434…2482` | `(333+51k, 52, 47, 38)` |
| quick / auto page | `bitmap.bpd:2498 / 2506` | `(757,64,70,20) (839,64,70,20)` |
| save / load / copy / delete | `bitmap.bpd:2514…2538` | `(928/1004/1080/1156, 48, 70, 40)` |
| `navigation` ×6 | `bitmap.bpd:2689…2729` | `(152+160k, 661, 154, 25)` |
| history scroll / jump / voice | `bitmap.bpd:2804 2812 2820 2828 2836 2844` | see port |
| `main_menu` ×7 | `bitmap.bpd:3071…3119` | `(1071, 41+92k, 190, 86)` |
| `episode` back / quit | `bitmap.bpd:3196 3204` | `(866,675,154,25) (1026,675,154,25)` |
| gallery page tabs | `bitmap.bpd:3212 3220 3228` | `(241+152i, 52, 136, 38)` |
| gallery sidebar ×6 | `bitmap.bpd:3236…3276` | `(1066, 74+74i, 173, 64)` |
| gallery BGM keys ×3 | `bitmap.bpd:3585 3593 3601` | `(735,63,81,28) (828,63,81,28) (921,63,81,28)` |
| `quick_menu` ×11 | `bitmap.bpd:4474…4558` | see port |
| `episode` rows (helper) | `bitmap.bpd:~3400` `L02e80` args | `80+600(i%2)`, `114+68(i//2)`, `520×56` |
| gallery BGM vectors (helper) | `bitmap.bpd:~3520/3550` `L02e80` args | `59+490(i%2)`, `107+56(i//2)`, `484×43` |
| save cells (record loop) | `usdtwnd.bpd:2186` `L01426` | `51+239(i%5)`, `113+267(i//5)`, `221×259` |

## 复核

参考[查询与回归命令](ui-geometry.md)。本作四张表可使用 [jha-tables.json](../assets/jha-tables.json)。
原始 BP 和当前项目可能已变动，设置页签与指示器须另外追查，不以历史命中数作为本轮门槛。
