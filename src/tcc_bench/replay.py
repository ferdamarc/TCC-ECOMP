"""Replay acelerado das regas de um pivô na bancada, com as regras do PC do contrato (seção 3.2).

A rega k é publicada em t0 + (data_k - data_1) × day_seconds. Todo evento vai para um registro
JSON Lines. Os tempos vêm de time.perf_counter(): é monotônico e não muda com ajustes do relógio do
sistema. Não se usa time.monotonic() porque no Windows, até o Python 3.12, ele tem resolução de
15,6 ms, grossa demais para a latência.
"""
from __future__ import annotations

import csv
import json
import logging
import queue
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

import paho.mqtt.client as mqtt

from . import protocol

log = logging.getLogger(__name__)

OUTCOMES = ("completed", "rejected", "not_confirmed", "no_report")


@dataclass(frozen=True)
class Irrigation:
    event: int
    date: date
    gross_depth_mm: float


def load_irrigations(csv_path: str | Path) -> list[Irrigation]:
    """Lê o <pivô>_regas.csv do sistema 1; event é a posição da rega na safra, a partir de 1."""
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = sorted(csv.DictReader(f), key=lambda r: r["date"])
    return [Irrigation(i, date.fromisoformat(r["date"]), float(r["irr_gross"]))
            for i, r in enumerate(rows, start=1)]


def select_event(irrigations: list[Irrigation], event: int) -> list[Irrigation]:
    """Só a rega de posição event, para o acionamento sob demanda; ela sai na hora."""
    chosen = [irr for irr in irrigations if irr.event == event]
    if not chosen:
        raise ValueError(f"a rega {event} não existe; o arquivo tem {len(irrigations)} regas")
    return chosen


def schedule(irrigations: list[Irrigation], day_seconds: float) -> list[float]:
    """Instante de publicação de cada rega, em segundos desde o início do replay."""
    first = irrigations[0].date
    return [(irr.date - first).days * day_seconds for irr in irrigations]


class Transport(Protocol):
    def publish(self, topic: str, payload: bytes, qos: int) -> None: ...

    def get(self, timeout: float) -> tuple[str, bytes] | None:
        """Próxima mensagem recebida, ou None se nada chegar dentro do prazo."""


class MqttTransport:
    """Cliente MQTT 3.1.1 do PC, com CleanSession = 1 (contrato, seção 4)."""

    def __init__(self, host: str, port: int, client_id: str = "tcc-replay", timeout: float = 10.0):
        self._inbox: queue.Queue[tuple[str, bytes]] = queue.Queue()
        self._ready = threading.Event()
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
                                   clean_session=True, protocol=mqtt.MQTTv311)
        self._client.on_connect = self._on_connect
        self._client.on_subscribe = lambda *_: self._ready.set()
        self._client.on_message = lambda _c, _u, msg: self._inbox.put((msg.topic, msg.payload))
        self._client.connect(host, port)
        self._client.loop_start()
        if not self._ready.wait(timeout):
            self.close()
            raise ConnectionError(f"sem resposta do broker em {host}:{port}")

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            log.error("o broker recusou a conexão: %s", reason_code)
            return
        # Com CleanSession = 1 o broker esquece as assinaturas; elas são refeitas a cada conexão.
        client.subscribe([(protocol.TOPIC_ACK, protocol.QOS_FROM_BENCH),
                          (protocol.TOPIC_REPORT, protocol.QOS_FROM_BENCH)])

    def publish(self, topic: str, payload: bytes, qos: int) -> None:
        self._client.publish(topic, payload, qos=qos)

    def get(self, timeout: float) -> tuple[str, bytes] | None:
        try:
            return self._inbox.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()


class EventLog:
    """Registro bruto de uma repetição: uma linha JSON por evento, com t_s desde a abertura."""

    def __init__(self, path: str | Path, header: dict):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # O modo "x" falha se o arquivo já existe, para não apagar uma repetição gravada.
        self._file = open(path, "x", encoding="utf-8")
        self._t0 = time.perf_counter()
        self.write("header", started_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                   **header)

    def elapsed(self) -> float:
        return time.perf_counter() - self._t0

    def write(self, kind: str, **fields) -> None:
        line = {"t_s": round(self.elapsed(), 6), "kind": kind, **fields}
        self._file.write(json.dumps(line, ensure_ascii=False) + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()

    def __enter__(self) -> EventLog:
        return self

    def __exit__(self, *_) -> None:
        self.close()


def _text(payload: bytes) -> str:
    return payload.decode("utf-8", errors="replace")


def _next_message(transport: Transport, events: EventLog, deadline: float):
    """Próxima mensagem válida da bancada até o prazo (em t_s), ou None.

    Tudo o que chega vai para o registro como chegou, inclusive o que não segue o contrato.
    """
    while (remaining := deadline - events.elapsed()) > 0:
        item = transport.get(remaining)
        if item is None:
            return None
        topic, payload = item
        try:
            msg = protocol.decode(topic, payload)
        except ValueError as exc:
            events.write("received", topic=topic, payload=_text(payload), error=str(exc))
            continue
        events.write("received", topic=topic, payload=_text(payload))
        return msg
    return None


def _irrigate(irr: Irrigation, run: int, transport: Transport, events: EventLog,
              scheduled_s: float, t_conf: float, t_rel: float, attempts: int) -> str:
    key = (run, irr.event)
    payload = protocol.encode_order(run, irr.event, irr.gross_depth_mm)
    accepted = False
    for attempt in range(1, attempts + 1):
        # A nova tentativa reenvia a mesma chave; a bancada responde sem executar de novo.
        transport.publish(protocol.TOPIC_ORDER, payload, protocol.QOS_ORDER)
        events.write("sent", event=irr.event, attempt=attempt, date=irr.date.isoformat(),
                     scheduled_s=scheduled_s, payload=_text(payload))
        deadline = events.elapsed() + (t_rel if accepted else t_conf)
        while (msg := _next_message(transport, events, deadline)) is not None:
            if (msg.run, msg.event) != key:
                continue
            if isinstance(msg, protocol.Report):
                return "completed"
            if msg.status == protocol.REJECTED:
                return "rejected"
            if not accepted:
                accepted = True
                deadline = events.elapsed() + t_rel
        events.write("timeout", event=irr.event, attempt=attempt,
                     waiting="report" if accepted else "ack")
    events.write("gave_up", event=irr.event, waiting="report" if accepted else "ack")
    return "no_report" if accepted else "not_confirmed"


def run_replay(irrigations: list[Irrigation], run: int, transport: Transport, events: EventLog, *,
               day_seconds: float, t_conf: float, t_rel: float, attempts: int) -> dict[str, int]:
    """Executa uma repetição e devolve quantas regas terminaram em cada desfecho."""
    outcomes = dict.fromkeys(OUTCOMES, 0)
    for irr, at in zip(irrigations, schedule(irrigations, day_seconds)):
        # Até a hora da rega, só registra o que chegar atrasado da rega anterior.
        while _next_message(transport, events, at) is not None:
            pass
        result = _irrigate(irr, run, transport, events, at, t_conf, t_rel, attempts)
        outcomes[result] += 1
        log.info("rega %d/%d (%s, %.2f mm): %s", irr.event, len(irrigations), irr.date,
                 irr.gross_depth_mm, result)
    events.write("end", outcomes=outcomes)
    return outcomes
