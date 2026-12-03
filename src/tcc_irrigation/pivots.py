"""Pivôs centrais do levantamento da ANA e da Embrapa, baixados do serviço público do SNIRH."""
from __future__ import annotations

import json
from pathlib import Path

import requests

ANA_PIVOTS_URL = ("https://www.snirh.gov.br/arcgis/rest/services/SPR/"
                  "Irrigada_por_Pivos_Mapiados/FeatureServer/0/query")
CHUNK_SIZE = 200  # IDs por requisição; abaixo do maxRecordCount (1000) do serviço


def fetch_pivots(bbox: tuple[float, float, float, float], timeout: int = 120) -> dict:
    """Baixa como GeoJSON (EPSG:4326) os pivôs que intersectam bbox = (lon_min, lat_min, lon_max, lat_max).

    O serviço não suporta paginação (supportsPagination = false): ignora resultOffset e sempre
    devolve os mesmos 1000 registros. Por isso busca primeiro os IDs e depois as feições em lotes.
    """
    spatial = {
        "geometry": ",".join(map(str, bbox)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
    }
    resp = requests.get(ANA_PIVOTS_URL, params={"where": "1=1", **spatial, "returnIdsOnly": "true", "f": "json"},
                        timeout=timeout)
    resp.raise_for_status()
    ids = resp.json()["objectIds"] or []

    features = []
    for i in range(0, len(ids), CHUNK_SIZE):
        chunk = ids[i:i + CHUNK_SIZE]
        resp = requests.get(ANA_PIVOTS_URL, params={"objectIds": ",".join(map(str, chunk)), "outSR": 4326,
                                                    "outFields": "*", "f": "geojson"}, timeout=timeout)
        resp.raise_for_status()
        page = resp.json().get("features", [])
        if len(page) != len(chunk):
            raise RuntimeError(f"serviço devolveu {len(page)} pivôs para {len(chunk)} IDs pedidos")
        features.extend(page)
    for f in features:
        f["properties"]["pivot_id"] = str(f["properties"]["OBJECTID"])
    return {"type": "FeatureCollection", "features": features}


def save_geojson(fc: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    return path


def load_pivots(path: str | Path, ids: list[str] | None = None) -> dict[str, dict]:
    """{pivot_id: feição GeoJSON}, opcionalmente restrito a `ids`."""
    fc = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {str(f["properties"]["pivot_id"]): f for f in fc["features"]}
    if ids:
        missing = set(map(str, ids)) - out.keys()
        if missing:
            raise KeyError(f"pivôs não encontrados em {path}: {sorted(missing)}")
        out = {i: out[str(i)] for i in ids}
    return out
