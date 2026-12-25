#!/usr/bin/env bash
# Render a .excalidraw file so the agent can SEE it:
#   scripts/render.sh diagram.excalidraw
# writes diagram.svg beside the input, and on macOS also diagram.pdf
# (the Read tool renders PDFs visually; SVG is for browsers/humans).
#
# Uses @excalidraw/utils under jsdom, cached persistently in this skill's
# directory after the first run (network needed once). No Playwright, no
# browser install.
set -eu

IN=$(cd "$(dirname -- "$1")" && pwd)/$(basename -- "$1")
BASE=${IN%.excalidraw}
SKILL_DIR=$(cd "$(dirname "$0")/.." && pwd)
CACHE="$SKILL_DIR/.node-cache"
UTILS_VERSION=${UTILS_VERSION:-0.1.3-test32}
JSDOM_VERSION=${JSDOM_VERSION:-30.0.1}

# Remove previous outputs first: ANY failure below (including dependency
# installation) must not leave a stale preview behind for the agent to
# mistake for the current state.
rm -f "$BASE.svg" "$BASE.pdf"

STAMP="$CACHE/.versions"
WANT="utils=$UTILS_VERSION jsdom=$JSDOM_VERSION"
if [ ! -d "$CACHE/node_modules/@excalidraw/utils" ] \
   || [ ! -d "$CACHE/node_modules/jsdom" ] \
   || [ "$(cat "$STAMP" 2>/dev/null || true)" != "$WANT" ]; then
  mkdir -p "$CACHE"
  npm install --loglevel=error --no-fund --no-audit --prefix "$CACHE" \
    "@excalidraw/utils@$UTILS_VERSION" "jsdom@$JSDOM_VERSION"
  printf '%s' "$WANT" > "$STAMP"
fi

NODE_PATH="$CACHE/node_modules" node - "$IN" "$BASE.svg" <<'NODE'
const { JSDOM } = require("jsdom");
const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
  pretendToBeVisual: true,
});
global.window = dom.window;
global.document = dom.window.document;
global.navigator = dom.window.navigator;
global.SVGElement = dom.window.SVGElement;
global.Image = dom.window.Image;
global.HTMLElement = dom.window.HTMLElement;
global.devicePixelRatio = 1;
// jsdom has no Path2D; the exporter constructs one for freedraw strokes
// (the SVG output itself is built from path strings, so no-ops suffice).
class Path2D {
  constructor(d) { this.d = d; }
  addPath() {} moveTo() {} lineTo() {} bezierCurveTo() {}
  quadraticCurveTo() {} closePath() {} rect() {} arc() {} ellipse() {}
}
global.Path2D = Path2D;
dom.window.Path2D = Path2D;
// Keep the source and descriptors: the exporter reads them (unicodeRange
// especially) to embed the app's fonts into the SVG as subsetted woff2.
class FontFace {
  constructor(family, source, descriptors) {
    Object.assign(this, descriptors || {});
    this.family = family;
    this.source = source;
    this.status = "unloaded";
    if (!this.unicodeRange) this.unicodeRange = "U+0-10FFFF";
  }
  load() { this.status = "loaded"; return Promise.resolve(this); }
}
global.FontFace = FontFace;
dom.window.FontFace = FontFace;
const fontSet = {
  add: () => {}, delete: () => {}, load: () => Promise.resolve([]),
  check: () => true, ready: Promise.resolve(), addEventListener: () => {},
  removeEventListener: () => {},
};
Object.defineProperty(global.document, "fonts", { value: fontSet });
// jsdom has no canvas 2D context; the exporter needs one only to
// measure frame-name text, so a stub with rough metrics suffices and
// unlocks NATIVE frame rendering (real clipping and names).
const charEm = (ch) => {
  if ("il|.,:;'j!If()[]t".includes(ch)) return 0.30;
  if ("mMW@".includes(ch)) return 0.92;
  if ("ABCDEFGHKNOPQRSUVXYZw".includes(ch)) return 0.70;
  if (ch === " ") return 0.28;
  return 0.55;
};
const ctxStub = {
  font: "10px sans-serif", canvas: null,
  // Per-glyph width estimates against the parsed font size: the
  // exporter truncates frame names with a measureText loop, and a flat
  // per-char metric would truncate and clip very differently from the
  // app's real font metrics.
  measureText: (t) => {
    const m = /([0-9.]+)px/.exec(ctxStub.font || "");
    const size = m ? parseFloat(m[1]) : 10;
    let w = 0;
    for (const ch of String(t)) w += charEm(ch);
    return { width: w * size, actualBoundingBoxAscent: size * 0.8,
             actualBoundingBoxDescent: size * 0.2 };
  },
  save() {}, restore() {}, scale() {}, translate() {}, rotate() {},
  beginPath() {}, closePath() {}, moveTo() {}, lineTo() {}, stroke() {},
  fill() {}, rect() {}, arc() {}, clip() {}, setTransform() {},
  fillText() {}, strokeText() {}, clearRect() {}, fillRect() {},
};
dom.window.HTMLCanvasElement.prototype.getContext = () => ctxStub;

