from __future__ import annotations

import io
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import Document, DocumentChunk, ResearchMessage, ResearchSession
from app.schemas import EvidenceItem, ResearchAnswer, ResearchAskResponse
from app.services.llm import get_openai_provider


SAMPLE_DOCUMENTS = {
    "adaptive_prompts_study.txt": """Adaptive Prompts for Network Education\n\nMethodology: The study used a controlled experiment with 120 undergraduate learners. The adaptive group received explanations selected from beginner, step-by-step, and example-driven templates based on a compact mastery profile. The control group received a fixed explanation.\n\nDataset: Researchers collected 3,840 anonymized question-answer turns across TCP/IP and routing lessons.\n\nResults: The adaptive group improved post-test scores by 18 percent compared with 9 percent in the fixed group. Median time to correct an ARP misconception fell from four turns to two turns.\n\nLimitations: The experiment covered one university and three networking topics. The learner profile was rule-based, and long-term retention was not measured.""",
    "retrieval_verification_paper.txt": """Evidence Verification in Document Question Answering\n\nMethodology: A retrieval pipeline decomposed comparison questions into methodology, dataset, result, and limitation subqueries. A separate verifier rejected sentences that lacked a matching source chunk.\n\nDataset: Evaluation used 600 multi-document questions over 1,900 public research-paper sections.\n\nResults: Verification reduced unsupported claims from 14.2 percent to 4.8 percent, while answer completeness declined by 2.1 points. Citation precision rose to 92 percent.\n\nLimitations: Retrieval errors remained the largest failure mode. The evaluation used text-only papers and did not test tables or scanned PDFs.""",
    "conversation_memory_notes.txt": """Compact Learner State for Conversational Tutors\n\nMethodology: The prototype stored understood concepts, active misconceptions, past errors, explanation preferences, and a mastery estimate outside the language-model transcript. Only this compact object and the current turn were injected into each prompt.\n\nDataset: The pilot included 42 learners completing SQL and networking exercises over two weeks.\n\nResults: Compact state reduced prompt tokens by 63 percent relative to full-history prompting. Human raters preferred the personalized explanations in 71 percent of paired comparisons.\n\nLimitations: State updates depended on explicit feedback phrases. The pilot was too small to establish learning gains, and profile corrections required manual review.""",
}

TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]+")
STOP_WORDS = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was", "were", "for", "with", "on", "that", "this", "these", "those", "how", "what", "which"}


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text) if token.lower() not in STOP_WORDS]


def chunk_text(text: str, target_chars: int = 700, overlap_chars: int = 100) -> list[str]:
    cleaned = re.sub(r"\r\n?", "\n", text)
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", cleaned) if part.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 2 <= target_chars:
            current = f"{current}\n\n{paragraph}".strip()
            continue
        if current:
            chunks.append(current)
        if len(paragraph) <= target_chars:
            current = paragraph
        else:
            start = 0
            while start < len(paragraph):
                chunks.append(paragraph[start : start + target_chars].strip())
                start += target_chars - overlap_chars
            current = ""
    if current:
        chunks.append(current)
    return chunks or [cleaned[:target_chars]]


