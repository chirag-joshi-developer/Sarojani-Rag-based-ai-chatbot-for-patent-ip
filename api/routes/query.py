"""Main query endpoint."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runner import run_query
from api.schemas_query import QueryRequest, QueryResponse
from config.settings import get_settings
from db.client import get_db_session
from generation.llm_client import get_llm_client

router = APIRouter(tags=["query"])


@router.post("/query", response_model=QueryResponse)
async def query(
    body: QueryRequest,
    session: AsyncSession = Depends(get_db_session),
) -> QueryResponse:
    settings = get_settings()
    llm = get_llm_client()
    result = await asyncio.wait_for(
        run_query(session, body.question, llm),
        timeout=settings.request_timeout_seconds,
    )
    return QueryResponse(**result)
