#pragma once

// Fonte da vazão usada pelo controle. Um sensor de vazão real pode substituir a emulada
// implementando esta mesma interface.
class FlowSource {
public:
    virtual ~FlowSource() = default;
    virtual double flow_l_per_s() = 0;
};

// Vazão constante, igual à nominal, sem ruído.
class EmulatedFlow : public FlowSource {
public:
    explicit EmulatedFlow(double nominal_l_per_s) : nominal_l_per_s_(nominal_l_per_s) {}
    double flow_l_per_s() override { return nominal_l_per_s_; }

private:
    double nominal_l_per_s_;
};
