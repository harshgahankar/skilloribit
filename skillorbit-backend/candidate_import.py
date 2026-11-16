"""Normalize candidate files without using the demo dataset or its models."""

import csv
import io
import json
import math
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from zipfile import ZipFile

from pydantic import BaseModel

MAX_BYTES = 5 * 1024 * 1024
MAX_CANDIDATES = 2_000
MAX_COLUMNS = 150
FIELD_ALIASES = {
    "id": ("id", "candidateid"),
    "name": ("name", "candidatename", "fullname", "anonymizedname"),
    "role": ("role", "title", "jobtitle", "currenttitle"),
    "company": ("company", "currentcompany"),
    "location": ("location",),
    "years_experience": ("yearsexperience", "yearsofexperience", "yoe", "experience"),
    "skills": ("skills", "technicalskills"),
    "summary": ("summary", "profilesummary", "description"),
    "open_to_work": ("opentowork", "opentoworkflag"),
    "github_activity": ("githubactivityscore", "githubactivity"),
    "response_time_hours": ("responsetimehours", "avgresponsetimehours"),
}


class CandidateRecord(BaseModel):
    id: str
    name: str
    role: str = ""
    company: str = ""
    location: str = ""
    years_experience: float | None = None
    skills: list[str]
    summary: str = ""
    open_to_work: bool | None = None
    github_activity: float | None = None
    response_time_hours: float | None = None


