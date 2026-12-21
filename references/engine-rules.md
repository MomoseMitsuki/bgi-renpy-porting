# Engine Rules — opcode semantics that govern geometry

本页的旧指令拼写与用例来自 JHA 和 LOVEPICAL-POPPY。跨版本先对照操作码和实际消费者。
本机 OpenBGI 的 src/vm/ops_gfx0.c 中，Opcode_Gfx0_BmpCloneRect 对应 90 1F。
它从栈顶依次弹出 h、w、y、x、src、dst，调用 BmpOp_CloneRect(dst, src, x, y, w, h)。

## The crop-vs-position rule

grp1_surface_create_and_blit 以源图内部 (x, y, w, h) 创建宽 w、高 h 的新表面。
源图恰好等于逻辑分辨率时，仍需核对目标位置、变换、视口与输入消费者。
只有原位置、同尺寸、同原点、无遮挡且使用同一矩形命中时，才可直接把这组数作为屏幕热区。

### Proof that the 4-tuple is a crop, not a position

From a JHA atlas-splitting helper:

```c
grp1_surface_load_from_resource(0xed0, "sysgrpxxx.arc", v278);
grp1_surface_info_get(&v280, 0xed0);
int32_t v281 = v282 / v279;              /* atlas height / cell count = cell height */
do {
    grp1_surface_create_and_blit(v284 + v283, 0xed0, 0x0, v283 * v281, v285, v281);
    v283++;
} while (v283 < v279);
```

`y = i*cellH`, `h = cellH` walks down a vertical sheet. Only the crop reading
makes each cell differ; the "position" reading would hand every cell the same
whole image. A horizontal twin exists with `x = i*cellW, w = cellW`.

## Sibling opcodes — do not confuse these

| Opcode | Args | Meaning | Coordinate kind |
|---|---|---|---|
| `grp1_surface_create` | 4 | allocate an empty surface `(id, w, h, mode)`; `mode=0x2` ⇒ ARGB | — |
| `grp1_surface_info_get` | 2 | read back `(w, h)` of a surface | — |
| `grp1_surface_load_from_resource` | 3 | load a named image into a surface slot | — |
| `grp1_surface_blit` | 6 | blit **whole** `src` onto `dst` at **destination** `(dx, dy)`, with blend mode + alpha | **destination** |
| `grp1_surface_create_and_blit` | 6 | crop `src` to a **new** surface | **source** |
| `grp1_layer_anim_resource_rect_set` | 5 | set an animation's source rect | source |
| `grp1_object_position_set` | — | move an already-created object | destination |
| `grp1_resource_rect_object_create` | 12 | create a widget from a rect | source |

Both `blit` and `create_and_blit` take **six** arguments, which is the classic
trap: one wants the destination, the other the source. `blit` additionally carries
the blend mode (`0x1` = copy, `0x80` = alpha) and an alpha value, which
`create_and_blit` does not have — use that as the discriminator when reading
either one.

`grp1_surface_blit(dst, 4, 6, src, 0x80, 0x0)` in a border-drawing routine is a
**destination** offset (leaving 4 px of margin), not a crop. Do not port `(4, 6)`
as a hitbox.

## Reusable helper shapes

Two JHA helper patterns recur and are worth recognising, because their literal
arguments encode whole grids:

```
bpd_bitmap_L02e80(dst_base, src, dst_stride, count, cols, x0, y0, w, h, xstep, ystep)
    ⇒ x = x0 + xstep * (i % cols)
      y = y0 + ystep * (i // cols)
      dst = dst_base + dst_stride * i

bpd_bitmap_L03009(dst_base, dst_stride, arc, fmt, start, step, count)
    ⇒ wrapper that formats `fmt` over `start + step*i` and calls the above
```

A call like

```
grp1_surface_create_and_blit(...);
bpd_bitmap_L02e80(0x1a05, 0xed0, 0x4, 0x10, 0x2, 0x50, 0x72, 0x208, 0x38, 0x258, 0x44);
```

yields `x = 0x50 + 0x258*(i%2)`, `y = 0x72 + 0x44*(i//2)`, size `0x208 x 0x38`.
**Read the helper's arguments; do not try to recover the grid from the
decompiled loop body.**

## Archive formats

见[工具与来源](toolchain.md)。同一作品可以混用 PackFile 和 ARC20。核对完整名称和条目序号。
旧报告中的 16 字节截断属于旧解析器对 ARC20 的误读。需要时用原始索引重新生成映射。

## Argument tails: arity is NOT fixed

Two shapes occur for the same logical construct, and requiring one arity makes the
other invisible:

| Construct | Profile A (push) | Profile B (pushx) |
|---|---|---|
| crop rect | 4-value tail: `x, y, w, h` after the destination | one `pushx(5,[dst,src,x,y,w,h])` |
| registration params | — | `pushx(4,[start,step,count,pad,type])` **or** `pushx(3,[start,step,count,pad])` |

Both were found the hard way: the crop carrier originally required six values and
reported **zero** geometry for JHA, and registry form 2 originally required a
five-value parameter vector and silently dropped whole families registered the
short way (e.g. `SGUsDtWnd00%02d00` at base 6144).

**Rule: accept a range of arities and take the fields by position**, rather than
asserting an exact length. When a scan returns nothing, check the arity assumption
before concluding the title uses a different mechanism.

## Resolution and coordinate space

Use this title's actual logical canvas. Verify object placement, parent transforms,
clipping and the input path independently of texture size.

## Coverage caveat

If there is no literal coordinate, trace the page and its shared script helpers,
including table construction, inherited origins and implicit arguments. Show how
the current title invokes any engine default. Without script evidence, record an
unresolved field and withhold acceptance. See the [UI evidence procedure](ui-geometry.md).
