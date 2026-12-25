import json
import os
import tempfile
import time
import urllib.error
import urllib.request
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from m2g import web_api


class ProductionApiTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {
            "M2G_ENV": "production",
            "M2G_ENABLE_REMOTE_OPERATIONS": "0",
            "M2G_CORS_ORIGINS": "https://frontend.example",
            "M2G_TRUST_PROXY_HEADERS": "0",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        with web_api._jobs_lock:
            web_api._jobs.clear()
        with web_api._submissions_lock:
            web_api._SUBMISSIONS.clear()

        self.server = web_api.WebApiServer("127.0.0.1", 0)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.base_url = f"http://127.0.0.1:{self.server.port}"

    def request(self, method, path, body=None, headers=None):
        request_headers = dict(headers or {})
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")
        request = urllib.request.Request(self.base_url + path, data=data, method=method, headers=request_headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers, exc.read()

    def test_health_is_live_json_and_not_cached(self):
        status, headers, body = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok"})
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])

    def test_cors_preflight_allows_only_configured_origin(self):
        status, headers, _ = self.request("OPTIONS", "/api/analyze", headers={"Origin": "https://frontend.example"})
        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Origin"], "https://frontend.example")

        status, headers, _ = self.request("OPTIONS", "/api/analyze", headers={"Origin": "https://attacker.example"})
        self.assertEqual(status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_malformed_json_and_oversized_body_are_rejected(self):
        status, _, body = self.request(
            "POST", "/api/analyze", b"{", {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 400)
        self.assertIn("valid JSON", json.loads(body)["error"])

        oversized = b" " * (web_api.MAX_REQUEST_BODY_BYTES + 1)
        status, _, body = self.request(
            "POST", "/api/analyze", oversized, {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 413)
        self.assertIn("limit", json.loads(body)["error"])

    def test_analysis_rejects_untrusted_url_before_creating_a_job(self):
        status, _, body = self.request("POST", "/api/analyze", {"url": "https://127.0.0.1/private"})
        self.assertEqual(status, 422)
        self.assertIn("error", json.loads(body))
        with web_api._jobs_lock:
            self.assertEqual(web_api._jobs, {})

    def test_analysis_submission_and_polling_use_the_real_job_api(self):
        def finish_job(job, url, settings):
            web_api._update_job(job, status="done", stage="done", result={"source": url})

        with mock.patch.object(web_api, "_run_analysis_job", finish_job):
            status, _, body = self.request(
                "POST", "/api/analyze", {"url": "https://huggingface.co/owner/model"}
            )
        self.assertEqual(status, 202)
        job_id = json.loads(body)["job_id"]

        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status, _, body = self.request("GET", f"/api/analyze/{job_id}")
            if json.loads(body)["status"] == "done":
                break
            time.sleep(0.01)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["result"]["source"], "https://huggingface.co/owner/model")

    def test_generated_app_listing_uses_configured_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            package = output / "owner__model"
            package.mkdir(parents=True)
            (package / "analysis.json").write_text(json.dumps({"task": "text-classification"}), encoding="utf-8")
            (package / "app.py").write_text("demo = None\n", encoding="utf-8")
            with mock.patch.object(web_api, "_get_settings", return_value=SimpleNamespace(output_dir=output)):
                status, _, body = self.request("GET", "/api/apps")

        self.assertEqual(status, 200)
        apps = json.loads(body)
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0]["slug"], "owner__model")
        self.assertEqual(apps[0]["task"], "text-classification")
        self.assertTrue(apps[0]["has_app"])

    def test_post_without_a_body_preserves_existing_validation_route_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = SimpleNamespace(output_dir=Path(tmp) / "output")
            with mock.patch.object(web_api, "_get_settings", return_value=settings):
                status, _, body = self.request("POST", "/api/apps/missing/validate")
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["ok"])

    def test_production_disables_host_local_and_colab_operations(self):
        status, _, body = self.request("GET", "/api/colab/status")
        self.assertEqual(status, 503)
        self.assertIn("disabled", json.loads(body)["error"])

        status, _, body = self.request("POST", "/api/local/model/start", {})
        self.assertEqual(status, 503)
        self.assertIn("disabled", json.loads(body)["error"])

    def test_production_job_capacity_returns_busy_instead_of_starting_extra_work(self):
        first, _ = web_api._new_or_active_job("analysis", "one")
        second, _ = web_api._new_or_active_job("generation", "two")
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        status, _, body = self.request("POST", "/api/apps/model/generate", {})
        self.assertEqual(status, 503)
        self.assertIn("busy", json.loads(body)["error"])

    def test_submission_rate_limit_is_bounded_and_expires(self):
        key = "203.0.113.9"
        now = 1000.0
        for _ in range(web_api.MAX_SUBMISSIONS_PER_HOUR):
            self.assertTrue(web_api._allow_submission(key, now))
        self.assertFalse(web_api._allow_submission(key, now))
        self.assertTrue(web_api._allow_submission(key, now + 3601))

    def test_platform_port_and_production_bind_are_resolved(self):
        self.assertEqual(web_api.server_config_from_env({"M2G_ENV": "production", "PORT": "10000"}),
                         ("0.0.0.0", 10000))
        self.assertEqual(web_api.server_config_from_env({"PORT": "8766"}), ("127.0.0.1", 8766))
        with self.assertRaisesRegex(ValueError, "integer"):
            web_api.server_config_from_env({"PORT": "not-a-port"})
        with self.assertRaisesRegex(ValueError, "between"):
            web_api.server_config_from_env({"PORT": "70000"})


if __name__ == "__main__":
    unittest.main()
