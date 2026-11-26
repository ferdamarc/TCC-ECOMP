# Configurações

- `config.yaml` — parâmetros do método (sensores, cultura, solo, irrigação) e o estudo piloto (pivôs, período, cultura). Cada valor indica a fonte na literatura; os marcados como **SEM VALOR CANÔNICO** não têm valor fixado pela literatura e são declarados no arquivo.
- `estudos/<estudo>.yaml` — blocos `study` e `pivots` de outro estudo, sobrepostos ao `config.yaml` com `--config`; os parâmetros do método continuam no `config.yaml`.
- `credentials.env.example` — modelo das variáveis do Google Earth Engine. Copie para `credentials.env` (não versionado) e preencha `GEE_PROJECT`.
