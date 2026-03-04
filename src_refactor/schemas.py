from pydantic import BaseModel
from typing import Optional, List, Any


class ChatRequest(BaseModel):
    """Request schema for /chat/complete."""
    bot_id: Optional[str] = "botLegal"
    user_id: str
    user_message: str


class RetrievedChunk(BaseModel):
    """A retrieved document chunk with metadata."""
    text: str
    doc: Optional[str] = None
    chapter: Optional[str] = None
    section: Optional[str] = None
    article_ids: Optional[Any] = None
    score: Optional[float] = None
    rerank_score: Optional[float] = None


class ChatResponse(BaseModel):
    response: str
    retrieved_chunks: Optional[List[RetrievedChunk]] = None
    source: Optional[str] = None  # "vector_db" or "google_search"


class RetrievalRequest(BaseModel):
    query: str
    top_k: int
    rerank: bool = True
