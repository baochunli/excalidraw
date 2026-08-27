# Excalidraw, for humans and agents together

A [Claude Code](https://claude.com/claude-code) skill for drawing
[Excalidraw](https://excalidraw.com) diagrams that both an agent and a
human can work on — the agent through code and JSON, the human through
the excalidraw.com canvas — without either destroying the other's work.

The skill lives in [`excalidraw/`](excalidraw/): drop that directory into
`~/.claude/skills/` (or symlink it) and Claude Code picks it up. It
generates standard `.excalidraw` files, renders them headlessly to
SVG/PDF so the agent can *see* its own output, and emits the full app
boilerplate — including two-way arrow bindings — so files edit cleanly
when dragged onto excalidraw.com.

## The workflow: pick one owner per diagram

The failure mode in human+agent drawing isn't bad JSON — it's one party
silently destroying the other's work. So the first decision, made
explicitly per diagram, is who owns it.

### Mode A — generator-owned

Best for figures that live in a repository and get revised: paper
figures, architecture diagrams in docs.

1. You describe the figure; the agent writes a small Python generator
   using the skill's library and produces the `.excalidraw`.
2. The agent renders and inspects its own output (`render.sh` → PDF),
   fixing overlaps and spacing before you ever see it.
3. You review the render. Feedback can be words ("more margin on the
   right, tighter strokes") — or you can drag the file onto
   excalidraw.com, nudge things, and describe or screenshot what you
   changed.
4. The agent applies your feedback **by editing the generator, not the
   JSON**, and regenerates. Your intent gets promoted into code, so it
   survives every future regeneration — the diagram becomes versionable,
   diffable, and reproducible.

Here the human's role is *director*.

### Mode B — file-owned (the round trip)

Best for collaborative sketches, whiteboard-style working documents,
figures where you want to *draw*, not describe.

1. The agent creates the first version — the library still helps, and
   crucially it emits bound arrows and full app boilerplate, so the file
   is genuinely editable, not just viewable.
2. You drag the file onto excalidraw.com (no account needed), edit
   freely — drag boxes (arrows follow, because of the bindings), reword
   labels, add frames, redraw arrows — and save it back over the same
   path.
3. The agent continues by **reading and editing that JSON in place**:
   adding the elements you asked for, aligning what you roughed in,
   preserving your ids and fields. The one iron rule: it never
   regenerates, because regeneration is destruction of your edits.
4. Before handing back, the agent renders again to see the merged state,
   and the cycle repeats.

Here the human's role is *co-author*, and the agent becomes the tidier:
aligning, restyling, batch-renaming, extending patterns you started.

Mode B can graduate into Mode A: once a sketch stabilizes into something
worth keeping, the agent transcribes the final JSON into a generator and
freezes the design as code — the one legitimate way a file-owned figure
gets regenerated.

### The rhythm that makes both modes work

The same three-beat cycle: *someone edits → the agent renders → both
parties are looking at the same picture.* The render step keeps the
collaboration honest; without it, the agent is editing coordinates blind
while you're reacting to pixels. With it, feedback gets concrete fast —
you point at a thing you can both see.

## What's inside

```
excalidraw/
├── SKILL.md                    # the skill: workflows, format essentials, sizing
├── scripts/
│   ├── excalidraw_lib.py       # element helpers: shapes, bound arrows, frames,
│   │                           #   groups, load/save round-trip support
│   ├── render.sh               # headless .excalidraw → SVG (+ PDF on macOS)
│   └── svg_to_pdf.swift        # Quartz SVG/PDF converter (macOS)
└── references/
    ├── schema.md               # full file-format reference
    ├── examples.md             # generator + raw-JSON examples
    ├── colors.md               # palette
    └── dark-mode.md            # dark-theme palettes
```

Rendering needs `node`/`npm` (dependencies are cached inside the skill
directory after the first run — no browser, no Playwright). PDF output
additionally needs macOS with Swift; elsewhere you get the SVG.

## License

MIT. The skill began from the Hermes Agent excalidraw skill and was
substantially rebuilt: round-trip-grade two-way bindings, true
ellipse/diamond arrow edge geometry, frame/group support with canonical
ordering, a headless render-and-inspect loop, and a full-format
reference.