const fs = require("fs");
const { exportToSvg } = require("@excalidraw/utils");
const drawing = JSON.parse(fs.readFileSync(process.argv[2]));
if (drawing.type !== "excalidraw") {
  console.error("error: not an Excalidraw document (top-level type is " +
    JSON.stringify(drawing.type) + "; the app rejects such files)");
  process.exit(1);
}
if (drawing.appState != null && typeof drawing.appState !== "object") {
  console.error("error: appState must not be a primitive when present " +
    "(the app rejects such files)");
  process.exit(1);
}

const SUPPORTED = new Set(["rectangle", "ellipse", "diamond", "text",
  "arrow", "line", "draw", "freedraw", "image", "frame", "magicframe",
  "embeddable", "iframe"]);
const live = (drawing.elements || []).filter((el) => !el.isDeleted);
const unsupported = live.filter((el) => !SUPPORTED.has(el.type));
if (unsupported.length) {
  console.error("warning: skipping unsupported element type(s): " +
    [...new Set(unsupported.map((el) => el.type))].join(", "));
}
const MAGIC = {
  "image/png": { off: 0,
    bytes: [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a] },
  "image/jpeg": { off: 0, bytes: [0xff, 0xd8, 0xff] },
  "image/gif": { off: 0, bytes: [0x47, 0x49, 0x46, 0x38] },
  "image/webp": { off: 0, bytes: [0x52, 0x49, 0x46, 0x46] },
  "image/avif": { off: 4, bytes: [0x66, 0x74, 0x79, 0x70] },
  "image/jfif": { off: 0, bytes: [0xff, 0xd8, 0xff] },
  "image/bmp": { off: 0, bytes: [0x42, 0x4d] },
  "image/x-icon": { off: 0, bytes: [0x00, 0x00, 0x01, 0x00] },
};
const fileProblem = (f) => {
  const m = /^data:([^;,]+);base64,([A-Za-z0-9+/=\s]*)$/.exec(f.dataURL || "");
  if (!m) return "dataURL is not a base64 data URL";
  const buf = Buffer.from(m[2], "base64");
  const magic = MAGIC[m[1]];
  if (!magic) return null;
  if (buf.length < 16 ||
      !magic.bytes.every((b, i) => buf[magic.off + i] === b)) {
    return "payload does not decode as " + m[1];
  }
  if (m[1] === "image/png") {
    // Walk the chunk chain: IHDR(13) first, IEND last, lengths must
    // consume the buffer exactly, and every chunk CRC must verify
    // (CRC covers type+data, so payload corruption cannot hide).
    const crc32 = (bytes) => {
      let crc = 0xffffffff;
      for (let i = 0; i < bytes.length; i++) {
        let c = (crc ^ bytes[i]) & 0xff;
        for (let k = 0; k < 8; k++) {
          c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
        }
        crc = (crc >>> 8) ^ c;
      }
      return (crc ^ 0xffffffff) >>> 0;
    };
    let pos = 8, first = null, last = null, crcOk = true;
    while (pos + 12 <= buf.length) {
      const len = buf.readUInt32BE(pos);
      if (pos + 12 + len > buf.length) { pos = -1; break; }
      const type = buf.toString("latin1", pos + 4, pos + 8);
      if (first === null) first = { type, len };
      last = type;
      if (crc32(buf.subarray(pos + 4, pos + 8 + len)) !==
          buf.readUInt32BE(pos + 8 + len)) {
        crcOk = false;
      }
      pos += 12 + len;
    }
    if (!(pos === buf.length && first && first.type === "IHDR" &&
          first.len === 13 && last === "IEND")) {
      return "PNG structure is invalid or truncated";
    }
    if (!crcOk) return "PNG chunk CRC mismatch (corrupt payload)";
  }
  if ((m[1] === "image/jpeg" || m[1] === "image/jfif") &&
      !(buf[buf.length - 2] === 0xff && buf[buf.length - 1] === 0xd9)) {
    return "JPEG payload is truncated";
  }
  if (m[1] === "image/avif") {
    const brand = buf.toString("latin1", 8, 12);
    if (!["avif", "avis"].includes(brand)) {
      return "AVIF brand is invalid";
    }
    const boxSize = buf.readUInt32BE(0);
    if (boxSize < 16 || boxSize > buf.length) {
      return "AVIF payload is truncated";
    }
  }
  if (m[1] === "image/gif" && buf[buf.length - 1] !== 0x3b) {
    return "GIF is truncated (missing trailer)";
  }
  if (m[1] === "image/webp") {
    if (buf.toString("latin1", 8, 12) !== "WEBP") {
      return "RIFF container is not WEBP";
    }
    if (buf.length < 20 || buf.readUInt32LE(4) !== buf.length - 8 ||
        !["VP8 ", "VP8L", "VP8X"].includes(buf.toString("latin1", 12, 16))) {
      return "WEBP payload is invalid or truncated";
    }
  }
  return null;
};
// Only files a live image actually references can affect the preview.
// The app's image cache rejects exactly one stored mimeType —
// application/octet-stream — and renders anything else by its dataURL;
// payload integrity is judged by the dataURL's real MIME.
const referenced = new Set(live
  .filter((el) => el.type === "image" && el.fileId)
  .map((el) => el.fileId));
