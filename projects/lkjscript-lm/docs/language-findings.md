# lkjscript Language Findings (`lkjlm`)

Compiler pinned at commit `449caebb3045027964e859dcc1a2d6cb0d42e8bb` (generation two, self-bootstrapped via `sh tools/bootstrap.sh`, zero modifications to lkjscript).

Every gap below was encountered while implementing `lkjlm` (e-means, Lloyd k-means, Hyperspherical Residual Transformer `nGPT`, Muon Newton-Schulz optimizer, tokenizer, and confined tool agent) in pure lkjscript, and worked around strictly inside `lkjlm`.

---

## 1. No `DoublePrecision` (`f64`) standard methods (`sqrt`, `abs`, `floor`, `ceil`, `round_ties_even`, `to_le_bytes`, `is_finite`)

`library/num.lkj` implements `SinglePrecision` for `f32` (including `sqrt`, `abs`, `floor`, `ceil`, `round_ties_even`, `next_up`, `next_down`, `to_le_bytes`, `from_le_bytes`), but there is no symmetric `DoublePrecision` trait for `f64` — only primitive arithmetic (`+ - * /`), comparisons, and `f64::to_bits` / `f64::from_bits`.

**Minimal example:**
```rust
pub fn main() -> f64 {
    let x: f64 = 2.0f64;
    x.sqrt() // E_UNSUPPORTED: method sqrt on f64 has 0 applicable implementations
}
```

**Workaround in `lkjlm`:** Implemented `f64_abs`, `f64_is_nan`, `f64_is_finite`, `f64_trunc`, `f64_floor`, `f64_ceil`, `f64_round_ties_even`, `f64_sqrt` (IEEE-754 exponent-halving seed + 7 Newton-Raphson iterations), and little-endian byte codecs over `to_bits`/`from_bits` in `src/math.lkj`.

---

## 2. No transcendental math functions (`exp`, `ln`, `log2`, `powf`, `cos`, `sin`, `tanh`) for `f32` or `f64`

ML workloads (softmax, cross-entropy, cosine LR annealing, e-means power-law scaling `k^a * n^b * T^c`, SwiGLU/sigmoid, Box-Muller Gaussian initialization) all require `exp`, `ln`, `log2`, `pow`, `cos`, and `sin`. None exist in the embedded library or IR intrinsics.

**Minimal example:**
```rust
pub fn main() -> f64 {
    let x: f64 = 1.0f64;
    x.exp() // E_UNSUPPORTED: method exp on f64 has 0 applicable implementations
}
```

**Workaround in `lkjlm`:** Implemented full 53-bit-accurate pure-lkjscript `f64_ln` (mantissa reduction to `[sqrt(0.5), sqrt(2)]` + atanh series), `f64_exp` (Cody-Waite split `LN2` range reduction + 12-term Taylor + IEEE exponent scaling), `f64_pow`, `f64_cos` (degree-20 Taylor on `[0, pi/2]`), `f64_sin`, `f64_sigmoid`, and `f64_tanh` in `src/math.lkj`, verified to `< 1e-14` in `src/test_math.lkj`.

---

## 3. No floating-point formatting (`Display` for `f32`/`f64` in `format!`)

As documented in `docs/language.md`, `format!` supports integer/string/char formatting, but not floating-point numbers (nor precision specifiers like `{x:.4}`). Logging loss curves, CSV metrics, or parity diagnostics requires manual conversion.

**Minimal example:**
```rust
pub fn main(mut out: Stdout) {
    let loss: f64 = 3.14159f64;
    let s = format!("loss={loss}\n"); // unsupported: f64 does not implement Display
    out.write(s.as_bytes());
}
```

**Workaround in `lkjlm`:** Wrote `math::fmt_f64(value: f64, decimals: usize) -> String` in `src/math.lkj` using scaled integer rounding and zero-padded ASCII digit construction.

---

## 4. No SIMD / vectorization intrinsics or BLAS-level primitives

