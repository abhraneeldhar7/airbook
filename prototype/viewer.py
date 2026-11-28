"""Build a single page viewer from a liteparse JSON dump.

Reads liteparse output plus rendered page images and writes one self contained HTML file.
No server, no dependencies. Left is the page, right is what the extractor thinks is there.

Usage, run from the repo root:
    lit screenshot prototype/test_pdf/<book>.pdf -o prototype/data/raw/<book>/pages --dpi 110
    python prototype/viewer.py --raw prototype/out/<book>.json --pages prototype/data/raw/<book>/pages
"""

import argparse
import json
import os
import re
from html import escape

PAGE_NUMBER = re.compile(r"^[0-9ivxlcdm]+$", re.IGNORECASE)


def lines_of(page):
    """Group word level text items into lines. liteparse gives items, not lines."""
    items = [it for it in page["text_items"] if it["text"].strip()]
    items.sort(key=lambda t: (round(t["y"], 1), t["x"]))
    groups = []
    for item in items:
        if groups and abs(item["y"] - groups[-1][0]["y"]) <= 3.0:
            groups[-1].append(item)
        else:
            groups.append([item])

    out = []
    for group in groups:
        group.sort(key=lambda t: t["x"])
        parts, prev = [], None
        for item in group:
            if prev is not None:
                gap = item["x"] - (prev["x"] + prev["width"])
                if gap > 0.18 * max(item.get("font_height") or 10.0, 1.0):
                    parts.append(" ")
            parts.append(item["text"])
            prev = item
        left = min(i["x"] for i in group)
        right = max(i["x"] + i["width"] for i in group)
        out.append(
            {
                "x": round(left, 1),
                "y": round(group[0]["y"], 1),
                "w": round(right - left, 1),
                "h": round(max((i.get("font_height") or 10.0) for i in group), 1),
                "text": "".join(parts),
            }
        )
    return out


def inside(line, block):
    box = block["bbox"]
    cx = line["x"] + line["w"] / 2
    cy = line["y"] + line["h"] / 2
    return (
        box["x"] - 2 <= cx <= box["x"] + box["width"] + 2
        and box["y"] - 2 <= cy <= box["y"] + box["height"] + 2
    )


def build_pages(raw):
    """Accept either a liteparse dump or an airbook output file."""
    if isinstance(raw.get("blocks"), dict):
        return build_airbook(raw)
    return build_liteparse(raw)


def build_airbook(raw):
    pages = []
    stats = {
        "lines": 0,
        "blocks": 0,
        "orphan_lines": 0,
        "orphan_numbers": 0,
        "empty_pages": 0,
        "heading_blocks": 0,
        "font_sizes": set(),
        "longest_paragraph": 0,
    }
    library = raw.get("blocks", {})
    for page in raw.get("pages", []):
        blocks = []
        for block_id in page.get("blocks", []):
            block = library.get(block_id)
            if not block:
                continue
            box = block.get("bbox")
            bbox = (
                {
                    "x": box[0],
                    "y": box[1],
                    "width": max(box[2] - box[0], 1.0),
                    "height": max(box[3] - box[1], 1.0),
                }
                if box and len(box) == 4
                else {"x": 0, "y": 0, "width": 0, "height": 0}
            )
            blocks.append(
                {
                    "kind": block.get("kind") or "paragraph",
                    "role": block.get("role") or "content",
                    "level": block.get("level"),
                    "bbox": bbox,
                    "text": (block.get("text") or "")[:400],
                }
            )
        stats["blocks"] += len(blocks)
        stats["empty_pages"] += 1 if page.get("empty") else 0
        stats["heading_blocks"] += sum(1 for block in blocks if block["kind"] == "heading")
        stats["longest_paragraph"] = max(
            [stats["longest_paragraph"]]
            + [len(block["text"]) for block in blocks if block["kind"] == "paragraph"]
        )
        pages.append(
            {
                "index": page.get("index", len(pages)),
                "source_page": page.get("source_page", len(pages) + 1),
                "width": page.get("width") or 612.0,
                "height": page.get("height") or 792.0,
                "label": page.get("label"),
                "kind": page.get("kind"),
                "blocks": blocks,
                "lines": [],
                "orphans": [],
                "items": 0,
            }
        )
    return pages, stats


