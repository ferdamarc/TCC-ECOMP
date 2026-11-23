"""Mensagens do contrato MQTT/JSON entre o PC e a bancada (docs/others/contrato_mqtt.md).

JSON conforme a RFC 8259: UTF-8 e números finitos (sem NaN nem infinito).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass

TOPIC_ORDER = "irrigacao/bancada/ordem"
TOPIC_ACK = "irrigacao/bancada/confirmacao"
TOPIC_REPORT = "irrigacao/bancada/relatorio"

QOS_ORDER = 1
# A PubSubClient do firmware só publica em QoS 0, então a volta não passa disso.
QOS_FROM_BENCH = 0

ACCEPTED = "accepted"
REJECTED = "rejected"
REASONS = ("invalid_json", "invalid_field", "busy")


@dataclass(frozen=True)
class Ack:
    run: int | None
    event: int | None
    status: str
    reason: str | None = None


@dataclass(frozen=True)
class Report:
    run: int
    event: int
    area_m2: float
    prescribed_volume_l: float
    applied_volume_l: float
    duration_ms: int


def encode_order(run: int, event: int, gross_depth_mm: float) -> bytes:
    if run < 1 or event < 1:
        raise ValueError("run e event devem ser inteiros >= 1")
    if not (math.isfinite(gross_depth_mm) and gross_depth_mm > 0):
        raise ValueError("gross_depth_mm deve ser um número finito > 0")
    body = {"run": run, "event": event, "gross_depth_mm": gross_depth_mm}
    return json.dumps(body, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _is_int(v) -> bool:
    # bool é subclasse de int em Python, mas true/false não são inteiros no JSON.
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v) -> bool:
    return (_is_int(v) or isinstance(v, float)) and math.isfinite(v)


def decode(topic: str, payload: bytes) -> Ack | Report:
    """Lê uma mensagem da bancada; ValueError se ela não segue o contrato."""
    try:
        body = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"JSON inválido: {exc}") from exc
    if not isinstance(body, dict):
        raise ValueError("a mensagem deve ser um objeto JSON")

    if topic == TOPIC_ACK:
        run, event = body.get("run"), body.get("event")
        status, reason = body.get("status"), body.get("reason")
        if not all(v is None or _is_int(v) for v in (run, event)):
            raise ValueError("run e event devem ser inteiros ou null")
        if status == ACCEPTED and reason is None:
            return Ack(run, event, status)
        if status == REJECTED and reason in REASONS:
            return Ack(run, event, status, reason)
        raise ValueError(f"status/reason fora do contrato: {status!r}/{reason!r}")

    if topic == TOPIC_REPORT:
        ints = ("run", "event", "duration_ms")
        numbers = ("area_m2", "prescribed_volume_l", "applied_volume_l")
        if not all(_is_int(body.get(k)) for k in ints):
            raise ValueError(f"campos inteiros ausentes ou inválidos: {ints}")
        if not all(_is_number(body.get(k)) for k in numbers):
            raise ValueError(f"campos numéricos ausentes ou inválidos: {numbers}")
        return Report(**{k: body[k] for k in ints + numbers})

    raise ValueError(f"tópico fora do contrato: {topic}")
