from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ml.model import CandidateSuccessModel

_model = None


def get_model() -> CandidateSuccessModel:
    global _model
    if _model is None:
        from ml.model import CandidateSuccessModel

        path = os.path.join(os.path.dirname(__file__), "candidate_success_model.pkl")
        if os.path.isfile(path):
            _model = CandidateSuccessModel.load(path)
        else:
            from ml.train import build_reference_training_data
            _model = CandidateSuccessModel().fit(build_reference_training_data())
    return _model


def score_candidates(candidates: list[dict]) -> list[dict]:
    """Score a single pool without sharing its candidate records or IDs."""
    if not candidates:
        return []
    import numpy as np
    import pandas as pd

    model = get_model()

    df = pd.DataFrame([
        {col: c[col] for col in model.FEATURE_COLS}
        for c in candidates
    ])

    # Batch predict
    X_scaled = model.scaler.transform(df)
    success_raw = model.model.predict(X_scaled)
    success_score = np.clip(success_raw, 0, 100).round(1)

    # Dimension sub-scores
    dim_scores: dict[str, list[float]] = {}
    normalized = pd.DataFrame(X_scaled.clip(0, 1), columns=df.columns)
    for dim_name, dim_config in model.DIMENSIONS.items():
        batch_raw = pd.Series(0.0, index=df.index)
        for feat, w in dim_config["features"].items():
            col = normalized[feat]
            if feat == "job_hop_freq":
                col = 1 - col
            batch_raw += w * col
        val = model._dim_scalers[dim_name].transform(batch_raw.values.reshape(-1, 1))
        dim_scores[dim_name] = np.clip(val.flatten(), 0, 100).round(1).tolist()

    # learningVelocity - per-row
    lv = (
        df.get("tech_stack_diversity", 0.5) * 0.5
        + df.get("career_growth_rate", 0.5) * 0.3
        + df.get("github_activity", 0.5) * 0.2
    )
    lv = np.clip(lv * 100, 0, 100).round(1)

    scored = []
    for i, c in enumerate(candidates):
        scored.append({
            **c,
            "technicalFit": float(dim_scores["technicalFit"][i]),
            "skillMatch": float(dim_scores["skillMatch"][i]),
            "experienceMatch": float(dim_scores["experienceLevel"][i]),
            "recruitability": float(dim_scores["cultureSignal"][i]),
            "careerGrowth": float(dim_scores["careerGrowth"][i]),
            "learningVelocity": float(lv.iloc[i]),
            "successScore": float(success_score[i]),
        })

    return scored


def score_candidate(candidate: dict) -> dict:
    return score_candidates([candidate])[0]
