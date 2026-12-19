# Name → Coordinate Linking

以下为历史样例和字段推导。命令相对技能根目录执行。当前脚本的证据边界见[坐标分册](ui-geometry.md)。邻接名称和默认字段推测只标为候选。

Goal: answer "the UI image is called `X` — where is it?" without grep-ing numbers
and guessing which one belongs to which element.

`scripts/link_name_to_coords.py` implements this. Run:

```powershell
# what ids exist, and which name each id is?
python ./scripts/link_name_to_coords.py --bpd-dir <bp_out> --dump-registry

# I have a name, give me its id (then I can grep the id myself)
python ./scripts/link_name_to_coords.py --bpd-dir <bp_out> --names SGCnfgSnd030100

# link everything
python ./scripts/link_name_to_coords.py --bpd-dir <bp_out> --filter SGCnfgSnd --out linked.txt

# bounded evidence package for one name/family (JSONL + Markdown)
python ./scripts/query_asset_geometry.py --bpd-dir <bp_out> `
  --name SGCnfgSnd010000 --context 30 --json-out query.jsonl --report-out query.md
```

## Evidence contract

Every structured result uses exactly one confidence value:

- `verified`: the carrier semantics, resource-name attribution, and consumer
  boundary are closed.
- `strong_candidate`: the carrier is credible, but slot order or a cross-file
  association still needs confirmation.
- `candidate`: a bounded heuristic found a possible carrier; read its consumer.
- `unresolved`: evidence was collected but a safe coordinate cannot be assigned.

The current asset cross-map includes candidates. Filter the structured confidence field by relation and verify the actual consumer.  A record pair that is out of
the supplied `WxH`, looks like a flag/resource ID/dimension pair, or shares a
record with multiple coordinate pairs is rejected or kept as a candidate; it is
never silently upgraded.

## The three registration forms (how ids get names)

A BGI title assigns a numeric **resource id** to each image. Coordinates are then
expressed against those ids. Three forms are verified on LOVEPICAL-POPPY:

**Form 1 — single load**
```
push_word(0x1280);                 ; id = 4736
push_string("sysgrp.arc");
push_string("SGCnfgSnd990000");
grp1_surface_load_from_resource();
```
⇒ `4736 → SGCnfgSnd990000`

**Form 2 — batch, name carries a printf index**
```
pushx(0x1, [4751, 3]);             ; base id = 4751
push_string("sysgrp.arc");
push_string("SGCnfgSnd01%02d00");  ; format
pushx(0x4, [0, 1, 11, 0, 35]);     ; start, step, count, pad, type
load_base_typed(0x8004); call();
```
⇒ `4751+i → "SGCnfgSnd01%02d00" % (0 + 1*i)` for i in 0..10, i.e.
`4751 → SGCnfgSnd010000`, `4752 → SGCnfgSnd010100`, … `4761 → SGCnfgSnd011000`

The query/map tools expand static `start/step/count` families to these concrete
names and retain `derived_from_format`. Runtime format batches and nested
`sprintf`/`concat` families are also expanded when their counts and index order
are visible; they retain `existence_conditional` and are reported as name/index
evidence, not geometry. A probe can skip an individual asset.

Note the trailing literal `00`: the `%02d` is the *element* index, so one slider
family is `SGCnfgSnd01XX00` (idle) with `SGCnfgSnd01XX01` (other state) registered
separately. Two families therefore interleave in the same id range — that is
normal (idle/hover pairs sit at the same position), and for geometry it does not
matter which of the pair you land on.

**Form 3 — explicit state array**
```
push_base_offset(0x5e8);
push_string("SGCnfgSnd030100");
push_string("SGCnfgSnd030100");
push_string("SGCnfgSnd030101");
copystack(0x2, 0x3);               ; 3 names
push_word(0x12c8);                 ; id = 4808
push_string("sysgrp.arc");
push_base_offset(0x5e8);
pushx(0x1, [3, 32]);               ; count = 3, type = 32
load_base_typed(0x8004); call();
```
⇒ `4808 → SGCnfgSnd030100`, `4809 → SGCnfgSnd030100`, `4810 → SGCnfgSnd030101`

This form is *not* `pushx`-based despite looking like it: the id comes from
`push_word`, and the `pushx(0x1,[count,type])` merely passes count+type. Do not
confuse it with Form 2, where the `pushx(0x1,[base,k])` **is** the base id.

## Coordinate carriers (how ids get coordinates)

### Carrier 1 — sheet crop (**linked**, verified)

```
push_string("SGCnfgSnd04%02d00");
pushx(0x5, [4896, 4736, 598, 193, 300, 173]);   ; dst, src, x, y, w, h
grp1_surface_create_and_blit();
```
⇒ `SGCnfgSnd040000..041000 = (598, 193, 300, 173)`

The name is **lexically adjacent** (gap 4 lines here), so a bounded-forward scan
from the name works. `src=4736` resolved through the registry to
`SGCnfgSnd990000`, i.e. this is a crop out of a composite sheet — apply the
crop-vs-screen rule (`engine-rules.md`): verify drawing transforms and the actual input consumer, even on a full-screen sheet.

One name may own several crops — e.g. `SGMsgWnd900000` yields 6 rects
(`(0,0,29,30)`, `(45,0,29,30)`, `(89,0,29,30)`, …), a digit atlas. Emit 1:N, do
not stop at the first.

### Carrier 2 — record fields with a resource id (**linked**, verified)

```
store_rel_typed_imm(0x36c, 0x2, 916);    ; x
store_rel_typed_imm(0x368, 0x2, 303);    ; y
store_rel_typed_imm(0x354, 0x2, 4871);   ; resource id -> SGCnfgSnd060000
```
⇒ `SGCnfgSnd0600%02d = (916, 303)`, and the sibling write `0x354 = 4874` gives
`SGCnfgSnd0601%02d = (1154, 303)`.

The registry is what makes this work: without it `4871` is a meaningless number.

**Offsets are per-title.** The verified L-P set is `x=0x36c`, `y=0x368`,
`id=0x354`; the script takes them as flags. Verify a new title behaviourally
(which value steps across a spaced run vs stays constant) — see
`vendor-profiles.md`.

When a static registration family or an explicit record state-id cluster proves
that several idle/hover/selected images belong to one widget, the base state's
coordinate may be propagated to its siblings.  The result is marked
`inherited_from_state_group`; do not create a group from filename suffixes alone.

### Carrier 3 — position vectors (**format solved**, limited slot candidates)

```asm
pushx(0x11, [8556, 281, 359, 439, 516, 0, 586, 681, 778, 872, 963, 0, 0, 0, 0, 0, 0, 0]);
copystack(0x2, 0x11);          ; copies 17 values -> the address is NOT copied
pushx(0x11, [8624, 693, 693, 693, 693, 0, 693, 693, 693, 693, 693, 0, 0, 0, 0, 0, 0, 0]);
copystack(0x2, 0x11);
...
push_word(0x216c);             ; 8556 -- the x array, used as a POINTER

