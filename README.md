# Omiclust — Multi-View Spatial Domain Clustering

Omiclust is an interactive research platform for preparing, clustering, and comparing representations of spatial multi-omics data. It uses Linear Multi-view Graph Embedding and Clustering (LMGEC) as its clustering backbone.

---

## Quick Start (One Command)

Ensure `.venv` and `frontend/node_modules` are installed (see [Installation](#installation)), then launch **both** the FastAPI backend (`:8000`) and React frontend (`:5173`) at once:

```bash
make dev
```

Open **http://localhost:5173** in your browser. Press `Ctrl+C` to stop both servers cleanly.

---

## Installation

```bash
# 1. Python environment & backend dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt -e .

# 2. Frontend dependencies
cd frontend
npm install
```

Or simply run `make install` once `.venv` exists.

---

## How to Use the Application

### 1. Dataset Explorer (First Tab)
- **Select or Upload a Dataset**: Pick one of the 5 built-in benchmarks (`HLN`, `Mouse Brain`, `SPOTS Spleen`, `Stereo-CITE-seq Thymus`, `Simulation`) or upload your own `.mat` / `.csv` / `.npy` files with an optional tissue image.
- **Inspect Reference & Tissue Context**: View the tissue microscopy image, spatial spots colored by reference domains, and the reference domain distribution. Click any spot to inspect its top RNA/ADT/ATAC features and histology patch.
- **Build Custom Views & Spatial Graphs**:
  - **Molecular Views** (`RNA`, `ADT`, `ATAC`): Configure `Top Var Features` (highest-variance genes/peaks), `Normalization` (`auto`, `counts`, `none`), and optional `PCA / SVD` dimensionality reduction.
  - **Vision Backbone Views** (`Tissue Image`): Extract spot-centered tissue patches using **ResNet18**, **ResNet50**, or **VGG16** (without classification head), with optional PCA reduction and normalization.
  - **Spatial Graphs**: Construct standalone **Graph-as-a-View** ($X = I$) or couple any spatial graph (`k-NN`, `Mutual k-NN`, `Gaussian/RBF`, `Radius`, `Delaunay`, `Gabriel`, with self-loop weight $\beta$) with an existing feature view.
- **Save / Delete Views**: Save individual views (or all at once) to `outputs_local/saved_views/` for instant reuse.

### 2. Workspace (Second Tab)
- **Dataset & Views**: Choose any benchmark or uploaded dataset and select the created views to combine.
- **Domains ($K$) & Robustness (`Runs`)**: Choose the number of domains $K$ and optionally run Omiclust multiple times (`1–20` runs) to report `mean ± std` metrics (displaying the final run's maps and $\alpha$ weights).
- **Omiclust Hyperparameters**: Configure `Temperature`, `Embedding Dim (p)` (default $K + 1$), `Max Iterations`, and optional `Seed` (leave blank for random).
- **Interactive Visualization & Spot Inspector**: Explore **Split** (`Spatial + UMAP/t-SNE/PCA`), **Spatial**, **UMAP**, **t-SNE**, and **PCA** views, toggle **Compare w/ Reference** when reference labels exist, filter clusters, export `.csv`/`.mat`, or click **Keep Run** to save the experiment.

### 3. Optuna & K-Finding (Third Tab)
- **Find $K$**: Sweep across $K$ to inspect **Elbow Inertia**, **Silhouette**, **Spatial Coherence**, and **Reference NMI/ARI** curves.
- **Optuna Search**: Optimize `Temperature`, `Embedding Dim (p)`, and `Max Iterations` under **Fixed $K$** or **Flexible $K$**, then click **Apply to Workspace**.

### 4. Multi-View Comparison & Cluster Analysis
- **Multi-View Comparison**: Compare single-view and multi-view runs side-by-side with metrics and runtimes.
- **Cluster Analysis**: Inspect full metrics (`mean ± std` for multi-run experiments), side-by-side Predicted vs. Reference maps, a square **Confusion Matrix**, cluster size distributions, convergence loss, and representative spots.

---

## Supported Benchmark Datasets

The standardized benchmark datasets (`data/`) can be downloaded and prepared from:
👉 **[Spatial-Multi-Omics-Data-Loaders-and-Viewers](https://github.com/AbdelheqMokhtari/Spatial-Multi-Omics-Data-Loaders-and-Viewers)**

| Dataset | Spots | Modalities | Tissue Image | Reference Domains |
| --- | --- | --- | --- | --- |
| `hln` | 3,484 | RNA (18,085), ADT (31) | Visium CytAssist H&E | 10 classes (`1..10`) |
| `mouse_brain` | 9,196 | RNA (22,914), ATAC (121,068) | DBiT-seq Brightfield | 14 classes |
| `spots_spleen` | 2,568 | RNA (32,285), ADT (21) | Visium H&E | — |
| `stereo_cite_seq_thymus` | 4,697 | RNA (23,622), ADT (51) | — | — |
| `simulation` | 1,296 | RNA (1,000), ADT (100), ATAC (1,000) | — | 5 classes (`1..5`) |

---

## Project Structure

```text
├── backend/app/          # FastAPI routes, Pydantic schemas, dataset/clustering services, workers
├── frontend/src/         # React + TypeScript + Tailwind + Plotly WebGL application
├── src/                  # Core PyTorch LMGEC algorithm, view builders, metrics, data loaders
├── tests/                # Pytest suite (scientific pipeline + FastAPI integration tests)
├── cli.py                # Command-line interface
├── app.py                # Legacy Streamlit interface
├── Makefile              # One-command dev launcher, test, and build targets
└── docker-compose.yml    # Containerized backend + frontend deployment
```

---

## CLI, Legacy Streamlit & Deployment

- **Run Tests**: `make test` (or `.venv/bin/pytest -q`)
- **CLI Usage**: `.venv/bin/omiclust --dataset sim --no-save --no-plots` after an editable install. The `LMGEC` entry point also works.
- **Legacy Streamlit**: `.venv/bin/streamlit run app.py`
- **Docker**: `make docker-up` (Backend on `:8000`, Frontend on `:4173`)
- **Static Demo Mode (Vercel)**: Export precomputed bundles with `.venv/bin/python scripts/export_demo_data.py` and build with `VITE_STATIC_MODE=true npm run build` inside `frontend/`.
