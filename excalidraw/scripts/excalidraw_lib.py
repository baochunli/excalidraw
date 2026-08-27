"""Excalidraw element helpers: generate .excalidraw files that load AND edit
cleanly on excalidraw.com (full round-trip: agent generates, human edits in
the app, agent continues on the saved file).

Every element carries the full boilerplate the app expects, and arrows can
be BOUND to shapes (two-way, focus/gap) so they follow when a human drags a
box. Battle-tested schema: mirrors files saved by the app itself.

Quick use:
    from excalidraw_lib import box, arrow, text, save
    E = []
    a = box(E, 100, 100, 200, 80, "Start", 20, "#a5d8ff")
    b = box(E, 450, 100, 200, 80, "End", 20, "#b2f2bb")
    arrow(E, start=a, end=b, label="next")
    save("flow.excalidraw", E)

Round trip: open an app-saved file with load(), which registers every
existing element and group id so helper-made additions never collide.
Append with the helpers, then write back with
save(path, doc["elements"], files=doc.get("files"),
appState=doc.get("appState")) so images and app state survive.

Fonts: FONT_FAMILY 1 = Virgil (hand-drawn; right when the file lives on
excalidraw.com). Set excalidraw_lib.FONT_FAMILY = 2 (Helvetica) for
diagrams rendered headlessly to SVG/PDF -- Virgil is not installed outside
the app and falls back unpredictably; the full code table (5 Excalifont,
3 Cascadia code, ...) is in references/schema.md. ROUGHNESS: 1 = sketchy strokes
(app default), 0 = tight single strokes (better for print).
"""

import json

FONT_FAMILY = 1   # 1 Virgil (app look) | 2 Helvetica (deterministic renders)
ROUGHNESS = 1     # 1 sketchy | 0 tight
UPDATED = 1724500000000
_seq = 0
_used = set()     # every element/group id seen or minted in this process


def _register(elements):
    "Record existing ids so freshly minted ones never collide with them."
    for el in elements:
        _used.add(el.get("id"))
        for g in el.get("groupIds") or ():
            _used.add(g)


def _fresh(prefix):
    global _seq
    while True:
        _seq += 1
        cand = f"{prefix}{_seq}"
        if cand not in _used:
            _used.add(cand)
            return cand


def _text_bounds(s, size):
    "Estimated bounds (0.6 em/char, 1.25 line height); multiline-aware."
    lines = s.split("\n")
    w = round(max(max(len(ln) for ln in lines), 1) * size * 0.6)
    h = round(len(lines) * size * 1.25)
    return w, h


def _base(kind, x, y, w, h, **kw):
    el = {
        "id": _fresh(kind[0]),
        "type": kind,
        "x": x, "y": y, "width": w, "height": h,
        "angle": 0,
        "strokeColor": "#1e1e1e",
        "backgroundColor": "transparent",
        "fillStyle": "solid",
        "strokeWidth": 2,
        "strokeStyle": "solid",
        "roughness": ROUGHNESS,
        "opacity": 100,
        "groupIds": [],
        "frameId": None,
        "roundness": {"type": 3} if kind == "rectangle" else None,
        "seed": 1000 + _seq,
        "version": 1,
        "versionNonce": 2000 + _seq,
        "isDeleted": False,
        "boundElements": [],
        "updated": UPDATED,
        "link": None,
        "locked": False,
    }
    el.update(kw)
    return el


def _shape(kind, elements, x, y, w, h, label, size, bg, stroke_style, stroke):
    _register(elements)
    r = _base(kind, x, y, w, h, backgroundColor=bg,
              strokeStyle=stroke_style, strokeColor=stroke)
    elements.append(r)
    if label:
        th = _text_bounds(label, size)[1]
        t = _base("text", x + 8, y + (h - th) / 2, w - 16, th,
                  roundness=None,
                  text=label, originalText=label, fontSize=size,
                  fontFamily=FONT_FAMILY, textAlign="center",
                  verticalAlign="middle", lineHeight=1.25,
                  containerId=r["id"], autoResize=True)
        r["boundElements"].append({"id": t["id"], "type": "text"})
        elements.append(t)
    return r


