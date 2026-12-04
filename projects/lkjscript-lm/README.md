# lkjscript-lm

An experiment in pretraining a tiny language model and a confined, deterministic tool-using agent from random initialization, written entirely in **lkjscript** (generation two, pinned commit `449caebb3045027964e859dcc1a2d6cb0d42e8bb`). It is centered on **e-means** (Bessa et al., [arXiv:2611.09501v2](https://arxiv.org/abs/2611.09501v2)) and a complementary hyperspherical/orthogonal architecture (**nGPT + Muon**).

The math library, ASCII-128 tokenizer, character n-gram hypersphere embedder, e-means and Lloyd k-means, the 312,397-parameter Hyperspherical Residual Transformer, the `Muon`/`AdamW` optimizers, the training loop and the kernel-confined agent are lkjscript compiled to static, dependency-free Linux x86-64 ELFs. Python and shell only orchestrate, generate deterministic data and fixtures, plot, and run the `faiss-cpu 1.16.0` reference parity check. The lkjscript compiler itself is not modified or vendored; it is fetched at the pinned commit.

This project was imported from the standalone `lkjlm` experiment with its history (git subtree). It is an experiment, not the language's stability contract.

## Status

| Part | State |
| --- | --- |
| **Round one** (e-means parity with faiss, curation vs random control, nGPT + Muon, confined agent, bit-identical reproduction) | **Done and measured** on the round-one commit. See [docs/round-one-report.md](docs/round-one-report.md). |
| **Round two, code** (RoPE positions, varied filenames/keys, rule-filter curation control, multi-seed/AdamW/FLOPs tooling, e-means episodic memory in the agent prompt, strict trajectory gate) | **Implemented and merged into history** (written with Mistral models through `pi`; per the commit history each change was reviewed by a second Mistral model). |
| **Round two, results** (>= 5 seeds per arm, wall-time/FLOPs-matched AdamW arm, means and spreads, scale-up) | **Not done.** A single-seed 150-step calibration (`pilot-r2`) timed out and produced no committed numbers. No round-two result is claimed anywhere in this repository. |
| `scripts/run-all.sh` after round two | Still the round-one 3-arm pipeline. Its sources changed in round two, so it has to be re-verified; see "Verification" below for what actually ran during the import. |
| `ARTIFACTS.sha256` | Round-one checkpoint hashes. They no longer match the current sources (RoPE and the new corpus change every checkpoint and dataset). |
| Planned, not started | Durable `docs/guides/` for each Mistral task, a `docs/survey.md` of methods beyond e-means, the full round-two study and report, then scaling the model up within the host limits. |

## Headline results (round one only)

Measured at round-one commit `66424b0`; the current sources differ (see Status).

- **e-means parity:** pure-lkjscript e-means matches `faiss-cpu 1.16.0` `NumpyEmeans` with centroid max abs difference `0` (Euclidean) and `5.96e-08` (spherical), 100% label match, and reaches lower distortion than 25-epoch Lloyd k-means in about 8-10x fewer epochs.
- **Curation (6,000 candidates, k=48, label-blind):** cut boilerplate from 65.9% (random) to 29.2% of a 1,200-document training set.
- **Pretraining (single seed, 350 steps):** `e-means + Muon` 1.408 validation loss vs `random + Muon` 1.621 and `e-means + AdamW` 1.608. This is one seed per arm and the AdamW arm was not time-matched; round two exists to remove those confounds.
- **Agent (50 fixed tasks):** strict trajectory-valid exact answers 9/50 for `e-means + Muon`, 0/50 for the other arms; `read_file` and `multi_tool` failed everywhere (a positional-embedding shift and prefix memorization, which round two's RoPE and varied-length data target).
- **Confinement:** 12/12 safety tests pass; `lkjscript authority src/agent.lkj` shows no network, no process spawning, and read-only fixture access.

## Layout

- `src/math.lkj` - f64 math, float formatting, binary codecs, SplitMix64 PRNG.
- `src/emeans.lkj`, `src/emeans_parity.lkj` - e-means (scaling laws, cosine annealing, EMA, mass-based and Fritzke cost-based revival, spherical mode) and Lloyd k-means; parity driver.
- `src/tokenizer.lkj` - ASCII-128 tokenizer and signed char 2/3-gram hypersphere embedder.
- `src/model.lkj` - nGPT forward/backward (RoPE), `Muon` + `AdamW`, checkpoint serialization.
- `src/curate.lkj` - spherical e-means curation vs random and rule-based boilerplate-filter controls.
- `src/train.lkj` - training loop with validation, FLOPs accounting, model scales, optional e-means episodic memory.
- `src/agent.lkj` - deterministic agent (`calc`, `kv_set`/`kv_get`, `read_file` confined to `fixtures/` by a kernel-enforced `ReadDirectory`) with e-means episodic memory.
- `src/test_*.lkj` - math accuracy, finite-difference gradient check of every parameter group, confinement/safety tests.
- `fixtures/` - harmless synthetic text files for the confined `read_file` tool.
- `scripts/` - `lib.sh` (pins, bootstrap, build), `setup.sh`, `build.sh`, `check.sh`, `test.sh`, `run-all.sh`; Python helpers for corpus generation, parity check, plotting, multi-seed summaries, and the optional `pi`/Mistral harness (`mistral_agent.py`, `mistral_call.py`; local usage log in `.cache/`, never committed).
- `docs/` - [round-one report](docs/round-one-report.md), [language findings](docs/language-findings.md), loss-curve SVGs.
- `DATA_MANIFEST.json`, `LICENSE`, `NOTICE` - data provenance and licensing.

## Run

On Linux x86-64 with `git`, `curl`, `sha256sum`, and `python3` with `numpy`, from the repository root:

```sh
./sandbox lkjscript-lm setup   # clone+bootstrap pinned lkjscript, fetch checksum-verified faiss wheel
./sandbox lkjscript-lm check   # syntax, JSON, lkjscript check of every source, authority report
./sandbox lkjscript-lm test    # unit tests, gradient check, confinement tests, faiss parity
./sandbox lkjscript-lm build   # static ELFs into target/
./sandbox lkjscript-lm run     # full reproduction pipeline (>= 12 min, 3 training processes, nice -n 19)
LKJLM_STEPS=20 ./sandbox lkjscript-lm run   # quick smoke of the whole pipeline
```

Heavy runs should stay at `nice -n 19` and at most 4 threads/processes. Everything generated (`.toolchain/`, `.venv/`, `.cache/`, `target/`, `data/`, `checkpoints/`, `artifacts/`) is git-ignored and project-local. The pinned lkjscript checkout is verified to be exactly commit `449caebb3045...`; set `LKJLM_LKJSCRIPT_REPO` only to point at a mirror of the same repository.

## Data provenance and safety

Training data is public-domain Shakespeare (`tinyshakespeare`, SHA-256 in `DATA_MANIFEST.json`) plus deterministic generators in `scripts/prepare_corpus.py`; no private or personal data is used. Fixtures are synthetic. The agent has no network, process, or write authority. No model-generated text is used as training data; Mistral models only helped write and review code (terms check in the round-one report).

## Verification on current sources

On a fresh clone of this monorepo, `./sandbox lkjscript-lm setup`, `./sandbox lkjscript-lm check`, and `./sandbox lkjscript-lm test` verify:
- shell/Python syntax, `DATA_MANIFEST.json`, `lkjscript check` on all 7 crate roots (covering every `src/*.lkj` module), and the `src/agent.lkj` authority report;
- static ELF builds for all 5 binaries (`agent`, `curate`, `emeans_parity`, `test_agent_safety`, `train`);
- pure-lkjscript `test_math` and `test_gradcheck` native tests, 12/12 `test_agent_safety` confinement/edge-case tests, and `verify_emeans_parity.py` (`<1e-5` relative MSE and `>99.9%` label parity vs `faiss-cpu 1.16.0`).

Do not read the round-one numbers above as results of the current sources.

## License

Apache License 2.0 for this project. See [LICENSE](LICENSE) and [NOTICE](NOTICE). This overrides nothing else in the monorepo: other projects have their own terms and the repository has no repository-wide license.