const rejectedFiles = new Set();
for (const id of Object.keys(drawing.files || {})) {
  if (!referenced.has(id)) continue;
  const f = drawing.files[id];
  if (f.mimeType === "application/octet-stream") {
    console.error("warning: file " + id + " has mimeType " + f.mimeType +
      ", which the app's image cache rejects; its image(s) are excluded " +
      "from the preview");
    rejectedFiles.add(id);
    continue;
  }
  const du = /^data:([^;,]+)/.exec(f.dataURL || "");
  const actual = du ? du[1] : null;
  if (actual === "image/svg+xml" ||
      (!actual && f.mimeType === "image/svg+xml")) {
    console.error("warning: SVG-format image file " + id +
      " can misrender in the PDF leg; prefer PNG image files");
    continue;
  }
  if (actual && f.mimeType && actual !== f.mimeType) {
    console.error("warning: file " + id + " records mimeType " +
      f.mimeType + " but its dataURL is " + actual +
      "; rendering follows the dataURL");
  }
  const problem = fileProblem(f);
  if (problem) {
    console.error("warning: file " + id + ": " + problem +
      "; the image may fail to render (a red X in the PDF)");
  }
}

// Elements the exporter cannot draw (or the app would refuse) are
// excluded entirely, not just warned about: leaving them in would still
// stretch the export bounds to their position, shrinking the real
// content into unreadability.
const undrawable = new Set();
for (const el of live) {
  if (el.type === "image" && !el.fileId) {
    console.error("warning: image " + el.id + " is pending (no fileId) " +
      "and is excluded from the preview");
    undrawable.add(el.id);
  } else if (el.type === "image" && el.fileId &&
      !(drawing.files && drawing.files[el.fileId])) {
    console.error("warning: image " + el.id + " references missing file " +
      el.fileId + " and is excluded from the preview");
    undrawable.add(el.id);
  } else if (el.type === "image" && rejectedFiles.has(el.fileId)) {
    undrawable.add(el.id);
  }
  if (el.type === "text" && typeof el.text !== "string") {
    console.error("warning: text element " + el.id + " has a non-string " +
      "text payload (the loader deletes such elements); excluded from " +
      "the preview");
    undrawable.add(el.id);
  } else if (el.type === "text" && el.text === "") {
    console.error("warning: text element " + el.id + " is empty (the " +
      "loader deletes empty text); excluded from the preview");
    undrawable.add(el.id);
  }
}

