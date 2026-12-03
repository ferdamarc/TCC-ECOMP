"""Métricas da bancada a partir dos registros do envio (run_replay.py).

Por rega: erro entre os volumes prescrito e aplicado, duração da aplicação e latência de ida e
volta da confirmação, todas tiradas do registro do PC. No resumo: média, desvio padrão amostral,
coeficiente de variação, mínimo e máximo de cada métrica, e as taxas de confirmação e de
conclusão das regas.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import protocol

METRICS = ("volume_error_ml", "volume_error_pct", "duration_s", "ack_latency_ms", "attempts")


def run_rows(path: str | Path) -> list[dict]:
    """Uma linha por rega enviada na repetição registrada em path."""
    lines = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    run = lines[0]["run"]
    rows: dict[int, dict] = {}
    last_sent: dict[int, float] = {}
    for line in lines[1:]:
        if line["kind"] == "sent":
            event = line["event"]
            row = rows.setdefault(event, {
                "run": run, "event": event, "date": line["date"],
                "gross_depth_mm": json.loads(line["payload"])["gross_depth_mm"], "attempts": 0,
                "confirmed": False, "completed": False, "rejected_reason": None,
                "ack_latency_ms": np.nan, "prescribed_volume_l": np.nan,
                "applied_volume_l": np.nan, "duration_s": np.nan,
            })
            row["attempts"] += 1
            last_sent[event] = line["t_s"]
        elif line["kind"] == "received":
            try:
                msg = protocol.decode(line["topic"], line["payload"].encode("utf-8"))
            except ValueError:
                continue
            # Mensagens fora do protocolo, de outra repetição ou de rega ainda não enviada não contam.
            if msg.run != run or msg.event not in rows:
                continue
            row = rows[msg.event]
            if isinstance(msg, protocol.Ack):
                if msg.status == protocol.REJECTED:
                    row["rejected_reason"] = msg.reason
                elif np.isnan(row["ack_latency_ms"]):
                    # Ida e volta medida a partir do envio que recebeu a resposta.
                    row["ack_latency_ms"] = (line["t_s"] - last_sent[msg.event]) * 1000
                    row["confirmed"] = True
            elif not row["completed"]:
                row.update(completed=True, confirmed=True,
                           prescribed_volume_l=msg.prescribed_volume_l,
                           applied_volume_l=msg.applied_volume_l,
                           duration_s=msg.duration_ms / 1000)
    for row in rows.values():
        row["volume_error_ml"] = (row["applied_volume_l"] - row["prescribed_volume_l"]) * 1000
        row["volume_error_pct"] = row["volume_error_ml"] / 10 / row["prescribed_volume_l"]
    return list(rows.values())


def evaluate(paths) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tabela por rega e resumo das métricas para um conjunto de repetições."""
    per_run = pd.DataFrame([row for path in sorted(paths) for row in run_rows(path)])
    summary = []
    for metric in METRICS:
        values = per_run[metric].dropna().astype(float)
        mean, std = values.mean(), values.std(ddof=1)
        summary.append({"metric": metric, "n": len(values), "mean": mean, "std": std,
                        "cv": std / mean if mean else np.nan, "min": values.min(), "max": values.max()})
    for rate in ("confirmed", "completed"):
        summary.append({"metric": f"{rate}_rate", "n": len(per_run), "mean": per_run[rate].mean()})
    return per_run, pd.DataFrame(summary)
