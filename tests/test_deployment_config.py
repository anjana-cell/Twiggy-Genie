import asyncio
import unittest

from mcp.server.transport_security import TransportSecurityMiddleware
from starlette.requests import Request
from fastapi.testclient import TestClient

from app.database import _database_url_from_env
from app.main import (
    FRONTEND_ORIGIN,
    MCP_SERVER_URL as MAIN_MCP_SERVER_URL,
    app,
    _mcp_transport_security_settings,
    _validated_frontend_origin,
)
from app.mcp_server import (
    MCP_ISSUER_URL,
    MCP_RESOURCE_SERVER_URL,
    MCP_SERVER_URL,
    _mcp_auth_urls,
)


class DatabaseUrlConfigurationTests(unittest.TestCase):
    def test_normalizes_hosted_postgresql_url_and_preserves_options(self):
        url = _database_url_from_env(
            {
                "DATABASE_URL": (
                    "postgresql://food%40user:p%3Ass@db.example:5432/twiggy"
                    "?sslmode=require"
                )
            }
        )

        self.assertEqual(url.drivername, "postgresql+psycopg")
        self.assertEqual(url.username, "food@user")
        self.assertEqual(url.password, "p:ss")
        self.assertEqual(url.host, "db.example")
        self.assertEqual(url.database, "twiggy")
        self.assertEqual(url.query, {"sslmode": "require"})

    def test_normalizes_legacy_postgres_scheme(self):
        url = _database_url_from_env(
            {"DATABASE_URL": "postgres://user:pass@db.example/twiggy"}
        )

        self.assertEqual(url.drivername, "postgresql+psycopg")

    def test_requires_hosted_database_url_to_include_host_and_database(self):
        for configured_url in (
            "postgresql:///twiggy",
            "postgresql://user:pass@db.example",
        ):
            with self.subTest(database_url=configured_url):
                with self.assertRaisesRegex(
                    RuntimeError,
                    "DATABASE_URL must include a PostgreSQL host and database",
                ):
                    _database_url_from_env({"DATABASE_URL": configured_url})

    def test_preserves_local_db_component_configuration(self):
        url = _database_url_from_env(
            {
                "DB_USER": "local-user",
                "DB_PASSWORD": "local-pass",
                "DB_HOST": "localhost",
                "DB_NAME": "twiggy",
            }
        )

        self.assertEqual(url.drivername, "postgresql+psycopg")
        self.assertEqual(url.port, 5432)
        self.assertEqual(url.username, "local-user")
        self.assertEqual(url.host, "localhost")

    def test_requires_database_url_on_render_instead_of_using_local_fields(self):
        with self.assertRaisesRegex(
            RuntimeError,
            "DATABASE_URL is required in the Render environment",
        ):
            _database_url_from_env(
                {
                    "RENDER": "true",
                    "DB_USER": "local-user",
                    "DB_PASSWORD": "local-pass",
                    "DB_HOST": "localhost",
                    "DB_NAME": "twiggy",
                }
            )

    def test_rejects_non_postgresql_database_urls(self):
        with self.assertRaisesRegex(RuntimeError, "must use PostgreSQL"):
            _database_url_from_env({"DATABASE_URL": "mysql://db.example/twiggy"})

    def test_rejects_malformed_database_urls_without_echoing_them(self):
        for invalid_url in ("://no-scheme", "postgresql://host:bad/twiggy"):
            with self.subTest(database_url=invalid_url):
                with self.assertRaisesRegex(
                    RuntimeError,
                    "DATABASE_URL must be a valid PostgreSQL connection URL",
                ):
                    _database_url_from_env({"DATABASE_URL": invalid_url})

    def test_requires_database_url_or_complete_local_fields(self):
        with self.assertRaisesRegex(RuntimeError, "DB_USER"):
            _database_url_from_env({})


