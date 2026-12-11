"""
Hybrid search over the chunks: embeddings in FAISS + BM25 keyword search.

Why both:
  - Embeddings find chunks with the same MEANING ("slow to scale" ~ "scales to big data: slow").
  - BM25 finds exact WORDS that embeddings often miss ("Table 3.5.1", "k-NN", "lasso").
The two ranked lists are combined with reciprocal rank fusion (RRF).
If the question names a table or figure ("Figure 7.1.1"), that chunk is always included.
"""
import json
import re
from pathlib import Path

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

CHUNKS = Path("data/chunks.jsonl")
INDEX = Path("data/index.faiss")
EMBED_MODEL = "BAAI/bge-small-en-v1.5"      # small (≈130 MB), runs on CPU, good English retrieval

STOPWORDS = set("""a an the of to in on for and or is are was were be by with as at it its this that
which what how why when does do did can could would should from into than then so if not no yes
about there their they them i you we he she our your my me""".split())
LABEL_RE = re.compile(r"\b(table|figure|fig\.?)\s*([a-z0-9]+\.\d+\.\d+)", re.I)


def tokenize(text):
    words = re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", text.lower())
    return [w for w in words if w not in STOPWORDS]


def load_chunks():
    if not CHUNKS.exists():
        raise FileNotFoundError("data/chunks.jsonl not found. Run scripts/build_chunks.py first.")
    return [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines() if line.strip()]


def get_embedder():
    from fastembed import TextEmbedding                   # imported here: slow to load
    return TextEmbedding(model_name=EMBED_MODEL)


def embed_passages(embedder, texts):
    vectors = np.array(list(embedder.passage_embed(texts)), dtype="float32")
    faiss.normalize_L2(vectors)                           # so inner product = cosine similarity
    return vectors


def embed_query(embedder, text):
    vector = np.array(list(embedder.query_embed([text])), dtype="float32")
    faiss.normalize_L2(vector)
    return vector


class Retriever:
    def __init__(self, embedder=None):
        self.chunks = load_chunks()
        if not INDEX.exists():
            raise FileNotFoundError("data/index.faiss not found. Run scripts/build_index.py first.")
        self.index = faiss.read_index(str(INDEX))
        if self.index.ntotal != len(self.chunks):
            raise RuntimeError("Index and chunks do not match. Run scripts/build_index.py again.")
        self.embedder = embedder or get_embedder()
        self.bm25 = BM25Okapi([tokenize(c["text"] + " " + c["section"]) for c in self.chunks])
        self.by_label = {c["label"].lower(): c for c in self.chunks if c["label"]}

    def search(self, question, k=8, pool=15):
        """Return the k best chunks, each with a 'score' (cosine similarity to the question)."""
        qvec = embed_query(self.embedder, question)
        sims, ids = self.index.search(qvec, len(self.chunks))
        cosine = {int(i): float(s) for i, s in zip(ids[0], sims[0])}
        dense_rank = [int(i) for i in ids[0][:pool]]

        bm25_scores = self.bm25.get_scores(tokenize(question))
        keyword_rank = [int(i) for i in np.argsort(-bm25_scores)[:pool] if bm25_scores[i] > 0]

        fused = {}                                        # reciprocal rank fusion
        for ranking in (dense_rank, keyword_rank):
            for rank, cid in enumerate(ranking):
                fused[cid] = fused.get(cid, 0.0) + 1.0 / (60 + rank)
        best = sorted(fused, key=fused.get, reverse=True)

        for kind, number in LABEL_RE.findall(question):   # "Table 3.5.1" named in the question
            kind = "figure" if kind.lower().startswith("fig") else "table"
            chunk = self.by_label.get(f"{kind} {number}".lower())
            if chunk:
                best = [chunk["id"]] + [b for b in best if b != chunk["id"]]

        return [{**self.chunks[cid], "score": round(cosine[cid], 3)} for cid in best[:k]]
