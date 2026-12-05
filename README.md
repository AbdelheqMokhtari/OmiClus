# Spatial multi-omics explorer

Explore groups of similar measurement locations, called **spots**, in a tissue.
Each spot has gene measurements and an x/y position. Some datasets also have a
tissue photograph or other molecular measurements. This app groups spots and
shows the groups as colored spatial domains. No biology background is required.

## Start locally

Use Python 3.10 or newer. From this project folder, run:

```bash
uv venv --allow-existing
source .venv/bin/activate
uv pip install -r requirements.txt
uv pip install -e .
streamlit run app.py --server.headless false
```

Open http://localhost:8501 if a browser does not open automatically. If you do
not use `uv`, create an environment with `python -m venv .venv`, activate it, and
use `python -m pip install -r requirements.txt -e .`.
On Windows, activate with `.venv\Scripts\activate`.
For a smaller Linux CPU-only installation, install `torch torchvision` first
from `https://download.pytorch.org/whl/cpu` using pip's `--index-url` option.

## Try your first analysis

1. Select **Benchmark datasets**, then **spatialglue_sim** (`sim`).
2. Leave **K** at 5. K is the number of groups you want to explore; it is not an
   automatically inferred number of cell types.
3. Use the default **molecular** strategy and click **Run clustering**.
4. Compare the spatial map with the t-SNE plot. Spots with the same color belong
   to the same group. t-SNE displays similarity; it is not a map of the tissue.
5. Download the spot clusters, metrics, or reusable views and embedding.

**Upload your own** accepts expression and coordinates as `.mat`, `.csv`, or
`.npy`. Both files must have the same spot order. Expression has one row per
spot and one column per gene; coordinates have two columns, **x then y**.
CSV files may have column headers, but must not have a spot-ID column.
For MAT files use `gene_expression` and `spatial_coords`, or enter your variable
names under **MAT variable names**. NPY must be numeric, not a pickled object.
A tissue image is optional. Its scale is 1 if coordinates are already image
pixels; otherwise enter the factor mapping coordinates into image pixels.

## Available data and views

The app reads the standardized files already present in `data/`. The underlying
source archives are not needed at runtime. Benchmark data is not bundled into
the Python package.

| CLI alias | Dataset folder | Supplied molecular views | Tissue | Reference labels |
| --- | --- | --- | --- | --- |
| `hln` | `hln_spatialglue` | RNA, ADT | No | Authors' A1 labels: 3,484/3,484, 6 classes |
| `mouse` | `mouse_brain_spatialglue` | RNA, ATAC | No | No ground-truth labels |
| `sim` | `spatialglue_sim` | RNA, ADT, ATAC | No | Yes |
| `stereo` | `stereo_cite_seq` | RNA, ADT | No | Published reference: 4,468/4,697 |
| `spots` | `spots_spleen_rep1` | RNA | Yes | Published reference: 2,568/2,653 |

The default `hln` and `mouse` CLI aliases now use the exact released
SpatialGlue inputs used for article-style comparison. The former exploratory
files remain available as `hln_views` and `mouse_brain_anterior`. HLN labels
come from the authors' separate A1 result bundle, not from the raw modality
files.
The simulation's ground-truth illustration is excluded from model inputs.

Reference annotations were recovered from published sources and aligned to the
exploratory samples where possible. HLN uses a **binary germinal-center versus other tissue** manual
annotation from cell2location, not a complete cell-type map. Mouse uses SPIRAL's
12 marker/H&E-informed classes. SPOTS and Stereo use SpatialGlue's released
`label_origi` (5 and 8 classes), which matches `RNA_label_origi`: these are
published clustering references, **not independent manual ground truth**.
The app and JSON reports show the source, meaning and coverage of each reference.
Missing annotations are excluded from external metrics; all spots still enter
clustering and internal metrics. References never enter view construction.

The original `stereo_cite_seq` export was incorrectly named: it contained
Simulation3 ADT. It has been replaced with real mouse-thymus replicate 1 RNA
and ADT from SpatialGlue. Originals and outdated benchmark outputs are preserved
in `outputs_local/dataset_backups/`. Old Stereo artifacts cannot be reused with
the corrected data.

To reproduce the downloads and conversion:

```bash
uv pip install -r requirements-data.txt
python scripts/prepare_reference_annotations.py --download
```

This verifies source checksums and writes `reference_labels.mat` and a source
JSON beside each real dataset. It uses the raw SpatialGlue archive already in
`data/stereo_cite_seq/_raw/extracted/`. The source audit is in
`outputs_local/annotation_audit/annotation_sources.json`.

`X1` represents processed RNA; `X_adt` and `X_atac` represent separate extra
omics. `X2` represents pretrained ResNet18 image patches. `H1`, `H2`, and
`H_adt`/`H_atac` are their spatial neighbor summaries. The graph uses symmetric
degree normalization and self-loops.

| Strategy | Inputs |
| --- | --- |
| `molecular` (default) | Molecular views and their spatial summaries; works offline |
| `raw` | Molecular views and image patches when available |
| `propagated` | Spatial summaries of molecular and available image views |
| `all` | Every available raw and propagated view |
| `X1,H1` etc. | Exactly those named views; unavailable names produce an error |

