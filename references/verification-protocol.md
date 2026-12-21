# UI 数值复核与失败案例

先按[脚本取证流程](ui-geometry.md#从各个逆向脚本还原一页界面)取得本作所有 UI 数据。**预期值必须独立来自逆向脚本。** 禁止把当前 `.rpy`、旧测试快照或截图量出的值写入预期表再验证自身。

1. 从逆向脚本逐项对照移植，查漏掉的控件、状态、提示音、回调和条件分支。再从移植反查脚本，核对常量、公式、文字样式、默认行为和返回值。把图集坐标、逻辑画布、物理屏幕分别记录。
2. 统一坐标系再比较。scan_geometry 的 d 是与最近字面量窗口的四分量最大绝对差。d=0 仍可能匹配到别的对象或源裁切。非零可能来自取整、公式、间接构造、私有画布或选错对象。对同控件同空间的精确值要求逐项一致。为公式、动态值和未找到来源的控件另列依据。
3. 从本作脚本的建表和访问循环独立取得行列、起点、步长、数量和单元尺寸，写入 `verify_tables.py --spec` 对应的规格。无规格只能发现表，省略 `count` 无法检查缺尾行。动态表达式、非矩形命中或原作有意重叠时，改验对应算法和输入优先级。
4. 选中心、四边内外、透明点、遮挡、禁用、滚动上下界、按住拖出和释放，比较可见状态、接收者与动作。数值与输入结果都记录。
5. 每页列出已核实项、遗漏项、未找到来源项和冲突项。缺项时回查本作相关脚本中的调用和覆盖关系。只要验收范围内还有 UI 数据未能追溯或复算，就不能判定该范围通过。脚本核对与实际交互测试分别记录。

例如，样例 [minimal.bpd](../assets/selftest/minimal.bpd) 第 6 至 9 行把 `SGTest010000` 注册到 `0x100`，第 15 至 16 行从该表面按 `(100, 200, 30, 40)` 裁切到 `0x200`。这些行能说明源矩形。要填目标位置和点击区，还得找到后续绘制与输入分支。即使移植中的 `hotspot` 恰好也是这四个数，仍不能据此通过验收。

## Failure catalogue (all observed)

**1. Wrong window of a push run.**
Took the first four values of a run that started with `push dst; …; push src`.
Fix: scan **all** length-4 windows of the run.

**2. Trusting the C decompilation's function attribution.**
The decompiler merged a stride-5 record array with a stride-40-byte widget record
and misnamed the containing function (`bpd_bitmap_L01eb8` claiming a settings-tab
coordinate). Fix: parse the bytecode **text**; the four pushes immediately before
the call are the arguments.

**3. Assuming a crop rect is a screen rect.**
Save-slot crop origins were `(572, 568)` while the port used `(53, 112)`. Not a
bug on either side: the crop came from a private canvas. Fix: measure the source
image and trace its final placement and hit test.

**4. Nearest-neighbour match latching onto the wrong candidate.**
With only the "first four of a run" candidate set, JHA's main-menu rects matched a
`usdtwnd` candidate at `d ≈ 167`. Fix: all-windows candidate set dropped it to
`d = 2` (and then `0` after porting).

**5. Back-filling from pixels.**
A hitbox is normally a few px larger than the visible glyph or frame. Deriving
rects from image differencing yields the *visible* box and silently shrinks the
click target. Use pixels to locate the widget. Trace its input test in the
disassembly and leave the hitbox unresolved until the script evidence is complete.

**6. Editing a table without re-running the overlap check.**
Changing a step from 67 to 68 while leaving the cell height at 55 turned
non-overlapping rows into overlapping ones. Fix: Assertion 2 after every table edit.

**7. Treating a descending record pair as a coordinate.**

Record fields commonly place flags, dimensions, resource IDs, and positions next
to each other. The linker checks each axis against the real `WxH`, rejects
registry/flag/dimension pairs, and marks a record with multiple possible pairs
as `ambiguous_record`. A valid-looking pair without a record consumer is still a
candidate, not a verified coordinate.

## When nothing can be sourced

Record the missing field and the next script or consumer to inspect. For grids,
follow the creation loop. For decorations, trace the parent origin and offset.
For dynamic widgets, recover the formula and input sources. Keep earlier port
values only as comparison evidence. An unsourced field remains unverified.

The JHA pass ended with **3 such items** out of 53 hotspots
(the three settings tabs — no literal coordinates exist anywhere in the bytecode
for them; the `SGCnf000000` sheet only yields four rects, none on the tab row).
That historical result only describes the investigated BP and scanner coverage.
