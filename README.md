# TCC-UNIFESP

**Sistema de Agricultura de Precisão para o Manejo Sustentável de Recursos Hídricos baseado em Imagens de Satélite**

Trabalho de Conclusão de Curso apresentado ao Instituto de Ciência e Tecnologia da Universidade Federal de São Paulo (UNIFESP) como requisito parcial para obtenção do título de Bacharel em Engenharia de Computação.

---

## Autor

**Fernando Daniel Marcelino**  
Bacharelado em Engenharia de Computação  
Universidade Federal de São Paulo - UNIFESP  
Instituto de Ciência e Tecnologia  
São José dos Campos, SP

**Orientadora:** Profa. Dra. Fernanda Quelho Rossi

---

## Sobre o Projeto

O projeto tem duas partes.

**1. Cálculo da lâmina de irrigação** (`src/tcc_irrigation/`): estima quanto irrigar em pivôs centrais usando apenas dados orbitais e de reanálise climática gratuitos, sem sensores em campo. O método segue a FAO-56 (Allen et al., 1998):

1. **NDVI do Sentinel-2** só nas passagens limpas (máscara Cloud Score+), interpolado entre as datas de passagem;
2. **estágios fenológicos** e **coeficiente de cultura (Kc)** derivados do NDVI escalonado;
3. **ETo Penman-Monteith** a partir do ERA5-Land;
4. **balanço hídrico diário da zona radicular** (FAO-56 cap. 8) com o solo do SoilGrids → lâmina líquida, lâmina bruta e volume de cada rega;
5. **validação** contra a evapotranspiração real do **geeSEBAL** (Landsat 8/9), adaptado à Landsat Collection 2.

**2. Sistema embarcado** (`src/tcc_bench/` e `hardware/`): uma bancada em escala com uma NodeMCU (ESP8266) recebe por MQTT, em mensagens JSON, a lâmina bruta de uma rega calculada, converte a lâmina em volume pela área da bancada, controla a aplicação pelo volume acumulado com vazão emulada e mostra o andamento numa barra de 4 LEDs. A placa confirma a ordem e relata o volume aplicado. O contrato das mensagens está em [docs/others/contrato_mqtt.md](docs/others/contrato_mqtt.md) e a montagem em [hardware/README.md](hardware/README.md).

Contribuições aos ODS 2 (Fome Zero e Agricultura Sustentável), 6 (Água Potável e Saneamento) e 12 (Consumo e Produção Responsáveis).

### Objetivo Geral

Desenvolver e avaliar um sistema de agricultura de precisão que estime a lâmina de irrigação de áreas agrícolas a partir de imagens de satélite e de dados climáticos e que execute automaticamente a aplicação dessa lâmina por meio de um sistema embarcado.

### Objetivos Específicos

1. Selecionar pivôs centrais irrigados a partir do levantamento ANA/Embrapa
2. Obter as séries de NDVI das passagens limpas do Sentinel-2, os dados climáticos do ERA5-Land e a textura do solo do SoilGrids
3. Estimar o Kc por sensoriamento remoto e calcular a ETo, a ETc, o balanço hídrico, as lâminas e os volumes
4. Adaptar o geeSEBAL à Landsat Collection 2 e validar a ETc pela comparação com a ETa
5. Definir o protocolo MQTT/JSON entre o PC e o sistema embarcado
6. Desenvolver o firmware do ESP8266 e montar a bancada em escala
7. Integrar os dois sistemas e executar na bancada, sob demanda, uma rega calculada
8. Avaliar o sistema embarcado pelo erro de volume, pela variação do tempo de aplicação e pela entrega e confirmação das mensagens

### Estudos

| Estudo | Local | Janela | Cultura | Pivô | Regas (lâmina bruta) |
|---|---|---|---|---|---|
| `oeste_baiano_inverno_2024` | Luís Eduardo Magalhães (BA) | 2024-04-01 a 2024-11-01 | milho | 32439 | 13, de 55 a 67 mm |
| `cristalina_2024` | Cristalina (GO) | 2024-03-01 a 2024-12-01 | milho | 93650 | 5, de 94 a 122 mm |
| `tucuiu` | Lagoa Grande (MG) | 2025-03-15 a 2025-10-01 | milho | 79545 | 7, de 66 a 71 mm |

O primeiro estudo está em `config/config.yaml`; os demais em `config/estudos/`.

---

## Estrutura do Repositório

