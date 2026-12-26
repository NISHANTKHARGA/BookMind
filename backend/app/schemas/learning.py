"""Quiz and flashcard schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class QuizGenerateRequest(BaseModel):
    book_id: int
    chapter_id: Optional[int] = None
    scope: str = Field(default="chapter", pattern="^(book|chapter|section)$")
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    question_count: int = Field(default=10, ge=3, le=30)


class QuizQuestionOut(BaseModel):
    id: int
    position: int
    question_type: str
    question: str
    options: List[str] = []
    concept: Optional[str] = None
    source_page: Optional[int] = None

    model_config = {"from_attributes": True}


class QuizDetail(QuizQuestionOut):
    correct_answer: str
    explanation: Optional[str] = None


class QuizOut(BaseModel):
    id: int
    book_id: int
    chapter_id: Optional[int] = None
    scope: str
    difficulty: str
    question_count: int
    status: str
    is_mock: bool = False
    error_message: Optional[str] = None
    created_at: datetime
    questions: List[QuizQuestionOut] = []

    model_config = {"from_attributes": True}


class QuizSubmitAnswer(BaseModel):
    question_id: int
    answer: str = Field(max_length=2000)


class QuizSubmitRequest(BaseModel):
    answers: List[QuizSubmitAnswer]
    time_taken_seconds: int = Field(default=0, ge=0)


class QuizAnswerResult(BaseModel):
    question_id: int
    user_answer: str
    correct_answer: str
    is_correct: bool
    explanation: Optional[str] = None

    model_config = {"from_attributes": True}


class QuizAttemptOut(BaseModel):
    id: int
    quiz_id: int
    score: int
    total_questions: int
    accuracy: float
    time_taken_seconds: int
    weak_concepts: List[str] = []
    completed_at: Optional[datetime] = None
    answers: List[QuizAnswerResult] = []

    model_config = {"from_attributes": True}


class FlashcardOut(BaseModel):
    id: int
    book_id: int
    chapter_id: Optional[int] = None
    question: str
    answer: str
    concept: Optional[str] = None
    source_page: Optional[int] = None
    next_review_at: datetime
    interval_days: int = 0
    repetitions: int = 0

    model_config = {"from_attributes": True}


class FlashcardGenerateRequest(BaseModel):
    book_id: int
    chapter_id: Optional[int] = None
    count: int = Field(default=15, ge=3, le=50)


class FlashcardReviewRequest(BaseModel):
    flashcard_id: int
    rating: str = Field(pattern="^(again|hard|good|easy)$")


class RevisionDashboard(BaseModel):
    due_today: int
    due_this_week: int
    total_cards: int
    learned_cards: int  # interval >= 21 days
    reviews_today: int
    retention_indicator: float  # app-generated learning indicator, NOT memory %
    weak_concepts: List[dict] = []
    upcoming: List[FlashcardOut] = []
    is_mock: bool = False
