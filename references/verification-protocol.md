# UI 数值复核与失败案例

命令与参数见[坐标分册](ui-geometry.md)。

1. 按页面清点有效、锁定、隐藏、条件和动态控件。标明来源、状态、绘制目标、命中消费者和实际动作。把图集坐标、逻辑画布、物理屏幕分别记录。
2. 统一坐标系再比较。scan_geometry 的 d 是与最近字面量窗口的四分量最大绝对差。d=0 仍可能匹配到别的对象或源裁切。非零可能来自取整、公式、间接构造、私有画布或选错对象。对同控件同空间的精确值要求逐项一致。为公式、动态值和未找到来源的控件另列依据。
3. 验表时明确行列、起点、步长、数量和不应相交的单元尺寸。verify_tables 无 spec 只做发现。省略 count 无法检查缺尾行。动态表达式、非矩形命中或原作有意重叠时，改验对应算法和输入优先级。
4. 选中心、四边内外、透明点、遮挡、禁用、滚动上下界、按住拖出和释放，比较可见状态、接收者与动作。数值与输入结果都记录。
5. 本次运行没找到的元素保留原值与证据缺口。历史数字不能直接算作本轮结果。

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
click target. Fix: pixels are for **locating** a widget, never for its final
number; if bytecode has nothing, keep the existing value.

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

Legitimate outcomes — report them, do not paper over them:

- Elements laid out by the porting project itself (CG grids, artist credits).
- Constant-position decorations (mode indicators placed at a fixed offset).
- Widgets whose geometry is computed at runtime from data the static scan cannot
  follow.

The JHA pass ended with **3 such items** out of 53 hotspots
(the three settings tabs — no literal coordinates exist anywhere in the bytecode
for them; the `SGCnf000000` sheet only yields four rects, none on the tab row).
That historical result only describes the investigated BP and scanner coverage.
