"""Adapter regression: native RBAC, durable session reconstruction and workspace isolation."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import unittest
from fastapi.testclient import TestClient

os.environ.update(JWT_SECRET="test-gateway-jwt-secret-at-least-thirty-two-characters", DEMO_GATEWAY_KEY="test-internal-gateway-key",
                  CORS_ORIGINS='["https://sentinel-rbac-demo.pages.dev"]')
spec = importlib.util.spec_from_file_location("demo_gateway", Path(__file__).with_name("index.py"))
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)


class Workspace:
    def __init__(self, client):
        self.client, self.database, self.cache = client, None, {}
        self.token, self.cookie = "", ""

    def request(self, method, path, data=None):
        headers = {"origin": "https://sentinel-rbac-demo.pages.dev"}
        if self.token: headers["authorization"] = "Bearer " + self.token
        if self.cookie: headers["cookie"] = self.cookie
        if data is not None: headers["content-type"] = "application/json"
        envelope = {"database_base64": self.database, "cache": self.cache, "request": {
            "method": method, "path": path, "headers": headers,
            "body_base64": base64.b64encode(json.dumps(data).encode()).decode() if data is not None else ""}}
        response = self.client.post("/gateway", json=envelope, headers={"X-Demo-Key": "test-internal-gateway-key"})
        assert response.status_code == 200, response.text
        result = response.json()
        self.database, self.cache = result["database_base64"], result["cache"]
        for key, value in result["response"]["headers"]:
            if key == "set-cookie": self.cookie = value.split(";", 1)[0]
        raw = base64.b64decode(result["response"]["body_base64"])
        try: body = json.loads(raw)
        except ValueError: body = raw
        return result["response"]["status"], body

    def login(self, username):
        status, body = self.request("POST", "/api/auth/login", {"username": username, "password": "Sentinel@2026"})
        assert status == 200, body
        self.token = body["access_token"]


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(gateway.app)

    def test_private_gateway_and_native_paths(self):
        self.assertEqual(self.client.get("/api/customers").status_code, 404)
        response = self.client.post("/gateway", json={"request": {"method": "GET", "path": "/ready"}})
        self.assertEqual(response.status_code, 403)

    def test_native_rbac_and_restored_session(self):
        admin = Workspace(self.client)
        admin.login("admin")
        self.assertEqual(admin.request("GET", "/api/customers")[1]["total"], 24)
        staff = Workspace(self.client)
        staff.login("staff")
        self.assertEqual(staff.request("GET", "/api/customers")[1]["total"], 4)
        self.assertEqual(staff.request("GET", "/api/customers/export")[0], 403)
        # Fresh function state is reconstructed solely from the persisted envelope.
        gateway.get_store().data = {}
        self.assertEqual(admin.request("POST", "/api/auth/refresh")[0], 200)
        # An access token from another visitor cannot reuse its native session.
        staff.token = admin.token
        self.assertEqual(staff.request("GET", "/api/customers")[0], 401)

    def test_visitor_database_isolation(self):
        one, two = Workspace(self.client), Workspace(self.client)
        one.login("admin")
        two.login("admin")
        _, customers = one.request("GET", "/api/customers")
        customer_id = customers["items"][0]["id"]
        revision = customers["items"][0]["revision"]
        self.assertEqual(one.request("DELETE", f"/api/customers/{customer_id}?revision={revision}")[0], 204)
        self.assertEqual(one.request("GET", "/api/customers")[1]["total"], 23)
        self.assertEqual(two.request("GET", "/api/customers")[1]["total"], 24)
        self.assertLess(len(base64.b64decode(one.database)), gateway.MAX_DB)


if __name__ == "__main__": unittest.main()