L00465:
load_base_scaled_add(0x808c, 4);          ; i
load_indexed_typed(0x808c, 0x2, 4);       ; x[i]
add_imm(-281);                            ; x[i] - x[0]      <-- origin subtraction
...
load_indexed_typed(0x808c, 0x2, 4);       ; y[i]
add_imm(-693);                            ; y[i] - y[0]
store_rel_add_value(0x808c, 0x2, 1);
cmp_imm_jc(0x82, L00465, 17);             ; LOOP BOUND = slot count
```

Format:

| Part | Meaning |
|---|---|
| `pushx(mode, vals)` | pushes `mode + 1` values |
| `vals[0]` | **array address IF** the same number appears elsewhere as a bare pointer (`push_word(<v0>)`); otherwise it is data (element 0) |
| `vals[1..mode]` | the slot entries — `mode` of them |
| `0` | **an EMPTY SLOT** (that position has no image). **Not** a group separator |
| consumer's loop bound | = slot count |
| consumer's `v[i] - v[0]` | `v[0]` is the **origin**; the rest are absolute positions |

The loop bound matters: it gives the slot count independently of how many slots
are non-zero.

#### Verified end-to-end (9/9 exact)

`bitmapbgl.bpd` assembles a strip of 9 quick-menu button images, blitting each at
a relative x offset:

```
SGMsgWnd000000 → 0     SGMsgWnd000500 → 305
SGMsgWnd000100 → 78    SGMsgWnd000600 → 400
SGMsgWnd000200 → 158   SGMsgWnd000700 → 497
SGMsgWnd000300 → 235   SGMsgWnd000800 → 591
                       SGMsgWnd000900 → 682
