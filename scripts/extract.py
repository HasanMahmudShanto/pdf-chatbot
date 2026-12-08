"""
Step 2: extract the whole book into structured JSON.

Output: data/extracted.json with three lists
  - text_blocks : paragraphs of normal text, with page + section
  - tables      : cleaned tables (header + rows), with label, caption, page, section
  - figures     : one record per figure, with label, caption, page, section,
                  the text labels found inside it, and a cropped PNG in data/figures/

Run from the project folder:  python scripts/extract.py
"""
import json
import re
from pathlib import Path

import pymupdf as fitz

PDF_PATH = Path("data/Machine_Learning_Essentials.pdf")
OUT_JSON = Path("data/extracted.json")
FIG_DIR = Path("data/figures")

# --- patterns we look for -------------------------------------------------
SECTION_RE = re.compile(r"^([A-Z0-9]+)\.(\d+)\s+(.+)$")           # "3.5 Regularisation", "A.1 Algorithm ..."
TABLE_CAP_RE = re.compile(r"^Table ([A-Z0-9]+\.\d+\.\d+)\.\s*(.*)", re.S)
FIGURE_CAP_RE = re.compile(r"^Figure (\d+\.\d+\.\d+)\.\s*(.*)", re.S)
EQ_NUMBER_RE = re.compile(r"\((\d+\.\d+\.\d+)\)")                  # "(4.1.1)" next to a formula
MATH_FONTS = ("CMR", "CMMI", "CMSY", "CMEX")                        # LaTeX maths fonts

BODY_SIZE = 9.8        # normal paragraph text is ~10pt; figure labels are 9pt or smaller
HEADER_Y = 44          # running header ("12 CHAPTER 3 ...") sits above this line
FOOTER_Y = 680         # page number sits below this line


# --- small helpers --------------------------------------------------------
def block_text(block):
    """Join the spans of a text block into one clean string."""
    lines = []
    for line in block["lines"]:
        lines.append("".join(span["text"] for span in line["spans"]))
    text = "\n".join(lines)
    text = re.sub(r"[ \t]+", " ", text)          # collapse the PDF's wide spacing
    return text.strip()


def block_max_size(block):
    return max(span["size"] for line in block["lines"] for span in line["spans"])


def block_fonts(block):
    return {span["font"] for line in block["lines"] for span in line["spans"]}


def inside(inner, outer, tol=2):
    """True if rectangle `inner` lies inside rectangle `outer` (with a small tolerance)."""
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
            and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def build_vocabulary(doc):
    """All words in the book, used to decide how to repair words split by a hyphen."""
    words = set()
    for page in doc:
        words.update(w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]+", page.get_text()))
    return words


def join_fragments(a, b, vocab):
    """Join two pieces of one table cell that were split across lines.
    'neigh-' + 'bours'      -> 'neighbours'        (the book uses 'neighbours')
    'high-' + 'dimensional' -> 'high-dimensional'  (the book uses 'high-dimensional')
    """
    if not a:
        return b
    if not b:
        return a
    if a.endswith("-"):
        last_piece = re.findall(r"[A-Za-z]+-$", a)
        first_piece = re.findall(r"^[A-Za-z]+", b)
        if last_piece and first_piece:
            hyphenated = (last_piece[0] + first_piece[0]).lower()
            if hyphenated in vocab:                 # real hyphenated word, keep the hyphen
                return a + b
        return a[:-1] + b                           # line-break hyphen, remove it
    if a.endswith("–"):                             # "expectation–" + "maximisation"
        return a + b
    return a + " " + b


