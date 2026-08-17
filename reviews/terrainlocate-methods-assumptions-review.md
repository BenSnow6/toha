# Review: *TerrainLocate 1.0 — A Deterministic Retrieval-and-Verification Cascade for Global Geolocation of Photographed 3D-Printed Terrain Reliefs*

**Review scope:** methods and assumptions, with a source-code audit of the supplied
`TerrainLocate-1.0.0` release and the six supplied intermediate diagnostic images.
**Reviewed:** 17 August 2026.

---

## 1. Summary verdict

The paper delivers what its subtitle promises: an implementation-faithful description of the
release, not an aspirational design document. Every algorithmic claim I spot-checked against the
source code is accurate — including the two most consequential and least flattering ones (the
rank/probability inconsistency that destroys the output, and the overlay-only contour-closing
artefact). The architecture is defensible for a one-shot prototype, and the paper is unusually
honest about the gap between the literature-motivated design and what is implemented.

The main weaknesses are not in the reporting but in the method itself, and most of them trace to
**unstated or under-tested assumptions** rather than coding errors. Section 4 below gives a full
assumptions register. The highest-risk items are: the coastal-probability saturation heuristic
(which the run itself demonstrates failing), the reliance on a single rectification plane with no
parallax handling, the treatment of correlated DEM products as independent evidence, and the
hand-tuned probability transform presented alongside a contract that demands exactly three
ranked answers.

The paper is fit for its stated diagnostic purpose. It should not be read — and to its credit does
not ask to be read — as evidence that the system localises anything correctly.

---

## 2. Implementation-faithfulness audit

I verified the following claims directly against the release source. Line references are to
`TerrainLocate-1.0.0`.

| Paper claim | Code location | Status |
|---|---|---|
| Final clustering ranks by K(c) = max(V, R) (eq. 29) | `retrieval/cluster.py:51-52, 93, 128` | **Confirmed** — sort key is `max(verification_score, retrieval_score)` |
| Probability mass allocated from verification score alone, in existing order (eq. 48) | `pipeline.py:72-94` (`_relative_probabilities`) | **Confirmed** — softmax over `verification_score` of `candidates[:3]`, no reordering |
| Output contract raises on non-monotone probabilities | `output_contract.py:110` | **Confirmed** — `ValueError("probabilities must be non-increasing by rank")` |
| Vote/source retrieval boost (eq. 31: +0.045·log(1+min(v−1,39)) + 0.035(|S|−1)) | `retrieval/cluster.py:66-72` | **Confirmed** |
| Coastal weights 0.34/0.12/0.17/0.13/0.10/0.08/0.06 and inland weights 0.39/0.25/0.16/0.12/0.08 (eqs. 39–40) | `verify/candidates.py:212-228` | **Confirmed**, both sum to 1.00 |
| Sea-level grid {−10, 0, 10, 30} m and smoothing grid {0, 0.8, 1.8} px | `verify/candidates.py:201-202` | **Confirmed** |
| 143-D open-curve descriptor: 32-point resampling, RMS-normalised pairwise distances, reversal canonicalisation, 12×12 DCT block minus DC | `features/curves.py:35-46` | **Confirmed** (12² − 1 = 143) |
| 99-D terrain descriptor: channel multipliers 1.00/0.75/0.45/1.25, ten elevation quantiles, six slope quantiles ×0.5, three area fractions ×1.5 | `features/terrain.py:66-79` | **Confirmed** (80 + 10 + 6 + 3 = 99) |
| Coastal probability = clip((score−0.18)/0.52) · (0.45 + 0.55·curve_support), with curve_support clipped at total length / half-perimeter | `vision/frontend.py:441-450` | **Confirmed** — saturates exactly as §10.1 describes |
| Terrain-branch health test: max coastal probability < 0.38, &c. | `pipeline.py:169-171` | **Confirmed** |
| Overlay artefact: diagnostic writer closes every saved curve (`isClosed=True`) including frame-split open curves | `vision/types.py:184-191` | **Confirmed** — `cv2.polylines(..., True, ...)` for all shoreline hypothesis curves |
| Cascade counts (400 → 60 → 30 → 6 → 3) | `config.py:20`, `pipeline.py:187-220` | **Confirmed** |

Two qualifications:

