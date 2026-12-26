"""AI book chat schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class Citation(BaseModel):
    chapter_id: Optional[int] = None
    chapter_title: Optional[str] = None
    page: Optional[int] = None
    snippet: str = ""


class ChatAskRequest(BaseModel):
    book_id: int
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[int] = None
    chapter_id: Optional[int] = None  # focus retrieval on one chapter


class ExplainSelectionRequest(BaseModel):
    book_id: int
    selected_text: str = Field(min_length=1, max_length=8000)
    action: str = Field(default="explain")
    # explain | simplify | examples | translate | summarize
    chapter_id: Optional[int] = None
    target_language: Optional[str] = None


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    citations: List[Citation] = []
    source: Optional[str] = None
    is_mock: bool = False
    model: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatConversationOut(BaseModel):
    id: int
    book_id: int
    title: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    message_count: int = 0

    model_config = {"from_attributes": True}


class ChatAnswer(BaseModel):
    id: int
    role: str
    content: str
    citations: List[Citation] = []
    source: Optional[str] = None
    is_mock: bool = False
    model: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatAskResponse(BaseModel):
    conversation_id: int
    message: ChatAnswer
