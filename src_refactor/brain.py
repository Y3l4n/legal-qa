"""
brain.py - LLM Processing Layer
================================
Handles all AI/LLM operations: intent detection, routing, response generation,
and confidence-based fallback to Google Search.

Architecture:
    [FastAPI] --> [brain.py] --> [Router/Threshold Check]
                                    |--> (High Confidence) --> [Vector DB] (Land Law)
                                    |--> (Low Confidence)  --> [Google Search] (General Law)
"""

import logging
from typing import List, Dict, Optional, Any

from google import genai
from google.genai import types

import config
from search_document.new.search import qdrant_search as qdrant

logger = logging.getLogger(__name__)
client = genai.Client(api_key=config.GEMINI_API_KEY)


def _build_gemini_contents(messages: List[Dict[str, str]]) -> List[types.Content]:
    """Helper to convert chat history dicts to Gemini Content objects."""
    contents = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        
        # Map 'assistant' to 'model' for Gemini API
        if role == "assistant":
            api_role = "model"
        elif role == "system":
            continue  # System instructions are handled separately in Config
        else:
            api_role = "user"
            
        contents.append(types.Content(
            role=api_role,
            parts=[types.Part.from_text(text=content)]
        ))
    return contents


def gemini_chat_complete(
    messages: List[Dict[str, str]], 
    model: str = config.GEMINI_MODEL,
    tools: Optional[List[types.Tool]] = None,
    raw: bool = False
):
    """
    Unified wrapper for sending messages to Gemini.
    """
    system_instruction = next((m["content"] for m in messages if m["role"] == "system"), None)
    contents = _build_gemini_contents(messages)
    
    config_obj = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=tools,
        response_modalities=["TEXT"]
    )
    
    try:
        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=config_obj
        )
        if raw:
            return response
        return response.text
    except Exception as e:
        logger.error(f"Gemini API Error: {e}")
        return "Xin lỗi, hệ thống đang gặp sự cố kết nối. Vui lòng thử lại sau."


def detect_route(history: List[Dict[str, str]], message: str) -> str:
    """Classify intent: 'legal' vs 'chitchat'."""
    prompt = f"""
    Classify the user intent based on the history and latest message.
    
    1. "legal" - Questions about laws, regulations, administrative procedures, penalties.
    2. "chitchat" - Greetings, personal questions, small talk.
    
    Chat History: {history[-3:]} (Last 3 messages)
    Latest Message: {message}

    Respond ONLY with "legal" or "chitchat".
    """
    
    messages = [
        {"role": "system", "content": "You classify user queries. Respond only 'legal' or 'chitchat'."},
        {"role": "user", "content": prompt}
    ]
    
    result = gemini_chat_complete(messages).strip().lower()
    logger.info(f"Route detected: {result}")
    
    return "legal" if "legal" in result else "chitchat"


def detect_user_intent(history: List[Dict[str, str]], message: str) -> str:
    """Rewrite query as a standalone Vietnamese question for better search."""
    # Only use recent history to avoid context pollution
    recent_history = history[-5:]
    
    prompt = f"""
    Rewrite the user's latest query as a standalone, clear question in Vietnamese.
    Include necessary context from the history if the query is vague (e.g., "what about that?").
    If the query is already clear, output it as is.
    
    History: {recent_history}
    Original Query: {message}
    
    Rewritten Question:
    """
    
    messages = [
        {"role": "user", "content": prompt}
    ]
    
    result = gemini_chat_complete(messages).strip()
    logger.info(f"Rewritten intent: {result}")
    return result

def format_doc_prompt(search_results: List[Dict]) -> str:
    """Format retrieved documents with strict citation rules."""
    if not search_results:
        return ""

    doc_prompt = "Dưới đây là các nguồn liên quan:\n\n"
    
    for result in search_results:
        meta = result.get('metadata', {})
        text = result.get('text', '').strip()
        
        # Construct Citation
        citation_parts = []
        if meta.get('article_ids'): citation_parts.append(f"Điều {meta['article_ids']}")
        if meta.get('doc'): citation_parts.append(meta['doc'])
        citation = ", ".join(citation_parts)
        
        doc_prompt += f"--- Nguồn: {citation} ---\n{text}\n\n"

    doc_prompt += (
        "\n**Yêu cầu bắt buộc:**\n"
        "1. Trả lời dựa trên các tài liệu trên.\n"
        "2. Phải trích dẫn cụ thể (ví dụ: 'Theo Điều 95 Luật Đất đai...').\n"
        "3. Nếu tài liệu không đủ thông tin để trả lời, hãy nói không biết."
    )
    return doc_prompt


