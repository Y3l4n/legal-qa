"""
chat_interface.py - Streamlit Frontend
=======================================
Simple chat interface that communicates with the FastAPI backend.

Architecture:
    [User] -> [Streamlit UI] --(HTTP POST)--> [FastAPI Server]
"""

import time
import logging
from typing import List, Dict, Any

import requests
import streamlit as st

API_BASE_URL = "http://127.0.0.1:8002"
BOT_ID = "botLegal"
USER_ID = "1"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def send_message(user_message: str) -> Dict[str, Any]:
    """Send a message to the backend and wait for the response."""
    url = f"{API_BASE_URL}/chat/complete"
    
    payload = {
        "user_message": user_message,
        "user_id": USER_ID,
        "bot_id": BOT_ID,
    }
    
    try:
        response = requests.post(url, json=payload, timeout=120)
        
        if response.status_code != 200:
            logger.error(f"API error: {response.status_code} - {response.text}")
            raise Exception(f"API error: {response.text}")
        
        return response.json()
        
    except requests.exceptions.Timeout:
        raise Exception("Request timed out. Please try again.")
    except requests.exceptions.ConnectionError:
        raise Exception("Cannot connect to server. Make sure the backend is running.")


def clear_chat_history() -> bool:
    """Clear the chat history on the backend."""
    url = f"{API_BASE_URL}/chat/clear/{BOT_ID}/{USER_ID}"
    try:
        response = requests.delete(url, timeout=10)
        return response.status_code == 200
    except Exception as e:
        logger.error(f"Failed to clear chat: {e}")
        return False


def response_generator(response_text: str):
    """Generator that yields response text for streaming effect."""
    for paragraph in response_text.split("\n\n"):
        for line in paragraph.split("\n"):
            for word in line.split(" "):
                yield word + " "
                time.sleep(0.02)
            yield "\n"
        yield "\n"


def format_article_ids(article_ids) -> str:
    """Format article IDs for display."""
    if not article_ids:
        return ""
    if isinstance(article_ids, list):
        return ", ".join(article_ids)
    return str(article_ids)


def display_retrieved_chunks(chunks: List[Dict]):
    """
    Display retrieved document chunks in a beautiful format.
    
    Args:
        chunks: List of chunk dicts with text, doc, chapter, section, article_ids
    """
    if not chunks:
        return
    
    st.markdown("---")
    st.markdown("### 📚 Nguồn tham khảo")
    st.markdown("*Các văn bản pháp luật được sử dụng để trả lời câu hỏi:*")
    
    for i, chunk in enumerate(chunks, 1):
        # Build the header with metadata
        doc_name = chunk.get('doc', 'Văn bản pháp luật')
        chapter = chunk.get('chapter', '')
        section = chunk.get('section', '')
        article_ids = format_article_ids(chunk.get('article_ids'))
        
        # Create expander title
        if article_ids:
            title = f"📄 Nguồn {i}: {article_ids}"
        elif chapter:
            title = f"📄 Nguồn {i}: {chapter}"
        else:
            title = f"📄 Nguồn {i}"
        
        with st.expander(title, expanded=False):
            # Metadata section
            st.markdown("**📋 Thông tin văn bản:**")
            
            col1, col2 = st.columns(2)
            
            with col1:
                if doc_name:
                    st.markdown(f"**Văn bản:** {doc_name}")
                if chapter:
                    st.markdown(f"**Chương:** {chapter}")
            
            with col2:
                if section:
                    st.markdown(f"**Mục:** {section}")
                if article_ids:
                    st.markdown(f"**Điều:** {article_ids}")
            
            # Scores (if available)
            score = chunk.get('score')
            rerank_score = chunk.get('rerank_score')
            if score or rerank_score:
                score_text = []
                if score:
                    score_text.append(f"Điểm tìm kiếm: {score:.4f}")
                if rerank_score:
                    score_text.append(f"Điểm xếp hạng: {rerank_score:.4f}")
                st.caption(" | ".join(score_text))
            
            st.markdown("---")
            
            # Document content
            st.markdown("**📝 Nội dung:**")
            text = chunk.get('text', '')
            # Limit text display for very long chunks
            if len(text) > 1500:
                st.markdown(text[:1500] + "...")
                if st.button(f"Xem thêm", key=f"expand_{i}"):
                    st.markdown(text)
            else:
                st.markdown(text)

# Page config
st.set_page_config(
    page_title="Legal Assistant",
    page_icon="⚖️",
    layout="wide"  # Changed to wide for better chunk display
)

# Title
st.title("⚖️ Vietnamese Legal Assistant")
st.markdown("Ask questions about Vietnamese law and regulations.")

# Sidebar
with st.sidebar:
    st.header("⚙️ Settings")
    
    if st.button("🗑️ Clear Chat History"):
        if clear_chat_history():
            st.session_state.messages = []
            st.session_state.last_chunks = None
            st.success("Chat history cleared!")
            st.rerun()
        else:
            st.error("Failed to clear chat history")
    
    st.markdown("---")
    
    # Toggle for showing retrieved chunks
    show_chunks = st.checkbox("📚 Show Retrieved Documents", value=True)
    
    st.markdown("---")
    st.markdown("**About**")
    st.markdown("""
    This chatbot uses:
    - 🔍 Vector search (Qdrant)
    - 🤖 Gemini AI
    - 📚 Vietnamese legal documents
    
    The system automatically falls back to
    Google Search when local documents
    don't have relevant information.
    """)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_chunks" not in st.session_state:
    st.session_state.last_chunks = None

# Main chat area
chat_container = st.container()

with chat_container:
    # Display chat history
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

# Chat input
if prompt := st.chat_input("Nhập câu hỏi về pháp luật Việt Nam..."):
    # Add user message to chat history
    st.session_state.messages.append({"role": "user", "content": prompt})
    
    # Display user message
    with st.chat_message("user"):
        st.markdown(prompt)
    
    # Display assistant response
    with st.chat_message("assistant"):
        with st.spinner("🔍 Đang tìm kiếm và xử lý..."):
            try:
                result = send_message(prompt)
                response_text = result.get("response", "No response received")
                retrieved_chunks = result.get("retrieved_chunks", [])
                source = result.get("source", "unknown")
                
                # Store chunks for display
                st.session_state.last_chunks = retrieved_chunks
                
                # Show source indicator
                if source == "google_search":
                    st.caption("🌐 Nguồn: Tìm kiếm Google")
                elif source == "vector_db":
                    st.caption("📚 Nguồn: Cơ sở dữ liệu pháp luật")
                
                # Stream the response
                response = st.write_stream(response_generator(response_text))
                
            except Exception as e:
                response = f"Error: {str(e)}"
                st.error(response)
                st.session_state.last_chunks = None
    
    # Add assistant response to chat history
    st.session_state.messages.append({"role": "assistant", "content": response})

# Display retrieved chunks if available and enabled
if show_chunks and st.session_state.last_chunks:
    display_retrieved_chunks(st.session_state.last_chunks)
