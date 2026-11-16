from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ml.behavioral_signals import BehavioralSignalAnalyzer

from fastapi import APIRouter, HTTPException
from models import BehavioralSignalRequest, BehavioralSignalResponse, BehavioralSignalScores
from data import get_nested_raw

_analyzer: BehavioralSignalAnalyzer | None = None


def get_analyzer() -> BehavioralSignalAnalyzer:
    from ml.behavioral_signals import BehavioralSignalAnalyzer

    global _analyzer
    if _analyzer is None:
        _analyzer = BehavioralSignalAnalyzer(use_transformer=False)
    return _analyzer


router = APIRouter()


@router.post("/analyze", response_model=BehavioralSignalResponse)
def analyze_behavioral_signals(req: BehavioralSignalRequest):
    from ml.behavioral_signals import candidate_signals_from_raw

    analyzer = get_analyzer()
    raw = get_nested_raw(req.candidate_id)
    if raw is None:
        raise HTTPException(404, "Candidate not found.")
    profile = raw.get("profile", {})
    numeric_signals = raw.get("redrob_signals", {}).keys() - {"open_to_work_flag"}
    if not (profile.get("summary") or raw.get("career_history") or numeric_signals):
        raise HTTPException(422, "A profile summary or activity signals are needed for behavioral analysis.")
    try:
        signal = candidate_signals_from_raw(req.candidate_id, raw)
        profile = analyzer.analyze(signal)
        api_resp = analyzer.to_api_response(profile)
        scores = api_resp["scores"]
        return BehavioralSignalResponse(
            candidate_id=api_resp["candidate_id"],
            scores=BehavioralSignalScores(
                collaboration=scores["collaboration"],
                problem_solving=scores["problem_solving"],
                learning_velocity=scores["learning_velocity"],
                ownership=scores["ownership"],
                communication=scores["communication"],
                initiative=scores["initiative"],
                overall=scores["overall"],
            ),
            confidence=api_resp["confidence"],
            top_evidence=api_resp["top_evidence"],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
