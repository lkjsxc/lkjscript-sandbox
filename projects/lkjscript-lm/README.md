# lkjscript-lm

An experiment in pretraining a tiny language model and a confined, deterministic tool-using agent from random initialization, written entirely in **lkjscript** (generation two, pinned commit `449caebb3045027964e859dcc1a2d6cb0d42e8bb`). It is centered on **e-means** (Bessa et al., [arXiv:2611.09501v2](https://arxiv.org/abs/2611.09501v2)) and a complementary hyperspherical/orthogonal architecture (**nGPT + Muon**).

The math library, ASCII-128 tokenizer, character n-gram hypersphere embedder, e-means and Lloyd k-means, the 301,645-parameter RoPE Hyperspherical Residual Transformer (`scale=small`; round one used 312,397 parameters with learned positional embeddings), the `Muon`/`AdamW` optimizers, the training loop and the kernel-confined agent are lkjscript compiled to static, dependency-free Linux x86-64 ELFs. Python and shell only orchestrate, generate deterministic data and fixtures, plot, and run the `faiss-cpu 1.16.0` reference parity check. The lkjscript compiler itself is not modified or vendored; it is fetched at the pinned commit.

This project was imported from the standalone `lkjlm` experiment with its history (git subtree). It is an experiment, not the language's stability contract.

## Status

| Part | State |
| --- | --- |
| **Round one** (e-means parity with faiss, curation vs random control, nGPT + Muon, confined agent, bit-identical reproduction) | **Done and measured** on round-one commit `66424b0`. See [docs/round-one-report.md](docs/round-one-report.md). |
| **Methods survey & task guides** ([docs/survey.md](docs/survey.md), [docs/guides/](docs/guides/round-two-study.md)) | **Done.** 17 verified 2024–2026 methods ranked by information gain / CPU cost, plus durable guides used for Mistral-via-`pi` code and review tasks. |
| **Round two, code & pipeline** (RoPE positions, varied filenames/keys, rule-filter curation control, optional LR CLI args, wall-time-matched 4-arm `scripts/run-all.sh`, multi-seed/FLOPs/wall-time tooling, e-means episodic memory, strict trajectory gate) | **Done and verified** on current sources (Mistral code changes reviewed by a second Mistral model). |
| **Round two, 5-seed study** (seeds `42..46`, 4 arms, AdamW LR sweep, wall-time-matched tuned AdamW vs Muon, rule-filter control, means and spreads) | **Done and measured** on current sources (`small` scale, 100 Muon / 200 AdamW steps; see below). |
| `scripts/run-all.sh` & `ARTIFACTS.sha256` | **Re-verified bit-identically** on current sources: clean rerun of `scripts/run-all.sh` (seed 42, 4 arms, ~300 s at `nice -n 19`) matched all 11 checkpoint and dataset SHA-256 digests in [ARTIFACTS.sha256](ARTIFACTS.sha256). |
| Planned next (Round three) | Longer/larger-scale training and constrained decoding / argument-copying improvements (from [docs/survey.md](docs/survey.md)) to raise confined-agent `strict_pass` above 0/50 on the varied-length RoPE corpus, plus `mem_mode=emeans` agent ablations and Cautious AdamW / ResFormer / SoftDedup controls. |

## Headline results (round two, current sources)

Measured on the current round-two sources (`scale=small`, 301,645 params, RoPE, `batch=4`, `mem_mode=0`, `OMP_NUM_THREADS=1`, `nice -n 19`, 4 concurrent processes) across **5 paired seeds (`42, 43, 44, 45, 46`)** per arm (means ± sample std `ddof=1`, `[min, max]`):

- **e-means parity (`faiss-cpu 1.16.0`):** `centroid max_diff = 0` (Euclidean) and `5.96e-08` (spherical), 100.00% label match, `<1e-5` relative MSE; lower distortion than 25-epoch Lloyd k-means (`-0.49%` to `-67.39%`).
- **Curation (6,000 candidates, k=48, 1,200 selected):** `random` kept 758/1200 boilerplate (63.2%); label-blind Spherical `e-means` (3 epochs, 157 ms) cut boilerplate to 397/1200 (33.1%); the known-prefix `rule` boilerplate-filter control (0 ms) cut boilerplate to 0/1200 (0.0%).
- **AdamW LR sweep & wall-time calibration (seed 42, `train_emeans.txt`, 100 steps):** sweeping `peak_lr_adam ∈ {0.006, 0.012, 0.020, 0.032, 0.050}` yielded validation losses `1.4648, 1.3652, 1.3210, 1.3412, 1.3767` (`0.020` improved `-0.0442` nats over round one's untuned `0.012`). Because Muon's 5-step Newton-Schulz orthogonalization runs ~2x slower per step on scalar CPU than AdamW, the wall-time-matched budget allocates **200 steps** to `emeans_adamw` vs **100 steps** to the three Muon arms (`lr_muon = 0.045`).
- **5-seed pretraining (`n = 5`, seeds `42..46`):**

| Arm | Steps | `val_loss` (mean ± std `[min, max]`) | `ppl` | `val_prose` | `val_multi` | `mflops` | Wall time (s) |
| --- | ---: | --- | --- | --- | --- | ---: | --- |
| `emeans_adamw` (`lr=0.020`) | 200 | **1.1869 ± 0.0369** `[1.1366, 1.2246]` | 3.28 ± 0.12 | 2.3063 ± 0.0355 | 0.9539 ± 0.0443 | 79,779 ± 315 | 167.6 ± 12.5 |
| `rule_muon` (`lr=0.045`) | 100 | **1.1986 ± 0.0159** `[1.1738, 1.2181]` | 3.32 ± 0.05 | 2.4164 ± 0.0311 | 0.9095 ± 0.0162 | 102,129 ± 422 | 183.6 ± 16.0 |
| `emeans_muon` (`lr=0.045`) | 100 | **1.2744 ± 0.0105** `[1.2652, 1.2924]` | 3.58 ± 0.04 | 2.3980 ± 0.0297 | 1.0467 ± 0.0143 | 98,484 ± 727 | 178.8 ± 15.7 |
| `random_muon` (`lr=0.045`) | 100 | **1.3821 ± 0.0332** `[1.3296, 1.4123]` | 3.98 ± 0.13 | 2.6845 ± 0.0589 | 1.0867 ± 0.0228 | 97,825 ± 260 | 178.1 ± 14.3 |

- **Paired findings (removing round-one confounds):**
  - **Optimizer confound reversed:** tuned, wall-time-matched `emeans_adamw` beats `emeans_muon` on **5/5 seeds** (`Δval_loss = -0.0875 ± 0.0435`, paired `t = -4.49`) while using **fewer** MFLOPs (79.8k vs 98.5k) and **less** wall time (167.6 s vs 178.8 s).
  - **Curation controls:** unsupervised `emeans_muon` beats `random_muon` on **5/5 seeds** (`Δval_loss = -0.1077 ± 0.0327`, `t = -7.37`), but trails the prefix-aware `rule_muon` boilerplate filter on **0/5 seeds** (`Δval_loss = +0.0757 ± 0.0131`, `t = 12.96`). Overall `emeans_adamw` and `rule_muon` are within noise (`Δval_loss = -0.0118 ± 0.0344`, `t = -0.76`, 2/5 wins).
- **Confined agent (50 tasks, `mem_mode=off`, 5 seeds):** all four arms learn tool routing (`tool_ok`: `49.4–50.0/50`) and structured syntax (`parse_valid`: `31.8 ± 10.5` for `random_muon`, `33.2 ± 11.5` for `emeans_muon`, `33.2 ± 14.8` for `emeans_adamw`, `43.4 ± 9.4` for `rule_muon`), and e-means episodic memory routes 48/50 (`mem_emeans_mse = 0.2735` vs `mem_rand_mse = 0.4681`), **but `strict_pass = 0/50` (`arg_ok = 0/50`, `raw_ans = 0.0–0.4/50`)** at 100/200 steps on the harder varied-length corpus. Confinement stays 12/12 (`lkjscript authority src/agent.lkj` confirms no network, no process spawning, read-only fixture access).
- **Plots (5-seed means ± 1σ bands):** [r2_val_loss_curve.svg](docs/r2_val_loss_curve.svg) (vs step), [r2_val_loss_mflops.svg](docs/r2_val_loss_mflops.svg) (vs MFLOPs), [r2_val_loss_walltime.svg](docs/r2_val_loss_walltime.svg) (vs wall-clock CPU-s), [r2_val_multi_curve.svg](docs/r2_val_multi_curve.svg) (multi-tool val loss).

## Historical baseline (round one only)

Measured at round-one commit `66424b0` (single seed, 350 steps, 312,397 params with learned positional embeddings, fixed-length filenames/keys, untuned step-matched AdamW); kept for comparison only:

- **e-means parity:** pure-lkjscript e-means matched `faiss-cpu 1.16.0` `NumpyEmeans` with centroid max abs difference `0` (Euclidean) and `5.96e-08` (spherical), 100% label match, and reached lower distortion than 25-epoch Lloyd k-means in about 8-10x fewer epochs.
- **Curation (6,000 candidates, k=48, label-blind):** cut boilerplate from 65.9% (random) to 29.2% of a 1,200-document training set.
- **Pretraining (single seed, 350 steps):** `e-means + Muon` 1.408 validation loss vs `random + Muon` 1.621 and `e-means + AdamW` 1.608 (single seed, untuned step-matched AdamW; round two inverted the optimizer result once de-confounded).
- **Agent (50 fixed tasks):** strict trajectory-valid exact answers 9/50 for `e-means + Muon`, 0/50 for the other arms; `read_file` and `multi_tool` failed everywhere.
- **Confinement:** 12/12 safety tests passed.

## Layout

- `src/math.lkj` - f64 math, float formatting, binary codecs, SplitMix64 PRNG.
- `src/emeans.lkj`, `src/emeans_parity.lkj` - e-means (scaling laws, cosine annealing, EMA, mass-based and Fritzke cost-based revival, spherical mode) and Lloyd k-means; parity driver.
- `src/tokenizer.lkj` - ASCII-128 tokenizer and signed char 2/3-gram hypersphere embedder.
- `src/model.lkj` - nGPT forward/backward (RoPE), `Muon` + `AdamW`, checkpoint serialization.
- `src/curate.lkj` - spherical e-means curation vs random and rule-based boilerplate-filter controls.
- `src/train.lkj` - training loop with validation, FLOPs accounting, model scales, optional LR overrides, optional e-means episodic memory.
- `src/agent.lkj` - deterministic agent (`calc`, `kv_set`/`kv_get`, `read_file` confined to `fixtures/` by a kernel-enforced `ReadDirectory`) with e-means episodic memory.
- `src/test_*.lkj` - math accuracy, finite-difference gradient check of every parameter group, confinement/safety tests.
- `fixtures/` - harmless synthetic text files for the confined `read_file` tool.
- `scripts/` - `lib.sh` (pins, bootstrap, build), `setup.sh`, `build.sh`, `check.sh`, `test.sh`, `run-all.sh`; Python helpers for corpus generation, parity check, plotting, multi-seed summaries, and the optional `pi`/Mistral harness (`mistral_agent.py`, `mistral_call.py`; local usage log in `.cache/`, never committed).
- `docs/` - [round-one report](docs/round-one-report.md), [methods survey](docs/survey.md), [language findings](docs/language-findings.md), [task guides](docs/guides/round-two-study.md), round-one and round-two loss-curve SVGs.
- `ARTIFACTS.sha256`, `DATA_MANIFEST.json`, `LICENSE`, `NOTICE` - bit-identical reproduction digests, data provenance, and licensing.

## Run

On Linux x86-64 with `git`, `curl`, `sha256sum`, and `python3` with `numpy`, from the repository root:

```sh
./sandbox lkjscript-lm setup   # clone+bootstrap pinned lkjscript, fetch checksum-verified faiss wheel
./sandbox lkjscript-lm check   # syntax, JSON, lkjscript check of every source, authority report
./sandbox lkjscript-lm test    # unit tests, gradient check, confinement tests, faiss parity
./sandbox lkjscript-lm build   # static ELFs into target/
./sandbox lkjscript-lm run     # full 4-arm seed-42 reproduction (~5 min, 4 training processes, nice -n 19)
LKJLM_SEEDS="42 43 44 45 46" ./sandbox lkjscript-lm run   # full 5-seed round-two study
LKJLM_STEPS=20 ./sandbox lkjscript-lm run                 # quick smoke of the whole pipeline
```

Heavy runs should stay at `nice -n 19` and at most 4 threads/processes. Everything generated (`.toolchain/`, `.venv/`, `.cache/`, `target/`, `data/`, `checkpoints/`, `artifacts/`) is git-ignored and project-local. The pinned lkjscript checkout is verified to be exactly commit `449caebb3045...`; set `LKJLM_LKJSCRIPT_REPO` only to point at a mirror of the same repository.

## Data provenance and safety

Training data is public-domain Shakespeare (`tinyshakespeare`, SHA-256 in `DATA_MANIFEST.json`) plus deterministic generators in `scripts/prepare_corpus.py`; no private or personal data is used. Fixtures are synthetic. The agent has no network, process, or write authority. No model-generated text is used as training data; Mistral models only helped write and review code (terms check in the round-one report).

## Verification on current sources

On the current sources, `./sandbox lkjscript-lm setup`, `./sandbox lkjscript-lm check`, `./sandbox lkjscript-lm test`, and `./sandbox lkjscript-lm run` verify:
- shell/Python syntax, `DATA_MANIFEST.json`, `lkjscript check` on all 7 crate roots (covering every `src/*.lkj` module), and the `src/agent.lkj` authority report;
- static ELF builds for all 5 binaries (`agent`, `curate`, `emeans_parity`, `test_agent_safety`, `train`);
- pure-lkjscript `test_math` and `test_gradcheck` native tests, 12/12 `test_agent_safety` confinement/edge-case tests, and `verify_emeans_parity.py` (`<1e-5` relative MSE and `100.00%` label parity vs `faiss-cpu 1.16.0`);
- full 4-arm seed-42 reproduction (`scripts/run-all.sh`, 300 s wall time) matching all 11 checkpoint and dataset SHA-256 hashes in [ARTIFACTS.sha256](ARTIFACTS.sha256) bit for bit.

## License

Apache License 2.0 for this project. See [LICENSE](LICENSE) and [NOTICE](NOTICE). This overrides nothing else in the monorepo: other projects have their own terms and the repository has no repository-wide license.