ResNet18 downloads pretrained ImageNet weights on first use. Later runs use
PyTorch's local cache. If unavailable, choose molecular views. ImageNet features
are general image features, not a model trained to identify tissue cell types.

Nonnegative molecular input is library-size normalized to 10,000, transformed
with `log1p`, filtered to at most 2,000 variable features, scaled, and reduced by
PCA (dense) or truncated SVD (sparse). Negative-valued input skips count
normalization in `auto` mode. Select `none` for already transformed input,
including nonnegative transformed expression. ADT uses centered log-ratio
normalization; released normalized ATAC peaks are not count-renormalized before
reduction.

The **learned embedding** is a weighted consensus of linear projections of
the selected views. The PyTorch LMGEC solver alternates projections, spot
assignments and centroids. It does not train a graph neural network. t-SNE is
only a display of that embedding.

## Command line

```bash
LMGEC --dataset hln
LMGEC --dataset hln --image
LMGEC --dataset sim --views all
LMGEC --dataset mouse --k 8 --views X1,H1 --seed 0
LMGEC --dataset all --output-dir outputs_local/results
LMGEC --dataset sim --precomputed-views outputs_local/results/spatialglue_sim_views_embeddings.mat --no-save
LMGEC --dataset sim --precomputed-embedding outputs_local/results/spatialglue_sim_views_embeddings.mat --k 6 --no-save
```

`python cli.py` accepts the same options. `LMGEC --help` lists controls for
dimensionality, neighborhood size, iterations, temperature and normalization.
Use `--data-dir` when data lives elsewhere. All full dataset folder names also
work as aliases. If `--k` is omitted, the CLI uses the dataset's article
benchmark setting. The terminal summary reports spot count, raw feature count,
selected/reduced view widths, and metrics rounded to four decimals; reference
annotation details are kept out of this summary. Each run is saved under
`results/{dataset}/{timestamp}/` with `results.json`, `clusters.csv`,
`views_embeddings.mat`, and simple `spatial.png`, `tsne.png`, and
`distribution.png` figures. Use `--no-save` or `--no-plots` to suppress those
artifacts.
Histology patch views are opt-in: add `--image` (or `--image PATH`) to enable
`X2` and `H2`; the default run does not use image features.

Saved views run LMGEC again. Saved embeddings are **reclustered with KMeans**;
this does not repeat LMGEC optimization. Artifacts validate input content and
spot order. Their source configuration is retained in the report. Image pixels
are not included in the fingerprint: saved image features always describe the
image used for the original run, even if you supply a replacement image later.

Silhouette and Calinski–Harabasz are generally better when higher;
Davies–Bouldin is generally better when lower. Spatial neighbor coherence is
the fraction of graph edges joining equal clusters, excluding self-loops.
NMI, ARI and Hungarian-matched macro F1 require at least two annotated spots
from two reference classes and otherwise appear as missing values. They use
only the annotated subset, with its size reported explicitly. Silhouette uses at most 2,000 seeded sampled spots;
other embedding metrics use all spots. The metrics support exploration, not
biological validation or a claim of superiority over other methods.

## Documentation and checks

```bash
uv pip install -r requirements-dev.txt
python -m pytest -q
sphinx-build -W -b html docs outputs_local/docs_html
```

Open `outputs_local/docs_html/index.html`. Local implementation notes, view
descriptions, benchmark outputs and an LNCS paper draft live in `outputs_local/`.
All new files in this working directory have intentionally been left untracked;
no repository was initialized, commits created, or `.gitignore` entries added.

## Optional Streamlit Community Cloud deployment

No site has been published. When you choose to deploy:

1. Create a GitHub repository containing the application source, `src/`,
   `requirements.txt`, and this README.
2. At https://share.streamlit.io connect the repository and select `app.py` as
   the main file. The dependency list does not require the local reference code.
3. Use upload mode immediately. To enable benchmark mode, separately provide
   the standardized `data/<dataset>/modality_*` files on the deployment host;
   `.gitignore` currently excludes `data/`. This project does not automatically
   upload local data or download benchmark archives.
4. Start with molecular views. Fresh image embedding extraction requires a
   weight download and more CPU/memory; saved views avoid repeated extraction.

Keep `LMGEC/`, `outputs_local/`, and the local implementation plan out of a future
publication by selecting source files explicitly. If a Git repository is later
initialized, `.git/info/exclude` can keep local materials out of status and
ordinary staging without changing shared `.gitignore` rules.

## References

The solver is a PyTorch adaptation of Fettal, Labiod and Nadif,
[Simultaneous Linear Multi-view Attributed Graph Representation Learning and Clustering](https://doi.org/10.1145/3539597.3570367), WSDM 2023.
The supplied `LMGEC/` code was used as a local reference and is not imported.
Dataset and metric selection was motivated by
[Learning to Cluster Rare Cell Types](https://ojs.aaai.org/index.php/AAAI/article/view/37646),
AAAI 2026. This demo is not a reproduction of that paper's CRCT algorithm or
experimental protocol; its matching convention and metric definitions are
explicitly documented above.
