"""
Ask every test question to the running API and score the answers.

Start the server first:   uvicorn app.main:app
Then in a second terminal: python tests/run_eval.py

A question PASSES when:
  - in-book questions: every "must_include" group has at least one of its phrases in the answer
    (case-insensitive), AND at least one source has one of the expected pages
  - not_in_book questions: sources are empty

Writes tests/results.json (full answers) and prints a summary table for TEST_REPORT.md.
Automatic checks are rough: read the answers yourself too.
"""
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "http://localhost:8000/ask"
QUESTIONS = Path("tests/test_questions.json")
RESULTS = Path("tests/results.json")


def ask(question):
    body = json.dumps({"question": question}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"answer": f"HTTP {e.code}: {e.read().decode('utf-8')[:200]}", "sources": [], "error": True}


def normalise(text):
    """Lowercase and make all dash/minus/space characters the same, so "−1" matches "-1"."""
    for dash in "−–—‐‑‒":
        text = text.replace(dash, "-")
    for space in "\u00a0\u202f\u2009":
        text = text.replace(space, " ")
    return text.lower()


def score(test, reply):
    answer = normalise(reply.get("answer", ""))
    sources = reply.get("sources", [])
    if reply.get("error"):
        return False, "API error"
    if test["category"] == "not_in_book":
        return (not sources), ("ok" if not sources else "gave sources for a question not in the book")
    missing = [g for g in test["must_include"] if not any(normalise(p) in answer for p in g)]
    pages = {s["page"] for s in sources}
    page_ok = not test["pages"] or bool(pages & set(test["pages"]))
    if missing:
        return False, f"answer is missing: {missing[0]}"
    if not page_ok:
        return False, f"wrong pages: got {sorted(pages)}, expected one of {test['pages']}"
    return True, "ok"


def main():
    tests = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    results = []
    for t in tests:
        start = time.time()
        reply = ask(t["question"])
        seconds = round(time.time() - start, 1)
        passed, reason = score(t, reply)
        results.append({**t, "answer": reply.get("answer"), "sources": reply.get("sources"),
                        "passed": passed, "reason": reason, "seconds": seconds})
        print(f"{'PASS' if passed else 'FAIL'}  {t['id']:4} {seconds:5}s  {reason}")
        time.sleep(1)                                   # be gentle with the free LLM plan

    RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n| Category | Passed | Total |\n|---|---|---|")
    for cat in ["text", "table", "figure", "calculation", "not_in_book"]:
        rows = [r for r in results if r["category"] == cat]
        print(f"| {cat} | {sum(r['passed'] for r in rows)} | {len(rows)} |")
    print(f"| **all** | **{sum(r['passed'] for r in results)}** | **{len(results)}** |")
    print(f"\nFull answers saved in {RESULTS}")


if __name__ == "__main__":
    main()
