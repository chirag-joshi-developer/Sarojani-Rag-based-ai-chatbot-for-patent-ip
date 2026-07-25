"""Upload a one-page PDF or Word file for RAG-grounded plain-language explanation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas_analyze import AnalyzeDocumentResponse
from db.client import get_db_session
from generation.document_analyzer import analyze_uploaded_document_rag
from generation.llm_client import get_llm_client
from ingestion.upload_extract import UploadExtractError, extract_upload_text

router = APIRouter(tags=["analyze"])


@router.post("/analyze-document", response_model=AnalyzeDocumentResponse)
async def analyze_document(
    file: UploadFile = File(..., description="Single-page .pdf or .docx (max size in settings)"),
    session: AsyncSession = Depends(get_db_session),
) -> AnalyzeDocumentResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")

    data = await file.read()

    try:
        text = extract_upload_text(file.filename, data)
    except UploadExtractError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    llm = get_llm_client()
    result = await analyze_uploaded_document_rag(
        session,
        llm,
        filename=file.filename,
        document_text=text,
    )

    return AnalyzeDocumentResponse(
        filename=file.filename,
        explanation=result["explanation"],
        characters_read=len(text),
        citations=result.get("citations", []),
        similar_cases=result.get("similar_cases", []),
        confidence=result.get("confidence"),
        chunks_used=result.get("chunks_used"),
        latency_ms=result.get("latency_ms"),
    )
