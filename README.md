# Machine Learning Essentials — PDF Question-Answering API

A FastAPI service that answers questions about the book *Machine Learning Essentials*
(48 pages) using only the book. It reads normal text, **tables**, **figures** and
**formulas**, does calculations in Python instead of in the language model, says
"I don't know" when the book has no answer, and returns the section and PDF page of
every source.

```
POST /ask   {"question": "Loan tree: income above 40k, debt ratio 0.5. Approve?"}

{"answer": "Reject",
 "sources": [{"section": "7.1 Decision Trees", "page": 33, "type": "figure", "label": "Figure 7.1.1"}]}
```

## Models used

| Job | Model | Where it runs |
|---|---|---|
| Answering questions | `openai/gpt-oss-120b` | Groq API (free plan) |
| Describing figures (once, offline) | `gemini-3.5-flash-lite` | Google Gemini API (free plan) |
| Embeddings for search | `BAAI/bge-small-en-v1.5` (384 numbers per chunk) | locally on CPU via `fastembed` |

The figure descriptions are saved in `data/figure_descriptions.json` and committed, so the
project runs **without** a Gemini key. Only `GROQ_API_KEY` is needed to answer questions.

## How to run

Python 3.11 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt

copy .env.example .env            # then put your GROQ_API_KEY in .env

