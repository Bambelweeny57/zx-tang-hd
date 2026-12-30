// The Spectrum's sound as 48 kHz samples for HDMI.
//
// Beeper: bit 4 of OUT to the ULA. Each sample is the fraction of its
// 1/48000 s that the bit was high (a box filter, so fast beeper tones don't
// alias badly), then a high-pass filter (about 30 Hz) takes the DC out, so
// silence is 0 whichever level the bit rests at.
//
// 48 kHz exactly from the 27 MHz pixel clock: a tick every 562.5 clocks.
module zx_audio (
    input             clk,         // pixel clock, 27 MHz
    input             beeper,      // bus clock domain
    input             enable,      // a Spectrum is there
    output reg [15:0] sample = 0,  // signed, same for left and right
    output reg        tick = 1'b0
);
    reg [1:0] s_beep = 0;
    always @(posedge clk) s_beep <= {s_beep[0], beeper};

    reg [10:0] phase = 0;          // + 2 per clock, a tick at 1125
    reg  [9:0] high  = 0;          // clocks with the bit high in this sample
    reg signed [17:0] x_prev = 0, y = 0;

    wire [10:0] phase_next = phase + 11'd2;
    wire signed [17:0] x = $signed({1'b0, high, 4'b0}) + $signed({2'b0, high, 3'b0}); // high * 24
    wire signed [17:0] y_next = x - x_prev + y - (y >>> 8);

    always @(posedge clk) begin
        tick <= 1'b0;
        if (phase_next >= 11'd1125) begin
            phase  <= phase_next - 11'd1125;
            tick   <= 1'b1;
            x_prev <= x;
            y      <= enable ? y_next : 18'sd0;
            sample <= !enable ? 16'd0 :
                      (y_next > 18'sd32767)  ? 16'h7FFF :
                      (y_next < -18'sd32768) ? 16'h8000 : y_next[15:0];
            high   <= {9'd0, s_beep[1]};
        end else begin
            phase <= phase_next;
            if (s_beep[1]) high <= high + 1'b1;
        end
    end
endmodule
