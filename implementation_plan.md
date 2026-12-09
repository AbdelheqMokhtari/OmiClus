# Agent Implementation Plan: Spatial Multi-Omics Demo & PyTorch LMGEC

## 1. Objective & Scope

Build a clean, modular spatial multi-omics clustering web application and CLI built on a **PyTorch** port of **LMGEC** (replacing TensorFlow to avoid runtime warnings), supported by lightweight **Sphinx** documentation, an end-user **`README.md`**, local & Streamlit Cloud deployment instructions, and local non-Git-tracked research/documentation deliverables.

### Datasets & 3-Modality Structure
The repository contains five datasets under `data/`:
- `hln_views`
- `mouse_brain_anterior`
- `spatialglue_sim`
- `stereo_cite_seq`
- `spots_spleen_rep1`

Each dataset uses up to three standardized modalities aligned across $N$ spots (rows = spots, columns = features):
1. **`modality_1_gene_expression/`**: `.mat` files containing gene expression (continuous/sparse counts or expression values, never binary yes/no), optional additional omics matrices (such as ADT/ATAC), and ground-truth or reference labels when available.
2. **`modality_2_images/`**: Tissue histology images (`hires.png` preferred over `lowres.png` when both exist). Some datasets (such as `stereo_cite_seq` or `spatialglue_sim`) may lack a tissue image—handle missing images gracefully without crashing.
3. **`modality_3_spatial_coords/`**: 2D spatial coordinates (`(x, y)`) and scale factors to map spots onto tissue images and construct the spatial neighbor graph.

---

## 2. View Construction & Cross-Referencing

- **Primary & Molecular Views (`X1`, plus extra omics):** Preprocess raw/dense expression matrices cleanly (library-size normalization, `log1p`, feature filtering/standardization, and PCA/SVD dimensionality reduction) to produce `X1`, and keep extra omics modalities as separate aligned views when present.
- **Visual Patch View (`X2`):** When a tissue image is available, project spatial coordinates to image pixel coordinates using scale factors, crop fixed-radius patches around each spot, and extract embeddings via a pretrained backbone (such as `ResNet` in PyTorch). When no image is available, skip or fall back cleanly.
- **Spatial Graph Propagation (`H1`, `H2`):** Build a spatial neighbor graph from spatial coordinates and use a normalized graph operator $\tilde{G}$ (such as symmetric or row-normalized adjacency with self-loops, rather than raw unnormalized adjacency sums) to compute propagated views:
  $$H_1 = \tilde{G} X_1, \qquad H_2 = \tilde{G} X_2$$
- **View Combinations & Persistence:** Support configurable view sets (e.g., `[X1, X2]`, `[H1, H2]`, or `[X1, X2, H1, H2]` plus any extra omics view) and save per-dataset views and learned embeddings as `.mat` files so both the CLI and web app can run with precomputed or freshly computed views.

---

## 3. PyTorch LMGEC, CLI & Streamlit App

### PyTorch LMGEC (`src/lmgec_torch.py`)
- Port the LMGEC algorithm from the reference code in `LMGEC/` into pure **PyTorch** (`torch`, `numpy`, `scipy`) with zero TensorFlow imports or warnings.
- Expose a consistent interface returning cluster assignments, learned embeddings, and training/optimization logs.

### CLI (`cli.py` / `LMGEC` command)
- Support `LMGEC --dataset <alias>` (e.g., `hln`, `mouse`, `spots`, `stereo`, `sim` / `spatialglue_sim`), along with options for `K`, view selection, precomputed embeddings, and saving results.
- Compute both **internal** (e.g., silhouette, Davies-Bouldin, Calinski-Harabasz, spatial neighbor coherence) and **external** (when ground-truth labels are available: NMI, ARI, F1) clustering metrics, aligned with the AAAI-26 spatial multi-modal omics evaluation reference (`https://ojs.aaai.org/index.php/AAAI/article/view/37646`).
- Print and document the **nature of the embedding** for each dataset clearly.

### Streamlit Web App (`app.py`)
- **Mode 1 — Benchmark Dataset Explorer:** Select one of the 5 datasets, view the tissue image if available (or allow uploading a custom tissue image), choose `K`, choose the cross-referencing / view strategy or precomputed embeddings, run PyTorch LMGEC, and render colored spatial zones on the image/coordinates plus a **t-SNE** or **UMAP** projection of the embeddings and evaluation metrics.
- **Mode 2 — Custom Tissue & Omics Upload:** Allow uploading an optional tissue image, spatial coordinates (`.mat`, `.csv`, or `.npy`), and gene expression (`.mat`, `.csv`, or `.npy`), run PyTorch LMGEC, and display colored tissue zones (when an image is provided) plus a **t-SNE** or **UMAP** plot of the resulting embeddings.

