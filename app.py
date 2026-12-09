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
from src.views import build_views, molecular_view
from src.views import spatial_graph
from sklearn.cluster import KMeans

st.set_page_config(page_title="Digital Histology Lab", page_icon="🔬", layout="wide", initial_sidebar_state="collapsed")
st.markdown("""
<style>
[data-testid="stSidebar"], [data-testid="collapsedControl"] {display:none}
.stApp {background:linear-gradient(180deg,#f7faf9 0%,#eef4f2 100%);color:#16202A}
[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stStatusWidget"], [data-testid="stDecoration"], .stDeployButton {display:none !important}
.block-container {max-width:1400px;padding-top:2rem;padding-bottom:4rem}
.lab-card {background:rgba(255,255,255,.92);border:1px solid #d5e2de;border-radius:18px;padding:1.15rem 1.3rem;margin:.45rem 0 .9rem;box-shadow:0 10px 28px rgba(22,52,48,.06)}
.lab-kicker {color:#0F766E;font-size:.75rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase}
.lab-muted {color:#52606D} div[data-testid="stMetric"] {background:#fff;border:1px solid #DCE4E2;border-radius:14px;padding:.7rem;box-shadow:0 6px 18px rgba(22,52,48,.05)}
div[data-baseweb="tab-list"] {gap:8px} button[data-baseweb="tab"] {border-radius:999px;padding:.5rem 1rem}
button[kind="primary"] {background:#0F766E;border-color:#0F766E}
</style>
""", unsafe_allow_html=True)

BENCHMARKS = {
    "hln": ("HLN", 10, "RNA · ADT · Tissue image · Coordinates"),
    "mouse": ("Mouse Brain", 14, "RNA · ATAC · Tissue image · Coordinates"),
    "spots": ("SPOTS", 5, "RNA · Tissue image · Coordinates"),
    "stereo": ("Stereo-CITE-seq", 8, "RNA · Coordinates"),
    "sim": ("SpatialGlue Sim", 5, "RNA · Ground-truth map · Coordinates"),
}


@st.cache_data(show_spinner=False)
def cached_benchmark(alias):
    """Keep benchmark reloads instantaneous while leaving uploaded data uncached."""
    return load_dataset(alias)


@st.cache_data(show_spinner=False)
def cached_preparation(alias, dimensions, max_features, neighbors, graph_type, graph_radius,
                       normalization, patch_radius, seed):
    dataset = load_dataset(alias)
    return build_views(dataset, "all", dimensions, neighbors, seed, normalization,
                       patch_radius, max_features, graph_type, graph_radius)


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
    coords = np.asarray(dataset.image_coords if dataset.image_coords is not None else dataset.coords)
    if dataset.image is not None and dataset.image_coords is not None:
        from PIL import Image
        ax.imshow(Image.open(dataset.image).convert("RGB"))
        ax.scatter(coords[:, 0], coords[:, 1], s=9, facecolors="none", edgecolors="#0F766E", alpha=.7, linewidths=.5)
        ax.set(title="Registered spot centers · before clustering", xlabel="image x", ylabel="image y")
    else:
        ax.scatter(coords[:, 0], coords[:, 1], s=12, color="#0F766E", alpha=.65)
        ax.invert_yaxis()
        ax.set(title="Raw spatial grid · before clustering", xlabel="x", ylabel="y")
    ax.set_aspect("equal")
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


