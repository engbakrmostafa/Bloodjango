"""Regression coverage for mismatched Windows setup and desktop tokens."""
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from bloodjango import db


class PrivateState(unittest.TestCase):
    def test_elevated_first_run_does_not_create_private_state(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / ".state"
            with patch.object(db, "STATE", state), patch.object(db, "_windows_admin", return_value=True), patch.dict(db.os.environ, BJ_ENV="development"):
                with self.assertRaisesRegex(db.Problem, "normal Windows session"):
                    db._prepare_local_state(local_setup=True)
                self.assertFalse(state.exists())

    def test_isolated_windows_jobs_can_create_their_own_state(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / ".state"
            with patch.object(db, "STATE", state), patch.object(db, "_windows_admin", return_value=True):
                db._prepare_local_state(local_setup=False)
                self.assertTrue(state.is_dir())

    def test_user_setup_and_existing_state(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / ".state"
            with patch.object(db, "STATE", state):
                with patch.object(db, "_windows_admin", return_value=False):
                    db._prepare_local_state(local_setup=True)
                key = state / "master.key"
                key.write_bytes(b"test")
                with patch.object(db, "_windows_admin", return_value=True):
                    db._prepare_local_state(local_setup=True)
                self.assertEqual(key.read_bytes(), b"test")

    def test_inaccessible_database_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / ".state"
            state.mkdir()
            (state / "local.sqlite3").mkdir()
            key = state / "master.key"
            key.write_bytes(b"test")
            with patch.object(db, "STATE", state), patch.object(db, "PG", None):
                with self.assertRaisesRegex(db.Problem, "Modify access"):
                    with db.connect():
                        self.fail("unexpected connection")
                self.assertEqual(key.read_bytes(), b"test")

    def test_other_sqlite_errors_propagate(self):
        with patch.object(db, "PG", None), patch.object(sqlite3, "connect", side_effect=sqlite3.OperationalError("other")):
            with self.assertRaisesRegex(sqlite3.OperationalError, "other"):
                with db.connect():
                    self.fail("unexpected connection")
