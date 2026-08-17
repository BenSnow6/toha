# Prompt: independently verify the TerrainLocate review

Copy everything below the line into a fresh AI session, attaching the four inputs listed.

---

You are an independent verifier. You are given four inputs:

1. `TerrainLocate_methods_paper.pdf` — a methods paper describing TerrainLocate 1.0.
2. `TerrainLocate1.0.0.zip` — the software release the paper claims to describe.
3. `terrainlocate-methods-assumptions-review.md` — a review of that paper (the document under test).
4. `reviews/experiments/` — two Python scripts and two JSON result files the review's §5 is based on.

Your job is to check the **review**, not to re-review the paper. Treat every factual claim in the
review as a hypothesis to confirm or refute against the paper and the code. Do not take the
review's word for anything, including its line numbers.

Work through these four passes and report on each:

**Pass 1 — Code citations (review §2).** For every row of the review's audit table, open the
cited file and line range in the release and state whether the code says what the review claims.
Flag any citation that is wrong, imprecise, or cherry-picked (e.g. surrounding code that changes
the interpretation).

**Pass 2 — Paper representation.** Check that the review characterises the paper fairly: find the
paper passage behind each claim the review attributes to it (especially in §3, §6, and the
assumptions register §4) and flag anything the review misquotes, overstates, or takes out of
context. Also actively look for important paper claims or defects the review *missed* — its
omissions matter as much as its errors.

**Pass 3 — Experiments (review §5).** Read both scripts in `reviews/experiments/`. Verify that
(a) they genuinely call the release's own functions rather than re-implementations, (b) the
fragment extraction and crop acceptance match `index/coast.py` / `index/terrain.py` as claimed,
(c) the statistics in the JSON files support the numbers quoted in §5's tables, and (d) the
stated caveats (Natural Earth vs GSHHG, Terrarium vs ETOPO, sample sizes, perturbation model)
are complete — name any unstated confound that could plausibly reverse a §5 conclusion. If you
have execution and network access, re-run the scripts and compare outputs; note that they seed
RNG with 421337, and that the terrain script needs network access to
`s3.amazonaws.com/elevation-tiles-prod`.

**Pass 4 — Reasoning.** Judge whether the review's headline conclusions actually follow from its
evidence: the negative robustness–selectivity margin, the "retrieval scores are impostor-level"
claim, the ineffectiveness of the 0.38 health thresholds, and the claim that Table 8's terrain
invariant row is uninformative. Check the arithmetic it relies on (e.g. 0.99 × (0.60 + 0.40 ×
0.355) ≈ 0.735). Say explicitly where the review's inference is weaker than its confident tone.

Output a single report with: (1) a verdict per pass (confirmed / confirmed with corrections /
refuted), (2) an itemised list of every error or overstatement found in the review, each with
file/page/line evidence, (3) anything material the review missed, and (4) an overall judgement of
whether the review is safe to rely on for revising the paper. Where you cannot verify something
(missing data, no execution access), say so explicitly rather than guessing.