```
TCC-UNIFESP/
├── config/            # config.yaml (parâmetros com fonte), estudos/ e credentials.env (GEE, não versionado)
├── data/              # não versionado: pivôs ANA, cache do GEE, balanço e regas, registros da bancada
├── docs/
│   ├── written/       # monografia (LaTeX, abnTeX2) e refs.bib
│   ├── presentations/ # apresentações Beamer
│   └── others/        # contrato MQTT/JSON entre o PC e a bancada
├── hardware/          # bancada e firmware do ESP8266 (PlatformIO)
├── results/           # figures/, metrics/
├── scripts/           # pontos de entrada (ver scripts/README.md); gee/ para o Code Editor do GEE
├── src/
│   ├── tcc_irrigation/
│   │   ├── eto.py, weather.py                 # ETo FAO-56 e ERA5-Land
│   │   ├── kc_ndvi.py, phenology.py           # Kc pelo NDVI e estágios da cultura
│   │   ├── soil.py, water_balance.py          # solo (SoilGrids/FAO-56 Tab. 19) e balanço hídrico
│   │   ├── geesebal/, sebal.py                # geeSEBAL adaptado à Landsat C2 e ETa nos pivôs
│   │   ├── pivots.py, extract.py, pipeline.py # pivôs ANA, cache do GEE, modelagem por pivô
│   │   └── metrics.py                         # métricas da validação
│   └── tcc_bench/                             # envio das regas por MQTT e avaliação da bancada
└── tests/             # pytest (inclui os exemplos numéricos da FAO-56)
```

---

## Começando

### Pré-requisitos

- **Python** 3.10 ou superior
- Projeto no **Google Cloud** com a Earth Engine API habilitada
- Para a bancada: **PlatformIO**, broker **Mosquitto** e uma NodeMCU ESP8266 (ver `hardware/README.md`)
- **LaTeX**: TeX Live, MiKTeX ou MacTeX (para a monografia)

### Instalação

```bash
git clone https://github.com/fernando-daniel98/TCC-UNIFESP.git
cd TCC-UNIFESP
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
cp config/credentials.env.example config/credentials.env   # preencha GEE_PROJECT
earthengine authenticate
```

### Fluxo de execução

```bash
# cálculo da lâmina (sem --config, usa o estudo do config.yaml)
python scripts/select_pivots.py --config config/estudos/<estudo>.yaml      # 1. triagem dos pivôs
python scripts/run_study.py --config config/estudos/<estudo>.yaml --extract # 2. extração, lâminas e validação
python scripts/make_figures.py                                             # 3. figuras

# bancada (com a placa conectada ao broker)
python scripts/run_replay.py --regas data/processed/<estudo>/<pivô>_regas.csv --event <K> --run <N>
python scripts/evaluate_bench.py --logs data/raw/replay/<estudo>/<pivô>/event_<KK>
```

Uma área nova pode ser escolhida no Code Editor do GEE com `scripts/gee/escolher_area.js`. Depois da extração, `run_study.py` e `make_figures.py` rodam só com o cache local; `--no-geesebal` pula a validação, que não muda as regas.

### Testes

```bash
pytest
```

### Compilando a Monografia

```bash
cd docs/written
latexmk -pdf monografia_EC.tex
```

---

## Status do Desenvolvimento

- [x] Implementação do método e testes contra a FAO-56
- [x] Adaptação do geeSEBAL à Landsat Collection 2
- [x] Estudos de três pivôs e validação contra o geeSEBAL
- [x] Protocolo MQTT/JSON, firmware do ESP8266 e bancada
- [x] Integração e avaliação da bancada
- [ ] Escrita final da monografia
- [ ] Preparação da defesa

---

## Contato

**Fernando Daniel Marcelino**  
LinkedIn:  [fernando-daniel](https://www.linkedin.com/in/fernando-daniel/)
GitHub: [@fernando-daniel98](https://github.com/fernando-daniel98)

**Orientadora**  
Profa. Dra. Fernanda Quelho Rossi  
UNIFESP - Instituto de Ciência e Tecnologia

---

## Agradecimentos

- Profa. Dra. Fernanda Quelho Rossi pela orientação
- UNIFESP - Instituto de Ciência e Tecnologia
- Equipe do geeSEBAL (et-brasil/UFRGS), cujo código (licença MIT) foi adaptado neste trabalho

---

## Citação

```bibtex
@mastersthesis{marcelino2026tcc,
  author  = {Fernando Daniel Marcelino},
  title   = {Sistema de Agricultura de Precisão para o Manejo Sustentável
             de Recursos Hídricos baseado em Imagens de Satélite},
  school  = {Universidade Federal de São Paulo},
  year    = {2026},
  address = {São José dos Campos, SP},
  type    = {Trabalho de Conclusão de Curso}
}
```

---

**Última atualização:** Novembro de 2026
