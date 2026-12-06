CLI and app walkthrough
=========================

Command line
--------------

After installing the project in editable mode::

   LMGEC --dataset sim --k 5 --views molecular
   LMGEC --dataset hln --views all
   LMGEC --dataset hln --image
   LMGEC --dataset all --output-dir outputs_local/results
   LMGEC --help

``python cli.py`` is equivalent. K must be at least 2 and smaller than the
number of spots. When omitted, K uses the project's benchmark default; specify
``--k`` when reproducing a paper's exact clustering protocol.
The concise terminal summary reports spot count, raw feature count, selected
view widths, and metrics rounded to four decimals; reference annotation details
are not printed.
Seeds fix initialization and sampled metrics. Temperature controls the fixed
initial view weights. Saved artifacts can be reused with
``--precomputed-views`` or ``--precomputed-embedding``. Embedding reuse performs
KMeans only, without optimizing LMGEC again. ``--no-save`` avoids file writes.
Histology features are opt-in with ``--image`` (or ``--image PATH``); without
that flag, the benchmark remains molecular-only.

Results are written to ``results/{dataset}/{timestamp}/`` and include JSON,
CSV spot assignments, MAT views/embedding, and simple spatial, t-SNE, and
cluster-distribution PNG figures. Use ``--no-save`` or ``--no-plots`` to omit
these artifacts. Errors exit with status 2.

Benchmark explorer
--------------------

Select a dataset, inspect its tissue image if present, choose K and a view
strategy, and run clustering. A replacement image requires a scale that maps
the benchmark coordinates into its pixels. The two plots show physical
positions and a t-SNE projection with consistent cluster colors. Changing a
setting hides stale results until another run. Download buttons retain results
across normal Streamlit reruns.

Custom uploads
----------------

Upload expression and coordinates as numeric CSV, NPY or MAT. Rows must be in
the same spot order, with at least three spots. CSV permits a header but no row
index or ID column. MAT keys default to ``gene_expression`` and
``spatial_coords``; specify another key when needed. Coordinates have exactly
two columns (x then y). Nonfinite values and dimension mismatches are rejected.
Optional images need a scale factor, 1 for coordinates already in image pixels.

Reading metrics
-----------------

Silhouette (higher is usually better), Davies--Bouldin (lower), and
Calinski--Harabasz (higher) measure separation in the full embedding, not in
t-SNE. Silhouette uses at most 2,000 seeded sampled spots. Spatial coherence is
the unweighted proportion of non-self graph edges joining identical labels.
Higher coherence alone does not demonstrate biological accuracy.

NMI and ARI are permutation-invariant comparisons with reference labels.
Macro F1 uses a Hungarian assignment maximizing the contingency count, then
averages over reference classes, assigning unmatched predicted clusters new
labels. It is not weighted F1 or a majority-vote mapping. External metrics use
only spots with a reference annotation; blank/NaN/unknown/-1 labels are excluded,
not treated as another class. Zero is a valid class. At least two annotated
spots and two reference classes are required. The report lists coverage,
reference meaning and source. Undefined metrics are represented by JSON null
values. Internal metrics continue to use all spots.
