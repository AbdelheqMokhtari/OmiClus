<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/logo-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="frontend/public/logo-light.png">
    <img alt="OmiClus logo" src="frontend/public/logo-light.png" width="96">
  </picture>
</p>

<h1 align="center">OmiClus</h1>

<p align="center">
  <strong>Interactive spatial domain discovery from multi-omics data</strong><br>
  Build flexible molecular, tissue-image, and spatial-graph views, cluster on CPU in under a second with LMGEC, and tune hyperparameters without ground-truth labels.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-397E78.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10+-8D83AD.svg">
  <img alt="React + FastAPI" src="https://img.shields.io/badge/Stack-React%20%2B%20FastAPI-BD816C.svg">
</p>

---

## Overview

**OmiClus** is a web workspace and Python toolkit for exploratory spatial multi-omics clustering. Instead of running static command-line scripts or retraining GPU-heavy neural encoders for every experiment, OmiClus lets you:

- **Explore & ingest spatial datasets**: Browse five built-in multi-omics benchmarks or upload your own `.mat`, `.csv`, or `.npy` expression matrices, 2D spot coordinates, and optional histology images.
- **Construct reusable multi-modal views**: Build, name, save, and delete assay views (RNA, ADT, ATAC with configurable normalization, HVG selection, and optional PCA), tissue-patch embeddings via pretrained vision backbones (`ResNet18`, `ResNet50`, `VGG16`), and spatial graphs (`k-NN`, mutual `k-NN`, Gaussian, radius, Delaunay, Gabriel) with self-loop weighting $\beta$.
- **Cluster interactively on CPU**: Combine any subset of local ($X_v$), graph-coupled ($H_v = \widetilde{G} X_v$), and graph-only views using **LMGEC** (Linear Multi-view Graph Embedding and Clustering), completing typical runs in under a second with transparent view weights ($\alpha_v$) and multi-run stability checks.
- **Tune without labels**: Use **Elbow-$K$** sweeps and **Optuna** hyperparameter search over internal objectives (Silhouette score and Spatial Coherence) with fixed or flexible $K$.
- **Audit & export**: Inspect Hungarian-aligned spatial domain maps, UMAP/t-SNE/PCA embeddings, confusion matrices, spot-level profiles, and export cluster assignments (`.csv`, `.mat`).

---

## Interface Walkthrough

### 1. Dataset Explorer & View Preparation

Select a built-in benchmark or upload a custom dataset, inspect its dimensions, tissue microscopy image, and reference domain layout, and construct/save custom assay, image, and spatial-graph views.

![OmiClus Dataset Explorer](docs/screenshots/explorer.png)

### 2. Clustering Workspace (Light & Dark Themes)

Pick any combination of saved views, choose the number of domains ($K$) and multi-run repetitions, adjust LMGEC parameters (temperature $T$, latent dimension $p$, max iterations, optional seed), and inspect spatial maps, embeddings, metrics, and learned $\alpha_v$ view weights in real time.

![OmiClus Workspace - Light Mode](docs/screenshots/workspace.png)

<details>
<summary>View Deep Graphite Dark Mode</summary>

![OmiClus Workspace - Dark Mode](docs/screenshots/workspace_dark.png)

</details>

### 3. Optuna & K-Finding (Unsupervised Model Selection)

Run **Elbow-$K$** sweeps across candidate domain counts and launch **Optuna** searches (fixed or flexible $K$) optimizing Silhouette or Spatial Coherence without requiring reference annotations, then apply the best configuration directly to the Workspace.

![OmiClus Optuna and K-Finding](docs/screenshots/optuna.png)

---

## Quick Start

### Prerequisites
- Python **3.10+**
- Node.js **18+** and `npm`

### Installation

```bash
git clone https://github.com/AbdelheqMokhtari/omiclus.git
cd omiclus

# 1. Create virtual environment and install Python dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt -e .

# 2. Install frontend dependencies
cd frontend && npm install && cd ..
```

Or run `make install` once `.venv` is created.

### Run Backend + Frontend Together

```bash
make dev
```

Open **http://localhost:5173** in your browser (the FastAPI backend runs on `http://127.0.0.1:8000`). Press `Ctrl+C` to stop both servers cleanly.

---

## Benchmark Datasets

Pre-formatted spatial multi-omics benchmark datasets can be downloaded from:
- **[Spatial-Multi-Omics-Data-Loaders-and-Viewers](https://github.com/AbdelheqMokhtari/Spatial-Multi-Omics-Data-Loaders-and-Viewers)**

Place the downloaded dataset folders under `data/`. OmiClus supports:

| Dataset | Spots | Modalities | Tissue Image | Reference Domains |
| :--- | ---: | :--- | :---: | :--- |
| **Human Lymph Node (HLN A1)** | 3,484 | RNA, ADT | Yes | 10 annotated domains |
| **Mouse Brain** | 9,196 | RNA, ATAC | Yes | 14 ATAC clusters |
| **SPOTS Spleen** | 2,568 | RNA, ADT | Yes | — |
| **Stereo-CITE-seq Thymus** | 4,697 | RNA, ADT | — | — |
| **SpatialGlue Simulation** | 1,296 | RNA, ADT, ATAC | — | 5 generated domains |

Custom datasets can also be uploaded directly from **Dataset Explorer** as `.mat`, `.csv`, or `.npy` files alongside 2D spot coordinates and an optional tissue image.

---

## Command-Line Interface

After an editable install (`pip install -e .`), you can run OmiClus directly from the terminal:

```bash
omiclus --dataset sim --no-save --no-plots
omiclus --dataset hln --k 10 --temperature 10 --max-iter 30
```

---

## Project Structure

```text
omiclus/
├── backend/              # FastAPI REST API, dataset/view services, LMGEC & Optuna workers
├── frontend/             # React + TypeScript + Vite web interface (Soft Mineral & Deep Graphite themes)
├── src/                  # Core LMGEC solver, view/graph builders, evaluation metrics, data loaders
├── tests/                # Pytest suite for backend API, view management, and clustering
├── docs/                 # Sphinx documentation and application screenshots
├── scripts/              # Static demo artifact exporter
├── cli.py                # Command-line entry point (`omiclus`)
├── Makefile              # One-command dev, install, build, and test helpers
└── docker-compose.yml    # Containerized backend + frontend deployment
```

---

## Running Tests & Builds

```bash
make test    # Run pytest backend & core algorithm test suite
make build   # Type-check and build production frontend bundle
```

---

## License & Copyright

Released under the [MIT License](LICENSE).

Copyright (c) 2026 **Abdelheq Mokhtari**, **Lazhar Labiod**, **Mohamed Nadif** — *Centre Borelli UMR 9010, Université Paris Cité*.
