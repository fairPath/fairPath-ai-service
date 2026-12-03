from math import isfinite
from typing import Annotated, Callable
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from ai_errors import AiErrorRoute, AiRequestError, call_provider
from job_comparison import load_redacted_resume
from llm import LLMGateway, get_llm
from resume import get_resume_fetcher, verify_internal_token

router = APIRouter(prefix="/daily-job-match", dependencies=[Depends(verify_internal_token)],
                   route_class=AiErrorRoute)


class ResumeRequest(BaseModel):
    correlation_id: UUID
    s3_key: str = Field(min_length=1, max_length=1024)


class EmbeddingRequest(BaseModel):
    correlation_id: UUID
    descriptions: list[Annotated[str, StringConstraints(min_length=1, max_length=12000)]] = Field(
        min_length=1, max_length=120)


def embeddings(llm: LLMGateway, texts: list[str]) -> tuple[str, list[list[float]]]:
    model, vectors = call_provider(lambda: llm.embed(texts))
    if len(vectors) != len(texts) or any(
        len(vector) != 1536 or not all(isfinite(value) for value in vector)
        or not any(vector) for vector in vectors
    ):
        raise AiRequestError(502, "INVALID_AI_RESPONSE", False)
    return model, vectors


@router.post("/resume")
def resume_embedding(request: ResumeRequest, llm: LLMGateway = Depends(get_llm),
                     fetch_resume: Callable[[str], bytes] = Depends(get_resume_fetcher)):
    text = load_redacted_resume(request.s3_key, request.correlation_id, fetch_resume)
    model, vectors = embeddings(llm, [text[:12000]])
    return {"correlation_id": request.correlation_id, "model": model, "embedding": vectors[0]}


@router.post("/embeddings")
def job_embeddings(request: EmbeddingRequest, llm: LLMGateway = Depends(get_llm)):
    model, vectors = embeddings(llm, request.descriptions)
    return {"correlation_id": request.correlation_id, "model": model, "embeddings": vectors}