Numerical linear algebra (matrix multiplication, cosine attention, e-means nearest-centroid search, Newton-Schulz orthogonalization) runs purely in scalar x86-64 SSE2 (`mulss`/`mulsd`, `addss`/`addsd`). Measured single-core scalar throughput on this host (`64x128x128` matmul): **~765 MFLOP/s** — fast enough for a 312K-parameter LLM and 6,000-vector e-means clustering, and impressively close to unvectorized C, but ~10–30× below AVX2/FMA BLAS.

**Minimal example:**
```rust
// Inner dot product compiles to scalar SSE2 with per-index bounds checks:
while k < d {
    acc += a[a_off + k] * b[b_off + k];
    k += 1usize;
}
```

**Workaround in `lkjlm`:** Manually 4×-unrolled inner matmul loops (`linear_fwd`, `linear_bwd_accum` in `src/model.lkj`), avoided padding waste by running variable-length sequences at exact document token length, and sized the model to 312,397 parameters.

---

## 5. No shared-memory multithreading (by design: process isolation only)

As documented in `docs/language.md`, lkjscript intentionally omits shared-address-space threads (`std::thread`) in favor of isolated processes and owned channels. That prevents OpenMP-style intra-batch matmul or multi-threaded e-means assignment inside one binary.

**Minimal example:**
```rust
// No std::thread::spawn or shared &[f64] across workers; concurrency is process-level.
```

**Workaround in `lkjlm`:** Exploited data/experiment-level parallelism instead — running the three matched pretraining arms (`emeans_muon`, `random_muon`, `emeans_adamw`) as independent OS processes (`crew job run`, capped at <= 4 processes, `nice -n 19`).

---

## 6. No PRNG in `std` (only kernel `Entropy` capability)

`Entropy` provides cryptographic kernel randomness via `getrandom`, which is non-deterministic by design and unsuitable for seeded reproducible ML experiments (weight init, data shuffling, e-means permutations).

**Minimal example:**
```rust
// `Entropy` cannot be seeded for deterministic reproducibility across matched controls.
```

**Workaround in `lkjlm`:** Implemented a pure-lkjscript deterministic SplitMix64 PRNG + Box-Muller Gaussian + Fisher-Yates shuffle (`math::Rng` in `src/math.lkj`).

---

## 7. `Clock` method naming & discoverability

`Clock` exposes `.nanoseconds() -> Result<usize, i64>` via `library/io.lkj` (`__lkjscript_clock_nanoseconds`), rather than `monotonic_nanos()` or Rust's `Instant::now()`. The error message (`method monotonic_nanos on Clock has 0 applicable implementations`) did not list the available methods on `Clock`.

**Minimal example:**
```rust
pub fn main(mut clock: Clock) {
    let _t = clock.monotonic_nanos(); // E_UNSUPPORTED; actual method is clock.nanoseconds()
}
```

**Workaround in `lkjlm`:** Inspected `library/io.lkj` and used `clock.nanoseconds().unwrap()`.

---

## 8. Positive observations (what worked remarkably well!)

- **Zero compiler crashes or soundness surprises** across >3,100 lines of numerical lkjscript (`math.lkj`, `emeans.lkj`, `tokenizer.lkj`, `model.lkj`, `curate.lkj`, `train.lkj`, `agent.lkj`), compiling cleanly to static dependency-free Linux x86-64 ELFs on the first build in almost every module.
- **Exact IEEE-754 parity:** Pure-lkjscript `e-means` achieved `0.000e+00` bit-identical centroid parity and `100.00%` label agreement with `faiss-cpu 1.16.0` (`NumpyEmeans`) on Euclidean benchmarks and `5.96e-8` (1 ULP) on spherical benchmarks.
- **Capability confinement for the agent:** `fixtures: ReadDirectory` + `lkjscript authority` gave kernel-enforced, statically auditable confinement of the LLM agent's `read_file` tool (no ambient filesystem, network, or process spawn authority) with zero boilerplate.
- **Env-resolved directory grants (`--grant datadir=env:LKJLM_DATADIR`):** Made compiled static ELFs completely portable across clean clones and arbitrary working directories.
