"""HTTP, OAuth, MCP and browser acceptance checks against a disposable PostgreSQL database."""

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.parse import parse_qs, urlsplit

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]
CALLBACK = "https://claude.ai/api/mcp/auth_callback"


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin_dsn = os.environ["TEST_DATABASE_URL"]
        cls.database = "cca_test_" + secrets.token_hex(8)
        cls.dsn = make_conninfo(cls.admin_dsn, dbname=cls.database)
        with psycopg.connect(cls.admin_dsn, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cls.database)))
        cls.addClassCleanup(cls.drop_database)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.password = secrets.token_hex(32)
        cls.key = secrets.token_hex(32)
        cls.log = tempfile.TemporaryFile(mode="w+")
        cls.addClassCleanup(cls.log.close)
        cls.server = None
        cls.addClassCleanup(cls.stop)
        cls.start()

    @classmethod
    def drop_database(cls):
        with psycopg.connect(cls.admin_dsn, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(cls.database)))

    @classmethod
    def start(cls, **overrides):
        settings = os.environ | {
            "DATABASE_URL": cls.dsn, "WORKSPACE_PASSWORD": cls.password, "MCP_TOKEN": cls.key,
            "PUBLIC_BASE_URL": cls.base,
        }
        settings.update(overrides)
        cls.server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1",
             "--port", str(cls.port), "--no-access-log"],
            cwd=ROOT, env=settings, stdout=cls.log, stderr=subprocess.STDOUT,
        )
        for _ in range(100):
            if cls.server.poll() is not None:
                break
            try:
                result = httpx.get(cls.base + "/health", trust_env=False, timeout=1)
                if result.is_success and result.json()["database"] == "connected":
                    return
            except httpx.HTTPError:
                pass
            time.sleep(.1)
        cls.log.seek(0)
        raise RuntimeError(cls.log.read())

    @classmethod
    def stop(cls):
        if cls.server is not None and cls.server.poll() is None:
            cls.server.terminate()
            try:
                cls.server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                cls.server.kill()
                cls.server.wait()

    def setUp(self):
        self.agency = httpx.Client(base_url=self.base, trust_env=False)
        self.client = httpx.Client(base_url=self.base, trust_env=False)
        self.addCleanup(self.agency.close)
        self.addCleanup(self.client.close)

    def data(self, response, expected=200):
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def login(self):
        self.data(self.agency.post("/api/login", json={"password": self.password}))

    def rpc(self, method, arguments, key=None):
        response = self.client.post("/mcp", headers={
            "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + (key or self.key),
        }, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": arguments})
        reply = self.data(response)
        self.assertNotIn("error", reply)
        return reply["result"]

    def call(self, tool, arguments, *, error=None, key=None):
        result = self.rpc("tools/call", {"name": tool, "arguments": arguments}, key)
        if error:
            self.assertTrue(result["isError"], result)
            self.assertIn(error, result["content"][0]["text"])
            return None
        self.assertFalse(result.get("isError"), result)
        if "structuredContent" in result:
            return result["structuredContent"]
        return json.loads(result["content"][0]["text"])

    def fixture(self):
        return {
            "project_code": "DEMO-01", "scope_version": 1, "request_ref": secrets.token_hex(12),
            "title": "CSV export", "request_text": "Client asked for a reporting export.",
            "clause_id": "2.3", "rationale": "CSV exports are outside the signed scope.",
            "deliverables": "Export filtered reporting rows.", "hours": 12, "rate_code": "DEV-USD", "days": 2,
        }

    def draft(self, draft=None):
        return self.call("create_change_draft", {"draft": draft or self.fixture()})

    def edit(self, order, hours=10):
        return self.agency.put(f"/api/orders/{order['id']}", json={
            "revision": order["revision"], "title": "CSV export",
            "deliverables": "Export date, customer, status and totals.", "hours": hours, "days": 2,
        })

    def share(self, order):
        changed = self.data(self.agency.post(f"/api/orders/{order['id']}/share", json={"revision": order["revision"]}))
        parts = urlsplit(changed["review_url"])
        self.assertEqual(parts.path, "/review")
        self.assertTrue(parts.fragment)
        return changed, {"Authorization": "Bearer " + parts.fragment}

    def test_mcp_contract_and_workspace_auth(self):
        self.assertEqual(self.client.get("/api/workspace").status_code, 401)
        response = self.client.post("/mcp")
        self.assertEqual(response.status_code, 401)
        self.assertIn("oauth-protected-resource", response.headers["www-authenticate"])
        self.assertEqual(self.client.post("/api/login", json={"password": "incorrect"}).status_code, 401)
        oversized_secret = "sensitive-" * 60
        bad_login = self.client.post("/api/login", json={"password": oversized_secret})
        self.assertEqual(bad_login.status_code, 422)
        self.assertNotIn(oversized_secret, bad_login.text)
        self.assertEqual(self.client.post("/api/login", json={"password": self.password},
                                          headers={"Origin": "https://other.example"}).status_code, 403)
        self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                "clientInfo": {"name": "acceptance", "version": "1.0"}})
        tools = self.rpc("tools/list", {})["tools"]
        self.assertEqual({tool["name"] for tool in tools}, {"get_active_scope", "create_change_draft"})
        scope = self.call("get_active_scope", {"project_code": "DEMO-01"})
        self.assertIn("CSV exports", scope["clauses"]["2.3"])
        self.assertEqual(scope["rate_cents"], 10000)
        invalid = [(dict(scope_version=2), "Scope has changed"), (dict(clause_id="9.9"), "Unknown scope"),
                   (dict(hours=-1), "hours"), (dict(hours=1.5), "hours"), (dict(days=-1), "days"),
                   (dict(rate_code="OTHER"), "rate_code")]
        for override, expected in invalid:
            with self.subTest(override=override):
                self.call("create_change_draft", {"draft": self.fixture() | override}, error=expected)
        self.login()
        self.data(self.agency.get("/api/workspace"))
        self.data(self.agency.post("/api/logout"))
        self.assertEqual(self.agency.get("/api/workspace").status_code, 401)

    def test_idempotent_edit_approval_and_restart(self):
        self.login()
        fixture = self.fixture()
        with ThreadPoolExecutor(2) as pool:
            copies = list(pool.map(self.draft, [fixture, fixture]))
        first, second = sorted(copies, key=lambda item: not item["created"])
        self.assertEqual(first["id"], second["id"])
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["amount_cents"], 120000)
        edited = self.data(self.edit(first))
        self.assertEqual(edited["amount_cents"], 100000)
        self.assertEqual(self.edit(first).status_code, 409)
        self.assertFalse(self.draft(fixture)["created"])
        self.call("create_change_draft", {"draft": fixture | {"hours": 9}}, error="already used")
        self.stop()
        self.start()
        record = self.data(self.agency.get(f"/api/orders/{first['id']}"))
        self.assertEqual(record["revision"], edited["revision"])
        self.assertEqual(record["deliverables"], edited["deliverables"])
        shared, review = self.share(record)
        self.assertEqual(self.edit(shared).status_code, 409)
        visible = self.data(self.client.get("/api/review", headers=review))
        self.assertEqual(visible["amount_cents"], 100000)
        self.assertEqual(self.client.get("/api/review").status_code, 404)
        self.assertEqual(self.agency.get("/api/review").status_code, 404)
        legacy_token = review["Authorization"].removeprefix("Bearer ")
        self.assertEqual(self.data(self.client.get("/api/review/" + legacy_token)), visible)
        self.assertTrue({"rate_cents", "request_text", "rationale", "events", "request_fingerprint"}.isdisjoint(visible))
        for path in ("/api/workspace", f"/api/orders/{first['id']}"):
            self.assertEqual(self.client.get(path, headers=review).status_code, 401)
        self.assertEqual(self.client.post(f"/api/orders/{first['id']}/withdraw", headers=review,
                                          json={"revision": shared["revision"]}).status_code, 401)
        payload = {"revision": shared["revision"], "decision": "approved", "name": "Demo Client"}
        self.assertEqual(self.client.post("/api/review/decision", headers=review | {"Origin": "https://other.example"},
                                          json=payload).status_code, 403)
        self.assertEqual(self.client.post("/api/review/decision", headers={"Authorization": "Bearer " + self.key},
                                          json=payload).status_code, 404)
        self.assertEqual(self.client.post("/api/review/decision", headers=review, json=payload | {"revision": 1}).status_code, 409)
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _: self.client.post("/api/review/decision", headers=review, json=payload).status_code, range(2)))
        self.assertEqual(sorted(outcomes), [200, 409])
        self.assertEqual(self.client.post("/api/review/decision", headers=review, json=payload).status_code, 409)
        detail = self.data(self.agency.get(f"/api/orders/{first['id']}"))
        self.assertEqual(detail["status"], "approved")
        self.assertEqual([event["action"] for event in detail["events"]].count("Client approved"), 1)

    def test_reopened_and_expired_links(self):
        self.login()
        order, review = self.share(self.draft())
        self.data(self.client.post("/api/review/decision", headers=review, json={
            "revision": order["revision"], "decision": "changes_requested", "name": "Demo Client", "note": "Only settled rows.",
        }))
        reopened = self.data(self.agency.post(f"/api/orders/{order['id']}/withdraw", json={"revision": order["revision"]}))
        self.assertEqual(self.client.get("/api/review", headers=review).status_code, 404)
        renewed, current_review = self.share(reopened)
        self.assertNotEqual(review, current_review)
        with psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE change_orders SET expires_at=now() - interval '1 second' WHERE id=%s", (renewed["id"],))
        self.assertEqual(self.client.get("/api/review", headers=current_review).status_code, 404)
        self.assertEqual(self.client.post("/api/review/decision", headers=current_review, json={
            "revision": renewed["revision"], "decision": "approved", "name": "Demo Client",
        }).status_code, 404)

    def test_legacy_database_migration_is_repeatable(self):
        self.login()
        draft = self.draft(self.fixture() | {"title": "Legacy CRM order", "hours": 8})
        csv = self.draft(self.fixture() | {"title": "Legacy CSV order", "hours": 12})
        saved = self.data(self.edit(csv))
        approved, credential = self.share(saved)
        self.data(self.client.post("/api/review/decision", headers=credential, json={
            "revision": approved["revision"], "decision": "approved", "name": "Legacy Client",
        }))
        ids = (draft["id"], approved["id"])

        def snapshots():
            with psycopg.connect(self.dsn) as conn:
                return (
                    conn.execute("SELECT * FROM change_orders WHERE id IN (%s,%s) ORDER BY id", ids).fetchall(),
                    conn.execute("SELECT * FROM change_events WHERE change_id IN (%s,%s) ORDER BY id", ids).fetchall(),
                )

        original = snapshots()
        self.stop()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("DROP INDEX change_orders_project_created_idx")
            conn.execute("DROP TABLE project_scopes, projects")
        for _ in range(2):
            self.start()
            self.assertEqual(snapshots(), original)
            scope = self.call("get_active_scope", {"project_code": "DEMO-01"})
            self.assertEqual(scope["scope_version"], 1)
            self.assertEqual(scope["rate_cents"], 10000)
            self.assertIn("CSV exports", scope["clauses"]["2.3"])
            review = self.data(self.client.get("/api/review", headers=credential))
            self.assertEqual((review["status"], review["revision"], review["amount_cents"]), ("approved", 2, 100000))
            self.stop()
        self.start()

    def test_project_configuration_and_versioned_pricing(self):
        code = "AUDIT-02"
        config = {
            "project_name": "Analytics Refresh", "client": "Harbor Studio", "rate_cents": 18750,
            "scope_clauses": [
                {"id": "A", "kind": "Included", "text": "Standard reporting charts."},
                {"id": "B", "kind": "Excluded", "text": "Warehouse export integration."},
            ],
        }
        self.assertEqual(self.client.post("/api/projects", json=config | {"project_code": code}).status_code, 401)
        self.login()
        invalid = config | {"scope_clauses": config["scope_clauses"] * 2, "project_code": code}
        self.assertEqual(self.agency.post("/api/projects", json=invalid).status_code, 422)
        self.assertEqual(self.agency.post("/api/projects", json=config | {
            "project_code": code, "rate_cents": "18750",
        }).status_code, 422)
        created = self.data(self.agency.post("/api/projects", json=config | {"project_code": code}), 201)
        self.assertEqual(created["scope_version"], 1)
        self.assertEqual(self.agency.post("/api/projects", json=config | {"project_code": code}).status_code, 409)
        self.assertEqual(self.agency.get("/api/workspace?project=MISSING").status_code, 404)
        self.call("get_active_scope", {"project_code": "MISSING"}, error="Unknown project")
        fixture = self.fixture() | {"project_code": code, "clause_id": "B", "hours": 8}
        self.call("create_change_draft", {"draft": fixture | {"project_code": "MISSING"}}, error="Unknown project")
        first = self.draft(fixture)
        self.assertEqual(first["amount_cents"], 150000)
        approved, credential = self.share(first)
        self.data(self.client.post("/api/review/decision", headers=credential, json={
            "revision": approved["revision"], "decision": "approved", "name": "Project Client",
        }))
        new_config = config | {
            "scope_version": 1, "project_name": "Analytics Platform", "client": "Harbor Group",
            "rate_cents": 25025, "scope_clauses": [{"id": "B", "kind": "Included", "text": "Updated scope terms."}],
        }
        path = f"/api/projects/{code}"
        self.assertEqual(self.client.put(path, json=new_config, headers=credential).status_code, 401)
        revision = self.data(self.agency.put(path, json=new_config))
        self.assertEqual(revision["scope_version"], 2)
        self.assertEqual(self.agency.put(path, json=new_config).status_code, 409)
        self.assertEqual(self.data(self.agency.put(path, json=new_config | {"scope_version": 2}))["scope_version"], 2)
        old = self.data(self.agency.get(f"/api/orders/{first['id']}"))
        self.assertEqual((old["scope_version"], old["amount_cents"], old["status"]), (1, 150000, "approved"))
        self.assertEqual(old["clause_text"], "Excluded: Warehouse export integration.")
        review = self.data(self.client.get("/api/review", headers=credential))
        self.assertEqual((review["project"], review["client"], review["amount_cents"]), ("Analytics Refresh", "Harbor Studio", 150000))
        scope = self.call("get_active_scope", {"project_code": code})
        self.assertEqual((scope["scope_version"], scope["rate_cents"], scope["rate_code"]), (2, 25025, "DEV-USD"))
        self.call("create_change_draft", {"draft": fixture | {"request_ref": "stale-ref"}}, error="Scope has changed")
        self.call("create_change_draft", {"draft": fixture | {"scope_version": 2, "clause_id": "A"}}, error="Unknown scope clause")
        latest = self.draft(fixture | {"scope_version": 2, "request_ref": "newer-ref"})
        self.assertEqual(latest["amount_cents"], 200200)
        own = self.data(self.agency.get(f"/api/workspace?project={code}"))
        other = self.data(self.agency.get("/api/workspace?project=DEMO-01"))
        linked = self.data(self.agency.get(f"/api/workspace?order={latest['id']}"))
        self.assertEqual({row["id"] for row in own["orders"]}, {first["id"], latest["id"]})
        self.assertTrue(all(row["project_code"] == "DEMO-01" for row in other["orders"]))
        self.assertEqual(linked["project"]["project_code"], code)
        self.assertSetEqual({item["project_code"] for item in own["projects"]}, {"DEMO-01", code})

    def test_project_ui_desktop_and_mobile(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(self.base + "/workspace")
            password = page.get_by_label("Workspace password")
            password.fill(self.password)
            password.press("Enter")
            page.get_by_role("button", name="New project").click()
            dialog = page.get_by_role("dialog")
            dialog.get_by_label("Project code").fill("SITE-03")
            dialog.get_by_label("Project name").fill("Fieldwork Portal")
            dialog.get_by_label("Client name").fill("Fieldwork Studio")
            dialog.get_by_label("Hourly rate").fill("162.50")
            dialog.get_by_label("Clause ID").fill("OUT-1")
            dialog.get_by_label("Type", exact=True).select_option("Excluded")
            dialog.get_by_label("Clause description").fill("External API integrations.")
            target = os.getenv("SCREENSHOT_DIR")
            if target:
                Path(target).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=Path(target) / "create-project-desktop.png")
            dialog.get_by_role("button", name="Create project").click()
            expect(dialog).to_be_hidden()
            expect(page.get_by_role("heading", name="Fieldwork Portal")).to_be_visible()
            expect(page.get_by_role("heading", name="No change orders yet")).to_be_visible()
            draft = self.draft(self.fixture() | {
                "project_code": "SITE-03", "clause_id": "OUT-1", "hours": 4, "title": "API integration",
                "request_text": "Connect the portal to the fieldwork scheduling API.",
                "rationale": "The agreed scope excludes external API integrations.",
                "deliverables": "Show upcoming appointments in the portal with a read-only integration.",
            })
            page.goto(draft["draft_url"])
            expect(page.get_by_role("heading", name="API integration")).to_be_visible()
            expect(page.locator("#detail")).to_contain_text("$650.00")
            if target:
                page.screenshot(path=Path(target) / "multi-project-desktop.png")
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("button", name="Project settings").click()
            expect(dialog.get_by_label("Hourly rate")).to_have_value("162.50")
            dialog.get_by_label("Hourly rate").fill("175.00")
            dialog.get_by_role("button", name="Add clause").click()
            dialog.get_by_label("Clause ID").last.fill("IN-2")
            dialog.get_by_label("Clause description").last.fill("Account profile settings.")
            expect(dialog.get_by_role("button", name="Save settings")).to_be_in_viewport()
            if target:
                page.screenshot(path=Path(target) / "configure-project-mobile.png")
            dialog.get_by_role("button", name="Save settings").click()
            expect(dialog).to_be_hidden()
            expect(page.locator("#notice")).to_contain_text("Scope v2")
            expect(page.locator("#detail")).to_contain_text("$650.00")
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth === innerWidth"))
            page.get_by_label("Project", exact=True).select_option("DEMO-01")
            expect(page.get_by_role("heading", name="Northstar Customer Portal")).to_be_visible()
            expect(page.locator("#orders")).not_to_contain_text("API integration")
            browser.close()

    def test_oauth_pkce_token_rotation_and_revocation(self):
        protected = self.data(self.client.get("/.well-known/oauth-protected-resource/mcp"))
        self.assertEqual(protected["resource"], self.base + "/mcp")
        metadata = self.data(self.client.get("/.well-known/oauth-authorization-server"))
        self.assertEqual(metadata["issuer"], self.base + "/")
        registration = {
            "redirect_uris": [CALLBACK], "token_endpoint_auth_method": "client_secret_post",
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        }
        self.assertEqual(self.client.post("/register", json=registration | {
            "redirect_uris": ["https://other.example/callback"],
        }).status_code, 400)
        registered = self.data(self.client.post("/register", json=registration), 201)
        credentials = {k: registered[k] for k in ("client_id", "client_secret")}
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        pending = self.client.get("/authorize", params={
            "response_type": "code", "client_id": credentials["client_id"], "redirect_uri": CALLBACK,
            "scope": "changes:draft", "code_challenge_method": "S256", "code_challenge": challenge,
            "state": "test-state", "resource": self.base + "/mcp",
        })
        self.assertEqual(pending.status_code, 302, pending.text)
        request_id = parse_qs(urlsplit(pending.headers["location"]).query)["request"][0]
        approval = {"request_id": request_id, "key": self.key}
        self.assertEqual(self.client.post("/connector/authorize", json=approval | {"key": "wrong"}).status_code, 401)
        granted = self.data(self.client.post("/connector/authorize", json=approval))
        self.assertEqual(self.client.post("/connector/authorize", json=approval).status_code, 410)
        callback = urlsplit(granted["redirect"])
        self.assertEqual(callback.hostname, "claude.ai")
        query = parse_qs(callback.query)
        self.assertEqual(query["state"], ["test-state"])
        exchange = {
            **credentials, "grant_type": "authorization_code", "code": query["code"][0],
            "redirect_uri": CALLBACK, "code_verifier": verifier,
        }
        self.assertEqual(self.client.post("/token", data=exchange | {"code_verifier": "x" * 64}).status_code, 400)
        self.stop()
        self.start()
        token = self.data(self.client.post("/token", data=exchange))
        self.assertEqual(self.client.post("/token", data=exchange).status_code, 400)
        result = self.call("create_change_draft", {"draft": self.fixture()}, key=token["access_token"])
        self.assertTrue(result["created"])
        refresh = {**credentials, "grant_type": "refresh_token", "refresh_token": token["refresh_token"]}
        new_token = self.data(self.client.post("/token", data=refresh))
        self.assertEqual(self.client.post("/token", data=refresh).status_code, 400)
        self.assertNotEqual(new_token["access_token"], token["access_token"])
        self.assertEqual(self.client.post("/revoke", data={**credentials, "token": new_token["access_token"]}).status_code, 200)
        response = self.client.post("/mcp", headers={"Authorization": "Bearer " + new_token["access_token"]})
        self.assertEqual(response.status_code, 401)

    def test_vercel_production_origin(self):
        production = "changes.example"
        origin = "https://" + production
        self.stop()
        self.start(
            PUBLIC_BASE_URL="", VERCEL="1", VERCEL_ENV="production",
            VERCEL_PROJECT_PRODUCTION_URL=production, VERCEL_URL="immutable-preview.example",
        )
        try:
            headers = {"Host": production, "Origin": origin}
            metadata = self.data(self.client.get("/.well-known/oauth-protected-resource/mcp", headers=headers))
            self.assertEqual(metadata["resource"], origin + "/mcp")
            issuer = self.data(self.client.get("/.well-known/oauth-authorization-server", headers=headers))
            self.assertEqual(issuer["issuer"].rstrip("/"), origin)
            login = self.client.post("/api/login", headers=headers, json={"password": self.password})
            self.data(login)
            self.assertIn("Secure", login.headers["set-cookie"])
            login_from_preview = self.client.post(
                "/api/login", headers=headers | {"Origin": "https://immutable-preview.example"},
                json={"password": self.password},
            )
            self.assertEqual(login_from_preview.status_code, 403)
            rejected = self.client.post("/mcp", headers=headers | {"Authorization": "Bearer " + self.key})
            self.assertEqual(rejected.status_code, 401)
            self.assertIn(origin + "/.well-known/oauth-protected-resource/mcp", rejected.headers["www-authenticate"])
            for path in ("/workspace", "/review", "/assets/style.css", "/assets/review.js"):
                self.assertEqual(self.client.get(path, headers=headers).status_code, 200, path)
        finally:
            self.stop()
            self.start()

    def test_browser_demo(self):
        from playwright.sync_api import expect, sync_playwright

        draft = self.draft()
        errors = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            agency = browser.new_context(viewport={"width": 1440, "height": 900},
                                         permissions=["clipboard-read", "clipboard-write"])
            page = agency.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(draft["draft_url"])
            page.get_by_label("Workspace password").fill(self.password)
            page.get_by_role("button", name="Sign in").click()
            expect(page.get_by_role("heading", name="Northstar Customer Portal")).to_be_visible()
            expect(page.locator("#detail")).to_contain_text("$1,200.00")
            expect(page.get_by_role("button", name="Share saved revision")).to_be_in_viewport()
            page.get_by_label("Estimated hours").fill("10")
            page.get_by_label("Deliverables", exact=True).fill("Export date, customer, status and totals.")
            expect(page.get_by_role("button", name="Share saved revision")).to_be_disabled()
            page.get_by_role("button", name="Save changes").click()
            expect(page.locator("#notice")).to_have_text("Changes saved.")
            page.reload()
            expect(page.locator("#detail")).to_contain_text("$1,000.00")
            expect(page.get_by_label("Estimated hours")).to_have_value("10")
            page.get_by_role("button", name="Share saved revision").click()
            expect(page.get_by_role("button", name="Copy link")).to_be_visible()
            expect(page.get_by_label("Client review link")).to_be_hidden()
            self.assertEqual(page.locator("#review-link").input_value(), "")
            page.get_by_role("button", name="Copy link").click()
            expect(page.locator("#notice")).to_have_text("Client review link copied.")
            review_link = page.evaluate("navigator.clipboard.readText()")
            token = urlsplit(review_link).fragment
            self.assertTrue(token)
            self.assertNotIn(token, page.content())
            page.get_by_role("button", name="Show link").click()
            expect(page.get_by_label("Client review link")).to_have_value(review_link)
            page.get_by_role("button", name="Hide link").click()
            self.assertEqual(page.locator("#review-link").input_value(), "")
            with agency.expect_page() as opened:
                page.get_by_role("button", name="Open client review").click()
            popup = opened.value
            popup.wait_for_url(review_link)
            self.assertTrue(popup.evaluate("window.opener === null"))
            popup.close()
            reviewer = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            review = reviewer.new_page()
            review.on("pageerror", lambda error: errors.append(str(error)))
            review.goto(review_link)
            expect(review.get_by_text("$1,000.00")).to_be_visible()
            expect(review.get_by_text("Export date, customer, status and totals.")).to_be_visible()
            screenshots = os.getenv("SCREENSHOT_DIR")
            if screenshots:
                target = Path(screenshots)
                target.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=target / "workspace-desktop.png", full_page=True)
                review.screenshot(path=target / "client-review-mobile.png", full_page=True)
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=target / "workspace-mobile.png", full_page=True)
            review.get_by_label("Your name").fill("Demo Client")
            review.get_by_role("button", name="Approve this revision").click()
            expect(review.get_by_text("Approved by Demo Client")).to_be_visible()
            page.get_by_role("button", name="Refresh").click()
            expect(page.locator("#activity")).to_contain_text("Client approved")
            expect(page.locator("#approved-total")).to_have_text("$1,000.00")
            self.assertEqual(reviewer.request.get(self.base + "/api/workspace").status, 401)
            for tab in (page, review):
                self.assertTrue(tab.evaluate("document.documentElement.scrollWidth === innerWidth"))
            self.assertFalse(errors)
            browser.close()

    def test_browser_search_and_unsaved_navigation(self):
        from playwright.sync_api import expect, sync_playwright

        original = self.draft(self.fixture() | {"title": "Navigation source"})
        target = self.draft(self.fixture() | {"title": "Navigation target"})
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.goto(original["draft_url"])
            password = page.get_by_label("Workspace password")
            password.fill(self.password)
            password.press("Enter")
            title = page.get_by_role("heading", name="Navigation source")
            expect(title).to_be_visible()
            search = page.get_by_role("searchbox")
            search.fill("does not exist")
            expect(page.get_by_text("No matching change orders.")).to_be_visible()
            search.fill(target["id"].lower())
            expect(page.locator("#orders li")).to_have_count(1)
            hours = page.get_by_label("Estimated hours")
            hours.fill("9")
            link = page.get_by_role("link", name="Navigation target")
            page.once("dialog", lambda dialog: dialog.dismiss())
            link.press("Enter")
            expect(title).to_be_visible()
            expect(hours).to_have_value("9")
            page.once("dialog", lambda dialog: dialog.accept())
            link.press("Enter")
            destination = page.get_by_role("heading", name="Navigation target")
            expect(destination).to_be_focused()
            expect(hours).to_have_value("12")
            expect(page.get_by_role("button", name="Save changes")).to_be_disabled()
            for width in (320, 768, 1440):
                page.set_viewport_size({"width": width, "height": 844})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth === innerWidth"), width)
            browser.close()

    def test_browser_review_changes_and_revocation(self):
        from playwright.sync_api import expect, sync_playwright

        self.login()
        shared, auth = self.share(self.draft())
        token = auth["Authorization"].removeprefix("Bearer ")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.goto(self.base + "/review/" + token)
            expect(page.get_by_text("$1,200.00")).to_be_visible()
            page.get_by_label("Your name").fill("Demo Client")
            page.locator(".optional-note summary").press("Enter")
            page.get_by_label("Note (optional)").fill("Limit the export to this month.")
            page.get_by_role("button", name="Request changes").click()
            expect(page.get_by_text("Changes requested by Demo Client")).to_be_visible()
            expect(page.get_by_text("Limit the export to this month.")).to_be_visible()
            expect(page.get_by_role("button", name="Approve this revision")).to_be_hidden()
            self.data(self.agency.post(f"/api/orders/{shared['id']}/withdraw", json={"revision": shared["revision"]}))
            page.reload()
            expect(page.get_by_role("heading", name="Review unavailable")).to_be_visible()
            expect(page.get_by_text("Ask the agency for the current review link.")).to_be_visible()
            browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
