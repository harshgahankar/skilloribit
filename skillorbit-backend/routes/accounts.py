import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator

from workspace_store import DAY, DEFAULT_RETENTION, database

router = APIRouter()
bearer = HTTPBearer(auto_error=False)
RetentionDays = Literal[7, 30, 90]
TOKEN = re.compile(r"[0-9a-f]{64}")
SESSION_SECONDS = DAY


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128, repr=False)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address.")
        return value


class Registration(Credentials):
    previous_workspace_token: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$", repr=False)


class Account(BaseModel):
    id: str
    email: str
    retention_days: RetentionDays


class Retention(BaseModel):
    retention_days: RetentionDays


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def throttle(request: Request):
    client = token_hash(request.client.host if request.client else "unknown")
    now = int(time.time())
    with database() as connection:
        row = connection.execute(
            "INSERT INTO auth_attempts VALUES (?, 1, ?) ON CONFLICT(client_key) DO UPDATE SET "
            "attempts = CASE WHEN expires_at <= ? THEN 1 ELSE attempts + 1 END, "
            "expires_at = CASE WHEN expires_at <= ? THEN excluded.expires_at ELSE expires_at END "
            "RETURNING attempts, expires_at",
            (client, now + 300, now, now),
        ).fetchone()
    if row["attempts"] > 30:
        raise HTTPException(429, "Too many sign-in or registration attempts. Try again in a few minutes.",
                            headers={"Retry-After": str(max(1, row["expires_at"] - now))})


def session_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if not credentials or not TOKEN.fullmatch(credentials.credentials):
        raise HTTPException(401, "Sign in to use your workspace.", headers={"WWW-Authenticate": "Bearer"})
    return token_hash(credentials.credentials)


Session = Annotated[str, Depends(session_token)]


def current_account(session: Session) -> Account:
    with database() as connection:
        account = connection.execute(
            "SELECT a.id, a.email, a.retention_days FROM accounts a JOIN account_sessions s "
            "ON s.account_id = a.id WHERE s.token_hash = ? AND s.expires_at > ?",
            (session, int(time.time())),
        ).fetchone()
    if not account:
        raise HTTPException(401, "Your session expired. Sign in again.", headers={"WWW-Authenticate": "Bearer"})
    return Account(**dict(account))


CurrentAccount = Annotated[Account, Depends(current_account)]


def create_session(connection, account_id: str) -> str:
    token = secrets.token_hex(32)
    connection.execute(
        "INSERT INTO account_sessions VALUES (?, ?, ?)",
        (token_hash(token), account_id, int(time.time()) + SESSION_SECONDS),
    )
    return token


@router.post("/register", status_code=201, dependencies=[Depends(throttle)])
def register(body: Registration):
    account_id = secrets.token_hex(16)
    salt = secrets.token_bytes(16)
    digest = password_hash(body.password, salt)
    with database() as connection:
        try:
            connection.execute(
                "INSERT INTO accounts VALUES (?, ?, ?, ?, ?)",
                (account_id, body.email, salt, digest, DEFAULT_RETENTION),
            )
        except sqlite3.IntegrityError as error:
            raise HTTPException(409, "An account with this email already exists.") from error
        if body.previous_workspace_token:
            connection.execute(
                "UPDATE candidate_workspaces SET workspace_key = ? WHERE workspace_key = ? AND expires_at > ?",
                (account_id, token_hash(body.previous_workspace_token), int(time.time())),
            )
        return {"token": create_session(connection, account_id)}


@router.post("/login", dependencies=[Depends(throttle)])
def login(body: Credentials):
    with database() as connection:
        account = connection.execute("SELECT * FROM accounts WHERE email = ?", (body.email,)).fetchone()
        digest = password_hash(body.password, account["salt"] if account else bytes(16))
        if not hmac.compare_digest(digest, account["password_hash"] if account else bytes(32)) or not account:
            raise HTTPException(401, "Email or password is incorrect.")
        return {"token": create_session(connection, account["id"])}


@router.post("/logout")
def logout(session: Session):
    with database() as connection:
        connection.execute("DELETE FROM account_sessions WHERE token_hash = ?", (session,))
    return {"signed_out": True}


@router.get("/me", response_model=Account)
def me(account: CurrentAccount):
    return account


@router.put("/retention", response_model=Account)
def set_retention(body: Retention, account: CurrentAccount):
    with database() as connection:
        connection.execute("UPDATE accounts SET retention_days = ? WHERE id = ?", (body.retention_days, account.id))
        now = int(time.time())
        connection.execute(
            "DELETE FROM candidate_workspaces WHERE workspace_key = ? "
            "AND (expires_at <= ? OR uploaded_at + ? <= ?)",
            (account.id, now, body.retention_days * DAY, now),
        )
        connection.execute(
            "UPDATE candidate_workspaces SET expires_at = uploaded_at + ? WHERE workspace_key = ?",
            (body.retention_days * DAY, account.id),
        )
    return account.model_copy(update={"retention_days": body.retention_days})