```
(registration shape: `push_word(0xed2); push_string(arc); push_string("NAME");
grp1_surface_load_from_resource(); pushx(0x1,[3795, OFFSET]) ... blit`)

`iconmngrfnc.bpd` places that strip at absolute x:

```
281, 359, 439, 516, 586, 681, 778, 872, 963      (y = 693, uniform)
```

`abs[i] - 281` = `0, 78, 158, 235, 305, 400, 497, 591, 682` — **identical to the
strip offsets**, computed in a different file from different data. This is the
strongest available cross-check that the format is right.

Slot map: 10 slots (`000000..000900`) with slot 4 empty — and indeed
`SGMsgWnd000400` is **absent** from the registration while `x[4] = 0`. The `0` is
the empty slot.

#### More worked examples

**`SGCnfgSnd030100` / `030101`** (`cnfgwndsnd.bpd`)
```
pushx(0x6, [45, 45, 45, 45, 45, 0, 914]);      ; 7 values = 6 slots
pushx(0x6, [223, 299, 379, 458, 539, 0, 271]);
```
⇒ slot 5 is empty; the real buttons are `(45,223) (45,299) (45,379) (45,458)
(45,539)` plus one at `(914,271)`. Here `vals[0] = 45` is **data**, not an address
(45 is never used as a bare pointer).

**`SGCnfgKey010000`** (`cnfgwndkey.bpd`)
```
pushx(0xb, [36, 36, 36, 36, 282, 282, 282, 282, 528, 528, 528, 0]);   ; 12 = 11 slots
pushx(0xb, [288, 362, 441, 520, 288, 362, 441, 520, 288, 362, 441, 0]);
```
⇒ 11 buttons on a 3×4 grid: `x ∈ {36, 282, 528}`, `y ∈ {288, 362, 441, 520}`, the
last cell unused.

#### Why it is not automatically verified

The **names** are registered in one file (`bitmapbgl.bpd`) while the **positions**
live in another (`iconmngrfnc.bpd`), and the association between them is the *slot
index*, which neither file states explicitly. The linker now recognizes the
bounded shape and emits the vectors, loop bound, preserved zero slots, and a
registration-order `strong_candidate` when the family length matches. It still
does not claim `verified` until the consumer/base association is confirmed.

Numbers written near a widget are not automatically coordinates: `store_typed_imm(0x2, N)`
(writes a *typed* slot — CTC division count, switch interval, X, Y) and
`pushx(1,[a,b]); ternary()` (selects a resource id) both look similar.

### Carrier 4 — record with (x, y) **and** the element's state ids (**linked**, verified)

The best carrier when it applies: one record per element, holding its position *and*
its state images' resource ids. Then no index matching is needed — the id is in the
record.

```asm
store_rel_typed_imm(0x164, 0x2, 1);
store_rel_typed_imm(0x160, 0x2, 1);
store_rel_typed_imm(0x15c, 0x2, 197);    ; x
store_rel_typed_imm(0x158, 0x2, 213);    ; y
store_rel_typed_imm(0x144, 0x2, 7181);   ; idle  -> SGCnfgHScene010200
store_rel_typed_imm(0x140, 0x2, 7182);   ; hover -> SGCnfgHScene010201
store_rel_typed_imm(0x13c, 0x2, 7183);
store_rel_typed_imm(0x138, 0x2, -1);
store_rel_typed_imm(0x134, 0x2, -1);
load_base_typed_add(0x80a0, 196);
push_base_offset(0x164);
push_word(0xc4);                          ; 196-byte record
memcpy();
```

Verified 5/5 against the original engine:

| image | x | y |
|---|---|---|
| `SGCnfgHScene010200` | 197 | 213 |
| `SGCnfgHScene010300` | 358 | 213 |
| `SGCnfgHScene010400` | 36 | 213 |
| `SGCnfgHScene010500` | 36 | 290 |
| `SGCnfgHScene010600` | 197 | 290 |

Rules used by the tool:

1. **A pair is two consecutive writes whose offset decreases.** Do **not** assume a
   fixed gap — this title uses both 4 (x@0x15c / y@0x158, x@0x36c / y@0x368) and
   0x80 (x@0x27c / y@0x1fc, x@0x26c / y@0x1ec).
2. **The name is the highest-offset value in the record that resolves** through the
   registry. (For `SGCnfgHScene010400` the cluster is 7187/7188/7189 and the
   highest, 7187, is the idle name the user quoted.)
3. **Reject flag pairs and id pairs**: with a registry available, a pair whose
   members resolve to names is not a coordinate; `(1, 1)`-style flags are rejected
   by a small-value guard.  The linker also checks each axis separately against
   the supplied screen width/height, rejects dimension-like pairs, and does not
   promote multiple pairs from one record beyond `candidate` (`ambiguous_record`).
4. **The offsets are per-record-type**, not per-title: `0x15c/0x158` here,
   `0x36c/0x368` for the settings-button record, `0xb4/0xb0` in `infotlpmngr`.

Also verified on the same carrier: `SGCnfgSnd060000 = (916, 303)` and
`SGCnfgSnd060100 = (1154, 303)`.

#### Second field-write form

Fields are not only written as `store_rel_typed_imm(off, type, val)`. This form
also occurs — the offset comes from the preceding push:

```asm
push_base_offset(0x354);
store_rel_add_value(0x82a8, 0x2, 0);     ; writes offset 0x354 = 0
```

Both forms must be scanned or the id cluster of some records is missed.

### Carrier 5 — table record filled by an index loop (**NOT linkable**)

The voice-test buttons and the sliders use table records: `N` slots in two parallel
arrays, then a loop copies one slot per iteration into a per-element record.

```asm
; table: 7 slots, stride -4, descending
store_rel_typed_imm(0x284, 0x2, 0);      ; slot 0  x
store_rel_typed_imm(0x204, 0x2, 0);      ; slot 0  y
store_rel_typed_imm(0x280, 0x2, 0);      ; slot 1
store_rel_typed_imm(0x200, 0x2, 0);
store_rel_typed_imm(0x27c, 0x2, 447);    ; slot 2  (447, 368)
store_rel_typed_imm(0x1fc, 0x2, 368);
store_rel_typed_imm(0x278, 0x2, 447);    ; slot 3  (447, 447)
store_rel_typed_imm(0x1f8, 0x2, 447);
store_rel_typed_imm(0x274, 0x2, 447);    ; slot 4  (447, 528)
store_rel_typed_imm(0x1f4, 0x2, 528);
store_rel_typed_imm(0x270, 0x2, 0);      ; slot 5  empty
store_rel_typed_imm(0x1f0, 0x2, 0);
store_rel_typed_imm(0x26c, 0x2, 1176);   ; slot 6  (1176, 296)
store_rel_typed_imm(0x1ec, 0x2, 296);

