# Project Index

Thin index repository pointing to canonical standalone project repositories, plus a small markdown idea-exporter script (`scripts/export_project_ideas.py`).

## Scope Notice

This repository is maintained strictly as an index and personal utility script. Nothing in this repository is a clinical, financial, or production decision tool. The duplicate `VoiceX/` copy, `Minsk2020_ALS_dataset.csv`, `tests/test_als_features.py`, and stale VoiceX `.devcontainer/devcontainer.json` were removed in favor of the canonical `VoiceX` repository. Legacy unexecuted notebooks (`FinAccess2024_Final_Notebook.ipynb`, `Model_Models_For_Deployment.ipynb`, `Reverse_Engineer_Model.ipynb`) and `solutions/` remain in the tree as unmaintained historical artifacts.

## Canonical Repositories

| Repository | Status | Notes |
|---|---|---|
| [kenya-price-forecaster-v2](https://github.com/AllanOnyonka-ltsm/kenya-price-forecaster-v2) | Public (active prototype) | Kenyan crop price forecasting API and static demo (`naive_last` baseline) |
| [AI-Obsidian-Flow](https://github.com/AllanOnyonka-ltsm/AI-Obsidian-Flow) | Public (active utility) | AI chat export to Obsidian vault converter and MCP server |
| [datasprint-finaccess-2024](https://github.com/AllanOnyonka-ltsm/datasprint-finaccess-2024) | Public (archived) | DataPals FinAccess 2024 hackathon submission (~0.49 F1 clean baseline, retrospective single-wave) |
| [kenya-economic-graph](https://github.com/AllanOnyonka-ltsm/kenya-economic-graph) | Public (research prototype) | Knowledge graph of 20 Kenyan entities; synthetic-price scores withdrawn |
| [wildfire-firms-watch](https://github.com/AllanOnyonka-ltsm/wildfire-firms-watch) | Public (gated prototype) | NASA FIRMS hotspot watcher (`rev-b/firms_watch.py`) |
| [smart-phage-greenhouse](https://github.com/AllanOnyonka-ltsm/smart-phage-greenhouse) | Public (planning docs) | Design docs and BOM for benchtop soil-monitoring greenhouse (firmware pending) |
| [VoiceX](https://github.com/AllanOnyonka-ltsm/VoiceX) | Public (gated prototype) | Canonical repository for TBscreen offline evaluation harness and Rust CLI stub |

## Project Idea Exporter

Use `scripts/export_project_ideas.py` to convert markdown idea briefs into starter folders:

```bash
python scripts/export_project_ideas.py \
  --source /path/to/markdown-folder \
  --output project_ideas
```

Add `--overwrite` to reuse existing generated folders.
