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

IN=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
BASE=${IN%.excalidraw}
SKILL_DIR=$(cd "$(dirname "$0")/.." && pwd)
CACHE="$SKILL_DIR/.node-cache"
UTILS_VERSION=${UTILS_VERSION:-0.1.3-test32}
JSDOM_VERSION=${JSDOM_VERSION:-30.0.1}

STAMP="$CACHE/.versions"
WANT="utils=$UTILS_VERSION jsdom=$JSDOM_VERSION"
if [ ! -d "$CACHE/node_modules/@excalidraw/utils" ] \
   || [ ! -d "$CACHE/node_modules/jsdom" ] \
   || [ "$(cat "$STAMP" 2>/dev/null || true)" != "$WANT" ]; then
  mkdir -p "$CACHE"
  npm install --silent --prefix "$CACHE" \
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
class FontFace {
  constructor(family) { this.family = family; this.status = "unloaded"; }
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

const fs = require("fs");
const { exportToSvg } = require("@excalidraw/utils");
const drawing = JSON.parse(fs.readFileSync(process.argv[2]));

// App-only element kinds crash or no-op in the headless exporter, so they
// are transformed for rendering only (the file is untouched):
//   frame/magicframe -> dashed rectangle + name label (true frame behavior
//     -- clipping, drag-together -- exists only in the app)
//   embeddable/iframe -> gray placeholder rectangle + the link's text
// Members keep absolute coordinates (nothing moves); frameIds detach.
// Links are stripped everywhere: exportToSvg wraps linked elements in
// <a>, which macOS CoreSVG silently drops during PDF conversion.
const ids = new Set(drawing.elements.map((e) => e.id));
const uniqueId = (base) => {
  let id = base;
  while (ids.has(id)) id += "_";
  ids.add(id);
  return id;
};
const textStub = (id, x, y, str, fontSize, color) => ({
  type: "text", id: uniqueId(id), x, y,
  width: Math.max(40, str.length * fontSize * 0.65),
  height: Math.round(fontSize * 1.25),
  text: str, originalText: str, fontSize, fontFamily: 2,
  strokeColor: color, textAlign: "left", verticalAlign: "top",
  lineHeight: 1.25, containerId: null, autoResize: true,
  angle: 0, backgroundColor: "transparent", fillStyle: "solid",
  strokeWidth: 1, strokeStyle: "solid", roughness: 0, opacity: 100,
  groupIds: [], frameId: null, roundness: null, seed: 1, version: 1,
  versionNonce: 1, isDeleted: false, boundElements: [],
  updated: 1724500000000, link: null, locked: false,
});
const elements = [];
for (const el of drawing.elements) {
  if (el.isDeleted) continue;
  if (el.type === "frame" || el.type === "magicframe") {
    elements.push({ ...el, type: "rectangle", strokeStyle: "dashed",
                    strokeColor: "#868e96", backgroundColor: "transparent",
                    roundness: null, boundElements: [], frameId: null,
                    link: null });
    if (el.name) {
      elements.push(textStub(el.id + "_name", el.x + 8, el.y - 24,
                             el.name, 16, "#868e96"));
    }
  } else if (el.type === "embeddable" || el.type === "iframe") {
    elements.push({ ...el, type: "rectangle", strokeStyle: "solid",
                    strokeColor: "#868e96", backgroundColor: "#f1f3f5",
                    fillStyle: "solid", roundness: null, boundElements: [],
                    frameId: null, link: null });
    const link = el.link || "(embed)";
    const shown = link.length > 48 ? link.slice(0, 45) + "..." : link;
    elements.push(textStub(el.id + "_link", el.x + 8, el.y + 8,
                           shown, 14, "#495057"));
  } else {
    elements.push(el.frameId || el.link
      ? { ...el, frameId: null, link: null } : el);
  }
}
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
  .then((svg) => fs.writeFileSync(process.argv[3], svg.outerHTML))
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
    echo "note: swift not found; skipping PDF (SVG was written)" >&2
  fi
fi
