from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd

from fastapi import APIRouter, HTTPException
from models import HiddenGemDetectRequest, HiddenGemDetectResponse, HiddenGemResult
from ml.scorer import score_candidates
from data import get_candidates

def _build_candidate_df() -> pd.DataFrame:
    import pandas as pd

    scored = score_candidates(get_candidates())
    rows = []
    for c in scored:
        rows.append({
            "id":               c["id"],
            "name":             c["name"],
            "role":             c["role"],
            "company":          c["company"],
            "successScore":     c.get("successScore", 50),
            "technicalFit":     c.get("technicalFit", 50),
            "skillMatch":       c.get("skillMatch", 50),
            "experienceLevel":  c.get("experienceMatch", 50),
            "careerGrowth":     c.get("careerGrowth", 50),
            "learningVelocity": c.get("learningVelocity", 0) / 100,
            "careerGrowthRate": c.get("career_growth_rate", 1.0),
            "githubActivity":   c.get("github_activity", 0.5),
            "openSourcePRs":    c.get("open_source_contribs", 0),
        })
    return pd.DataFrame(rows)


router = APIRouter()


@router.post("/detect", response_model=HiddenGemDetectResponse)
def detect_hidden_gems(req: HiddenGemDetectRequest):
    from ml.hidden_gem_detector import HiddenGemDetector

    try:
        df = _build_candidate_df()
        if df.empty:
            return HiddenGemDetectResponse(gems=[])
        detector = HiddenGemDetector()
        detector.fit(df)
        gems = detector.detect(df, top_k=req.top_k)
        results = []
        for _, row in gems.iterrows():
            results.append(HiddenGemResult(
                gem_rank=int(row["gem_rank"]),
                id=row["id"],
                name=row["name"],
                role=row.get("role", ""),
                company=row.get("company", ""),
                successScore=round(row["successScore"], 1),
                skillMatch=round(row["skillMatch"], 1),
                learningVelocity=round(row["learningVelocity"] * 100, 1),
                gem_score=row["gem_score"],
                gem_reason=row["gem_reason"],
            ))
        return HiddenGemDetectResponse(gems=results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
