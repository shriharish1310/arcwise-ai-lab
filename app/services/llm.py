from __future__ import annotations

import json
from typing import TYPE_CHECKING

from app.config import settings
from app.schemas import LearnerState, ResearchAnswer, TutorAnswer

if TYPE_CHECKING:
    from app.schemas import EvidenceItem


class OpenAIProvider:
    """Optional structured-output provider; local engines remain the default."""

    def __init__(self) -> None:
        from openai import OpenAI

        self.client = OpenAI(api_key=settings.openai_api_key)

    def tutor_answer(self, message: str, state: LearnerState, facts: dict[str, str]) -> TutorAnswer:
        prompt_state = json.dumps(state.model_dump(), indent=2)
        fact_text = "\n".join(f"- {name}: {fact}" for name, fact in facts.items())
        response = self.client.responses.parse(
            model=settings.openai_model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "You are an adaptive tutor. Answer at the learner's preferred level. "
                        "Use the supplied facts when they cover the question. If they do not, explicitly mark "
                        "the answer as ungrounded and avoid inventing details. Ask one diagnostic follow-up."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Learner state:\n{prompt_state}\n\nApproved facts:\n{fact_text}\n\nQuestion:\n{message}",
                },
            ],
            text_format=TutorAnswer,
        )
        if response.output_parsed is None:
            raise RuntimeError("The model returned no structured tutor answer")
        return response.output_parsed

    def research_answer(self, query: str, evidence: list["EvidenceItem"]) -> ResearchAnswer:
        evidence_text = "\n\n".join(
            f"{item.citation} ({item.source}, relevance {item.relevance:.2f})\n{item.excerpt}" for item in evidence
        )
        response = self.client.responses.parse(
            model=settings.openai_model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "Synthesize an answer using only the supplied evidence. Cite claims with the exact "
                        "bracketed citation tokens. State limitations when evidence is missing or conflicting."
                    ),
                },
                {"role": "user", "content": f"Question: {query}\n\nEvidence:\n{evidence_text}"},
            ],
            text_format=ResearchAnswer,
        )
        if response.output_parsed is None:
            raise RuntimeError("The model returned no structured research answer")
        return response.output_parsed


def get_openai_provider() -> OpenAIProvider | None:
    if not settings.use_openai:
        return None
    try:
        return OpenAIProvider()
    except Exception:
        return None