def normalize_header(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").casefold())


def parse_skills(value: object) -> list[str]:
    if isinstance(value, str):
        value = re.split(r"[,;|\n]", value)
    if not isinstance(value, list):
        raise ValueError("Skills must be text or a list of skill names.")
    unique = {}
    for item in value:
        if isinstance(item, dict):
            item = item.get("name")
        if not isinstance(item, str):
            raise ValueError("Each skill must have a name.")
        skill = " ".join(item.split())
        if len(skill) > 120:
            raise ValueError("Skill names must be 120 characters or fewer.")
        if skill:
            unique.setdefault(skill.casefold(), skill)
    if len(unique) > 150:
        raise ValueError("Use at most 150 distinct skills per candidate.")
    return list(unique.values())


def tabular_records(rows: Iterable) -> Iterator[tuple[int, dict]]:
    rows = iter(rows)
    header = next(rows, ())
    columns = [str(value).strip() if value is not None else "" for value in header]
    named = [column for column in columns if column]
    if len(columns) > MAX_COLUMNS or len(set(named)) != len(named):
        raise ValueError("Use unique column headers and at most 150 columns.")
    for line, cells in enumerate(rows, 2):
        if line > 10_001:
            raise ValueError("Use at most 10,000 rows, including blank rows, after the header.")
        if len(cells) > len(columns):
            raise ValueError(f"Row {line} has more cells than the header. Quote CSV fields that contain commas.")
        if any(cell is not None and str(cell).strip() for cell in cells):
            yield line, {key: cell for key, cell in zip(columns, cells) if key}


def read_records(filename: str, content: bytes) -> Iterator[tuple[int, dict]]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".xlsx":
        from openpyxl import load_workbook
        from openpyxl.utils.exceptions import InvalidFileException

        with ZipFile(io.BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 30 * 1024 * 1024:
                raise ValueError("The workbook is too large when expanded.")
        try:
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
        except InvalidFileException as error:
            raise ValueError("The file is not a supported XLSX workbook.") from error
        try:
            if not book.worksheets:
                raise ValueError("The workbook has no worksheets.")
            sheet = book.worksheets[0]
            if sheet.max_column and sheet.max_column > MAX_COLUMNS:
                raise ValueError("Use at most 150 worksheet columns.")
            # Ignore untrusted dimension metadata and bound the number of cells read.
            sheet.reset_dimensions()
            yield from tabular_records(sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True))
        finally:
            book.close()
        return
    source = content.decode("utf-8-sig")
    if suffix == ".csv":
        yield from tabular_records(csv.reader(io.StringIO(source, newline=""), strict=True))
    elif suffix == ".jsonl":
        for line, value in enumerate(source.splitlines(), 1):
            if value.strip():
                try:
                    yield line, json.loads(value)
                except json.JSONDecodeError as error:
                    raise ValueError(f"Line {line} contains invalid JSON.") from error
    elif suffix == ".json":
        records = json.loads(source)
        if not isinstance(records, list):
            raise ValueError("A JSON file must contain an array of candidate objects.")
        yield from enumerate(records, 1)
    else:
        raise ValueError("Choose a CSV, XLSX, JSON, or JSONL file.")


def normalize_candidate(fields: dict, fallback_id: str) -> CandidateRecord:
    def label(key: str) -> str:
        value = fields.get(key)
        if value is None:
            return ""
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError(f"{key} must be a text or numeric field.")
        result = " ".join(str(value).split())
        limit = 2000 if key == "summary" else 250
        if len(result) > limit:
            raise ValueError(f"{key} must be {limit:,} characters or fewer.")
        return result

    name = label("name")
    if not name:
        raise ValueError("A candidate name is required.")
    years = label("years_experience")
    years = re.sub(r"\s*(years?|yrs?)$", "", years, flags=re.IGNORECASE)
    try:
        experience = float(years) if years else None
    except ValueError as error:
        raise ValueError("Years of experience must be a number, such as 4.5.") from error
    if experience is not None and (not math.isfinite(experience) or not 0 <= experience <= 100):
        raise ValueError("Years of experience must be between 0 and 100.")
    skills = fields.get("skills")
    open_to_work = fields.get("open_to_work")
    available = str(open_to_work).lower() if isinstance(open_to_work, bool) else label("open_to_work").casefold()
    if available not in {"", "true", "false", "yes", "no", "1", "0"}:
        raise ValueError("Open to work must be yes or no.")

    def number(key: str, upper: int) -> float | None:
        value = label(key)
        if not value:
            return None
        try:
            result = float(value)
        except ValueError as error:
            raise ValueError(f"{key} must be numeric.") from error
        if not 0 <= result <= upper:
            raise ValueError(f"{key} must be between 0 and {upper}.")
        return result

    return CandidateRecord(
        id=label("id") or fallback_id,
        name=name,
        role=label("role"),
        company=label("company"),
        location=label("location"),
        years_experience=experience,
        skills=parse_skills(skills) if skills is not None else [],
        summary=label("summary"),
        open_to_work=(available in {"true", "yes", "1"}) if available else None,
        github_activity=number("github_activity", 100),
        response_time_hours=number("response_time_hours", 8760),
    )


def read_table(filename: str, content: bytes) -> tuple[list[str], list[tuple[int, dict]]]:
    columns = {}
    rows = []
    for line, raw in read_records(filename, content):
        if len(rows) >= MAX_CANDIDATES:
            raise ValueError(f"Upload at most {MAX_CANDIDATES:,} candidates per file.")
        if not isinstance(raw, dict):
            raise ValueError(f"Row {line}: Each candidate must be an object.")
        profile = raw.get("profile")
        if isinstance(profile, dict):
            raw = {**raw, **{f"profile.{key}": value for key, value in profile.items()}}
            del raw["profile"]
        if any(len(key) > 250 for key in raw):
            raise ValueError("Use column headers of 250 characters or fewer.")
        columns.update(dict.fromkeys(raw))
        if len(columns) > MAX_COLUMNS:
            raise ValueError("Use at most 150 columns.")
        rows.append((line, raw))
    if not rows:
        raise ValueError("The file contains no candidates.")
    return list(columns), rows


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    normalized = {}
    for column in columns:
        name = column.removeprefix("profile.")
        normalized.setdefault(normalize_header(name), column)
    return {
        field: next(normalized[alias] for alias in aliases if alias in normalized)
        for field, aliases in FIELD_ALIASES.items()
        if any(alias in normalized for alias in aliases)
    }


def import_candidates(filename: str, content: bytes, mapping: dict[str, str] | None = None) -> list[CandidateRecord]:
    columns, rows = read_table(filename, content)
    if mapping is None:
        mapping = suggest_mapping(columns)
    if not mapping.get("name"):
        raise ValueError("Map a source column to Candidate name.")
    if mapping.keys() - FIELD_ALIASES.keys() or set(mapping.values()) - set(columns):
        raise ValueError("The column mapping contains a field or source column that does not exist.")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Use a different source column for each field.")
    pool = []
    ids = set()
    for line, raw in rows:
        try:
            candidate = normalize_candidate({field: raw.get(column) for field, column in mapping.items()}, f"ROW-{line}")
            if candidate.id in ids:
                raise ValueError(f"Duplicate candidate ID {candidate.id!r}.")
        except ValueError as error:
            raise ValueError(f"Row {line}: {error}") from error
        ids.add(candidate.id)
        pool.append(candidate)
    return pool
