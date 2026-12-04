#!/usr/bin/env python3
"""Verify pure-lkjscript e-means against faiss.contrib.e_means.NumpyEmeans (faiss 1.16.0)
AND benchmark cost-based revival (faiss main) vs 25-epoch Lloyd k-means."""
import json
import os
import struct
import subprocess
import numpy as np
import faiss
from faiss.contrib.e_means import NumpyEmeans
from faiss.contrib.e_means.base import _epoch_seed

faiss.omp_set_num_threads(2)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKDIR = os.path.join(REPO_ROOT, "artifacts", "emeans_parity")
BIN_PATH = os.path.join(REPO_ROOT, "target", "emeans_parity")
os.makedirs(WORKDIR, exist_ok=True)


def make_clustered_data(n, d, n_true_clusters, seed, spherical=False):
    rng = np.random.RandomState(seed)
    centers = rng.randn(n_true_clusters, d).astype(np.float32) * 2.5
    weights = 1.0 / (np.arange(1, n_true_clusters + 1) ** 1.1)
    weights /= weights.sum()
    assignments = rng.choice(n_true_clusters, size=n, p=weights)
    noise = rng.randn(n, d).astype(np.float32) * 0.45
    x = centers[assignments] + noise
    if spherical:
        norms = np.linalg.norm(x, axis=1, keepdims=True)
        x = (x / np.maximum(norms, 1e-12)).astype(np.float32)
    return np.ascontiguousarray(x, dtype=np.float32)


def run_lkj(x, init_c, init_axes, perms, split_u, nepochs, spherical, revival_mode, lloyd_epochs):
    n, d = x.shape
    k = init_c.shape[0]
    in_path = os.path.join(WORKDIR, "emeans_parity_in.bin")
    with open(in_path, "wb") as f:
        f.write(struct.pack(
            "<IIIIII d II",
            n, d, k,
            1 if spherical else 0,
            revival_mode,
            len(perms),
            float(nepochs),
            lloyd_epochs,
            len(split_u),
        ))
        f.write(x.tobytes())
        f.write(init_c.tobytes())
        f.write(init_axes.tobytes())
        for p in perms:
            f.write(p.tobytes())
        if len(split_u) > 0:
            f.write(np.asarray(split_u, dtype=np.float64).tobytes())

    env = os.environ.copy()
    env["LKJLM_WORKDIR"] = WORKDIR
    subprocess.run(["nice", "-n", "19", BIN_PATH], env=env, capture_output=True, text=True, check=True)

    out_path = os.path.join(WORKDIR, "emeans_parity_out.bin")
    raw = open(out_path, "rb").read()
    off = 0
    lkj_bs, lkj_a0, lkj_steps, lkj_splits, num_obj, lkj_mse, lloyd_mse = struct.unpack_from(
        "<I d I I I d d", raw, off
    )
    off += struct.calcsize("<I d I I I d d")
    lkj_obj = np.frombuffer(raw, dtype=np.float64, count=num_obj, offset=off).copy()
    off += 8 * num_obj
    lkj_centroids = np.frombuffer(raw, dtype=np.float32, count=k * d, offset=off).reshape(k, d).copy()
    off += 4 * k * d
    lkj_labels = np.frombuffer(raw, dtype=np.int64, count=n, offset=off).copy()
    return {
        "batch_size": lkj_bs, "alpha0": lkj_a0, "total_steps": lkj_steps,
        "n_splits": lkj_splits, "obj": lkj_obj, "final_mse": lkj_mse,
        "lloyd_mse": lloyd_mse, "centroids": lkj_centroids, "labels": lkj_labels,
    }


