from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ml.ranker import CandidateRanker

from fastapi import APIRouter, HTTPException
from models import RankRequest, RankResult, SimilarCandidate
from data import get_candidates

def get_ranker() -> CandidateRanker:
    from ml.ranker import CandidateRanker
    from ml.build_ranker import build_pool

    ranker = CandidateRanker()
    ranker.index_candidates(build_pool())
    return ranker


router = APIRouter()


@router.post("/rank", response_model=list[RankResult])
def rank_candidates(req: RankRequest):
    if not get_candidates():
        return []
    try:
        ranker = get_ranker()
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    df = ranker.rank(req.job_description, top_k=req.top_k, min_score=req.min_score)
    return [RankResult(**row) for _, row in df.iterrows()]


@router.get("/similar/{candidate_id}", response_model=list[SimilarCandidate])
def similar_candidates(candidate_id: str, top_k: int = 5):
    if not get_candidates():
        return []
    try:
        ranker = get_ranker()
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    try:
        df = ranker.find_similar(candidate_id, top_k=top_k)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return [SimilarCandidate(**row) for _, row in df.iterrows()]
