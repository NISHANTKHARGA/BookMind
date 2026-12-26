"""Request/response schemas."""

from app.schemas.user import (
    UserRegister,
    UserLogin,
    UserOut,
    TokenResponse,
    UserUpdate,
    PasswordResetRequest,
    PasswordResetConfirm,
)
from app.schemas.book import (
    BookOut,
    BookDetail,
    ChapterOut,
    ChapterContent,
    BookUpdate,
)
from app.schemas.reading import (
    ReadingPlanOut,
    ReadingPlanGenerate,
    ReadingPlanItemOut,
    ReadingProgressOut,
    ReadingSessionStart,
    ReadingSessionEnd,
)
from app.schemas.chat import (
    ChatAskRequest,
    ChatMessageOut,
    ChatConversationOut,
    ExplainSelectionRequest,
)
from app.schemas.learning import (
    QuizOut,
    QuizGenerateRequest,
    QuizAttemptOut,
    QuizSubmitRequest,
    FlashcardOut,
    FlashcardReviewRequest,
    RevisionDashboard,
)
from app.schemas.audio import (
    AudioGenerateRequest,
    AudioFileOut,
    PodcastGenerateRequest,
    VoiceAskRequest,
)
from app.schemas.translation import TranslateRequest, TranslateResponse

__all__ = [
    "UserRegister",
    "UserLogin",
    "UserOut",
    "TokenResponse",
    "UserUpdate",
    "PasswordResetRequest",
    "PasswordResetConfirm",
    "BookOut",
    "BookDetail",
    "ChapterOut",
    "ChapterContent",
    "BookUpdate",
    "ReadingPlanOut",
    "ReadingPlanGenerate",
    "ReadingPlanItemOut",
    "ReadingProgressOut",
    "ReadingSessionStart",
    "ReadingSessionEnd",
    "ChatAskRequest",
    "ChatMessageOut",
    "ChatConversationOut",
    "ExplainSelectionRequest",
    "QuizOut",
    "QuizGenerateRequest",
    "QuizAttemptOut",
    "QuizSubmitRequest",
    "FlashcardOut",
    "FlashcardReviewRequest",
    "RevisionDashboard",
    "AudioGenerateRequest",
    "AudioFileOut",
    "PodcastGenerateRequest",
    "VoiceAskRequest",
    "TranslateRequest",
    "TranslateResponse",
]