python scripts/build_index.py     # builds data/index.faiss (downloads the embedding model once, ~130 MB)
uvicorn app.main:app
```

Open <http://localhost:8000/docs>, choose **POST /ask → Try it out**, and ask a question.
`GET /health` shows whether the book loaded.

The extracted data (`data/extracted.json`, `data/chunks.jsonl`, figure images and
descriptions) is already in the repo. To rebuild everything from the PDF:

```bash
python scripts/extract.py           # PDF -> text blocks, tables, figures (+ PNG crops)
python scripts/describe_figures.py  # figures -> text with Gemini (needs GEMINI_API_KEY); then check by hand
python scripts/build_chunks.py      # -> data/chunks.jsonl
python scripts/build_index.py       # -> data/index.faiss
```

Run the evaluation (server must be running): `python tests/run_eval.py`

### Settings (`.env`)

| Variable | Needed | Default |
|---|---|---|
| `GROQ_API_KEY` | yes | — |
| `GROQ_MODEL` | no | `openai/gpt-oss-120b` (the model that was tested) |
| `GEMINI_API_KEY` | only to re-describe figures | — |
| `GEMINI_VISION_MODEL` | no | `gemini-3.5-flash-lite` |
| `MIN_SIMILARITY` | no | `0.35` — below this, the question is refused without calling the LLM |

## Design choices

### 1. Extraction (`scripts/extract.py`)
PyMuPDF reads every page. Each item keeps its **PDF page (1–48)**, its section and,
for tables and figures, its label and caption.

- **Tables:** `find_tables()` keeps rows and columns, which plain text loses (in plain text,
  Table 3.5.1 becomes a list of loose "yes"/"no" words). A table is accepted only if the page
  has a "Table X.Y.Z." caption, which removes false tables on the contents pages. A cleaning
  step merges headers and cells that wrap onto extra lines, removes empty columns made by
  wrapped headers, and repairs split words using the book's own vocabulary ("neigh-"+"bours"
  → "neighbours", but "high-dimensional" keeps its hyphen). One table (5.3.1, a confusion
  matrix with a two-level header) could not be fixed by rules and is corrected by hand in
  `MANUAL_TABLES` (1 of 15).
- **Sections** come from font size (chapter ≈ 25 pt, section ≈ 14 pt, body ≈ 10 pt). A table or
  figure takes its section from its own number (Figure **3.4**.1 → section 3.4), because some
  are printed after the next section has started.
- **Formulas:** inline formulas survive text extraction, but fractions lose their layout
  (numerator and denominator end up on separate lines). The two affected formulas (sigmoid,
  Bayes' theorem) are rewritten on one line in `build_chunks.py`. Chunks containing a numbered
  equation such as "(4.1.1)" get type `formula`.

### 2. Making figures searchable
All 18 figures are vector drawings, so there are no image files to extract and their
meaning (arrows, curves) is lost in the text. For each figure:
1. the area between the paragraph above it and its caption is cropped and saved as a PNG
   (`data/figures/`);
2. Gemini describes the PNG, given the caption and the words found inside the figure, with
   instructions per figure type (e.g. every root-to-leaf path of a decision tree as an
   IF-THEN rule, axes and legend values for plots);
3. **every description was checked by hand against its image.** One was wrong (Figure 7.1.2
   claimed two curves cross; they do not) and was corrected.

The figure chunk = label + caption + checked description + the words drawn in the figure.

### 3. Chunking (`scripts/build_chunks.py`) — 132 chunks
- **A table is always one chunk** (15), stored as markdown **and** as one sentence per row
  ("Ridge — Sets weights exactly to zero: no"), so values never lose their row or column.
- **A figure is always one chunk** (18).
- **Text** (95 + 4 formula chunks) is grouped inside one section up to **~180 words**; a
  paragraph is never cut, a formula stays with the sentence that introduces it, and a
  "Worked Example:" title stays with its example.

**Why ~180 words:** the book is made of short numbered definitions of 50–120 words. 180
words holds one to three related definitions: small enough that search returns precise
pieces, large enough that a definition keeps its context. Text chunks average 115 words;
tables (up to 316) and figures (up to 338) ignore the limit because they must not be cut.

### 4. Search (`app/retriever.py`)
Hybrid search: **embeddings in FAISS** (`IndexFlatIP`, cosine similarity) find chunks with the
same meaning, and **BM25** finds exact words that embeddings miss ("lasso", "Table 3.5.1",
"k-NN"). The two rankings are merged with reciprocal rank fusion and the top **8** chunks are
used. If a question names a table or figure, that chunk is always included.

### 5. Answering (`app/rag.py`)
The LLM gets the 8 chunks, each tagged with its id, type, section and page, and must reply in
JSON: `in_book`, `answer`, `used_chunks`, `calculations`. Rules: use only the excerpts,
correct false premises ("Instead, the book says …"), read tables by row and column.

- **Sources** are built by the server from the metadata of the chunks the LLM says it used,
  so the LLM cannot invent a page number. If `in_book` is false, `sources` is empty.
- **"I don't know":** if the best chunk's similarity is below `MIN_SIMILARITY`, the LLM is not
  called at all; otherwise the LLM decides with `in_book`.

### 6. Calculations (`app/calculator.py`)
The LLM never does arithmetic. It picks the formula or model from the book and writes
an expression (e.g. `40 + 2.1*70 - 1.5*5`); Python evaluates it with a safe parser that
allows only numbers, `+ - * / **`, brackets, `exp`, `log`, `sqrt`. Every number in the
expression must appear in the question or the retrieved chunks (or be a sum/difference of
two numbers in the question, or a percentage written as a decimal), so the LLM cannot slip
in a number of its own. The answer shows the working:
`Working: 40 + 2.1 × 70 - 1.5 × 5 = 179.5 thousand dollars`.

### 7. API (`app/main.py`)
- empty or >1000-character question → **422** with a clear message
- LLM unreachable, rate-limited or invalid reply → **502** with the reason
- data files missing or unreadable → **503** on `/ask`, and `/health` reports the error

## Results
29 test questions in 5 categories, 4 runs. Final run: 25/29 automatic passes; see
[TEST_REPORT.md](TEST_REPORT.md) for what failed and why. Architecture:
[ARCHITECTURE.md](ARCHITECTURE.md). Use of AI tools: [AI_USAGE.md](AI_USAGE.md).

## Known limitations
- Prompt rules are followed most of the time, not always (e.g. the ridge question still
  doesn't name lasso).
- The free Groq plan has rate limits; under load `/ask` can return 502.
- Rules for tables and figure crops were written for this book's layout; another PDF
  would need checking.
- Test questions were written by the author and used during tuning (see TEST_REPORT).
