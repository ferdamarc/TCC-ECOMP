# Dados

**Os arquivos de dados não são versionados no Git.**

- `external/pivos_ana/` — pivôs centrais do levantamento ANA/Embrapa (GeoJSON baixado por `scripts/select_pivots.py`)
- `interim/<estudo>/<pivô>/` — cache das extrações do GEE (NDVI, ERA5-Land, geeSEBAL, metadados); `interim/selecao/<estudo>/` guarda a triagem dos pivôs
- `processed/<estudo>/` — balanço hídrico diário (`<pivô>_balanco.csv`) e regas (`<pivô>_regas.csv`) por pivô
- `raw/replay/<estudo>/<pivô>/` — registros brutos dos envios à bancada (`scripts/run_replay.py`)
