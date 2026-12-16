# Scripts

Pontos de entrada do experimento, na ordem de uso. Os scripts do cálculo da lâmina leem `config/config.yaml`; com `--config config/estudos/<estudo>.yaml`, os blocos `study` e `pivots` desse arquivo substituem os do `config.yaml`.

| Script | GEE? | O que faz |
|---|---|---|
| `select_pivots.py` | sim | baixa os pivôs ANA/Embrapa do recorte e tria candidatos (ciclo nítido no NDVI, passagens Landsat limpas) |
| `run_study.py` | só com `--extract` | extrai o cache, calcula o balanço hídrico e as lâminas por pivô; métricas ETc × ETa geeSEBAL |
| `make_figures.py` | não | figuras de cada estudo em `results/figures/<estudo>/` |
| `run_replay.py` | não | envia à bancada, por MQTT, uma rega (`--event K`) ou todas as regas de um pivô e grava os registros brutos |
| `evaluate_bench.py` | não | tabelas da avaliação da bancada em `results/metrics/` |
| `gee/escolher_area.js` | sim (Code Editor) | escolha visual da área de um novo estudo: ao clicar em um pivô, mostra a textura do solo e a curva de NDVI das passagens limpas da janela |

Novas áreas são testadas com `run_study.py --extract --no-geesebal` (o `_regas.csv` não depende do geeSEBAL); a validação com o geeSEBAL roda só na área escolhida.

```bash
pip install -e ".[dev]"
cp config/credentials.env.example config/credentials.env   # preencha GEE_PROJECT
earthengine authenticate
python scripts/select_pivots.py --config config/estudos/<estudo>.yaml
python scripts/run_study.py --config config/estudos/<estudo>.yaml --extract
```
