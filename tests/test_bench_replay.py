import json
from collections import deque
from datetime import date

import pytest

from tcc_bench.protocol import TOPIC_ACK, TOPIC_REPORT
from tcc_bench.replay import EventLog, Irrigation, load_irrigations, run_replay, schedule, select_event

IRRIGATIONS = [
    Irrigation(1, date(2024, 6, 7), 59.19),
    Irrigation(2, date(2024, 6, 20), 64.82),
    Irrigation(3, date(2024, 7, 1), 63.02),
]


def _dumps(body: dict) -> bytes:
    return json.dumps(body).encode("utf-8")


class FakeBench:
    """Bancada instantânea que segue as regras do contrato (seção 3.1) e pode perder mensagens."""

    def __init__(self, drop_orders=0, drop_reports=0, reject=None, duplicate_reports=False):
        self.drop_orders = drop_orders
        self.drop_reports = drop_reports
        self.reject = reject
        self.duplicate_reports = duplicate_reports
        self.executions = 0
        self.last_key = None
        self.last_report = None

    def handle(self, payload: bytes) -> list[tuple[str, bytes]]:
        if self.drop_orders:
            self.drop_orders -= 1
            return []
        order = json.loads(payload)
        key = {"run": order["run"], "event": order["event"]}
        if self.reject:
            return [(TOPIC_ACK, _dumps({**key, "status": "rejected", "reason": self.reject}))]
        if (order["run"], order["event"]) == self.last_key:
            return [(TOPIC_REPORT, self.last_report)]
        self.executions += 1
        volume = order["gross_depth_mm"] * 0.25
        report = _dumps({**key, "area_m2": 0.25, "prescribed_volume_l": volume,
                         "applied_volume_l": volume, "duration_ms": 1000})
        self.last_key, self.last_report = (order["run"], order["event"]), report
        out = [(TOPIC_ACK, _dumps({**key, "status": "accepted"}))]
        if self.drop_reports:
            self.drop_reports -= 1
        else:
            out += [(TOPIC_REPORT, report)] * (2 if self.duplicate_reports else 1)
        return out


class FakeTransport:
    """Entrega as respostas da bancada na hora; inbox vazia equivale a prazo esgotado."""

    def __init__(self, bench: FakeBench):
        self.bench = bench
        self.inbox = deque()
        self.sent = []

    def publish(self, topic, payload, qos):
        self.sent.append((topic, payload, qos))
        self.inbox.extend(self.bench.handle(payload))

    def get(self, timeout):
        return self.inbox.popleft() if self.inbox else None


def _replay(tmp_path, bench, transport=None, attempts=3):
    transport = transport or FakeTransport(bench)
    path = tmp_path / "run_01.jsonl"
    with EventLog(path, {"run": 1}) as events:
        outcomes = run_replay(IRRIGATIONS, 1, transport, events, day_seconds=0,
                              t_conf=0.05, t_rel=0.05, attempts=attempts)
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return outcomes, transport, lines


def _sent(lines, event):
    return [line for line in lines if line["kind"] == "sent" and line["event"] == event]


def test_schedule_follows_dates():
    assert schedule(IRRIGATIONS, day_seconds=60) == [0, 13 * 60, 24 * 60]


def test_load_irrigations_numbers_events_by_date(tmp_path):
    csv = tmp_path / "32439_regas.csv"
    csv.write_text("date,irr_net,irr_gross\n2024-06-20,55.1,64.82\n2024-06-07,50.31,59.19\n")
    assert load_irrigations(csv) == [Irrigation(1, date(2024, 6, 7), 59.19),
                                     Irrigation(2, date(2024, 6, 20), 64.82)]


def test_select_event_keeps_only_that_irrigation():
    assert select_event(IRRIGATIONS, 3) == [IRRIGATIONS[2]]
    with pytest.raises(ValueError):
        select_event(IRRIGATIONS, 4)


def test_single_event_is_sent_at_once_with_its_own_key(tmp_path):
    transport = FakeTransport(FakeBench())
    path = tmp_path / "run_01.jsonl"
    with EventLog(path, {"run": 1}) as events:
        outcomes = run_replay(select_event(IRRIGATIONS, 3), 1, transport, events, day_seconds=60,
                              t_conf=0.05, t_rel=0.05, attempts=3)
    assert outcomes["completed"] == 1
    assert json.loads(transport.sent[0][1])["event"] == 3
    sent = next(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                if json.loads(line)["kind"] == "sent")
    assert sent["scheduled_s"] == 0


def test_happy_path(tmp_path):
    outcomes, transport, lines = _replay(tmp_path, FakeBench())
    assert outcomes["completed"] == 3
    assert len(transport.sent) == 3
    assert all(qos == 1 for _, _, qos in transport.sent)
    assert lines[0]["kind"] == "header" and lines[-1]["kind"] == "end"


def test_lost_order_is_retried_with_same_key(tmp_path):
    outcomes, _, lines = _replay(tmp_path, FakeBench(drop_orders=1))
    assert outcomes["completed"] == 3
    sent = _sent(lines, 1)
    assert [s["attempt"] for s in sent] == [1, 2]
    assert sent[0]["payload"] == sent[1]["payload"]


def test_order_lost_in_every_attempt_moves_on(tmp_path):
    outcomes, _, lines = _replay(tmp_path, FakeBench(drop_orders=3), attempts=3)
    assert outcomes == {"completed": 2, "rejected": 0, "not_confirmed": 1, "no_report": 0}
    assert {"kind": "gave_up", "event": 1, "waiting": "ack"}.items() <= next(
        line for line in lines if line["kind"] == "gave_up").items()


def test_lost_report_is_resent_without_new_execution(tmp_path):
    bench = FakeBench(drop_reports=1)
    outcomes, _, lines = _replay(tmp_path, bench)
    assert outcomes["completed"] == 3
    assert bench.executions == 3
    assert len(_sent(lines, 1)) == 2


def test_rejected_order_is_not_retried(tmp_path):
    outcomes, transport, _ = _replay(tmp_path, FakeBench(reject="busy"))
    assert outcomes["rejected"] == 3
    assert len(transport.sent) == 3


def test_stray_and_invalid_messages_do_not_change_state(tmp_path):
    transport = FakeTransport(FakeBench(duplicate_reports=True))
    transport.inbox.append((TOPIC_ACK, b"{oops"))
    outcomes, _, lines = _replay(tmp_path, None, transport=transport)
    assert outcomes["completed"] == 3
    assert any("error" in line for line in lines if line["kind"] == "received")


def test_event_log_never_overwrites(tmp_path):
    path = tmp_path / "run_01.jsonl"
    EventLog(path, {"run": 1}).close()
    with pytest.raises(FileExistsError):
        EventLog(path, {"run": 1})
