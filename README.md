# lkjlm

## Purpose

`lkjlm` is an end-to-end experiment in pretraining a tiny language model and confined deterministic tool-using agent from random initialization in **lkjscript** (generation two, pinned commit `449caebb3`), centered on **e-means** (Bessa et al., [arXiv:2611.09501v2](https://arxiv.org/abs/2611.09501v2)) and a complementary hyperspherical/orthogonal architecture (**nGPT + Muon**).

The core components—math library, ASCII-128 tokenizer, character n-gram hypersphere embedder, e-means & Lloyd k-means, 312,397-parameter Hyperspherical Residual Transformer (`nGPT`), 5-step Newton-Schulz `Muon` optimizer, training loop, and kernel-confined deterministic agent—are written and executed in pure `lkjscript` compiled to static dependency-free Linux x86-64 ELFs. Python and shell are used strictly for orchestration, deterministic dataset/fixture generation, SVG plotting, and the `faiss-cpu 1.16.0` reference parity check.

## Bold Complementary Method: nGPT + Muon on the Hypersphere

Paired with **Spherical e-means** (which clusters embeddings on the unit hypersphere $\mathbb{S}^{d-1}$), `lkjlm` implements:
- **Hyperspherical Residual Transformer (`nGPT`)**: token embeddings, positional embeddings, all weight rows, and every intermediate residual state are constrained to $\mathbb{S}^{d-1}$. Residual updates use learnable geodesic spherical interpolation $h_{\text{next}} = \mathrm{norm}(h + \sigma(\alpha)\odot(h_{\text{block}} - h))$, paired with QK-normalized causal cosine attention and a hyperspherical SwiGLU MLP.
- **Muon Optimizer (5-step Quintic Newton-Schulz)**: all 21 2D transformer weight matrices are updated with Nesterov momentum orthogonalized by 5-step quintic Newton-Schulz iterations ($a=3.4445, b=-4.7750, c=2.0315$) followed by hyperspherical row projection; embeddings and 1D/scalar parameters use AdamW.

## Repository Layout

- `src/math.lkj` — Pure-lkjscript `f64` math (`sqrt`, `exp`, `ln`, `log2`, `pow`, `cos`, `sin`, `sigmoid`, `tanh`), float formatting, binary little-endian codecs, and deterministic SplitMix64 PRNG.
- `src/emeans.lkj` — Pure-lkjscript e-means (scaling laws, cosine annealing, EMA update, Fritzke cost-based revival with Oja axis splits, mass-based revival with `split_epsilon`, closing-pass handover, spherical mode) and Lloyd k-means.
- `src/emeans_parity.lkj` — Binary driver for exact parity verification against `faiss.contrib.e_means.NumpyEmeans`.
- `src/tokenizer.lkj` — ASCII-128 tokenizer and signed char 2/3-gram hypersphere embedder.
- `src/model.lkj` — 312,397-parameter `nGPT` forward/backward pass, `Muon` + `AdamW` optimizers, and binary checkpoint serialization.
- `src/curate.lkj` — Unsupervised Spherical e-means corpus curator vs matched random control and 25-epoch Lloyd k-means.
- `src/train.lkj` — Pure-lkjscript pretraining loop with held-out balanced validation logging.
- `src/agent.lkj` — Benign deterministic tool agent (`calc`, `kv_set`/`kv_get`, `read_file` confined via kernel-enforced `ReadDirectory` to `fixtures/`) with e-means quantized episodic memory.
- `src/test_math.lkj`, `src/test_gradcheck.lkj`, `src/test_agent_safety.lkj` — Pure-lkjscript unit tests (math accuracy, `< 1e-6` central finite-difference gradient check across all 24 parameter groups, and confinement/safety tests).
- `fixtures/` — Harmless deterministic plain-text fixture files for the confined `read_file` tool.
- `scripts/run-all.sh` — Single-command clean-clone reproduction of all headline numbers.
- `scripts/verify_emeans_parity.py`, `scripts/prepare_corpus.py`, `scripts/plot_curves.py`, `scripts/mistral_call.py` — Orchestration, parity verification, plotting, and Mistral CLI logging helpers.
- `DATA_MANIFEST.json` — SHA-256 hashes and licenses for all dataset inputs.

## How to Rerun

From a clean clone on Linux x86-64 (requires `git`, `python3` with `numpy`, and `curl` for initial `faiss-cpu 1.16.0` wheel fetch):

```sh
sh scripts/run-all.sh
```

This single command:
1. Clones and self-bootstraps `lkjscript` at pinned commit `449caebb3045027964e859dcc1a2d6cb0d42e8bb` into `.toolchain/lkjscript`.
2. Installs `faiss-cpu 1.16.0` into a repo-local `.venv/` for the reference parity check only.
3. Runs pure-lkjscript unit tests (`test_math`, `test_gradcheck`, `test_agent_safety`).
4. Builds all static Linux x86-64 ELF binaries into `target/`.
5. Verifies pure-lkjscript e-means parity against `faiss.contrib.e_means.NumpyEmeans` and benchmarks against 25-epoch Lloyd k-means.
6. Generates the deterministic + public-domain corpus (`data/`) and runs unsupervised Spherical e-means curation vs matched random control.
7. Trains all three matched 312K-parameter `nGPT` arms (`emeans_muon`, `random_muon`, `emeans_adamw`) for 350 steps (`batch=4`, `seed=42`, `nice -n 19`, 3 processes) and evaluates all three on the fixed 50-task confined agent benchmark.

To run a fast smoke check with fewer training steps:

```sh
LKJLM_STEPS=20 sh scripts/run-all.sh
```

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
