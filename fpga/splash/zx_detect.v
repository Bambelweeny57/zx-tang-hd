// Spectrum detector: watches the Z80 clock from the expansion port.
//
// The Spectrum's CLK is 3.5 MHz (48K) or 3.5469 MHz (128K), so a 2^15-cycle
// window of the 27 MHz pixel clock (1.21 ms) sees about 4250 rising edges.
// More than 2048 counts as "clock present". Four windows in a row with the
// clock turn the detector on, four without turn it off again, so a noisy or
// floating pin can't make it flicker.
module zx_detect (
    input      clk,        // 27 MHz
    input      zx_clk,     // Spectrum CLK, through the 74LVC245
    output reg present = 1'b0
);
    // Two flip-flops to bring zx_clk into our clock domain, one more to
    // find its rising edges.
    reg [2:0] sync = 3'b000;
    always @(posedge clk) sync <= {sync[1:0], zx_clk};
    wire rise = sync[1] && !sync[2];

    reg [14:0] window = 0;
    reg [12:0] edges  = 0;
    reg [1:0]  streak = 0;    // windows in a row that disagree with present

    always @(posedge clk) begin
        window <= window + 1'b1;
        if (window == 0) begin
            // edges[12:11] != 0 means more than 2047 edges
            if ((edges[12:11] != 0) != present) begin
                streak <= streak + 1'b1;
                if (streak == 2'd3) begin
                    present <= !present;
                    streak  <= 0;
                end
            end else
                streak <= 0;
            edges <= rise;
        end else if (rise && edges != 13'h1FFF)
            edges <= edges + 1'b1;
    end
endmodule