; loop: per iteration, pick the id, then copy slot[i] into a dst record
L01f21:
cmp_imm(0x0, 6);
pushx(0x1, [4862, 4805]);                ; ids: 4862 | 4805
ternary();                               ; i < 6 ? 4805 : 4862
store_base_typed(0x82a4);
push_base_offset(0x374);
push_base_offset(0x284);
load_indexed_typed(0x82a0, 0x2, 4);      ; x[i]         <- array at 0x284
...
push_base_offset(0x36c);                 ; dst x
push_base_offset(0x368);                 ; dst y
push_base_offset(0x204);
load_indexed_typed(0x82a0, 0x2, 4);      ; y[i]         <- array at 0x204
```

Reading it:

- **x array base 0x284, y array base 0x204** — the x array is at the *higher* base,
  consistent with rule 2 of the previous carrier.
- 7 slots, of which 0, 1, 5 are empty `(0, 0)`.
- The name is **not** in the record: it comes from an in-loop `ternary` over two
  literals, so `i < 6 ? SGCnfgSnd030000 (4805) : SGCnfgSnd070000 (4862)`.

Resulting truth (matches the original engine exactly):

| slot | x | y | element |
|---|---|---|---|
| 2 | 447 | 368 | `SGCnfgSnd030000` (voice test, #3) |
| 3 | 447 | 447 | `SGCnfgSnd030000` (#4) |
| 4 | 447 | 528 | `SGCnfgSnd030000` (#5) |
| 6 | 1176 | 296 | `SGCnfgSnd070000` (right-side voice test) |

The slot index matching "3rd, 4th, 5th character" is the same convention as the
vector carrier's empty slot — the table index *is* the element index.

**Why not automated:** the pair detection finds these slots, but the name is
produced by a loop-local ternary, and the coordinates are read by
`load_indexed_typed` rather than written as fields. Linking needs array + loop
analysis. The tool reports such records as `<no resolving id>` with a
`[N slots in one record]` marker — treat those as "found the geometry, name by slot
order".

**Form 4 — `sprintf` in a loop (runtime-generated name, static length, TWO variants)**

```asm
; --- GUARDED variant: an existence probe before the load ---
store_rel_typed_imm(0xe48, 0x2, 0);
load_base_typed(0x8e48);                 ; push the loop counter
L00153:
push_base_offset(0xe3c);                 ; dst buffer
push_string("SGMsgWnd80%02d00");         ; format
sprintf();                               ; sprintf(dst, fmt, counter)
push_string("sysgrp.arc");
push_base_offset(0xe3c);
sys1_resolve_resource_entry_path();      ; <-- EXISTENCE PROBE
jc(0x9, L00191);                         ; absent -> skip this number
push_word(0xed0);
push_string("sysgrp.arc");
push_base_offset(0xe3c);
grp1_surface_load_from_resource();       ; absent never reaches here
...
L00191:
store_rel_add_value(0x8e48, 0x2, 1);     ; counter++
cmp_imm_jc(0x82, L00153, 17);            ; counter < 17
```

```asm
; --- UNGUARDED variant: straight to the load ---
L00bda:
...
push_string("SGMsgWnd00%02d%02d");
sprintf();
push_word(0x400);
...
push_string("sysgrp.arc");
push_base_offset(0x19c);
grp1_surface_load_from_resource();       ; <-- no probe; absence CRASHES
...
L00c16:
store_rel_add_value(0x8098, 0x2, 1);
cmp_imm_jc(0x82, L00bda, 17);            ; same 17-count
```

⇒ `SGMsgWnd800000 … SGMsgWnd800900` (guarded) and `SGMsgWnd00xxyy` (unguarded).

| Variant | Asset **absent** | Asset present but **undecodable** |
|---|---|---|
| guarded (has `sys1_resolve_resource_entry_path` + `jc`) | skipped silently, that slot stays empty | **CRASH** at `grp1_surface_load_from_resource` |
| unguarded | **CRASH** | **CRASH** |

**The guard only covers absence — not a bad format.** Reproduced by replacing a
dialog-button asset with an unsupported format; init aborted with:

```
Program [ bitmap._bp ] , IP in program [ $00000C07 ] , Instruction [ $9010 ]
( ipl._bp - $000018FA ) ( title._bp - $00000056 ) ... ( bitmap._bp - $0000012F )
```

`$9010` = op `0x90`, sub `0x10` = `grp1_surface_load_from_resource`. So init-time
registration in these families is **fail-fast on anything it cannot load**, which is
why a single bad asset takes the whole launch down. (Ordinary UI assets reached via
a call site are probed per use instead, so a bad one there degrades locally.)

### Mapping a crash trace back to source

`L%05x` labels in the `.bpd` text **are byte addresses**, so an IP can be bracketed
exactly between two labels without the `._bp` binary:

```powershell
python ./scripts/map_trace.py --bpd-dir <bp_out> --trace crash.txt --out mapped.txt
python ./scripts/map_trace.py --bpd-dir <bp_out> --frame bitmap._bp:0xC07 --code 0x9010
```

Verified output for the trace above: `$00C07` brackets to labels `$00BDA..$00C15`
(lines 1020–1039) and the region contains exactly one engine call, at line 1034.

Three things follow:

1. **The name has no literal registration.** `--names SGMsgWnd800000` finds nothing —
   not because the tool is broken, but because the name only exists at run time.
2. **The series length IS static** — it is the loop's terminating immediate
   (`cmp_imm_jc(0x82, L00bda, 17)` ⇒ candidates `%0..16`). Do not conclude "the
   length is unknowable" from the presence of a runtime existence probe; the probe
   decides **which numbers actually exist**, not how many are scanned.
3. **Some families have no probe at all** (Form 4's unguarded variant), and those
   crash on a bad asset at init (see the table above).

The tool reports the shape and the candidate range instead of failing quietly:

```
  SGMsgWnd800000                     0 hit(s)
      RUNTIME-GENERATED: format 'SGMsgWnd80%02d00' at bitmap.bpd:L121
                         (candidates SGMsgWnd80%02d00%0..16)
      -> no literal registration; the NAME is runtime data
         the COUNT is static; per-item existence is not
