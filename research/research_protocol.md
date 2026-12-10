# Public-load and community-microgrid evidence protocol

Search and processing date: 2026-12-10 (America/New_York).

## Questions

1. Which public measured datasets can support numeric household load-pattern evidence across multiple regions?
2. Which representations are used in the literature for residential preferences or load archetypes?
3. Can a compact neural representation yield proposal-readable archetypes without hiding variation?
4. Can a deterministic community energy-balance model supply enough synthetic truth for a useful real-time surrogate?

## Selection rules

- Prefer first-party repositories, DOI landing pages, official utility releases, or recognized research archives.
- Require timestamped power or energy readings at one-hour resolution or finer.
- Retain data provenance, access terms and file hashes.
- Publish only anonymous aggregates and derived features; exclude raw public files and all user uploads from Git and release ZIPs.
- Treat community simulation cases as synthetic physics truth, never as measured field data.

## Included evidence

- Low Carbon London refactored smart-meter data (4TU.ResearchData, CC BY 4.0).
- Ausgrid Solar Home Electricity Data (utility/research release).
- UCI Individual Household Electric Power Consumption (CC BY 4.0).
- Open-Meteo historical weather joined to the UCI case.
- Peer-reviewed or official technical references listed in `literature_matrix.csv`.

REFIT was identified as a relevant 20-home appliance-level UK dataset, but its official direct download returned HTTP 403 in this run. It was therefore cited for context and not silently substituted with an unofficial mirror.

## Analysis design

- Aggregate household profiles to 24 hourly shares, then perform explicit quality control.
- Fit a 24-18-6-18-24 MLP autoencoder on a fixed train/test split.
- Compare clustering candidates; publish four archetypes for proposal interpretability while disclosing that the unconstrained silhouette optimum is two.
- Report base load, peak timing, load factor, weekday/weekend ratio, time-of-day shares, night-load screening, temperature sensitivity and robust anomalies.
- Generate 8,000 synthetic 15-minute community cases from the deterministic energy-balance model and retain a fixed 80/20 train/test split for the surrogate.

## Limits

- The public data are geographically and temporally specific and do not establish universal behavior.
- A night-load signature can be consistent with EV or controlled-load charging but does not identify an appliance.
- The temperature coefficient is a single-home case study, not a population coefficient.
- The community model is an energy-management model, not voltage, frequency, protection or electromagnetic-transient simulation.
- MATLAB/Simulink was not executed because local license startup failed with errors 5202/5201.
