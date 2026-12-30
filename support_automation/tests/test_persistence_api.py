"""Exercise the real storage adapter through the HTTP API.

Set SUPPORT_TEST_DATABASE_URL to a disposable PostgreSQL database to run
these same tests against PostgreSQL. Only synthetic records are inserted.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError

from support_automation.api import app


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.url = os.getenv("SUPPORT_TEST_DATABASE_URL") or URL.create(
            "sqlite", database=str(Path(directory.name) / "tickets.sqlite")
        ).render_as_string(hide_password=False)
        self.ticket_id = "T-" + uuid4().hex
        self.payload = {"ticket_id": self.ticket_id, "message": "Refund requested"}

    def client(self):
        return TestClient(app)

    def test_round_trip_survives_restart_and_no_message_column(self):
        with patch.dict(os.environ, {"SUPPORT_DATABASE_URL": self.url}):
            with self.client() as client:
                response = client.post("/tickets/triage", json=self.payload)
                self.assertEqual(response.status_code, 200)
                expected = response.json()
            with self.client() as client:
                response = client.get("/tickets/classification", params={"ticket_id": self.ticket_id})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), expected)
                self.assertNotIn("message", response.json())
        engine = create_engine(self.url)
        self.addCleanup(engine.dispose)
        columns = inspect(engine).get_columns("ticket_classifications")
        self.assertNotIn("message", [column["name"] for column in columns])

    def test_duplicate_conflict_and_missing_record(self):
        with patch.dict(os.environ, {"SUPPORT_DATABASE_URL": self.url}):
            with self.client() as client:
                first = client.post("/tickets/triage", json=self.payload)
                self.assertEqual(first.status_code, 200)
                duplicate = client.post("/tickets/triage", json=dict(self.payload, message="Hacked"))
                self.assertEqual(duplicate.status_code, 409)
                self.assertEqual(client.get("/tickets/classification", params={"ticket_id": self.ticket_id}).json(), first.json())
                self.assertEqual(client.get("/tickets/classification", params={"ticket_id": "missing-" + uuid4().hex}).status_code, 404)

    def test_invalid_input_not_stored(self):
        with patch.dict(os.environ, {"SUPPORT_DATABASE_URL": self.url}):
            with self.client() as client:
                self.assertEqual(client.post("/tickets/triage", json=dict(self.payload, message=" ")).status_code, 422)
                self.assertEqual(client.get("/tickets/classification", params={"ticket_id": self.ticket_id}).status_code, 404)

    def test_storage_error_is_sanitized(self):
        with patch.dict(os.environ, {"SUPPORT_DATABASE_URL": self.url}):
            with self.client() as client:
                with patch("support_automation.api.save_classification", side_effect=OperationalError("private sql", {}, Exception("private detail"))):
                    response = client.post("/tickets/triage", json=self.payload)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json(), {"detail": "Storage unavailable."})

    def test_unconfigured_api_remains_stateless(self):
        with patch.dict(os.environ, {"SUPPORT_DATABASE_URL": ""}):
            with self.client() as client:
                self.assertEqual(client.post("/tickets/triage", json=self.payload).status_code, 200)
                self.assertEqual(client.get("/tickets/classification", params={"ticket_id": self.ticket_id}).status_code, 503)