```

Verified against the asset set: the archive holds **9** of the 17 scanned
(`…000000,000100,000200,000300,000500,000600,000700,000800,000900`) — note
`000400` is missing, the same empty-slot-4 pattern as the position vectors.

The seven families in this title: `SGMsgWnd80%02d00`, `SGTitle99%02d%02d`,
`SGMsgWnd00%02d%02d`, `SGLineSlct00%02d00`, `SGExPillow%d00000`, `SGExPillow%d00001`,
`SGExPillow%d10000`.

**Resolve these by the caller**, not by name: the coordinate lives in whatever
structure the caller fills (for the 800 series, `iconmngr.bpd` /
`msgwndctrl.bpd`, see below).

## ⚠️ Trap: the same NUMBER in two files can mean different things

`1080` appears in this title in two unrelated roles:

| Site | Role |
|---|---|
| `iconmngr.bpd:178` → `L03010(vmobj, 1080, 678, 1957)` | **x = 1080** |
| `msgwndctrl.bpd:657` → `pushx(0x2, [3216, 1080, 678])` | **x = 1080** again (same pair!) |
| `iconmngrfnc.bpd:787` → `store_rel_typed_imm(0x138, 0x2, 1080)` | a **resource id**, selected by `pushx(0x1,[1081,1080]); ternary()` |

Concluding "1080 is an id, therefore not a coordinate" from the third site alone was
**wrong**. Decisive evidence that it is a coordinate:

```asm
L03010:                       ; 4 args: (vmobj, 1080, 678, 1957)
add_base_imm(16);
store_base_typed(0x8004);     ; 1957
store_base_typed(0x8008);     ; 678
store_base_typed(0x800c);     ; 1080
store_base_typed(0x8010);     ; vmobj
...
load_base_typed_add(0x8010, 12);
store_rel_add_value(0x800c, 0x2, 0);   ; obj+12 = 1080
load_base_typed_add(0x8010, 16);
store_rel_add_value(0x8008, 0x2, 0);   ; obj+16 = 678
load_base_typed_add(0x8010, 20);
store_rel_add_value(0x8004, 0x2, 0);   ; obj+20 = 1957
```

`obj+12 = x`, `obj+16 = y`, `obj+20 = <third value>`. Corroborated by an independent
call site using the same pair, and by the port (below).

**Rule: never classify a value by its numeric magnitude or by a single occurrence.
Read the consumer.** A value that is stored into a position field is a coordinate even
if the same digits are an id elsewhere.

## Porting note: the multiplier is per-project

Bytecode coordinates are in the engine's screen space (1280×720 for this title).
A port is free to work in a different space, and **the multiplier is not in the
bytecode** — it is a property of the port.

Verified example: LOVEPICAL-POPPY 2k's port renders in **2×** space, so

| bytecode | port (`ui_message_tooltip`, `preferences_button_common.rpy:922`) |
|---|---|
| `(1080, 678)` | `ui_shadow_tooltip(tip_id, 2160, 1356, ...)` |

`2160 = 1080 × 2`, `1356 = 678 × 2` — exact.

So when reconciling a port against bytecode, **normalise by the port's scale factor
first**; otherwise every rect looks off by a factor, and `--match`'s `d = 0`
assertion is meaningless. Ask what space the port works in before comparing, and
record the factor next to the ported values rather than silently baking it in.

### Carrier 6 — fixed global record addressed by a literal (**verified**)

A record can live at a **fixed address in the program's data area**, referenced as a
bare literal (`push_word(0xC90)`) rather than through a registry id or a slot array.

```asm
; --- the setter (iconmngr.bpd) ---
store_rel_typed_imm(0x38, 0x2, 3216);      ; 0x38 is the local for address 0xC90
load_base_typed(0x8038);                   ; push the address
pushx(0x2, [1080, 678, 1957]);             ; x, y, <third field>
push_offset(L03010);
call();

