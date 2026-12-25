# RUN_GUIDE - Model to Gradio on Windows 11 (PowerShell)

Every command below was checked against the real project files (`requirements*.txt`, the `.bat` scripts, `m2g/web_api.py`,
`m2g/opencode_cli.py`, `m2g/cli.py`, `.env.example`). Commands work in **Windows PowerShell 5.1** (the Windows 11 default) and PowerShell 7.

## What has and has not been verified

| Status | What |
|---|---|
| **Verified in this workspace** | Python 3.12.6; full demo API smoke test without a provider key; health, demo-mode page flag, analysis/generation polling, validation, generated-app listing, and unsupported URL rejection. |
| **Test result** | Full Python suite: 1,462 passed, 1 skipped. Frontend Node tests: 3 passed. Python compilation and `pip check` passed. |
| **Not verified** | Docker build (Docker Desktop Linux engine unavailable); public Render deployment; browser visual/responsive and console tests (Playwright Chromium executable unavailable); real Colab run; optional REA integration. |

If a step behaves differently from this guide, the guide is wrong, not you. Copy the exact message and report it.

Steps marked **[sandbox-verified]** or **[untested]** below tell you which kind of step it is.

---

## 1. Open the project and check Python

```powershell
cd "D:\Model To Gradio"
python --version
```
You need **Python 3.10 or newer** (Gradio 5 requires it). Tested only on 3.12.
If `python` is not recognised or opens the Microsoft Store, install Python from https://www.python.org/downloads/
(tick **Add python.exe to PATH**), close PowerShell, reopen it, and repeat. `py --version` is an alternative; if you use
`py`, write `py -3 -m venv .venv` in step 2.

## 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
Your prompt should now start with `(.venv)`. Confirm Python comes from the environment:
```powershell
python -c "import sys; print(sys.executable)"
```
The path must end in `Model To Gradio\.venv\Scripts\python.exe`.

**"running scripts is disabled on this system"?** Allow scripts for this PowerShell window only, then activate again:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```
(Or skip activation entirely and use `.\.venv\Scripts\python.exe` wherever this guide says `python`.)

> Shortcut: `.\setup_windows.bat` does steps 2-3 and also copies `.env.example` to `.env`. **[untested]** Use it or the
> manual steps, not both.

## 3. Install dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -c "import gradio; print('gradio', gradio.__version__)"
```
`requirements-dev.txt` includes `requirements.txt` (`gradio==6.34.0`) plus pinned pytest, nbformat, and PyYAML test/config
validation tools. The platform itself needs only Gradio; it does **not** install torch or transformers. **[untested]**

`.env` is optional and holds tokens; see section 9.

## 4. Run the automated tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```
The tests use fake services and download no model weights. The latest complete run passed 1,462 tests with 1 skipped.
`run_tests.bat` is a legacy `unittest` runner and does not collect the full pytest suite.

## 5. Start the current frontend and open it

```powershell
.\run_frontend.bat
```
The window stays busy while the server runs: leave it open. Model Studio listens only on this computer at:

**http://127.0.0.1:8765**

Open that URL in your browser. The server does not open a browser automatically.

To start it manually:
```powershell
$env:M2G_API_HOST = "127.0.0.1"
$env:M2G_API_PORT = "8765"
.\.venv\Scripts\python.exe -m m2g.web_api
```

The older Gradio interface is separate and optional:
```powershell
.\run_platform.bat
```
It listens at `http://127.0.0.1:7860`.

## 6. Analyze a model and generate its app

In Model Studio, choose **Model Analyzer**, paste a Hugging Face or GitHub repository URL, then click **Analyze**.
The API reports coarse stages while the job is running and detailed pipeline-step statuses with the completed result; it does not
stream individual pipeline steps. Generated files appear under **Generated Apps**.
The sample DistilBERT URL below is a small text-classification model:

Outcomes:
- `supported` / `supported_with_warnings`: app, requirements, notebook and analysis are written.
- `unsupported` or `partial` (every GitHub repo is `partial`): only `analysis.json` is written, and the summary says
  **Why it cannot be generated**. See section 9.

The platform reads only metadata; it downloads no weights and runs no repository code. App generation requires OpenCode to be
installed and authenticated with a model provider:

```powershell
npm install --global opencode-ai
opencode auth login
```

Prefer no browser? `python -m m2g.cli https://huggingface.co/distilbert/distilbert-base-uncased-finetuned-sst-2-english`
prints the same summary (exit code 0 = generated, 2 = unsupported, 1 = error). **[untested live]**

