"""Coastline descriptor selectivity & robustness experiment.

Uses the TerrainLocate-1.0.0 release code verbatim (curve_descriptor,
similarity_transform, local_xy_km) on a real coastline sample (Natural Earth
10m, since the GSHHG hosts are unreachable from this environment). Fragment
extraction mirrors index/coast.py: physical arc length L, stride L/4,
32 arc-length samples.
"""
import json
import math
import sys
import numpy as np

sys.path.insert(0, "code/TerrainLocate-1.0.0")
from terrainlocate.features.curves import curve_descriptor, resample_curve, similarity_transform
from terrainlocate.util import local_xy_km, EARTH_RADIUS_KM

import shapefile
from scipy.ndimage import gaussian_filter1d

rng = np.random.default_rng(421337)

# ---- load Natural Earth 10m coastline ----
sf = shapefile.Reader("data/ne_10m_coastline")
lines = []
for shp in sf.shapes():
    pts = np.asarray(shp.points, dtype=np.float64)  # lon, lat
    parts = list(shp.parts) + [len(pts)]
    for a, b in zip(parts[:-1], parts[1:]):
        if b - a >= 2:
            lines.append(pts[a:b])
print(f"polylines: {len(lines)}")

def metric_cumulative(lonlat):
    lon, lat = np.radians(lonlat[:, 0]), np.radians(lonlat[:, 1])
    mean_lat = 0.5 * (lat[1:] + lat[:-1])
    dlon = np.diff(np.unwrap(lon)) * EARTH_RADIUS_KM * np.cos(mean_lat)
    dlat = np.diff(lat) * EARTH_RADIUS_KM
    step = np.hypot(dlon, dlat)
    return np.r_[0.0, np.cumsum(step)]

def fragments(lonlat, length_km, sample_count=32):
    cum = metric_cumulative(lonlat)
    if len(cum) < 2 or cum[-1] < length_km:
        return
    stride = length_km / 4.0
    for start in np.arange(0.0, cum[-1] - length_km + 1e-6, stride):
        targets = np.linspace(start, start + length_km, sample_count)
        lon = np.interp(targets, cum, lonlat[:, 0])
        lat = np.interp(targets, cum, lonlat[:, 1])
        yield np.column_stack((lon, lat))

def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dlmb = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))

results = {}
for L in (16.0, 64.0, 256.0):
    frags, cents = [], []
    for line in lines:
        for fr in fragments(line, L):
            frags.append(fr)
            cents.append((fr[:, 1].mean(), fr[:, 0].mean()))  # lat, lon
    cents = np.asarray(cents)
    n = len(frags)
    descs = np.empty((n, 143), np.float32)
    xys = []
    for i, fr in enumerate(frags):
        xy = local_xy_km(fr[:, 1], fr[:, 0], cents[i, 0], cents[i, 1])
        xys.append(xy)
        descs[i] = curve_descriptor(xy)
    print(f"L={L:g} km: {n} fragments")

    # (a) random unrelated-pair cosine distribution (centroids > 500 km apart)
    m = min(200_000, n * (n - 1) // 2)
    ii = rng.integers(0, n, m)
    jj = rng.integers(0, n, m)
    far = haversine_km(cents[ii, 0], cents[ii, 1], cents[jj, 0], cents[jj, 1]) > 500
    pair_cos = np.einsum("ij,ij->i", descs[ii[far]], descs[jj[far]])

    # (b) impostor nearest neighbour + (d) wrong-match Scoast
    nq = 200
    qidx = rng.choice(n, size=min(nq, n), replace=False)
    nn_cos, nn_scoast, nn_rmse = [], [], []
    W_HYP = 0.355  # run's retained hypothesis weights (~0.32-0.35)
    for qi in qidx:
        d = haversine_km(cents[qi, 0], cents[qi, 1], cents[:, 0], cents[:, 1])
        mask = d > max(4 * L, 300.0)
        sims = descs[mask] @ descs[qi]
        best_local = int(np.argmax(sims))
        best_global = np.flatnonzero(mask)[best_local]
        c = float(sims[best_local])
        nn_cos.append(c)
        try:
            _, rmse, _, _ = similarity_transform(xys[qi], xys[best_global], allow_mirror=True)
            nn_rmse.append(rmse)
            nn_scoast.append(c * math.exp(-3.0 * max(0.0, rmse)) * (0.65 + 0.35 * W_HYP))
        except Exception:
            pass

    # (c) robustness to generalisation: smooth + jitter + re-resample
    self_cos = []
    for qi in qidx:
        dense = resample_curve(np.asarray(xys[qi], np.float64), 256)
        sm = np.column_stack([
            gaussian_filter1d(dense[:, 0], sigma=256 * 0.03, mode="nearest"),
            gaussian_filter1d(dense[:, 1], sigma=256 * 0.03, mode="nearest"),
        ])
        sm += rng.normal(0.0, 0.01 * L, sm.shape)
        pert = curve_descriptor(resample_curve(sm, 32))
        self_cos.append(float(pert @ descs[qi]))

    pair_cos = np.asarray(pair_cos); nn_cos = np.asarray(nn_cos)
    self_cos = np.asarray(self_cos); nn_scoast = np.asarray(nn_scoast)
    results[f"{L:g}km"] = {
        "bank_size": n,
        "pair_cos": {"median": float(np.median(pair_cos)), "p90": float(np.percentile(pair_cos, 90)),
                      "p99": float(np.percentile(pair_cos, 99)), "p999": float(np.percentile(pair_cos, 99.9)),
                      "max": float(pair_cos.max())},
        "impostor_nn_cos": {"median": float(np.median(nn_cos)), "p10": float(np.percentile(nn_cos, 10)),
                             "p90": float(np.percentile(nn_cos, 90)), "max": float(nn_cos.max())},
        "impostor_scoast": {"median": float(np.median(nn_scoast)), "p90": float(np.percentile(nn_scoast, 90)),
                             "max": float(nn_scoast.max()),
                             "frac_ge_0.73": float(np.mean(nn_scoast >= 0.73)),
                             "frac_ge_0.38": float(np.mean(nn_scoast >= 0.38))},
        "impostor_rmse": {"median": float(np.median(nn_rmse))},
        "perturbed_self_cos": {"median": float(np.median(self_cos)), "p10": float(np.percentile(self_cos, 10)),
                                "min": float(self_cos.min())},
    }
    print(json.dumps(results[f"{L:g}km"], indent=2))

json.dump(results, open("coast_results.json", "w"), indent=2)
print("saved coast_results.json")
