# Utilização: do pivô no GEE à rega na bancada

Roteiro da demonstração completa do sistema, para gravar:
1. a escolha do pivô no Google Earth Engine (GEE);
2. o cálculo das regas;
3. a aplicação de uma rega na bancada;
4. a avaliação da rega aplicada.

Todos os comandos rodam no PowerShell, na raiz do repositório.

O exemplo usa o pivô **94141**, em Cristalina (GO), testado em 06/12/2026:
- ciclo de milho de inverno de 04/05 a 25/08/2024;
- 4 regas, de 112 a 116 mm;
- cerca de 7 minutos por rega na bancada.

Outro pivô pode ser usado com os mesmos passos (ver a seção 8).

| Etapa | Onde | Duração aproximada |
|---|---|---|
| 1. Escolha do pivô | Code Editor do GEE | 2 min |
| 2. Identificação do pivô | PowerShell | segundos |
| 3. Arquivo do estudo | VS Code | 1 min |
| 4. Cálculo das regas | PowerShell e GEE | 20 s |
| 5. Preparação da bancada | PowerShell | 2 min |
| 6. Rega na bancada | PowerShell e placa | 7 min |
| 7. Avaliação | PowerShell | segundos |

Use três terminais. No Windows Terminal, `Alt+Shift+D` divide a janela.
- **T1:** comandos.
- **T2:** monitor serial da placa.
- **T3:** mensagens MQTT.

## 0. Antes de gravar

- A placa deve estar montada e ligada ao computador pelo cabo USB.
- O computador e a placa devem estar na rede do celular, de 2,4 GHz.
- Faça um ensaio completo e depois a limpeza da seção 9, para a gravação começar do zero.

```powershell
cd <pasta do repositório>\TCC-ECOMP
```

Se o GEE pedir autenticação na etapa 4, rode uma vez:
```powershell
.venv\Scripts\earthengine authenticate
```

## 1. Escolha do pivô no GEE

1. Copie a ferramenta de escolha da área para a área de transferência:
   ```powershell
   Get-Content scripts\gee\escolher_area.js -Raw | Set-Clipboard
   ```
