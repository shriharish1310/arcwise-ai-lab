from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import create_tables, get_db
from app.models import Document, ResearchSession, TutorSession
from app.schemas import (
    DocumentSummary,
    FeedbackRequest,
    LearnerState,
    QuizRequest,
    ResearchAskRequest,
    ResearchSessionResponse,
    TutorChatRequest,
)
from app.services import research, tutor


BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    yield


app = FastAPI(
    title=settings.app_name,
    description="Two stateful AI portfolio applications: an adaptive tutor and an evidence-grounded research assistant.",
    version="0.1.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def landing(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={"title": settings.app_name})


@app.get("/tutor", response_class=HTMLResponse, include_in_schema=False)
def tutor_page(request: Request):
    return templates.TemplateResponse(request=request, name="tutor.html", context={"title": "Adaptive Tutor"})


@app.get("/research", response_class=HTMLResponse, include_in_schema=False)
def research_page(request: Request):
    return templates.TemplateResponse(request=request, name="research.html", context={"title": "Research Assistant"})


@app.get("/api/health", tags=["system"])
def health() -> dict:
    return {
        "status": "healthy",
        "database": "connected",
        "llm_mode": f"openai:{settings.openai_model}" if settings.use_openai else "local-grounded",
    }


@app.post("/api/tutor/chat", tags=["adaptive tutor"])
def tutor_chat(request: TutorChatRequest, db: Session = Depends(get_db)):
    return tutor.chat(db, request)


@app.get("/api/tutor/sessions/{session_id}", tags=["adaptive tutor"])
def tutor_session(session_id: str, db: Session = Depends(get_db)):
    session = db.scalar(
        select(TutorSession).where(TutorSession.id == session_id).options(selectinload(TutorSession.messages))
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Tutor session not found")
    return {
        "session_id": session.id,
        "topic": session.topic,
        "learner_state": LearnerState.model_validate(session.learner_state),
        "messages": [
            {"role": message.role, "content": message.content, "data": message.message_data}
            for message in session.messages
        ],
    }


@app.post("/api/tutor/quiz", tags=["adaptive tutor"])
def tutor_quiz(request: QuizRequest, db: Session = Depends(get_db)):
    try:
        return tutor.create_quiz(db, request.session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/tutor/sessions/{session_id}/feedback", tags=["adaptive tutor"])
def tutor_feedback(session_id: str, feedback: FeedbackRequest, db: Session = Depends(get_db)):
    try:
        state = tutor.save_feedback(db, session_id, feedback)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"saved": True, "learner_state": state}


def _session_response(db: Session, session_id: str) -> ResearchSessionResponse:
    session = db.scalar(
        select(ResearchSession)
        .where(ResearchSession.id == session_id)
        .options(selectinload(ResearchSession.documents).selectinload(Document.chunks))
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return ResearchSessionResponse(
        session_id=session.id,
        title=session.title,
        documents=[
            DocumentSummary(id=doc.id, filename=doc.filename, chunks=len(doc.chunks), char_count=doc.char_count)
            for doc in session.documents
        ],
    )


@app.post("/api/research/sessions", tags=["research assistant"])
def create_research_session(db: Session = Depends(get_db)):
    session = research.create_session(db)
    return _session_response(db, session.id)


@app.post("/api/research/demo", tags=["research assistant"])
def create_research_demo(db: Session = Depends(get_db)):
    session = research.create_demo_session(db)
    return _session_response(db, session.id)


@app.get("/api/research/sessions/{session_id}", tags=["research assistant"])
def get_research_session(session_id: str, db: Session = Depends(get_db)):
    return _session_response(db, session_id)


@app.post("/api/research/upload", tags=["research assistant"])
async def upload_documents(
    session_id: str = Form(...),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="Upload at most 10 files at a time")
    summaries = []
    for file in files:
        payload = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
        if len(payload) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"{file.filename} exceeds {settings.max_upload_mb} MB")
        try:
            text = research.extract_text(file.filename or "upload.txt", file.content_type or "text/plain", payload)
            document = research.add_document(
                db,
                session_id,
                file.filename or "upload.txt",
                file.content_type or "text/plain",
                text,
            )
            summaries.append({"id": document.id, "filename": document.filename, "char_count": document.char_count})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"uploaded": summaries, "session": _session_response(db, session_id)}


@app.post("/api/research/ask", tags=["research assistant"])
def research_ask(request: ResearchAskRequest, db: Session = Depends(get_db)):
    try:
        return research.ask(db, request.session_id, request.query)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
