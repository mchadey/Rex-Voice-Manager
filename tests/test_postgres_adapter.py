"""Enforce TLS identity and read-only mode for the FusionPBX adapter."""
import os
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
import psycopg

from app import postgres_adapter


class PostgresAdapterSecurityTests(unittest.TestCase):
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
