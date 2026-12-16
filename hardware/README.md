# Hardware da bancada

Bancada em escala do sistema embarcado. Uma placa NodeMCU ESP-12E V2 (microcontrolador ESP8266)
recebe a prescrição de cada rega por MQTT, converte a lâmina em volume pela área da bancada,
controla a aplicação pelo volume acumulado com vazão emulada e mostra o andamento numa barra de
4 LEDs. O contrato das mensagens está em `docs/others/contrato_mqtt.md` e os datasheets do
ESP8266 em `docs/others/esp8266/`.

- `firmware/`: firmware da placa (PlatformIO).

## Parâmetros da bancada

Nenhum destes valores tem referência na literatura; são declarados e podem ser mudados em
`firmware/include/config.h`.

| Parâmetro | Valor | Observação |
|---|---|---|
| Área irrigada | 0,25 m² | volume (L) = lâmina bruta (mm) × área (m²) |
| Vazão nominal emulada | 4 L/min | regas do pivô 32439 entre 3,5 e 4,2 min |
| Passo do controle | 100 ms | ultrapassagem máxima da meta: Q·Δt ≈ 6,7 mL |
| Vazão emulada | constante, sem ruído | a duração da rega só varia com o passo do controle |

## Materiais

- NodeMCU ESP-12E V2 e cabo micro-USB de dados (alguns cabos só carregam);
- protoboard de 400 ou 830 furos;
- 4 LEDs de 5 mm: 1 vermelho, 2 amarelos, 1 verde;
- 4 resistores de 220 Ω (faixas vermelho, vermelho, marrom; ou vermelho, vermelho, preto, preto,
  marrom nos de 5 faixas);
- 5 jumpers macho-macho.

## Ligações

Cada LED vale 25% do volume prescrito da rega. O LED da faixa em curso aumenta o brilho conforme a
faixa enche, os anteriores ficam no máximo, e todos apagam ao fim da rega.

| Faixa do volume | LED | Pino da placa | GPIO |
|---|---|---|---|
| 0 a 25% | vermelho | D1 | 5 |
| 25 a 50% | amarelo | D2 | 4 |
| 50 a 75% | amarelo | D5 | 14 |
| 75 a 100% | verde | D6 | 12 |

Cada LED segue o mesmo caminho:

```
pino Dx ── resistor 220 Ω ── perna longa do LED (+) ── perna curta do LED (−) ── GND
```

Os pinos D1, D2, D5 e D6 têm PWM e não participam do modo de boot (GPIO 0, 2 e 15 são lidos na
partida); o D0 (GPIO16) não tem PWM. Fonte: documentação do núcleo Arduino para ESP8266
(<https://arduino-esp8266.readthedocs.io>, páginas *Reference* e *Boards*).

### Corrente nos pinos

O ESP8266EX fornece no máximo 12 mA por pino de entrada e saída (datasheet do ESP8266EX, versão
7.1, Tabela 5-1). Com 3,3 V e 220 Ω, a corrente é (3,3 V − V_LED) / 220 Ω. Mesmo com o LED de
menor tensão direta usual, perto de 1,6 V, ela fica em cerca de 7,7 mA, abaixo do limite. Vermelho
e amarelo, com cerca de 2 V, ficam perto de 6 mA. Um verde de alto brilho, com cerca de 3 V, fica
perto de 1,4 mA e acende mais fraco. Os valores de tensão dos LEDs são típicos; o datasheet de cada
LED dá o valor exato.

## Montagem passo a passo

Monte com o cabo USB desconectado.

1. **Placa na protoboard.** Encaixe a NodeMCU atravessando o canal central da protoboard, com as
   duas fileiras de pinos em lados opostos do canal, e pressione por igual. A V2 costuma deixar uma
   fileira de furos livre ao lado de cada pino. Se a placa cobrir todos os furos, pare: a
   montagem precisa ser revista. Cada furo livre está ligado ao pino da mesma coluna.
2. **GND.** Ligue um jumper do furo livre ao lado do pino GND que fica entre 3V3 e D5 até o trilho
   azul (−) da borda desse mesmo lado.
3. **LEDs.** Na área livre da protoboard depois do fim da placa, monte cada LED da tabela de
   ligações, na ordem vermelho (D1), amarelo (D2), amarelo (D5) e verde (D6):
   1. ligue um jumper do furo livre ao lado do pino até uma coluna livre (coluna A);
   2. coloque o resistor entre a coluna A e outra coluna livre (coluna B);
   3. coloque o LED com a perna longa na coluna B e a perna curta no trilho azul (−).

   Cada LED usa as suas próprias duas colunas. Deixe os LEDs em fila, na ordem da barra.
4. **Conferência antes de ligar o USB:** cada resistor liga duas colunas diferentes; nenhuma perna
   de um LED divide coluna com outro LED; todas as pernas curtas estão no trilho azul; o jumper do
   GND está no lugar.

## Firmware

1. Copie `firmware/include/secrets.h.example` para `firmware/include/secrets.h` (fora do git) e
   preencha o nome e a senha da rede Wi-Fi e o IP do PC que roda o broker. O ESP8266 só conecta em
   redes de 2,4 GHz.
2. Grave pela extensão PlatformIO do VS Code (botão *Upload*) ou, na pasta `firmware/`:
   `pio run -t upload`.
3. No monitor serial (115200 baud) a placa escreve "MQTT conectado a ..." quando entra no broker,
   e uma linha por ordem recebida e por rega concluída.

## Rede

A bancada usa uma rede Wi-Fi de 2,4 GHz separada da rede da casa, com a placa e o PC conectados a
ela. O Mosquitto roda no PC como serviço do Windows. Configuração feita uma vez, no PowerShell
como administrador:

```powershell
Add-Content -Path "C:\Program Files\mosquitto\mosquitto.conf" -Value "`r`nlistener 1883`r`nallow_anonymous true"
Restart-Service mosquitto
New-NetFirewallRule -DisplayName "Mosquitto MQTT (TCC)" -Direction Inbound -Protocol TCP -LocalPort 1883 -RemoteAddress LocalSubnet -Action Allow -Profile Any
```

A regra libera a porta só para aparelhos da rede local. Para desligá-la fora dos experimentos:
`Disable-NetFirewallRule -DisplayName "Mosquitto MQTT (TCC)"` (e `Enable-NetFirewallRule` para
religar). Para desfazer tudo:

```powershell
Remove-NetFirewallRule -DisplayName "Mosquitto MQTT (TCC)"
$f = "C:\Program Files\mosquitto\mosquitto.conf"
(Get-Content $f) | Where-Object { $_ -notin 'listener 1883','allow_anonymous true' } | Set-Content $f
Restart-Service mosquitto
```

Se o IP do PC mudar (por exemplo, ao religar o roteador), atualize `secrets.h` e grave de novo.

## Teste

Com a placa conectada ao broker, envie uma rega curta. A lâmina de 8 mm vira 2 L na bancada e dura
30 s:

```powershell
'{"run":99,"event":1,"gross_depth_mm":8}' | & "C:\Program Files\mosquitto\mosquitto_pub.exe" -h localhost -q 1 -t irrigacao/bancada/ordem -s
```

A barra deve encher na ordem vermelho, amarelo, amarelo, verde, cerca de 7,5 s por LED, e apagar
ao fim. Se o par (`run`, `event`) for o da última rega concluída, a placa só reenvia o relatório,
sem executar de novo (contrato, seção 3.1): para repetir o teste, mude o valor de `event`.
