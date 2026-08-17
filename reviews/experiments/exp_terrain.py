"""Terrain descriptor selectivity experiment.

Fetches Mapzen Terrarium tiles (the same AWS bucket the release uses for fine
verification) at random global land locations, prepares 32x32 crops with the
release's own preprocess_dem_patch and acceptance filters (land fraction
>= 1.5%, relief >= 12 m), computes the 99-D polar-harmonic descriptors with
release code, and measures unrelated-pair cosine similarity plus rotation
invariance.
"""
import io
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests
from PIL import Image

sys.path.insert(0, "code/TerrainLocate-1.0.0")
from terrainlocate.features.terrain import terrain_descriptors_batch
from terrainlocate.data.etopo import preprocess_dem_patch

rng = np.random.default_rng(421337)
VERIFY = "/root/.ccr/ca-bundle.crt"
SESSION = requests.Session()
EQ_KM = 40075.017

def fetch_tile(z, x, y):
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
    r = SESSION.get(url, timeout=30, verify=VERIFY)
    r.raise_for_status()
    a = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"), np.float64)
    return a[..., 0] * 256.0 + a[..., 1] + a[..., 2] / 256.0 - 32768.0

def sample_crop(width_km):
    lat = math.degrees(math.asin(rng.uniform(math.sin(math.radians(-60)), math.sin(math.radians(66)))))
    lon = rng.uniform(-180, 180)
    cosphi = math.cos(math.radians(lat))
    z = int(math.floor(math.log2(EQ_KM * cosphi / (2 * width_km))))
    z = max(1, min(10, z))
    span_km = EQ_KM * cosphi / (2 ** z)
    px = int(round(256 * width_km / span_km))
    if not 24 <= px <= 200:
        return None
    n = 2 ** z
    xt = int((lon + 180.0) / 360.0 * n) % n
    lat_r = math.radians(lat)
    yt = int((1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    if not 0 <= yt < n:
        return None
    try:
        elev = fetch_tile(z, xt, yt)
    except Exception:
        return None
    c0 = (256 - px) // 2
    raw = elev[c0 : c0 + px, c0 : c0 + px]
    finite = raw[np.isfinite(raw)]
    if finite.size < raw.size * 0.95:
        return None
    land_fraction = float(np.mean(raw > 0))
    relief = float(np.percentile(finite, 98) - np.percentile(finite, 2))
    if land_fraction < 0.015 or relief < 12.0:
        return None
    return raw.astype(np.float32), (lat, lon)

results = {}
for W in (50.0, 250.0):
    crops, coords = [], []
    attempts = 0
    with ThreadPoolExecutor(max_workers=16) as pool:
        while len(crops) < 350 and attempts < 1600:
            batch = list(pool.map(lambda _: sample_crop(W), range(64)))
            attempts += 64
            for item in batch:
                if item is not None:
                    crops.append(item[0])
                    coords.append(item[1])
    print(f"W={W:g} km: {len(crops)} accepted crops from {attempts} attempts")

    heights, lands = [], []
    rot_heights, rot_lands = [], []
    for raw in crops:
        h, l = preprocess_dem_patch(raw, 32)
        heights.append(h); lands.append(l)
        hr, lr = preprocess_dem_patch(np.rot90(raw).copy(), 32)
        rot_heights.append(hr); rot_lands.append(lr)
    descs = terrain_descriptors_batch(np.stack(heights), np.stack(lands)).astype(np.float32)
    rdescs = terrain_descriptors_batch(np.stack(rot_heights), np.stack(rot_lands)).astype(np.float32)

    sim = descs @ descs.T
    iu = np.triu_indices(len(descs), k=1)
    pair = sim[iu]
    nn = np.max(sim - 2 * np.eye(len(descs)), axis=1)
    rot = np.einsum("ij,ij->i", descs, rdescs)
    results[f"{W:g}km"] = {
        "n_crops": len(crops),
        "pair_cos": {"median": float(np.median(pair)), "p90": float(np.percentile(pair, 90)),
                      "p99": float(np.percentile(pair, 99)), "max": float(pair.max())},
        "nn_cos_within_sample": {"median": float(np.median(nn)), "p90": float(np.percentile(nn, 90)),
                                  "max": float(nn.max())},
        "frac_pairs_ge_0.9864": float(np.mean(pair >= 0.9864)),
        "rot90_self_cos": {"median": float(np.median(rot)), "p10": float(np.percentile(rot, 10)),
                            "min": float(rot.min())},
    }
    print(json.dumps(results[f"{W:g}km"], indent=2))

json.dump(results, open("terrain_results.json", "w"), indent=2)
print("saved terrain_results.json")
