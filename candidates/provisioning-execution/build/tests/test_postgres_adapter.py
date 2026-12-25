"""Enforce TLS identity and read-only mode for the FusionPBX adapter."""
import os
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
import psycopg

from app import postgres_adapter
from app import writer_adapter
from app import connectors


class PostgresAdapterSecurityTests(unittest.TestCase):
    def test_writer_duplicate_error_is_reported_as_conflict(self):
        row = dict(self.row, connector_enabled=True,
                   certificate="TEST CA", connector_password_cipher="encrypted")
        _, _, context = self.connection_mocks(read_only="off")
        with patch.dict(os.environ, {"RVM_PBX_ALLOWED_IPS": "10.0.0.9"}), \
             patch.object(writer_adapter, "_writer_password", return_value="synthetic"), \
             patch.object(writer_adapter.psycopg, "connect", return_value=context):
            with self.assertRaises(HTTPException) as raised:
                with writer_adapter.connection(row):
                    raise psycopg.errors.UniqueViolation("synthetic duplicate")
        self.assertEqual(raised.exception.status_code, 409)

    def test_writer_rejects_changed_configuration_before_remote_write(self):
        row = {"id": "test-server", "enabled": True,
               "connector_enabled": True, "revision": 1}
        for change in ({"revision": 2}, {"enabled": False},
                       {"connector_enabled": False}):
            operation = MagicMock()
            with self.subTest(change=change), \
                 patch.object(connectors, "engine") as engine, \
                 patch.object(connectors, "get_row", return_value=dict(row, **change)):
                with self.assertRaises(HTTPException) as raised:
                    connectors._run_writer(row, operation)
                self.assertEqual(raised.exception.status_code, 409)
                operation.assert_not_called()

    def test_writer_holds_registry_lock_during_remote_write(self):
        row = {"id": "test-server", "enabled": True,
               "connector_enabled": True, "revision": 1}
        with patch.object(connectors, "engine") as engine, \
             patch.object(connectors, "get_row", return_value=row):
            context = engine.begin.return_value
            db = context.__enter__.return_value
            def operation(adapter):
                self.assertIs(adapter, writer_adapter)
                self.assertIn("FOR UPDATE", str(db.execute.call_args.args[0]))
                context.__exit__.assert_not_called()
                return {"changed": True}
            self.assertEqual(connectors._run_writer(row, operation), {"changed": True})
            context.__exit__.assert_called_once()

    def test_writer_partial_update_and_unknown_field_rejection(self):
        self.assertEqual(writer_adapter._clean_payload(
            "extension", {"description": "Updated label"}, "update"),
            {"description": "Updated label"})
        with self.assertRaises(HTTPException):
            writer_adapter._clean_payload("extension", {"description": "Missing number"})
        with self.assertRaises(HTTPException):
            writer_adapter._clean_payload("extension", {"domain_uuid": "other"}, "update")

    def setUp(self):
        self.row = {
            "enabled": True,
            "host": "10.0.0.9",
            "password_cipher": "encrypted-test-value",
            "certificate": "TEST CA CERTIFICATE PEM",
        }
        self.cipher = MagicMock()
        self.cipher.decrypt.return_value = b"synthetic-test-password"

    def connection_mocks(self, *, read_only="on", tls=True):
        conn = MagicMock()
        cursor = MagicMock()
        cursor.fetchone.return_value = {"ro": read_only, "ssl": tls}
        conn.cursor.return_value.__enter__.return_value = cursor
        connect_context = MagicMock()
        connect_context.__enter__.return_value = conn
        return conn, cursor, connect_context

    def test_connection_requires_verified_tls_and_read_only_transaction(self):
        conn, cursor, connect_context = self.connection_mocks()
        with patch.dict(os.environ, {"RVM_PBX_ALLOWED_IPS": "10.0.0.9"}), \
             patch.object(postgres_adapter, "cipher", return_value=self.cipher), \
             patch.object(postgres_adapter.psycopg, "connect", return_value=connect_context) as connect:
            with postgres_adapter.connection(self.row) as actual:
                self.assertIs(actual, conn)
                self.assertEqual(connect.call_count, 1)
                kwargs = connect.call_args.kwargs
                self.assertEqual(kwargs["host"], "10.0.0.9")
                self.assertEqual(kwargs["sslmode"], "verify-full")
                self.assertIn("default_transaction_read_only=on", kwargs["options"])
                self.assertEqual(kwargs["application_name"], "rex-pbx-discovery")
                with open(kwargs["sslrootcert"], encoding="utf-8") as cert:
                    self.assertEqual(cert.read(), "TEST CA CERTIFICATE PEM\n")
                cursor.execute.assert_called_once_with(
                    "SELECT current_setting('transaction_read_only') AS ro, ssl "
                    "FROM pg_stat_ssl WHERE pid=pg_backend_pid()"
                )
                self.assertEqual(conn.isolation_level, psycopg.IsolationLevel.REPEATABLE_READ)

    def test_refuses_non_read_only_or_non_tls_sessions(self):
        for read_only, tls in (("off", True), ("on", False), ("off", False)):
            with self.subTest(read_only=read_only, tls=tls):
                _, _, connect_context = self.connection_mocks(read_only=read_only, tls=tls)
                with patch.dict(os.environ, {"RVM_PBX_ALLOWED_IPS": "10.0.0.9"}), \
                     patch.object(postgres_adapter, "cipher", return_value=self.cipher), \
                     patch.object(postgres_adapter.psycopg, "connect", return_value=connect_context):
                    with self.assertRaises(HTTPException) as raised:
                        with postgres_adapter.connection(self.row):
                            self.fail("Unsafe source connection must not be yielded")
                self.assertEqual(raised.exception.status_code, 503)
                self.assertEqual(raised.exception.detail, "Unsafe PBX connection")

    def test_enrolled_connector_account_is_used_for_read_only_discovery(self):
        _, _, connect_context = self.connection_mocks()
        enrolled = dict(self.row, connector_enabled=True,
                        connector_username="rvm_connector",
                        connector_password_cipher="encrypted-connector-value")
        connector_cipher = MagicMock()
        connector_cipher.decrypt.return_value = b"connector-password"
        with patch.dict(os.environ, {"RVM_PBX_ALLOWED_IPS": "10.0.0.9"}), \
             patch.object(postgres_adapter, "cipher", return_value=connector_cipher), \
             patch.object(postgres_adapter.psycopg, "connect", return_value=connect_context) as connect:
            with postgres_adapter.connection(enrolled):
                pass
        self.assertEqual(connect.call_args.kwargs["user"], "rvm_connector")
        self.assertEqual(connect.call_args.kwargs["password"], "connector-password")

    def test_tls_verification_failure_has_no_insecure_fallback(self):
        with patch.dict(os.environ, {"RVM_PBX_ALLOWED_IPS": "10.0.0.9"}), \
             patch.object(postgres_adapter, "cipher", return_value=self.cipher), \
             patch.object(postgres_adapter.psycopg, "connect",
                          side_effect=psycopg.OperationalError("certificate mismatch")) as connect:
            with self.assertRaises(HTTPException) as raised:
                with postgres_adapter.connection(self.row):
                    self.fail("TLS failure must not yield a connection")
        self.assertEqual(raised.exception.status_code, 503)
        self.assertNotIn("synthetic-test-password", str(raised.exception))
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(connect.call_args.kwargs["sslmode"], "verify-full")

    def test_disabled_or_unapproved_host_is_rejected_before_connecting(self):
        _, _, connect_context = self.connection_mocks()
        for row, expected in ((dict(self.row, enabled=False), 409), (self.row, 403)):
            with self.subTest(expected=expected), \
                 patch.dict(os.environ, {"RVM_PBX_ALLOWED_IPS": "192.0.2.1"}), \
                 patch.object(postgres_adapter, "cipher", return_value=self.cipher), \
                 patch.object(postgres_adapter.psycopg, "connect", return_value=connect_context) as connect:
                with self.assertRaises(HTTPException) as raised:
                    with postgres_adapter.connection(row):
                        self.fail("Disabled or unapproved host must not connect")
                self.assertEqual(raised.exception.status_code, expected)
                connect.assert_not_called()


def run():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PostgresAdapterSecurityTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise AssertionError("PostgreSQL adapter security tests failed")


if __name__ == "__main__":
    run()
