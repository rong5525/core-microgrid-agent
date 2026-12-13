# MOSAIC Energy · Teacher–Student Pilot 01

The online comparison replays recorded model runs against the same held-out requests. It includes the three prototype tasks and the full numerical accuracy table. The replay can run on GitHub Pages, and the same report opens through the optional local reviewer login.

## Tasks and checks

| Research task | Prototype test | Scope |
| --- | --- | --- |
| Shared teacher | Run quantized Google Gemma 3 4B Instruct on a seven-label energy-profile routing task. Train a shared classification head on frozen 4B embeddings and compare it with the prompted baseline. | The prompts are authored benchmark cases. This is a task-specific check of the shared teacher layer. |
| Community student | The trained 4B head labels alternate phrasings. Keep those and the original prompted 4B labels when they match the benchmark specification. Train a multinomial head on Gemma 3 1B embeddings using the verified teacher labels. Train a separate neural surrogate on Simulink outputs. | Output-level, task-specific distillation. The original Gemma weights are frozen. The numerical train/test split tests parameter variation among known scenario families. |
| Two-way exchange | Train three student-head variants on overlapping synthetic cohorts with distinct EV, solar and storage priorities. Try opt-out, extra household-field and undersized-cohort submissions. Apply only unanimously correct public-probe routing examples to the teacher context, then rerun four descriptive prompts and four public-alias prompts. | The aliases test whether the teacher can use newly shared public terminology. The local receiver can see toy client labels. Secure aggregation, formal differential privacy, federated training and independent communities are future evaluations. |

## Data, physics and evaluation

Run 32 variations per profile on the saved [Simulink companion](../../matlab/CORE_LearnedPattern_Microgrid.slx) at 15-minute resolution. Daily metrics are computed from actual grid-import and grid-export outputs from the model. Battery exchange is a prescribed measured-profile signal. The reduced model uses a community power balance and does not represent feeder voltage, frequency, a battery management controller or diesel dispatch. The tariff is illustrative and import cost excludes export credits. The EV cases combine an independently measured EV charging component with an ordinary household shape. The combined EV + PV + battery case is an explicitly hypothetical composition for this pilot.

The input includes [open-data-derived aggregate patterns](../../matlab/inputs/learned_patterns_15min.csv). The earlier behavior analysis and scope are recorded in the [dataset evidence report](../../reports/H1_H7_Behavior_Findings_ZH.md). Source collections include [London SmartMeter](https://data.london.gov.uk/dataset/smartmeter-energy-use-data-in-london-households/), [Electric Nation project data](https://electricnation.org.uk/resources/), [Ausgrid Solar Home Electricity Data](https://www.ausgrid.com.au/Industry/Our-Research/Data-to-share/Solar-home-electricity-data) and [StoreNet Figshare](https://doi.org/10.6084/m9.figshare.c.6829134).

The seven one-hot profile features and five scaling inputs feed a standardized 48–24 dense neural network. One quarter of each profile family's variations are withheld. The public report publishes MAE, RMSE and R², and exposes one withheld reference case for each family. The language benchmark withholds four prompt phrasings per label, and feedback testing uses separate examples. Generalization to actual unseen communities, new profile families and unrestricted language requires additional evaluation.

## Reproduce locally

- Use the repository's Python environment. Install its dependencies and source package with `python -m pip install -e .`, or add the repository's `src` directory to `PYTHONPATH`.
- Obtain public [Gemma 3 4B Instruct GGUF](https://huggingface.co/ggml-org/gemma-3-4b-it-GGUF/tree/d0976223747697cb51e056d85c532013931fe52e) and [Gemma 3 1B Instruct GGUF](https://huggingface.co/ggml-org/gemma-3-1b-it-GGUF/tree/f9c28bcd85737ffc5aef028638d3341d49869c27), both Q4_K_M. Use a compatible local [llama.cpp](https://github.com/ggml-org/llama.cpp) server build. The baseline, teacher, embedding server and feedback teacher run one at a time on loopback and use CPU inference.
- From the repository root, run `python scripts/run_mosaic_simulink.py` with MATLAB R2026a and Simulink available. The transcript, CSV labels and MATLAB provenance are written to `runtime/mosaic_pilot/`.
- Run `python scripts/run_mosaic_pilot.py --llama path/to/llama-server.exe --teacher path/to/gemma-4b.gguf --student path/to/gemma-1b.gguf`. The `baseline`, `language`, `numerical` and `publish` phases can be invoked separately. Model weights and local fitted objects stay in the ignored runtime folder when using the default paths.
- For a new local request after training, use the same model path arguments with `--phase compare --request "The vehicle starts charging at 03:00."`. Each head runs on its own Gemma checkpoint and returns the withheld reference case for its selected profile.
- Run `python scripts/run_mosaic_scoped_feedback.py --llama path/to/llama-server.exe` after the initial report to reproduce the targeted feedback follow-up. The initial trial adds approved context to all requests. The follow-up uses new synthetic aliases and retrieves an approved example only when the request names its exact public tag. Because these trials use different prompt sets, compare before and after within each trial.
- To open a login-protected copy on the local machine, run `python scripts/serve_mosaic_pilot.py` from the same environment after publishing the report. The script writes the random reviewer credential to `runtime/mosaic_pilot/reviewer-access.json` on first start.

The report contains only synthetic benchmark prompts, public-profile simulations and aggregate experiment outcomes.
