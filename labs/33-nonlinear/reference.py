"""Bit-indexed GELU for finite binary32 inputs."""

import torch


def table():
    i = torch.arange(8192, dtype=torch.int32)
    exp = 113 + (((i >> 8) - 1) & 15)
    word = ((i >> 12) << 31) | (exp << 23) | ((i & 255) << 15) | 16384
    x = word.view(torch.float32).double()
    return (x * 0.5 * (1 + (x / (2**0.5)).erf())).float()


def approx(x, lut):
    word = x.contiguous().view(torch.int32)
    index = ((word >> 19) & 4096) | ((word >> 15) & 4095)
    y = lut[index.long()]
    return torch.where(x.abs() >= 4, x.relu(), torch.where(x.abs() < 2**-14, 0.0, y))


def rtl():
    return """module gelu_rom(input logic [31:0] bits, output logic [31:0] result);
    logic [31:0] rom [0:8191];
    initial $readmemh("ROM_FILE",rom);
    always_comb begin
        if (bits[30:23] < 113) result = 0;
        else if (bits[30:23] >= 129) result = bits[31] ? 32'd0 : bits;
        else result = rom[{bits[31], bits[26:15]}];
    end
endmodule
"""


def firmware():
    return """
static inline float activation_lut(float x) {
    union {float f; unsigned u;} v = {.f=x};
#ifdef USE_ROM
    volatile unsigned *reg = (volatile unsigned *)0x10020000;
    *reg = v.u;
    v.u = *reg;
#else
    unsigned e=(v.u>>23)&255;
    if (e<113) return 0;
    if (e>=129) return x<0 ? 0 : x;
    v.u=lut[((v.u>>19)&4096)|((v.u>>15)&4095)];
#endif
    return v.f;
}
"""
