import csv
import hashlib
import json
import re
import time
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from defusedxml.common import DefusedXmlException
from fastapi import APIRouter, Header, HTTPException, Query, Request
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from candidate_import import MAX_BYTES, CandidateRecord, import_candidates, parse_skills, read_table, suggest_mapping
from routes.accounts import CurrentAccount
from workspace_store import DAY, database

router = APIRouter()


class Dataset(BaseModel):
    filename: str
    revision: str
    expires_at: datetime
    candidates: list[CandidateRecord]
    top_skills: list[tuple[str, int]]
    top_roles: list[tuple[str, int]]


class RankInput(BaseModel):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    job_description: str = Field(default="", max_length=15_000)
    required_skills: str = Field(default="", max_length=4_000)
    preferred_skills: str = Field(default="", max_length=4_000)


TOKEN = re.compile(r"\.?\w+(?:[.-]\w+)*[+#]*")
SKILL_ALIASES = {
    "JavaScript": ("JS", "ECMAScript"),
    "TypeScript": ("TS",),
    "Node.js": ("NodeJS", "Node JS"),
    "React": ("ReactJS", "React.js"),
    "Vue.js": ("Vue", "VueJS"),
    "PostgreSQL": ("Postgres",),
    "Kubernetes": ("K8s",),
    "Amazon Web Services": ("AWS",),
    "Google Cloud Platform": ("GCP", "Google Cloud"),
    "Microsoft Azure": ("Azure",),
    "Machine Learning": ("ML",),
    "Natural Language Processing": ("NLP",),
    "C#": ("C Sharp", "CSharp"),
    "C++": ("CPP",),
}
CANONICAL = {spelling.casefold(): name for name, aliases in SKILL_ALIASES.items() for spelling in (name, *aliases)}


def skill_tokens(text: str) -> tuple[str, ...]:
    return tuple(TOKEN.findall(text.casefold()))


def keyed_skills(skills: Iterable[str]) -> dict[str, str]:
    result = {}
    for skill in skills:
        label = CANONICAL.get(skill.casefold(), skill)
        result.setdefault(label.casefold(), label)
    return result


def read_dataset(key: str):
    with database() as connection:
        row = connection.execute(
            "SELECT filename, candidates, expires_at FROM candidate_workspaces WHERE workspace_key = ? AND expires_at > ?",
            (key, int(time.time())),
        ).fetchone()
    if row is None:
        return None
    filename, payload, expires_at = row
    return filename, revision_for(filename, payload), expires_at, [
        CandidateRecord.model_validate(record) for record in json.loads(payload)
    ]


def revision_for(filename: str, payload: str) -> str:
    return hashlib.sha256((json.dumps(filename) + payload).encode("utf-8")).hexdigest()


def summarize(filename: str, revision: str, expires_at: int, candidates: list[CandidateRecord]) -> Dataset:
    skill_labels = {}
    skill_counts = Counter()
    roles = Counter()
    for candidate in candidates:
        if candidate.role:
            roles[candidate.role] += 1
        for key, skill in keyed_skills(candidate.skills).items():
            skill_labels.setdefault(key, skill)
            skill_counts[key] += 1
    return Dataset(
        filename=filename,
        revision=revision,
        expires_at=datetime.fromtimestamp(expires_at, timezone.utc),
        candidates=candidates,
        top_skills=[(skill_labels[key], count) for key, count in skill_counts.most_common(8)],
        top_roles=roles.most_common(6),
    )


def parse_file(parser, filename: str, content: bytes, *args):
    try:
        return parser(filename, content, *args)
    except (UnicodeDecodeError, csv.Error, BadZipFile, InvalidFileException, ParseError, DefusedXmlException, KeyError, OSError, RecursionError) as error:
        raise HTTPException(422, "Could not read the file. Check that it is a valid workbook or UTF-8 text file.") from error
    except ValueError as error:
        detail = "The file contains invalid JSON or workbook data." if filename.lower().endswith(".xlsx") or isinstance(error, json.JSONDecodeError) else str(error)
        if str(error).startswith(("Row ", "Use ", "The ", "Map ")):
            detail = str(error)
        raise HTTPException(422, detail) from error


