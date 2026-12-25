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
| `line` | like `arrow` with no heads/bindings; close the shape by ending at `[0, 0]`. On every linear element the FIRST `points` entry must be `[0, 0]` (the loader shifts nonconforming geometry) |
| `freedraw` | hand-drawn stroke: `points` plus `simulatePressure: true` with `pressures: []` (the app's form when there is no pen data); with real pen data `pressures` matches `points` in length. Also carries `lastCommittedPoint` (`null` unless mid-draw) |
| `image` | `fileId` into the top-level `files` map (`null` while a paste/upload is pending); `status: "pending" | "saved" | "error"`, `scale: [1, 1]` |
| `frame` | a named container; members carry the frame's id in their `frameId`; the frame has `name` |
| `embeddable` | embeds a URL (`link`); rendered as an iframe by the app |
| `iframe` | app-internal iframe element (embeddable-shaped, plus optional `customData.generationData` holding AI-generation state: `pending`, `done` with HTML, or `error` with code/message) |
| `magicframe` | AI-generation frame; frame-like (`name`, members via `frameId`) |

## Properties on every element

`strokeColor`, `backgroundColor`, `fillStyle`, `strokeWidth` (1 thin, 2
bold, 4 extra bold), `strokeStyle` (`solid` | `dashed` | `dotted`),
`roughness` (0 architect, clean lines and what this skill writes; 1 artist, the
app's default; 2 cartoonist),
`opacity` (0–100), `angle` (radians, rotation about the element centre),
`groupIds`, `frameId`, `boundElements` (NULLABLE: the app writes `null`
on fresh elements; the library's `load()` reconstructs the two-way list
from the document), `link`, `locked`, plus the
bookkeeping fields (`seed`, `version`, `versionNonce`, `updated`,
`isDeleted`) and optional `customData` (arbitrary JSON the app preserves).
Files saved by the app also carry a fractional `index`
("a0", "a1", …) for z-order — preserve it when editing; omit it when
generating (the app rebuilds it from array order).

`link` holds either an external URL or an app-internal object link: a
same-host URL whose query string contains `element=<elementId>` (or a
group id) in any position, which the app navigates to on click.

`fillStyle`: `solid` | `hachure` | `cross-hatch` | `zigzag`.

`roundness`: `null` sharp; `{"type": 3}` adaptive radius (rectangles,
images, and iframe/embeddable); `{"type": 2}` proportional radius
(curved linear elements AND rounded diamonds); `{"type": 1}` legacy
(currently rendered identically to proportional type 2 — preserve in old
files, don't emit). An optional `value` overrides the radius for
adaptive type 3 only (ignored for types 1–2).

## Fonts (`fontFamily` codes, from the excalidraw source)

| Code | Font | Use |
|---:|---|---|
| 1 | Virgil | legacy hand-drawn (app-installed only) |
| 2 | Helvetica | local system font, never embedded; right for headless PDF renders |
| 3 | Cascadia | code/monospace |
| 5 | Excalifont | current hand-drawn default |
| 6 | Nunito | clean sans |
| 7 | Lilita One | display/heavy |
| 8 | Comic Shanns | comic |
| 9 | Liberation Sans | metric-compatible sans |

(Code 4 is historic and unused; some newer app builds add 10 = Assistant,
which the headless renderer bundled with this skill does not support.)

Text fields: `text` (REQUIRED — the rendered string; if it is missing,
not a string, or EMPTY the loader blanks and deletes the element),
`fontSize`,
`textAlign` (`left`|`center`|`right`), `verticalAlign`
(`top`|`middle`|`bottom`), `lineHeight` (family-dependent default,
1.15–1.35; 1.25 for the Virgil/Excalifont class — preserve the stored
value when editing), `originalText` (the UNWRAPPED source string, not a
mirror: `text` holds its wrapped form, and the app reflows only during
in-app edits — NOT on load — so when changing a bound label in JSON,
write the unwrapped string to `originalText` and a form that fits the
container to `text`, inserting `\n` yourself if the label is wider than
the container, and update the text element's width/height), `autoResize`.
(Legacy `baseline` survives loads harmlessly in old files — do not emit
it in new elements.)

## Arrows: heads, curves, elbows

- Arrowheads (`startArrowhead` / `endArrowhead`): `null`, `"arrow"`,
  `"bar"`, `"dot"`, `"triangle"`, `"triangle_outline"`, `"circle"`,
  `"circle_outline"`, `"diamond"`, `"diamond_outline"`, and the crowfoot
  variants `"crowfoot_one"`, `"crowfoot_many"`, `"crowfoot_one_or_many"`
  for ER diagrams.
- Bindable targets are not just shapes: rectangles, ellipses, diamonds,
  standalone text (never a container-bound label), images,
  iframe/embeddable, frames, and magicframes can all anchor an arrow
  end.
- Arrows (unlike lines) can also BE text containers: a bound label
  points at the arrow via `containerId`, and the app derives the label's
  displayed position from the arrow path's midpoint, refreshing the
  stored `x`/`y` — don't hand-tune bound-label coordinates on arrows.
- **Straight** (default, `roundness: null`): bind with
  `startBinding`/`endBinding` `{"elementId", "focus", "gap"}` — do not
  use `fixedPoint` here: the format reserves it for elbowed arrows, and
  the app never writes it on straight arrows (loaders tolerate the stray
  field, but it is noncanonical and ignored).
- **Curved**: three or more entries in `points` plus
  `roundness: {"type": 2}` (proportional radius) — the app splines
  through the waypoints.
- **Elbowed**: `"elbowed": true` with axis-aligned waypoints. Bindings
  here REQUIRE `fixedPoint` (the loader drops an elbow binding without
  one): `[x, y]` normalized to the bound shape's width/height. App-written
  values sit slightly OUTSIDE the outline (a hair beyond 0–1, e.g. ~1.05
  on the right edge of a narrow shape), and the app nudges exact 0.5 to
  0.5001 — so preserve app-written values verbatim; a generated on-edge
  approximation like `[1, 0.5001]` loads, but may attach a few pixels off
  from where the app itself would place it. Every elbow arrow carries
  `fixedSegments`, `startIsSpecial`, and `endIsSpecial` — the app emits
  all three on every one; when generating, emit the defaults (`[]`,
  `false`, `false`), and preserve app-written values when editing. Each
  locked segment in `fixedSegments` is
  `{"start": [x, y], "end": [x, y], "index": n}` (local points into
  `points`). All linear elements (arrows and lines) also serialize
  `lastCommittedPoint` (`null` unless mid-draw), and ordinary arrows
  carry `elbowed: false`.

## Images

Element: `{"type": "image", "fileId": "<id>", "status": "saved",
"scale": [1, 1], ...geometry/bookkeeping}` — `scale` entries are X/Y
flip factors (`-1` mirrors that axis). An optional `crop` needs ALL six
fields: `{"x", "y", "width", "height"}` (the crop window, in natural
image pixels) plus `"naturalWidth"`/`"naturalHeight"` (the uncropped
image size) — omitting the natural dimensions propagates `NaN` through
rendering. Preserve app-written crops when editing. Top-level `files` map:

```json
"files": { "<id>": { "id": "<id>", "mimeType": "image/png",
                     "dataURL": "data:image/png;base64,....",
                     "created": 1724500000000 } }
```

Renderable `mimeType`s: `image/png`, `image/jpeg`, `image/svg+xml`,
`image/gif`, `image/webp`, `image/bmp`, `image/x-icon`, `image/avif`,
`image/jfif`. (The file-record type also admits
`application/octet-stream`, but the app's image cache REJECTS such
records — an image referencing one never draws.) File records may also
carry optional `lastRetrieved` (epoch ms) and `version` metadata —
preserve both when editing.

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

App-exported `appState` also carries `gridSize`, `gridStep`, and
`gridModeEnabled` — preserve them when editing; omit when generating.