def extract_text(filename: str, content_type: str, payload: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" or content_type == "application/pdf":
        reader = PdfReader(io.BytesIO(payload))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if suffix not in {".txt", ".md", ".csv"} and not content_type.startswith("text/"):
        raise ValueError("Supported formats are PDF, TXT, Markdown, and CSV")
    return payload.decode("utf-8", errors="replace").strip()


def create_session(db: Session, title: str = "Research comparison workspace") -> ResearchSession:
    session = ResearchSession(title=title)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def add_document(db: Session, session_id: str, filename: str, content_type: str, text: str) -> Document:
    session = db.get(ResearchSession, session_id)
    if session is None:
        raise ValueError("Research session not found")
    if len(text.strip()) < 40:
        raise ValueError(f"{filename} did not contain enough extractable text")
    document = Document(session_id=session_id, filename=filename, content_type=content_type, char_count=len(text))
    db.add(document)
    db.flush()
    for position, content in enumerate(chunk_text(text), 1):
        db.add(DocumentChunk(document_id=document.id, position=position, content=content))
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(document)
    return document


def create_demo_session(db: Session) -> ResearchSession:
    session = create_session(db, "Three-paper comparison")
    for filename, text in SAMPLE_DOCUMENTS.items():
        add_document(db, session.id, filename, "text/plain", text)
    return session


def decompose_query(query: str) -> list[str]:
    lowered = query.lower()
    if any(word in lowered for word in ("compare", "difference", "across", "three papers", "approaches")):
        return [
            f"methodology {query}",
            f"dataset evaluation setting {query}",
            f"experimental results metrics {query}",
            f"limitations weaknesses {query}",
        ]
    clauses = [part.strip() for part in re.split(r"[?;]|\band\b", query) if len(part.strip()) > 3]
    return clauses[:4] or [query]


def _tfidf_score(query: str, chunk: str, document_frequency: Counter[str], document_count: int) -> float:
    query_counts = Counter(tokenize(query))
    chunk_counts = Counter(tokenize(chunk))
    if not query_counts or not chunk_counts:
        return 0.0
    query_vector: dict[str, float] = {}
    chunk_vector: dict[str, float] = {}
    for token in set(query_counts) | set(chunk_counts):
        idf = math.log((document_count + 1) / (document_frequency[token] + 1)) + 1
        query_vector[token] = query_counts[token] * idf
        chunk_vector[token] = chunk_counts[token] * idf
    dot = sum(query_vector[token] * chunk_vector[token] for token in query_vector)
    q_norm = math.sqrt(sum(value * value for value in query_vector.values()))
    c_norm = math.sqrt(sum(value * value for value in chunk_vector.values()))
    return dot / (q_norm * c_norm) if q_norm and c_norm else 0.0


def retrieve(db: Session, session_id: str, query: str, limit: int = 8) -> list[EvidenceItem]:
    chunks = db.scalars(
        select(DocumentChunk)
        .join(Document)
        .where(Document.session_id == session_id)
        .options(selectinload(DocumentChunk.document))
    ).all()
    if not chunks:
        return []
    frequency: Counter[str] = Counter()
    for chunk in chunks:
        frequency.update(set(tokenize(chunk.content)))

    subqueries = decompose_query(query)
    ranked: list[tuple[float, DocumentChunk]] = []
    for chunk in chunks:
        scores = [_tfidf_score(subquery, chunk.content, frequency, len(chunks)) for subquery in subqueries]
        score = max(scores) * 0.75 + (sum(scores) / len(scores)) * 0.25
        ranked.append((score, chunk))
    ranked.sort(key=lambda item: item[0], reverse=True)

    evidence: list[EvidenceItem] = []
    per_source: Counter[str] = Counter()
    for score, chunk in ranked:
        if score < 0.035:
            continue
        if per_source[chunk.document.filename] >= 3:
            continue
        per_source[chunk.document.filename] += 1
        evidence.append(
            EvidenceItem(
                source=chunk.document.filename,
                chunk=chunk.position,
                excerpt=chunk.content[:900],
                relevance=min(1.0, round(score, 3)),
                citation=f"[{chunk.document.filename} §{chunk.position}]",
            )
        )
        if len(evidence) >= limit:
            break
    return evidence


def _first_claim(excerpt: str) -> str:
    body = re.sub(r"^[^\n]+\n+", "", excerpt.strip())
    sentences = re.split(r"(?<=[.!?])\s+", body)
    return sentences[0].strip() if sentences else body[:240]


def _section_entry(items: list[EvidenceItem], label: str) -> tuple[str, str] | None:
    pattern = re.compile(
        rf"(?is)\b{re.escape(label)}s?:\s*(.+?)(?=\n\n(?:Methodology|Dataset|Results|Limitations):|$)"
    )
    for item in items:
        match = pattern.search(item.excerpt)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip(), item.citation
    return None


def _comparison_synthesis(evidence: list[EvidenceItem]) -> ResearchAnswer:
    grouped: dict[str, list[EvidenceItem]] = {}
    for item in evidence:
        grouped.setdefault(item.source, []).append(item)

    sections: list[str] = []
    results: list[str] = []
    limits: list[str] = []
    for heading, label in (("Methodology", "Methodology"), ("Datasets", "Dataset"), ("Results", "Results"), ("Limitations", "Limitations")):
        entries: list[str] = []
        for source, items in grouped.items():
            match = _section_entry(items, label)
            if match is None:
                continue
            claim, citation = match
            entry = f"{source}: {claim} {citation}"
            entries.append(entry)
            if heading == "Results":
                results.append(entry)
            elif heading == "Limitations":
                limits.append(entry)
        if entries:
            sections.append(f"**{heading}**\n" + "\n".join(f"• {entry}" for entry in entries))

    return ResearchAnswer(
        answer="The uploaded sources support a four-part comparison:\n\n" + "\n\n".join(sections),
        summary_points=results or [f"Evidence was retrieved from {len(grouped)} sources."],
        limitations=limits or ["The retrieved chunks did not expose a clearly labeled limitations section."],
    )


def local_synthesis(query: str, evidence: list[EvidenceItem]) -> ResearchAnswer:
    if not evidence:
        return ResearchAnswer(
            answer="I cannot support an answer from the uploaded documents. Try a question that uses their terminology or upload more relevant sources.",
            summary_points=[],
            limitations=["No source chunk passed the minimum relevance threshold."],
        )
    if any(word in query.lower() for word in ("compare", "difference", "across", "approaches")):
        return _comparison_synthesis(evidence)
    grouped: dict[str, list[EvidenceItem]] = {}
    for item in evidence:
        grouped.setdefault(item.source, []).append(item)
    paragraphs = []
    summary = []
    for source, items in list(grouped.items())[:4]:
        best = items[0]
        claim = _first_claim(best.excerpt)
        paragraphs.append(f"**{source}:** {claim} {best.citation}")
        summary.append(f"{source}: {claim}")
    answer = "The uploaded sources support the following comparison:\n\n" + "\n\n".join(paragraphs)
    return ResearchAnswer(
        answer=answer,
        summary_points=summary,
        limitations=["Local synthesis is extractive; enable the OpenAI provider for deeper cross-document reasoning."],
    )


def ask(db: Session, session_id: str, query: str) -> ResearchAskResponse:
    session = db.get(ResearchSession, session_id)
    if session is None:
        raise ValueError("Research session not found")
    plan = decompose_query(query)
    evidence = retrieve(db, session_id, query)
    supported = bool(evidence) and evidence[0].relevance >= 0.05
    provider = get_openai_provider()
    provider_name = f"openai:{settings.openai_model}" if provider else "local-tfidf"
    try:
        answer = provider.research_answer(query, evidence) if provider and supported else local_synthesis(query, evidence)
    except Exception:
        answer = local_synthesis(query, evidence)
        provider_name = "local-fallback"

    document_count = db.scalar(select(func.count(Document.id)).where(Document.session_id == session_id)) or 1
    unique_sources = len({item.source for item in evidence})
    average_relevance = sum(item.relevance for item in evidence[:4]) / max(1, min(4, len(evidence)))
    source_coverage = min(1.0, unique_sources / document_count)
    evidence_density = min(1.0, len(evidence) / 4)
    confidence = (
        min(
            0.96,
            round(0.35 + 0.30 * source_coverage + 0.20 * evidence_density + 0.15 * min(1.0, average_relevance * 4), 2),
        )
        if supported
        else 0.18
    )
    trace = [
        {"agent": "Query planner", "status": "complete", "detail": f"Generated {len(plan)} evidence targets"},
        {"agent": "Document retriever", "status": "complete", "detail": f"Ranked {len(evidence)} relevant chunks"},
        {"agent": "Evidence verifier", "status": "complete", "detail": "Evidence threshold passed" if supported else "Insufficient evidence"},
        {"agent": "Response generator", "status": "complete", "detail": f"Used {provider_name}"},
    ]
    payload = ResearchAskResponse(
        **answer.model_dump(),
        session_id=session_id,
        plan=plan,
        evidence=evidence,
        confidence=confidence,
        supported=supported,
        provider=provider_name,
        trace=trace,
    )
    db.add(ResearchMessage(session_id=session_id, role="user", content=query))
    db.add(
        ResearchMessage(
            session_id=session_id,
            role="assistant",
            content=payload.answer,
            message_data=payload.model_dump(mode="json"),
        )
    )
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    return payload
