"""Translation schemas (Sarvam Mayura)."""

from typing import Optional

from pydantic import BaseModel, Field


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    source_language_code: str = Field(default="auto", max_length=10)
    target_language_code: str = Field(default="hi-IN", max_length=10)
    mode: str = Field(default="formal", pattern="^(formal|modern-colloquial|classic-colloquial|code-mixed)$")


class TranslateResponse(BaseModel):
    translated_text: str
    source_language_code: Optional[str] = None
    target_language_code: Optional[str] = None
    is_mock: bool = False
