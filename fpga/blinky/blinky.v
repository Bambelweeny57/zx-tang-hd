// Tang Nano 9K toolchain check: walks one lit LED along the six on-board
// LEDs, about four steps a second (27 MHz / 2^25 = 0.8 Hz per full count).
module top (
    input        clk,     // 27 MHz crystal
    output [5:0] led      // on-board LEDs, active low
);
    reg [24:0] cnt = 0;
    reg [5:0]  l   = 6'b111110;

    always @(posedge clk) begin
        cnt <= cnt + 1'b1;
        if (cnt == 0)
            l <= {l[4:0], l[5]};
    end

    assign led = l;
endmodule
