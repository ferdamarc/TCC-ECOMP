import json
import math

import pytest

from tcc_bench import protocol
from tcc_bench.protocol import TOPIC_ACK, TOPIC_REPORT, Ack, Report


def test_order_matches_contract():
    body = json.loads(protocol.encode_order(1, 1, 59.19))
    assert body == {"run": 1, "event": 1, "gross_depth_mm": 59.19}


@pytest.mark.parametrize("run, event, depth", [
    (0, 1, 59.19), (1, 0, 59.19), (1, 1, 0.0), (1, 1, -1.0), (1, 1, math.nan), (1, 1, math.inf),
])
def test_order_rejects_values_outside_contract(run, event, depth):
    with pytest.raises(ValueError):
        protocol.encode_order(run, event, depth)


def test_decode_contract_examples():
    assert protocol.decode(TOPIC_ACK, b'{"run": 1, "event": 1, "status": "accepted"}') == Ack(1, 1, "accepted")
    assert protocol.decode(
        TOPIC_ACK, b'{"run": 1, "event": 1, "status": "rejected", "reason": "invalid_field"}'
    ) == Ack(1, 1, "rejected", "invalid_field")
    assert protocol.decode(
        TOPIC_ACK, b'{"run": null, "event": null, "status": "rejected", "reason": "invalid_json"}'
    ) == Ack(None, None, "rejected", "invalid_json")
    report = (b'{"run": 1, "event": 1, "area_m2": 0.25, "prescribed_volume_l": 14.798, '
              b'"applied_volume_l": 14.803, "duration_ms": 148210}')
    assert protocol.decode(TOPIC_REPORT, report) == Report(1, 1, 0.25, 14.798, 14.803, 148210)


@pytest.mark.parametrize("topic, payload", [
    (TOPIC_ACK, b"{oops"),
    (TOPIC_ACK, b"[1, 1]"),
    (TOPIC_ACK, b'{"run": 1, "event": 1, "status": "ok"}'),
    (TOPIC_ACK, b'{"run": 1, "event": 1, "status": "rejected"}'),
    (TOPIC_ACK, b'{"run": 1, "event": 1, "status": "accepted", "reason": "busy"}'),
    (TOPIC_ACK, b'{"run": true, "event": 1, "status": "accepted"}'),
    (TOPIC_REPORT, b'{"run": 1, "event": 1, "area_m2": 0.25, "prescribed_volume_l": 1.0, '
                   b'"applied_volume_l": 1.0}'),
    (TOPIC_REPORT, b'{"run": 1, "event": 1, "area_m2": 0.25, "prescribed_volume_l": 1.0, '
                   b'"applied_volume_l": 1.0, "duration_ms": 1.5}'),
    (TOPIC_REPORT, b'{"run": 1, "event": 1, "area_m2": 0.25, "prescribed_volume_l": 1.0, '
                   b'"applied_volume_l": NaN, "duration_ms": 1000}'),
    ("outro/topico", b'{"run": 1, "event": 1, "status": "accepted"}'),
])
def test_decode_rejects_messages_outside_contract(topic, payload):
    with pytest.raises(ValueError):
        protocol.decode(topic, payload)