def research_tools(dataset, prepared, dimensions, max_features, neighbors, graph_type, graph_radius,
                   normalization, radius, seed, iterations, tolerance, strategy):
    """Secondary research controls kept below the primary clustering workflow."""
    st.markdown('<div class="lab-card"><span class="lab-kicker">Research lab</span><br><span class="lab-muted">Optional model selection tools. They do not change the main run until you apply a choice.</span></div>', unsafe_allow_html=True)
    tune_metric = st.selectbox("Optimization objective", ["silhouette", "spatial_neighbor_coherence", "calinski_harabasz", "davies_bouldin"], key="tune_metric")
    tune_trials = st.slider("Optuna trials", 3, 20, 6, key="tune_trials")
    tune_col, choose_col = st.columns(2)
    optuna_button = tune_col.button("Research parameters", width="content", disabled=not bool(prepared))
    choose_button = choose_col.button("Suggest K (elbow)", width="content", disabled=not bool(prepared))
    if optuna_button:
        try:
            import optuna
            direction = "minimize" if tune_metric == "davies_bouldin" else "maximize"
            study = optuna.create_study(direction=direction, sampler=optuna.samplers.TPESampler(seed=int(seed)), pruner=optuna.pruners.MedianPruner())
            def objective(trial):
                trial_k = trial.suggest_int("k", 2, min(15, len(dataset.coords) - 1))
                trial_neighbors = trial.suggest_int("neighbors", 3, min(20, len(dataset.coords) - 1))
                trial_dimensions = trial.suggest_int("dimensions", 8, min(100, int(dimensions) * 2))
                trial_temperature = trial.suggest_float("temperature", 1.0, 30.0, log=True)
                trial_result = run(dataset, k=trial_k, selection=strategy, dimensions=trial_dimensions, neighbors=trial_neighbors,
                                   max_iter=min(int(iterations), 10), tolerance=float(tolerance), temperature=trial_temperature,
                                   seed=int(seed), normalization=normalization, patch_radius=int(radius), max_features=int(max_features),
                                   graph_type=graph_type, graph_radius=float(graph_radius) if graph_type == "radius" and graph_radius else None)
                value = trial_result.report["metrics"].get(tune_metric)
                if value is None or not np.isfinite(value):
                    raise optuna.TrialPruned()
                return float(value)
            with st.spinner(f"Running {tune_trials} TPE trials for {tune_metric}…"):
                study.optimize(objective, n_trials=int(tune_trials), show_progress_bar=False)
            st.session_state.optuna_result = {"metric": tune_metric, "value": study.best_value, "params": study.best_params}
        except (ImportError, ValueError, OSError, RuntimeError, KeyError) as exc:
            st.error(str(exc))
    if "optuna_result" in st.session_state:
        research = st.session_state.optuna_result
        st.success(f"Best {research['metric']}: {research['value']:.4f}")
        st.json(research["params"])
    if choose_button:
        try:
            with st.spinner("Estimating a practical K range from the prepared RNA view…"):
                x = molecular_view(dataset.expression, int(dimensions), max_features=int(max_features), seed=int(seed), normalization=normalization)
                ks = list(range(2, min(12, len(x) - 1) + 1))
                inertias = [KMeans(k0, n_init=5, random_state=int(seed)).fit(x).inertia_ for k0 in ks]
                st.session_state.k_suggestion = (ks, inertias)
        except (ValueError, RuntimeError) as exc:
            st.error(str(exc))
    if "k_suggestion" in st.session_state:
        ks, inertias = st.session_state.k_suggestion
        fig, ax = plt.subplots(figsize=(7, 2.8), constrained_layout=True)
        ax.plot(ks, inertias, marker="o", color="#0F766E")
        ax.set(xlabel="K", ylabel="Within-cluster inertia", title="Elbow guide for K")
        ax.grid(alpha=.2)
        st.pyplot(fig, clear_figure=True)
        st.caption("Choose the elbow as a starting point; biological validation and reference metrics remain important.")


