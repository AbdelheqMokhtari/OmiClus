"""Streamlit explorer; run with `streamlit run app.py`."""
from io import BytesIO
import hashlib
import json
import numpy as np
import streamlit as st
from src.data import Dataset, DATASETS, load_dataset, load_matrix
from src.pipeline import run, write_mat
from src.plotting import spatial_plot, embedding_plot
from src.labels import reference_summary

st.set_page_config(page_title="Spatial LMGEC", page_icon="🔬", layout="wide")
st.title("Spatial multi-omics explorer")
st.write("Find groups of spots with similar molecular activity, then see where they sit in a tissue.")

mode = st.radio("Choose your data", ["Benchmark datasets", "Upload your own"], horizontal=True)
dataset = None
identity = [mode]
if mode == "Benchmark datasets":
    alias = st.selectbox("Dataset", list(DATASETS), format_func=lambda key: DATASETS[key])
    identity.append(alias)
    try:
        dataset = load_dataset(alias)
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Dataset unavailable: {exc}. Use Upload your own if benchmark files are not installed.")
    replacement = st.file_uploader("Optional replacement tissue image", type=["png", "jpg", "jpeg", "tif", "tiff"])
    if dataset is not None and replacement is not None:
        dataset.image = replacement
        dataset.image_scale = st.number_input("Coordinate-to-image scale", min_value=0.000001, value=dataset.image_scale, format="%.6f")
        identity.extend([replacement.file_id, dataset.image_scale])
else:
    st.info("Use the same spot order in both files. Expression: rows = spots, columns = genes. Coordinates: two columns, x then y. CSV may have a header, but no row IDs.")
    left, right = st.columns(2)
    expression = left.file_uploader("Gene expression", type=["mat", "csv", "npy"])
    coords = right.file_uploader("Spatial coordinates", type=["mat", "csv", "npy"])
    tissue = st.file_uploader("Optional tissue image", type=["png", "jpg", "jpeg", "tif", "tiff"])
    scale = st.number_input("Coordinate-to-image scale", min_value=0.000001, value=1.0, format="%.6f", help="Use 1 when your x and y values are already image pixels.")
    with st.expander("MAT variable names"):
        expression_key = st.text_input("Expression key (blank = auto)", "")
        coords_key = st.text_input("Coordinates key (blank = auto)", "")
    identity.extend([getattr(expression, "file_id", None), getattr(coords, "file_id", None), getattr(tissue, "file_id", None), scale, expression_key, coords_key])
    if expression is not None and coords is not None:
        try:
            dataset = Dataset("custom", load_matrix(expression, key=expression_key or None),
                              load_matrix(coords, "coords", coords_key or None), image=tissue, image_scale=scale).validate()
        except (ValueError, OSError, KeyError) as exc:
            st.error(str(exc))

if dataset is not None:
    a, b, c = st.columns(3)
    a.metric("Spots", len(dataset.coords))
    b.metric("Genes", dataset.expression.shape[1])
    c.metric("Extra omics", len(dataset.extras))
    annotation = reference_summary(dataset)
    identity.extend([dataset.expression.shape, hashlib.sha256(json.dumps(
        {"labels": None if dataset.labels is None else dataset.labels.tolist(),
         "source": dataset.reference_info}, sort_keys=True).encode()).hexdigest()])
    if annotation["n_annotated"]:
        st.caption(f"Reference coverage: {annotation['n_annotated']:,}/{annotation['n_total']:,} spots; "
                   f"{annotation['n_reference_classes']} reference classes.")
        st.info(annotation.get("description", "Reference annotations supplied with the dataset."))
    if dataset.image is not None:
        st.image(dataset.image, caption="Tissue image", width=450)
    else:
        st.info("No tissue image is available. You can still cluster molecular views and display the spatial domains.")

