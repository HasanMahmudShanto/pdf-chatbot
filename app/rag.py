"""
Question -> answer.

1. Search: find the best chunks (retriever.py).
2. Ask the LLM to answer ONLY from those chunks, as JSON:
     in_book, answer, used_chunks, calculation
3. If there is a calculation, Python does the arithmetic (calculator.py), not the LLM.
4. Sources are built from the chunks' own metadata, so the LLM cannot invent a page number.
"""
import json
import os

from app.calculator import CalculationError, check_numbers, evaluate, format_number

NOT_IN_BOOK = "I don't know. The book does not cover this, so I can't answer it from the book."
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY", "0.35"))   # below this, nothing in the book is close

SYSTEM_PROMPT = """You answer questions about the textbook "Machine Learning Essentials".
You are given numbered excerpts from the book. Follow these rules strictly:

1. Use ONLY the excerpts. Never use your own knowledge, even if you know the answer.
2. If the excerpts do not contain the answer, set "in_book" to false.
3. If the question assumes something the book contradicts, say clearly what the book
   really says (this counts as "in_book": true).
4. Tables are given as markdown and row by row: read each value from its row AND column.
   Figures are given as a checked text description: use it like text.
5. Calculations: NEVER do arithmetic yourself, not even one division or a percentage.
   Choose the formula, model or worked example from the book, then put each number you need
   in "calculations" as an arithmetic expression, using only numbers from the question or the
   excerpts, the operators + - * / ** and brackets, and exp(), log(), sqrt().
   In "answer", write {r1}, {r2}, ... where the computed numbers go, and name the formula or
   model you used. Give "unit" in plain words (e.g. "thousand dollars", "%").
6. If the answer is "no", or the question assumes something false, add a sentence that starts
   with "Instead, the book says" and gives the correct fact.
   Example: Q "Does k-NN work without feature scaling?" ->
   "No. Instead, the book says k-NN needs feature scaling; Naive Bayes is the one that does not."
7. Use the book's own wording. Do not add explanations or reasons that are not in the excerpts.
8. "used_chunks" lists the ids (numbers) of the excerpts your answer actually relies on.
9. Be short and direct: 1-4 sentences.

Reply with JSON only:
{"in_book": true or false,
 "answer": "...",
 "used_chunks": [ids],
 "calculations": [] or [{"expression": "...", "unit": "..."}, ...]}"""


class LLMError(RuntimeError):
    pass


def format_context(chunks):
    parts = []
    for c in chunks:
        label = f", {c['label']}" if c["label"] else ""
        parts.append(f"[{c['id']}] ({c['type']}{label}, section {c['section']}, page {c['page']})\n{c['text']}")
    return "\n\n".join(parts)


def call_groq(system, user):
    from groq import Groq
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise LLMError("GROQ_API_KEY is missing. Add it to your .env file.")
    client = Groq(api_key=api_key, timeout=30, max_retries=2)
    try:
        response = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0,
            response_format={"type": "json_object"},
        )
    except Exception as e:                               # network error, rate limit, bad key, ...
        raise LLMError(f"The language model could not be reached: {e}") from e
    return response.choices[0].message.content


def source_of(chunk):
    return {"section": chunk["section"], "page": chunk["page"],
            "type": chunk["type"], "label": chunk["label"]}


class RAG:
    def __init__(self, retriever, llm=call_groq):
        self.retriever = retriever
        self.llm = llm

    def ask(self, question):
        chunks = self.retriever.search(question)
        if not chunks or chunks[0]["score"] < MIN_SIMILARITY:
            return {"answer": NOT_IN_BOOK, "sources": []}

        user = f"Excerpts:\n\n{format_context(chunks)}\n\nQuestion: {question}"
        raw = self.llm(SYSTEM_PROMPT, user)
        try:
            reply = json.loads(raw)
        except (json.JSONDecodeError, TypeError) as e:
            raise LLMError(f"The language model did not return valid JSON: {str(raw)[:200]}") from e

        if not reply.get("in_book"):
            return {"answer": reply.get("answer") or NOT_IN_BOOK, "sources": []}

        answer = str(reply.get("answer", "")).strip()
        calcs = reply.get("calculations") or []
        if isinstance(reply.get("calculation"), dict):          # older single-calculation format
            calcs = [reply["calculation"]]
        workings = []
        for n, calc in enumerate(calcs, start=1):
            expression = str(calc.get("expression", "")).strip()
            if not expression:
                continue
            placeholder = "{r%d}" % n
            try:
                check_numbers(expression, format_context(chunks), question)
                result = format_number(evaluate(expression))
                unit = f" {calc['unit']}" if calc.get("unit") else ""
                workings.append(f"{expression.replace('*', ' × ')} = {result}{unit}")
            except CalculationError as e:
                result = "?"
                workings.append(f"could not calculate {expression} safely: {e}")
            if placeholder in answer:
                answer = answer.replace(placeholder, result)
            elif n == 1 and "{result}" in answer:
                answer = answer.replace("{result}", result)
            elif result not in answer:                     # model wrote no placeholder
                answer += f" Result: {result}."
        if workings:
            answer += "\nWorking: " + "; ".join(workings)

        by_id = {c["id"]: c for c in chunks}
        used = [by_id[i] for i in reply.get("used_chunks", []) if isinstance(i, int) and i in by_id]
        if not used:                                     # model forgot to say: fall back to the top chunk
            used = chunks[:1]
        sources = []
        for c in used:
            s = source_of(c)
            if s not in sources:
                sources.append(s)
        return {"answer": answer, "sources": sources}
