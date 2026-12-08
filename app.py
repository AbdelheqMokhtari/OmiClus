"""Digital Histology Lab Streamlit interface."""
from io import BytesIO
import json
import matplotlib.pyplot as plt
import numpy as np
import streamlit as st

from src.data import Dataset, DEFAULT_DATA_ROOT, load_dataset, load_matrix
from src.pipeline import run, write_mat
from src.plotting import embedding_plot, spatial_plot
from src.labels import reference_summary

st.set_page_config(page_title="Digital Histology Lab", page_icon="🔬", layout="wide", initial_sidebar_state="collapsed")
st.markdown("""
<style>
[data-testid="stSidebar"], [data-testid="collapsedControl"] {display:none}
.stApp {background:#F7F9F8;color:#16202A} [data-testid="stHeader"] {background:transparent}
.lab-card {background:#fff;border:1px solid #DCE4E2;border-radius:12px;padding:1rem;margin:.4rem 0 .8rem}
.lab-kicker {color:#0F766E;font-size:.75rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase}
.lab-muted {color:#52606D} div[data-testid="stMetric"] {background:#fff;border:1px solid #DCE4E2;border-radius:12px;padding:.7rem}
button[kind="primary"] {background:#0F766E;border-color:#0F766E}
</style>
""", unsafe_allow_html=True)

BENCHMARKS = {
    "hln_spatialglue": ("HLN", 10, "RNA · ADT · Tissue image · Coordinates"),
    "mouse_brain_spatialglue": ("Mouse Brain", 15, "RNA · ATAC · Coordinates"),
    "spots": ("SPOTS", 5, "RNA · Tissue image · Coordinates"),
    "stereo": ("Stereo-CITE-seq", 5, "RNA · Coordinates"),
    "sim": ("SpatialGlue Sim", 5, "RNA · Ground-truth map · Coordinates"),
}


def cluster_figure(dataset, labels, opacity=70, point_size=14):
    if dataset.image is None:
        return spatial_plot(dataset, labels)
    from PIL import Image
    fig, ax = plt.subplots(figsize=(7, 6), constrained_layout=True)
    ax.imshow(Image.open(dataset.image).convert("RGB"), alpha=max(0, 1 - opacity / 100))
    coords = np.asarray(dataset.image_coords if dataset.image_coords is not None else dataset.coords)
    if dataset.image_coords is None:
        coords = coords * dataset.image_scale
    cmap = plt.get_cmap("tab20", int(max(labels)) + 1)
    ax.scatter(coords[:, 0], coords[:, 1], c=labels, cmap=cmap, s=point_size,
               alpha=max(.15, opacity / 100), vmin=-.5, vmax=max(labels) + .5)
    ax.set(title="Tissue map · discovered spatial zones", xlabel="x (image pixels)", ylabel="y (image pixels)")
    ax.set_aspect("equal")
    return fig


def coordinate_preview(dataset):
    """Show the raw spatial grid without implying any discovered clusters."""
    fig, ax = plt.subplots(figsize=(7, 6), constrained_layout=True)
    coords = np.asarray(dataset.coords)
    ax.scatter(coords[:, 0], coords[:, 1], s=12, color="#0F766E", alpha=.65)
    ax.invert_yaxis()
    ax.set_aspect("equal")
    ax.set(title="Raw spatial grid · before clustering", xlabel="x", ylabel="y")
    return fig


def upload_dataset():
    st.markdown('<div class="lab-card"><span class="lab-kicker">Custom upload</span><br><span class="lab-muted">Use matching spot order in expression and coordinates.</span></div>', unsafe_allow_html=True)
    a, b, c = st.columns(3)
    expression = a.file_uploader("Gene expression · required", type=["mat", "csv", "npy"], key="upload_expression")
    coords = b.file_uploader("Spatial coordinates (x, y) · required", type=["mat", "csv", "npy"], key="upload_coords")
    tissue = c.file_uploader("Tissue microscope image · optional", type=["png", "jpg", "jpeg", "tif", "tiff"], key="upload_tissue")
    scale = st.number_input("Coordinate-to-image scale", min_value=.000001, value=1.0, format="%.6f")
    if expression is None or coords is None:
        st.button("Run Spatial Clustering", type="primary", disabled=True)
        return None
    try:
        return Dataset("custom", load_matrix(expression), load_matrix(coords, "coords"), image=tissue, image_scale=scale).validate()
    except (ValueError, OSError, KeyError) as exc:
        st.error(str(exc)); return None


st.markdown('<div class="lab-kicker">Digital Histology Lab</div>', unsafe_allow_html=True)
st.title("Explore spatial tissue domains")
st.write("A clear view of how molecular activity and tissue location combine to reveal spatial zones.")
mode = st.radio("Workspace", ["Explore Benchmark Datasets", "Upload your own"], format_func=lambda value: "Upload Your Own Tissue & Data" if value == "Upload your own" else value, horizontal=True, label_visibility="collapsed")
dataset, alias = None, "custom"
if mode == "Explore Benchmark Datasets":
    alias = st.selectbox("Benchmark dataset", list(BENCHMARKS), index=2, format_func=lambda key: BENCHMARKS[key][0])
    label, default_k, modalities = BENCHMARKS[alias]
    st.caption(f"{modalities}  ·  reference data: `{DEFAULT_DATA_ROOT}`")
    try:
        dataset = load_dataset(alias)
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Dataset unavailable: {exc}")
    replacement = st.file_uploader("Optional replacement tissue image", type=["png", "jpg", "jpeg", "tif", "tiff"], key="benchmark_image")
    if dataset is not None and replacement is not None:
        dataset.image = replacement
        dataset.image_scale = st.number_input("Coordinate-to-image scale", min_value=.000001, value=float(dataset.image_scale), format="%.6f")
