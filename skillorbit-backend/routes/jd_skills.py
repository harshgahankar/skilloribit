from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ml.jd_skill_extractor import JDSkillExtractor

from fastapi import APIRouter, HTTPException
from models import JDExtractRequest, JDExtractResponse, ExtractedSkillOut

from functools import lru_cache


@lru_cache(maxsize=2)
def get_extractor(use_zero_shot: bool = False) -> JDSkillExtractor:
    from ml.jd_skill_extractor import JDSkillExtractor

    return JDSkillExtractor(use_zero_shot=use_zero_shot)


router = APIRouter()


@router.post("/extract", response_model=JDExtractResponse)
def extract_jd_skills(req: JDExtractRequest):
    if not req.jd_text.strip():
        raise HTTPException(status_code=400, detail="jd_text cannot be empty")
    try:
        extractor = get_extractor(use_zero_shot=req.use_zero_shot)
    except (OSError, RuntimeError) as e:
        raise HTTPException(status_code=500, detail=str(e))
    try:
        result = extractor.extract(req.jd_text)
        return JDExtractResponse(
            role_title=result.role_title,
            role_category=result.role_category,
            experience_level=result.experience_level,
            min_years=result.min_years,
            max_years=result.max_years,
            must_have_skills=[ExtractedSkillOut(**s.__dict__) for s in result.must_have_skills],
            nice_to_have_skills=[ExtractedSkillOut(**s.__dict__) for s in result.nice_to_have_skills],
            negative_signals=result.negative_signals,
            all_skills=result.all_skills,
            summary=result.summary,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Extraction failed: {e}")
