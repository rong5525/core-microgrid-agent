# CORE Microgrid Local Agent

A local-first bilingual web agent for measured-public-data load-pattern analysis, 15-minute community microgrid simulation, and fast neural-network screening. Numerical answers come from deterministic tools or trained surrogates; the optional Qwen3-4B/llama.cpp service only organizes wording.

## MOSAIC Energy research pilot

[Open the teacher–student comparison](https://core.yuhong.li/mosaic/) to inspect Google Gemma 3 4B and 1B routes, held-out numerical predictions against actual Simulink runs, and the controlled feedback experiment. The [pilot methods](docs/mosaic/METHOD.md) include the data and model sources, split definitions, limitations and local reproduction commands.

## What is included

- A measured-public-data atlas built from 512 London homes, all 300 Ausgrid solar homes, one long-duration UCI household, and concurrent Open-Meteo weather.
- A 24-18-6-18-24 neural autoencoder, QC-aware clustering, four proposal archetypes, weekday/weekend, peak-hour, load-factor, night-load, temperature and anomaly evidence.
- A 15-minute community model with four learned household archetypes, PV, battery SOC/efficiency, fuel cell/hydrogen, diesel/fuel, grid limits, tariff, outage, curtailment, unserved energy and CO2 accounting.
- 8,000 synthetic physics cases and a 12-output MLP surrogate with a fixed 6,400/1,600 train/test split.
- Publication-quality behavior, framework, interface and preliminary-result figures plus English/Chinese three-page Word/PDF proposals and a separate linked reference file.
- CSV/XLSX upload, pattern analysis, versioned local retraining, sessions/history/delete, and status page.
- PBKDF2-HMAC-SHA256 passwords (600,000 iterations), HttpOnly + SameSite=Strict cookies, and no public setup endpoint.
- A reproducible R2026a Simulink companion model driven by learned public-data patterns, plus the separately executed Python physics corpus used for current surrogate training.

All bundled workbooks and cases are labeled **SYNTHETIC DEMO — NOT MEASURED CUSTOMER DATA**.

## Developer run

Use Python 3.11+ with packages from `requirements.txt`:

```bat
set PYTHONPATH=src
python scripts\generate_train.py
python research\analyze_public_loads.py
python research\train_community_surrogate.py
python reports\build_proposal_report.py
python launcher.py --create-admin --username coreadmin --password "use-a-new-strong-password"
python launcher.py
```

Open `http://127.0.0.1:8775`. Setup is CLI-only. The server refuses non-loopback binding when no administrator exists. Port 8775 deliberately avoids EGLE's existing 8765 service.

## LLM

By default the app checks EGLE's OpenAI-compatible llama.cpp endpoint at `127.0.0.1:8081`. Loopback calls use `http.client.HTTPConnection`, so inherited `HTTP_PROXY`/certificate settings are bypassed. If the server/model is absent, every numerical tool and the deterministic bilingual response path remain available. On a 16 GB machine, use this one shared Qwen3-4B Q4 GGUF instance; do not run two copies on the GTX 1060 6 GB.

## Simulink

For the learned-pattern community model, run from MATLAB:

```matlab
build_and_run_learned_patterns
```

This creates and executes `matlab/CORE_LearnedPattern_Microgrid.slx`. The delivered MATLAB R2026a/Simulink 26.1 run compared six behavior patterns and a six-house coordinated policy. The policy preserved daily EV energy while reducing peak grid import from 5.47 to 4.74 kW (13.3%) and cost from $19.49 to $18.35 (5.9%). Inputs use measured public profile shapes; tariff and policy are explicitly synthetic demonstration assumptions.

The neural-surrogate metrics are separate: they come from 8,000 deterministic Python-physics scenarios, not from the Simulink trajectories. The proposal makes this distinction everywhere; Simulink-labeled retraining is planned work.

## Proposal outputs

- `deliverables/Genesis_CORE_Final/documents/CORE_Genesis_PreProposal_EN.docx/.pdf`
- `deliverables/Genesis_CORE_Final/documents/CORE_Genesis_PreProposal_ZH.docx/.pdf`
- `deliverables/Genesis_CORE_Final/documents/CORE_References_and_Public_Data_Evidence.docx/.pdf/.md`
- `deliverables/Genesis_CORE_Final/figures/` and `deliverables/Genesis_CORE_Final/evidence/`
- `reports/figures/Fig41_four_panel_energy_patterns_en.png/.pdf/.svg`
- `research/public_data/processed/load_archetypes_bilingual.csv`
- `artifacts/community_v2/community_surrogate.metrics.json`

The raw public downloads are intentionally local-only and excluded from Git and release ZIPs. Source URLs, hashes and processing provenance are retained in the processed manifest.

## Upload schema

Required columns (common Chinese/English aliases accepted): `timestamp`, `load_kw`. Optional: `temperature_c`. At least 48 valid rows are required. Pattern outputs include base load, peak hours, weekday/weekend difference, load factor, piecewise temperature sensitivity, night/EV indication, and robust anomaly periods.

## Self-check

Source: `python scripts\self_check.py`  
Packaged: `COREMicrogridAgent.exe --self-check`

The self-check may create `runtime/app.db`; release ZIP construction removes database, logs, and uploads before packaging.

