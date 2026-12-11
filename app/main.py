"""
FastAPI app.

  POST /ask     {"question": "..."}  ->  {"answer": "...", "sources": [...]}
  GET  /health  is the book loaded?

Run:  uvicorn app.main:app --reload
Then open http://localhost:8000/docs to try it in the browser.
"""
from contextlib import asynccontextmanager
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

load_dotenv()

from app.rag import RAG, LLMError  # noqa: E402  (after load_dotenv, so settings are read)
from app.retriever import Retriever  # noqa: E402

state = {"rag": None, "error": None}


@asynccontextmanager
async def lifespan(app):
    try:                                    # load chunks, index and embedding model once
        state["rag"] = RAG(Retriever())
    except Exception as e:                  # missing or unreadable data files
        state["error"] = str(e)
    yield


app = FastAPI(title="Machine Learning Essentials chatbot", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(..., examples=["Does ridge regression set weights to exactly zero?"])

    @field_validator("question")
    @classmethod
    def check_question(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("question must not be empty")
        if len(value) > 1000:
            raise ValueError("question is too long (max 1000 characters)")
        return value


class Source(BaseModel):
    section: str
    page: int
    type: Literal["text", "table", "figure", "formula"]
    label: str = ""


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]


@app.get("/health")
def health():
    if state["error"]:
        return {"status": "error", "detail": state["error"]}
    return {"status": "ok", "chunks": len(state["rag"].retriever.chunks)}


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest):
    if state["rag"] is None:
        raise HTTPException(status_code=503, detail=f"The book could not be loaded: {state['error']}")
    try:
        return state["rag"].ask(request.question)
    except LLMError as e:
        raise HTTPException(status_code=502, detail=str(e))