# --- tables ---------------------------------------------------------------
def clean_table(raw_rows, vocab):
    """Fix the problems find_tables() leaves behind (see NOTES.md, page 47):
    1. a header that wraps onto a second row
    2. a body cell that wraps onto an extra row
    3. an empty column created by a wrapped header word
    """
    rows = [[(c or "").strip() for c in r] for r in raw_rows]
    rows = [r for r in rows if any(r)]
    n_cols = len(rows[0])

    # 1. header: rows after the first one belong to the header while their first cell is empty
    #    ("Interpret-" / "ability" is one header cell written on two lines)
    header_rows = [rows[0]]
    body = rows[1:]
    while body and body[0][0] == "" and any(body[0][1:]):
        header_rows.append(body[0])
        body = body[1:]

    # 2. body: a row is a continuation of the row above if it starts with an empty cell,
    #    a lowercase word, or the row above ends with a hyphen, and it fills fewer cells.
    merged = []
    for row in body:
        is_continuation = (
            merged
            and any(row)
            and (row[0] == "" or row[0][:1].islower() or merged[-1][0].endswith("-"))
            and sum(1 for c in row if c) < sum(1 for c in merged[-1] if c)
        )
        if is_continuation:
            merged[-1] = [join_fragments(a, b, vocab) for a, b in zip(merged[-1], row)]
        else:
            merged.append(row)

    # 3. a column that is empty in every body row is a piece of a wrapped header
    #    ("Scales" / "to" / "big data"): glue its header text onto the column to its left
    keep = []
    for j in range(n_cols):
        if j > 0 and all(r[j] == "" for r in merged):
            for hr in header_rows:
                hr[keep[-1]] = join_fragments(hr[keep[-1]], hr[j], vocab)
        else:
            keep.append(j)
    header = [""] * len(keep)
    for hr in header_rows:                       # read each header column top to bottom
        header = [join_fragments(h, hr[j], vocab) for h, j in zip(header, keep)]
    merged = [[r[j] for j in keep] for r in merged]
    return header, merged


# Tables that the rules above cannot fix, corrected by hand after checking the PDF.
# Table 5.3.1 is a 2x2 confusion matrix with a two-level header ("Predicted" over
# "Positive / Negative"), which find_tables() merges into single cells.
MANUAL_TABLES = {
    "Table 5.3.1": {
        "header": ["Actual \\ Predicted", "Predicted Positive", "Predicted Negative"],
        "rows": [
            ["Actual Positive", "True positive (TP)", "False negative (FN)"],
            ["Actual Negative", "False positive (FP)", "True negative (TN)"],
        ],
    },
}


def table_to_markdown(header, rows):
    head = "| " + " | ".join(h or " " for h in header) + " |"
    sep = "|" + "---|" * len(header)
    body = ["| " + " | ".join(c.replace("\n", " ") for c in r) + " |" for r in rows]
    return "\n".join([head, sep] + body)


