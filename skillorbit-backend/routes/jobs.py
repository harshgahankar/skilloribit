from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from models import Job, JobCreate
from routes.accounts import CurrentAccount
from workspace_store import database

router = APIRouter()


def account_jobs(account_id: str) -> list[Job]:
    with database() as connection:
        rows = connection.execute("SELECT payload FROM account_jobs WHERE account_id = ? ORDER BY rowid DESC", (account_id,))
        return [Job.model_validate_json(row["payload"]) for row in rows]


@router.get("/", response_model=list[Job])
def list_jobs(account: CurrentAccount):
    return account_jobs(account.id)


@router.get("/{job_id}", response_model=Job)
def get_job(job_id: str, account: CurrentAccount):
    with database() as connection:
        row = connection.execute("SELECT payload FROM account_jobs WHERE account_id = ? AND job_id = ?", (account.id, job_id)).fetchone()
    if row:
        return Job.model_validate_json(row["payload"])
    raise HTTPException(status_code=404, detail="Job not found")


@router.post("/", response_model=Job, status_code=201)
def create_job(body: JobCreate, account: CurrentAccount):
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        count = connection.execute("SELECT COUNT(*) FROM account_jobs WHERE account_id = ?", (account.id,)).fetchone()[0]
        job = Job(id=f"JOB-{count + 1:03d}", **body.model_dump(), candidatesScanned=0, topScore=0)
        connection.execute("INSERT INTO account_jobs VALUES (?, ?, ?)", (account.id, job.id, job.model_dump_json()))
        return job


class StatusUpdate(BaseModel):
    status: str


@router.patch("/{job_id}", response_model=Job)
def update_job_status(job_id: str, body: StatusUpdate, account: CurrentAccount):
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT payload FROM account_jobs WHERE account_id = ? AND job_id = ?", (account.id, job_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        job = Job.model_validate_json(row["payload"])
        job.status = body.status
        connection.execute("UPDATE account_jobs SET payload = ? WHERE account_id = ? AND job_id = ?", (job.model_dump_json(), account.id, job_id))
        return job
