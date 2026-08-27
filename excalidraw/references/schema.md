# Excalidraw format: full feature reference

Everything the file format supports, beyond the common helpers. The library
(`scripts/excalidraw_lib.py`) covers rectangles, ellipses, diamonds, text,
bound/free arrows, lines, frames, and groups; anything else here can be
emitted as raw element dicts (pass extra fields through `_base(**kw)`) or
edited into an existing file.

## Element types

| type | Notes |
|---|---|
| `rectangle` | `roundness: {"type": 3}` for rounded corners (adaptive radius) |
| `ellipse` | |
| `diamond` | decision nodes; supports container-bound text like the others |
| `text` | standalone or bound (`containerId`); see fonts below |
| `arrow` | linear; bindings, arrowheads, curved and elbowed variants below |
| `line` | like `arrow` with no heads/bindings; close the shape by ending at `[0, 0]` |
| `freedraw` | hand-drawn stroke: `points` plus `pressures` (same length) and `simulatePressure: true` when no real pressure data |
| `image` | `fileId` into the top-level `files` map; `status: "saved"`, `scale: [1, 1]` |
| `frame` | a named container; members carry the frame's id in their `frameId`; the frame has `name` |
| `embeddable` | embeds a URL (`link`); rendered as an iframe by the app |
| `iframe` | app-internal iframe element (same shape as `embeddable`) |
| `magicframe` | AI-generation frame; frame-like (`name`, members via `frameId`) |

## Properties on every element

`strokeColor`, `backgroundColor`, `fillStyle`, `strokeWidth` (1 thin, 2
bold, 4 extra bold), `strokeStyle` (`solid` | `dashed` | `dotted`),
`roughness` (0 architect/tight, 1 artist/default, 2 cartoonist),
`opacity` (0–100), `angle` (radians, rotation about the element centre),
`groupIds`, `frameId`, `boundElements`, `link`, `locked`, plus the
bookkeeping fields (`seed`, `version`, `versionNonce`, `updated`,
`isDeleted`) and optional `customData` (arbitrary JSON the app preserves).
Files saved by the app also carry a fractional `index`
("a0", "a1", …) for z-order — preserve it when editing; omit it when
generating (the app rebuilds it from array order).

`fillStyle`: `solid` | `hachure` | `cross-hatch` | `zigzag`.

`roundness`: `null` sharp; `{"type": 3}` adaptive radius (rectangles);
`{"type": 2}` proportional radius (curved linear elements AND rounded
diamonds); `{"type": 1}` legacy fixed radius (old files — preserve, don't
emit).

## Fonts (`fontFamily` codes, from the excalidraw source)

| Code | Font | Use |
|---:|---|---|
| 1 | Virgil | legacy hand-drawn (app-installed only) |
| 2 | Helvetica | deterministic; right for headless SVG/PDF renders |
| 3 | Cascadia | code/monospace |
| 5 | Excalifont | current hand-drawn default |
| 6 | Nunito | clean sans |
| 7 | Lilita One | display/heavy |
| 8 | Comic Shanns | comic |
| 9 | Liberation Sans | metric-compatible sans |

(Code 4 is historic and unused; some newer app builds add 10 = Assistant,
which the headless renderer bundled with this skill does not support.)

Text fields: `fontSize`, `textAlign` (`left`|`center`|`right`),
`verticalAlign` (`top`|`middle`|`bottom`), `lineHeight` (1.25),
`originalText`, `autoResize`. (Legacy `baseline` is dropped by current
loaders — do not emit it.)

## Arrows: heads, curves, elbows

- Arrowheads (`startArrowhead` / `endArrowhead`): `null`, `"arrow"`,
  `"bar"`, `"dot"`, `"triangle"`, `"triangle_outline"`, `"circle"`,
  `"circle_outline"`, `"diamond"`, `"diamond_outline"`, and the crowfoot
  variants `"crowfoot_one"`, `"crowfoot_many"`, `"crowfoot_one_or_many"`
  for ER diagrams.
- **Straight** (default, `roundness: null`): bind with
  `startBinding`/`endBinding` `{"elementId", "focus", "gap"}` — do not
  use `fixedPoint` here (the format reserves it for elbowed arrows, and
  straight-arrow files carrying it have failed to load on
  excalidraw.com).
- **Curved**: three or more entries in `points` plus
  `roundness: {"type": 2}` (proportional radius) — the app splines
  through the waypoints.
- **Elbowed**: `"elbowed": true` with axis-aligned waypoints. Bindings
  here REQUIRE `fixedPoint` (the loader drops an elbow binding without
  one): normalized `[x, y]` in 0–1 across the bound shape's width/height,
  e.g. `{"elementId": "r1", "focus": 0, "gap": 4, "fixedPoint": [1, 0.5]}`
  for the middle of the right edge. Elbow arrows may also carry
  `fixedSegments`, `startIsSpecial`, and `endIsSpecial` (app-managed
  routing state — preserve when editing, omit when generating).

## Images

Element: `{"type": "image", "fileId": "<id>", "status": "saved",
"scale": [1, 1], ...geometry/bookkeeping}`; an optional `crop`
(app-written: natural dimensions plus the cropped window) must be
preserved when editing. Top-level `files` map:

```json
"files": { "<id>": { "id": "<id>", "mimeType": "image/png",
                     "dataURL": "data:image/png;base64,....",
                     "created": 1724500000000 } }
```

## Frames and groups

- Frame: emit the `frame` element (with `name`), then set `frameId` on
  every member — including members' bound label texts. Canonical order
  puts a frame's children contiguously immediately BEFORE the frame
  element (`[..., child, child, frame, ...]`); the library's `frame()`
  arranges this. The app clips and moves members with the frame.
- Group: give every member the same string in `groupIds`, ordered
  innermost → outermost when nested (so create the innermost group
  first). Groups move/select together; no container element exists.

## Envelope

```json
{ "type": "excalidraw", "version": 2, "source": "...",
  "elements": [...], "appState": {"viewBackgroundColor": "#ffffff"},
  "files": {} }
```
