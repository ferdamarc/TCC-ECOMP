#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <PubSubClient.h>

#include "config.h"
#include "flow_source.h"
#include "led_bar.h"
#include "messages.h"
#include "secrets.h"

WiFiClient wifi;
PubSubClient mqtt(wifi);
EmulatedFlow emulated_flow(NOMINAL_FLOW_L_PER_MIN / 60.0);
FlowSource& flow = emulated_flow;
LedBar leds;

// Estado da rega (contrato, seção 3.1): só a rega em execução e a última concluída ficam em RAM.
bool running = false;
uint32_t current_run = 0, current_event = 0;
double target_l = 0.0, volume_l = 0.0;
uint32_t start_ms = 0, last_step_ms = 0;
uint32_t done_run = 0, done_event = 0;
char last_report[200] = "";

uint32_t last_mqtt_try_ms = 0;

void publish_ack(uint32_t run, uint32_t event, const char* reason) {
    char ack[128];
    build_ack(ack, sizeof(ack), run, event, reason);
    mqtt.publish(TOPIC_ACK, ack);
    Serial.printf("rega %u/%u: %s\n", run, event, reason ? reason : "accepted");
}

void start_irrigation(const Order& order) {
    running = true;
    current_run = order.run;
    current_event = order.event;
    target_l = order.gross_depth_mm * BENCH_AREA_M2;  // 1 mm = 1 L/m²
    volume_l = 0.0;
    start_ms = last_step_ms = millis();
    leds.show(0.0);
    publish_ack(order.run, order.event, nullptr);
}

void finish_irrigation(uint32_t now) {
    running = false;
    leds.off();
    Report report{current_run, current_event, BENCH_AREA_M2, target_l, volume_l, now - start_ms};
    build_report(last_report, sizeof(last_report), report);
    done_run = current_run;
    done_event = current_event;
    // Se esta publicação se perder, o PC reenvia a ordem e a placa reenvia este relatório.
    mqtt.publish(TOPIC_REPORT, last_report);
    Serial.printf("rega %u/%u concluida: %s\n", done_run, done_event, last_report);
}

void on_order(char*, uint8_t* payload, unsigned int length) {
    // A PubSubClient reaproveita o buffer da mensagem recebida ao publicar, por isso a ordem é
    // lida por completo antes de qualquer publicação.
    Order order;
    const char* reason = parse_order(payload, length, order);
    if (reason) {
        publish_ack(order.run, order.event, reason);
        return;
    }

    if (running && order.run == current_run && order.event == current_event) {
        publish_ack(order.run, order.event, nullptr);
    } else if (order.run == done_run && order.event == done_event) {
        mqtt.publish(TOPIC_REPORT, last_report);
        Serial.printf("rega %u/%u: relatorio reenviado\n", order.run, order.event);
    } else if (running) {
        publish_ack(order.run, order.event, "busy");
    } else {
        start_irrigation(order);
    }
}

void keep_mqtt_connected() {
    if (mqtt.connected() || WiFi.status() != WL_CONNECTED) return;
    uint32_t now = millis();
    if (last_mqtt_try_ms != 0 && now - last_mqtt_try_ms < MQTT_RETRY_MS) return;
    last_mqtt_try_ms = now;

    // connect(id) usa CleanSession = 1 (contrato, seção 4), então a assinatura é refeita a cada conexão.
    if (mqtt.connect(MQTT_CLIENT_ID)) {
        mqtt.subscribe(TOPIC_ORDER, 1);
        Serial.printf("MQTT conectado a %s\n", MQTT_HOST);
    } else {
        Serial.printf("MQTT sem conexao (estado %d)\n", mqtt.state());
    }
}

void control_step() {
    uint32_t now = millis();
    if (now - last_step_ms < CONTROL_STEP_MS) return;
    // Integra com o tempo real decorrido, que passa de Δt quando o laço atrasa.
    volume_l += flow.flow_l_per_s() * (now - last_step_ms) / 1000.0;
    last_step_ms = now;
    if (volume_l >= target_l) {
        finish_irrigation(now);
    } else {
        leds.show(volume_l / target_l);
    }
}

void setup() {
    Serial.begin(115200);
    leds.begin();
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);  // o ESP8266 reconecta o Wi-Fi sozinho
    mqtt.setServer(MQTT_HOST, MQTT_PORT);
    mqtt.setCallback(on_order);
}

void loop() {
    keep_mqtt_connected();
    mqtt.loop();
    if (running) control_step();
}