def build_liteparse(raw):
    pages = []
    stats = {
        "lines": 0,
        "blocks": 0,
        "orphan_lines": 0,
        "orphan_numbers": 0,
        "empty_pages": 0,
        "heading_blocks": 0,
        "font_sizes": set(),
        "longest_paragraph": 0,
    }
    for index, page in enumerate(raw["pages"]):
        lines = lines_of(page)
        blocks = []
        for block in page.get("blocks") or []:
            blocks.append(
                {
                    "kind": block["kind"],
                    "role": "content",
                    "level": block.get("level"),
                    "bbox": block["bbox"],
                    "text": (block.get("text") or "")[:400],
                }
            )
        orphans = [line for line in lines if not any(inside(line, b) for b in blocks)]

        stats["lines"] += len(lines)
        stats["blocks"] += len(blocks)
        stats["orphan_lines"] += len(orphans)
        stats["orphan_numbers"] += sum(1 for line in orphans if PAGE_NUMBER.match(line["text"].strip()))
        stats["empty_pages"] += 1 if not lines else 0
        stats["heading_blocks"] += sum(1 for b in blocks if b["kind"] == "heading")
        stats["font_sizes"].update(round(it["font_size"], 2) for it in page["text_items"])
        stats["longest_paragraph"] = max(
            [stats["longest_paragraph"]]
            + [len(b.get("text") or "") for b in page["blocks"] if b["kind"] == "paragraph"]
        )

        pages.append(
            {
                "index": index,
                "source_page": page["page"],
                "width": page["width"],
                "height": page["height"],
                "label": str(page.get("page_label") or ""),
                "kind": None,
                "blocks": blocks,
                "lines": lines,
                "orphans": orphans,
                "items": len(page["text_items"]),
            }
        )
    return pages, stats


