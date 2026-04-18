"""
web_routing.py — 웹 라우팅 API 클라이언트 (다중 provider/mode)

지원 provider × mode:
  OSRM  × [driving, walking*, cycling*]        (키 불필요)
  Kakao × [driving]                             (REST API Key 필요)
  TMAP  × [driving, pedestrian, transit]        (APP KEY 필요)

* OSRM 공개 데모는 driving 만 지원. walking/cycling 은 자체 호스팅시 가능.

모든 함수가 반환하는 시간행렬 단위는 **분(min)**, 도달불가는 np.nan.
"""
from __future__ import annotations
import json
import time
import urllib.request
import urllib.parse
import urllib.error
import numpy as np


# =============================================================
# OSRM
# =============================================================
DEFAULT_OSRM_URL   = "http://router.project-osrm.org"
OSRM_BATCH_LIMIT   = 100


def _fetch_osrm_subtable(coords, sources, destinations,
                         base_url, profile, timeout):
    coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in coords)
    params = ["annotations=duration"]
    if sources is not None:
        params.append("sources=" + ";".join(str(i) for i in sources))
    if destinations is not None:
        params.append("destinations=" + ";".join(str(i) for i in destinations))
    url = f"{base_url.rstrip('/')}/table/v1/{profile}/{coord_str}?" + "&".join(params)
    req = urllib.request.Request(url, headers={"User-Agent": "KSC-CPEM/1.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("code") != "Ok":
        raise RuntimeError(f"OSRM error: {data.get('code')} {data.get('message')}")
    out = np.array([[np.nan if x is None else x for x in row]
                    for row in data["durations"]], dtype=float)
    return out / 60.0


def fetch_osrm_table(coords, base_url=DEFAULT_OSRM_URL, profile="driving",
                     timeout=180, chunk_size=50, progress_cb=None) -> np.ndarray:
    """OSRM /table 로 N×N 시간행렬(분). N>100 시 자동 청킹."""
    n = len(coords)
    if n <= OSRM_BATCH_LIMIT:
        if progress_cb: progress_cb(0, 1)
        T = _fetch_osrm_subtable(coords, None, None, base_url, profile, timeout)
        if progress_cb: progress_cb(1, 1)
        return T
    if chunk_size * 2 > OSRM_BATCH_LIMIT:
        chunk_size = OSRM_BATCH_LIMIT // 2
    T = np.full((n, n), np.nan, dtype=float)
    src_chunks = [list(range(i, min(i + chunk_size, n))) for i in range(0, n, chunk_size)]
    total = len(src_chunks) ** 2; done = 0
    for src in src_chunks:
        for dst in src_chunks:
            pool = sorted(set(src) | set(dst))
            rel = {g: k for k, g in enumerate(pool)}
            sub = _fetch_osrm_subtable([coords[p] for p in pool],
                                        [rel[i] for i in src], [rel[j] for j in dst],
                                        base_url, profile, timeout)
            for a, i in enumerate(src):
                for b, j in enumerate(dst):
                    T[i, j] = sub[a, b]
            done += 1
            if progress_cb: progress_cb(done, total)
            time.sleep(0.2)
    return T


# =============================================================
# Kakao Mobility Directions (driving + 실시간 교통)
# =============================================================
KAKAO_URL = "https://apis-navi.kakaomobility.com/v1/directions"


def _fetch_kakao_one(origin, dest, rest_key, priority="RECOMMEND", timeout=30):
    """단일 OD 소요시간(초) → 분 반환."""
    url = (f"{KAKAO_URL}?origin={origin[0]:.6f},{origin[1]:.6f}"
           f"&destination={dest[0]:.6f},{dest[1]:.6f}"
           f"&priority={priority}")
    req = urllib.request.Request(url,
        headers={"Authorization": f"KakaoAK {rest_key}",
                 "User-Agent": "KSC-CPEM/1.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        routes = data.get("routes", [])
        if not routes or routes[0].get("result_code") != 0:
            return np.nan
        return routes[0]["summary"]["duration"] / 60.0
    except urllib.error.HTTPError:
        return np.nan


def fetch_kakao_table(coords, rest_key, priority="RECOMMEND",
                      throttle=0.1, progress_cb=None) -> np.ndarray:
    """Kakao Mobility: 자동차. 대칭성 가정하여 상삼각만 호출."""
    n = len(coords)
    T = np.zeros((n, n), dtype=float)
    total_pairs = n * (n - 1) // 2; done = 0
    for i in range(n):
        for j in range(i + 1, n):
            t = _fetch_kakao_one(coords[i], coords[j], rest_key, priority)
            T[i, j] = t; T[j, i] = t
            done += 1
            if progress_cb: progress_cb(done, total_pairs)
            time.sleep(throttle)
    return T


# =============================================================
# TMAP (driving / pedestrian / transit)
# =============================================================
TMAP_DRIVING_URL    = "https://apis.openapi.sk.com/tmap/routes"
TMAP_PEDESTRIAN_URL = "https://apis.openapi.sk.com/tmap/routes/pedestrian"
TMAP_TRANSIT_URL    = "https://apis.openapi.sk.com/transit/routes"   # 대중교통


def _fetch_tmap_one(origin, dest, app_key, mode="driving", timeout=30):
    if mode == "driving":
        url = TMAP_DRIVING_URL + "?version=1"
        body = {"startX": f"{origin[0]:.6f}", "startY": f"{origin[1]:.6f}",
                "endX": f"{dest[0]:.6f}", "endY": f"{dest[1]:.6f}",
                "reqCoordType": "WGS84GEO", "resCoordType": "WGS84GEO"}
    elif mode == "pedestrian":
        url = TMAP_PEDESTRIAN_URL + "?version=1"
        body = {"startX": f"{origin[0]:.6f}", "startY": f"{origin[1]:.6f}",
                "endX": f"{dest[0]:.6f}", "endY": f"{dest[1]:.6f}",
                "startName": "A", "endName": "B",
                "reqCoordType": "WGS84GEO", "resCoordType": "WGS84GEO"}
    elif mode == "transit":
        url = TMAP_TRANSIT_URL
        body = {"startX": origin[0], "startY": origin[1],
                "endX": dest[0], "endY": dest[1],
                "count": 1, "lang": 0, "format": "json"}
    else:
        raise ValueError(f"unknown tmap mode: {mode}")

    data_bytes = json.dumps(body).encode("utf-8")
    headers = {"appKey": app_key, "Content-Type": "application/json",
               "Accept": "application/json", "User-Agent": "KSC-CPEM/1.1"}
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError:
        return np.nan

    if mode in ("driving", "pedestrian"):
        feats = data.get("features") or []
        if not feats: return np.nan
        props = feats[0].get("properties", {})
        tot = props.get("totalTime")
        return (tot / 60.0) if tot else np.nan

    # transit
    plan = data.get("metaData", {}).get("plan", {})
    iters = plan.get("itineraries", [])
    if not iters: return np.nan
    return iters[0].get("totalTime", np.nan) / 60.0


def fetch_tmap_table(coords, app_key, mode="driving",
                     throttle=0.1, progress_cb=None) -> np.ndarray:
    """TMAP: driving / pedestrian / transit. 대칭성 가정(자동차·보행)."""
    n = len(coords)
    T = np.zeros((n, n), dtype=float)
    symmetric = mode in ("driving", "pedestrian")
    if symmetric:
        total = n * (n - 1) // 2; done = 0
        for i in range(n):
            for j in range(i + 1, n):
                t = _fetch_tmap_one(coords[i], coords[j], app_key, mode)
                T[i, j] = t; T[j, i] = t
                done += 1
                if progress_cb: progress_cb(done, total)
                time.sleep(throttle)
    else:
        # 대중교통은 방향성 주의(환승·요금 등으로 비대칭 가능)
        total = n * (n - 1); done = 0
        for i in range(n):
            for j in range(n):
                if i == j: continue
                T[i, j] = _fetch_tmap_one(coords[i], coords[j], app_key, mode)
                done += 1
                if progress_cb: progress_cb(done, total)
                time.sleep(throttle)
    return T


# =============================================================
# Unified dispatcher
# =============================================================
PROVIDERS_INFO = {
    "OSRM":  {"modes": ["driving"], "needs_key": False},
    "Kakao": {"modes": ["driving"], "needs_key": True,
              "key_label": "REST API Key (Kakao Developers)"},
    "TMAP":  {"modes": ["driving", "pedestrian", "transit"], "needs_key": True,
              "key_label": "APP KEY (SK Open API)"},
}


def fetch(provider, mode, coords, *, key=None, base_url=None, progress_cb=None):
    """공통 entrypoint."""
    if provider == "OSRM":
        return fetch_osrm_table(coords,
            base_url=base_url or DEFAULT_OSRM_URL,
            profile=mode, progress_cb=progress_cb)
    if provider == "Kakao":
        if not key: raise RuntimeError("Kakao REST API Key 가 필요합니다.")
        return fetch_kakao_table(coords, key, progress_cb=progress_cb)
    if provider == "TMAP":
        if not key: raise RuntimeError("TMAP APP KEY 가 필요합니다.")
        return fetch_tmap_table(coords, key, mode=mode, progress_cb=progress_cb)
    raise ValueError(f"unknown provider: {provider}")
