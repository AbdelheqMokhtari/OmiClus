Method and limitations
========================

The implementation adapts the supplied LMGEC code from Fettal, Labiod and
Nadif, WSDM 2023, https://doi.org/10.1145/3539597.3570367.
It uses PyTorch linear algebra and sklearn initialization; it imports no
TensorFlow. It does not depend on the local reference directory.

Each view starts with a seeded low-rank SVD projection and KMeans. A stable
softmax of negative reconstruction distances yields fixed view weights.
The consensus initializes centroids. Each iteration computes the orthogonal
Procrustes solution for every view, forms the weighted embedding, assigns
nearest centroids and updates means. Empty clusters receive the most poorly
represented eligible spot from a nonsingleton cluster. The logged objective
is the weighted sum of Frobenius reconstruction norms after those updates.

Changes from the supplied TensorFlow code
-------------------------------------------

* Normalized stable weights are used in initialization and every iteration;
  the reference normalized only the initial consensus.
* Seeded randomized SVD/KMeans, CPU float64 and finite-input checks make runs
  repeatable and reject invalid input early.
* Empty clusters are repaired; latent dimension is capped by all view widths.
* Relative loss-change tolerance is active; the reference stopping test was
  commented out. Logs use updated centroids rather than the previous state.

This is a numerical adaptation, not a claim of bitwise TensorFlow parity or
new algorithmic novelty. Only the core individual update equations have a
direct NumPy-reference equivalence test. Initialization projection signs,
weights and convergence changes affect full-run results.

Evaluation context
--------------------

The dataset families and external metrics are motivated by the AAAI 2026
paper ``Learning to Cluster Rare Cell Types: Implicit Semantic Data
Augmentation for Spatial Multi-modal Omics Analysis``:
https://ojs.aaai.org/index.php/AAAI/article/view/37646.
This implementation does not reproduce CRCT. The full article was blocked
by the publisher when consulted; exact averaging conventions and benchmark
protocol parity could not be verified. Explicit local definitions take
precedence over any implied comparison. References were subsequently recovered
for the real datasets: manual binary HLN histology, SPIRAL marker/H&E-informed
mouse annotations, and published SpatialGlue RNA-clustering references for
SPOTS and Stereo. These targets differ in meaning and coverage; scores must
not be interpreted as a common biological ground-truth benchmark. No paper
leaderboard claim is made from local results.

K, features, graph parameters and image domain shift influence the output.
Clusters are exploratory groups, not validated biological annotations.
