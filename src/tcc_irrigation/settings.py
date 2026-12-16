"""Carrega credenciais (variáveis de ambiente) e parâmetros do estudo (config.yaml)."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"


def load_env() -> None:
    """Lê config/credentials.env e, depois, .env. Variáveis já definidas no ambiente vencem."""
    for path in (CONFIG_DIR / "credentials.env", ROOT / ".env"):
        if path.exists():
            load_dotenv(path, override=False)


def resolve_path(value: str | os.PathLike) -> Path:
    """Caminhos relativos são resolvidos a partir da raiz do repositório."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def load_config(path: str | os.PathLike | None = None) -> dict:
    """config.yaml; com `path` (arquivo de um estudo), os blocos desse arquivo substituem os de
    mesmo nome, e os parâmetros do método continuam vindo só do config.yaml."""
    with open(CONFIG_DIR / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if path:
        with open(resolve_path(path), encoding="utf-8") as f:
            cfg.update(yaml.safe_load(f))
    return cfg
