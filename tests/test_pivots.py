"""Download dos pivôs: o serviço do SNIRH não pagina (ignora resultOffset e repete os registros)."""
import pytest

from tcc_irrigation import pivots


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def fake_service(n_ids, drop_last=False):
    """Imita o SNIRH: lista de IDs completa; feições só por objectIds, sempre limitadas a 1000 registros."""
    calls = []

    def get(url, params, timeout):
        calls.append(params)
        if params.get("returnIdsOnly"):
            return FakeResponse({"objectIdFieldName": "FID", "objectIds": list(range(n_ids))})
        ids = [int(i) for i in params["objectIds"].split(",")][:1000]
        if drop_last:
            ids = ids[:-1]
        return FakeResponse({"type": "FeatureCollection", "exceededTransferLimit": True, "features": [
            {"type": "Feature", "geometry": None, "properties": {"OBJECTID": i + 5000}} for i in ids]})

    return get, calls


def test_fetch_pivots_returns_each_pivot_once_beyond_server_limit(monkeypatch):
    get, calls = fake_service(1181)
    monkeypatch.setattr(pivots.requests, "get", get)
    fc = pivots.fetch_pivots((-46.0, -12.4, -45.6, -11.9))
    got = [f["properties"]["pivot_id"] for f in fc["features"]]
    assert len(got) == 1181
    assert len(set(got)) == 1181
    assert len(calls) == 1 + 6  # IDs + 6 lotes de até 200


def test_fetch_pivots_empty_bbox(monkeypatch):
    get, calls = fake_service(0)
    monkeypatch.setattr(pivots.requests, "get", get)
    assert pivots.fetch_pivots((0, 0, 1, 1))["features"] == []
    assert len(calls) == 1


def test_fetch_pivots_rejects_incomplete_batch(monkeypatch):
    get, _ = fake_service(10, drop_last=True)
    monkeypatch.setattr(pivots.requests, "get", get)
    with pytest.raises(RuntimeError, match="9 pivôs para 10"):
        pivots.fetch_pivots((0, 0, 1, 1))
