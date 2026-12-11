# AI Usage

## Tools I used
- **Claude (Anthropic):** planning, explaining concepts I did not know (RAG, embeddings, BM25, FAISS), writing most of the code, writing test questions with me, and drafting the documentation.
- **Gemini (`gemini-3.5-flash-lite`):** describing the 18 figures (part of the system).
- **Groq `openai/gpt-oss-120b`:** the language model that answers questions (part of the system).

## Who did what
I started this task with no experience in building RAG systems, so I used Claude heavily and learned each step as we went: build a small piece, run it myself, read the output, then write down in my own words what it does (`NOTES.md`).

**Mostly written by AI (Claude):** `extract.py`, `describe_figures.py`, `build_chunks.py`, `build_index.py`, everything in `app/`, `run_eval.py`, and first drafts of README, ARCHITECTURE and TEST_REPORT.

**Done or changed by me:**
- Ran every script on my machine and inspected the output (page dumps, `extracted.json`, every figure crop).
- Checked all 18 figure descriptions against the images and corrected the wrong ones by hand.
- Wrote `NOTES.md` on what extraction does to tables, figures and formulas.
- Set up the repo, `.env` handling and the models; found that two model names in the code were no longer available and chose replacements.
- Ran the evaluation four times, read every answer, and questioned whether the score meant anything. That led to finding a wrong answer the grader passed (T4) and to the held-out questions.
- Wrote the five held-out questions and their expected answers myself.

## One AI suggestion I did not accept
The bonus features (a web page and Docker) were suggested at the start. I decided against them and spent the time on testing and on reading every answer, because a working, honestly tested core mattered more than extras.

## Mistakes the AI made and how I found them
1. **Gemini described Figure 7.1.2 wrongly.** It said the entropy and Gini curves cross near p = 0.35 and 0.65. I compared it with the image: they never cross, they only meet at p = 0, 0.5 and 1. I rewrote the description.
2. **Claude used model names that no longer exist.** `describe_figures.py` defaulted to `gemini-2.5-flash`; running it gave a 404 "no longer available to new users". I switched to `gemini-3.5-flash-lite`. The Groq default (`llama-3.3-70b-versatile`) was not in my account's model list either, so I listed the available models and chose `openai/gpt-oss-120b`.
3. **The answering model gave a wrong answer that our test passed.** In run 2, T4 said a kernel SVM solves the rings problem. I only caught it by reading the answers, not from the score (details in TEST_REPORT, mistake 2).
4. **Claude's first answer format let the LLM do arithmetic itself** (one calculation only). I noticed the precision/recall answer had no "Working:" line, meaning Python never ran.

## Mistakes I made
- I put my API key in `.env.example` and then directly into the code instead of `.env`. I caught it before committing, moved the key to `.env` (ignored by Git), and created a new key because the old one had been shown in screenshots.

## Timeline

### 7 Dec 2026
- Used Claude to read the task, make a plan, and check the plan against the requirements.
- Claude wrote `scripts/inspect_pdf.py`. I ran it and read the output for pages 18, 33, 47.

### 8 Dec 2026
- Claude wrote `extract.py`; I ran it and checked all 18 figure crops by eye.
- Used Gemini (gemini-3.5-flash-lite) to describe the 18 figures. Claude wrote `describe_figures.py`.
- AI mistake: Gemini said the Entropy and Gini curves in Figure 7.1.2 cross near p = 0.35 and 0.65. I checked the image and they never cross. I fixed the description by hand.
- AI mistake: Claude's script used the model "gemini-2.5-flash", which is no longer available. I found it from the 404 error and switched to gemini-3.5-flash-lite through `.env`.

### 10 Dec 2026
- Claude wrote the chunker, search index, answer pipeline, calculator, API and 29 test questions; I ran them on a second machine.
- Chose the Groq model from my account's model list.
- Ran the evaluation (run 1: 26/29, run 2: 26/29) and reviewed every answer with Claude; found the C3 arithmetic problem and the wrong T4 answer.

### 11 Dec 2026
- Runs 3 and 4 (24/29, 25/29), then froze the code.
- Asked how we can trust self-written tests at all; this led to writing held-out questions after the last code change.
- Claude drafted README, ARCHITECTURE and TEST_REPORT; I edited them by filling in the held-out results and personalized it for me.