; --- L03010 (4 args: addr, x, y, extra) ---
L03010:
store_base_typed(0x8004);                  ; 1957
store_base_typed(0x8008);                  ; 678
store_base_typed(0x800c);                  ; 1080
store_base_typed(0x8010);                  ; 3216
load_base_typed_add(0x8010, 12);
store_rel_add_value(0x800c, 0x2, 0);       ; *(3216+12) = 1080   <- x
load_base_typed_add(0x8010, 16);
store_rel_add_value(0x8008, 0x2, 0);       ; *(3216+16) = 678    <- y
load_base_typed_add(0x8010, 20);
store_rel_add_value(0x8004, 0x2, 0);       ; *(3216+20) = 1957
grp1_layer_selected_get();
load_base_typed_add(0x8010, 8);
store_ptr_typed(0x2);                      ; *(3216+8) = layer
load_rel_add(0x8010, 0x2, 8);
pushx(0x2, [2147483647, 0, -1]);
grp1_object_layer_set();
```

**How to read an address literal as an address (not an id):**

1. It is used as an **arithmetic base** — `load_base_typed_add(v, imm)` then a store.
   An id is never added to.
2. Its companions appear as **direct global writes** elsewhere. Here `3216+12 = 0xC9C`
   and `3216+16 = 0xCA0`, and `ipl.bpd` writes `store_rel_typed_imm(0xc9c, 0x2, 0)` /
   `(0xca0, 0x2, 0)` — so those offsets are real fields of the same record.
3. `push_word(<addr>)` appears in **unrelated files** (here `msgwndctrl.bpd`,
   `tooltipmngr.bpd`) — an id would not be shared as a pointer.

Sibling sizes to check the field layout against: `msgwndctrl.bpd` has
`L034f5(obj, x, y)` → `grp1_object_position_set()` then `obj+12 = x`, `obj+16 = y`.
So **+12 = x, +16 = y** is consistent across two independent functions.

**Resolution for this title:** the record at `0xC90` is the **tooltip box**, with
x = `+12`, y = `+16`, layer pointer = `+8`, and an unexplained fourth field at `+20`
(set to `1957` when the box is registered — see the open question below).

### Reading a family like `SGMsgWnd800xxx`

The family turns out to be the **message-window tooltip plates**, and three
independent things say so:

| Evidence | What it shows |
|---|---|
| port: `tooltip "SGMsgWnd800000"` with a text mapping | the name is a **tooltip id** |
| a file literally named `tooltipmngr.bpd` exists, iterating 3 slots and storing `0xc90` into `obj[76]` | a generic tooltip manager owns it |
| `bitmap.bpd` blits each into viewport `0x4b0` (1200) as surface `0x444+i` (1092+i) | the plates are a strip of overlay surfaces |

Registration (guarded loop, 17 candidates, 9 art present):

```asm
L00153:
push_string("SGMsgWnd80%02d00"); sprintf();
sys1_resolve_resource_entry_path(); jc(0x9, L00191);   ; absent -> skip
grp1_surface_load_from_resource();                     ; scratch 0xed0
push_word(0x444); load_base_scaled_add(0x8e48, 1);     ; dst = 1092 + i
push_word(0x4b0); grp2_draw_viewport_set();            ; viewport 1200
grp1_surface_blit(0x444 + i, 0, 0, 0xed0, 1, 0);
L00191:
store_rel_add_value(0x8e48, 0x2, 1);
cmp_imm_jc(0x82, L00153, 17);
```

## ⚠️ Registry pitfall: ids are REUSED

`SGMsgWnd000000` … `SGMsgWnd000900` are **all bound to the same id 3794**, one
after another, in the same file. A naive global `id → name` map (first binding
wins) reports `SGMsgWnd990000` for a use site that actually means
`SGMsgWnd000900`.

Resolve by **last binding before the use site, within the same file**. The script
does this (`resolve_name`); `--dump-registry` and `--names` list *all* bindings
with `file:line` for exactly this reason.

### Carrier 7 — state-sheet array loop (**linked, verified on JHA + JHA2**)

JHA-family imagemaps do not register one image id per button. They construct an
array of full-screen state sheets, load one sheet per loop iteration into a
title-specific scratch surface (JHA uses `0xed0`; JHA2 also uses `0x57d`), then
crop every button from that same scratch surface. Every state
sheet therefore owns the same **1:N** hotspot table.

```asm
push_string("SGTitle000000");
push_string("SGTitle000001");
push_string("SGTitle000002");
push_string("SGTitle000003");
copystack(0x2, 0x4);
...
L01677:
load_indexed_typed(...);             ; next state-sheet name
userscript_41();                     ; load it into the loop's scratch surface
pushx(0x4, [3792, 1620, 63, 283, 127]);
grp1_surface_create_and_blit();
...
cmp_imm_jc(0x82, L01677, 4);         ; exactly four state sheets
```

The JHA2 vector above yields seven title hotspots for **each** `SGTitle00000x`
state sheet. JHA uses the same dataflow but spells the crop as literal pushes and
the loop bound as `push_byte(4); jcmp(0x82, Lloop)`.

The linker accepts this carrier only when all of the following close: a contiguous
name array with `copystack`, a loop bound equal to its length, an indexed name
load feeding `userscript_41`, and in-loop crops sourced from that loader's
scratch surface. The linker infers the surface from the immediate loader
argument; it must not assume that every title uses `0xed0`.
It reports `[loop]`, not `[crop]`, so consumers can preserve the provenance.

As with every crop carrier, use the rectangles as screen hotspots only after
checking transforms, clipping and the input consumer for the source sheets. JHA is 1280×720; JHA2 is
1920×1080, so do not apply a fixed 1.5× multiplier.

### Carrier 8 - runtime format expansion (**name/index evidence only**)

Some titles do not put the complete resource name in a single literal. There
are two forms to keep separate from geometry:

**Format batch** - a helper receives a format and a static parameter vector:

```asm
pushx(0x1, [1137, 1]);
push_string("sysgrpxxx.arc");
push_string("SGMsgWnd1001%02d");
pushx(0x2, [0, 1, 9]);       ; start, step, count
call_base_rel(L02872);
```

This expands to nine concrete names and resource ids `1137..1145`. The name is
runtime-generated, but the range and registration order are static.

**Nested `sprintf` + `concat`** - JHA2 builds two indices in separate steps:

```asm
load_base_typed_add(0x8404, 1);       ; outer value 1..10
push_string("SGTitle10%02d");
sprintf();
push_string("%02d");
concat();
...
pushx(0x2, [0, 1, 4]);               ; four inner states
call_base_rel(L02872);
```

The final format is `SGTitle10%02d%02d`, producing 40 names:
`SGTitle100100..SGTitle101003`. In JHA2 the resource-id blocks are
`6282..6285`, `6286..6289`, ..., `6318..6321`.

`link_name_to_coords.py --dump-registry` and `--names` now emit these concrete
names and resource ids. `map_assets_to_coords.py` includes the same data in a
separate **RUNTIME/FORMAT FAMILIES** section. This section completes the
resource-name -> registration-index chain only; a resource id is not a screen
coordinate, and runtime existence remains conditional. The query package keeps
the exact family index in `registration_index` and leaves geometry unresolved
until a consumer/position carrier is traced.

#### Visual evidence / regression artifact

After the carrier has emitted `verified` rows, render the named full-screen
state sheets with the recovered boxes instead of manually transcribing a report:

```powershell
python ./scripts/render_geometry_overlay.py --asset-dir JHA/JHA2/sysgrp `
  --bpd-dir JHA/JHA2/bp_out --resolution 1920x1080 --filter SGTitle `
  --out-dir temp/jha2-title-overlay
