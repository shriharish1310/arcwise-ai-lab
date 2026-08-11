from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


ExplanationMode = Literal["beginner", "concise", "example-driven", "step-by-step"]


class LearnerState(BaseModel):
    topic: str = "TCP/IP"
    understands: list[str] = Field(default_factory=list)
    confused_about: list[str] = Field(default_factory=list)
    previous_mistakes: list[str] = Field(default_factory=list)
    preferred_explanation: ExplanationMode = "step-by-step"
    mastery_score: int = Field(default=20, ge=0, le=100)
    turns: int = 0


class TutorChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None
    mode: ExplanationMode = "step-by-step"


class TutorAnswer(BaseModel):
    answer: str
    key_takeaways: list[str] = Field(default_factory=list)
    follow_up_question: str
    focus_concepts: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    grounded: bool
    guardrail_note: str | None = None


class TutorChatResponse(TutorAnswer):
    session_id: str
    learner_state: LearnerState
    memory_update: str
    provider: str


class QuizRequest(BaseModel):
    session_id: str


class QuizResponse(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    concept: str


class FeedbackRequest(BaseModel):
    helpful: bool | None = None
    score: float | None = Field(default=None, ge=0, le=1)
    note: str = Field(default="", max_length=1000)


class EvidenceItem(BaseModel):
    source: str
    chunk: int
    excerpt: str
    relevance: float = Field(ge=0, le=1)
    citation: str


class ResearchAnswer(BaseModel):
    answer: str
    summary_points: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ResearchAskRequest(BaseModel):
    query: str = Field(min_length=2, max_length=8000)
    session_id: str


class ResearchAskResponse(ResearchAnswer):
    session_id: str
    plan: list[str]
    evidence: list[EvidenceItem]
    confidence: float = Field(ge=0, le=1)
    supported: bool
    provider: str
    trace: list[dict]


class DocumentSummary(BaseModel):
    id: str
    filename: str
    chunks: int
    char_count: int


class ResearchSessionResponse(BaseModel):
    session_id: str
    title: str
    documents: list[DocumentSummary]

