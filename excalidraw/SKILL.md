---
name: excalidraw
description: "Excalidraw JSON diagrams (arch, flow, seq), with clean lines by default."
version: 1.3.0
author: Hermes Agent
license: MIT
dependencies: []
platforms: [linux, macos]
metadata:
  hermes:
    tags: [Excalidraw, Diagrams, Flowcharts, Architecture, Visualization, JSON]
    related_skills: []
---

# Excalidraw Diagram Skill

Create diagrams as `.excalidraw` files (standard Excalidraw JSON). Files can
be drag-and-dropped onto [excalidraw.com](https://excalidraw.com) for viewing
and editing — no accounts, no API keys — and the **round trip is preserved**:
you generate a file, a human edits it in the app and saves it back, and you
continue working on the saved file.

## Two workflows — pick one owner per diagram

**A. Generator-owned (recommended for committed/recurring diagrams).** Write
a small Python script using `scripts/excalidraw_lib.py` (in this skill's
directory) and regenerate the `.excalidraw` at will. Human feedback is
applied by editing the *generator*, never the JSON. Deterministic,
diff-able, and the library emits every field the app expects.

```python
import sys; sys.path.insert(0, "<this skill dir>/scripts")
from excalidraw_lib import box, arrow, text, save

E = []
a = box(E, 100, 100, 200, 80, "Start", 20, "#a5d8ff")
b = box(E, 450, 100, 200, 80, "End", 20, "#b2f2bb")
arrow(E, start=a, end=b, label="next")   # bound: follows dragged shapes
text(E, 260, 30, "My Flow", 28)          # standalone title
save("flow.excalidraw", E)
```

Helpers: `box`, `ellipse`, `diamond`, `line`, `frame`, `group`, `arrow`
(bound or free), `text`, `save`, `load`. For everything else the format supports
--- freedraw, images, embeds, curved and elbowed arrows, all fonts and
fill styles --- see `references/schema.md` and pass extra fields through
the element dicts.

## Render and inspect --- see your own output

After generating, RENDER the diagram and look at it before delivering;
layout bugs (overlap, collisions, misaligned arrows) are invisible in
JSON and obvious in a picture:

```bash
<this skill dir>/scripts/render.sh flow.excalidraw   # -> flow.svg (+ flow.pdf on macOS)
```

Then Read the PDF (the Read tool renders it visually), fix, re-render ---
repeat until it looks right. The renderer caches its npm dependencies in
the skill directory after the first run; no browser install. It honours
the file's `viewBackgroundColor` and skips deleted elements. Frames
render natively --- true clipping, names, and frame opacity as the app
draws them (name truncation uses approximate glyph metrics, so a long
name's cutoff can differ slightly; drag-together remains app-only).
Embeds (`embeddable`/`iframe`) become gray placeholder boxes showing
their link, drawn on top of everything else — matching the app's final
on-top rendering pass for iframe-like elements.
It warns on stderr about anything it cannot preview faithfully ---
unsupported element kinds, images whose `files` entry is missing,
SVG-format image files (the PDF leg can misrender those; prefer PNG) ---
and fails outright on an empty scene.

For large diagrams, build the element list in sections (generate a
region, render, then extend) rather than emitting one huge array blind,
and let the layout mirror the concept: fan-out for one-to-many, a
timeline for sequences, convergence for aggregation.

**B. File-owned (round-trip with a human).** The `.excalidraw` JSON is the
source of truth. You create it (the library is still the easiest way for
the first version), the human drags it onto excalidraw.com, edits, and
saves it back over the same path; you then continue by **reading and
editing that JSON in place** — never by regenerating, which would destroy
the human's edits. Open with the library's `load()` (it registers every
existing id, so helper-made additions never collide) and write back with
`save(path, doc=doc)`, which preserves the document's `source`, images,
app state, and any top-level fields it doesn't recognize. When you
move or resize a shape in JSON, also recompute the `x`/`y`/`points` of
every arrow bound to it — bindings make arrows follow *drags in the app*,
they do not relocate stored geometry on load. The format reference below
is what you need for in-place edits.

## Element format reference (for in-place edits)

The condensed essentials follow; `references/schema.md` covers the FULL
format --- every element type (including freedraw, image, frame,
embeddable), every fill and stroke style, all eight active font codes,
curved and
elbowed arrows, groups, and the files map for images.

Required on every element: `type`, unique `id`, `x`, `y`, `width`,
`height`. App-saved files also carry `angle`, `groupIds`, `frameId`,
`boundElements`, `isDeleted`, `link`, `locked`, `seed`, `version`,
`versionNonce`, `updated`, and (on text) `lineHeight`, `containerId`,
`originalText`, `autoResize`. The library emits all of these; when editing
a human-saved file, the fields are already there — keep `id`s and `seed`
stable, and on each element you change bump `version`, give a fresh
`versionNonce` (any new positive int), and refresh `updated` (epoch ms).
The library's helpers do this automatically when they mutate a loaded
element (binding an arrow, framing, grouping); do it by hand for fields
you edit directly. (One deliberate exception: for elements the library
authored and still holds in memory in the same process, it bumps
`version` and `versionNonce` deterministically and keeps its fixed
timestamp, so a generator that saves between sections still emits
diffable output; anything that comes back through `load()` is treated as
externally authored and gets full app-style metadata bumps.)

Defaults: `strokeColor #1e1e1e`, `backgroundColor transparent`,
`fillStyle solid`, `strokeWidth 2`. `roundness: {"type": 3}` gives
rectangles rounded corners.

**Shape labels use container binding.** The shape lists the text in
`boundElements`; the text points back via `containerId`, with the raw
unwrapped string in `originalText` (the app reflows it into `text`,
inserting soft line breaks). Stored label geometry is rendered as-is on
load (the app re-centres it only during in-app edits) — when you move or
resize a shape in JSON, recompute its bound label's `x`/`y` too, and
when you rotate one, set the label's `angle` to match (the app's
load-time repair copies the container angle; headless export does not).

> **WARNING:** There is no `"label"` property on shapes. Setting one is
> silently ignored and produces blank shapes. Always use container binding
> (the library's `box(..., label=...)` does this).

**Arrow bindings (required for round-trip).** A bound arrow follows its
shapes when a human drags them. Straight arrows bind with
`startBinding`/`endBinding = {"elementId", "focus", "gap"}` — `focus` is
the app-computed attachment eccentricity and `gap` the endpoint's actual
distance to the target, so PRESERVE app-written values when editing;
`focus: 0, gap: 4` is what the library writes for its center-aimed
arrows, not a format rule. The bound shapes must list the arrow in their
own `boundElements` (two-way).
Do not use `fixedPoint` on straight arrows — the format reserves it for
elbowed arrows; the app never writes it on straight arrows and ignores
the stray field. Place each endpoint `gap` pixels OUTSIDE the shape's
outline — the app treats `gap` as the endpoint's real distance to the
shape, so edge-touching geometry paired with a nonzero `gap` relocates
on the first drag; the library's `arrow(start=..., end=...)` computes
all of this (including true ellipse/diamond edges).

**Standalone text:** `x` is the LEFT edge. To centre at `cx`, use
`x = cx - text_width(s, size) / 2` with the library's `text_width`: it has
the real glyph widths of Helvetica (`FONT_FAMILY = 2`), and estimates 0.6 em
per character for the other fonts, where all-caps strings run wider —
shorten them or leave slack. `textAlign` anchors glyphs within the
element's `width` box (at 0, width/2, or width) — where widths are
estimates, prefer `left` and position via `x`. The library does not wrap
labels: for Helvetica it warns when a label is wider than its shape; add
`\n` or widen the shape.

**Drawing order is z-order** (first = back). Emit background zones first,
then each shape immediately followed by its bound label, then its arrows.

## Fonts, register, and sizing

- `fontFamily`: **1 = Virgil** (hand-drawn) — right when the file lives on
  excalidraw.com. **2 = Helvetica** — use when the deliverable is a PDF:
  Helvetica is deliberately a LOCAL font (never embedded), so the SVG and
  the macOS PDF conversion both use the installed system Helvetica and
  agree; every other code embeds as subsetted woff2 in the SVG but is
  substituted by system fonts in the PDF leg (and non-macOS SVG viewers
  substitute an Arial-alike for Helvetica). Set
  `excalidraw_lib.FONT_FAMILY` once per generator. Use emoji sparingly:
  the macOS PDF path renders them (Apple Color Emoji fallback), but
  non-mac SVG viewers and in-app rendering depend on each platform's
  emoji fonts.
- `roughness`: **0**, clean single strokes, is the default of this skill
  (`excalidraw_lib.ROUGHNESS`); use it for every diagram unless the user
  asks for a hand-drawn look, which is **1** (the app's own default).
- `customData.headAngle` on an arrow: the opening of its `triangle` heads in
  degrees, which `render.sh` applies when `roughness` is 0. The library writes
  `excalidraw_lib.HEAD_ANGLE`, **28** (narrow and pointed), to every arrow;
  set it to another value, or to `None` for the app's own wide head (50).
  A head stays at least three times as wide as its line.
  The app keeps the field but always shows its own head on the canvas.
- Minimum font sizes: 16 body/labels, 20 titles, 14 only for sparing
  secondary annotations. Minimum labeled-shape size ~120×60; keep 20–30px
  gaps between elements.
- **If the diagram will be placed at a fixed width** (a paper column, a
  slide region), size the canvas for the *placed* text size:
  `placed_pt ≈ font_px × target_width_pt / canvas_px_width` — keep it
  ≥ 6 pt. A 600 px-wide canvas with 15 px text placed at a 240 pt column
  lands at 6 pt; a 1,500 px canvas lands at an unreadable 2.4 pt.

## Colors

Use `references/colors.md` (pastel fills for shapes, saturated strokes)
consistently. Text contrast matters: never light gray on white. For dark
diagrams see `references/dark-mode.md`; fuller examples in
`references/examples.md`.
