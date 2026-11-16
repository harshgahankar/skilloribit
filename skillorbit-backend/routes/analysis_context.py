import os

from starlette.concurrency import run_in_threadpool

from data import active_candidates
from routes.accounts import CurrentAccount
from routes.workspace import read_dataset


async def use_account_dataset(account: CurrentAccount):
    dataset = await run_in_threadpool(read_dataset, account.id)
    token = None
    if dataset:
        records = {}
        for candidate in dataset[3]:
            records[candidate.id] = {
                "candidate_id": candidate.id,
                "profile": {
                    "anonymized_name": candidate.name,
                    "current_title": candidate.role,
                    "current_company": candidate.company,
                    "location": candidate.location,
                    "years_of_experience": candidate.years_experience or 0,
                    "headline": candidate.role,
                    "summary": candidate.summary,
                },
                "career_history": [],
                "education": [],
                "skills": [{"name": skill} for skill in candidate.skills],
                "redrob_signals": {
                    name: value for name, value in {
                        "open_to_work_flag": candidate.open_to_work,
                        "github_activity_score": candidate.github_activity,
                        "avg_response_time_hours": candidate.response_time_hours,
                    }.items() if value is not None
                },
            }
        token = active_candidates.set(records)
    elif not os.path.isfile(os.getenv("SKILLORBIT_CANDIDATES_PATH", "")):
        token = active_candidates.set({})
    try:
        yield
    finally:
        if token is not None:
            active_candidates.reset(token)

