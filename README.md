# Model Studio — Model to Gradio

Paste a **Hugging Face model URL** (or a GitHub AI repo URL). The platform inspects the repository's *metadata only*,
works out what the model does, and generates:

- a model-specific **Gradio app** (`app.py`) with real inference code (transformers / diffusers / sentence-transformers),
- a matching `requirements.txt`,
- a **Google Colab notebook** (`colab_notebook.ipynb`) that checks the runtime, installs dependencies and launches the app,
- an `analysis.json` with the evidence behind every decision.

If a model is unsupported, you get the analysis and a plain-language reason, and no app is generated.

## Quick start (Windows 11)

Requires Python 3.10+ from python.org (tick "Add python.exe to PATH").

```powershell
cd "C:\path\to\Model-To-Gradio"
.\setup_windows.bat
.\run_frontend.bat        # Model Studio frontend at http://127.0.0.1:8765
```

Open **Model Analyzer**, paste a URL such as
`https://huggingface.co/distilbert/distilbert-base-uncased-finetuned-sst-2-english`, and click **Analyze**.
The output lands in `output\<owner>__<model>\`.

App generation also requires the OpenCode CLI and an authenticated model provider:

```powershell
npm install --global opencode-ai
opencode auth login
```

`run_platform.bat` starts the older Gradio UI at `http://127.0.0.1:7860`.

Command line instead of the UI:

```
.venv\Scripts\python -m m2g.cli https://huggingface.co/openai/whisper-tiny
```
Exit code 0 = app and notebook generated, 2 = analysed but unsupported, 1 = error.

Run the full offline test suite: `.\.venv\Scripts\python.exe -m pytest` (uses fake network services; no model downloads).

## Where models actually run

The platform itself is light: it only fetches small metadata files (config, model card, file list). It **never downloads
model weights and never runs repository code**.

- **Colab (recommended):** upload `colab_notebook.ipynb` at <https://colab.research.google.com> (File > Upload notebook),
  choose *Runtime > Change runtime type > T4 GPU*, then *Run all*. The first cell checks the real GPU/RAM and stops with a
  clear message if they are not enough. A Google login alone does **not** guarantee a GPU runtime.
- **Locally:** only sensible for small CPU-friendly models. The UI tells you when that is the case; then
  `cd output\<model>`, create a venv, `pip install -r requirements.txt`, `python app.py`. Weights download on first use.

Gated models: put your token in a `.env` file (copy `.env.example`) as `HF_TOKEN=...`. It is sent only to
huggingface.co, never printed, and never written into generated files. In Colab use *Secrets* (key icon) named `HF_TOKEN`.

## What is supported

Hugging Face models whose repo metadata clearly identifies one of these tasks (the analyzer cites its evidence:
`pipeline_tag`, config architectures, model_index, file names, model card):

| Area | Tasks |
|---|---|
| Text | text-classification, token-classification, question-answering, fill-mask, text-generation (incl. chat), summarization, translation, text2text-generation, zero-shot-classification, feature-extraction, sentence-similarity |
| Vision | image-classification, zero-shot-image-classification, object-detection, image-segmentation, image-to-text, visual-question-answering |
| Audio | automatic-speech-recognition, audio-classification, text-to-speech, text-to-audio |
| Generative | text-to-image (diffusers) |

## Limitations (by design)

- **Not supported -> no app is generated:** depth-estimation, document-QA, image-to-image, image-text-to-text,
  any-to-any, text-to-video, table-QA, zero-shot-object-detection, reinforcement learning; GGUF/ONNX/Keras/spaCy/
  scikit-learn/fastText/peft-adapter-only/ultralytics/speechbrain/espnet and similar non-transformers libraries;
  pre-quantized GPTQ/AWQ/FP8 and similar (bitsandbytes 4-bit is supported); models whose estimated size exceeds free Colab.
