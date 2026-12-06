Datasets and views
====================

Files and alignment
---------------------

Each benchmark contains ``modality_1_gene_expression/gene_expression.mat`` and
``modality_3_spatial_coords/spatial_coords.mat``. Matrices use spots as rows.
Coordinate columns are x, y. Spot IDs, when supplied, align coordinates with
expression rows; mismatches and duplicates are rejected. Label arrays never
enter feature construction. Missing images are supported.

The default CLI aliases ``hln`` and ``mouse`` map to the released
``hln_spatialglue`` and ``mouse_brain_spatialglue`` inputs: HLN supplies paired
RNA+ADT (3,484 spots), while mouse brain supplies paired RNA+ATAC (9,196
spots after applying ``nFeature_Spatial >= 200`` to the 9,215-row release).
HLN additionally uses the authors' separate A1 ``label_origi`` result bundle;
mouse has no biological ground-truth labels and uses RNA/ATAC consistency.
The previous exploratory files remain available as ``hln_views`` and
``mouse_brain_anterior``. ``spots`` maps to ``spots_spleen_rep1`` and
``stereo`` maps to ``stereo_cite_seq`` and supplies real mouse-thymus
replicate 1 RNA and ADT. Its previous incorrectly named simulation export is
preserved under ``outputs_local/dataset_backups/``. ``sim`` maps to ``spatialglue_sim`` and supplies RNA, ADT, ATAC
and reference labels. Its ground-truth map is never treated as histology.

Reference annotations
---------------------

The loader inspects the expression and coordinate MAT files, additional MAT
files at the dataset root and in those modality folders, and nested MATLAB
structs. Recognized fields include ``true_labels``, ``ground_truth``,
``reference_labels``, ``label_origi``, ``labels``, ``annotation`` and
``cell_type``. Predicted columns such as ``cluster_labels`` and ``mclust`` are
excluded. Conflicting references cause an error rather than silent selection.
Separate references align by unique spot IDs; rows without an annotation remain
unlabeled. References without IDs must match the complete expression row order.

Recovered sources and coverage:

* HLN: cell2location manual germinal-center versus other tissue, 4,035/4,035
  spots, 2 classes. Blank entries mean ``other`` in the authors' source notebook;
  this source-specific conversion is recorded, not applied to arbitrary labels.
* Mouse anterior: SPIRAL marker/H&E-informed annotations, 2,691/2,695 spots,
  12 classes. Barcode formatting and coordinate conventions were verified.
* SPOTS: SpatialGlue ``label_origi``, 2,568/2,653 spots, 5 classes.
* Stereo-CITE-seq: SpatialGlue thymus replicate 1 ``label_origi``, 4,468/4,697
  spots, 8 classes.
* Simulation: existing synthetic ``true_labels``, 1,296/1,296 spots, 5 classes.

SPOTS and Stereo references equal the released ``RNA_label_origi`` clustering
labels. They are published reference partitions, not independent manual cell
type annotations. The UI and exported report state this distinction.

Run ``python scripts/prepare_reference_annotations.py --download`` after
installing ``requirements-data.txt`` to reproduce recovery. Each source is
checksum-verified. Sidecar ``reference_labels.mat`` files include aligned
labels, IDs, coordinates and provenance. Source JSON files and the local audit
record URLs, transformations and missing-label counts. Input and output
artifacts remain local and untracked.

Preprocessing
---------------

Auto mode treats nonnegative matrices as counts: row sums normalize to 10,000,
then log1p is applied. Negative-valued input skips this step. Choose ``none``
for already transformed input. Up to 2,000 nonconstant features are selected
by variance, scaled, then reduced using PCA for dense arrays or uncentered
truncated SVD for sparse arrays. Scores are centered and normalized to unit
root-mean-square row norm. Sparse counts are never fully densified.
ADT uses centered log-ratio normalization before reduction. Released normalized
ATAC peak matrices are not count-renormalized before reduction.

``X1`` is the molecular RNA view; ``X_adt`` and ``X_atac`` are separate extra
omics views. ``X2`` uses RGB spot patches and an ImageNet-pretrained ResNet18
without its classifier, followed by PCA. Patch radius is measured in selected
image pixels, default 32. Patches at edges are padded by Pillow. Every center
must be in the image. Hires images take priority over lowres and use the
corresponding supplied coordinate scale factor.

Spatial cross-reference
-------------------------

A symmetric union of k-nearest-neighbor edges gets self-loops. With adjacency
A and degrees D, propagation uses ``D^(-1/2) A D^(-1/2)``. ``H1``, ``H2`` and
``H_adt``/``H_atac`` are this operator times the associated raw views.

Strategies: ``molecular`` selects molecular X and H views; ``raw`` selects
all available X views; ``propagated`` selects all available H views; ``all``
selects both. Explicit comma-separated view names are strict about availability.

Persistence
-------------

MAT artifacts contain selected views, learned embedding, predicted clusters,
coordinates, spot IDs and JSON provenance. Their fingerprint checks dataset
name, expression, extra omics, IDs and coordinates. Image bytes are not hashed;
saved visual features retain their original meaning if an image is replaced.
Use fresh views to incorporate a different image. Saved-view configurations
are preserved as ``source_config`` when a run uses different current controls.