st.markdown('<div class="lab-kicker">Digital Histology Lab</div>', unsafe_allow_html=True)
st.title("Explore spatial tissue domains")
st.write("A clear view of how molecular activity and tissue location combine to reveal spatial zones.")
mode = st.radio("Workspace", ["Explore Benchmark Datasets", "Upload your own"], format_func=lambda value: "Upload Your Own Tissue & Data" if value == "Upload your own" else value, horizontal=True, label_visibility="collapsed")
dataset, alias = None, "custom"
if mode == "Explore Benchmark Datasets":
    alias = st.selectbox("Benchmark dataset", list(BENCHMARKS), index=2, format_func=lambda key: BENCHMARKS[key][0])
    label, default_k, modalities = BENCHMARKS[alias]
    st.caption(modalities)
    try:
        dataset = cached_benchmark(alias)
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Dataset unavailable: {exc}")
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
    raw_left, raw_right = st.columns(2, gap="large")
    with raw_left:
        st.markdown('<div class="lab-card"><span class="lab-kicker">01 · Tissue context</span></div>', unsafe_allow_html=True)
        if dataset.image is not None:
            st.image(dataset.image, caption="Benchmark tissue image", width="stretch")
        else:
            st.info("This benchmark has no microscope image.")
    with raw_right:
        st.markdown('<div class="lab-card"><span class="lab-kicker">02 · Spatial coordinates</span></div>', unsafe_allow_html=True)
        st.pyplot(coordinate_preview(dataset), clear_figure=True)
    st.markdown('<div class="lab-card"><span class="lab-kicker">03 · Analysis recipe</span><br><span class="lab-muted">Start with raw data. Configure preprocessing and graph construction first; choose representations only after they exist.</span></div>', unsafe_allow_html=True)
    valid_reference = [] if dataset.labels is None else [str(value).strip() for value in dataset.labels
                                                         if str(value).strip().lower() not in {"", "-1", "nan", "none"}]
    reference_k = len(set(valid_reference)) if len(set(valid_reference)) > 1 else int(default_k)
    reference_k = max(2, min(reference_k, min(30, len(dataset.coords) - 1)))
    k = st.slider("Number of clusters (K)", min_value=2, max_value=min(30, len(dataset.coords) - 1), value=reference_k, step=1)
    with st.expander("Advanced Graph & View Settings"):
        dimensions = st.number_input("PCA/view dimensions", 1, 256, 32)
        max_features = st.number_input("Informative genes / peaks", 100, 50000, 2000, step=100,
                                       help="Sparse filtering keeps at most this many highest-variance features per molecular view.")
        neighbors = st.number_input("Spatial neighbors", 1, 100, 6)
        graph_type = st.selectbox("Graph construction", ["knn", "mutual_knn", "radius", "gaussian", "delaunay", "gabriel"],
                                 format_func=lambda x: {"knn":"k-NN", "mutual_knn":"Mutual k-NN", "radius":"ε-ball / radius", "gaussian":"Gaussian / RBF", "delaunay":"Delaunay triangulation", "gabriel":"Gabriel graph"}[x])
        graph_radius = st.number_input("Graph radius (0 = auto)", min_value=0.0, value=0.0, format="%.3f") if graph_type == "radius" else 0.0
        iterations = st.number_input("Maximum iterations", 1, 500, 30)
        tolerance = st.number_input("Convergence tolerance", min_value=0.0, value=1e-6, format="%.1e")
        temperature = st.number_input("View-weight temperature", min_value=.001, value=10.0)
        normalization = st.selectbox("Expression normalization", ["auto", "counts", "none"],
                                     help="Auto detects count-like matrices; use none for already transformed data.")
        radius = st.number_input("Image patch radius", 1, 256, 32)
        seed = st.number_input("Random seed", min_value=0, value=0)
    prep_signature = repr((mode, alias, dimensions, max_features, neighbors, graph_type, graph_radius,
                           normalization, radius, seed, str(dataset.image)))
    st.markdown('<div class="lab-card"><span class="lab-kicker">04 · Prepare raw data</span><br><span class="lab-muted">Filtering, normalization, PCA, image embeddings, and graph construction happen here. Representation choices come after this step.</span></div>', unsafe_allow_html=True)
    prepare_button = st.button("Prepare data & graph", type="primary", width="stretch")
    if prepare_button:
        try:
            with st.spinner("Filtering sparse features, reducing views, and constructing the graph…"):
                graph_radius_value = float(graph_radius) if graph_type == "radius" and graph_radius else None
                if mode == "Explore Benchmark Datasets":
                    prepared, descriptions, graph = cached_preparation(alias, int(dimensions), int(max_features), int(neighbors),
                                                                        graph_type, graph_radius_value, normalization, int(radius), int(seed))
                else:
                    prepared, descriptions, graph = build_views(dataset, "all", int(dimensions), int(neighbors), int(seed), normalization,
                                                                int(radius), int(max_features), graph_type, graph_radius_value)
                st.session_state.prepared = {"signature": prep_signature, "views": prepared, "descriptions": descriptions,
                                             "graph": graph, "graph_nnz": int(graph.nnz), "graph_type": graph_type}
        except (ValueError, OSError, RuntimeError, KeyError) as exc:
            st.error(str(exc))
    prepared = st.session_state.get("prepared")
    if prepared and prepared.get("signature") == prep_signature:
        available_views = list(prepared["views"])
        st.markdown('<div class="lab-card"><span class="lab-kicker">05 · Choose representations</span><br><span class="lab-muted">The raw data is prepared. Select the exact views that LMGEC should combine.</span></div>', unsafe_allow_html=True)
        description_cols = st.columns(min(3, len(available_views)))
        for i, name in enumerate(available_views):
            view = prepared["views"][name]
            description_cols[i % len(description_cols)].markdown(
                f"<div class='lab-card'><strong>{name}</strong><br><span class='lab-muted'>{view.shape[0]:,} spots × {view.shape[1]} features</span><br><small>{prepared['descriptions'].get(name, 'Prepared representation')}</small></div>",
                unsafe_allow_html=True)
        selected_views = st.multiselect("Representations to combine", available_views, default=available_views,
                                        help="Choose molecular, image, and propagated representations.", key="selected_views")
        strategy = ",".join(selected_views) if selected_views else "X1"
        signature = repr((prep_signature, k, strategy, iterations, tolerance, temperature))
        run_button = st.button("Run Spatial Clustering", type="primary", width="stretch")
    else:
        selected_views, strategy, signature, run_button = [], "X1", repr((prep_signature, k)), False
        st.info("Prepare the raw data first. The representation selector will appear when preparation is complete.")
    if run_button:
        try:
            with st.spinner("Constructing views and finding spatial domains…"):
                selected_stack = {name: prepared["views"][name] for name in selected_views}
                selected_descriptions = {name: prepared["descriptions"].get(name, "Prepared representation") for name in selected_views}
                result = run(dataset, k=int(k), selection=strategy, dimensions=int(dimensions), neighbors=int(neighbors),
                             max_iter=int(iterations), tolerance=float(tolerance), temperature=temperature, seed=int(seed),
                             normalization=normalization, patch_radius=int(radius), max_features=int(max_features),
                             graph_type=graph_type, graph_radius=float(graph_radius) if graph_type == "radius" and graph_radius else None,
                             prepared_views=selected_stack, prepared_descriptions=selected_descriptions,
                             prepared_graph=prepared["graph"])
                mat = BytesIO(); write_mat(mat, result, dataset)
                csv = "spot_id,cluster\n" + "\n".join(f"{spot},{label}" for spot, label in zip(dataset.spot_ids, result.result.labels))
                st.session_state.analysis = {"signature": signature, "result": result, "dataset": dataset, "mat": mat.getvalue(), "csv": csv,
                                             "views": selected_stack, "descriptions": selected_descriptions, "graph_nnz": int(prepared["graph"].nnz)}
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
        st.markdown('<div class="lab-card"><span class="lab-kicker">View contribution</span><br><span class="lab-muted">α weights learned by LMGEC for the selected representations.</span></div>', unsafe_allow_html=True)
        alpha_cols = st.columns(min(4, max(1, len(report.get("weights", {})))))
        for i, (name, weight) in enumerate(report.get("weights", {}).items()):
            alpha_cols[i % len(alpha_cols)].metric(f"α · {name}", f"{float(weight):.4f}", f"{float(weight) * 100:.1f}%")
        tab1, tab2, tab3 = st.tabs(["Cluster Breakdown", "Cross-Reference Pipeline", "Download Results"])
        with tab1:
            labels, counts = np.unique(result.result.labels, return_counts=True)
            st.dataframe([{"Cluster": int(label) + 1, "Spots": int(count)} for label, count in zip(labels, counts)], hide_index=True)
            st.json({name: (None if value is None else round(float(value), 4)) for name, value in report["metrics"].items()})
        with tab2:
            st.write("Views combined in this run:", ", ".join(report.get("views", [])))
            if analysis.get("views"):
                st.dataframe([{"View": name, "Shape": f"{value.shape[0]:,} × {value.shape[1]:,}"}
                              for name, value in analysis["views"].items()], hide_index=True)
                st.caption(f"Graph: {report.get('config', {}).get('graph_type', 'knn')} · {analysis.get('graph_nnz', 0):,} normalized edges")
            if annotation.get("n_annotated"):
                st.info(f"Reference labels cover {annotation['n_annotated']:,}/{annotation['n_total']:,} spots.")
        with tab3:
            st.download_button("Download cluster labels (.csv)", analysis["csv"], "clusters.csv", "text/csv")
            st.download_button("Download embeddings (.mat)", analysis["mat"], "views_embeddings.mat", "application/octet-stream")
            st.download_button("Download metrics (.json)", json.dumps(report, indent=2), "metrics.json", "application/json")
    elif analysis:
        st.info("Settings changed. Run Spatial Clustering again to update the result.")
    if prepared and prepared.get("signature") == prep_signature:
        research_tools(dataset, prepared, dimensions, max_features, neighbors, graph_type, graph_radius,
                       normalization, radius, seed, iterations, tolerance, strategy)
