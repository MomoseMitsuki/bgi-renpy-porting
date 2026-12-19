# Vendor Profiles — how a title encodes coordinates

Run the [census](ui-geometry.md) from the skill root and classify the **screen** you are working on.
Titles mix profiles; the profiles are about how a particular table is written.

## Reading the census

```powershell
python ./scripts/scan_geometry.py --bpd-dir <bp_out> --census
```

Reported numbers and what they mean:

| Counter | What it tells you |
|---|---|
| `push_word` / `push_byte` | literal-push encoding is in use; ratio to `pushx` decides Profile A vs B |
| `pushx` | vector encoding; count `≈` number of coordinate values / values-per-instruction |
| `store_rel_typed_imm` | field-store encoding; thousands ⇒ tables are built by named offsets |
| `grp1_surface_create_and_blit` | imagemap-style cropping (whole-screen sheets cut into hitbox-sized pieces) |
| `grp1_surface_blit` | compositing; usually *not* geometry (destination blits) |
| `grp1_sprite_create_scaled` / `grp1_object_position_set` | pre-cut-sprite composition (each element placed independently) |
| `grp1_resource_rect_object_create` | widget built from a rect |

A useful sanity ratio: **`create_and_blit` high + few `pushx` ⇒ Profile A.
`pushx` in the thousands ⇒ Profile B. `store_rel_typed_imm` in the thousands ⇒
Profile C is at least present, often dominant.**

---

## Profile A — literal-push (verified: JHA)

Coordinates are consecutive literal pushes immediately before a geometry call.

```
push_word(0x1d9);   ; 473
push_word(0x1cd);   ; 461
push_word(0x97);    ; 151
push_byte(0x21);    ; 33
grp1_surface_create_and_blit();
```

- Composition style: **imagemap**. One full-screen sheet per UI state
  (`…000000` idle, `…000001` hover, `…000002` selected, `…000003` insensitive);
  each hitbox is a crop from that sheet.
- Table style: grids are emitted as **literal runs with an explicit counter**,
  or computed by the `bpd_bitmap_L02e80` helper (see `engine-rules.md`).
- Extraction: `scan_geometry.py --rects --windows 4`.
- Verified sample map: [jha-verified-map.md](./jha-verified-map.md).

JHA census (real): `create_and_blit` = 110, `surface_blit` = 318, `pushx` ≈ 0,
`store_rel_typed_imm` ≈ 0.

## Profile B — vector-push (verified: LOVEPICAL-POPPY)

