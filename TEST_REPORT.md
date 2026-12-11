# Test Report

## Test set
`tests/test_questions.json` — 29 questions, written by me, each with an expected answer
checked against the PDF, key phrases the answer must contain, and the PDF pages a correct
source should point to. Every calculation answer was computed in Python.

| Category | Questions | What it tests |
|---|---|---|
| text | 6 | definitions, examples, one false premise (T4: "why does k-means work well on rings?") |
| table | 6 | values that exist only in tables; Mr. X's "slow to scale" (A.1.1) and false premise "ridge sets weights to zero?" (3.5.1) |
| figure | 6 | facts only visible in figures; Mr. X's loan tree (7.1.1); a hard question about two curves (7.1.2) |
| calculation | 6 | house price, residual, precision/recall, sigmoid, Bayes, gradient-descent step |
| not_in_book | 5 | outside questions, including two traps the book only *mentions* (transformers, XGBoost) |

`tests/run_eval.py` sends every question to the running API. A question **passes
automatically** when every key-phrase group appears in the answer and at least one source
has an expected page; a not-in-book question passes when `sources` is empty. **I also read
every answer**, because the automatic check is rough (see below).

## Results over four runs

| Category | Run 1 | Run 2 | Run 3 | Final |
|---|---|---|---|---|
| text | 6/6 | 6/6* | 5/6 | **6/6** |
| table | 4/6 | 5/6 | 5/6 | **5/6** |
| figure | 5/6 | 5/6 | 5/6 | **4/6** |
| calculation | 6/6 | 5/6 | 4/6 | **5/6** |
| not_in_book | 5/5 | 5/5 | 5/5 | **5/5** |
| **total** | **26/29** | **26/29** | **24/29** | **25/29** |

\* Run 2 passed T4 automatically, but the answer was wrong (see mistake 2).

Changes between runs:
- **after run 1:** several calculations per answer (each computed in Python); rule to correct
  false premises; rule to use the book's wording; grader treats all dash/minus characters alike.
- **after run 2:** a worked example for the false-premise rule; top-8 instead of top-6 chunks;
  T4 test made strict; C3 accepts 0.3167.
- **after run 3:** numbers that are a sum/difference of two numbers in the question are allowed
  in calculations; C5 accepts 0.6786.

### Final run, read by hand

| Result | Questions |
|---|---|
| Correct | 24 |
| Partly correct | TB2 (correct "no", but doesn't name lasso), F6 (correct points, but doesn't say the curves never cross), C2 (correct working and result 23, but the sentence says "residual is 277") |
| Wrong refusal | C5 (said the book doesn't give it; passed in runs 1–3) |
| No answer (API error) | F1 (Groq rate limit, HTTP 502; passed in all three earlier runs) |

All 5 not-in-book questions were refused with empty sources in every run. In every run,
the source pages matched the expected pages for all answered questions.

## Mistakes, why they happened, and what I did

**1. The LLM did arithmetic itself (C3, run 1).** The answer to "precision and recall?" was
right, but had no `Working:` line: Python never ran. Cause: my answer format allowed only
*one* calculation, and this question needs two, so the model computed them itself.
Fix: a list of calculations, each with its own placeholder, and a rule that *any* arithmetic,
even one division, goes to Python. In the final run both values are computed in Python.

**2. A wrong answer that the grader passed (T4, run 2).** Asked why k-means works well on
concentric rings (false premise), the bot said k-means fails, then claimed a **kernel SVM**
solves it. Wrong: an SVM is a classifier, and the book's answer is DBSCAN. Cause: search
returned the exercise question and the SVM crescents figure, but not the DBSCAN text (p. 44)
or the "compact, round clusters" summary (p. 46), and the model filled the gap. My key
phrase ("not") still matched. Fix: top-8 chunks instead of 6, and a stricter test (must
mention DBSCAN/density/round/compact). Final run: correct, names DBSCAN.

**3. The safety check blocked a correct calculation (C3, run 3).** The model wrote
`95/(95+205)`, where 205 = 300 − 95 false alarms. My check that every number comes from the
question or the book blocked 205. The check worked as designed (it refused rather than
risk a wrong number) but was too strict. Fix: also allow sums and differences of two numbers
from the question. An invented number (tested with 999) is still blocked.

**4. A false premise only half corrected (TB2, all runs).** "Does ridge set weights to exactly
zero?" → "No", but the answer never says that lasso is the method that does. Adding a rule,
then a worked example, changed the form ("Instead, the book says…") but the model repeats the
ridge fact instead of naming lasso. Not fixed; a likely next step is retrieving the matching
row of the table and asking the model to name the other column.

**5. The grader was wrong in both directions.** It failed correct answers ("−1 to 1" written
with a Unicode minus in run 1; 0.6786 not in the accepted list in run 3) and passed a wrong
one (mistake 2) and a misleading one (C2, final: "residual is 277 … Result: 23"). This is
why I read every answer instead of trusting the number.

**Earlier mistake, from extraction (not a test question):** Gemini's first description of
Figure 7.1.2 said the entropy and Gini curves cross near p = 0.35 and 0.65. I compared it with
the image: they never cross. I corrected the description by hand.

## Limits of this evaluation
- **Tuned on the test set.** I changed the system after looking at failures in these same
  29 questions, so the score is optimistic, which is exactly the test-set mistake the book
  warns about in section 5.1. See the held-out questions below.
- **Small and self-written.** 29 questions written by someone who knows the book.
- **Variance.** Answers change between runs even at temperature 0 (C5 passed three times,
  then refused). A difference of 1–2 questions between runs can be noise.
- **Free API limits.** F1 failed because of a rate limit, not because of the answer.

## Held-out questions
Five questions I wrote **after** the last code change and asked once, without changing
anything afterwards.

| # | Category | Question | Expected (from the book) | Bot's answer | Correct? |
|---|---|---|---|---|---|
| H1 | text | In reinforcement learning, what is a policy? | The strategy the agent learns from rewards/penalties that maximises its total reward over time (p. 6) | A policy is the strategy that the agent learns to maximise its total reward over time. | Yes, source p. 6 |
| H2 | table | Which distance measure is typically used for documents and word embeddings? | Cosine (Table 6.1.1, p. 30) | Cosine distance is typically used for documents and word embeddings. | Yes, source p. 30 |
| H3 | figure | In the Gaussian densities figure, which curve peaks at x = 2, and what is its standard deviation? | Mean 2, standard deviation 0.7 (Figure 2.2.1, p. 12) | The green curve (μ = 2, σ = 0.7) peaks at x = 2, and its standard deviation is 0.7. | Yes, source p. 12 |
| H4 | calculation | In a logistic credit model, a feature has a weight of 1.2. By what factor does each one-unit increase multiply the odds? | e^1.2 ≈ 3.32 (p. 21) | Each one-unit increase multiplies the odds by 3.3201. Working: exp(1.2) = 3.3201 times | Yes, computed in Python |
| H5 | not in book | What is SMOTE and how does it fix class imbalance? | Not in the book; empty sources | The book does not cover SMOTE. | Yes, refused, no sources |

**Result: 5/5 correct** on questions the system was never tuned on. This suggests the tuning did not just fit the 29 test questions, though 5 questions is too few to give an accuracy figure.

## Speed
Answers took 3–30 s (most 10–20 s), almost all of it waiting for the free Groq API.
Search itself takes well under a second.
