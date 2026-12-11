"""
Step 4: cut the extracted book into chunks for search.

Reads   data/extracted.json, data/figure_descriptions.json
Writes  data/chunks.jsonl   (one chunk per line, easy to read and check)

Rules (see README for why):
  - A table is always ONE chunk (never cut). It holds the caption, the markdown table,
    and every row written as a sentence, so both people and search can read it.
  - A figure is always ONE chunk: caption + checked vision description + words in the figure.
  - Text is grouped inside one section, up to about MAX_WORDS words, and a paragraph is
    never cut. A formula stays with the sentence that introduces it, and a
    "Worked Example:" title stays with its example.

Run:  python scripts/build_chunks.py
"""
import json
import re
from pathlib import Path

EXTRACTED = Path("data/extracted.json")
FIG_DESC = Path("data/figure_descriptions.json")
OUT = Path("data/chunks.jsonl")

MAX_WORDS = 180          # target chunk size for text (one to three definitions)
SKIP_SECTIONS = {"Contents"}
EQ_NUMBER_RE = re.compile(r"\((\d+\.\d+\.\d+)\)")

# Fractions lose their layout in the PDF text (see NOTES.md). These two are rewritten
# on one line so the LLM reads them correctly.
FORMULA_FIXES = [
    (re.compile(r"sigmoid\(z\) =\s*1\s*1 \+ e−z \."),
     "sigmoid(z) = 1 / (1 + e^(−z))."),
    (re.compile(r"P\(hypothesis \| evidence\) = P\(evidence \| hypothesis\) × P\(hypothesis\)\s*P\(evidence\)\s*\."),
     "P(hypothesis | evidence) = P(evidence | hypothesis) × P(hypothesis) / P(evidence)."),
]


def word_count(text):
    return len(text.split())


def tidy(text):
    """Join the PDF's hard line breaks into normal sentences."""
    text = re.sub(r"-\n(?=[a-z])", "", text)         # word split at line end: "regu-\nlar"
    text = re.sub(r"\s*\n\s*", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_title_only(text):
    """Short lines like 'Worked Example: A medical test' or 'Chapter Summary'."""
    return word_count(text) <= 8 and not text.rstrip().endswith((".", "?", "!"))


def is_formula(text):
    return bool(EQ_NUMBER_RE.search(text)) and word_count(text) <= 20


def merge_units(blocks):
    """Turn text blocks into 'units' that must never be split."""
    units = []
    pending_title = None
    for b in blocks:
        text = b["text"]
        if is_title_only(text) and not is_formula(text):                          # title: glue it to what follows
            pending_title = b if pending_title is None else pending_title
            if pending_title is not b:
                pending_title = {**pending_title, "text": pending_title["text"] + "\n" + text}
            continue
        if pending_title:
            b = {**b, "text": pending_title["text"] + "\n" + text, "page": pending_title["page"]}
            pending_title = None

        prev = units[-1] if units else None
        same_section = prev and prev["section"] == b["section"]
        if same_section and (is_formula(text) or text.startswith("P(evidence)")):
            prev["text"] += "\n" + text                  # formula belongs to its definition
            prev["has_formula"] = True
        elif same_section and not prev["text"].rstrip().endswith((".", ":", "?", "!", ")")):
            prev["text"] += "\n" + text                  # paragraph continues (often on next page)
            prev["pages"].append(b["page"])
        else:
            units.append({**b, "pages": [b["page"]]})
    return units


def text_chunks(blocks):
    units = merge_units([b for b in blocks if b["section"] not in SKIP_SECTIONS])
    chunks, current = [], None
    for u in units:
        fits = current and current["section"] == u["section"] \
            and word_count(current["text"]) + word_count(u["text"]) <= MAX_WORDS
        if fits:
            current["text"] += "\n\n" + u["text"]
            current["pages"] += u["pages"]
        else:
            if current:
                chunks.append(current)
            current = {"section": u["section"], "chapter": u["chapter"],
                       "text": u["text"], "pages": list(u["pages"])}
    if current:
        chunks.append(current)

    out = []
    for c in chunks:
        text = tidy(c["text"])
        for pattern, fixed in FORMULA_FIXES:
            text = pattern.sub(fixed, text)
        out.append({
            "type": "formula" if EQ_NUMBER_RE.search(text) else "text",
            "label": "",
            "section": c["section"],
            "page": c["pages"][0],
            "text": text,
        })
    return out


def table_chunk(t):
    header = t["header"]
    first_col_name = header[0] or "Row"
    sentences = []
    for row in t["rows"]:                                # "Ridge — Sets weights exactly to zero: no"
        parts = [f"{h or first_col_name}: {v}" for h, v in zip(header[1:], row[1:]) if v]
        sentences.append(f"{row[0]} — " + "; ".join(parts) + ".")
    text = (f"{t['label']}. {t['caption']}\n\n{t['markdown']}\n\n"
            f"Row by row:\n" + "\n".join(sentences))
    return {"type": "table", "label": t["label"], "section": t["section"],
            "page": t["page"], "text": text}


def figure_chunk(f, descriptions):
    d = descriptions.get(f["label"], {})
    labels = "; ".join(f["labels_in_figure"])
    text = (f"{f['label']}. {f['caption']}\n\n"
            f"Description of the figure: {d.get('description', '(no description)')}\n\n"
            f"Words shown in the figure: {labels}")
    return {"type": "figure", "label": f["label"], "section": f["section"],
            "page": f["page"], "text": text, "image": f["image"]}


def main():
    data = json.loads(EXTRACTED.read_text(encoding="utf-8"))
    descriptions = json.loads(FIG_DESC.read_text(encoding="utf-8")) if FIG_DESC.exists() else {}

    chunks = text_chunks(data["text_blocks"])
    chunks += [table_chunk(t) for t in data["tables"]]
    chunks += [figure_chunk(f, descriptions) for f in data["figures"]]

    with OUT.open("w", encoding="utf-8") as fh:
        for i, c in enumerate(chunks):
            c["id"] = i
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    sizes = [word_count(c["text"]) for c in chunks]
    by_type = {t: sum(1 for c in chunks if c["type"] == t) for t in ("text", "formula", "table", "figure")}
    print(f"{len(chunks)} chunks {by_type}")
    print(f"words per chunk: min {min(sizes)}, average {sum(sizes) // len(sizes)}, max {max(sizes)}")
    print(f"saved {OUT}")


if __name__ == "__main__":
    main()
