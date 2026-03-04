"""
models.py - Database Layer
==========================
Handles all SQLite operations for chat history management.

Architecture:
    [FastAPI app.py] <--> [models.py] <--> [chat_history.db SQLite file]
"""

import sqlite3
import logging
from datetime import datetime
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

# Database file path - single SQLite file on disk
DB_PATH = "chat_history.db"


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Enable column access by name
    return conn


def init_db():
    """Initialize the database schema."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create messages table for storing chat history
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Create index for faster conversation lookups
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_conversation_id 
        ON messages(conversation_id)
    ''')
    
    conn.commit()
    conn.close()
    logger.info(f"Database initialized at {DB_PATH}")


# Initialize database on module import
init_db()


def get_conversation_id(bot_id: str, user_id: str) -> str:
    return f"{bot_id}_{user_id}"


def save_message(bot_id: str, user_id: str, content: str, is_user: bool = True) -> str:
    """
    Save a message to the database.
    
    Args:
        bot_id: The bot identifier
        user_id: The user identifier
        content: The message content
        is_user: True if message is from user, False if from assistant
    
    Returns:
        The conversation_id
    """
    conversation_id = get_conversation_id(bot_id, user_id)
    role = "user" if is_user else "assistant"
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
        (conversation_id, role, content, datetime.now())
    )
    
    conn.commit()
    conn.close()
    
    logger.info(f"Saved {role} message to conversation {conversation_id}")
    return conversation_id


def get_conversation_history(
    bot_id: str, 
    user_id: str, 
    limit: Optional[int] = None
) -> List[Dict[str, str]]:

    conversation_id = get_conversation_id(bot_id, user_id)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if limit:
        # Get the last N messages
        cursor.execute(
            """SELECT role, content FROM messages 
               WHERE conversation_id = ? 
               ORDER BY created_at DESC 
               LIMIT ?""",
            (conversation_id, limit)
        )
        rows = cursor.fetchall()
        rows = list(reversed(rows))  # Reverse to get chronological order
    else:
        cursor.execute(
            """SELECT role, content FROM messages 
               WHERE conversation_id = ? 
               ORDER BY created_at ASC""",
            (conversation_id,)
        )
        rows = cursor.fetchall()
    
    conn.close()
    
    # Format for LLM: [{"role": "user", "content": "..."}, ...]
    messages = [{"role": row["role"], "content": row["content"]} for row in rows]
    
    logger.info(f"Retrieved {len(messages)} messages for conversation {conversation_id}")
    return messages


def clear_conversation(bot_id: str, user_id: str) -> bool:
    """
    Clear all messages for a specific conversation.
    
    Returns:
        True if successful
    """
    conversation_id = get_conversation_id(bot_id, user_id)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "DELETE FROM messages WHERE conversation_id = ?",
        (conversation_id,)
    )
    
    deleted_count = cursor.rowcount
    conn.commit()
    conn.close()
    
    logger.info(f"Cleared {deleted_count} messages from conversation {conversation_id}")
    return True


# Backward compatibility aliases
def update_chat_conversation(bot_id: str, user_id: str, message: str, is_request: bool = True):
    """Alias for save_message for backward compatibility."""
    return save_message(bot_id, user_id, message, is_user=is_request)


def get_conversation_messages_by_ids(bot_id: str, user_id: str) -> List[Dict[str, str]]:
    """Alias for get_conversation_history for backward compatibility."""
    return get_conversation_history(bot_id, user_id)