def run_parity_case(name, n, d, k, nepochs, spherical=False, seed=42, lloyd_epochs=25):
    x = make_clustered_data(n, d, max(8, k // 2), seed, spherical=spherical)
    init_idx = np.random.RandomState(seed).permutation(n)[:k]
    init_c = np.ascontiguousarray(x[init_idx], dtype=np.float32)
    axes_raw = np.random.RandomState(seed).standard_normal((k, d))
    init_axes = np.ascontiguousarray(
        (axes_raw / np.linalg.norm(axes_raw, axis=1, keepdims=True)).astype(np.float32)
    )

    # 1) Reference faiss-cpu 1.16.0 NumpyEmeans (mass-based revival with split_epsilon=1e-4)
    em = NumpyEmeans(d, k, nepochs=nepochs, seed=seed, spherical=spherical, verbose=False)
    ref_centroids, ref_labels = em.train(x, init_centroids=init_c.copy())
    ref_dists, _ = em.assign(x)
    ref_final_mse = float(np.mean(2.0 - 2.0 * ref_dists.astype(np.float64)) if spherical else np.mean(ref_dists.astype(np.float64)))

    num_epochs = len(em.recipe["epoch_rows"])
    perms = [
        np.random.RandomState(_epoch_seed(seed, ep)).permutation(n).astype(np.uint32)
        for ep in range(num_epochs)
    ]
    # Pre-generate the exact RandomState(seed) uniform draws that faiss 1.16.0 draws per split check
    split_rng = np.random.RandomState(seed)
    max_checks = em.recipe["total_steps"] // 5 + 2
    split_u = split_rng.random_sample(max_checks * k).astype(np.float64)

    # Mode 3 = REVIVAL_MASS_EPS (exact faiss 1.16.0 parity)
    lkj = run_lkj(x, init_c, init_axes, perms, split_u, nepochs, spherical, revival_mode=3, lloyd_epochs=lloyd_epochs)

    # Mode 0 = REVIVAL_COST (faiss/main Fritzke removal cost + Oja axis splits)
    lkj_cost = run_lkj(x, init_c, init_axes, perms, [], nepochs, spherical, revival_mode=0, lloyd_epochs=0)

    max_c_diff = float(np.max(np.abs(lkj["centroids"] - ref_centroids)))
    mean_c_diff = float(np.mean(np.abs(lkj["centroids"] - ref_centroids)))
    rel_mse_diff = abs(lkj["final_mse"] - ref_final_mse) / max(1e-12, abs(ref_final_mse))
    label_match = float(np.mean(lkj["labels"] == ref_labels)) * 100.0
    max_obj_rel = float(np.max(np.abs(lkj["obj"] - em.obj) / np.maximum(1e-12, np.abs(em.obj))))

    res = {
        "case": name,
        "n": n, "d": d, "k": k, "nepochs": nepochs, "spherical": spherical,
        "batch_size_match": (lkj["batch_size"] == em.recipe["batch_size"]),
        "lkj_batch_size": lkj["batch_size"], "faiss_batch_size": em.recipe["batch_size"],
        "alpha0_abs_diff": abs(lkj["alpha0"] - em.recipe["alpha0"]),
        "total_steps_match": (lkj["total_steps"] == em.recipe["total_steps"]),
        "lkj_splits": lkj["n_splits"], "faiss_splits": int(em.n_splits),
        "max_centroid_abs_diff": max_c_diff,
        "mean_centroid_abs_diff": mean_c_diff,
        "label_agreement_pct": label_match,
        "max_epoch_obj_rel_diff": max_obj_rel,
        "lkj_final_mse": lkj["final_mse"],
        "faiss_final_mse": ref_final_mse,
        "final_mse_rel_diff": rel_mse_diff,
        "lkj_cost_revival_mse": lkj_cost["final_mse"],
        "lkj_cost_revival_splits": lkj_cost["n_splits"],
        "lloyd_25ep_mse": lkj["lloyd_mse"],
        "emeans_cost_vs_lloyd_pct": ((lkj_cost["final_mse"] - lkj["lloyd_mse"]) / lkj["lloyd_mse"] * 100.0),
    }
    print(f"=== {name} ===")
    print(f"  [faiss 1.16.0 parity] B={lkj['batch_size']} (ref={em.recipe['batch_size']}) alpha0_diff={res['alpha0_abs_diff']:.2e} steps={lkj['total_steps']} splits={lkj['n_splits']} (ref={em.n_splits})")
    print(f"  [faiss 1.16.0 parity] centroid max_diff={max_c_diff:.3e} mean_diff={mean_c_diff:.3e} | labels={label_match:.2f}% | obj_rel={max_obj_rel:.2e} | mse_rel={rel_mse_diff:.2e}")
    print(f"  [vs Lloyd@{lloyd_epochs}ep]   faiss1.16={ref_final_mse:.6f} | lkj_1.16={lkj['final_mse']:.6f} | lkj_cost(main)={lkj_cost['final_mse']:.6f} | Lloyd={lkj['lloyd_mse']:.6f} (cost vs Lloyd: {res['emeans_cost_vs_lloyd_pct']:+.2f}%)")
    return res


def main():
    cases = [
        run_parity_case("euclidean_d16_quality_3ep", n=2048, d=16, k=32, nepochs=3.0, spherical=False, seed=101, lloyd_epochs=25),
        run_parity_case("euclidean_d32_throughput_2.5ep", n=4096, d=32, k=64, nepochs=2.5, spherical=False, seed=202, lloyd_epochs=25),
        run_parity_case("spherical_d32_throughput_3ep", n=2048, d=32, k=32, nepochs=3.0, spherical=True, seed=303, lloyd_epochs=25),
    ]
    out_json = os.path.join(WORKDIR, "parity_results.json")
    with open(out_json, "w") as f:
        json.dump(cases, f, indent=2)
    print(f"\nSaved parity results to {out_json}")
    for c in cases:
        assert c["batch_size_match"], f"batch size mismatch in {c['case']}"
        assert c["total_steps_match"], f"total_steps mismatch in {c['case']}"
        assert c["alpha0_abs_diff"] < 1e-12, f"alpha0 drift in {c['case']}"
        assert c["lkj_splits"] == c["faiss_splits"], f"splits mismatch in {c['case']}"
        assert c["max_centroid_abs_diff"] < 1e-4, f"centroid drift in {c['case']}: {c['max_centroid_abs_diff']}"
        assert c["label_agreement_pct"] > 99.9, f"label drift in {c['case']}: {c['label_agreement_pct']}"
        assert c["final_mse_rel_diff"] < 1e-5, f"MSE parity failed in {c['case']}: {c['final_mse_rel_diff']}"
    print("ALL E-MEANS PARITY CHECKS PASSED TO <1e-5 RELATIVE MSE & >99.9% LABEL AGREEMENT!")


if __name__ == "__main__":
    main()