def box(elements, x, y, w, h, label=None, size=20, bg="transparent",
        stroke_style="solid", stroke="#1e1e1e"):
    return _shape("rectangle", elements, x, y, w, h, label, size, bg,
                  stroke_style, stroke)


def ellipse(elements, x, y, w, h, label=None, size=20, bg="transparent",
            stroke_style="solid", stroke="#1e1e1e"):
    return _shape("ellipse", elements, x, y, w, h, label, size, bg,
                  stroke_style, stroke)


def diamond(elements, x, y, w, h, label=None, size=20, bg="transparent",
            stroke_style="solid", stroke="#1e1e1e"):
    return _shape("diamond", elements, x, y, w, h, label, size, bg,
                  stroke_style, stroke)


def line(elements, x, y, points, stroke="#1e1e1e", stroke_style="solid"):
    "Unbound polyline; end the points at [0, 0] to close the shape."
    _register(elements)
    ln = _base("line", x, y,
               max(p[0] for p in points) - min(p[0] for p in points),
               max(p[1] for p in points) - min(p[1] for p in points),
               roundness=None, points=points, strokeColor=stroke,
               strokeStyle=stroke_style, lastCommittedPoint=None,
               startBinding=None, endBinding=None,
               startArrowhead=None, endArrowhead=None)
    elements.append(ln)
    return ln


def frame(elements, x, y, w, h, name, members=()):
    """A named app frame; members move and clip with it.

    Members' bound labels join the frame too, and the whole block is
    reordered to sit contiguously just before the frame element -- the
    canonical order the app itself writes (this may lift members above
    unrelated elements added after them).
    """
    _register(elements)
    f = _base("frame", x, y, w, h, name=name, roundness=None)
    block, block_ids = [], set()

    def take(el):
        if el["id"] not in block_ids:
            block_ids.add(el["id"])
            block.append(el)

    by_id = {el.get("id"): el for el in elements}
    for m in members:
        m["frameId"] = f["id"]
        take(m)
        for be in m.get("boundElements") or ():
            bound = by_id.get(be.get("id"))
            if bound is not None and be.get("type") == "text":
                bound["frameId"] = f["id"]
                take(bound)
    elements[:] = [el for el in elements if el["id"] not in block_ids]
    elements.extend(block)
    elements.append(f)
    return f


def group(*members):
    """Group elements so the app selects and moves them together.

    When nesting, create the INNERMOST group first: groupIds must run
    innermost -> outermost and each call appends at the end.
    """
    _register(members)
    gid = _fresh("g")
    for m in members:
        m["groupIds"] = (m.get("groupIds") or []) + [gid]
    return gid


def _edge_point(el, toward_x, toward_y, gap):
    """Point just outside el's boundary (by gap) toward a target, honouring
    the outline: ellipse and diamond get their true edge, everything else
    is clipped as a rectangle. Rotated shapes are treated as unrotated."""
    a, b = el["width"] / 2, el["height"] / 2
    cx, cy = el["x"] + a, el["y"] + b
    dx, dy = toward_x - cx, toward_y - cy
    dist = (dx * dx + dy * dy) ** 0.5
    if dist == 0 or a == 0 or b == 0:
        return cx, cy
    kind = el.get("type")
    if kind == "ellipse":
        t = 1 / (((dx / a) ** 2 + (dy / b) ** 2) ** 0.5)
    elif kind == "diamond":
        t = 1 / (abs(dx) / a + abs(dy) / b)
    else:
        tx = a / abs(dx) if dx else float("inf")
        ty = b / abs(dy) if dy else float("inf")
        t = min(tx, ty)
    t += gap / dist
    return cx + dx * t, cy + dy * t


