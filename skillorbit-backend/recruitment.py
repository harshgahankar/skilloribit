from fastapi import Depends, FastAPI

from routes import (
    behavioral_signals, candidates, copilot, dashboard, explainability,
    hidden_gems, jd_skills, jobs, market_insight, rank, recruitability,
    shortlist, talent_twin,
)
from routes.accounts import current_account
from routes.analysis_context import use_account_dataset


def include_recruitment_routes(app: FastAPI):
    # Routes that read candidate records receive the authenticated account's upload.
    for prefix, router in (
        ("candidates", rank.router),
        ("candidates", candidates.router),
        ("shortlist", shortlist.router),
        ("dashboard", dashboard.router),
        ("hidden-gems", hidden_gems.router),
        ("explain", explainability.router),
        ("talent-twin", talent_twin.router),
        ("behavioral-signals", behavioral_signals.router),
        ("market-insight", market_insight.router),
        ("recruitability", recruitability.router),
        ("copilot", copilot.router),
    ):
        app.include_router(router, prefix=f"/api/{prefix}", dependencies=[Depends(use_account_dataset)])

    for prefix, router in (("jobs", jobs.router), ("jd-skills", jd_skills.router)):
        app.include_router(router, prefix=f"/api/{prefix}", dependencies=[Depends(current_account)])
