"""Envio das regas calculadas de um pivô para a bancada (sistema embarcado).

Com --event K, envia só a rega K do arquivo, na hora (acionamento sob demanda). Sem --event,
envia todas as regas da safra em tempo acelerado. Cada chamada é uma repetição e grava o registro
bruto em <out-dir>/<estudo>/<pivô>/[event_<KK>/]run_<NN>.jsonl, sem sobrescrever repetições
anteriores. O contrato das mensagens está em docs/others/contrato_mqtt.md.

Exemplo (rega 13, repetição 1):
    python scripts/run_replay.py --regas data/processed/oeste_baiano_inverno_2024/32439_regas.csv --event 13 --run 1
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tcc_bench import replay  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--regas", required=True, type=Path, help="<pivô>_regas.csv gerado por run_study.py")
    p.add_argument("--run", required=True, type=int, help="número da repetição (>= 1)")
    p.add_argument("--event", type=int, help="envia só esta rega do arquivo, na hora")
    p.add_argument("--day-seconds", type=float, default=60.0, help="segundos reais por dia da safra")
    p.add_argument("--t-conf", type=float, default=5.0, help="prazo da confirmação, em s")
    p.add_argument("--t-rel", type=float, default=300.0, help="prazo do relatório após a confirmação, em s")
    p.add_argument("--attempts", type=int, default=3, help="tentativas por rega")
    p.add_argument("--broker", default="localhost:1883", help="host:porta do broker MQTT")
    p.add_argument("--out-dir", type=Path, default=ROOT / "data" / "raw" / "replay")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    if args.run < 1 or args.attempts < 1:
        p.error("--run e --attempts devem ser >= 1")
    study, pivot = args.regas.parent.name, args.regas.stem.removesuffix("_regas")
    log_dir = args.out_dir / study / pivot
    if args.event is not None:
        log_dir = log_dir / f"event_{args.event:02d}"
    log_path = log_dir / f"run_{args.run:02d}.jsonl"
    # Verificado antes de conectar, para uma falha de conexão não deixar um registro vazio.
    if log_path.exists():
        p.error(f"a repetição {args.run} já existe: {log_path}")

    irrigations = replay.load_irrigations(args.regas)
    if args.event is not None:
        try:
            irrigations = replay.select_event(irrigations, args.event)
        except ValueError as exc:
            p.error(str(exc))
    host, _, port = args.broker.rpartition(":")
    header = {"run": args.run, "event": args.event, "study": study, "pivot": pivot,
              "regas_csv": str(args.regas), "n_events": len(irrigations),
              "day_seconds": args.day_seconds, "t_conf_s": args.t_conf, "t_rel_s": args.t_rel,
              "attempts": args.attempts, "broker": args.broker}

    transport = replay.MqttTransport(host, int(port))
    try:
        with replay.EventLog(log_path, header) as events:
            outcomes = replay.run_replay(irrigations, args.run, transport, events,
                                         day_seconds=args.day_seconds, t_conf=args.t_conf,
                                         t_rel=args.t_rel, attempts=args.attempts)
    finally:
        transport.close()
    logging.info("fim da repetição %d: %s", args.run, outcomes)
    logging.info("registro: %s", log_path)


if __name__ == "__main__":
    main()