`pushx` packs several immediates into one instruction. Encoding (from the
disassembler's decoder):

| `pushx` mode byte | Payload |
|---|---|
| `mode >= 0` | `mode + 1` SLEB128 values → rendered as `pushx(mode, [v0, v1, …])` |
| `mode < 0`, low 2 bits 0/1/2/3 | one scalar of i8 / i16 / i32 / i64 |

Screens come as **two parallel axis vectors**:

```
SGCnfgSnd010000~SGCnfgSnd011001
  pushx(0xa, [592, 703, 815, 926, 1038, 1149, 592, 703, 815, 926, 1038]);   ; x
  pushx(0xa, [392, 392, 392, 392, 392, 392, 529, 529, 529, 529, 529]);      ; y
```

`mode = 0xa` ⇒ 11 values each. Index *i* pairs `x[i]` with `y[i]`: six items in a
row at `y = 392`, then five at `y = 529`. **Identify the axis by behaviour**
(constant vs stepping), never by order of appearance.

- Composition style: assets arrive **pre-cut**; each element is a small image
  placed at an absolute position, then wrapped as one button. There is no
  whole-screen imagemap sheet, so the crop-vs-screen question mostly disappears —
  but the coordinates are **destinations**, so do not apply Profile A's crop
  reasoning.
- Exception found: a few elements *are* cropped from a composite sheet
  (`SGCnfgSnd04%02d00` is cropped from `SGCnfgSnd990000` by
  `pushx(0x5,[dst,src,598,193,300,173])`). So the crop carrier exists here too —
  check it rather than assuming pre-cut sprites everywhere.
- Coordinate carriers: see [name-to-coord-linking.md](./name-to-coord-linking.md).
  Crop and field carriers link by name; the position-vector carrier does not.
- Extraction: `scan_geometry.py --vectors` to dump candidates,
  `link_name_to_coords.py` to attribute them.

L-P census (real): `pushx` = 5872, `store_rel_typed_imm` = 9780,
`create_and_blit` = 41, `surface_blit` = 170.

## Profile C — field-store (verified offsets: LOVEPICAL-POPPY)

`store_rel_typed_imm(offset, type, immediate)` writes one field of a record being
assembled in a frame. A UI element = a block of field writes, usually ending with
a `memcpy` that copies the record into a container.

### Verified L-P offsets (settings/volume screens)

| Offset | Meaning | Evidence |
|---|---|---|
| `0x368` | **y** | steps `218, 294, 374, 453, 534` across five stacked sliders |
| `0x36c` | **x** | constant `110` for the same five |
| `0x354` | row / resource id | `4972, 4973, …` increments per row |
| `0x370`, `0x374` | **unverified** — written as `1, 1` next to x/y; likely size or flags | do not assume w/h until behaviour is checked |

Real block:

```
store_rel_typed_imm(0x374, 0x2, 1);
store_rel_typed_imm(0x370, 0x2, 1);
store_rel_typed_imm(0x36c, 0x2, 110);    ; x
store_rel_typed_imm(0x368, 0x2, 218);    ; y
store_rel_typed_imm(0x354, 0x2, 4972);   ; id
store_rel_typed_imm(0x350, 0x2, -1);
store_rel_typed_imm(0x34c, 0x2, -1);
store_rel_typed_imm(0x348, 0x2, -1);
store_rel_typed_imm(0x344, 0x2, -1);
load_base_typed(0x82b0);
push_base_offset(0x374);
push_word(0xc4);        ; 196 bytes
memcpy();
```

Other coordinates on the same screen came out as `(916, 303)` and `(1154, 303)` —
same `y`, different `x`, consistent with two buttons at the two ends of one bar.

### ⚠️ Only partly solved

The field offsets above are **per-title**. Two things are now automated (see
[name-to-coord-linking.md](./name-to-coord-linking.md)):

- the **id → name registry** (three registration forms, all verified on L-P), and
- field records that carry `x`, `y` and a **resource id** — the id resolves to a
  name, so the coordinate is attributable.

Still **not** solved:

- which struct/container a given offset belongs to when the same offset is used
  for different record types,
- records whose id is **computed at runtime** by a loop. Verified example: ids
  `4821`/`4822` appear *nowhere else* in the 123-file bytecode set, so the
  position vectors that sit beside them cannot be named statically.

Treat a new title's field-store layout as an open question, not a template.

The three registration forms (all verified on L-P) are:

| Form | Shape | Mapping |
|---|---|---|
| 1 | `push_word(id); push_string(arc); push_string("NAME"); load_from_resource()` | `id → NAME` |
| 2 | `pushx(1,[base,k]); push_string("FMT"); pushx(4,[start,step,count,pad,type])` | `base+i → FMT % (start+step*i)` |
| 3 | `...push_string(N1..Nk); copystack(2,k); push_word(id); pushx(1,[k,type])` | `id+i → Ni` |

Form 3 is the easy one to misread: the id comes from `push_word`, **not** from the
`pushx(1,[k,type])` — that `k` is a count, not a base id. In form 2 the
`pushx(1,[base,k])` **is** the base id. Both appear in the same file.

## Cross-title quick matrix (measured)

| | JHA | LOVEPICAL-POPPY |
|---|---|---|
| `grp1_surface_create_and_blit` | 110 | 41 |
| `grp1_surface_blit` | 318 | 170 |
| `grp1_sprite_create_scaled` | 92 | 77 |
| `grp1_resource_rect_object_create` | 16 | 20 |
| `grp1_object_position_set` | 39 | 22 |
| `grp1_object_size_set` | 17 | 36 |
| `pushx` | ≈ 0 | 5872 |
| `store_rel_typed_imm` | ≈ 0 | 9780 |

Same opcode **inventory**, very different **volumes** — which is exactly why the
census is the routing step.
