from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import TutorFeedback, TutorMessage, TutorSession
from app.schemas import FeedbackRequest, LearnerState, QuizResponse, TutorAnswer, TutorChatRequest, TutorChatResponse
from app.services.knowledge import KNOWLEDGE_BASE, QUIZZES, infer_topic, mentioned_concepts
from app.services.llm import get_openai_provider


POSITIVE_MARKERS = ("i understand", "makes sense", "got it", "i get it", "clear now")
CONFUSION_MARKERS = ("confused", "don't understand", "do not understand", "unclear", "stuck", "why")


def initial_state(topic: str = "TCP/IP", mode: str = "step-by-step") -> LearnerState:
    return LearnerState(topic=topic, preferred_explanation=mode)


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _concepts_for_message(message: str, topic: str) -> list[str]:
    concepts = mentioned_concepts(message, topic)
    if concepts:
        return concepts
    words = re.findall(r"[a-zA-Z][a-zA-Z /-]{2,30}", message.lower())
    return [words[0].strip()] if words else []


def update_learner_state(state: LearnerState, message: str, mode: str) -> tuple[LearnerState, str]:
    topic = infer_topic(message, state.topic)
    if topic != state.topic:
        state = initial_state(topic, mode)

    state.preferred_explanation = mode
    state.turns += 1
    concepts = _concepts_for_message(message, topic)
    lowered = message.lower()
    update = f"Kept {topic} profile active"

    if any(marker in lowered for marker in POSITIVE_MARKERS) and concepts:
        state.understands = _unique(state.understands + concepts)
        state.confused_about = [item for item in state.confused_about if item not in concepts]
        state.mastery_score = min(100, state.mastery_score + 8)
        update = f"Marked {', '.join(concepts)} as understood"
    elif any(marker in lowered for marker in CONFUSION_MARKERS) and concepts:
        state.confused_about = _unique(state.confused_about + concepts)
        state.mastery_score = max(0, state.mastery_score - 2)
        update = f"Added {', '.join(concepts)} to the review queue"
    elif concepts:
        update = f"Focused this turn on {', '.join(concepts)}"

    return state, update


def _local_answer(message: str, state: LearnerState) -> TutorAnswer:
    topic_facts = KNOWLEDGE_BASE.get(state.topic, {})
    concepts = mentioned_concepts(message, state.topic)
    if not concepts and state.confused_about:
        concepts = [item for item in state.confused_about if item in topic_facts][:2]

    if not concepts:
        supported = ", ".join(topic_facts)
        return TutorAnswer(
            answer=(
                f"I don't have enough verified material in the local demo to answer that confidently. "
                f"For **{state.topic}**, I can currently ground explanations about: {supported}."
            ),
            key_takeaways=["The local mode refuses unsupported claims", "Connect an LLM provider for broader coverage"],
            follow_up_question=f"Which of these {state.topic} concepts would you like to explore?",
            focus_concepts=[],
            confidence=0.2,
            grounded=False,
            guardrail_note="Unsupported topic detected; answer limited to the verified local knowledge base.",
        )

    facts = [topic_facts[concept] for concept in concepts]
    mode = state.preferred_explanation
    if mode == "concise":
        answer = " ".join(facts)
    elif mode == "beginner":
        answer = (
            f"Think of this as a delivery problem. {facts[0]} "
            + (f"The important connection is: {facts[1]} " if len(facts) > 1 else "")
            + "You do not need to memorize every field yet—focus on what address is needed at each step."
        )
    elif mode == "example-driven":
        example = (
            "Example: your laptop wants to reach a website outside your home network. It keeps the website's "
            "IP as the packet destination, but sends the local Ethernet frame to the router's MAC address."
            if state.topic == "TCP/IP"
            else "Example: start with a tiny concrete input, predict the result, then compare it with the actual output."
        )
        answer = " ".join(facts) + "\n\n" + example
    else:
        steps = [f"**Step {index}.** {fact}" for index, fact in enumerate(facts, 1)]
        if state.topic == "TCP/IP" and {"arp", "default gateway"}.issubset(concepts):
            steps.extend(
                [
                    "**Step 3.** The host builds an IP packet for the remote destination.",
                    "**Step 4.** It wraps that packet in a local frame addressed to the gateway's MAC and sends it.",
                ]
            )
        answer = "\n\n".join(steps)

    takeaways = [f"{concept.title()}: {topic_facts[concept].split('.')[0]}." for concept in concepts[:3]]
    follow_up = (
        "If the destination IP is remote, which address belongs in the Ethernet frame: the website's MAC or the gateway's MAC?"
        if state.topic == "TCP/IP"
        else f"Can you explain {concepts[0]} back in one sentence?"
    )
    return TutorAnswer(
        answer=answer,
        key_takeaways=takeaways,
        follow_up_question=follow_up,
        focus_concepts=concepts,
        confidence=0.93,
        grounded=True,
    )


