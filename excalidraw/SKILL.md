---
name: excalidraw
description: "Hand-drawn Excalidraw JSON diagrams (arch, flow, seq)."
version: 1.1.0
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
the file's `viewBackgroundColor` and skips deleted elements. Frames are
drawn as dashed rectangles with their name above (the true frame ---
clipping, drag-together --- exists only in the app); members outside a
frame's bounds appear unclipped in the preview. Embeds
(`embeddable`/`iframe`) become gray placeholder boxes showing their link.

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
`save(path, doc["elements"], files=doc.get("files"),
appState=doc.get("appState"))` so images and app state survive. When you
move or resize a shape in JSON, also recompute the `x`/`y`/`points` of
every arrow bound to it — bindings make arrows follow *drags in the app*,
they do not relocate stored geometry on load. The format reference below
is what you need for in-place edits.

## Element format reference (for in-place edits)

The condensed essentials follow; `references/schema.md` covers the FULL
format --- every element type (including freedraw, image, frame,
embeddable), every fill and stroke style, all nine font codes, curved and
elbowed arrows, groups, and the files map for images.

Required on every element: `type`, unique `id`, `x`, `y`, `width`,
`height`. App-saved files also carry `angle`, `groupIds`, `frameId`,
`boundElements`, `isDeleted`, `link`, `locked`, `seed`, `version`,
`versionNonce`, `updated`, and (on text) `lineHeight`, `containerId`,
`originalText`, `autoResize`. The library emits all of these; when editing
a human-saved file, the fields are already there — keep `id`s and `seed`
stable, and on each element you change bump `version`, give a fresh
`versionNonce` (any new positive int), and refresh `updated` (epoch ms).

Defaults: `strokeColor #1e1e1e`, `backgroundColor transparent`,
`fillStyle solid`, `strokeWidth 2`. `roundness: {"type": 3}` gives
rectangles rounded corners.

**Shape labels use container binding.** The shape lists the text in
`boundElements`; the text points back via `containerId` (and mirrors the
string in `originalText`). The app recenters bound text on load.

> **WARNING:** There is no `"label"` property on shapes. Setting one is
> silently ignored and produces blank shapes. Always use container binding
> (the library's `box(..., label=...)` does this).

**Arrow bindings (required for round-trip).** A bound arrow follows its
shapes when a human drags them. Straight arrows bind with
`startBinding`/`endBinding = {"elementId", "focus": 0, "gap": 4}` and the
bound shapes must list the arrow in their own `boundElements` (two-way).
Do not use `fixedPoint` on straight arrows — the format reserves it for
elbowed arrows, and files carrying it on straight arrows have failed to
load on excalidraw.com. Place the arrow's endpoints at the shape edges;
the library's `arrow(start=..., end=...)` computes all of this (including
true ellipse/diamond edges).

**Standalone text:** `x` is the LEFT edge. To centre at `cx`, use
`x = cx - len(longest_line) * fontSize * 0.3` (widths are estimated at
0.6 em per character; all-caps strings run wider — shorten them or leave
slack). `textAlign` does not reposition standalone text.

**Drawing order is z-order** (first = back). Emit background zones first,
then each shape immediately followed by its bound label, then its arrows.

## Fonts, register, and sizing

- `fontFamily`: **1 = Virgil** (hand-drawn) — right when the file lives on
  excalidraw.com, where Virgil exists. **2 = Helvetica** — use for any
  diagram rendered headlessly to SVG/PDF: Virgil is not installed outside
  the app and falls back unpredictably. Set `excalidraw_lib.FONT_FAMILY`
  once per generator. Avoid emoji: headless renders have no emoji font
  (tofu boxes), and in-app rendering depends on platform fallback.
- `roughness`: **1** sketchy (app default), **0** tight single strokes —
  prefer 0 for print. Module default: `excalidraw_lib.ROUGHNESS`.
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
