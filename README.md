# TCC-UNIFESP

**Estimativa da Lâmina de Irrigação por Sensoriamento Remoto e Dados Climáticos no Google Earth Engine**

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

O projeto estima **quanto irrigar** em pivôs centrais usando **apenas dados orbitais e de reanálise climática gratuitos**, sem sensores em campo. O método segue a FAO-56 (Allen et al., 1998):

1. **NDVI do Sentinel-2** só nas passagens limpas (máscara Cloud Score+), interpolado entre as datas de passagem;
2. **estágios fenológicos** e **coeficiente de cultura (Kc)** derivados do NDVI escalonado;
3. **ETo Penman-Monteith** a partir do ERA5-Land;
4. **balanço hídrico diário da zona radicular** (FAO-56 cap. 8) → lâmina líquida, lâmina bruta e volume;
5. **validação independente** contra a evapotranspiração real do **geeSEBAL** (Landsat 8/9), portado para a Landsat Collection 2.

Toda decisão metodológica está ligada à literatura em [docs/others/decisoes_metodologicas.md](docs/others/decisoes_metodologicas.md).

Contribuições aos ODS 2 (Fome Zero e Agricultura Sustentável), 6 (Água Potável e Saneamento) e 12 (Consumo e Produção Responsáveis).

### Objetivos Específicos

1. Selecionar pivôs centrais e uma safra de inverno irrigada no oeste baiano a partir do levantamento ANA/Embrapa
2. Extrair séries de NDVI das passagens limpas (Sentinel-2) e obter ETo e chuva (ERA5-Land)
3. Estimar o Kc por sensoriamento remoto e calcular ETc, balanço hídrico, lâminas e volumes
4. Validar a ETc contra a ETa do geeSEBAL

---

## Estrutura do Repositório

```
TCC-UNIFESP/
├── config/            # config.yaml (parâmetros com fonte) e credentials.env (GEE, não versionado)
├── data/              # não versionado: external/ (pivôs ANA), interim/ (cache GEE), processed/
├── docs/
│   ├── written/       # monografia (LaTeX, abnTeX2) e refs.bib
│   ├── presentations/ # apresentações Beamer
│   └── others/        # revisão da literatura e matriz de decisões metodológicas
├── notebooks/         # análises exploratórias
├── results/           # figures/, metrics/
├── scripts/           # pontos de entrada (ver scripts/README.md)
├── src/tcc_irrigation/
│   ├── eto.py, weather.py                 # ETo FAO-56 e ERA5-Land
│   ├── kc_ndvi.py, phenology.py           # Kc pelo NDVI e estágios da cultura
│   ├── soil.py, water_balance.py          # solo (SoilGrids/FAO-56 Tab. 19) e balanço hídrico
│   ├── geesebal/, sebal.py                # geeSEBAL portado para Landsat C2 e ETa nos pivôs
│   ├── pivots.py, extract.py, pipeline.py # pivôs ANA, cache do GEE, modelagem por pivô
│   └── metrics.py                         # métricas da validação
└── tests/             # pytest (inclui os exemplos numéricos da FAO-56)
```

---

## Começando

### Pré-requisitos

- **Python** 3.10 ou superior
- Projeto no **Google Cloud** com a Earth Engine API habilitada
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
python scripts/select_pivots.py            # 1. triagem dos pivôs → preencher pivots.ids no config
python scripts/run_study.py --extract      # 2. extrai do GEE (inclui geeSEBAL), calcula as lâminas e valida
python scripts/make_figures.py             # 3. figuras para a monografia
```

Depois da extração, `run_study.py` e `make_figures.py` rodam só com o cache local, sem GEE.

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

- [x] Revisão da literatura e redefinição do método (sem IoT)
- [x] Implementação do método e testes contra a FAO-56
- [x] Portagem do geeSEBAL para Landsat Collection 2
- [ ] Seleção dos pivôs e da safra
- [ ] Extração GEE e validação contra geeSEBAL
- [ ] Figuras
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
- Equipe do geeSEBAL (et-brasil/UFRGS), cujo código (licença MIT) foi portado neste trabalho

---

## Citação

```bibtex
@mastersthesis{marcelino2026tcc,
  author  = {Fernando Daniel Marcelino},
  title   = {Estimativa da Lâmina de Irrigação por Sensoriamento Remoto
             e Dados Climáticos no Google Earth Engine},
  school  = {Universidade Federal de São Paulo},
  year    = {2026},
  address = {São José dos Campos, SP},
  type    = {Trabalho de Conclusão de Curso}
}
```

---

**Última atualização:** Outubro de 2026
