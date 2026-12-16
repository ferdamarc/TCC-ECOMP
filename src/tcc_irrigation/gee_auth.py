"""Inicialização do Earth Engine. Toda credencial vem de variáveis de ambiente."""
from __future__ import annotations

import os

import ee

from .settings import load_env, resolve_path


def initialize_gee() -> None:
    """Autentica no GEE usando (em ordem de precedência):

    1. service account com chave inline  (GEE_SERVICE_ACCOUNT + GEE_PRIVATE_KEY_JSON)
    2. service account com arquivo       (GEE_SERVICE_ACCOUNT + GEE_PRIVATE_KEY_FILE)
    3. credencial do usuário salva por `earthengine authenticate`
    """
    load_env()
    project = os.getenv("GEE_PROJECT")
    if not project:
        raise RuntimeError("GEE_PROJECT não definido. Configure config/credentials.env.")

    account = os.getenv("GEE_SERVICE_ACCOUNT")
    key_json = os.getenv("GEE_PRIVATE_KEY_JSON")
    key_file = os.getenv("GEE_PRIVATE_KEY_FILE")

    if account and key_json:
        credentials = ee.ServiceAccountCredentials(account, key_data=key_json)
    elif account and key_file:
        path = resolve_path(key_file)
        if not path.exists():
            raise FileNotFoundError(f"Chave da service account não encontrada: {path}")
        credentials = ee.ServiceAccountCredentials(account, key_file=str(path))
    else:
        credentials = "persistent"  # credencial do usuário; None faria o GEE não autenticar

    try:
        ee.Initialize(credentials, project=project)
    except ee.EEException as exc:
        if credentials == "persistent":
            raise RuntimeError(
                f"Falha ao inicializar o GEE com credencial de usuário no projeto {project!r}: {exc} "
                "Confira GEE_PROJECT (é o ID do projeto, não o nome) e, se preciso, rode "
                "`earthengine authenticate` ou configure uma service account."
            ) from exc
        raise
