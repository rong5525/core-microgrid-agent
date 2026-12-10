# MATLAB / Simulink execution status

Checked on 2026-12-09 (America/New_York): MATLAB R2026a and R2024b executables are installed. A writable project-local `MATLAB_PREFDIR` was used so the sandbox preference directory was not the limiting factor.

- R2026a startup failed with MathWorks License Manager / required services error **5202**.
- R2024b startup failed with MathWorks License Manager / required services error **5201**.

Therefore, this delivery does **not** claim that the included Simulink model was generated or batch-run in this session. `matlab/build_and_run_core_microgrid.m` is provided to generate `CORE_Local_Microgrid_24h.slx` and run a reproducible batch when a valid MATLAB/Simulink license service is available.

The equivalent Python discrete-time implementation was actually executed for 6,000 scenarios and is the source of the bundled training corpus and model metrics.
