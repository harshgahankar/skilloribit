from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ml.market_insight import MarketInsightEngine

from fastapi import APIRouter, HTTPException, Query
from models import (
    MarketInsightRequest, MarketInsightResponse,
    MarketOpportunityResponse, MarketOpportunityItem,
    MarketReportResponse, MarketReportRow,
    MarketClustersResponse,
)

def get_engine() -> MarketInsightEngine:
    from ml.market_insight import MarketInsightEngine, generate_candidate_pool, generate_job_postings, generate_historical_supply

    candidates = generate_candidate_pool(n=2000)
    jobs = generate_job_postings(n=800)
    historical = generate_historical_supply()
    return MarketInsightEngine(candidates, jobs, historical)


router = APIRouter()


def options_for_pool(pool):
    from ml.market_insight import SKILL_CLUSTERS, LOCATIONS

    return (
        list(dict.fromkeys([*SKILL_CLUSTERS, *pool["skill_cluster"].unique()])),
        list(dict.fromkeys([*LOCATIONS, *pool["location"].unique()])),
    )


@router.get("/options", response_model=MarketClustersResponse)
def get_options():
    from ml.market_insight import generate_candidate_pool

    clusters, locations = options_for_pool(generate_candidate_pool())
    return MarketClustersResponse(
        clusters=clusters,
        locations=locations,
    )


@router.post("/insight", response_model=MarketInsightResponse)
def get_market_insight(req: MarketInsightRequest):
    engine = get_engine()
    try:
        ins = engine.get_insight(req.skill_cluster, req.location)
        return MarketInsightResponse(
            skill_cluster=ins.skill_cluster,
            location=ins.location,
            supply_count=ins.supply_count,
            demand_count=ins.demand_count,
            supply_demand_ratio=ins.supply_demand_ratio,
            density_label=ins.density_label,
            density_score=ins.density_score,
            avg_experience_yrs=ins.avg_experience_yrs,
            avg_salary_estimate=ins.avg_salary_estimate,
            competition_index=ins.competition_index,
            trend_direction=ins.trend_direction,
            trend_pct_6mo=ins.trend_pct_6mo,
            forecast_3mo=ins.forecast_3mo,
            top_companies_hiring=ins.top_companies_hiring,
            insight_text=ins.insight_text,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/opportunities", response_model=MarketOpportunityResponse)
def get_opportunities():
    engine = get_engine()
    try:
        results = []
        clusters, locations = options_for_pool(engine.candidates)
        for c in clusters:
            for loc in locations:
                opp = engine.opportunity_score(c, loc)
                results.append(MarketOpportunityItem(**opp))
        results.sort(key=lambda x: x.opportunity_score, reverse=True)
        return MarketOpportunityResponse(results=results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/report", response_model=MarketReportResponse)
def get_report(sort_by: str = "competition_index"):
    engine = get_engine()
    try:
        clusters, locations = options_for_pool(engine.candidates)
        df = engine.full_market_report(
            skill_clusters=clusters,
            locations=locations,
            sort_by=sort_by,
        )
        rows = [MarketReportRow(**r) for _, r in df.iterrows()]
        return MarketReportResponse(rows=rows)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
