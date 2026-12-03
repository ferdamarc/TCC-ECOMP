# Contrato MQTT/JSON entre o PC e a bancada

Etapa E1 do sistema embarcado (ver `plano_sistema_embarcado.md`). Aprovado pelo autor em 2026-11-21.

O PC publica a prescrição de cada rega; o microcontrolador da bancada (ESP8266, placa NodeMCU
ESP-12E V2) confirma o recebimento, converte a lâmina em volume pela área da bancada, executa a
rega e publica o relatório do volume aplicado. O contrato segue o MQTT 3.1.1 e vale para qualquer
cliente dessa versão.

## 1. Tópicos

| Tópico | Sentido | Mensagem | QoS | Retain |
|---|---|---|---|---|
| `irrigacao/bancada/ordem` | PC → bancada | prescrição | 1 | não |
| `irrigacao/bancada/confirmacao` | bancada → PC | confirmação | 0 | não |
| `irrigacao/bancada/relatorio` | bancada → PC | relatório do volume aplicado | 0 | não |

- Nomes em ASCII, sem `/` no início e sem `$`, prefixo reservado ao broker (OASIS, 2014, §4.7).
- A volta usa QoS 0 porque a PubSubClient, biblioteca MQTT do firmware, só publica nesse nível.
  O PC assina esses tópicos em QoS 0; o broker entrega no menor QoS entre a publicação e a
  assinatura (§3.8.4).
- `retain` é falso em todos: uma mensagem retida é entregue a cada nova assinatura (§3.3.1.3), e a
  bancada receberia a última ordem a cada reconexão.

## 2. Mensagens

Todas são objetos JSON codificados em UTF-8 (RFC 8259, §8.1), sem nomes repetidos (§4). Números
seguem o §6 da RFC 8259, que não admite NaN nem infinito. "Inteiro" significa número JSON sem
parte fracionária.

### 2.1 Prescrição (`irrigacao/bancada/ordem`)

```json
{"run": 1, "event": 1, "gross_depth_mm": 59.19}
```

| Campo | Tipo | Unidade | Regra |
|---|---|---|---|
| `run` | inteiro | — | ≥ 1; número da repetição do replay |
| `event` | inteiro | — | ≥ 1; posição da rega na safra (linha do `<pivô>_regas.csv`) |
| `gross_depth_mm` | número | mm | > 0; lâmina bruta da rega (coluna `irr_gross`) |

O par (`run`, `event`) é a chave da rega. A ordem leva a lâmina, e não o volume, porque a
conversão é feita pela bancada com a área gravada no firmware.

### 2.2 Confirmação (`irrigacao/bancada/confirmacao`)

```json
{"run": 1, "event": 1, "status": "accepted"}
{"run": 1, "event": 1, "status": "rejected", "reason": "invalid_field"}
{"run": null, "event": null, "status": "rejected", "reason": "invalid_json"}
```

| Campo | Tipo | Regra |
|---|---|---|
| `run`, `event` | inteiro ou `null` | copiados da ordem; `null` quando não puderam ser lidos |
| `status` | texto | `"accepted"` ou `"rejected"` |
| `reason` | texto | só quando `"rejected"`: `"invalid_json"`, `"invalid_field"` ou `"busy"` |

### 2.3 Relatório (`irrigacao/bancada/relatorio`)

Exemplo com área ilustrativa de 0,25 m² (a área real é definida na etapa E4):

```json
{"run": 1, "event": 1, "area_m2": 0.25, "prescribed_volume_l": 14.798, "applied_volume_l": 14.803, "duration_ms": 148210}
```

| Campo | Tipo | Unidade | Regra |
|---|---|---|---|
| `run`, `event` | inteiro | — | chave da rega executada |
| `area_m2` | número | m² | área da bancada gravada no firmware |
| `prescribed_volume_l` | número | L | `gross_depth_mm × area_m2` (1 mm = 1 L/m²) |
| `applied_volume_l` | número | L | V = Σ Q·Δt ao fim da rega |
| `duration_ms` | inteiro | ms | do início ao fim da aplicação, pelo relógio da bancada |

Com `area_m2` no relatório, o PC confere de forma independente que a bancada leu a lâmina certa. O
relatório tem cerca de 130 bytes de conteúdo e cabe no buffer padrão de 256 bytes da PubSubClient.

## 3. Mensagens duplicadas ou perdidas