---

## 4. Docs, End-User README & Non-Git-Tracked Deliverables

- **End-User `README.md` (Tracked in Git):** Write a simple, clear tutorial addressed directly to the end user (including non-biologists and users with minimal technical background). Do not address the project author or assume deep computing knowledge.
- **Sphinx Docs (`docs/` — Tracked in Git):** Create a lightweight Sphinx documentation set (simpler than `PolyClustX` docs) covering setup, dataset views, CLI usage, and app walkthroughs.
- **Non-Git-Tracked Deliverables (`outputs_local/` — Must be in `.gitignore`):**
  1. **DASFAA 2027 LaTeX Paper:** Draft a demo paper in `outputs_local/paper_dasfaa2027/` using the DASFAA 2027 template (`https://dasfaa2027.github.io/`) with a placeholder code title (e.g., `CODENAME_SPATIAL_LMGEC_DEMO`).
  2. **Implementation & Modification Guide:** Write `outputs_local/docs_notes/IMPLEMENTATION_NOTES.md` detailing what was built, how LMGEC was ported from TensorFlow to PyTorch, and what was modified.
  3. **Benchmark Results JSON:** Save dataset evaluation metrics to `outputs_local/results/benchmark_results.json`.
  4. **Views Description README:** Write `outputs_local/views_and_embeddings/VIEWS_README.md` explaining what each constructed view represents for each dataset.

---

## 5. Simple Commands to Deploy & Open in Browser

### 1. Local Setup & Launch (Opens Browser Automatically)
```bash
uv venv && source .venv/bin/activate
uv pip install -r requirements.txt
streamlit run app.py --server.headless false
```
*(If `streamlit` does not open the browser automatically, open `http://localhost:8501` in your browser.)*

### 2. CLI Evaluation Example
```bash
LMGEC --dataset hln
```

### 3. Live Online Deployment (Streamlit Community Cloud)
1. Push your code, `app.py`, `requirements.txt`, and `README.md` to GitHub (ensuring `outputs_local/` is ignored).
2. Go to [share.streamlit.io](https://share.streamlit.io/), connect your GitHub repository, set **Main file path** to `app.py`, and click **Deploy** to get a public browser URL.

---

## 6. Commitizen (`cz`) Micro-Commit Schedule (Nov 30, 2026 – Dec 7, 2026)

Follow **Commitizen (`cz`) Conventional Commits** (`feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, `perf:`) with small, focused **micro-commits**—**3 commits per day** starting **November 30, 2026** through **December 7, 2026** (24 micro-commits total):

### Monday, Nov 30, 2026
1. `chore(repo): initialize project layout, .gitignore, and outputs_local ignore rules`
2. `feat(data): add unified loader for .mat, .csv, and .npy spatial modalities`
3. `fix(data): handle missing histology images and sparse expression matrices cleanly`

### Tuesday, Dec 1, 2026
4. `feat(views): implement expression preprocessing and PCA reduction for X1 view`
5. `feat(views): extract ResNet spot patches for X2 when tissue image exists`
6. `feat(views): add normalized spatial graph propagation for H1 and H2 views`

### Wednesday, Dec 2, 2026
7. `refactor(model): port LMGEC clustering from TensorFlow to pure PyTorch`
8. `perf(model): add precomputed view and embedding .mat export and loading`
9. `feat(metrics): implement internal, spatial, and external clustering metrics`

### Thursday, Dec 3, 2026
10. `feat(cli): add LMGEC command-line interface with dataset alias resolution`
11. `feat(cli): print embedding nature and save benchmark results JSON`
12. `docs(notes): write non-tracked implementation notes and views explanation`

### Friday, Dec 4, 2026
13. `feat(viz): add spatial domain image overlay and t-SNE/UMAP plotters`
14. `feat(app): build benchmark dataset mode with K, view options, and image upload`
15. `feat(app): build custom tissue image, coordinates, and expression upload mode`

### Saturday, Dec 5, 2026
16. `fix(app): guard against missing images and mismatched upload dimensions`
17. `docs(readme): write simple end-user tutorial for non-technical users`
18. `docs(deploy): add simple local and Streamlit Cloud launch instructions`

### Sunday, Dec 6, 2026
19. `docs(sphinx): set up lightweight Sphinx configuration and index page`
20. `docs(sphinx): add dataset views guide and CLI/app usage documentation`
21. `docs(paper): draft DASFAA 2027 demo paper in outputs_local with code title`

### Monday, Dec 7, 2026
22. `refactor(views): refine view combination defaults and embedding summaries`
23. `fix(cli): polish CLI output formatting and exit status handling`
24. `chore(release): verify local launch, browser view, and non-tracked outputs`