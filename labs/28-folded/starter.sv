// Fill the four-lane datapath and the controller. Preserve the port list.
module projection_fold (
    input logic clk, rst_n, cmd_valid, output logic cmd_ready,
    input logic [1:0] cmd_last_row, cmd_last_col, input logic [4:0] cmd_last_k,
    input logic in_valid, output logic in_ready, input logic [31:0] in_data,
    output logic out_valid, input logic out_ready, output logic [1:0] out_row, out_col,
    output logic signed [31:0] out_data, output logic read_a, read_b, mac_fire
);
    // TODO capture A, B; update one row per cycle; drain under backpressure.
    initial $fatal(1, "implement projection_fold");
endmodule