## 7. Where files are saved, and how to run the generated app

Files go to `D:\Model To Gradio\output\<owner>__<model>\`, for example
`output\distilbert__distilbert-base-uncased-finetuned-sst-2-english\`, containing:

| File | Purpose |
|---|---|
| `app.py` | the Gradio app |
| `requirements.txt` | what `app.py` needs (torch, transformers, gradio, ... per model) |
| `colab_notebook.ipynb` | notebook for Google Colab |
| `analysis.json` | the evidence behind every decision |

Names longer than 80 characters are shortened. Generating the same model again overwrites its folder.
```powershell
explorer "D:\Model To Gradio\output"
```

**Run the generated app locally** (sensible only for small, CPU-friendly models; the summary says when that applies, otherwise
use Colab). Use a separate environment, because torch is large:
```powershell
cd "D:\Model To Gradio\output\distilbert__distilbert-base-uncased-finetuned-sst-2-english"
$venv = Join-Path $env:LOCALAPPDATA "Model-To-Gradio\venvs\distilbert-sst2"
py -3.12 -m venv $venv
& "$venv\Scripts\python.exe" -m pip install -r .\requirements.txt
& "$venv\Scripts\python.exe" .\app.py
```
Open the URL Gradio prints. The current platform uses port 8765; the older Gradio UI uses port 7860, which the generated app
will avoid if occupied. The separate environment keeps large packages outside a OneDrive-synced project folder. The model
downloads on the **first prediction**; the tested positive sentence returned POSITIVE. For a gated model set the token in this
window first (the generated app reads only the environment, not `.env`):
```powershell
$env:HF_TOKEN = "hf_your_token_here"
```

## 8. Run the notebook in Google Colab

1. Open https://colab.research.google.com and sign in.
2. **File > Upload notebook**, **Upload** tab, choose `D:\Model To Gradio\output\<owner>__<model>\colab_notebook.ipynb`.
3. If the notebook's first text cell recommends a GPU: **Runtime > Change runtime type > T4 GPU > Save**.
   Free GPUs are not guaranteed; a Google login alone does not give you one.
4. Gated model only: click the **key icon** (Secrets) in the left sidebar, add `HF_TOKEN`, and switch on notebook access.
5. **Runtime > Run all**. In order, the cells: check GPU/RAM (stops with a clear message if the runtime is too small),
   install packages, read the token, write `app.py`, load the model (first run downloads the weights) and run a self-test,
   launch the UI.
6. Open the `gradio.live` link printed at the bottom. The last cell has `SHARE_PUBLIC_LINK = True`: anyone with that link can
   use your Colab GPU until you stop the cell. Change it to `False` to keep it private.

After the install cell, if pip reports conflicts or imports fail: **Runtime > Restart session**, then **Run all**.
**[untested in Colab; only the notebook's structure and its first cell were checked]**

## 9. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `python` not recognised / Microsoft Store opens | Install Python from python.org with "Add to PATH", reopen PowerShell. |
| `Activate.ps1 cannot be loaded ... scripts is disabled` | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, activate again. |
| `No module named 'gradio'` (or `pytest`) | Environment not active or install incomplete. Check the `(.venv)` prompt and `python -c "import sys; print(sys.executable)"`, then repeat step 3. |
| `No module named 'm2g'` | You are not in `D:\Model To Gradio`. `cd` there; set `$env:PYTHONPATH = "$PWD"`. |
| `No module named 'fakehub'` (tests) | Use the step 4 commands, including the `tests` entry in PYTHONPATH. |
| `pip` fails: timeout, SSL, "could not find a version" | Network, VPN or firewall problem. Retry on another network, or `python -m pip install -r requirements-dev.txt --retries 2`. |
| Current frontend fails to start / port in use | The current API frontend uses port 8765. Find the owning process with `Get-NetTCPConnection -LocalPort 8765 -State Listen \| Select-Object OwningProcess`; stop only that PID if appropriate, or set `$env:M2G_API_PORT = "8766"` before starting `m2g.web_api`. The older Gradio UI uses port 7860. |
| Colab run: "Gradio did not create a public share link" | The app started but the gradio.live tunnel could not log in (tunnel service down or egress blocked). The tool now retries the tunnel 3 times (5 s apart) and reports the real reason, e.g. `login to server failed: ... connection refused`. Nothing is left running; click Launch again. |
| `Failed at stage inspect` with a network message | No route to huggingface.co / github.com (DNS, firewall, VPN). The platform connects **directly** and has no proxy support, so a proxy-only network will fail. Fix connectivity and click again. |
| GitHub `403` | Unauthenticated rate limit. Put `GITHUB_TOKEN=...` in `.env`, restart the platform. |
| Hugging Face 401/403, "gated" | Accept the licence on the model page, put `HF_TOKEN=...` in `.env`, restart the platform. Tokens go only to their own host and are never written to output. |
| `Failed at stage parse` | URL rejected for safety (not https, wrong host, extra path pieces, credentials in URL, IP address). Use a plain `https://huggingface.co/<owner>/<model>` link. |
| Status `unsupported` / "Why it cannot be generated" | Intended, not a crash. Typical reasons: task not supported (depth estimation, image-to-image, text-to-video, ...); non-transformers formats (GGUF, ONNX, Keras, spaCy, scikit-learn, ...); GPTQ/AWQ/FP8 weights; pickle-only weights; model needs `trust_remote_code`; too large for free Colab; unclear task metadata. Pick another model. The full list is in `README.md`. |
| Opt-ins for the above | `M2G_ALLOW_PICKLE_WEIGHTS=1` / `M2G_ALLOW_REMOTE_CODE=1` in `.env` (restart). Both can run arbitrary code from a repo; use only on code you reviewed. |
| `Cannot write to the output folder` | Folder not writable. Set `M2G_OUTPUT_DIR` in `.env` to a folder you own. |
| Generated app: out of memory / very slow | Model too big for your PC. Use the Colab notebook. |
| Notebook raises "This model needs a GPU" | Runtime > Change runtime type > T4 GPU, then Run all. |
| Tests fail | Copy the whole output; do not edit the tests. |

