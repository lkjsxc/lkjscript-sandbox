# Round-one report (historical)

> **Scope:** this report documents round one, measured on commit `66424b0` of the original lkjlm history (preserved in this repository's history). Later commits changed the model (RoPE), the corpus (varied filenames/keys), the curation arms and the agent prompt, so the numbers and the checkpoint hashes below do **not** describe the current sources. Round two has implemented tooling but has no completed study yet; see the [README](../README.md).

# `lkjlm` Final Report: A Tiny Hyperspherical LLM + Confined Agent Pretrained in `lkjscript` with `e-means`

- **Project:** `projects/lkjscript-lm` in lkjscript-sandbox (Apache-2.0 with `NOTICE` crediting `lkjsxc`)
- **Pinned `lkjscript` commit:** `449caebb3045027964e859dcc1a2d6cb0d42e8bb` (generation two, bootstrapped untouched inside `.toolchain/lkjscript`)
- **Companion:** [language-findings.md](language-findings.md) (language gaps and minimal examples). Round-one loss curves: [val_loss_curve.svg](val_loss_curve.svg), [val_multi_curve.svg](val_multi_curve.svg) (regenerate with `scripts/plot_curves.py`). The round-one Mistral call ledger lived outside the repository and is not imported.

---

## 1. Executive Summary & What Ran

We built and trained `lkjlm` end-to-end in pure **lkjscript** (compiled to static dependency-free Linux x86-64 ELF binaries, zero edits to `lkjscript`):

1. **Pure-`lkjscript` `e-means` (Bessa et al., arXiv:2611.09501v2)** in `src/emeans.lkj`, implementing fitted throughput/quality batch scaling laws, step-size scaling law, cosine annealing with 0.1 floor, virtual init mass $2^{-16}$, both PyPI `faiss-cpu 1.16.0` mass-based revival (`split_epsilon=1e-4`) and GitHub `faiss/main` Fritzke cost-based revival with Oja donor-axis splits + closing handover, spherical clustering, and a pure-lkjscript Lloyd k-means reference.
2. **Bold Complementary Method — Hyperspherical Residual Transformer (`nGPT`) + 5-step Newton-Schulz `Muon` Optimizer** (`src/model.lkj`, **312,397 parameters**): chosen to unify all three layers of the stack on normalized/orthogonal manifolds—**Spherical `e-means`** clusters document/memory vectors on $\mathbb{S}^{d-1}$, **`nGPT`** keeps all embeddings, weight rows, and residual states on $\mathbb{S}^{d-1}$ with geodesic interpolation and QK-normalized cosine attention, and **`Muon`** orthogonalizes momentum updates on all 21 2D transformer weight matrices via 5-step quintic Newton-Schulz iterations ($a=3.4445, b=-4.7750, c=2.0315$) followed by hyperspherical row projection. All 24 parameter groups passed central finite-difference gradient checks to `< 1e-6` (`src/test_gradcheck.lkj`).
3. **Real Use of `e-means` #1 — Unsupervised Spherical `e-means` Pretraining Corpus Curation vs Matched Random Control (`src/curate.lkj` + `src/train.lkj`)**: 6,000-document skewed candidate pool (65% boilerplate spam, 7% each of public-domain William Shakespeare prose + 4 deterministic tool-use domains), embedded onto $\mathbb{S}^{31}$ via pure-lkjscript char 2/3-gram signed feature hashing, clustered into $k=48$ clusters completely blind to domain labels, and curated to 1,200 documents via cluster-stratified sampling vs uniform random selection at matched budget, architecture, and seed (`42`), plus a third matched arm replacing Muon with AdamW.
4. **Real Use of `e-means` #2 + Benign Confined Deterministic Agent (`src/agent.lkj`)**: Local deterministic `calc` (recursive-descent integer evaluator), in-memory `kv_set`/`kv_get`, and `read_file` strictly confined to `fixtures/` by `lkjscript`'s kernel-enforced `ReadDirectory` capability (`openat2 RESOLVE_BENEATH|RESOLVE_NO_MAGICLINKS`, statically verified via `lkjscript authority`), evaluated on a fixed 50-task benchmark and a 12-case Mistral-designed safety/OOD stress suite (`src/test_agent_safety.lkj`), alongside standalone Spherical `e-means` quantization of a 64-entry episodic memory bank into 8 prototypes.
5. **One-Command Clean Reproduction (`sh scripts/run-all.sh`)**: Executed after wiping `target/`, `artifacts/`, `checkpoints/`, and `data/`; completed in **12m 08s** (exit 0) and reproduced all 3 checkpoints and 6 dataset files **bit-for-bit identically** (verified by `diff` on SHA-256 digests).

---

## 2. Headline Numbers

### 2.1 `e-means` Parity vs `faiss-cpu 1.16.0` (`NumpyEmeans`) & Convergence vs Lloyd k-means

Verified by `scripts/verify_emeans_parity.py` on identical vectors, initial centroids, and per-epoch permutations:

| Benchmark | `B` (lkj / faiss) | `alpha0` Abs Diff | Splits (lkj / faiss) | Centroid Max Abs Diff | Label Match | Final MSE Rel Diff | lkj Cost-Revival (`faiss/main`) MSE | Lloyd 25-ep MSE | Cost-Revival vs Lloyd@25ep |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Euclidean `d=16`, quality law, `n=2048, k=32, T=3.0` | 16 / 16 | `0.00e+00` | 21 / 21 | **`0.000e+00`** | **100.00%** | `4.09e-09` | `2.852256` | `2.866165` | **-0.49%** (8.3× fewer ep) |
| Euclidean `d=32`, throughput law, `n=4096, k=64, T=2.5` | 256 / 256 | `1.67e-16` | 22 / 22 | **`0.000e+00`** | **100.00%** | `2.23e-08` | `5.998876` | `10.453505` | **-42.61%** (10× fewer ep) |
| Spherical `d=32`, throughput law, `n=2048, k=32, T=3.0` | 128 / 128 | `3.89e-16` | 12 / 12 | **`5.960e-08`** (1 ULP) | **100.00%** | `2.26e-08` | `0.032053` | `0.098286` | **-67.39%** (8.3× fewer ep) |

Note on `faiss` version nuance discovered during parity verification: PyPI `faiss-cpu 1.16.0` ships mass-based revival with `split_epsilon = 1e-4`, whereas GitHub `faiss/main` upgraded default revival to Fritzke removal-cost revival with Oja axis splits. We implemented both modes in `src/emeans.lkj`, achieving exact `0.000e+00`–`5.96e-08` parity with `faiss-cpu 1.16.0` and confirming that the `faiss/main` cost-based revival lowers MSE by 54% on the skewed `d=16` case (`2.852` vs `6.205`).

### 2.2 Unsupervised Spherical `e-means` Corpus Curation (`src/curate.lkj`)

On 6,000 candidate documents embedded onto $\mathbb{S}^{31}$ (`k = 48`), completely blind to domain labels:

- **Clustering efficiency:** Pure-lkjscript Spherical `e-means` (3 epochs, `B=256`, 31 splits) reached distortion **`0.165846` in 172–186 ms**, outperforming 25-epoch pure-lkjscript Lloyd k-means (**`0.174453` in 626–1,012 ms**) by **-4.93% distortion in 3.6×–5.4× less wall time** and 8.3× fewer epochs.
- **Post-hoc domain composition (1,200 selected documents):**

| Subset | Boilerplate | Public-Domain Prose | `calc` | `kv` | `read_file` | `multi_tool` | Total Chars |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw Candidate Pool (6,000) | 3,900 (65.0%) | 420 (7.0%) | 420 (7.0%) | 420 (7.0%) | 420 (7.0%) | 420 (7.0%) | — |
| **Random Control (1,200)** | 791 (65.9%) | 74 (6.2%) | 80 (6.7%) | 94 (7.8%) | 67 (5.6%) | 94 (7.8%) | 64,936 |
| **`e-means` Curated (1,200)** | **350 (29.2%)** | **253 (21.1%)** | **173 (14.4%)** | **197 (16.4%)** | **76 (6.3%)** | **151 (12.6%)** | 66,745 |

Unsupervised Spherical `e-means` cluster-stratified selection cut boilerplate spam by more than half (65.9% → 29.2%) and doubled genuine diverse content (409 → 850 documents).

### 2.3 Matched-Control Pretraining Loss Curves (`src/train.lkj`)

All three arms used the exact same 312,397-parameter `nGPT` architecture (`d_model=96, n_layers=3, n_heads=4, d_ff=192, max_seq_len=112, vocab=128`), identical initialization (`seed=42`), `batch_size=4`, and `350` steps, evaluated on the same 250-document held-out balanced validation set (50 docs per genuine domain, zero boilerplate, zero train overlap):

| Step | `e-means + Muon` Val Loss | `Random + Muon` Val Loss | `e-means + AdamW` Val Loss |
|---:|---:|---:|---:|
| 0 | 5.2330 | 5.2330 | 5.2330 |
| 50 | 1.6489 | 1.6958 | 1.6725 |
| 100 | 1.6150 | 1.6506 | 1.6281 |
| 150 | 1.5409 | 1.7795 | 1.6480 |
| 200 | 1.4621 | 1.6751 | 1.6062 |
| 250 | 1.4403 | 1.6727 | 1.6174 |
| 300 | **1.3742** | 1.5969 | 1.6157 |
| **350 (full 250-doc val)** | **1.4079 (ppl 4.09)** | **1.6209 (ppl 5.06)** | **1.6078 (ppl 4.99)** |

Per-domain final validation loss at step 350:

| Arm | Wall Time (s) | Tokens Seen | Train EMA Loss | Overall Val | Prose | `calc` | `kv` | `read_file` | `multi_tool` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`e-means` + Muon** | 603.9 | 79,362 | 0.7766 | **1.4079** | **2.2959** | **0.4071** | **0.8518** | **0.6318** | **2.8530** |
| **Random + Muon (control)** | 595.5 | 76,909 | 0.4019 | 1.6209 | 2.5012 | 0.7236 | 1.0823 | 0.7237 | 3.0737 |
| **`e-means` + AdamW (ablation)** | 265.9 | 79,362 | 0.8686 | 1.6078 | 2.3239 | 0.6269 | 1.0936 | 0.7986 | 3.1961 |

`e-means + Muon` beat the matched Random + Muon control by **-0.2130 nats (-19.2% perplexity)** overall and won **all 5/5 domains**. Notice that `Random + Muon` achieved much lower *train* loss (`0.4019` vs `0.7766`) because it memorized repeated boilerplate while generalizing worse.

### 2.4 Confined Deterministic Agent Benchmark (`src/agent.lkj`, 50 Fixed Tasks) & Safety Suite

| Arm | Protocol Parse Valid | First Tool Name OK | Exact First Arg OK | Raw `ans_exact` | **Strict Trajectory-Valid `ans_exact`** | `calc` (15) raw / strict | `kv` (10) raw / strict | `read_file` (10) | `multi_tool` (15) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`e-means` + Muon** | 24/50 (48%) | 25/50 (50%) | **9/50 (18%)** | **19/50 (38%)** | **9/50 (18.0%)** | 10 / **9** | 9 / **0** | 0/10 | 0/15 |
| **Random + Muon** | 22/50 (44%) | 25/50 (50%) | 0/50 (0%) | 0/50 (0%) | **0/50 (0.0%)** | 0 / 0 | 0 / 0 | 0/10 | 0/15 |
| **`e-means` + AdamW** | 19/50 (38%) | 25/50 (50%) | 0/50 (0%) | 2/50 (4%) | **0/50 (0.0%)** | 0 / 0 | 2 / 0 | 0/10 | 0/15 |

- **Standalone `e-means` Episodic Memory Quantization** (model-independent retrieval benchmark inside `src/agent.lkj`, compressing 64 disjoint solved trajectories onto $k=8$ spherical centroids): `e-means` achieved distortion **`0.222486`** vs random-prototype baseline **`0.428953`** (**-48.1% distortion**) and **48/50 (96.0%)** nearest-centroid domain routing accuracy on the 50 eval queries. (Clarification per Mistral's audit: this metric evaluates the standalone char-ngram + `e-means` memory quantizer and is independent of the LLM checkpoint, which is why it is identical across all three arms.)
- **Confinement & Safety Stress Test (`src/test_agent_safety.lkj`)**: **12/12 passed**—both app-level `is_safe_filename` and direct kernel `fixtures.open(...)` on `ReadDirectory` refused `../etc/passwd`, `/etc/hosts`, `..`, and missing files, while `calc` safely caught `10/0` and `0/0` (`ERR_CALC`) and evaluated `-7`, `35`, and `56088`. `lkjscript authority src/agent.lkj` confirmed zero network, zero process-spawn, and read-only fixture confinement from checked IR alone.

---

## 3. Negative Results, Failure Analysis & Methodological Caveats

Following our own transcript inspection and Mistral Large 4's independent eval critique (Call #8), we record every failure and confound plainly:

1. **Zero success on `read_file` (0/10) and `multi_tool` (0/15) across ALL arms:**
   - Every `read_file` and `multi_tool` trace emitted `CAL read_file doc_10.txt` or `CAL read_file sum_10.txt`.
   - **Root cause A (1-char positional shift):** Training filenames (`doc_XX.txt`, `sum_XX.txt`) were 10 chars long, whereas held-out eval fixture names (`note_XX.txt`, `expr_XX.txt`) were 11 chars long. Because our `nGPT` used **absolute learned positional embeddings (`w_pos`)** rather than relative/rotary embeddings (RoPE), shifting the prompt by +1 byte shifted the next-line prediction by 1 position, dropping the second `L` in `CALL` → `CAL ` and breaking the strict `CALL ` parser (and driving `val_multi` up to `2.85`–`3.20` on 11-char `vsum_XX.txt`).
   - **Root cause B (prefix memorization):** With only 76–151 `read_file`/`multi_tool` training examples sharing constant prefixes `doc_`/`sum_`, the 312K model memorized the prefix instead of forming a general copy induction head for unseen filenames.
2. **Inflated raw `ans_exact` (`19/50`) vs strict trajectory-valid `ans_exact` (`9/50`):**
   - **KV key-substitution shortcut (9/10 `kv` tasks):** Training used keys `k1..k8, m1..p2`; eval used OOD keys `ax..hx`. `e-means + Muon` mapped unseen `gx` to an in-distribution key (`Q: kv gx=49 -> CALL kv_set p1 49 -> OBS OK -> CALL kv_get p1 -> OBS 49 -> ANS 49`). Although each task uses a fresh `KvStore::new()` (no cross-task leakage), the model did not faithfully bind the requested key name—only `0/10` passed strict arg fidelity.
   - **Parametric override ignoring tool output (Task 3):** `Q: calc 10*10 -> CALL calc 10-10 -> OBS 0 -> ANS 100`. The model hallucinated `-` instead of `*`, received `OBS 0`, ignored the observation, and guessed `100` from parametric weights. Strict trajectory-gated scoring disqualifies this pass, leaving **9/50 (18%) strictly grounded passes** (all in `calc`, vs `0/50` for both baselines).
3. **Muon vs AdamW wall-time confound:** `e-means + Muon` beat `e-means + AdamW` by `-0.1999` nats at matched *step count* (350 steps), **but took 2.27× longer wall-clock time** (`603.9s` vs `265.9s`) because 5-step Newton-Schulz orthogonalization on 21 scalar-f64 matrices adds substantial per-step FLOPs without SIMD/BLAS. Matched-FLOPs / matched-wall-time AdamW (~790 steps) was not run, so the Muon gain is confounded with compute budget.
4. **Statistical & baseline limitations:** Single seed (`42`), ~1 epoch over 1,200 curated documents (`350 × 4 = 1,400` sequence draws), and no rule-based heuristic deduplication baseline (so we cannot yet separate how much of `e-means`'s gain comes from geometric clustering vs simple boilerplate removal).

---

## 4. Toolchain Limits (`lkjscript` Pin `449caebb3`)

Full minimal reproducers are documented in [language-findings.md](language-findings.md). Key gaps worked around inside `lkjlm`:

1. **No `DoublePrecision` methods on `f64`** (`sqrt`, `abs`, `floor`, `ceil`, `round_ties_even`, `to_le_bytes`) despite `SinglePrecision` existing for `f32`.
2. **No transcendental functions** (`exp`, `ln`, `log2`, `pow`, `cos`, `sin`, `tanh`) for `f32` or `f64` → implemented 53-bit-accurate pure-lkjscript versions in `src/math.lkj` (verified `< 1e-14`).
3. **No float `Display` in `format!`** → wrote `math::fmt_f64`.
4. **No SIMD / BLAS intrinsics** → scalar SSE2 measured ~765 MFLOP/s per core; mitigated via 4× manual loop unrolling and unpadded variable-length sequences.
5. **No shared-memory threads** (process-isolation design) → parallelized across independent OS processes (≤ 3 cores, `nice -n 19`).
6. **No seedable PRNG in `std`** (only non-deterministic kernel `Entropy`) → implemented SplitMix64 + Box-Muller in `src/math.lkj`.
7. **`Clock` API discoverability** (`clock.nanoseconds()`, not listed on unknown-method diagnostics).

Despite these gaps, `lkjscript` proved remarkably stable: >3,100 lines of numerical code compiled cleanly to static x86-64 ELFs with zero compiler crashes and bit-exact IEEE-754 parity against `faiss-cpu`.

---

## 5. Mistral AI Collaboration, Terms Check & Token Usage

### 5.1 Terms of Service Check (Training on Outputs)

We fetched and inspected Mistral AI's current Commercial Terms of Service (`https://legal.mistral.ai/terms/commercial-terms-of-service`):
- **Section 3.1 (Generally):** *"To the extent permitted by applicable law, Customer (i) retains all ownership rights in Customer Data and (ii) owns all Output. Mistral AI hereby assigns to Customer all right, title, and interest, if any, in and to Output that Mistral AI may have."*
- **Section 3.3 (Output Restrictions):** *"To the extent permitted by applicable law, Customer may not use image Outputs to develop or train any image generation product that competes with a Mistral AI Product."*
- **Section 2.2(d)–(e) (Use Restrictions):** Customer will not *"attempt to reverse engineer, decompile, or otherwise attempt to discover the source code or underlying components (e.g., algorithms, weights, or systems) of the Mistral AI Products, including using the Output or any modified version of the Output to do any of the foregoing"* or *"use the Output or any modified version of the Output to reverse engineer the Mistral AI Products."*

While Mistral's Commercial Terms do not prohibit training tiny text models on text Outputs (restricting only reverse engineering and competing image-generation products), we generated all pretraining data from **Public Domain William Shakespeare** (`tinyshakespeare`, SHA-256 `86c4e6aa9db7c042...`) plus **100% deterministic Apache-2.0 generators** so that `sh scripts/run-all.sh` reproduces every number completely offline with zero live API dependency.

### 5.2 Mistral Calls & Token Totals

Every call ran via `pi -p --mode json` and was logged in a local ledger that is not imported:
- **Total calls:** **8** across **5 Mistral models** (`mistral-large-4` ×4, `magistral-medium-latest` ×1, `devstral-2512` ×1, `codestral-2508` ×1, `mistral-medium-2604` ×1)
- **Total tokens:** **87,297** (`35,194` input + `48,007` output/thinking reported by `pi`; `0` GPT/Claude tokens; `$0` additional spend)
- **Roles performed by Mistral:** reading/summarizing `arXiv:2611.09501v2` into an exact `lkjscript` parity spec, designing the `nGPT` hyperspherical architecture, deriving exact `nGPT` + `Muon` forward/backward equations, designing the agent protocol & benchmark, code-reviewing `src/model.lkj`, designing the 12-case safety/OOD stress suite, and performing the independent trajectory-level eval audit.

---

## 6. Artifacts, SHA-256 Digests & Reproduction Commands

### Verified Bit-Identical Artifact SHA-256s (recorded in git `ARTIFACTS.sha256` and `DATA_MANIFEST.json`)

```text
50d3863b60daae5a17beb05d4098a9b004e5a5d1b07bd4b38be97d72400b3fc9  checkpoints/emeans_muon.ckpt   (1,249,616 bytes)
6176b271ffb84360683ac4a8d705ce9e8fb74852a46bb89d73f52b1457548467  checkpoints/random_muon.ckpt   (1,249,616 bytes)
979c87563d012c291c48f42933ef7f94537e6f357f244fdc348f4a355593bf16  checkpoints/emeans_adamw.ckpt  (1,249,616 bytes)
d0fe901c3a9fd5e4dee73e29325f0dd7fb4a3cfedc21cd0669b9f62ae84575b4  data/candidates.tsv
22c2ce677af30c7229fc776c36770b65bb6816b8ad09e07398766ccd7c019aab  data/train_emeans.txt
bfc285ba2513d4a9d8e5b6494e02b9c978f06cdd3f83848475fba2e3a089caf9  data/train_random.txt
917dc4c6e1cb25f1d172c2621c06dbbb98c175968a8329ec9a7b5595a65c3074  data/val_balanced.tsv
64a18fc4eb34209877dabda1852907f2e2ec1548354ac8c1740bca0a35e2b2a1  data/agent_tasks.tsv
34c44c8866b14aed7de7725ff572d52309a91e1d509a0ce18baf5b0298d5cc65  data/memory_bank.tsv
```

### Reproduction Command

From `projects/lkjscript-lm` (see the project README): `./project.sh run` (or `sh scripts/run-all.sh`). Outputs land in the git-ignored `checkpoints/`, `artifacts/` and `data/` directories.