# --- main extraction ------------------------------------------------------
def extract():
    doc = fitz.open(PDF_PATH)
    vocab = build_vocabulary(doc)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    text_blocks, tables, figures = [], [], []
    chapter, section = "Front matter", "Front matter"
    section_starts = [(0, 0, section)]           # (page, y, section): where each section begins

    for page_index, page in enumerate(doc):
        page_no = page_index + 1                       # PDF page, 1..48
        blocks = [b for b in page.get_text("dict", sort=True)["blocks"] if b["type"] == 0]

        # ---- tables on this page (only real ones: they have a "Table X.Y.Z." caption)
        table_caps = [b for b in blocks if TABLE_CAP_RE.match(block_text(b))]
        table_rects = []
        for t in page.find_tables().tables:
            if not table_caps:
                continue                                # e.g. the contents page, not a real table
            # caption = the nearest "Table ..." block above this table
            above = [c for c in table_caps if c["bbox"][3] <= t.bbox[1] + 5]
            cap_block = max(above, key=lambda c: c["bbox"][3]) if above else table_caps[0]
            m = TABLE_CAP_RE.match(block_text(cap_block))
            label = f"Table {m.group(1)}"
            if label in MANUAL_TABLES:
                header, rows = MANUAL_TABLES[label]["header"], MANUAL_TABLES[label]["rows"]
            else:
                header, rows = clean_table(t.extract(), vocab)
            table_rects.append((t.bbox, cap_block))
            tables.append({
                "label": label,
                "caption": " ".join(m.group(2).split()),
                "page": page_no,
                "header": header,
                "rows": rows,
                "markdown": table_to_markdown(header, rows),
                "_y": t.bbox[1],                        # position, used below for the section
            })

        # ---- figures on this page: region between the last body-text block above
        #      the caption and the caption itself
        figure_rects = []
        for b in blocks:
            m = FIGURE_CAP_RE.match(block_text(b))
            if not m:
                continue
            cap_top = b["bbox"][1]
            top = HEADER_Y
            for other in blocks:
                is_body = block_max_size(other) >= BODY_SIZE and (other["bbox"][2] - other["bbox"][0]) > 250
                is_other_caption = TABLE_CAP_RE.match(block_text(other)) or FIGURE_CAP_RE.match(block_text(other))
                if other["bbox"][3] <= cap_top - 1 and (is_body or is_other_caption):
                    top = max(top, other["bbox"][3])
            for rect, _ in table_rects:                 # a table above the figure also ends the search
                if rect[3] <= cap_top:
                    top = max(top, rect[3])
            region = fitz.Rect(page.rect.x0 + 30, top + 2, page.rect.x1 - 30, cap_top - 1)
            label = f"Figure {m.group(1)}"
            png = FIG_DIR / f"{label.replace(' ', '_')}.png"
            page.get_pixmap(clip=region, dpi=200).save(png)
            inner_text = [block_text(o) for o in blocks
                          if inside(o["bbox"], region) and o is not b]
            figure_rects.append((tuple(region), b))
            figures.append({
                "label": label,
                "caption": " ".join(m.group(2).split()),
                "page": page_no,
                "image": str(png).replace("\\", "/"),
                "labels_in_figure": inner_text,         # the words drawn inside the figure
                "description": "",                      # filled by describe_figures.py (vision model)
                "_y": cap_top,
            })

        # ---- normal text: everything that is not header/footer, table or figure
        skip_ids = {id(cap) for _, cap in table_rects} | {id(cap) for _, cap in figure_rects}
        for b in blocks:
            x0, y0, x1, y1 = b["bbox"]
            text = block_text(b)
            if not text or y1 < HEADER_Y or y0 > FOOTER_Y or id(b) in skip_ids:
                continue
            if any(inside(b["bbox"], rect) for rect, _ in table_rects):
                continue
            if any(inside(b["bbox"], rect) for rect, _ in figure_rects):
                continue

            size = block_max_size(b)
            one_line = " ".join(text.split())
            if size > 20:                               # chapter title, e.g. "7 Trees, Ensembles ..."
                chapter = re.sub(r"^[0-9A]\s+", "", one_line)
                section = chapter
                section_starts.append((page_no, y0, section))
                continue
            if size > 13:                               # section heading
                sm = SECTION_RE.match(one_line)
                section = f"{sm.group(1)}.{sm.group(2)} {sm.group(3)}" if sm else f"{one_line} ({chapter})"
                section_starts.append((page_no, y0, section))
                continue

            fonts = block_fonts(b)
            has_formula = any(f.startswith(MATH_FONTS) for f in fonts) or bool(EQ_NUMBER_RE.search(text))
            text_blocks.append({
                "page": page_no,
                "chapter": chapter,
                "section": section,
                "text": text,
                "has_formula": has_formula,
                "_y": y0,
            })

    # A table or figure belongs to the section in its number: Figure 3.4.1 -> section 3.4.
    # (Using its position instead puts Figure 3.4.1 under 3.5, because it is printed there.)
    section_titles = {sec.split(" ")[0]: sec for (_, _, sec) in section_starts}
    for item in tables + figures:
        number = item["label"].split(" ")[1]               # "3.4.1"
        key = ".".join(number.split(".")[:2])               # "3.4"
        item["section"] = section_titles.get(key, key)

    for item in text_blocks + tables + figures:
        item.pop("_y", None)

    OUT_JSON.write_text(json.dumps(
        {"text_blocks": text_blocks, "tables": tables, "figures": figures},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"text blocks: {len(text_blocks)}  tables: {len(tables)}  figures: {len(figures)}")
    print(f"saved {OUT_JSON} and figure images in {FIG_DIR}/")


if __name__ == "__main__":
    extract()