def replace_dataset(key: str, filename: str, content: bytes, mapping: dict[str, str] | None) -> Dataset:
    candidates = parse_file(import_candidates, filename, content, mapping)
    payload = json.dumps([candidate.model_dump() for candidate in candidates], ensure_ascii=True)
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        days = connection.execute("SELECT retention_days FROM accounts WHERE id = ?", (key,)).fetchone()[0]
        expires_at = now + days * DAY
        connection.execute(
            "INSERT INTO candidate_workspaces (workspace_key, filename, candidates, uploaded_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(workspace_key) DO UPDATE SET filename = excluded.filename, "
            "candidates = excluded.candidates, uploaded_at = excluded.uploaded_at, expires_at = excluded.expires_at",
            (key, filename, payload, now, expires_at),
        )
    return summarize(filename, revision_for(filename, payload), expires_at, candidates)


@router.get("/dataset", response_model=Dataset | None)
def get_dataset(account: CurrentAccount):
    stored = read_dataset(account.id)
    return summarize(*stored) if stored else None


async def read_upload(request: Request, filename: str) -> tuple[str, bytes]:
    filename = re.split(r"[/\\]", filename)[-1]
    if Path(filename).suffix.lower() not in {".csv", ".xlsx", ".json", ".jsonl"}:
        raise HTTPException(415, "Choose a CSV, XLSX, JSON, or JSONL file.")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Files must be 5 MB or smaller.")
        content.extend(chunk)
    return filename, bytes(content)


Filename = Annotated[str, Query(min_length=1, max_length=250)]


def preview_file(filename: str, content: bytes):
    columns, rows = parse_file(read_table, filename, content)
    return {
        "columns": columns,
        "rows": [[str(row.get(column))[:160] if row.get(column) is not None else "" for column in columns]
                 for _, row in rows[:5]],
        "row_count": len(rows),
        "mapping": suggest_mapping(columns),
    }


@router.post("/preview")
async def preview_dataset(request: Request, filename: Filename, _account: CurrentAccount):
    filename, content = await read_upload(request, filename)
    return await run_in_threadpool(preview_file, filename, content)


@router.put("/dataset", response_model=Dataset)
async def upload_dataset(request: Request, account: CurrentAccount, filename: Filename,
                         x_column_mapping: Annotated[str | None, Header(max_length=6000)] = None):
    mapping = None
    if x_column_mapping is not None:
        try:
            mapping = json.loads(unquote(x_column_mapping))
            if not isinstance(mapping, dict) or any(not isinstance(value, str) for value in mapping.values()):
                raise ValueError
        except (ValueError, RecursionError) as error:
            raise HTTPException(422, "The column mapping is invalid.") from error
    filename, content = await read_upload(request, filename)
    return await run_in_threadpool(replace_dataset, account.id, filename, content, mapping)


@router.delete("/dataset")
def delete_dataset(account: CurrentAccount):
    with database() as connection:
        connection.execute("DELETE FROM candidate_workspaces WHERE workspace_key = ?", (account.id,))
    return {"deleted": True}


@router.post("/rank")
def rank_dataset(body: RankInput, account: CurrentAccount):
    stored = read_dataset(account.id)
    if stored is None:
        raise HTTPException(404, "Upload a candidate dataset first.")
    _, revision, _, candidates = stored
    if revision != body.revision:
        raise HTTPException(409, "The dataset changed in another tab. Reload the workspace and try again.")
    try:
        required = keyed_skills(parse_skills(body.required_skills))
        preferred = keyed_skills(parse_skills(body.preferred_skills))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

    if not preferred and body.job_description.strip():
        description = skill_tokens(body.job_description)
        positions: dict[str, list[int]] = {}
        for index, token in enumerate(description):
            positions.setdefault(token, []).append(index)
        all_skills = keyed_skills(skill for candidate in candidates for skill in candidate.skills)
        for key, skill in all_skills.items():
            for spelling in (skill, *SKILL_ALIASES.get(skill, ())):
                tokens = skill_tokens(spelling)
                if tokens and any(description[index:index + len(tokens)] == tokens for index in positions.get(tokens[0], ())):
                    preferred[key] = skill
                    break
    criteria = {**preferred, **required}
    if not criteria:
        raise HTTPException(422, "No skills from this upload were found in the job description. Enter the required skills directly.")

    results = []
    for candidate in candidates:
        skills = keyed_skills(candidate.skills)
        matched = [criteria[key] for key in sorted(skills) if key in criteria]
        missing = [label for key, label in required.items() if key not in skills]
        results.append({
            "id": candidate.id,
            "matched_skills": matched,
            "missing_required_skills": missing,
            "score": round(100 * len(matched) / len(criteria), 1),
        })
    results.sort(key=lambda result: (len(result["missing_required_skills"]), -len(result["matched_skills"])))
    return {"criteria": list(criteria.values()), "required_skills": list(required.values()), "results": results}
