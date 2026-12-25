"""Deterministic, no-provider demo workflow for Model Studio."""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .analyzer import analyze
from .config import Settings
from .inspector import RepoInfo
from .security import parse_source_url

DEMO_URL = "https://huggingface.co/distilbert/distilbert-base-uncased-finetuned-sst-2-english"
DEMO_SLUG = "distilbert__distilbert-base-uncased-finetuned-sst-2-english"
DEMO_NOTICE = (
    "Demo fixture only: repository metadata is locally supplied and approximate. "
    "No repository was fetched, no model weights were loaded, and no model inference was performed."
)


def enabled() -> bool:
    return os.environ.get("M2G_DEMO_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def _mark_fixture_sources(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "source" and isinstance(item, str):
                value[key] = "local demo fixture"
            elif key == "params_source" and isinstance(item, str):
                value[key] = "illustrative local demo fixture"
            else:
                _mark_fixture_sources(item)
    elif isinstance(value, list):
        for item in value:
            _mark_fixture_sources(item)


def analyze_demo(settings: Settings) -> Dict[str, Any]:
    source = parse_source_url(DEMO_URL)
    info = RepoInfo(
        source=source,
        pipeline_tag="text-classification",
        library_name="transformers",
        tags=["license:apache-2.0"],
        license="apache-2.0",
        downloads=1000,
        likes=10,
        files=[
            ("config.json", 800),
            ("model.safetensors", 268_000_000),
            ("README.md", 200),
            ("tokenizer.json", 500_000),
        ],
        config={
            "architectures": ["DistilBertForSequenceClassification"],
            "model_type": "distilbert",
            "id2label": {"0": "NEGATIVE", "1": "POSITIVE"},
        },
        safetensors_total_params=66_955_010,
        readme="# Demo fixture\n\n" + DEMO_NOTICE,
        warnings=[DEMO_NOTICE],
    )
    result = analyze(info, settings).to_dict()
    _mark_fixture_sources(result)
    result.update({
        "slug": DEMO_SLUG,
        "demo_mode": True,
        "demo_notice": DEMO_NOTICE,
        "analysis_status": "completed from local demo fixture",
        "generation_status": "available",
        "artifact_status": "not_generated",
    })
    return result


def workflow_status() -> Dict[str, Any]:
    return {
        "demo_mode": True,
        "steps": [
            {"key": "inspection", "status": "skipped",
             "detail": "Local sample metadata used; the repository was not fetched."},
            {"key": "analysis", "status": "ok",
             "detail": "The production capability analyzer processed the sample fixture."},
            {"key": "contract", "status": "ok",
             "detail": "Contract details are derived from the local sample fixture."},
            {"key": "generation", "status": "pending",
             "detail": "Simulated package generation has not been requested."},
            {"key": "validation", "status": "pending", "detail": "Not run yet."},
            {"key": "writing", "status": "pending", "detail": "No application package has been created yet."},
        ],
    }


def save_demo_analysis(settings: Settings, analysis: Dict[str, Any]) -> None:
    output = Path(settings.output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    package = output / DEMO_SLUG

    from .package_store import model_lock

    with model_lock(output, DEMO_SLUG):
        if package.is_symlink() or not package.resolve().is_relative_to(output):
            raise ValueError("The demo package path is invalid.")
        package.mkdir(exist_ok=True)
        target = package / "analysis.json"
        temporary = package / f".analysis.{uuid.uuid4().hex}.tmp"
        try:
            temporary.write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)


def generate_demo_package(settings: Settings, slug: str) -> Tuple[List[str], Dict[str, Any]]:
    if slug != DEMO_SLUG:
        raise ValueError("Demo mode only supports the built-in sample model.")

    output = Path(settings.output_dir).expanduser().resolve()
    package = output / DEMO_SLUG
    if package.is_symlink() or not package.is_dir():
        raise ValueError("Analyze the built-in demo model before generating its package.")
    if not package.resolve().is_relative_to(output):
        raise ValueError("The demo package path is invalid.")

    analysis_path = package / "analysis.json"
    try:
        analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("Analyze the built-in demo model before generating its package.") from exc
    if analysis.get("demo_mode") is not True:
        raise ValueError("The selected analysis is not a demo fixture.")

    model_id = "distilbert/distilbert-base-uncased-finetuned-sst-2-english"
    app_code = f'''"""Demo-only Gradio UI; this package does not load or run a model."""
from loader import demo_response
import gradio as gr

MODEL_ID = {model_id!r}
REVISION = None
TRUST_REMOTE_CODE = False

def predict_text(text):
    return demo_response(text)

demo = gr.Interface(
    fn=predict_text,
    inputs=gr.Textbox(label="Sample input"),
    outputs=gr.Textbox(label="Demo notice"),
    title="Model Studio - simulated demo",
    description="No model is loaded. This UI does not perform inference.",
)

if __name__ == "__main__":
    demo.launch()
'''
    loader_code = '''"""Return an explicit notice instead of pretending to run model inference."""

def demo_response(_text):
    return (
        "Demo Mode: simulated sample response only. "
        "No model weights were loaded and no inference was performed."
    )
'''
    from .validate import combine_package_source, require_package_link, validate_app_code

    require_package_link(app_code, loader_code)
    validation = validate_app_code(combine_package_source(app_code, loader_code), settings)
    analysis.update({
        "generation_status": "completed",
        "artifact_status": "saved",
        "generation_mode": "simulated_demo",
        "demo_notice": DEMO_NOTICE,
        "validation": {"status": "passed", "report": validation},
    })
    files = {
        "app.py": app_code,
        "loader.py": loader_code,
        "requirements.txt": "gradio>=5.0\n",
        "analysis.json": json.dumps(analysis, indent=2, sort_keys=True) + "\n",
        "README.md": (
            "# Simulated Model Studio demo app\n\n"
            "This package is for demonstrating the orchestration and packaging workflow only. "
            "It does not load model weights or perform model inference.\n\n"
            "Install the listed requirements and run `python app.py` to view the demo-only UI.\n"
        ),
    }

    from .package_store import model_lock

    with model_lock(output, DEMO_SLUG):
        for name, content in files.items():
            target = package / name
            temporary = package / f".{name}.{uuid.uuid4().hex}.tmp"
            try:
                temporary.write_text(content, encoding="utf-8")
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)

    return sorted(files), analysis
