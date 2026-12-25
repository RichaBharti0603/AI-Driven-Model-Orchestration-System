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
the pipeline. On this Windows setup, the current frontend/API responded locally and a live DistilBERT analysis generated and
saved the app, requirements, loader and notebook. The generated app then ran locally and returned a POSITIVE result for a
positive test sentence. **A real Colab run and the optional REA integration remain unverified.** See `RUN_GUIDE.md` for setup
and current test status.

## Production deployment (Render)

The deployment files define **one Docker-based Render web service**. It serves the existing static frontend and `/api` routes
from the same origin, installs OpenCode in the Linux image, and stores generated packages under `/var/data/output` on a
10 GB Render persistent disk. This is intentionally a single instance: job status is currently process-local, and Render
persistent disks cannot be shared by multiple service instances.

The container uses Python 3.11 from the Node 22 Debian base image and pins the production Gradio dependency in
`requirements.txt`. The API remains the existing standard-library HTTP server (threaded); Uvicorn/ASGI is not a drop-in
replacement for its handler and routing code. The server reads Render's `PORT`, binds to `0.0.0.0` in production, and serves
`GET /health` for Render health checks.

### Deployment configuration and credentials

`render.yaml` sets these production values:

| Variable | Purpose |
|---|---|
| `M2G_ENV=production` | Enables production error/path handling and per-client submission throttling. |
| `M2G_API_HOST=0.0.0.0` | Public container bind address. `PORT` is assigned by Render. |
| `M2G_OUTPUT_DIR=/var/data/output` | Generated packages on the persistent disk. |
| `M2G_ENABLE_REMOTE_OPERATIONS=0` | Disables server-hosted local app execution and Colab CLI operations on the public service. |
| `M2G_REA_ENABLED=0` | Leaves optional REA off unless a verified Linux REA installation is explicitly configured. |
| `M2G_OPENCODE_MODEL=opencode/deepseek-v4.1-flash-free` | Default OpenCode model; change to a model available to the selected provider. |
| `M2G_OPENCODE_PASSTHROUGH_ENV=OPENCODE_API_KEY` | Explicitly passes only this configured provider key to the OpenCode child process. |
| `M2G_OPENCODE_TIMEOUT_SECONDS=900` | Bounds one OpenCode generation run. |
| `M2G_TRUST_PROXY_HEADERS=1` | Uses Render's forwarded client-IP header for rate limiting. |

Set `OPENCODE_API_KEY` as a **secret environment variable** in Render using an OpenCode Console/provider credential. OpenCode
generation will fail explicitly until its selected provider is authenticated; analysis remains available. If using another
provider, set `M2G_OPENCODE_MODEL` to its `provider/model` ID, add its API key in Render, and update
`M2G_OPENCODE_PASSTHROUGH_ENV` to that key's environment-variable name. The adapter accepts only names ending in `_API_KEY`.
Never add provider credentials to frontend JavaScript, `opencode.json`, or generated packages.

Optional `HF_TOKEN` and `GITHUB_TOKEN` Render secrets can be added for gated/private Hugging Face metadata and higher GitHub
API limits. They are not required for public repositories. `M2G_CORS_ORIGINS` is only needed if the frontend is later hosted
on a separate origin; enter exact `https://` origins, comma-separated. The selected deployment serves frontend and API
together, so it does not require cross-origin API access.

REA is not installed in this image and is disabled by default. The integration remains in the Python application; to enable it,
provide an audited REA distribution/launcher for Linux, set `M2G_REA_COMMAND` to its executable and set `M2G_REA_ENABLED=1`.
No npm REA package or executable path is assumed by this deployment.

### Build and local production smoke test

Install Docker Desktop and start its Linux container engine. Then run from the repository root in PowerShell:

```powershell
docker build -t model-studio:local .
$env:OPENCODE_API_KEY = "your-provider-key"
docker run --rm -p 8765:8765 `
  -e PORT=8765 `
  -e OPENCODE_API_KEY=$env:OPENCODE_API_KEY `
  -e M2G_OPENCODE_PASSTHROUGH_ENV=OPENCODE_API_KEY `
  -v model-studio-data:/var/data `
  model-studio:local
```

Open <http://127.0.0.1:8765>, or check the health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
```

The named Docker volume models the persistent output disk. Do not set `M2G_ENV=production` on a directly exposed development
server without the production config and network controls.

### Render steps

1. Push the repository and these deployment files to the GitHub branch you intend to deploy.
2. In the Render Dashboard choose **New → Blueprint**, connect
   `RichaBharti0603/AI-Driven-Model-Orchestration-System`, and apply `render.yaml`.
3. Enter `OPENCODE_API_KEY` as a Render secret. Add `HF_TOKEN` or `GITHUB_TOKEN` only if needed.
4. Keep the service at one instance. At the current published Render rates, the `1c-2g` web plan is $25/month and the
   10 GB SSD disk is $2.50/month, approximately **$27.50/month** before taxes/bandwidth and separate AI-provider charges.
   Check [Render pricing](https://render.com/pricing) again before applying because rates can change.
5. Wait for the image build and deployment to finish. Verify `https://<your-service>.onrender.com/health` returns
   `{"status":"ok"}`, then submit a public model URL in Model Studio and verify job polling and the Generated Apps listing.
6. To test a failure path without spending provider credits, temporarily unset the OpenCode credential and verify generation
   reports an explicit OpenCode authentication error; restore the secret afterward.

The service has an in-memory job registry: deployments/restarts lose active and recent job-polling state, although completed
packages on the disk remain. Keep one instance and avoid deploys during long generations. There is no account system or
user-scoped quota. Production submissions are throttled to 10 per client IP per hour and at most two analysis/generation jobs
may be active, but these process-local controls are **not** sufficient protection against determined abuse or API-provider
spend. Before advertising unrestricted public access, add user authentication or a verified anti-abuse gate, provider-side
spend limits, and storage quotas/retention. Server-side Local and Colab operations are disabled; generated apps are never
executed by the hosted service.

The Render Blueprint uses `autoDeployTrigger: checksPass`; connect GitHub Actions and require the **Deployment checks**
workflow to pass before Render deploys. The workflow runs Python tests, Python compilation, deployment YAML checks, frontend
tests and a Docker image build. OpenCode/provider inference charges are separate.