else:
    default_k = 5
    dataset = upload_dataset()

if dataset is not None:
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Spots", f"{len(dataset.coords):,}")
    m2.metric("RNA features", f"{dataset.expression.shape[1]:,}")
    m3.metric("Extra omics", len(dataset.extras))
    m4.metric("Tissue image", "Available" if dataset.image is not None else "Not attached")
    annotation = reference_summary(dataset)
    if dataset.image is not None:
        st.image(dataset.image, caption="Raw tissue image · before clustering", width="stretch")
    else:
        st.info("No microscope image is attached to this benchmark. The raw spatial grid is shown instead; no clusters have been assigned yet.")
        st.pyplot(coordinate_preview(dataset), clear_figure=True)
    st.markdown('<div class="lab-card"><span class="lab-kicker">Run analysis</span></div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1, 2, 1])
    k = c1.number_input("Clusters (K)", min_value=2, value=int(default_k), step=1)
    strategy = c2.selectbox("View strategy", ["all", "propagated", "raw", "molecular"], format_func=lambda x: {"all":"Combined local + propagated (X1 + X2 + H1 + H2)", "propagated":"Propagated views (H1 + H2)", "raw":"Precomputed / raw views", "molecular":"Molecular only"}[x])
    run_button = c3.button("Run Spatial Clustering", type="primary", width="stretch")
    with st.expander("Advanced Graph & View Settings"):
        dimensions = st.number_input("PCA/view dimensions", 1, 256, 32)
        neighbors = st.number_input("Spatial neighbors", 1, 100, 6)
        iterations = st.number_input("Maximum iterations", 1, 500, 30)
        tolerance = st.number_input("Convergence tolerance", min_value=0.0, value=1e-6, format="%.1e")
        temperature = st.number_input("View-weight temperature", min_value=.001, value=10.0)
        normalization = st.selectbox("Expression normalization", ["auto", "counts", "none"],
                                     help="Auto detects count-like matrices; use none for already transformed data.")
        radius = st.number_input("Image patch radius", 1, 256, 32)
        seed = st.number_input("Random seed", min_value=0, value=0)
    signature = repr((mode, alias, k, strategy, dimensions, neighbors, iterations, tolerance, temperature,
                      normalization, radius, seed, str(dataset.image)))
    if run_button:
        try:
            with st.spinner("Constructing views and finding spatial domains…"):
                result = run(dataset, k=int(k), selection=strategy, dimensions=int(dimensions), neighbors=int(neighbors),
                             max_iter=int(iterations), tolerance=float(tolerance), temperature=temperature, seed=int(seed),
                             normalization=normalization, patch_radius=int(radius))
                mat = BytesIO(); write_mat(mat, result, dataset)
                csv = "spot_id,cluster\n" + "\n".join(f"{spot},{label}" for spot, label in zip(dataset.spot_ids, result.result.labels))
                st.session_state.analysis = {"signature": signature, "result": result, "dataset": dataset, "mat": mat.getvalue(), "csv": csv}
        except (ValueError, OSError, RuntimeError, KeyError) as exc:
            st.error(str(exc))
    analysis = st.session_state.get("analysis")
    if analysis and analysis["signature"] == signature:
        result, active_dataset = analysis["result"], analysis["dataset"]
        report = result.report
        st.success("Clustering complete")
        overlay, size = st.columns(2)
        opacity = overlay.slider("Overlay opacity", 0, 100, 70, key="overlay_opacity")
        point_size = size.slider("Cluster point size", 2, 40, 14, key="cluster_point_size")
        left, right = st.columns(2)
        left.pyplot(cluster_figure(active_dataset, result.result.labels, opacity, point_size), clear_figure=True)
        right.pyplot(embedding_plot(result.result.embedding, result.result.labels, int(report["seed"])), clear_figure=True)
        a, b, c, d = st.columns(4)
        a.metric("Spots analyzed", f"{len(active_dataset.coords):,}")
        b.metric("Discovered domains", int(report["k"]))
        c.metric("Spatial coherence", f"{report['metrics'].get('spatial_neighbor_coherence', 0):.4f}")
        d.metric("Reference alignment", f"NMI {report['metrics'].get('nmi', 0):.4f}" if report.get("reference_labels_available") else "Not available")
        tab1, tab2, tab3 = st.tabs(["Cluster Breakdown", "Cross-Reference Pipeline", "Download Results"])
        with tab1:
            labels, counts = np.unique(result.result.labels, return_counts=True)
            st.dataframe([{"Cluster": int(label) + 1, "Spots": int(count)} for label, count in zip(labels, counts)], hide_index=True)
            st.json({name: (None if value is None else round(float(value), 4)) for name, value in report["metrics"].items()})
        with tab2:
            st.write("Views combined in this run:", ", ".join(report.get("views", [])))
            if annotation.get("n_annotated"):
                st.info(f"Reference labels cover {annotation['n_annotated']:,}/{annotation['n_total']:,} spots.")
        with tab3:
            st.download_button("Download cluster labels (.csv)", analysis["csv"], "clusters.csv", "text/csv")
            st.download_button("Download embeddings (.mat)", analysis["mat"], "views_embeddings.mat", "application/octet-stream")
            st.download_button("Download metrics (.json)", json.dumps(report, indent=2), "metrics.json", "application/json")
    elif analysis:
        st.info("Settings changed. Run Spatial Clustering again to update the result.")