O QoS 1 entrega a mensagem pelo menos uma vez e admite duplicatas (§4.3.2); o QoS 0 entrega no
máximo uma vez e admite perdas (§4.3.1). O PUBACK confirma só a entrega ao broker, não a execução
da rega, por isso a confirmação fica na aplicação, nas pontas da comunicação (Saltzer; Reed;
Clark, 1984).

### 3.1 Bancada, ao receber uma ordem com a chave K

1. JSON inválido ou campo fora da regra: publica `"rejected"` com o motivo.
2. K é a rega em execução: reenvia `"accepted"`, sem reiniciar a rega.
3. K é a última rega concluída: reenvia o relatório dela, sem executar de novo.
4. K é nova e há rega em execução: publica `"rejected"` com o motivo `"busy"`.
5. K é nova e a bancada está ociosa: publica `"accepted"`, executa a rega e publica o relatório.

A bancada guarda em RAM apenas a chave em execução e a última concluída, com o relatório desta.
Limitação declarada: se a placa reiniciar no meio de uma rega, a ordem reenviada recomeça do zero.
O PC percebe porque recebe um segundo `"accepted"` para a mesma chave, e a rega entra como falha na
avaliação.

### 3.2 PC, em cada rega

1. Publica a ordem e espera a confirmação por até `T_conf`. Sem confirmação, republica a mesma
   ordem, até `N` tentativas; esgotadas, registra "não confirmada" e passa à próxima rega.
2. Com `"accepted"`, espera o relatório por até `T_rel`, maior que a duração esperada da rega. Sem
   relatório, republica a ordem (a bancada responde pelas regras 2 e 3), dentro das mesmas `N`
   tentativas; esgotadas, registra "sem relatório".
3. Com `"rejected"`, registra o motivo e passa à próxima rega, sem nova tentativa.
4. Registra cada evento (envio, tentativa, confirmação, relatório) com o relógio do PC.

`T_conf`, `T_rel` e `N` não têm valor na literatura: são parametrizáveis, com valores iniciais
definidos na etapa E2.

## 4. Conexão

- A bancada usa um identificador de cliente fixo (§3.1.3.1).
- Os dois lados conectam com `CleanSession = 1` (§3.1.2.4). Com sessão persistente, o broker
  guardaria ordens enquanto a bancada estivesse desconectada e poderia entregar uma ordem antiga no
  início da repetição seguinte; a nova tentativa do PC já cobre a desconexão.
- Intervalo de keepalive: o padrão da PubSubClient, 15 s.

## 5. Uso nas métricas

- Erro de volume: `applied_volume_l − prescribed_volume_l`, do relatório.
- Variação do tempo de aplicação: `duration_ms` da mesma rega nas repetições.
- Entrega e confirmação: taxa de ordens confirmadas, número de tentativas e latência de ida e
  volta (ordem → confirmação), tiradas do registro do PC. Como todos os tempos dessa métrica vêm do
  relógio do PC, não é preciso sincronizar relógios.

## 6. Fora do contrato

Tópico de estado e mensagem de última vontade (LWT), carimbo de tempo na bancada (NTP), pivô e
data na ordem (ficam no registro do PC), campo de versão do contrato, comando de cancelamento,
autenticação e TLS no broker.

## 7. Fontes

- OASIS. *MQTT Version 3.1.1*. OASIS Standard, 2014 (`oasis2014mqtt`, já no `refs.bib`):
  §3.1.2.4, §3.1.3.1, §3.3.1.2, §3.3.1.3, §3.3.3, §3.8.4, §4.3.1, §4.3.2, §4.7.
- BRAY, T. (Ed.). *The JavaScript Object Notation (JSON) Data Interchange Format*. RFC 8259,
  IETF, 2017. DOI 10.17487/RFC8259 (conferir antes de entrar no `refs.bib`): §4, §6, §8.1.
- SALTZER, J. H.; REED, D. P.; CLARK, D. D. End-to-end arguments in system design. *ACM
  Transactions on Computer Systems*, v. 2, n. 4, p. 277–288, 1984. DOI 10.1145/357401.357402
  (conferido no Crossref).
- O'LEARY, N. PubSubClient: README (seção *Limitations*) e `src/PubSubClient.h`.
  <https://github.com/knolleary/pubsubclient>. Publicação só em QoS 0, assinatura em QoS 0 ou 1,
  buffer padrão de 256 bytes, keepalive de 15 s, MQTT 3.1.1. O README avisa que a biblioteca não é
  mais mantida.
- Lâmina bruta e volume: equação da seção 2.1 da monografia (`brouwer1989scheduling`).