def arrow(elements, x=None, y=None, points=None, start=None, end=None,
          label=None, size=16, head="arrow", stroke="#1e1e1e",
          stroke_style="solid", gap=4):
    """Free arrow (x, y, points) or bound arrow (start/end shape elements).

    Bound arrows register two-way (startBinding/endBinding + the shapes'
    boundElements), so the app keeps them attached when a human drags a
    shape. Straight arrows only (focus/gap; never fixedPoint). Start and
    end must be different shapes.
    """
    _register(elements)
    if start is not None and end is not None and (
            start is end or start["id"] == end["id"]):
        raise ValueError("arrow start and end must be different shapes")
    if start is not None or end is not None:
        c2 = (end["x"] + end["width"] / 2, end["y"] + end["height"] / 2) \
            if end else (x, y)
        c1 = (start["x"] + start["width"] / 2,
              start["y"] + start["height"] / 2) if start else (x, y)
        p1 = _edge_point(start, *c2, gap) if start else (x, y)
        p2 = _edge_point(end, *c1, gap) if end else (x, y)
        x, y = p1
        points = [[0, 0], [p2[0] - p1[0], p2[1] - p1[1]]]
    a = _base("arrow", x, y,
              max(p[0] for p in points) - min(p[0] for p in points),
              max(p[1] for p in points) - min(p[1] for p in points),
              roundness=None, points=points, strokeColor=stroke,
              strokeStyle=stroke_style,
              startBinding=({"elementId": start["id"], "focus": 0, "gap": gap}
                            if start else None),
              endBinding=({"elementId": end["id"], "focus": 0, "gap": gap}
                          if end else None),
              startArrowhead=None, endArrowhead=head,
              lastCommittedPoint=None, elbowed=False)
    for shape in (start, end):
        if shape is not None:
            if shape.get("boundElements") is None:
                shape["boundElements"] = []
            shape["boundElements"].append({"id": a["id"], "type": "arrow"})
    elements.append(a)
    if label:
        tw, th = _text_bounds(label, size)
        t = _base("text", a["x"], a["y"] - th - 2, tw, th,
                  roundness=None, text=label, originalText=label,
                  fontSize=size, fontFamily=FONT_FAMILY, textAlign="center",
                  verticalAlign="middle", lineHeight=1.25,
                  containerId=a["id"], autoResize=True)
        a["boundElements"].append({"id": t["id"], "type": "text"})
        elements.append(t)
    return a


def text(elements, x, y, s, size=20, colour="#1e1e1e", align="left"):
    """Standalone text (multiline via \\n). x is the LEFT edge; to centre
    at cx, pass x = cx - len(longest_line) * size * 0.3. Widths are
    estimates (0.6 em/char): all-caps strings can run wider."""
    _register(elements)
    tw, th = _text_bounds(s, size)
    t = _base("text", x, y, tw, th,
              roundness=None, strokeColor=colour,
              text=s, originalText=s, fontSize=size, fontFamily=FONT_FAMILY,
              textAlign=align, verticalAlign="top", lineHeight=1.25,
              containerId=None, autoResize=True)
    elements.append(t)
    return t


def load(path):
    """Open an existing .excalidraw file for round-trip editing. Returns
    the whole document dict; every element and group id in it is
    registered so helper-made additions never collide. Edit
    doc["elements"] in place or append with the helpers, then:
    save(path, doc["elements"], files=doc.get("files"),
         appState=doc.get("appState"))."""
    with open(path) as fh:
        doc = json.load(fh)
    _register(doc.get("elements", []))
    return doc


def save(path, elements, background="#ffffff", source="excalidraw-skill",
         files=None, appState=None):
    """Write the .excalidraw envelope. Pass files= and appState= from a
    load()ed document so image data and app state survive the round trip;
    an appState with its own viewBackgroundColor wins over background."""
    state = {"viewBackgroundColor": background}
    if appState:
        state = dict(appState)
        state.setdefault("viewBackgroundColor", background)
    doc = {
        "type": "excalidraw",
        "version": 2,
        "source": source,
        "elements": elements,
        "appState": state,
        "files": files or {},
    }
    with open(path, "w") as fh:
        json.dump(doc, fh, indent=1)
    return path