// Frames and magicframes render NATIVELY (the canvas stub above unlocks
// the exporter's own frame pass: real clipping, names, frame opacity).
// Only iframe-like embeds are still substituted for rendering (the file
// is untouched): embeddable/iframe -> gray placeholder rectangle + the
// link's text, drawn last to match the app's on-top pass. Synthetic
// labels are truncated to their container's width so they cannot
// meaningfully inflate the export bounds (the 8px label inset can
// overhang a degenerate few-pixel container by a few pixels).
// Links are stripped everywhere: exportToSvg wraps linked elements in
// <a>, which macOS CoreSVG silently drops during PDF conversion.
const ids = new Set(drawing.elements.map((el) => el.id));
const uniqueId = (base) => {
  let id = base;
  while (ids.has(id)) id += "_";
  ids.add(id);
  return id;
};
const fit = (str, maxWidth, fontSize) => {
  const maxChars = Math.max(1, Math.floor(maxWidth / (fontSize * 0.65)));
  return str.length > maxChars
    ? str.slice(0, Math.max(0, maxChars - 1)) + "…" : str;
};
// Synthetic labels inherit their container's rotation: the label's
// unrotated anchor is rotated about the container's centre and the text
// carries the same angle, matching how the app rotates embedded content.
const textStub = (id, x, y, str, fontSize, color, angle, rcx, rcy) => {
  const w = Math.max(8, str.length * fontSize * 0.65);
  const h = Math.round(fontSize * 1.25);
  if (angle && rcx != null) {
    const cx = x + w / 2, cy = y + h / 2;
    const cos = Math.cos(angle), sin = Math.sin(angle);
    x = rcx + (cx - rcx) * cos - (cy - rcy) * sin - w / 2;
    y = rcy + (cx - rcx) * sin + (cy - rcy) * cos - h / 2;
  }
  return {
    type: "text", id: uniqueId(id), x, y, width: w, height: h,
    text: str, originalText: str, fontSize, fontFamily: 2,
    strokeColor: color, textAlign: "left", verticalAlign: "top",
    lineHeight: 1.25, containerId: null, autoResize: true,
    angle: angle || 0, backgroundColor: "transparent", fillStyle: "solid",
    strokeWidth: 1, strokeStyle: "solid", roughness: 0, opacity: 100,
    groupIds: [], frameId: null, roundness: null, seed: 1, version: 1,
    versionNonce: 1, isDeleted: false, boundElements: [],
    updated: 1724500000000, link: null, locked: false,
  };
};
const byId = new Map(live.map((el) => [el.id, el]));
// The app's load path normalizes a null boundElements to [] BEFORE its
// repair pass (restore.ts 212-214, then repairBoundElement), so a
// container whose boundElements was nulled still shows its label in the
// app. The utils export path skips the repair pass and would silently
// drop the label; perform the same repair here, render-only.
for (const el of live) {
  if (el.type === "text" && el.containerId) {
    const c = byId.get(el.containerId);
    if (c && !(c.boundElements || []).some((be) => be.id === el.id)) {
      c.boundElements = [...(c.boundElements || []),
                         { id: el.id, type: "text" }];
    }
  }
  // ...and the inverse: a container listing a text whose containerId is
  // missing (the app fills it on import and renders the label bound).
  for (const be of el.boundElements || []) {
    if (be.type === "text") {
      const t = byId.get(be.id);
      if (t && t.type === "text" && !t.containerId) {
        t.containerId = el.id;
      }
    }
  }
}
const elements = [];
const topLayer = [];  // the app renders iframe-likes in a final on-top pass
for (const el of live) {
  if (!SUPPORTED.has(el.type) || undrawable.has(el.id)) continue;
  if (el.type === "embeddable" || el.type === "iframe") {
    topLayer.push({ ...el, type: "rectangle", strokeStyle: "solid",
                    strokeColor: "#868e96", backgroundColor: "#f1f3f5",
                    fillStyle: "solid", roundness: null, boundElements: [],
                    link: null });
    const link = el.link || "(embed)";
    const stub = textStub(el.id + "_link", el.x + 8, el.y + 8,
                          fit(link, Math.max(el.width - 16, 8), 14),
                          14, "#495057", el.angle || 0,
                          el.x + el.width / 2, el.y + el.height / 2);
    stub.frameId = el.frameId;
    topLayer.push(stub);
  } else {
    let out = el;
    if (el.type === "text" && el.containerId) {
      // The app's load-time repair copies a rotated container's angle
      // onto its bound label; the headless export path skips that
      // repair, so do it here.
      const c = byId.get(el.containerId);
      if (c && c.type !== "arrow" && (c.angle || 0) !== (el.angle || 0)) {
        out = { ...out, angle: c.angle || 0 };
      }
    }
    if (out.link) {
      out = { ...out, link: null };
    }
    elements.push(out);
  }
}
elements.push(...topLayer);
if (!elements.length) {
  console.error("error: no renderable elements in the file");
  process.exit(1);
}
// A "triangle" arrowhead has a fixed opening of 50 degrees, an outline
// that rounds the tip, and a shaft that runs to the tip. An arrow with
// customData.headAngle (degrees) and roughness 0 gets a head of the same
// length with about that opening, no outline, and a shaft that ends inside the
// base of the head, so the tip is a point.
const NUM = "(-?[\\d.]+(?:e-?\\d+)?)";
const TRIANGLE = new RegExp("^M" + [0, 1, 2, 3]
  .map(() => NUM + " " + NUM).join(" L") + "$");
