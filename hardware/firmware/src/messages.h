#pragma once

#include <stddef.h>
#include <stdint.h>

struct Order {
    uint32_t run;
    uint32_t event;
    double gross_depth_mm;
};

struct Report {
    uint32_t run;
    uint32_t event;
    double area_m2;
    double prescribed_volume_l;
    double applied_volume_l;
    uint32_t duration_ms;
};

// Valida a ordem (contrato, seção 2.1). Devolve nullptr se ela é válida ou o motivo da rejeição.
// run e event ficam em 0 quando não puderam ser lidos; na confirmação, 0 vira null.
const char* parse_order(const uint8_t* payload, size_t length, Order& order);

// Montam a confirmação (reason nullptr = "accepted") e o relatório; devolvem o tamanho do texto.
size_t build_ack(char* out, size_t size, uint32_t run, uint32_t event, const char* reason);
size_t build_report(char* out, size_t size, const Report& report);
