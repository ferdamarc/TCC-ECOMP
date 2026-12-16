#include "messages.h"

#include <ArduinoJson.h>
#include <math.h>

const char* parse_order(const uint8_t* payload, size_t length, Order& order) {
    order = {0, 0, 0.0};
    JsonDocument doc;
    if (deserializeJson(doc, reinterpret_cast<const char*>(payload), length)) {
        return "invalid_json";
    }
    if (!doc.is<JsonObject>()) {
        return "invalid_field";
    }

    // is<uint32_t>() recusa números com parte fracionária, negativos e true/false.
    if (doc["run"].is<uint32_t>()) order.run = doc["run"];
    if (doc["event"].is<uint32_t>()) order.event = doc["event"];
    if (order.run < 1 || order.event < 1 || !doc["gross_depth_mm"].is<double>()) {
        return "invalid_field";
    }
    order.gross_depth_mm = doc["gross_depth_mm"];
    if (!isfinite(order.gross_depth_mm) || order.gross_depth_mm <= 0) {
        return "invalid_field";
    }
    return nullptr;
}

size_t build_ack(char* out, size_t size, uint32_t run, uint32_t event, const char* reason) {
    JsonDocument doc;
    if (run) doc["run"] = run; else doc["run"] = nullptr;
    if (event) doc["event"] = event; else doc["event"] = nullptr;
    doc["status"] = reason ? "rejected" : "accepted";
    if (reason) doc["reason"] = reason;
    return serializeJson(doc, out, size);
}

size_t build_report(char* out, size_t size, const Report& report) {
    JsonDocument doc;
    doc["run"] = report.run;
    doc["event"] = report.event;
    doc["area_m2"] = report.area_m2;
    doc["prescribed_volume_l"] = report.prescribed_volume_l;
    doc["applied_volume_l"] = report.applied_volume_l;
    doc["duration_ms"] = report.duration_ms;
    return serializeJson(doc, out, size);
}