```

The renderer accepts only this verified carrier and checks each source image's
pixel dimensions before drawing. It writes one `NAME.overlay.png` per source and
an `overlay-manifest.json` containing BP source lines and rects. This supports
visual review and regression diffs; it does **not** infer geometry from pixels.

## Worked result (LOVEPICAL-POPPY, `cnfgwndsnd`)

Ground truth supplied by the user, reproduced exactly by the script:

| Image | Coordinate | Carrier |
|---|---|---|
| `SGCnfgSnd040000`~`041000` | `(598, 193, 300, 173)` | 1 (crop) |
| `SGCnfgSnd050000`~`051000` | `(916, 179, 300, 80)` | 1 (crop) |
| `SGCnfgSnd060000`, `060001` | `x=916, y=303` | 2 (field, id 4871) |
| `SGCnfgSnd060100`, `060101` | `x=1154, y=303` | 2 (field, id 4874) |
| `SGCnfgSnd0100xx` (11 sliders) | slider row positions | **3 — unresolved** |
| `SGCnfgSnd0301xx` (7 items) | `(45,223)…(914,271)` | **3 — unresolved** |

Plus a transcription warning the tool now emits: if a `pushx` value count does
not equal `mode + 1`, it flags the line — that is how the 6-vs-7 value slip above
gets caught.

## Noise to filter

A `create_and_blit` whose `(w, h)` equals the full resolution is a **screen
copy** onto a working surface, not a hitbox (e.g. `(0,0,1280,720)`). The script
drops those. Without the filter the report is ~3x longer and mostly meaningless.
