# Excalidraw Examples

## Example 1: generator-owned flow (recommended)

A three-box pipeline chain with bound arrows, via the library. Bound
arrows follow their shapes when a human drags them in the app.

```python
import sys; sys.path.insert(0, "<skill dir>/scripts")
import excalidraw_lib as xl
from excalidraw_lib import box, arrow, text, save

xl.FONT_FAMILY = 2   # Helvetica: this diagram is rendered to PDF
xl.ROUGHNESS = 0     # tight strokes for print

E = []
text(E, 240, 20, "Build Pipeline", 24)
src = box(E, 40, 80, 180, 70, "Sources", 18, "#a5d8ff")
ci  = box(E, 300, 80, 180, 70, "CI\n(checks)", 18, "#fff3bf")
rel = box(E, 560, 80, 180, 70, "Release", 18, "#b2f2bb")
arrow(E, start=src, end=ci, label="push")
arrow(E, start=ci, end=rel, label="tag")
# A decorative enclosure (draw-order only; for real grouping that moves
# together in the app, use group(E, src, ci, rel) or frame()):
box(E, 24, 60, 740, 110, None, 18, "transparent",
    stroke_style="dashed", stroke="#868e96")
arrow(E, x=390, y=170, points=[[0, 0], [0, 40]])
text(E, 300, 216, "artifacts, byte-identical", 16, colour="#495057")
save("pipeline.excalidraw", E)
```

## Example 2: raw JSON, two bound boxes (for in-place edits)

The minimal shape of a file-owned diagram — what you'll be editing after
a human saves from the app. Note the two-way bindings: the arrow's
`startBinding`/`endBinding` AND each rectangle listing the arrow in its
`boundElements`.

```json
{
  "type": "excalidraw", "version": 2, "source": "excalidraw-skill",
  "appState": { "viewBackgroundColor": "#ffffff" },
  "elements": [
    { "type": "rectangle", "id": "b1", "x": 100, "y": 100, "width": 200, "height": 80,
      "roundness": { "type": 3 }, "backgroundColor": "#a5d8ff", "fillStyle": "solid",
      "strokeColor": "#1e1e1e", "strokeWidth": 2, "strokeStyle": "solid",
      "angle": 0, "roughness": 1, "opacity": 100, "groupIds": [], "frameId": null,
      "seed": 1001, "version": 1, "versionNonce": 2001, "isDeleted": false,
      "updated": 1724500000000, "link": null, "locked": false,
      "boundElements": [ { "id": "t1", "type": "text" }, { "id": "a1", "type": "arrow" } ] },
    { "type": "text", "id": "t1", "x": 108, "y": 127, "width": 184, "height": 25,
      "text": "Start", "originalText": "Start", "fontSize": 20, "fontFamily": 1,
      "strokeColor": "#1e1e1e", "textAlign": "center", "verticalAlign": "middle",
      "lineHeight": 1.25, "containerId": "b1", "autoResize": true,
      "angle": 0, "roughness": 1, "opacity": 100, "groupIds": [], "frameId": null,
      "seed": 1002, "version": 1, "versionNonce": 2002, "isDeleted": false,
      "updated": 1724500000000, "link": null, "locked": false, "boundElements": [],
      "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 2,
      "strokeStyle": "solid", "roundness": null },
    { "type": "rectangle", "id": "b2", "x": 450, "y": 100, "width": 200, "height": 80,
      "roundness": { "type": 3 }, "backgroundColor": "#b2f2bb", "fillStyle": "solid",
      "strokeColor": "#1e1e1e", "strokeWidth": 2, "strokeStyle": "solid",
      "angle": 0, "roughness": 1, "opacity": 100, "groupIds": [], "frameId": null,
      "seed": 1003, "version": 1, "versionNonce": 2003, "isDeleted": false,
      "updated": 1724500000000, "link": null, "locked": false,
      "boundElements": [ { "id": "a1", "type": "arrow" } ] },
    { "type": "arrow", "id": "a1", "x": 304, "y": 140, "width": 142, "height": 0,
      "points": [[0, 0], [142, 0]], "startArrowhead": null, "endArrowhead": "arrow",
      "startBinding": { "elementId": "b1", "focus": 0, "gap": 4 },
      "endBinding": { "elementId": "b2", "focus": 0, "gap": 4 },
      "lastCommittedPoint": null, "elbowed": false,
      "strokeColor": "#1e1e1e", "strokeWidth": 2, "strokeStyle": "solid",
      "angle": 0, "roughness": 1, "opacity": 100, "groupIds": [], "frameId": null,
      "seed": 1004, "version": 1, "versionNonce": 2004, "isDeleted": false,
      "updated": 1724500000000, "link": null, "locked": false, "boundElements": [],
      "backgroundColor": "transparent", "fillStyle": "solid", "roundness": null }
  ]
}
```