class DeploymentEndpointConfigurationTests(unittest.TestCase):
    def test_frontend_origin_is_normalized_and_rejects_wildcards_or_paths(self):
        self.assertEqual(
            _validated_frontend_origin("https://twiggy.example/"),
            "https://twiggy.example",
        )
        for invalid_origin in (
            "*",
            "https://twiggy.example/app",
            "https://twiggy.example:bad",
            "file:///tmp",
        ):
            with self.subTest(origin=invalid_origin):
                with self.assertRaises(RuntimeError):
                    _validated_frontend_origin(invalid_origin)

    def test_cors_preflight_allows_only_the_configured_origin(self):
        client = TestClient(app)
        allowed = client.options(
            "/api/eval/token",
            headers={
                "Origin": FRONTEND_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        denied = client.options(
            "/api/eval/token",
            headers={
                "Origin": "https://unconfigured.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        disallowed_method = client.options(
            "/api/eval/token",
            headers={
                "Origin": FRONTEND_ORIGIN,
                "Access-Control-Request-Method": "PUT",
            },
        )

        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(
            allowed.headers["access-control-allow-origin"],
            FRONTEND_ORIGIN,
        )
        self.assertEqual(
            set(allowed.headers["access-control-allow-methods"].split(", ")),
            {"DELETE", "GET", "POST"},
        )
        self.assertTrue(
            {"authorization", "content-type"}.issubset(
                {
                    header.strip().lower()
                    for header in allowed.headers[
                        "access-control-allow-headers"
                    ].split(",")
                }
            )
        )
        self.assertEqual(denied.status_code, 400)
        self.assertNotIn("access-control-allow-origin", denied.headers)
        self.assertEqual(disallowed_method.status_code, 400)

    def test_mcp_transport_allows_render_host_and_configured_origin_only(self):
        frontend_origin = "https://twiggy-genie.vercel.app"
        settings = _mcp_transport_security_settings(
            "https://twiggy-genie-lyws.onrender.com/mcp",
            frontend_origin,
        )
        middleware = TransportSecurityMiddleware(settings)

        def validate_request(host, origin):
            scope = {
                "type": "http",
                "method": "POST",
                "scheme": "https",
                "path": "/mcp",
                "headers": [
                    (b"host", host.encode()),
                    (b"origin", origin.encode()),
                    (b"content-type", b"application/json"),
                ],
            }
            return asyncio.run(
                middleware.validate_request(Request(scope), is_post=True)
            )

        self.assertTrue(settings.enable_dns_rebinding_protection)
        self.assertIsNone(
            validate_request(
                "twiggy-genie-lyws.onrender.com",
                frontend_origin,
            )
        )
        self.assertIsNone(
            validate_request("localhost:8000", "http://localhost:5173")
        )
        self.assertEqual(
            validate_request("attacker.example", frontend_origin).status_code,
            421,
        )
        self.assertEqual(
            validate_request(
                "twiggy-genie-lyws.onrender.com",
                "https://unconfigured.example",
            ).status_code,
            403,
        )

    def test_main_imports_configured_mcp_url_and_derived_auth_urls(self):
        self.assertEqual(MAIN_MCP_SERVER_URL, MCP_SERVER_URL)
        self.assertEqual(
            (MCP_ISSUER_URL, MCP_RESOURCE_SERVER_URL),
            _mcp_auth_urls(MCP_SERVER_URL),
        )

    def test_mcp_auth_urls_derive_from_local_and_render_endpoints(self):
        for server_url, expected in (
            (
                "http://localhost:8000/mcp",
                ("http://localhost:8000", "http://localhost:8000/mcp"),
            ),
            (
                "https://twiggy-genie-lyws.onrender.com/mcp",
                (
                    "https://twiggy-genie-lyws.onrender.com",
                    "https://twiggy-genie-lyws.onrender.com/mcp",
                ),
            ),
        ):
            with self.subTest(server_url=server_url):
                self.assertEqual(_mcp_auth_urls(server_url), expected)

        with self.assertRaisesRegex(RuntimeError, "MCP_SERVER_URL"):
            _mcp_auth_urls("https://user:secret@api.example/mcp")
        with self.assertRaisesRegex(RuntimeError, "MCP_SERVER_URL"):
            _mcp_auth_urls("https://[malformed")
        with self.assertRaisesRegex(RuntimeError, "MCP_SERVER_URL"):
            _mcp_auth_urls("https://api.example:bad/mcp")


if __name__ == "__main__":
    unittest.main()