1. **Run-specific numbers are unverifiable from the supplied materials.** The scores, hashes,
   candidate tables (Tables 5–8) and the recovered final estimates depend on the full diagnostics
   directory and the 4.9 GB cache, neither of which was supplied (only six diagnostic images
   were). I take these on trust; they are internally consistent with the equations, but a
   reproducing reader cannot check them without the cache.
2. **Eq. (21) has a typographic defect** in the normaliser: the code computes
   RMS = √(N⁻² Σ‖pₐ−p_b‖²) (i.e. `sqrt(mean(d²))`, `features/curves.py:38`), but the PDF renders
   the exponent so that it reads as √(N − 2 Σ…). Worth fixing; as printed the formula is wrong.

---

## 3. Methods review — what the paper gets right

These points deserve to survive any revision:

1. **Cascade over global registration.** Compact invariant retrieval followed by shortlist
   verification is the correct transfer from the mountain-photo geolocation literature, and the
   paper is careful to claim only architectural, not empirical, support.
2. **Structure-only comparison.** Refusing raw RGB error for an object of unknown plastic,
   lighting, and print finish is well judged; the seven structural terms are individually sensible
   and cheap.
3. **Preserved early uncertainty.** Multiple shoreline masks travelling independently into
   retrieval is a genuinely good design and rarer than it should be in prototype systems.
4. **Auditability.** Fixed seed, pinned depth checkpoint, hashed inputs, versioned indices,
   atomic validated downloads, and — crucially — a strict output validator that surfaced the
   ranking bug instead of shipping a self-contradictory answer. The paper is right that removing
   the validator would not be a repair.
5. **The separation of the three layers** (literature design / implemented release / observed
   run) in §1.2 and Table 1 prevents the most common failure of methods papers, which is
   claiming the design when describing the implementation.

---

## 4. Assumptions register

The paper states some of these; several are implicit and should be surfaced in §11. Ordered
roughly by risk to the headline task.

### A1. A single dominant planar slab, recoverable by one homography *(stated, §4.2)*
The rectification assumes the print's base plane is the scene's dominant quadrilateral and that a
plane-to-plane homography suffices. Relief parallax and self-occlusion are acknowledged but then
ignored downstream: every DEM comparison treats the rectified image as an orthographic top-down
view. For the supplied photo (camera elevation ≈ 41°), tall relief near the camera-facing edge is
displaced by a substantial fraction of its height in base-plane coordinates. This systematically
distorts exactly the high-relief regions carrying most of the discriminative structure. The paper
should quantify expected parallax displacement as a function of camera elevation and relief
height, even if only in a paragraph.

### A2. Border pixels are background *(implicit, §4.1)*
The Lab background model is built from image borders. A print that touches or exits the frame
(as this one nearly does at the left edge), or a background object adjoining the slab (the mug
and coaster here), violates this. The run survived, but the assumption is untested and unstated.

### A3. Monocular ordinal depth + quadratic trend removal recovers relief *(stated, §4.3)*
Three sub-assumptions are stacked here: (i) Depth Anything V2 is ordinally correct on a textureless
teal plastic object it has plausibly never seen the like of; (ii) the base/table surface is captured
by a quadratic polynomial; (iii) polarity is decidable from eq. (15). The fallback (distance
transform of land probability, confidence 0.06) is honest, but the paper never reports what the
run's height field actually looked like against the print — the polarity margin (0.173 vs 0.286)
was not large.

### A4. Extracted curve length is evidence of coastline *(implicit — and falsified by the run)*
`coastal_probability` multiplies a shore-score term that clips to 1.0 at score ≥ 0.70 by a curve
support term that saturates once total curve length exceeds half the image perimeter
(`frontend.py:447-450`). Any busy segmentation therefore yields coastal probability 1.0 regardless
of boundary confidence (0.20–0.23 here). This is the single clearest methods defect the run
exposes: an evidence proxy saturating on quantity while ignoring quality. The paper identifies it
(§10.1, §11.3) and recommendation 3 of §13 addresses it; I would promote it above the serializer
fix in severity ordering, because it biases *what is searched*, not just what is reported.

### A5. Low-frequency DCT of pairwise distances is discriminative enough *(stated, §5.2)*
Suppressing high frequencies buys robustness to DEM generalisation and print smoothing at a known
cost: generic smooth arcs match everywhere. The run illustrates this — 1,200 coastline clusters
with best scores ≈ 0.73 and finalists on three continents. The paper draws the right conclusion
(add ordered partial-curve verification), but the descriptor's selectivity is never measured. A
one-figure experiment — distribution of descriptor cosine similarity between random unrelated
GSHHG fragments — would tell the reader how much of the 0.73 is signal.

