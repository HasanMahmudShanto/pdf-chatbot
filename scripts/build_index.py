"""
Step 5: turn every chunk into an embedding and save them in a FAISS index.

Reads   data/chunks.jsonl
Writes  data/index.faiss

The first run downloads the embedding model (about 130 MB), later runs use the saved copy.
Run:  python scripts/build_index.py
"""
import sys
import time
from pathlib import Path

import faiss

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so "app" can be imported
from app.retriever import INDEX, EMBED_MODEL, embed_passages, get_embedder, load_chunks  # noqa: E402


def main():
    chunks = load_chunks()
    start = time.time()
    embedder = get_embedder()
    vectors = embed_passages(embedder, [c["text"] for c in chunks])
    index = faiss.IndexFlatIP(vectors.shape[1])      # exact search; 132 vectors is tiny
    index.add(vectors)
    faiss.write_index(index, str(INDEX))
    print(f"{index.ntotal} chunks embedded with {EMBED_MODEL} "
          f"({vectors.shape[1]} numbers each) in {time.time() - start:.0f}s -> {INDEX}")


if __name__ == "__main__":
    main()
