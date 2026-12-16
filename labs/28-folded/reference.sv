// SPDX-License-Identifier: MIT
// One four-lane row per cycle. Hold the weight word across all active rows.
module projection_fold (
    input logic clk, rst_n, cmd_valid, output logic cmd_ready,
    input logic [1:0] cmd_last_row, cmd_last_col, input logic [4:0] cmd_last_k,
    input logic in_valid, output logic in_ready, input logic [31:0] in_data,
    output logic out_valid, input logic out_ready, output logic [1:0] out_row, out_col,
    output logic signed [31:0] out_data, output logic read_a, read_b, mac_fire
);
    typedef enum logic [2:0] {IDLE, A, B, EXEC, SEND} phase_t;
    phase_t state;
    logic [1:0] row, last_r, last_c;
    logic [4:0] left;
    logic [31:0] a_word, b_word;
    logic signed [31:0] acc [0:3][0:3];
    assign cmd_ready = rst_n && state == IDLE;
    assign in_ready = rst_n && (state == A || state == B);
    assign out_valid = rst_n && state == SEND;
    assign mac_fire = rst_n && state == EXEC;
    assign read_a = 0;
    assign read_b = 0;
    assign out_data = acc[out_row][out_col];

    wire signed [7:0] x = a_word[8*row+:8];
    for (genvar lane=0; lane<4; lane++) begin : pe
        wire signed [7:0] w = b_word[8*lane+:8];
        wire signed [15:0] product = x * w;
        always_ff @(posedge clk) begin
            if (cmd_ready && cmd_valid) begin
                for (int i=0; i<4; i++) acc[i][lane] <= 0;
            end else if (mac_fire && int'(last_c) >= lane)
                acc[row][lane] <= acc[row][lane] + {{16{product[15]}}, product};
        end
    end
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state<=IDLE; out_row<=0; out_col<=0; row<=0;
            last_r<=0; last_c<=0; left<=0; a_word<=0; b_word<=0;
        end else case(state)
            IDLE: if (cmd_valid) begin
                state<=A; last_r<=cmd_last_row; last_c<=cmd_last_col;
                left<=cmd_last_k; row<=0; out_row<=0; out_col<=0;
            end
            A: if (in_valid) begin a_word<=in_data; state<=B; end
            B: if (in_valid) begin b_word<=in_data; state<=EXEC; end
            EXEC: if (row!=last_r) row<=row+1'b1;
                  else begin
                      row<=0;
                      if (left==0) state<=SEND;
                      else begin left<=left-1'b1; state<=A; end
                  end
            SEND: if (out_ready) begin
                if (out_col!=last_c) out_col<=out_col+1'b1;
                else if (out_row!=last_r) begin out_col<=0; out_row<=out_row+1'b1; end
                else state<=IDLE;
            end
            default: state<=IDLE;
        endcase
    end
endmodule