const narrowHeads = (svg) => {
  const angleOf = (el) => el.type === "arrow" && !el.roughness &&
    [el.startArrowhead, el.endArrowhead].includes("triangle") &&
    el.customData ? Number(el.customData.headAngle) : 0;
  const linear = elements.filter((el) => ["arrow", "line", "draw"]
    .includes(el.type));
  if (!linear.some((el) => angleOf(el) > 0)) return;
  // The exporter draws each linear element as one group, in this order.
  const groups = [...svg.querySelectorAll('g[stroke-linecap="round"]')]
    .filter((g) => !g.hasAttribute("transform"));
  if (groups.length !== linear.length) {
    console.error("warning: arrows and drawn groups do not match; " +
      "headAngle is ignored");
    return;
  }
  linear.forEach((el, i) => {
    const angle = angleOf(el);
    if (!(angle > 0 && angle < 180)) return;
    const [body, ...heads] = groups[i].children;
    const shaft = body.querySelector("path");
    for (const head of heads) {
      const [fill, outline] = head.querySelectorAll("path");
      const m = TRIANGLE.exec((fill && fill.getAttribute("d")) || "");
      if (!m || !outline || fill.getAttribute("stroke") !== "none" ||
          fill.getAttribute("fill") !== outline.getAttribute("stroke")) {
        continue;
      }
      const [tx, ty, ax, ay, bx, by] = m.slice(1, 7).map(Number);
      const mx = (ax + bx) / 2, my = (ay + by) / 2;
      const now = Math.hypot(ax - bx, ay - by) / 2;
      // On a thick line or a short segment, still 3 times the line's width.
      const k = Math.max(
        Math.hypot(mx - tx, my - ty) * Math.tan(angle * Math.PI / 360),
        Math.min(now, 1.5 * el.strokeWidth)) / now;
      const at = (x, y) => x.toFixed(3) + " " + y.toFixed(3);
      fill.setAttribute("d", "M" + at(tx, ty) +
        " L" + at(mx + (ax - mx) * k, my + (ay - my) * k) +
        " L" + at(mx + (bx - mx) * k, my + (by - my) * k) + " Z");
      outline.remove();
      const join = (all, lead, x, y) =>
        Math.hypot(x - tx, y - ty) > 0.02 ? all
          : lead + at(tx + (mx - tx) * 0.9, ty + (my - ty) * 0.9);
      const pair = NUM + " " + NUM;
      // The start of each stroke of the shaft, and its last point.
      shaft.setAttribute("d", shaft.getAttribute("d")
        .replace(new RegExp("(M)" + pair, "g"), join)
        .replace(new RegExp("(, ?|L)" + pair + "(?= ?M|$)", "g"), join));
    }
  });
};
// The exporter catches per-element drawing exceptions internally and
// logs them via console.error while continuing, which would publish a
// silently incomplete preview; collect those logs and fail instead.
const renderErrors = [];
const realConsoleError = console.error;
console.error = (...args) => {
  renderErrors.push(args.map(String).join(" "));
  realConsoleError(...args);
};
exportToSvg({
  elements: elements,
  appState: {
    exportBackground: true,
    viewBackgroundColor:
      (drawing.appState && drawing.appState.viewBackgroundColor) || "#ffffff",
    exportPadding: 10,
  },
  files: drawing.files || {},
})
  .then((svg) => {
    console.error = realConsoleError;
    if (renderErrors.length) {
      console.error("error: the renderer reported " + renderErrors.length +
        " error(s) while drawing; the preview would be missing content");
      process.exit(1);
    }
    // Every drawn element exports inside a <g>; an output with none means
    // the exporter's own restoration dropped everything we passed (the
    // declared viewBox still reflects pre-restore geometry, so dimensions
    // cannot detect this).
    if (!svg.querySelector("g, image, use")) {
      console.error("error: scene rendered empty; all elements were " +
        "dropped during the exporter's restoration");
      process.exit(1);
    }
    // A labelled arrow is drawn through a <mask> that leaves room for the
    // label. The exporter omits maskUnits, so the mask covers the arrow's
    // bounding box, which is empty for an exactly horizontal or vertical
    // arrow without roughness: SVG then draws no shaft at all. Give each
    // mask the extent of its own white rectangle, in user space.
    for (const mask of svg.querySelectorAll("mask")) {
      const area = mask.querySelector("rect");
      if (!area) continue;
      mask.setAttribute("maskUnits", "userSpaceOnUse");
      for (const k of ["x", "y", "width", "height"]) {
        mask.setAttribute(k, area.getAttribute(k));
      }
    }
    narrowHeads(svg);
    const out = svg.outerHTML;
    // Non-finite geometry in any attribute means some element's math
    // failed (e.g. a crop without natural dimensions) — the preview
    // would be silently unusable.
    if (/="[^"]*\b(?:NaN|-?Infinity)\b[^"]*"/.test(out)) {
      console.error("error: the rendered SVG contains non-finite " +
        "geometry (NaN/Infinity attributes); refusing to publish it");
      process.exit(1);
    }
    fs.writeFileSync(process.argv[3], out);
  })
  .catch((error) => {
    console.error("export failed:", error && error.message);
    process.exit(1);
  });
NODE
echo "wrote $BASE.svg"

if [ "$(uname)" = "Darwin" ]; then
  if command -v swift >/dev/null; then
    swift "$SKILL_DIR/scripts/svg_to_pdf.swift" "$BASE.svg" "$BASE.pdf"
    echo "wrote $BASE.pdf"
  else
    echo "error: swift not found on macOS; the PDF this platform promises" \
         "cannot be written (SVG was written)" >&2
    exit 1
  fi
fi
