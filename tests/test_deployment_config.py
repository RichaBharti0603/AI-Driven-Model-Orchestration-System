from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_render_blueprint_describes_the_single_free_demo_service():
    blueprint = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    services = blueprint["services"]
    assert len(services) == 1
    service = services[0]
    assert (service["type"], service["runtime"], service["plan"]) == ("web", "docker", "free")
    assert service["region"] == "singapore"
    assert service["healthCheckPath"] == "/health"
    assert service["autoDeployTrigger"] == "checksPass"
    assert "disk" not in service

    env = {item["key"]: item.get("value") for item in service["envVars"] if "value" in item}
    assert env["M2G_OUTPUT_DIR"] == "/tmp/m2g-output"
    assert env["M2G_ENV"] == "production"
    assert env["M2G_API_HOST"] == "0.0.0.0"
    assert env["M2G_ENABLE_REMOTE_OPERATIONS"] == "0"
    assert env["M2G_REA_ENABLED"] == "0"
    assert env["M2G_DEMO_MODE"] == "1"
    assert "OPENCODE_API_KEY" not in env
    assert "PORT" not in env  # Render supplies the dynamic port at runtime.


def test_production_image_and_ci_workflow_are_present():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "npm install --global opencode-ai@1.19.6" in dockerfile
    assert 'CMD ["python", "-m", "m2g.web_api"]' in dockerfile
    assert "opencode.production.json" in dockerfile
    assert "M2G_OUTPUT_DIR=/tmp/m2g-output" in dockerfile

    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "deployment-checks.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    steps = jobs["test-and-build"]["steps"]
    commands = [step.get("run", "") for step in steps]
    assert any("python -m pytest" in command for command in commands)
    assert any("docker build" in command for command in commands)