- **Pickle weights** (`.bin`, `.pt`, `.ckpt` without safetensors) are refused unless you set `M2G_ALLOW_PICKLE_WEIGHTS=1`.
  Loading pickle can execute arbitrary code.
- **`trust_remote_code` is off.** Models that need it are refused unless you set `M2G_ALLOW_REMOTE_CODE=1`; the generated app
  and notebook then show a prominent warning. Only do this for repositories you have reviewed.
- **GitHub repositories** are analysed (README, requirements, entry-point candidates, linked Hugging Face models) and the
  repository's own code is **never run, imported or installed**. An app is generated only *through the repository's own
  linked Hugging Face model*: that model must be clearly identified (README/code links ranked by name, owner and wording; a
  backbone or an ambiguous set of links is not guessed), its metadata must be readable, and it must pass exactly the same
  checks as a Hugging Face URL (supported task, safetensors, no `trust_remote_code`, size) with a firmly established task
  and no contradiction with what the repository's own code takes as input. The app loads that Hugging Face model at its
  Hugging Face revision; the repository's own `requirements.txt` is not used. Anything else stays `partial` with the reason
  and no app. Output goes to `output\github__<owner>__<repo>\`, never over a Hugging Face run's folder.
- **Hardware figures are estimates** derived from parameter counts and file sizes, not measurements. The Colab notebook
  measures the real runtime.
- **Task detection is evidence-based but can be wrong** for models with missing or contradictory metadata; such models are
  reported as unsupported or with warnings rather than guessed.
- The generated app is a generic UI for the task; custom prompts/preprocessing a particular model card requires are not inferred.

## Security model

- URLs: only `https://huggingface.co` and `https://github.com` repository URLs are accepted; userinfo, odd ports, path tricks
  and look-alike hosts are rejected before any request.
- Network: GET-only client with a host allow-list, public-IP check (blocks private/loopback/link-local/metadata addresses),
  DNS-pinned connections, manually validated redirects (CDN hosts only), response-size caps and timeouts.
- Credentials go only to their own API host and are redacted from errors and artifacts; generated code and notebooks are
  scanned for secrets.
- Generated code is validated with `ast` (allowed imports, no `eval/exec/system/subprocess/pickle/socket`, literal
  `MODEL_ID`/`REVISION`/flags, no hard-coded `share=True`) and is **never executed by the platform**. All metadata is
  inserted as escaped literals.
- Output files are written only inside the output folder, then read back to confirm.
- The development UI binds to `127.0.0.1` by default. The production container binds to `0.0.0.0` and uses the hosting
  platform's `PORT`; do not expose the unauthenticated development configuration directly to the internet.

## Project layout

```
m2g/security.py    URL parsing, SSRF/redirect-safe fetcher, secret redaction, path safety
m2g/inspector.py   metadata-only inspection of Hugging Face / GitHub repos
m2g/analyzer.py    evidence-based task, I/O, dependency, hardware, compatibility analysis
m2g/gradio_gen.py  per-task Gradio app templates
m2g/colab_gen.py   Colab notebook generator
m2g/validate.py    static validation of generated apps and notebooks
m2g/pipeline.py    URL -> files orchestration
m2g/web_api.py, frontend/ current platform UI and API
m2g/web.py, cli.py legacy Gradio UI and command line
tests/             offline tests using a fake Hugging Face/GitHub transport (tests/fakehub.py)
```
`model_to_gradio/` is an abandoned early scaffold and is unused; it can be deleted.

## Verification status

Offline unit and end-to-end tests (fake network) cover inspection, analysis, generation, validation, notebook generation and
the pipeline. The latest Python suite reports 1,462 passed and 1 skipped; the frontend Node suite reports 3 passed. A local
no-provider demo smoke test exercised health, UI mode injection, analysis/job polling, generation/job polling, static
validation, app listing, and rejection of non-fixture URLs. **The Docker image and public Render deployment were not
verified** because the Docker Desktop Linux engine is unavailable here. Browser-based visual/responsive and console testing
was also unavailable because the local Playwright Chromium executable is missing. A real Colab run and optional REA
integration remain unverified. See `RUN_GUIDE.md`.

