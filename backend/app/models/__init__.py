"""BookMind ORM models."""

from app.models.user import User, UserPreferences, PasswordResetToken
from app.models.book import (
    Book,
    BookChapter,
    DocumentChunk,
    Bookmark,
    Highlight,
    Note,
)
from app.models.reading import (
    ReadingSession,
    ReadingProgress,
    ReadingPlan,
    ReadingPlanItem,
)
from app.models.chat import ChatConversation, ChatMessage
from app.models.audio import AudioFile, AudioProgress
from app.models.learning import (
    Quiz,
    QuizQuestion,
    QuizAttempt,
    QuizAnswer,
    Flashcard,
    FlashcardReview,
)
from app.models.knowledge import (
    KnowledgeConcept,
    KnowledgeRelationship,
    Notification,
    ActivityEvent,
)

__all__ = [
    "User",
    "UserPreferences",
    "PasswordResetToken",
    "Book",
    "BookChapter",
    "DocumentChunk",
    "Bookmark",
    "Highlight",
    "Note",
    "ReadingSession",
    "ReadingProgress",
    "ReadingPlan",
    "ReadingPlanItem",
    "ChatConversation",
    "ChatMessage",
    "AudioFile",
    "AudioProgress",
    "Quiz",
    "QuizQuestion",
    "QuizAttempt",
    "QuizAnswer",
    "Flashcard",
    "FlashcardReview",
    "KnowledgeConcept",
    "KnowledgeRelationship",
    "Notification",
    "ActivityEvent",
]