## 10. Stop the server, come back later

Stop: click the PowerShell window running the current frontend and press **Ctrl+C**. If you closed that window but port 8765 is
still busy, use the `Get-NetTCPConnection` and `Stop-Process` commands from section 9.

Leave the environment: `deactivate`

Later (new PowerShell window):
```powershell
cd "D:\Model To Gradio"
.\.venv\Scripts\Activate.ps1
.\run_frontend.bat
```
Use `.\run_platform.bat` only for the older Gradio interface. `$env:` settings last only for that window; put permanent
settings in `.env`. Edits to `.env` apply when the platform is restarted.

---

## 11. Deploy the free public demo on Render

The repository's `render.yaml` defines one Docker web service on Render Free in Singapore. It serves both frontend and API,
uses Render's dynamic `PORT`, and has `/health` as its health check. No API key, database, persistent disk, Redis, or REA
installation is required.

The demo is deliberately limited to the built-in DistilBERT sample. It analyzes deterministic local fixture metadata (not a
live repository), then creates a simulated Gradio package and statically validates its code. The generated app explicitly
states that no model was loaded and no inference was performed. Other repository URLs are refused, so public visitors cannot
trigger OpenCode/provider operations in this deployment.

### Test demo mode locally without credentials

From the repository root:

```powershell
$env:M2G_DEMO_MODE = "1"
$env:M2G_OUTPUT_DIR = "$env:TEMP\m2g-output"
Remove-Item Env:OPENCODE_API_KEY -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m m2g.web_api
```

Open **http://127.0.0.1:8765**, select **Run sample workflow**, and then **Generate Application**. Output is temporary and
is written under `$env:TEMP\m2g-output`. Stop the service with Ctrl+C.

### Create the Render service

1. Push the project to the GitHub branch you want to deploy.
2. In Render, choose **New → Blueprint**, connect
   `RichaBharti0603/AI-Driven-Model-Orchestration-System`, and apply the checked-in `render.yaml`.
3. Confirm the service plan is **Free**, region is **Singapore**, no disk is attached, and `M2G_DEMO_MODE` is `1`.
4. Wait for deployment. Open the HTTPS service URL and verify `/health` returns `{"status":"ok"}`.
5. Use **Run sample workflow**, then generate the simulated package and confirm the **Demo Mode** labels remain visible.

Render builds from `Dockerfile` without a separate build command. The start command is
`python -m m2g.web_api` (invoked by `docker-entrypoint.sh`); Render provides the dynamic `PORT`. The configured health path
is `/health`.

Render Free's filesystem is ephemeral and the service can sleep/restart. Generated package files, activity events, and
in-memory job status can be lost. Hosted local/Colab operations are disabled. Do not set a provider key or switch
`M2G_DEMO_MODE` off on an unauthenticated public service. Actual deployment/public URL is not claimed until you complete
these steps.
