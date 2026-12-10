# CORE Microgrid Local Agent

A local-first bilingual web agent for hourly microgrid simulation, customer load-pattern analysis, and fast neural-network screening. Numerical answers come from deterministic tools or a trained surrogate; the optional Qwen3-4B/llama.cpp service only organizes wording.

## What is included

- 24-hour load, PV, battery SOC/efficiency, grid import/export, tariff, curtailment, and unserved-energy accounting.
- 6,000-case synthetic simulation corpus and a multi-output MLP with held-out metrics.
- CSV/XLSX upload, pattern analysis, versioned local retraining, sessions/history/delete, and status page.
- PBKDF2-HMAC-SHA256 passwords (600,000 iterations), HttpOnly + SameSite=Strict cookies, and no public setup endpoint.
- Reproducible Simulink model builder/batch runner plus an equivalent Python implementation.

All bundled workbooks and cases are labeled **SYNTHETIC DEMO — NOT MEASURED CUSTOMER DATA**.

## Developer run

Use Python 3.11+ with packages from `requirements.txt`:

```bat
set PYTHONPATH=src
python scripts\generate_train.py
python launcher.py --create-admin --username coreadmin --password "use-a-new-strong-password"
python launcher.py
```

Open `http://127.0.0.1:8775`. Setup is CLI-only. The server refuses non-loopback binding when no administrator exists. Port 8775 deliberately avoids EGLE's existing 8765 service.

## LLM

By default the app checks EGLE's OpenAI-compatible llama.cpp endpoint at `127.0.0.1:8081`. Loopback calls use `http.client.HTTPConnection`, so inherited `HTTP_PROXY`/certificate settings are bypassed. If the server/model is absent, every numerical tool and the deterministic bilingual response path remain available. On a 16 GB machine, use this one shared Qwen3-4B Q4 GGUF instance; do not run two copies on the GTX 1060 6 GB.

## Simulink

Run from MATLAB:

```matlab
build_and_run_core_microgrid('F:\Projects\agent_projects\core_microgrid_agent', 64)
```

This creates `matlab/CORE_Local_Microgrid_24h.slx` and actual batch results under `matlab/results/`. The Python corpus remains the 6,000-case source used for this release's model training.

## Upload schema

Required columns (common Chinese/English aliases accepted): `timestamp`, `load_kw`. Optional: `temperature_c`. At least 48 valid rows are required. Pattern outputs include base load, peak hours, weekday/weekend difference, load factor, piecewise temperature sensitivity, night/EV indication, and robust anomaly periods.

## Self-check

Source: `python scripts\self_check.py`  
Packaged: `COREMicrogridAgent.exe --self-check`

The self-check may create `runtime/app.db`; release ZIP construction removes database, logs, and uploads before packaging.

