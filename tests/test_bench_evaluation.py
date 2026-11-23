import json

import numpy as np
import pytest

from tcc_bench.evaluation import evaluate, run_rows

ORDER = '{"run":%d,"event":13,"gross_depth_mm":66.9}'
ACK = '{"run":%d,"event":13,"status":"accepted"}'
REPORT = ('{"run":%d,"event":13,"area_m2":0.25,"prescribed_volume_l":16.725,'
          '"applied_volume_l":16.7267,"duration_ms":250900}')


def _write_log(path, run, lines):
    header = {"t_s": 0.0, "kind": "header", "run": run}
    path.write_text("\n".join(json.dumps(line) for line in [header, *lines]) + "\n", encoding="utf-8")
    return path


def _sent(t, run, attempt):
    return {"t_s": t, "kind": "sent", "event": 13, "attempt": attempt, "date": "2024-09-25",
            "scheduled_s": 0, "payload": ORDER % run}


def _received(t, topic, payload):
    return {"t_s": t, "kind": "received", "topic": f"irrigacao/bancada/{topic}", "payload": payload}


def test_run_rows_after_a_retry(tmp_path):
    log = _write_log(tmp_path / "run_01.jsonl", 1, [
        _sent(0.0, 1, 1),
        {"t_s": 5.0, "kind": "timeout", "event": 13, "attempt": 1, "waiting": "ack"},
        _sent(5.0, 1, 2),
        _received(5.1, "confirmacao", ACK % 1),
        _received(256.0, "relatorio", REPORT % 1),
        _received(256.1, "relatorio", REPORT % 1),
    ])
    [row] = run_rows(log)
    assert row["attempts"] == 2 and row["confirmed"] and row["completed"]
    # A latência conta a partir do envio que recebeu a confirmação, não do primeiro.
    assert row["ack_latency_ms"] == pytest.approx(100.0)
    assert row["volume_error_ml"] == pytest.approx(1.7)
    assert row["volume_error_pct"] == pytest.approx(1.7 / 16725 * 100)
    assert row["duration_s"] == pytest.approx(250.9)


def test_messages_from_another_run_are_ignored(tmp_path):
    log = _write_log(tmp_path / "run_02.jsonl", 2, [
        _received(0.0, "relatorio", REPORT % 1),
        _sent(0.1, 2, 1),
        _received(0.2, "confirmacao", '{oops'),
    ])
    [row] = run_rows(log)
    assert not row["confirmed"] and not row["completed"]
    assert np.isnan(row["volume_error_ml"])


def test_summary_and_rates(tmp_path):
    ok = _write_log(tmp_path / "run_01.jsonl", 1, [
        _sent(0.0, 1, 1), _received(0.05, "confirmacao", ACK % 1), _received(251.0, "relatorio", REPORT % 1),
    ])
    lost = _write_log(tmp_path / "run_02.jsonl", 2, [_sent(0.0, 2, 1), _sent(5.0, 2, 2), _sent(10.0, 2, 3)])
    per_run, summary = evaluate([ok, lost])
    assert len(per_run) == 2
    stats = summary.set_index("metric")
    assert stats.loc["duration_s", "n"] == 1 and stats.loc["duration_s", "mean"] == pytest.approx(250.9)
    assert stats.loc["attempts", "mean"] == pytest.approx(2.0)
    assert stats.loc["confirmed_rate", "mean"] == pytest.approx(0.5)
    assert stats.loc["completed_rate", "mean"] == pytest.approx(0.5)