LEGAL_SYSTEM_PROMPT = """
Bạn là trợ lý luật sư chuyên về Luật Đất đai Việt Nam.
Nhiệm vụ: Giải đáp thắc mắc pháp lý dựa trên tài liệu được cung cấp.
Phong cách: Chuyên nghiệp, chính xác, ngắn gọn, dễ hiểu.
"""

def generate_local_rag_response(
    history: List[Dict[str, str]], 
    question: str, 
    top_docs: List[Dict]
) -> str:
    """Strategy A: Answer using Local Vector DB (Land Law)."""
    
    doc_context = format_doc_prompt(top_docs)
    
    messages = [
        {"role": "system", "content": LEGAL_SYSTEM_PROMPT},
        *history,
        {"role": "user", "content": doc_context},
        {"role": "user", "content": question}
    ]
    
    return gemini_chat_complete(messages)


def generate_google_search_response(
    history: List[Dict[str, str]], 
    question: str
) -> str:
    """
    Strategy B: Answer using Gemini Grounding with Google Search.
    Used when local documents are irrelevant.
    """
    logger.info("Không tìm được tài liệu liên quan. Đổi qua Google Search.")
    
    # Configure the Google Search Tool
    google_search_tool = types.Tool(
        google_search=types.GoogleSearch()
    )
    
    # We strip the system prompt to let Gemini act as a general helpful assistant
    # but verify it stays within legal context via a user prompt wrapper
    search_prompt = f"""
    Hãy tìm kiếm thông tin pháp luật Việt Nam hiện hành để trả lời câu hỏi sau.
    Trích dẫn nguồn luật cụ thể (Nghị định, Thông tư, Luật nào).
    
    Câu hỏi: {question}
    """
    
    messages = [
        *history,
        {"role": "user", "content": search_prompt}
    ]
    
    return gemini_chat_complete(messages, tools=[google_search_tool])


def generate_chitchat_response(question: str) -> str:
    """Strategy C: Simple conversation."""
    messages = [
        {"role": "system", "content": "Bạn là trợ lý ảo thân thiện."},
        {"role": "user", "content": question}
    ]
    return gemini_chat_complete(messages)


def process_legal_query(
    history: List[Dict[str, str]],
    question: str,
    top_k: int = 10,
    relevance_threshold: float = 0.35,
    rerank: bool = True,
    rerank_score_weight: float = 0.5,
    score_weight: float = 0.5
) -> tuple:

    # 1. Intent Rewrite
    user_intent = detect_user_intent(history, question)

    # 2. Search + Rerank
    top_docs = qdrant.search_with_rerank(query=user_intent, top_k=top_k, rerank=rerank)

    if not top_docs:
        logger.warning("No docs found in Vector DB. Fallback to Google.")
        return generate_google_search_response(history, question), None, "google_search"

    # 3. Confidence Check - use rerank_score if available, else score
    if rerank:
        best_score = rerank_score_weight * top_docs[0].get('rerank_score', 0.0) + score_weight * top_docs[0].get('score', 0.0)
    else:
        best_score = top_docs[0].get('score', 0.0)
    logger.info(f"Top Document Score: {best_score} (Threshold: {relevance_threshold})")

    if best_score < relevance_threshold:
        logger.warning(f"Score {best_score} < {relevance_threshold}. Topic likely outside Land Law DB.")
        return generate_google_search_response(history, question), None, "google_search"

    # 4. Local RAG Generation
    logger.info("High confidence in local docs. Using RAG.")
    response = generate_local_rag_response(history, question, top_docs)
    return response, top_docs, "vector_db"