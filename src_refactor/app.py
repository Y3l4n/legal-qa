"""
app.py - FastAPI Backend Server
================================
Simple API server that orchestrates the chat flow.

Architecture:
    [Streamlit UI] --(POST)--> [FastAPI] --> [brain.py] --> [Qdrant/Gemini]
                                   |
                              [SQLite DB]
"""

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .utils import setup_logging
from .models import save_message, get_conversation_history, clear_conversation
from .schemas import ChatRequest, ChatResponse, RetrievedChunk, RetrievalRequest
from .brain import detect_route, process_legal_query, generate_chitchat_response, qdrant

# Setup
setup_logging()
logger = logging.getLogger(__name__)


app = FastAPI(
    title="Legal Chatbot API",
    description="Vietnamese Legal Assistant powered by RAG",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    """Health check."""
    return {"status": "ok", "message": "Legal Chatbot API is running"}


@app.post("/chat/complete", response_model=ChatResponse)
async def chat_complete(request: ChatRequest):
    """
    Main chat endpoint.
    
    Flow:
    1. Save user message
    2. Load history
    3. Route (legal vs chitchat)
    4. Process with brain.py
    5. Save & return response
    """
    bot_id = request.bot_id
    user_id = request.user_id
    question = request.user_message
    
    logger.info(f"User {user_id}: {question[:50]}...")
    
    try:
        # 1. Save user message
        save_message(bot_id, user_id, question, is_user=True)
        
        # 2. Get history (last 5 messages, excluding the one we just saved)
        full_history = get_conversation_history(bot_id, user_id, limit=10)
        history = full_history[:-1][-5:]
        
        # 3. Route query
        route = detect_route(history, question)
        logger.info(f"Route: {route}")
        
        retrieved_chunks = None
        source = None
        
        if route == "chitchat":
            response_text = generate_chitchat_response(question)
            source = "llm"
        else:
            # 4. Process legal query using brain.py
            response_text, top_docs, source = process_legal_query(
                history=history,
                question=question
            )
            
            # Convert docs to schema
            if top_docs:
                retrieved_chunks = [
                    RetrievedChunk(
                        text=doc.get('text', ''),
                        doc=doc.get('metadata', {}).get('doc'),
                        chapter=doc.get('metadata', {}).get('chapter'),
                        section=doc.get('metadata', {}).get('section'),
                        article_ids=doc.get('metadata', {}).get('article_ids'),
                        score=doc.get('score'),
                        rerank_score=doc.get('rerank_score')
                    )
                    for doc in top_docs
                ]
        
        # 5. Save response
        save_message(bot_id, user_id, response_text, is_user=False)
        
        return ChatResponse(
            response=response_text,
            retrieved_chunks=retrieved_chunks,
            source=source
        )
        
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/retrieval")
async def retrieval(request: RetrievalRequest):
    """Direct retrieval endpoint for testing."""
    try:
        results = qdrant.search_with_rerank(
            query=request.query, 
            top_k=request.top_k, 
            rerank=request.rerank
        )
        return {"results": results}
    except Exception as e:
        logger.error(f"Retrieval error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/chat/clear/{bot_id}/{user_id}")
async def clear_chat(bot_id: str, user_id: str):
    """Clear chat history."""
    try:
        clear_conversation(bot_id, user_id)
        return {"status": "ok", "message": "Chat history cleared"}
    except Exception as e:
        logger.error(f"Error clearing chat: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)