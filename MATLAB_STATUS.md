# MATLAB / Simulink execution status

Checked on 2026-12-09 and recorded in the 2026-12-10 v2 evidence pack (America/New_York): MATLAB R2026a and R2024b executables are installed. A writable project-local `MATLAB_PREFDIR` was used so the sandbox preference directory was not the limiting factor.

- R2026a startup failed with MathWorks License Manager / required services error **5202**.
- R2024b startup failed with MathWorks License Manager / required services error **5201**.

Therefore, this delivery does **not** claim that the included Simulink models were generated or batch-run in this session. `matlab/build_community_microgrid_v2.m` is provided to generate `CORE_Community_Microgrid_v2.slx`, run a reproducible 15-minute community case and export an actual screenshot when a valid MATLAB/Simulink license service is available. The earlier `matlab/build_and_run_core_microgrid.m` remains for the simpler v1 model.

The equivalent Python discrete-time implementation was actually executed for 8,000 v2 community scenarios and is the source of the bundled v2 training corpus, proposal plots and model metrics.
