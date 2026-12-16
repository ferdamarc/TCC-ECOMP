#pragma once

#include <Arduino.h>

#include "config.h"

// Barra de nível: cada LED vale 25% do volume prescrito. O LED da faixa em curso aumenta o
// brilho conforme a faixa enche, e os anteriores ficam no máximo.
class LedBar {
public:
    void begin() {
        // Explícito porque versões antigas do núcleo usavam 0 a 1023.
        analogWriteRange(PWM_MAX);
        for (uint8_t pin : LED_PINS) {
            pinMode(pin, OUTPUT);
            analogWrite(pin, 0);
        }
    }

    void show(double fraction) {
        for (uint8_t i = 0; i < LED_COUNT; i++) {
            double level = constrain(LED_COUNT * fraction - i, 0.0, 1.0);
            analogWrite(LED_PINS[i], lround(level * PWM_MAX));
        }
    }

    void off() { show(0.0); }
};