### A6. Similarity transform with isotropic scale *(implicit, eq. 22)*
The SVD fit allows rotation, reflection, and one scale factor. A print stretched anisotropically
(non-square pixel aspect from the rectification, or a deliberately exaggerated map projection)
is outside the model. Since the rectification itself estimated aspect 1.057 with almost no edge
support, an anisotropy term or tolerance analysis is warranted.

### A7. The discrete nuisance grid covers pose/scale/sea-level/smoothing *(stated, §8)*
Scale steps of ±16 % (coarse) and ±5 % (fine), 15° angle steps for terrain candidates, four
sea levels, three blurs. Nothing is said about sensitivity between grid points; a candidate whose
true scale sits at 1.08 loses score for reasons unrelated to geography. The stride-compensating
centre offsets partly address translation but not the scale gap. A one-candidate sensitivity sweep
would justify the grid spacing.

### A8. Local tangent-plane geometry on a spherical Earth *(implicit, eq. 34)*
The sampling transform is a single tangent-plane approximation with cos φ longitude scaling.
Finalist 3 sits at 54° S with a 68 km extent — fine — but the index admits crops up to 1200 km
wide, where the approximation and the "rectangle on a sphere" abstraction both degrade. The
validity envelope should be stated.

### A9. DEM products are independent verifiers *(stated as a caveat, §11.2 — should be stronger)*
The cross-source agreement bonus (eq. 31, eq. 46) and the three-stage verification rhetoric imply
independence. Terrarium is a mosaic that shares lineage with both ETOPO-class and Copernicus-class
sources over much of the Earth. The paper flags this ("a second fetch is not probabilistic
independence"), but the boost is still *in the scoring path*, and it is precisely the boosted
retrieval score that produced the serializer failure. The caveat should be promoted from
discussion to a design consequence: either remove cross-source terms from ranking or justify them
empirically.

### A10. The probability transform means something *(stated as uncalibrated, §9, §11.2)*
Eqs. (44)–(48) are hand-designed, and the paper says so plainly. Two additions would sharpen the
honesty: (i) the transform *also assumes its inputs are sorted* — the margin term M uses s₁ − s₂,
which in the failed run was negative (0.6249 − 0.6367), so the reported Pₐₙₛ = 0.420 itself
inherits the ordering bug; under the recommended repair the rank-1 candidate, u, and the margin
all change, so the recovered probabilities in §10.4 are not what a fixed system would output.
This is worth an explicit sentence. (ii) The confidence-label thresholds (§9) are a second,
independent hand-tuned layer stacked on the first; labelling both as uncalibrated in one place
would help.

### A11. Exactly three answers exist *(contract assumption, §1.2)*
The output contract requires three distinct labelled candidates even when 58 % of the mass is
"unknown". Forcing three named places with probabilities 0.13–0.15 each invites over-reading by
any downstream consumer. Since abstention is a design theme, the contract should permit fewer
than three answers (or an explicit "abstain" record) — otherwise the unknown mass is doing
rhetorical rather than operational work.

### A12. Scale and data-coverage envelope *(implicit throughout)*
Several hard bounds silently define the answerable problem: candidate extents 4–1200 km wide,
|φ| ≤ 89° for proposals, index coverage 85° S–85° N, GSHHG **level-1 only** (ocean coastlines —
no lakes, no rivers), ETOPO 30″ (~900 m) as the retrieval floor, ≥ 1.5 % land and ≥ 12 m relief
per crop. Consequences worth stating: a print of a lake shoreline or river valley has no coastline
branch at all; a print smaller than ~4 km or of a single mountain face is effectively out of scope;
15 km index crops at 32 × 32 sample ETOPO near or below its native resolution, so the smallest
scale bank carries little independent information. None of this is wrong, but the paper never
assembles the implied "supported query envelope" in one place, and it should.

### A13. The evaluation image is in-distribution for the depth model *(implicit)*
The only learned component was trained on natural images. Uniform teal PLA with visible layer
lines is far outside that distribution, and Figure 4's dominant layer-line response shows the
structural channels are partly measuring the printer, not the terrain. The layer-line field is
used to *suppress* this, but the assumption that suppression suffices is untested.

---

## 5. The case study (§10) — appropriate use, two additions requested

Treating the single run as diagnostic rather than as an accuracy claim is correct, and the
failure taxonomy (evidence failure vs software-contract failure, §11.3) is the strongest part of
the discussion. Two additions would improve it:

1. **Report the counterfactual output.** The deterministic repair (rank by V₂) is fully
   computable from the saved candidates: state what the fixed system would have emitted
   (order, u, margin, Pₐₙₛ, labels). Without it, "fixing rank consistency would produce a valid
   low-confidence answer" remains an assertion the reader can't inspect.
2. **State what the print actually is, if known.** The paper says no ground truth was supplied;
   if the authors can obtain it, even post hoc, a single sentence ("the print depicts X; the
   system's finalists were N thousand km away / included it at rank k") would transform the
   diagnostic value of the whole section. If it genuinely cannot be known, say why.

Minor: Figure 3's caption should carry the isClosed caveat from the §10.1 audit box, since the
figure is the artefact.

---

## 6. Evaluation requirements (§12) — sound, two gaps

The proposed protocol (geographically disjoint physical prints, Recall@K, normalised centre
distance, scale error, stratified reporting, risk–coverage with held-out fitting) is the right
one, and the synthetic-to-real ladder is well ordered. Two gaps:

1. **Negative controls.** The open-set claim needs queries with *no* valid answer: fictional
   terrain prints, procedurally generated heightmaps, non-terrain objects. Selective risk is not
   measurable without them, and the current unknown-mass heuristic has never been exercised on a
   query where "unknown" is the correct answer by construction.
2. **Branch ablations.** With two independent proposal mechanisms and seven verification terms,
   the evaluation should report coast-only, terrain-only, and per-term ablations; otherwise the
   weight vectors of eqs. (39)–(40) remain unexaminable folklore.

---

## 7. Prioritised recommendations

Reordering §13 by expected value per unit effort:

1. **Fix the rank/probability contract** (one scalar for ordering, mass, and validation) — small,
   removes a total-loss failure mode. Include the reordered §10.4 numbers in the revision.
2. **Replace curve-length saturation with quality-weighted curve support** — this is the defect
   that steered the search, not just the report.
3. **State the supported query envelope** (A12) in §1.2 — writing work only.
4. **Propagate a second rectification when edge support is near zero** — the run shows the
   selected plane was segmentation-supported only (edge support 0.000358).
5. **Add ordered partial-curve verification after DCT retrieval** — addresses A5 where it
   matters (shortlist), not where it's expensive (global).
6. Remove or empirically justify cross-source bonuses in ranking (A9).
7. The learned photo/render descriptor and rendered-mesh verification are the right long-term
   items but should follow, not precede, the evaluation set of §12 — without ground-truthed
   physical prints there is nothing to train or validate against.

---

## 8. Smaller editorial points

- Eq. (21): fix the N⁻² exponent (see §2 above).
- §3.1 says ten whole-terrain scales; Table 4 lists ten widths — consistent — but §5.1's eight
  coastline arc lengths plus the loop bank are described as "eight GSHHG banks" in Algorithm 1
  while Table 3 lists nine rows including loops; harmonise the counting.
- Table 2 lists ETOPO 2022 as "30 arc-second surface relief, 1.5 GB"; ref. [22] correctly notes
  the 15″ product with the 30″ derivative used — carry that clarification into Table 2.
- §9: label coordinates come from the transformed land centroid while public numeric coordinates
  are crop centres — good detail, but the two can disagree visibly for large crops (Piura's
  216 km box); consider reporting both in the output rather than one of each.
- "Generative verification" is rightly walked back in the §8.4 implementation note; consider
  renaming the stage in the README as well, since the paper explicitly corrects it.

---

## 9. Conclusion

As an implementation-faithful audit, the paper succeeds: I could not find a checked claim that
misrepresents the code, and the two central negative findings are exactly reproducible from the
release source. As a methods contribution, the system is a competent handcrafted cascade whose
real risks live in its implicit assumptions — saturating evidence proxies, single-plane geometry,
correlated "independent" verifiers, and a forced-three-answer contract — more than in its
equations. The revision effort should go to the assumptions register and the evaluation protocol
rather than to new components.
