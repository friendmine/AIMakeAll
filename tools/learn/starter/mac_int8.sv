// SPDX-License-Identifier: MIT
// D16 / L00. Find and repair three mistakes in this intentionally faulty MAC.
// Contract: asynchronous active-low reset > clear > enable > hold.
// Signed 8 by 8 bit product, signed 32 bit accumulator, wrap on overflow.
module mac_int8 (
    input  logic clk, rst_n, clear, enable,
    input  logic signed [7:0] a, b,
    output logic signed [31:0] acc
);
    logic signed [15:0] product;
    assign product = a * b;
    always_ff @(posedge clk) begin
        if (!rst_n)
            acc <= '0;
        else if (enable)
            acc <= acc + {16'b0, product};
        else if (clear)
            acc <= '0;
    end
endmodule
