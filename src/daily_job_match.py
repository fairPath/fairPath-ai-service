from math import isfinite
from typing import Annotated, Callable
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from ai_errors import AiErrorRoute, AiRequestError, call_provider
from llm import LLMGateway, get_llm
from resume import get_resume_fetcher, load_redacted_resume, verify_internal_token

router = APIRouter(prefix="/daily-job-match", dependencies=[Depends(verify_internal_token)],
                   route_class=AiErrorRoute)


class EmbeddingSettings(BaseModel):
    correlation_id: UUID
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    dimensions: int = Field(gt=0)
    # Spring supplies fairpath.daily-job-match.embedding-max-input-chars.
    max_input_chars: int = Field(gt=0)


class ResumeRequest(EmbeddingSettings):
    s3_key: str = Field(min_length=1, max_length=1024)


class EmbeddingRequest(EmbeddingSettings):
    # Spring's fairpath.daily-job-match.provider-limit must fit within one embedding batch.
    descriptions: list[Annotated[str, StringConstraints(min_length=1)]] = Field(
        min_length=1, max_length=120)


def embeddings(llm: LLMGateway, settings: EmbeddingSettings, texts: list[str]) -> tuple[str, list[list[float]]]:
    model, vectors = call_provider(lambda: llm.embed(settings.model, texts))
    if len(vectors) != len(texts) or any(
        len(vector) != settings.dimensions or not all(isfinite(value) for value in vector)
        or not any(vector) for vector in vectors
    ):
        raise AiRequestError(502, "INVALID_AI_RESPONSE", False)
    return model, vectors


@router.post("/resume")
def resume_embedding(request: ResumeRequest, llm: LLMGateway = Depends(get_llm),
                     fetch_resume: Callable[[str], bytes] = Depends(get_resume_fetcher)):
    text = load_redacted_resume(request.s3_key, request.correlation_id, fetch_resume)
    model, vectors = embeddings(llm, request, [text[:request.max_input_chars]])
    return {"correlation_id": request.correlation_id, "model": model, "embedding": vectors[0]}


@router.post("/embeddings")
def job_embeddings(request: EmbeddingRequest, llm: LLMGateway = Depends(get_llm)):
    if any(len(text) > request.max_input_chars for text in request.descriptions):
        raise AiRequestError(422, "INVALID_AI_REQUEST", False)
    model, vectors = embeddings(llm, request, request.descriptions)
    return {"correlation_id": request.correlation_id, "model": model, "embeddings": vectors}
