# CORE proposal research workspace

This directory contains reproducible scripts, processed public-data summaries,
figure manifests, and proposal-ready outputs. Raw public datasets are downloaded
locally under `research/public_data/raw/` and are deliberately excluded from Git.
Every processed artifact records whether it comes from measured public data or
from the deterministic synthetic microgrid simulator.

Measured inputs used in this run:

- Low Carbon London: 512 deterministic homes sampled from 4,443 available homes.
- Ausgrid Solar Homes: all 300 homes, including gross PV channels.
- UCI Individual Household Electric Power Consumption: one long-duration home.
- Open-Meteo historical hourly weather: 34,168 UCI-aligned hours.

The public-data pipeline is `research/analyze_public_loads.py`. It writes only
anonymous aggregates, features, figures, model files, source URLs and hashes to
the publishable processed directory. See `research/research_protocol.md` and
`research/literature_matrix.csv` for the evidence-selection and literature map.
