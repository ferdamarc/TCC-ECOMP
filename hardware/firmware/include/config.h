#pragma once

#include <Arduino.h>

// Tópicos e conexão conforme o contrato (docs/others/contrato_mqtt.md).
constexpr char TOPIC_ORDER[] = "irrigacao/bancada/ordem";
constexpr char TOPIC_ACK[] = "irrigacao/bancada/confirmacao";
constexpr char TOPIC_REPORT[] = "irrigacao/bancada/relatorio";
constexpr char MQTT_CLIENT_ID[] = "tcc-bancada";
constexpr uint16_t MQTT_PORT = 1883;
constexpr uint32_t MQTT_RETRY_MS = 5000;

// Parâmetros da bancada sem valor na literatura: declarados como tais e ajustáveis aqui.
// Com eles, as regas do pivô 32439 (55 a 67 mm) duram de 3,5 a 4,2 min.
constexpr double BENCH_AREA_M2 = 0.25;
constexpr double NOMINAL_FLOW_L_PER_MIN = 4.0;

// Passo do controle por volume; a ultrapassagem máxima da meta é Q·Δt.
constexpr uint32_t CONTROL_STEP_MS = 100;

// D1, D2, D5 e D6 têm PWM e não interferem no boot (GPIO 0, 2 e 15); D0 não tem PWM.
constexpr uint8_t LED_COUNT = 4;
constexpr uint8_t LED_PINS[LED_COUNT] = {D1, D2, D5, D6};
constexpr uint16_t PWM_MAX = 255;