with st.sidebar:
    st.header("Clustering settings")
    k = st.number_input("Number of clusters (K)", min_value=2, value=5, step=1)
    selection = st.selectbox("View strategy", ["molecular", "raw", "propagated", "all", "Choose view names"])
    st.caption("Molecular uses RNA and extra omics plus their spatially propagated views. Raw uses molecular and available image views. Propagated uses their spatial summaries. All combines both.")
    if selection == "Choose view names":
        selection = st.text_input("Comma-separated views", "X1,H1")
    normalization = st.selectbox("Expression normalization", ["auto", "counts", "none"], help="Auto normalizes nonnegative input as counts. Select none for already transformed expression.")
    source = st.selectbox("Input features", ["Compute fresh views", "Saved views (.mat)", "Saved embedding (.mat)"])
    artifact = st.file_uploader("Saved application artifact", type=["mat"]) if source != "Compute fresh views" else None
    if source == "Saved embedding (.mat)":
        st.caption("Reclusters the saved embedding with KMeans; no new LMGEC optimization.")
    with st.expander("Advanced settings"):
        dimensions = st.number_input("View dimensions", min_value=1, max_value=256, value=32)
        neighbors = st.number_input("Spatial neighbors", min_value=1, max_value=100, value=6)
        iterations = st.number_input("Maximum iterations", min_value=1, max_value=500, value=30)
        temperature = st.number_input("View-weight temperature", min_value=0.001, value=10.0)
        radius = st.number_input("Image patch radius (pixels)", min_value=1, max_value=256, value=32)
        seed = st.number_input("Random seed", min_value=0, value=0)

identity.extend([k, selection, normalization, source, getattr(artifact, "file_id", None), dimensions, neighbors, iterations, temperature, radius, seed])
signature = repr(identity)
ready = dataset is not None and (source == "Compute fresh views" or artifact is not None)
if st.button("Run clustering", type="primary", disabled=not ready):
    st.session_state.pop("analysis", None)
    try:
        with st.spinner("Constructing views and finding spatial domains…"):
            result = run(dataset, k=int(k), selection=selection, dimensions=int(dimensions), neighbors=int(neighbors),
                         max_iter=int(iterations), temperature=temperature, seed=int(seed), normalization=normalization,
                         patch_radius=int(radius), precomputed_views=artifact if source == "Saved views (.mat)" else None,
                         precomputed_embedding=artifact if source == "Saved embedding (.mat)" else None)
            figures = [spatial_plot(dataset, result.result.labels), embedding_plot(result.result.embedding, result.result.labels, int(seed))]
            import matplotlib.pyplot as plt
            images = []
            for fig in figures:
                buffer = BytesIO()
                fig.savefig(buffer, format="png", dpi=130)
                images.append(buffer.getvalue())
                plt.close(fig)
            mat = BytesIO()
            write_mat(mat, result, dataset)
            csv = "spot_id,cluster\n" + "\n".join(f"{spot},{label}" for spot, label in zip(dataset.spot_ids, result.result.labels))
            st.session_state.analysis = {"signature": signature, "report": result.report, "images": images,
                                         "mat": mat.getvalue(), "csv": csv}
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        st.error(str(exc))

analysis = st.session_state.get("analysis")
if analysis and analysis["signature"] == signature:
    report = analysis["report"]
    st.success("Clustering complete")
    left, right = st.columns(2)
    left.image(analysis["images"][0], caption="Colors identify clusters; they are not validated cell-type labels.")
    right.image(analysis["images"][1], caption="t-SNE is a display projection. Metrics use the full embedding.")
    st.subheader("Evaluation")
    st.dataframe([{"Metric": name, "Value": value} for name, value in report["metrics"].items()], hide_index=True)
    if not report["reference_labels_available"]:
        st.caption("NMI, ARI and F1 need at least two annotated spots representing two reference classes.")
    else:
        reference = report["reference_annotation"]
        st.caption(f"NMI, ARI and F1 use {reference['n_annotated']:,}/{reference['n_total']:,} annotated spots. "
                   "Internal and spatial metrics use all spots.")
        with st.expander("Reference annotation source and meaning"):
            st.json(reference)
    with st.expander("What does this embedding represent?", expanded=True):
        st.write(report["embedding_nature"])
        st.json(report["view_descriptions"])
        st.write("View weights", report["weights"])
    with st.expander("Optimization log"):
        st.dataframe(report["logs"])
    st.download_button("Download views and embedding", analysis["mat"], "views_embeddings.mat", "application/octet-stream")
    st.download_button("Download metrics", json.dumps(report, indent=2), "metrics.json", "application/json")
    st.download_button("Download spot clusters", analysis["csv"], "clusters.csv", "text/csv")
elif analysis:
    st.info("Settings changed. Run clustering again to see results for these settings.")
