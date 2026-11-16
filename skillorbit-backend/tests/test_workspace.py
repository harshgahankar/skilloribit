import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from fastapi.testclient import TestClient

from main import app
from routes import workspace
from routes.accounts import token_hash
from workspace_store import DAY, database, purge_expired


class StartupTests(unittest.TestCase):
    def test_app_import_does_not_load_ml_runtimes(self):
        backend = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [
                sys.executable, "-c",
                "import sys; import main; "
                "heavy = {'torch', 'transformers', 'spacy', 'shap', 'xgboost', 'faiss', 'pandas', 'numpy'}; "
                "assert not heavy.intersection(sys.modules), heavy.intersection(sys.modules); "
                "assert '/api/candidates/rank' in main.app.openapi()['paths']",
            ],
            cwd=backend, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("workspace_store.DATABASE", Path(directory) / "workspaces.sqlite"))
        self.client = self.enterContext(TestClient(app))
        self.first = self.register("first@example.com")
        self.second = self.register("second@example.com")
        self.dataset = "/api/workspace/dataset"
        self.rank = "/api/workspace/rank"

    def register(self, email, **extra):
        response = self.client.post("/api/account/register", json={
            "email": email, "password": "test-only-passphrase", **extra,
        })
        self.assertEqual(response.status_code, 201, response.text)
        return {"Authorization": f"Bearer {response.json()['token']}"}

    def upload(self, filename, content, headers=None):
        return self.client.put(
            self.dataset, params={"filename": filename}, content=content, headers=headers or self.first
        )

    def test_upload_isolation_ranking_and_deletion(self):
        self.assertEqual(self.client.get(self.dataset).status_code, 401)
        self.assertIsNone(self.client.get(self.dataset, headers=self.first).json())
        upload = self.upload(
            "team.csv",
            b'id,name,role,yoe,skills\n1,Maya,Engineer,4.5,"SQL;C++;sql"\n2,Sam,Analyst,,SQLite\n',
        )
        self.assertEqual(upload.status_code, 200, upload.text)
        self.assertEqual(upload.headers["cache-control"], "no-store")
        data = upload.json()
        candidates = self.client.get("/api/candidates/", headers=self.first)
        self.assertEqual(candidates.status_code, 200, candidates.text)
        self.assertEqual([item["name"] for item in candidates.json()], ["Maya", "Sam"])
        self.assertEqual(self.client.get("/api/candidates/", headers=self.second).json(), [])
        self.assertEqual(self.client.get("/api/candidates/1", headers=self.second).status_code, 404)
        self.assertEqual(data["candidates"][0]["years_experience"], 4.5)
        self.assertEqual(data["top_skills"], [["SQL", 1], ["C++", 1], ["SQLite", 1]])
        self.assertIsNone(self.client.get(self.dataset, headers=self.second).json())

        request = {"revision": data["revision"], "job_description": "We use C++ and SQL."}
        self.assertEqual(self.client.post(self.rank, headers=self.second, json=request).status_code, 404)
        ranked = self.client.post(self.rank, headers=self.first, json=request)
        self.assertEqual(ranked.status_code, 200, ranked.text)
        self.assertEqual(ranked.json()["results"], [
            {"id": "1", "matched_skills": ["C++", "SQL"], "missing_required_skills": [], "score": 100},
            {"id": "2", "matched_skills": [], "missing_required_skills": [], "score": 0},
        ])
        request["required_skills"] = "SQL, Snowflake"
        request["job_description"] = ""
        explicit = self.client.post(self.rank, headers=self.first, json=request)
        self.assertEqual(explicit.json()["results"][0]["score"], 50)
        self.assertEqual(self.client.delete(self.dataset, headers=self.first).json(), {"deleted": True})
        self.assertIsNone(self.client.get(self.dataset, headers=self.first).json())
        self.assertEqual(self.client.get("/api/candidates/", headers=self.first).json(), [])

    def test_failed_replacement_keeps_previous_upload_and_stale_rank_is_rejected(self):
        initial = self.upload("team.json", b'[{"name":"Maya","skills":["Python"]}]').json()
        invalid = self.upload("bad.csv", b"id,name,skills\n1,Maya,SQL\n1,Sam,Python\n")
        self.assertEqual(invalid.status_code, 422)
        self.assertIn("Duplicate candidate ID", invalid.json()["detail"])
        self.assertEqual(self.client.get(self.dataset, headers=self.first).json(), initial)

        replacement = self.upload(
            "team.jsonl", b'{"candidate_id":"B","profile":{"anonymized_name":"Sam"},"skills":[{"name":"Go"}]}\n'
        )
        self.assertEqual(replacement.status_code, 200, replacement.text)
        self.assertEqual(replacement.json()["candidates"][0]["skills"], ["Go"])
        stale = self.client.post(
            self.rank, headers=self.first, json={"revision": initial["revision"], "required_skills": "Go"}
        )
        self.assertEqual(stale.status_code, 409)

    def test_size_and_file_type_validation(self):
        self.assertEqual(self.upload("invalid.xlsx", b"not a workbook").status_code, 422)
        self.assertEqual(self.upload("invalid.txt", b"text").status_code, 415)
        self.assertEqual(self.upload("large.csv", b"x" * (workspace.MAX_BYTES + 1)).status_code, 413)

    def test_preview_mapping_and_alias_ranking(self):
        content = b"Person,Competencies,Employer\nMaya,JS,Acme\nSam,React;Postgres,Other\n"
        preview = self.client.post("/api/workspace/preview", params={"filename": "export.csv"},
                                   content=content, headers=self.first)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["columns"], ["Person", "Competencies", "Employer"])
        self.assertEqual(preview.json()["rows"][0], ["Maya", "JS", "Acme"])
        self.assertIsNone(self.client.get(self.dataset, headers=self.first).json())
        self.assertEqual(self.upload("export.csv", content).status_code, 422)
        mapping = {"name": "Person", "skills": "Competencies", "company": "Employer"}
        headers = {**self.first, "X-Column-Mapping": quote(json.dumps(mapping), safe="")}
        result = self.upload("export.csv", content, headers)
        self.assertEqual(result.status_code, 200, result.text)
        data = result.json()
        self.assertEqual(data["candidates"][0]["company"], "Acme")
        self.assertEqual(data["top_skills"][0], ["JavaScript", 1])

        rank = self.client.post(self.rank, headers=self.first, json={
            "revision": data["revision"], "required_skills": "JavaScript, JS",
            "job_description": "Use JS, React and PostgreSQL.",
        })
        self.assertEqual(rank.status_code, 200, rank.text)
        self.assertEqual(rank.json()["required_skills"], ["JavaScript"])
        first, second = rank.json()["results"]
        self.assertGreater(second["score"], first["score"])
        self.assertEqual(first["matched_skills"], ["JavaScript"])
        self.assertEqual(second["missing_required_skills"], ["JavaScript"])

    def test_account_sessions_and_retention(self):
        self.upload("one.csv", b"name,skills\nMaya,SQL\n")
        invalid = self.client.post("/api/account/login", json={
            "email": "first@example.com", "password": "incorrect-test-passphrase",
        })
        self.assertEqual(invalid.status_code, 401)
        login = self.client.post("/api/account/login", json={
            "email": "FIRST@example.com", "password": "test-only-passphrase",
        })
        self.assertEqual(login.status_code, 200)
        other_device = {"Authorization": f"Bearer {login.json()['token']}"}
        self.assertEqual(self.client.get(self.dataset, headers=other_device).json()["filename"], "one.csv")
        self.client.post("/api/account/logout", headers=self.first)
        self.assertEqual(self.client.get(self.dataset, headers=self.first).status_code, 401)
        self.assertEqual(self.client.get("/api/account/me", headers=other_device).json()["retention_days"], 30)
        with database() as connection:
            connection.execute("UPDATE candidate_workspaces SET uploaded_at = ?", (int(time.time()) - 8 * DAY,))
        updated = self.client.put("/api/account/retention", json={"retention_days": 7}, headers=other_device)
        self.assertEqual(updated.json()["retention_days"], 7)
        self.assertIsNone(self.client.get(self.dataset, headers=other_device).json())
        self.upload("new.csv", b"name,skills\nMaya,SQL\n", other_device)
        with database() as connection:
            row = connection.execute("SELECT uploaded_at, expires_at FROM candidate_workspaces").fetchone()
            self.assertEqual(row["expires_at"] - row["uploaded_at"], 7 * DAY)
            connection.execute("UPDATE candidate_workspaces SET expires_at = 0")
        self.assertIsNone(self.client.get(self.dataset, headers=other_device).json())
        purge_expired()
        with database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM candidate_workspaces").fetchone()[0], 0)
            connection.execute("UPDATE account_sessions SET expires_at = 0")
        self.assertEqual(self.client.get(self.dataset, headers=other_device).status_code, 401)

    def test_claims_legacy_upload_and_never_accepts_legacy_token_as_auth(self):
        token = "a" * 64
        now = int(time.time())
        with database() as connection:
            connection.execute("INSERT INTO candidate_workspaces VALUES (?, ?, ?, ?, ?)",
                               (token_hash(token), "old.csv", "[]", now, now + DAY))
        self.assertEqual(self.client.get(self.dataset, headers={"X-Workspace-Token": token}).status_code, 401)
        headers = self.register("existing-browser@example.com", previous_workspace_token=token)
        self.assertEqual(self.client.get(self.dataset, headers=headers).json()["filename"], "old.csv")
        other = self.register("another@example.com", previous_workspace_token=token)
        self.assertIsNone(self.client.get(self.dataset, headers=other).json())
