#include "Vgelu_rom.h"
#include <iostream>

int main() {
    Vgelu_rom dut;
    unsigned x;
    while (std::cin >> std::hex >> x) {
        dut.bits = x;
        dut.eval();
        std::cout << std::hex << dut.result << '\n';
    }
    dut.final();
}
