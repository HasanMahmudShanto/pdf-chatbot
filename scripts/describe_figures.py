"""
Step 3: turn every figure into searchable text with a vision model (Gemini).

Reads   data/extracted.json        (made by extract.py: figure labels, captions, PNG paths)
Writes  data/figure_descriptions.json

The descriptions are kept in their own file, so running extract.py again never wipes them.
Figures that already have a description are skipped, so you can stop and re-run safely
(this also saves your free Gemini quota).

After running it, open figure_descriptions.json, compare each description with its PNG,
fix anything wrong, and set "verified": true.

Run:  python scripts/describe_figures.py
"""
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

EXTRACTED = Path("data/extracted.json")
OUT = Path("data/figure_descriptions.json")

load_dotenv()                                            # reads GEMINI_API_KEY from .env
API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")

PROMPT = """You are describing one figure from the textbook "Machine Learning Essentials"
so that a search system can find facts that appear ONLY inside the figure.

Figure label: {label}
Caption: {caption}
Words drawn inside the figure (from the PDF, unordered): {labels}

Write a plain-text description that:
- Says what kind of figure it is (plot, flow diagram, decision tree, network diagram, ...).
- For a decision tree or flow diagram: list every node and connection. For a decision tree,
  write every path from the root to a leaf as a rule, e.g. "IF A = yes AND B = no THEN Reject",
  using the exact thresholds shown.
- For a plot: give the title of each panel, the axes and their ranges, every legend entry,
  and the important values or shapes (peaks, crossings, where lines meet, marked points).
- For a network diagram: count the units in each layer.
- Uses only what is visible in the image. Do not add outside knowledge or guess.

Return only the description, no headings."""


def describe(client, fig):
    image_bytes = Path(fig["image"]).read_bytes()
    prompt = PROMPT.format(label=fig["label"], caption=fig["caption"],
                           labels="; ".join(fig["labels_in_figure"]) or "none")
    response = client.models.generate_content(
        model=MODEL,
        contents=[types.Part.from_bytes(data=image_bytes, mime_type="image/png"), prompt],
    )
    return response.text.strip()


def main():
    if not API_KEY:
        raise SystemExit("GEMINI_API_KEY is missing. Add it to your .env file.")
    if not EXTRACTED.exists():
        raise SystemExit("data/extracted.json not found. Run scripts/extract.py first.")

    figures = json.loads(EXTRACTED.read_text(encoding="utf-8"))["figures"]
    saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    client = genai.Client(api_key=API_KEY)

    for fig in figures:
        label = fig["label"]
        if saved.get(label, {}).get("description"):
            print(f"skip   {label} (already described)")
            continue

        for attempt in range(1, 4):                      # free plans sometimes refuse a request
            try:
                text = describe(client, fig)
                break
            except Exception as e:                       # rate limit, network error, ...
                print(f"error  {label}, attempt {attempt}: {e}")
                time.sleep(20 * attempt)
        else:
            print(f"FAILED {label}: run the script again later")
            continue

        saved[label] = {"description": text, "model": MODEL, "verified": False}
        OUT.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"done   {label}")
        time.sleep(6)                                    # stay under the free-plan rate limit

    missing = [f["label"] for f in figures if not saved.get(f["label"], {}).get("description")]
    print(f"\n{len(figures) - len(missing)}/{len(figures)} figures described."
          + (f" Missing: {missing}" if missing else ""))


if __name__ == "__main__":
    main()
