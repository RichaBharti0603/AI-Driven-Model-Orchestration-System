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
from m2g.config import Settings
from m2g.demo import DEMO_SLUG, DEMO_URL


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

    def test_demo_mode_analyzes_and_generates_validated_fixture_without_provider_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(output_dir=Path(tmp) / "temporary-output")
            demo_env = {
                "M2G_DEMO_MODE": "1",
                "M2G_ENV": "production",
                "OPENCODE_API_KEY": "",
            }
            with mock.patch.dict(os.environ, demo_env), \
                    mock.patch.object(web_api, "_get_settings", return_value=settings), \
                    mock.patch("m2g.pipeline.run_pipeline", side_effect=AssertionError("real pipeline must not run")):
                status, _, body = self.request("GET", "/")
                self.assertEqual(status, 200)
                self.assertIn(b'<meta name="m2g-demo-mode" content="1">', body)

                status, _, body = self.request("POST", "/api/analyze", {"url": DEMO_URL})
                self.assertEqual(status, 202)
                analysis_job = json.loads(body)["job_id"]
                analysis = self._wait_for_job(f"/api/analyze/{analysis_job}")
                self.assertEqual(analysis["status"], "done")
                self.assertTrue(analysis["result"]["demo_mode"])
                self.assertEqual(analysis["result"]["generation_status"], "available")
                self.assertEqual(analysis["result"]["artifact_status"], "not_generated")
                self.assertIn("no model inference", analysis["result"]["demo_notice"].lower())
                self.assertEqual(analysis["result"]["hardware"]["params_source"], "illustrative local demo fixture")
                self.assertTrue(all(item["source"] == "local demo fixture"
                                    for item in analysis["result"]["task_evidence"]))
                steps = {item["key"]: item["status"] for item in analysis["pipeline_status"]["steps"]}
                self.assertEqual(steps["inspection"], "skipped")
                self.assertEqual(steps["analysis"], "ok")
                self.assertEqual(steps["generation"], "pending")
                self.assertTrue((settings.output_dir / DEMO_SLUG / "analysis.json").is_file())

                status, _, body = self.request("POST", f"/api/apps/{DEMO_SLUG}/generate", {})
                self.assertEqual(status, 202)
                generation_job = json.loads(body)["job_id"]
                generated = self._wait_for_job(f"/api/generate/{generation_job}")
                self.assertEqual(generated["status"], "done")
                self.assertEqual(generated["result"]["generation_mode"], "simulated_demo")
                generated_steps = {item["key"]: item["status"] for item in generated["pipeline_status"]["steps"]}
                self.assertEqual(generated_steps["generation"], "ok")
                self.assertEqual(generated_steps["validation"], "ok")
                self.assertEqual(generated_steps["writing"], "ok")
                self.assertEqual(
                    set(generated["files"]),
                    {"README.md", "analysis.json", "app.py", "loader.py", "requirements.txt"},
                )
                self.assertTrue((settings.output_dir / DEMO_SLUG / "app.py").is_file())
                self.assertTrue((settings.output_dir / DEMO_SLUG / "requirements.txt").is_file())
                app_code = (settings.output_dir / DEMO_SLUG / "app.py").read_text(encoding="utf-8")
                self.assertIn("No model is loaded", app_code)
                self.assertIn("does not perform inference", app_code)

                status, _, body = self.request("POST", f"/api/apps/{DEMO_SLUG}/validate")
                self.assertEqual(status, 200)
                self.assertTrue(json.loads(body)["ok"])
                status, _, body = self.request("GET", "/api/apps")
                self.assertEqual(status, 200)
                apps = json.loads(body)
                self.assertEqual(len(apps), 1)
                self.assertTrue(apps[0]["demo_mode"])

    def test_demo_mode_rejects_non_fixture_urls_without_starting_a_job(self):
        with mock.patch.dict(os.environ, {"M2G_DEMO_MODE": "1"}):
            status, _, body = self.request(
                "POST", "/api/analyze", {"url": "https://huggingface.co/owner/other-model"}
            )
        self.assertEqual(status, 422)
        self.assertIn("built-in sample", json.loads(body)["error"])

    def test_demo_server_starts_without_opencode_credentials(self):
        with mock.patch.dict(os.environ, {"M2G_DEMO_MODE": "1", "OPENCODE_API_KEY": ""}):
            server = web_api.WebApiServer("127.0.0.1", 0)
            server.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{server.port}/health", timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read()), {"status": "ok"})
            finally:
                server.stop()

    def _wait_for_job(self, path):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status, _, body = self.request("GET", path)
            payload = json.loads(body)
            if payload["status"] in {"done", "failed"}:
                self.assertEqual(status, 200)
                return payload
            time.sleep(0.01)
        self.fail(f"Timed out waiting for API job {path}")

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
