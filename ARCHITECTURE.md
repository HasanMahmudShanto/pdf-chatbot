# Architecture

## Two stages

**Offline (run once, results committed to the repo)**

```
Machine_Learning_Essentials.pdf
        │
        ▼
scripts/extract.py ──────────► data/extracted.json
  PyMuPDF                        text blocks (page, section, has_formula)
  find_tables() + cleaning       15 tables (header, rows, markdown, caption, label)
  figure crop per caption        18 figures (caption, label, words inside) + data/figures/*.png
        │
        ▼
scripts/describe_figures.py ─► data/figure_descriptions.json
  Gemini vision, then checked      one checked description per figure
  by hand against each PNG
        │
        ▼
scripts/build_chunks.py ─────► data/chunks.jsonl   (132 chunks)
  tables & figures = 1 chunk each    {id, type, label, section, page, text}
  text ≤ ~180 words per section
  formula fixes (sigmoid, Bayes)
        │
        ▼
scripts/build_index.py ──────► data/index.faiss
  bge-small-en-v1.5 embeddings       132 × 384 vectors (normalised)
```

**Online (every request)**

```
POST /ask {"question"}
   │
   ▼
app/main.py ── validate question (empty / too long → 422)
   │
   ▼
app/retriever.py ── hybrid search
   │   embeddings + FAISS (meaning)  ┐
   │   BM25 (exact words)            ├─ reciprocal rank fusion → top 8 chunks
   │   named "Table/Figure X.Y.Z"    ┘   (named chunk always included)
   │
   ▼
app/rag.py
   │   best similarity < MIN_SIMILARITY ? → "I don't know", sources = []
   │   prompt = rules + 8 excerpts (id, type, label, section, page)
   │   Groq LLM → JSON {in_book, answer, used_chunks, calculations}
   │   in_book = false → answer, sources = []
   │   calculations → app/calculator.py (safe eval + number check) → fill {r1}, {r2}; add "Working:"
   │   sources = metadata of used_chunks (built by the server, not the LLM)
   ▼
{"answer": "...", "sources": [{"section", "page", "type", "label"}]}
```

## Files

| File | Role |
|---|---|
| `scripts/inspect_pdf.py` | Debug tool: print what PyMuPDF sees on a page |
| `scripts/extract.py` | PDF → text blocks, cleaned tables, cropped figures, all with page and section |
| `scripts/describe_figures.py` | Figure PNGs → text descriptions (Gemini), saved separately so re-extraction never deletes them |
| `scripts/build_chunks.py` | Extracted items → search chunks |
| `scripts/build_index.py` | Chunks → embeddings → FAISS index |
| `app/retriever.py` | Hybrid search (FAISS + BM25 + RRF) |
| `app/rag.py` | Prompt, LLM call, calculation handling, sources, refusal |
| `app/calculator.py` | Safe arithmetic and the "no invented numbers" check |
| `app/main.py` | FastAPI app, validation and error handling |
| `tests/test_questions.json` | 29 questions with expected answers, key phrases and pages |
| `tests/run_eval.py` | Runs all questions against the API and scores them |

## How each of the four "Mr. X" failures is handled

| Failure | Cause | Where it is fixed |
|---|---|---|
| Can't read tables | Plain text loses rows and columns | `extract.py`: `find_tables()` + cleaning; `build_chunks.py`: table = one chunk, markdown + row sentences |
| Can't see figures | Figures are vector drawings; arrows and curves are not text | `extract.py` crops each figure; `describe_figures.py` + hand check turn it into text |
| Can't do maths | LLMs make arithmetic mistakes | `rag.py` asks for an expression only; `calculator.py` computes it and blocks invented numbers |
| Makes things up | Answers from general knowledge; invented sources | Prompt rules + `in_book` flag; similarity threshold; sources come from chunk metadata |

## Main trade-offs

- **Vision model offline, not at question time.** Each figure is described once and checked
  by a person, so answers about figures are fast, free and verified. Cost: a new PDF needs
  this step again.
- **Small local embedding model.** Free, offline, fast on CPU; BM25 covers the exact terms
  it misses.
- **Exact FAISS index (`IndexFlatIP`).** With 132 chunks, exact search is instant; an
  approximate index would only add error.
- **No framework (LangChain etc.).** Plain Python keeps every step visible and explainable.
