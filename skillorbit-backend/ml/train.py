import numpy as np
import pandas as pd
from ml.model import CandidateSuccessModel
from data import get_reference_candidates


def _build_training_df(candidates: list[dict] | None = None) -> pd.DataFrame:
    """Build a training DataFrame from real candidate ML features,
    deriving the target performance_score from Redrob signals."""
    rows = []
    for c in get_reference_candidates() if candidates is None else candidates:
        ml = {col: c[col] for col in CandidateSuccessModel.FEATURE_COLS}
        # Derive target from available signals
        perf = (
            ml["skills_overlap"] * 25
            + ml["years_experience"] * 1.5
            + ml["company_prestige"] * 3
            + ml["github_activity"] * 10
            + ml["leetcode_score"] * 8
            + ml["career_growth_rate"] * 5
            + ml["project_complexity"] * 7
            + ml["tech_stack_diversity"] * 6
            + ml["education_tier"] * 2
        )
        perf = max(0, perf)
        ml["performance_score"] = perf
        rows.append(ml)

    df = pd.DataFrame(rows)
    perf_col = df["performance_score"]
    df["performance_score"] = (
        (perf_col - perf_col.min())
        / (perf_col.max() - perf_col.min() + 1e-9)
        * 100
    )
    return df


def build_reference_training_data() -> pd.DataFrame:
    """Fit the existing proxy target when the original model checkpoint is absent."""
    rng = np.random.default_rng(42)
    bounds = [1, 30, 5, 5, 1, 60, 1, 4, 12, 1, 1, 250, 3, 1]
    rows = rng.random((512, len(bounds))) * np.array(bounds)
    return _build_training_df([dict(zip(CandidateSuccessModel.FEATURE_COLS, row)) for row in rows])


if __name__ == "__main__":
    raw_candidates = get_reference_candidates()
    print(f"Building training data from {len(raw_candidates)} real candidates...")
    df = _build_training_df()

    print("Training model...")
    model = CandidateSuccessModel()
    model.fit(df)

    print("\nSample prediction:")
    sample = raw_candidates[0]
    test_candidate = {col: sample[col] for col in CandidateSuccessModel.FEATURE_COLS}
    result = model.predict_single(test_candidate)
    for k, v in result.items():
        print(f"  {k:20s}: {v}")

    model.save()
    print("Done.")