## Production deployment (Render)

The repository's `render.yaml` configures **one Docker-based Render Free web service**. It serves the existing static
frontend and API from one origin, uses Render's dynamic `PORT`, binds to `0.0.0.0`, and exposes `GET /health`. Singapore is
selected as the service region. The Docker entrypoint creates the configured output folder at startup.

### Public demo behavior

Render runs with `M2G_DEMO_MODE=1`. No OpenCode/provider, Hugging Face, GitHub, database, or REA credentials are required.
The demo accepts only the built-in DistilBERT sample URL and uses local deterministic fixture metadata with the production
capability analyzer. It does **not** fetch that repository, load model weights, or perform inference. Generate App creates
a clearly labeled demo-only Gradio package and runs the existing static code validator; generated demo output is not a
real model application.

To reproduce locally without a provider key:

```powershell
$env:M2G_DEMO_MODE = "1"
$env:M2G_OUTPUT_DIR = "$env:TEMP\m2g-output"
python -m m2g.web_api
```

Open `http://127.0.0.1:8765` and use **Run sample workflow**. Stop the server with Ctrl+C.

### Render Free configuration and deployment

The Blueprint sets:

| Variable | Value | Purpose |
|---|---|---|
| `M2G_ENV` | `production` | Production request/error handling and bounded submissions. |
| `M2G_API_HOST` | `0.0.0.0` | Public service bind address. Render supplies `PORT`. |
| `M2G_OUTPUT_DIR` | `/tmp/m2g-output` | Temporary generated package storage. |
| `M2G_DEMO_MODE` | `1` | Disables live repository inspection/provider generation; allows only the sample fixture. |
| `M2G_REA_ENABLED` | `0` | Leaves the optional REA integration disabled. |
| `M2G_ENABLE_REMOTE_OPERATIONS` | `0` | Disables server-hosted local/Colab operations and local artifact acquisition. |
| `M2G_TRUST_PROXY_HEADERS` | `1` | Uses Render's forwarded client IP for rate limiting. |

No secret environment variables are required for this demo. `OPENCODE_API_KEY` is intentionally absent from the Blueprint.
The Docker image retains the existing OpenCode integration for operator-configured live deployments, but demo mode never
starts the OpenCode process.

1. Push the repository and deployment files to the GitHub branch you plan to deploy.
2. In Render, select **New → Blueprint**, connect
   `RichaBharti0603/AI-Driven-Model-Orchestration-System`, and apply `render.yaml`.
3. Wait for build/deploy, then open the Render-provided HTTPS URL. Verify `/health` returns `{"status":"ok"}`.
4. Use **Run sample workflow**, wait for analysis to finish, then click **Generate Application**. Verify the generated app
   is labeled as simulated and appears under **Generated Apps**.

Render builds from the repository `Dockerfile` (no separate build command). The container starts with
`python -m m2g.web_api` through `docker-entrypoint.sh`; Render supplies `PORT`. Health check path: `/health`.

### Free-plan limitations

Render Free services can sleep and have an ephemeral filesystem. Generated packages, in-memory job history, and activity
logs may disappear after restart/redeploy; they are not backups or durable user storage. CPU/RAM and execution time are
limited, so this demo intentionally avoids model downloads and provider-backed generation. Local and Colab operations are
disabled in the public service. The built-in generated Gradio package is for workflow demonstration only and is not a
deployable/inference-capable model app.

The application has no accounts or per-user authorization. Production IP throttling and active-job limits are best-effort,
process-local controls, not a complete anti-abuse system. Demo mode prevents provider spend by refusing other model URLs;
do not publicly expose live-provider mode without authentication, provider-side spending limits, and durable quota controls.
Actual Render deployment, Docker image build, and a public URL have not been verified from this workspace.
