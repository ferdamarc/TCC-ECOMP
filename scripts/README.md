# Scripts

Pontos de entrada do experimento, na ordem de uso. Todos leem `config/config.yaml`; com `--config config/estudos/<estudo>.yaml`, os blocos `study` e `pivots` desse arquivo substituem os do `config.yaml`.

| Script | GEE? | O que faz |
|---|---|---|
| `select_pivots.py` | sim | baixa os pivôs ANA/Embrapa do recorte e tria candidatos (ciclo de inverno no NDVI, passagens Landsat limpas) |
| `run_study.py` | só com `--extract` | extrai o cache, calcula o balanço hídrico e as lâminas por pivô; métricas ETc × ETa geeSEBAL |
| `make_figures.py` | não | figuras em `results/figures/` |
| `gee/escolher_area.js` | sim (Code Editor) | escolha visual da área de um novo estudo: ao clicar em um pivô, mostra a textura do solo e a curva de NDVI das passagens limpas da janela |

Novas áreas são testadas com `run_study.py --extract --no-geesebal` (o `_regas.csv` não depende do geeSEBAL); a validação com o geeSEBAL roda só na área escolhida.

```bash
pip install -e ".[dev]"
cp config/credentials.env.example config/credentials.env   # preencha GEE_PROJECT
earthengine authenticate
python scripts/select_pivots.py
python scripts/run_study.py --extract
```
