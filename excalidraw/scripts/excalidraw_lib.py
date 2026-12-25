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
Edit doc["elements"] in place or append with the helpers, then write
back with save(path, doc=doc), which preserves the document's source,
images, app state, and any unrecognized top-level fields.

Fonts: FONT_FAMILY 1 = Virgil (hand-drawn; right when the file lives on
excalidraw.com). Set excalidraw_lib.FONT_FAMILY = 2 (Helvetica) when the
deliverable is a PDF: the headless SVG embeds the app's own fonts, but
the SVG->PDF conversion substitutes system fonts, and Helvetica is the
one that survives it unchanged; the full code table (5 Excalifont,
3 Cascadia code, ...) is in references/schema.md. ROUGHNESS: 0 = clean single
strokes (the default here), 1 = sketchy strokes (the app's own default).
HEAD_ANGLE: opening of triangle arrowheads in rendered files (narrow by default).
"""

import json
import math
import os
import random
import sys
import tempfile
import time

FONT_FAMILY = 1   # 1 Virgil (app look) | 2 Helvetica (best for print PDFs)
BINDABLE = {"rectangle", "diamond", "ellipse", "image", "iframe",
            "embeddable", "frame", "magicframe", "text"}
# Per-family line heights from the app's font metadata.
LINE_HEIGHTS = {1: 1.25, 2: 1.15, 3: 1.2, 5: 1.25, 6: 1.35, 7: 1.15,
                8: 1.25, 9: 1.15}


def _line_height():
    return LINE_HEIGHTS.get(FONT_FAMILY, 1.25)
ROUGHNESS = 0     # 0 clean single strokes | 1 sketchy (the app's default)
HEAD_ANGLE = 28   # opening of head="triangle" in degrees; None: the app's 50
UPDATED = 1724500000000
_seq = 0
_used = set()   # every element/group id seen or minted in this process
# Element provenance lives ON each dict (stripped by save(), never read
# from files), not in id-keyed globals: an unrelated document sharing an
# id must not alter another in-memory element's state.
#   __xl_fresh__: authored here, not yet persisted (no metadata bumps)
#   __xl_own__:   authored here and persisted (deterministic bumps)
_FRESH, _OWN = "__xl_fresh__", "__xl_own__"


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


def _touch(el):
    """Bump reconciliation metadata (version, versionNonce, updated) on a
    persisted element we mutate; fresh not-yet-saved elements are left
    alone. Elements THIS process authored get deterministic bumps (so a
    generator that saves between sections still emits diffable output);
    elements authored elsewhere get a RANDOM nonce — it is the
    collaboration tie-breaker, and two independent processes editing the
    same element must not agree on it."""
    global _seq
    if el.get(_FRESH):
        return
    el["version"] = (el.get("version") or 0) + 1
    if el.get(_OWN):
        _seq += 1
        if el.get("versionNonce") == 2000 + _seq:
            _seq += 1
        el["versionNonce"] = 2000 + _seq
        el["updated"] = UPDATED
    else:
        nonce = random.randint(1, 2 ** 31 - 1)
        if nonce == el.get("versionNonce"):
            nonce += 1
        el["versionNonce"] = nonce
        el["updated"] = int(time.time() * 1000)


def _rebuild_bound(elements, shape):
    """Reconstruct a nulled boundElements list from the document itself
    (labels via containerId, arrows via their bindings)."""
    sid = shape.get("id")
    out = []
    for el in elements:
        if el.get("isDeleted"):
            continue
        if el.get("type") == "text" and el.get("containerId") == sid:
            out.append({"id": el["id"], "type": "text"})
        elif el.get("type") == "arrow":
            for bnd in (el.get("startBinding"), el.get("endBinding")):
                if bnd and bnd.get("elementId") == sid:
                    out.append({"id": el["id"], "type": "arrow"})
                    break
    return out


def _norm_points(x, y, points):
    """Shift so the first point is [0, 0] (the app normalizes any linear
    element whose first point is nonzero; emitting it pre-normalized
    keeps the JSON app-native)."""
    px, py = points[0]
    if px or py:
        points = [[qx - px, qy - py] for qx, qy in points]
        x, y = x + px, y + py
    return x, y, points


# Helvetica advance widths (AFM, 1/1000 em); other glyphs count 0.6 em.
_HELVETICA = {" ": 278, "!": 278, '"': 355, "%": 889, "&": 667, "'": 191,
              "(": 333, ")": 333, "*": 389, "+": 584, ",": 278, "-": 333,
              ".": 278, "/": 278, ":": 278, ";": 278, "<": 584, "=": 584,
              ">": 584, "@": 1015, "[": 278, "\\": 278, "]": 278, "_": 556,
              "{": 334, "|": 260, "}": 334, "\u2013": 556, "\u2014": 1000,
              "\u2192": 1000, "\u2190": 1000, "\u2026": 1000, "\u00d7": 584}
_HELVETICA.update(dict.fromkeys("0123456789$#?", 556))
_HELVETICA.update(zip("abcdefghijklmnopqrstuvwxyz", (
    556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,
    556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500)))
_HELVETICA.update(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,
    722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611)))


def text_width(s, size):
    """Width in px of the longest line: the real advance widths for
    Helvetica (FONT_FAMILY 2), an estimate of 0.6 em/char otherwise. To
    centre standalone text at cx, pass x = cx - text_width(s, size) / 2."""
    known = _HELVETICA if FONT_FAMILY == 2 else {}
    return max(sum(known.get(ch, 600) for ch in ln)
               for ln in s.split("\n")) * size / 1000


def _text_bounds(s, size):
    "Bounds from text_width and the family line height; multiline-aware."
    lines = s.split("\n")
    w = max(math.ceil(text_width(s, size)), 1)
    h = round(len(lines) * size * _line_height())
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
        _FRESH: True,
    }
    el.update(kw)
    return el


def _shape(kind, elements, x, y, w, h, label, size, bg, stroke_style, stroke):
    _register(elements)
    r = _base(kind, x, y, w, h, backgroundColor=bg,
              strokeStyle=stroke_style, strokeColor=stroke)
    elements.append(r)
    if label:
        tw, th = _text_bounds(label, size)
        # The label is not wrapped here. Only Helvetica widths are exact
        # enough for a warning.
        if FONT_FAMILY == 2 and tw > w:
            print(f"warning: label {label!r} is {tw} px wide, its {kind} "
                  f"{w} px; add a line break or widen the shape",
                  file=sys.stderr)
        t = _base("text", x + 8, y + (h - th) / 2, w - 16, th,
                  roundness=None,
                  text=label, originalText=label, fontSize=size,
                  fontFamily=FONT_FAMILY, textAlign="center",
                  verticalAlign="middle", lineHeight=_line_height(),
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
    x, y, points = _norm_points(x, y, points)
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
    members = list(members)
    f = _base("frame", x, y, w, h, name=name, roundness=None)
    block, block_ids = [], set()

    def take(el):
        if el["id"] not in block_ids:
            block_ids.add(el["id"])
            block.append(el)

    by_id = {el.get("id"): el for el in elements}
    for m in members:
        if not any(el is m for el in elements):
            raise ValueError(
                "frame members must be the very objects present in the "
                "target elements list (copies or foreign elements dangle)")
    for m in members:
        if m.get("boundElements") is None:
            m["boundElements"] = _rebuild_bound(elements, m)
        m["frameId"] = f["id"]
        _touch(m)
        take(m)
        for be in m.get("boundElements") or ():
            bound = by_id.get(be.get("id"))
            if bound is not None and be.get("type") == "text":
                bound["frameId"] = f["id"]
                _touch(bound)
                take(bound)
    # Move the block in DOCUMENT order (not member-argument order): the
    # existing z-order among members is human-authored state.
    keep = [el for el in elements if el["id"] not in block_ids]
    moved = [el for el in elements if el["id"] in block_ids]
    elements[:] = keep + moved
    elements.append(f)
    # Reordering invalidates app-written fractional z-order indices;
    # clear them all so the app rebuilds from the new array order, and
    # bump metadata on each element that loses one (it is a mutation).
    if any("index" in el for el in elements):
        for el in elements:
            if "index" in el:
                del el["index"]
                _touch(el)
    return f


def group(elements, *members):
    """Group elements so the app selects and moves them together.

    Takes the containing elements list first (like every helper) so the
    fresh group id can never collide with one introduced by raw JSON
    edits elsewhere in the document. When nesting, create the INNERMOST
    group first: groupIds must run innermost -> outermost and each call
    appends at the end.
    """
    _register(elements)
    for m in members:
        if not any(e is m for e in elements):
            raise ValueError(
                "group members must be the very objects present in the "
                "target elements list (copies or foreign elements dangle)")
    gid = _fresh("g")
    uniq = []
    for m in members:
        if not any(m is u for u in uniq):
            uniq.append(m)
    by_id = {el.get("id"): el for el in elements}

    def add_gid(el):
        gids = el.get("groupIds") or []
        if gid not in gids:
            el["groupIds"] = gids + [gid]
            _touch(el)

    for m in uniq:
        if m.get("boundElements") is None:
            m["boundElements"] = _rebuild_bound(elements, m)
        add_gid(m)
        # The app includes bound label text when grouping.
        for be in m.get("boundElements") or ():
            if be.get("type") == "text":
                t = by_id.get(be.get("id"))
                if t is not None:
                    add_gid(t)
    return gid


def _corner_radius(el):
    "The app's corner radius for a rounded rectangle (adaptive rules)."
    r = el.get("roundness")
    if not r:
        return 0.0
    x = min(el["width"], el["height"])
    if r.get("type") == 3:
        fixed = r.get("value", 32)
        return x * 0.25 if x <= fixed / 0.25 else fixed
    return x * 0.25


def _seg_dist(px, py, x1, y1, x2, y2):
    "Euclidean distance from a point to a segment."
    vx, vy = x2 - x1, y2 - y1
    L2 = vx * vx + vy * vy
    u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - x1) * vx +
                                               (py - y1) * vy) / L2))
    return math.hypot(px - (x1 + vx * u), py - (y1 + vy * u))


def _diamond_outline(el):
    """Closed polyline approximating the diamond outline. Rounded
    diamonds (any roundness) replace each vertex with the app's cubic
    corner curve: edge points trimmed at 25% of the edge (proportional
    types) or at the adaptive radius (type 3), both control points at
    the vertex."""
    a, b = el["width"] / 2, el["height"] / 2
    verts = [(a, 0.0), (0.0, b), (-a, 0.0), (0.0, -b)]
    r = el.get("roundness")
    if not r:
        return verts + [verts[0]]
    if r.get("type") == 3:
        fixed = r.get("value", 32)
        x = min(el["width"], el["height"])
        rad = x * 0.25 if x <= fixed / 0.25 else fixed
        f = min(rad / math.hypot(a, b), 0.5)
    else:
        f = 0.25
    pts = []
    for i in range(4):
        V = verts[i]
        A = verts[i - 1]
        B = verts[(i + 1) % 4]
        p0 = (V[0] + (A[0] - V[0]) * f, V[1] + (A[1] - V[1]) * f)
        p3 = (V[0] + (B[0] - V[0]) * f, V[1] + (B[1] - V[1]) * f)
        for k in range(25):
            t = k / 24.0
            w0, wv, w3 = (1 - t) ** 3, 3 * t * (1 - t), t ** 3
            pts.append((w0 * p0[0] + wv * V[0] + w3 * p3[0],
                        w0 * p0[1] + wv * V[1] + w3 * p3[1]))
    pts.append(pts[0])
    return pts


def _outline_distance(el, px, py):
    """SIGNED Euclidean distance from a point to el's outline (negative
    inside; outside it is the same measure the app's binding uses);
    centre-relative math per kind."""
    a, b = el["width"] / 2, el["height"] / 2
    x, y = px - (el["x"] + a), py - (el["y"] + b)
    kind = el.get("type")
    if kind == "ellipse":
        inside = (x / a) ** 2 + (y / b) ** 2 <= 1
        best = float("inf")
        n = 256
        lo, hi = 0, 0
        for i in range(n):
            th = i * math.tau / n
            d = math.hypot(x - a * math.cos(th), y - b * math.sin(th))
            if d < best:
                best, lo, hi = d, (i - 1) * math.tau / n, (i + 1) * math.tau / n
        for _ in range(48):
            m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
            d1 = math.hypot(x - a * math.cos(m1), y - b * math.sin(m1))
            d2 = math.hypot(x - a * math.cos(m2), y - b * math.sin(m2))
            if d1 < d2:
                hi = m2
            else:
                lo = m1
        th = (lo + hi) / 2
        d = math.hypot(x - a * math.cos(th), y - b * math.sin(th))
        return -d if inside else d
    if kind == "diamond":
        pts = _diamond_outline(el)
        d = min(_seg_dist(x, y, pts[i][0], pts[i][1],
                          pts[i + 1][0], pts[i + 1][1])
                for i in range(len(pts) - 1))
        # Inside-ness against the actual (possibly rounded) convex
        # outline via winding: the sharp-diamond inequality would
        # mislabel the corner slivers outside the rounded curve.
        pos = neg = False
        for i in range(len(pts) - 1):
            cr = ((pts[i + 1][0] - pts[i][0]) * (y - pts[i][1]) -
                  (pts[i + 1][1] - pts[i][1]) * (x - pts[i][0]))
            if cr > 0:
                pos = True
            elif cr < 0:
                neg = True
        return -d if not (pos and neg) else d
    r = _corner_radius(el)
    qx, qy = abs(x) - (a - r), abs(y) - (b - r)
    return (math.hypot(max(qx, 0), max(qy, 0)) +
            min(max(qx, qy), 0.0) - r)


def _edge_point(el, toward_x, toward_y, gap):
    """Point ON the centre ray whose Euclidean distance to el's OUTLINE
    equals gap (the app stores gap as the endpoint's true outline
    distance and keeps focus-0 endpoints on the centre ray, so this is
    what survives a drag unchanged). Honours ellipse and diamond
    outlines — including their vertices — and rounded rectangle
    corners; rotated shapes are treated as unrotated."""
    a, b = el["width"] / 2, el["height"] / 2
    cx, cy = el["x"] + a, el["y"] + b
    dx, dy = toward_x - cx, toward_y - cy
    dist = (dx * dx + dy * dy) ** 0.5
    if dist == 0 or a == 0 or b == 0:
        return cx, cy
    kind = el.get("type")
    if kind == "ellipse":
        # The app updates zero-focus endpoints against an ellipse whose
        # radii are EACH expanded by gap (not a constant-distance offset
        # curve); emit exactly that point so it survives a drag.
        t = 1 / (((dx / (a + gap)) ** 2 + (dy / (b + gap)) ** 2) ** 0.5)
        return cx + dx * t, cy + dy * t
    if kind == "diamond":
        t0 = 1 / (abs(dx) / a + abs(dy) / b)
    else:
        tx = a / abs(dx) if dx else float("inf")
        ty = b / abs(dy) if dy else float("inf")
        t0 = min(tx, ty)
    # Bisect along the ray for signed outline distance == gap. The lower
    # bound is the CENTRE (distance negative), never the bounding-box
    # intercept: on a rounded rectangle's corner that intercept already
    # sits outside the rounded outline, and an outward-only search would
    # overshoot the gap. Signed distance is monotone along a centre ray
    # of a convex outline, so the bisection is exact. The growth step has
    # a 1px floor so gap=0 (valid: endpoint on the outline) terminates.
    step = 2.0 * max(gap, 1.0) / dist
    hi = t0 + step
    while _outline_distance(el, cx + dx * hi, cy + dy * hi) < gap:
        hi += step
    lo = 0.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if _outline_distance(el, cx + dx * mid, cy + dy * mid) < gap:
            lo = mid
        else:
            hi = mid
    t = (lo + hi) / 2
    return cx + dx * t, cy + dy * t


def arrow(elements, x=None, y=None, points=None, start=None, end=None,
          label=None, size=16, head="arrow", stroke="#1e1e1e",
          stroke_style="solid", gap=4):
    """Free arrow (x, y, points) or bound arrow (start/end shape elements).

    Bound arrows register two-way (startBinding/endBinding + the shapes'
    boundElements), so the app keeps them attached when a human drags a
    shape. Straight arrows only (focus/gap; never fixedPoint). Start and
    end must be different shapes. head: "arrow" (open), "triangle" (filled,
    HEAD_ANGLE wide), another type of references/schema.md, or None.
    """
    _register(elements)
    if gap <= 0:
        raise ValueError("gap must be > 0 (the app reserves gap 0 for "
                         "focus-point bindings, which relocate the "
                         "endpoint to the focus on the first update)")
    if (start is None) != (end is None) and (x is None or y is None):
        raise ValueError("a one-sided bound arrow needs x= and y= for "
                         "its free endpoint")
    if start is not None and end is not None and (
            start is end or start["id"] == end["id"]):
        raise ValueError("arrow start and end must be different shapes")
    for shape in (start, end):
        if shape is None:
            continue
        if not any(e is shape for e in elements):
            raise ValueError(
                "arrow start/end must be the very objects present in the "
                "target elements list (copies or foreign elements dangle)")
        if shape.get("isDeleted"):
            raise ValueError("arrow cannot bind a deleted element")
        if shape.get("type") not in BINDABLE:
            raise ValueError("arrow cannot bind element type %r (the app "
                             "binds only shapes, text, images, embeds, and "
                             "frames)" % shape.get("type"))
        if shape.get("type") == "text" and shape.get("containerId"):
            raise ValueError("arrow cannot bind a container-bound label "
                             "(only standalone text is bindable)")
    if start is not None or end is not None:
        c2 = (end["x"] + end["width"] / 2, end["y"] + end["height"] / 2) \
            if end else (x, y)
        c1 = (start["x"] + start["width"] / 2,
              start["y"] + start["height"] / 2) if start else (x, y)
        if (abs(c1[0] - c2[0]) < 1e-9 and abs(c1[1] - c2[1]) < 1e-9):
            raise ValueError("start and end share the same centre; a "
                             "centre-ray arrow cannot be routed")
        p1 = _edge_point(start, *c2, gap) if start else (x, y)
        p2 = _edge_point(end, *c1, gap) if end else (x, y)
        x, y = p1
        points = [[0, 0], [p2[0] - p1[0], p2[1] - p1[1]]]
    x, y, points = _norm_points(x, y, points)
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
    if HEAD_ANGLE:
        a["customData"] = {"headAngle": HEAD_ANGLE}
    for shape in (start, end):
        if shape is not None:
            if shape.get("boundElements") is None:
                # A nulled list must be RECONSTRUCTED from the document,
                # not replaced with []: otherwise every pre-existing
                # label and arrow binding stays dangling one-way.
                shape["boundElements"] = _rebuild_bound(elements, shape)
            shape["boundElements"].append({"id": a["id"], "type": "arrow"})
            _touch(shape)
    elements.append(a)
    if label:
        tw, th = _text_bounds(label, size)
        t = _base("text", a["x"], a["y"] - th - 2, tw, th,
                  roundness=None, text=label, originalText=label,
                  fontSize=size, fontFamily=FONT_FAMILY, textAlign="center",
                  verticalAlign="middle", lineHeight=_line_height(),
                  containerId=a["id"], autoResize=True)
        a["boundElements"].append({"id": t["id"], "type": "text"})
        elements.append(t)
    return a


def text(elements, x, y, s, size=20, colour="#1e1e1e", align="left"):
    """Standalone text (multiline via \\n). x is the LEFT edge; to centre
    at cx, pass x = cx - text_width(s, size) / 2 (exact for Helvetica, an
    estimate for the other fonts)."""
    if s == "":
        raise ValueError("text cannot be empty (the app deletes empty "
                         "text elements on load)")
    _register(elements)
    tw, th = _text_bounds(s, size)
    t = _base("text", x, y, tw, th,
              roundness=None, strokeColor=colour,
              text=s, originalText=s, fontSize=size, fontFamily=FONT_FAMILY,
              textAlign=align, verticalAlign="top", lineHeight=_line_height(),
              containerId=None, autoResize=True)
    elements.append(t)
    return t


def load(path):
    """Open an existing .excalidraw file for round-trip editing. Returns
    the whole document dict; every element and group id in it is
    registered so helper-made additions never collide. Edit
    doc["elements"] in place or append with the helpers, then write back
    with save(path, doc=doc) -- the document's source, files, appState,
    and any unrecognized top-level fields are preserved."""
    with open(path) as fh:
        doc = json.load(fh)
    # A load is a trust boundary: files never carry provenance markers,
    # so everything loaded is externally authored and gets full
    # app-style metadata bumps on mutation.
    _register(doc.get("elements", []))
    # Repair nulled boundElements NOW, for every element: the app's own
    # restore normalizes null to [] without reconstructing arrow reverse
    # refs, so a null that survives to the app permanently detaches its
    # arrows. Reconstructing at the trust boundary keeps every
    # continuation two-way even when no helper touches the shape.
    for el in doc.get("elements", []):
        if el.get("boundElements") is None:
            el["boundElements"] = _rebuild_bound(doc["elements"], el)
    return doc


def save(path, elements=None, background="#ffffff", source=None,
         files=None, appState=None, doc=None):
    """Write the .excalidraw envelope.

    Round trip: save(path, doc=doc) with a load()ed document preserves
    its source, elements, files, appState, and any unrecognized
    top-level fields; explicit arguments win over the document's values.
    Without doc=, builds a fresh envelope. An appState carrying its own
    viewBackgroundColor wins over background."""
    out = dict(doc) if doc is not None else {}
    out.setdefault("type", "excalidraw")
    out.setdefault("version", 2)
    if source is not None:
        out["source"] = source
    out.setdefault("source", "excalidraw-skill")
    if elements is not None:
        out["elements"] = elements
    out.setdefault("elements", [])
    state_src = appState if appState is not None else out.get("appState")
    state = dict(state_src) if state_src else {}
    state.setdefault("viewBackgroundColor", background)
    out["appState"] = state
    if files is not None:
        out["files"] = files
    out.setdefault("files", {})
    # Provenance markers are process-memory state, never file content.
    serial = {**out, "elements": [
        {k: v for k, v in el.items() if k not in (_FRESH, _OWN)}
        if (_FRESH in el or _OWN in el) else el
        for el in out["elements"]]}
    # Serialize fully BEFORE touching the file (a mid-dump failure must
    # not truncate a human-edited source), reject non-finite numbers
    # (bare NaN is invalid JSON), and swap in atomically via a per-call
    # temp file so concurrent saves cannot interleave.
    text = json.dumps(serial, indent=1, allow_nan=False)
    abspath = os.path.abspath(path)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(abspath) + ".",
                               suffix=".tmp", dir=os.path.dirname(abspath))
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        try:
            # mkstemp creates 0600; carry over the target's mode (or the
            # umask default for a new file) so save() never tightens it.
            os.chmod(tmp, os.stat(abspath).st_mode & 0o7777)
        except FileNotFoundError:
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(tmp, 0o666 & ~umask)
        os.replace(tmp, abspath)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    # The written elements are persisted now: later mutations must bump
    # their reconciliation metadata like any saved element's.
    for el in out["elements"]:
        if el.pop(_FRESH, None):
            el[_OWN] = True
    return path