def chat(db: Session, request: TutorChatRequest) -> TutorChatResponse:
    session = db.get(TutorSession, request.session_id) if request.session_id else None
    if session is None:
        state = initial_state(infer_topic(request.message), request.mode)
        session = TutorSession(topic=state.topic, explanation_mode=request.mode, learner_state=state.model_dump())
        db.add(session)
        db.flush()
    else:
        state = LearnerState.model_validate(session.learner_state or initial_state().model_dump())

    state, memory_update = update_learner_state(state, request.message, request.mode)
    topic_facts = KNOWLEDGE_BASE.get(state.topic, {})
    provider = get_openai_provider()
    provider_name = f"openai:{settings.openai_model}" if provider else "local-grounded"

    try:
        answer = provider.tutor_answer(request.message, state, topic_facts) if provider else _local_answer(request.message, state)
    except Exception:
        answer = _local_answer(request.message, state)
        provider_name = "local-fallback"

    session.topic = state.topic
    session.explanation_mode = request.mode
    session.learner_state = state.model_dump()
    session.updated_at = datetime.now(timezone.utc)
    db.add(TutorMessage(session_id=session.id, role="user", content=request.message))
    db.add(
        TutorMessage(
            session_id=session.id,
            role="assistant",
            content=answer.answer,
            message_data={**answer.model_dump(), "memory_update": memory_update, "provider": provider_name},
        )
    )
    db.commit()

    return TutorChatResponse(
        **answer.model_dump(),
        session_id=session.id,
        learner_state=state,
        memory_update=memory_update,
        provider=provider_name,
    )


def create_quiz(db: Session, session_id: str) -> QuizResponse:
    session = db.get(TutorSession, session_id)
    if session is None:
        raise ValueError("Tutor session not found")
    state = LearnerState.model_validate(session.learner_state)
    candidates = state.confused_about + [item for item in KNOWLEDGE_BASE.get(state.topic, {}) if item not in state.understands]
    concept = next((item for item in candidates if item in QUIZZES), "arp")
    data = QUIZZES[concept]
    return QuizResponse(concept=concept, **data)


def save_feedback(db: Session, session_id: str, feedback: FeedbackRequest) -> LearnerState:
    session = db.get(TutorSession, session_id)
    if session is None:
        raise ValueError("Tutor session not found")
    state = LearnerState.model_validate(session.learner_state)
    if feedback.helpful is True:
        state.mastery_score = min(100, state.mastery_score + 5)
    elif feedback.helpful is False:
        state.mastery_score = max(0, state.mastery_score - 3)
        latest = db.scalar(
            select(TutorMessage)
            .where(TutorMessage.session_id == session_id, TutorMessage.role == "assistant")
            .order_by(TutorMessage.id.desc())
        )
        if latest:
            focuses = latest.message_data.get("focus_concepts", [])
            state.previous_mistakes = _unique(state.previous_mistakes + focuses)
            state.confused_about = _unique(state.confused_about + focuses)
    session.learner_state = state.model_dump()
    db.add(TutorFeedback(session_id=session_id, helpful=feedback.helpful, score=feedback.score, note=feedback.note))
    db.commit()
    return state