2. Abra o Code Editor (<https://code.earthengine.google.com>). Apague o conteúdo do editor e cole a ferramenta com `Ctrl+V`.
3. Este passo é opcional. Para o mapa abrir já sobre o pivô 94141, troque a penúltima linha:
   - de `Map.setCenter(-47.57, -16.42, 12);`
   - para `Map.setCenter(-47.4538, -16.2874, 14);`

   Sem a troca, o mapa abre sobre o pivô 93650, e o 94141 fica cerca de 19 km a nordeste.
4. Clique em **Run**. Mantenha a janela do estudo, de `2024-03-01` a `2024-12-01`.
5. Clique dentro do pivô. O painel da esquerda mostra:
   - a linha "Para o estudo: lat, lon = ...";
   - a textura do solo até 120 cm;
   - o NDVI das passagens limpas do Sentinel-2.

   No 94141, o NDVI fica baixo até meados de maio, sobe a cerca de 0,86 entre junho e julho e cai até o fim de agosto.
6. Anote a latitude e a longitude da linha "Para o estudo".

## 2. Identificação do pivô no levantamento da ANA

Os polígonos dos pivôs de Cristalina, do levantamento da ANA e da Embrapa, já estão em `data\external\pivos_ana\pivos_cristalina_2024.geojson`. São 4.542 polígonos, dos levantamentos de 1985 a 2019. O comando abaixo mostra os polígonos que contêm o ponto clicado:

```powershell
$lat = "-16.28741"; $lon = "-47.45384"      # valores da linha "Para o estudo"
$achar = @'
import json, sys
lat, lon, path = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
def inside(ring):
    pts = [(p[0], p[1]) for p in ring]
    hit = False
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit
feats = json.load(open(path, encoding="utf-8"))["features"]
found = sorted((f["properties"] for f in feats if inside(f["geometry"]["coordinates"][0])), key=lambda p: p["ANO"])
for p in found:
    print("pivot_id", p["pivot_id"], "| ano", p["ANO"], "|", round(p["HECTARES"]), "ha |", p["NM_MUNICIP"])
if not found:
    print("nenhum pivo do levantamento contem esse ponto")
'@
$achar | .venv\Scripts\python - $lat $lon data\external\pivos_ana\pivos_cristalina_2024.geojson
```

O mesmo pivô aparece uma vez em cada levantamento. Use o mais recente, de 2019:
```
pivot_id 7580 | ano 2000 | 70 ha | Cristalina
pivot_id 16625 | ano 2005 | 70 ha | Cristalina
pivot_id 28469 | ano 2010 | 70 ha | Cristalina
pivot_id 47263 | ano 2014 | 67 ha | Cristalina
pivot_id 69818 | ano 2017 | 70 ha | Cristalina
pivot_id 94141 | ano 2019 | 70 ha | Cristalina
```

## 3. Arquivo do estudo

```powershell
code config\estudos\demo_defesa.yaml
```

Conteúdo do arquivo:
```yaml
# Estudo da demonstração: pivô escolhido em scripts/gee/escolher_area.js
# (lat, lon = -16.28741, -47.45384), em Cristalina (GO).
# Substitui só os blocos study e pivots do config.yaml.
study:
  name: demo_defesa
  start: "2024-03-01"      # inclusivo
  end: "2024-12-01"        # exclusivo
  crop: maize

pivots:
  geojson: data/external/pivos_ana/pivos_cristalina_2024.geojson
  ids: ["94141"]
  bbox: [-47.9, -17.3, -47.3, -16.0]   # região do arquivo acima; só é usado se o arquivo não existir
```

A janela do arquivo deve ser a mesma da ferramenta do GEE.

## 4. Cálculo das regas

O comando busca no GEE:
- o NDVI do Sentinel-2;
- o clima do ERA5-Land;
- a elevação;
- o solo do SoilGrids.

Depois, calcula o balanço hídrico e as regas no computador.

```powershell
.venv\Scripts\python scripts\run_study.py --config config\estudos\demo_defesa.yaml --extract --no-geesebal
```

O `--no-geesebal` pula a validação com o geeSEBAL, que leva perto de uma hora e não muda as regas. A saída esperada termina assim:
```
pivot_id   planting    harvest   etc  p_ef  irr_gross  n_irrigations  deep_percolation  stress_days  volume_gross_m3
   94141 2024-05-04 2024-08-25 419.0   0.0      457.0              4               0.0            0         320561.7
```

As regas calculadas, numeradas como o programa de envio as numera. A duração na bancada é a lâmina dividida por 16, em minutos: 0,25 m² a 4 L/min.
```powershell
$i = 0
Import-Csv data\processed\demo_defesa\94141_regas.csv | ForEach-Object {
    $i++
    [pscustomobject]@{ rega = $i; data = $_.date; lamina_bruta_mm = $_.irr_gross; minutos = [math]::Round([double]$_.irr_gross / 16, 1) }
} | Format-Table
```
```
rega data       lamina_bruta_mm minutos
---- ----       --------------- -------
   1 2024-06-16 115.8               7,2
   2 2024-07-09 115.36              7,2
   3 2024-07-29 113.71              7,1
   4 2024-08-18 112.11                7
```

Figuras do pivô, de NDVI, Kc e balanço hídrico:
```powershell
.venv\Scripts\python scripts\make_figures.py --config config\estudos\demo_defesa.yaml
Invoke-Item results\figures\demo_defesa\ndvi_94141.png
Invoke-Item results\figures\demo_defesa\kc_94141.png
Invoke-Item results\figures\demo_defesa\balanco_94141.png
```

## 5. Preparação da bancada

**Broker e firewall.** Rode no PowerShell como administrador. Os dois ficam desligados fora dos experimentos.
```powershell
Start-Service mosquitto
Enable-NetFirewallRule -DisplayName "Mosquitto MQTT (TCC)"
```

**Rede e IP.** No T1:
```powershell
netsh wlan show interfaces                                                    # SSID: a rede do celular
ipconfig                                                                      # IPv4 do adaptador Wi-Fi
Select-String -Path hardware\firmware\include\secrets.h -Pattern MQTT_HOST   # deve ser o mesmo IPv4
Get-Service mosquitto                                                         # Status: Running
```

Se o IP mudou:
1. Atualize o `MQTT_HOST` em `hardware\firmware\include\secrets.h`.
2. Feche o monitor serial, se estiver aberto.
3. Grave a placa:
   ```powershell
   cd hardware\firmware; & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -t upload; cd ..\..
   ```

**Monitor serial.** No T2:
```powershell
cd hardware\firmware; & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" device monitor
```
- Aperte o botão RST da placa e espere a linha "MQTT conectado a <IP do computador>".
- O RST também apaga a memória da última rega. Sem ele, repetir o mesmo par de `--run` e `--event` faz a placa só reenviar o relatório antigo, sem acender os LEDs.
- O monitor fecha com `Ctrl+C`.

**Conexão.** No T1, deve aparecer uma linha ESTABLISHED com o IP da placa:
```powershell
netstat -an | findstr :1883
```

**Mensagens MQTT.** No T3:
```powershell
& "C:\Program Files\mosquitto\mosquitto_sub.exe" -h localhost -t "irrigacao/bancada/#" -v
```

## 6. Rega na bancada

No T1:
```powershell
.venv\Scripts\python scripts\run_replay.py --regas data\processed\demo_defesa\94141_regas.csv --event 1 --run 1 --t-rel 600
```

**Parâmetros**
- `--event 1` escolhe a rega 1, de 115,8 mm, que vira 28,95 L na bancada.
- `--run 1` é o número da repetição. O programa não sobrescreve registros: para repetir, use `--run 2`.
- `--t-rel 600` é o prazo do relatório, em segundos. O padrão, de 300 s, é menor que esta rega, de cerca de 434 s. Toda rega acima de 80 mm precisa dele.
- Com `--event 1`, os dois terminais mostram "rega 1/1", mas os números não significam o mesmo:
  - no T1, é a posição da rega e o total de regas enviadas;
  - no T2, é a repetição e a rega.

**O que aparece**
- **T3:**
  - a prescrição `{"run":1,"event":1,"gross_depth_mm":115.8}`;
  - a confirmação `{"run":1,"event":1,"status":"accepted"}`;
  - no fim, o relatório com os volumes prescrito e aplicado e a duração.
- **T2:** "rega 1/1: accepted" e, no fim, "rega 1/1 concluida: {...}".
- **LEDs:**
  - acendem em ordem: vermelho, amarelo, amarelo e verde;
  - cada um leva cerca de 1,8 min e aumenta o brilho conforme a sua faixa enche;
  - todos apagam no fim.
- **T1:**
  ```
  rega 1/1 (2024-06-16, 115.80 mm): completed
  fim da repetição 1: {'completed': 1, 'rejected': 0, 'not_confirmed': 0, 'no_report': 0}
  registro: ...\data\raw\replay\demo_defesa\94141\event_01\run_01.jsonl
  ```

## 7. Avaliação

```powershell
.venv\Scripts\python scripts\evaluate_bench.py --logs data\raw\replay\demo_defesa\94141\event_01 --out-dir data\processed\demo_defesa\bancada
```

- A tabela mostra o erro de volume (em mL e em %), a duração, a latência da confirmação e o número de tentativas.
- Nesta rega, o erro esperado é de cerca de 3 mL (0,01%) e a duração, de cerca de 434 s.
- Com uma só repetição, o desvio padrão e o coeficiente de variação ficam vazios (`NaN`).
- O `--out-dir` mantém as tabelas da demonstração fora de `results\metrics`, que guarda só os testes oficiais.

## 8. Escolher outro pivô

**Região.** O pivô precisa estar numa região com os polígonos já baixados:

| Região | Arquivo em `data\external\pivos_ana\` | Janela usada no TCC |
|---|---|---|
| Cristalina (GO) | `pivos_cristalina_2024.geojson` | 2024-03-01 a 2024-12-01 |
| Luís Eduardo Magalhães (BA) | `pivos_candidatos.geojson` | 2024-04-01 a 2024-11-01 |
| Lagoa Grande (MG) | `pivos_tucuiu.geojson` (só 2 pivôs) | 2025-03-15 a 2025-10-01 |

Em outra região, o `scripts\select_pivots.py` baixa os polígonos do serviço da ANA (SNIRH). Em 06/12/2026, esse serviço estava fora do ar (erro HTTP 500).

**Curva de NDVI.** Ela decide se o pivô serve. Dentro da janela, a curva precisa:
- começar baixa, com o solo exposto e o NDVI perto de 0,2;
- ficar baixa por pelo menos um mês antes de subir, porque o método põe o plantio 25 dias antes da subida;
- subir a um único pico e cair antes do fim da janela.

Se o `run_study.py` parar com "plantio estimado (...) antes do início dos dados", o ciclo começou cedo demais para a janela. Escolha outro pivô ou mude a janela no arquivo do estudo e na ferramenta do GEE.

**Pivôs de Cristalina testados em 06/12/2026, com a janela de 2024:**
- Funcionaram:
  - 94141, o deste roteiro;
  - 94122, com 5 regas de 112 a 116 mm e ciclo de 07/03 a 28/08/2024.
- Pararam pelo plantio antes da janela: 93724 e 93979.

## 9. Limpeza

Rode depois do ensaio e, se quiser, depois da gravação. O arquivo `config\estudos\demo_defesa.yaml` fica.
```powershell
Remove-Item -Recurse data\interim\demo_defesa, data\processed\demo_defesa, data\raw\replay\demo_defesa, results\figures\demo_defesa
Remove-Item results\metrics\resumo_demo_defesa.csv
```

Depois do ensaio, aperte também o RST da placa, para ela esquecer a última rega.

Para desligar o broker e o firewall no fim, rode no PowerShell como administrador:
```powershell
Disable-NetFirewallRule -DisplayName "Mosquitto MQTT (TCC)"
Stop-Service mosquitto
```

## Dicas para a gravação

- Os LEDs precisam de uma câmera à parte, apontada para a protoboard.
- Aumente a fonte do terminal com `Ctrl` e `+`.
- A rega leva cerca de 7 minutos. Na edição, ela pode ser acelerada, deixando à vista o primeiro LED, a troca de faixas e o fim.