def html(pages, image_dir, title, out_path, has_images=True):
    rel = os.path.relpath(image_dir, os.path.dirname(os.path.abspath(out_path))).replace("\\", "/") if image_dir else "."
    data = json.dumps(pages, ensure_ascii=False, separators=(",", ":"))
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>{escape(title)}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font: 13px/1.45 ui-monospace, Consolas, monospace; background: #1d1f23; color: #d7dbe0; }}
  #bar {{ display: flex; gap: 12px; align-items: center; padding: 8px 12px; background: #15171a;
          border-bottom: 1px solid #333; position: sticky; top: 0; z-index: 5; }}
  #bar b {{ color: #fff; }}
  #bar button {{ background: #2a2e34; color: #d7dbe0; border: 1px solid #3c424a; padding: 3px 10px; cursor: pointer; }}
  #bar button:hover {{ background: #343a42; }}
  #bar input {{ width: 70px; background: #0f1114; color: #d7dbe0; border: 1px solid #3c424a; padding: 3px 6px; }}
  #bar label {{ cursor: pointer; user-select: none; }}
  #main {{ display: grid; grid-template-columns: minmax(340px, 46%) 1fr; height: calc(100vh - 46px); }}
  #stage {{ overflow: auto; padding: 14px; display: flex; justify-content: center; align-items: flex-start; }}
  #paper {{ position: relative; width: 100%; max-width: 760px; }}
  #paper img {{ width: 100%; display: block; background: #fff; }}
  #boxes {{ position: absolute; inset: 0; }}
  .box {{ position: absolute; border: 1.5px solid; cursor: pointer; }}
  .box.hl {{ background: rgba(255, 220, 80, .22); outline: 2px solid #ffd24d; z-index: 3; }}
  .orph {{ position: absolute; border: 1.5px dashed #ff5d5d; opacity: .9; }}
  #side {{ overflow: auto; padding: 10px 14px; border-left: 1px solid #333; }}
  .blk {{ border-left: 3px solid; padding: 4px 8px; margin: 0 0 8px; cursor: pointer; background: #23262b; }}
  .blk.hl {{ background: #33383f; }}
  .blk .meta {{ color: #8b949e; font-size: 11px; }}
  .blk .txt {{ white-space: pre-wrap; word-break: break-word; }}
  h4 {{ margin: 16px 0 6px; color: #8b949e; font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: .08em; }}
  .orphline {{ color: #ff9c9c; margin: 0 0 2px; }}
  .key {{ color: #8b949e; }}
</style>
</head>
<body>
<div id="bar">
  <button id="prev">&larr;</button>
  <b id="pos"></b>
  <button id="next">&rarr;</button>
  <input id="jump" placeholder="page" title="go to logical page index">
  <label><input id="showboxes" type="checkbox" checked> blocks</label>
  <label><input id="showorph" type="checkbox" checked> orphans</label>
  <label><input id="showlines" type="checkbox"> lines</label>
  <span id="stats" class="key"></span>
</div>
<div id="main">
  <div id="stage"><div id="paper"><img id="img" alt=""><div id="boxes"></div></div></div>
  <div id="side"></div>
</div>
<script>
const PAGES = {data};
const IMGDIR = "{rel}";
const HAS_IMG = {str(has_images).lower()};
let cur = 0;

const el = (id) => document.getElementById(id);

function colorOf(kind) {{
  return {{ heading: "#e08a00", paragraph: "#2f6fd0", table: "#18916b",
           list_item: "#8a4fd0", code: "#666", figure: "#0f8fa8", rule: "#999" }}[kind] || "#777";
}}

function pct(v, total) {{ return (100 * v / total) + "%"; }}

function box(x, y, w, h, page, cls, title) {{
  const d = document.createElement("div");
  d.className = cls;
  d.style.left = pct(x, page.width);
  d.style.top = pct(y, page.height);
  d.style.width = pct(w, page.width);
  d.style.height = pct(h, page.height);
  if (title) d.title = title;
  return d;
}}

function render() {{
  const page = PAGES[cur];
  if (HAS_IMG) {{ el("img").style.display = "block"; el("img").src = IMGDIR + "/page_" + page.source_page + ".png"; }}
  else {{ el("img").style.display = "none"; }}
  el("pos").textContent = "index " + page.index + "  /  " + (PAGES.length - 1)
    + (page.label ? "   page " + page.label : "") + (page.kind ? "   (" + page.kind + ")" : "");
  el("jump").value = page.index;
  el("stats").textContent = page.blocks.length + " blocks, "
                          + page.lines.length + " lines, " + page.orphans.length + " orphans";

  const boxes = el("boxes");
  boxes.innerHTML = "";
  page.blocks.forEach((b, i) => {{
    const d = box(b.bbox.x, b.bbox.y, b.bbox.width, b.bbox.height, page, "box",
                  b.kind + (b.level ? " h" + b.level : "") + (b.role && b.role !== "content" ? " / " + b.role : ""));
    d.style.borderColor = b.role && b.role !== "content" ? "#ff5d5d" : colorOf(b.kind);
    if (b.role && b.role !== "content") d.style.borderStyle = "dashed";
    d.onclick = () => highlight(i);
    d.dataset.i = i;
    boxes.appendChild(d);
  }});
  if (el("showorph").checked) {{
    page.orphans.forEach((l) => {{
      const d = box(l.x, l.y, l.w, l.h, page, "orph", "orphan: " + l.text);
      boxes.appendChild(d);
    }});
  }}
  if (el("showlines").checked) {{
    page.lines.forEach((l) => {{
      const d = box(l.x, l.y, l.w, l.h, page, "box", l.text);
      d.style.borderColor = "rgba(120,220,120,.35)";
      boxes.appendChild(d);
    }});
  }}

  const side = el("side");
  side.innerHTML = "";
  const bh = document.createElement("h4");
  bh.textContent = "blocks (" + page.blocks.length + ")";
  side.appendChild(bh);
  page.blocks.forEach((b, i) => {{
    const d = document.createElement("div");
    d.className = "blk";
    d.style.borderLeftColor = colorOf(b.kind);
    d.dataset.i = i;
    d.onclick = () => highlight(i);
    const meta = b.kind + (b.level ? " level " + b.level : "")
               + (b.role && b.role !== "content" ? " / " + b.role : "")
               + "  x" + Math.round(b.bbox.x) + " y" + Math.round(b.bbox.y)
               + " w" + Math.round(b.bbox.width) + " h" + Math.round(b.bbox.height);
    d.innerHTML = '<div class="meta">' + meta + '</div><div class="txt">'
                + b.text.replace(/&/g, "&amp;").replace(/</g, "&lt;") + '</div>';
    side.appendChild(d);
  }});

  const oh = document.createElement("h4");
  oh.textContent = "lines outside every block (" + page.orphans.length + ")";
  side.appendChild(oh);
  if (!page.orphans.length) {{
    const p = document.createElement("div");
    p.className = "key";
    p.textContent = "none";
    side.appendChild(p);
  }}
  page.orphans.forEach((l) => {{
    const p = document.createElement("div");
    p.className = "orphline";
    p.textContent = "y" + l.y + "  h" + l.h + "  " + l.text;
    side.appendChild(p);
  }});
}}

function highlight(i) {{
  document.querySelectorAll(".hl").forEach((e) => e.classList.remove("hl"));
  const sideEl = document.querySelector('.blk[data-i="' + i + '"]');
  const boxEl = document.querySelector('#boxes .box[data-i="' + i + '"]');
  if (sideEl) sideEl.classList.add("hl");
  if (boxEl) boxEl.classList.add("hl");
}}

function go(n) {{
  cur = Math.max(0, Math.min(PAGES.length - 1, n));
  render();
}}

el("prev").onclick = () => go(cur - 1);
el("next").onclick = () => go(cur + 1);
el("jump").onchange = (e) => go(parseInt(e.target.value, 10) || 0);
el("showboxes").onchange = render;
el("showorph").onchange = render;
el("showlines").onchange = render;
document.addEventListener("keydown", (e) => {{
  if (e.target.tagName === "INPUT") return;
  if (e.key === "ArrowLeft") go(cur - 1);
  if (e.key === "ArrowRight") go(cur + 1);
  if (e.key === "o") {{ el("showorph").checked = !el("showorph").checked; render(); }}
  if (e.key === "l") {{ el("showlines").checked = !el("showlines").checked; render(); }}
}});
render();
</script>
</body>
</html>
"""


def render_pages(pdf, pages_dir):
    from liteparse import LiteParse

    parser = LiteParse(ocr_enabled=False, quiet=True)
    shots = parser.screenshot(pdf)
    os.makedirs(pages_dir, exist_ok=True)
    for shot in shots:
        number = getattr(shot, "page_num", None) or getattr(shot, "page", None)
        with open(os.path.join(pages_dir, f"page_{number}.png"), "wb") as handle:
            handle.write(shot.image_bytes)
    return pages_dir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, help="airbook json, or a liteparse json dump")
    ap.add_argument("--pages", help="directory of page_N.png images")
    ap.add_argument("--pdf", help="render page images from this pdf when --pages is missing")
    ap.add_argument("--out")
    ap.add_argument("--title", default="reader view")
    args = ap.parse_args()

    raw = json.load(open(args.raw, encoding="utf-8"))
    pages, stats = build_pages(raw)

    out = args.out or os.path.splitext(os.path.abspath(args.raw))[0] + ".html"
    image_dir = args.pages
    if not image_dir and args.pdf:
        image_dir = render_pages(args.pdf, os.path.join(os.path.dirname(out), "pages"))

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html(pages, image_dir, args.title, out, has_images=bool(image_dir)))

    print(f"pages      {len(pages)}")
    print(f"blocks     {stats['blocks']}  (headings {stats['heading_blocks']})")
    if stats["lines"]:
        print(f"lines      {stats['lines']}  (orphans {stats['orphan_lines']})")
    print(f"images     {image_dir or 'none'}")
    print(f"wrote      {out}")


if __name__ == "__main__":
    main()
