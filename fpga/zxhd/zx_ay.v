// An AY-3-8912, rebuilt from the Spectrum's OUTs to it, for the HDMI sound.
//
// The 128K's own AY still plays through its speaker and TV output; this one
// follows the same register writes (the bus side sends each data write over
// as reg + data + a toggle) and makes the same sound on the pixel clock.
//
//  - Clock: 1.7734 MHz on a 128K (3.5469 MHz / 2), 1.75 MHz on a 48K (as the
//    usual 48K AY interfaces, which use the same ports). Everything below
//    steps on a tick at a clock/8, from a phase accumulator on 27 MHz.
//  - Tone: a 12-bit period, the output toggles every period ticks
//    (f = clock / (16 * period)). Noise: a 5-bit period, a 17-bit LFSR shifted
//    every second period (f = clock / (16 * period)). Envelope: a 16-bit
//    period, one of its 16 steps every 2 * period ticks (a whole ramp in
//    256 * period clocks). A period of 0 acts as 1. As MAME's ay8910.
//  - Mixer (register 7, 0 = on): a channel sounds while (tone or tone off)
//    and (noise or noise off); with both off it holds its level, which is
//    how sampled sound is played through the volume registers.
//  - Volume: 16 logarithmic levels (Ayumi's AY table), or the envelope if
//    bit 4 is set. Out: each channel's level, 0..6000, every clock.
//  - /RESET clears the registers (silence), as on the real chip.
module zx_ay (
    input             clk,          // pixel clock, 27 MHz
    input             model128,     // pixel clock domain
    // from the bus clock domain
    input             wr_toggle,    // changes once per data write
    input       [3:0] wr_reg,
    input       [7:0] wr_data,
    input             reset_bus,    // the Spectrum's /RESET is low
    output reg [12:0] a = 0,
    output reg [12:0] b = 0,
    output reg [12:0] c = 0
);
    // ---- register writes into this clock domain. reg and data change with
    // the toggle and then hold for microseconds (until the next OUT), so they
    // are stable by the time the synchronised toggle is seen.
    reg [2:0] s_wr = 0;
    reg [1:0] s_rst = 0;
    always @(posedge clk) begin
        s_wr  <= {s_wr[1:0], wr_toggle};
        s_rst <= {s_rst[0], reset_bus};
    end
    wire wr  = s_wr[2] ^ s_wr[1];
    wire rst = s_rst[1];

    // ---- the tick at clock / 8
    localparam [24:0] PIX = 25'd27000000;
    localparam [24:0] INC_128K = 25'd221681;   // 1773447 / 8
    localparam [24:0] INC_48K  = 25'd218750;   // 1750000 / 8
    reg  [24:0] phase = 0;
    wire [24:0] phase_next = phase + (model128 ? INC_128K : INC_48K);
    reg tick = 1'b0;
    always @(posedge clk) begin
        tick  <= phase_next >= PIX;
        phase <= (phase_next >= PIX) ? phase_next - PIX : phase_next;
    end

    // ---- registers
    reg [11:0] tp_a = 0, tp_b = 0, tp_c = 0;   // tone periods
    reg  [4:0] np = 0;                         // noise period
    reg  [5:0] mixer = 0;                      // register 7 bits 0-5
    reg  [4:0] vol_a = 0, vol_b = 0, vol_c = 0;
    reg [15:0] ep = 0;                         // envelope period
    reg  [3:0] shape = 0;

    // ---- generators
    reg [11:0] cnt_a = 0, cnt_b = 0, cnt_c = 0;
    reg        out_a = 0, out_b = 0, out_c = 0;
    reg  [4:0] cnt_n = 0;
    reg        pre_n = 0;
    reg [16:0] rng = 17'd1;
    reg [16:0] cnt_e = 0;
    reg  [3:0] e_step = 0, e_attack = 0;
    reg        e_hold = 0, e_alt = 0, e_holding = 0;

    wire [11:0] ta = (tp_a == 0) ? 12'd1 : tp_a;
    wire [11:0] tb = (tp_b == 0) ? 12'd1 : tp_b;
    wire [11:0] tc = (tp_c == 0) ? 12'd1 : tp_c;
    wire  [4:0] tn = (np == 0) ? 5'd1 : np;
    wire [16:0] te = (ep == 0) ? 17'd2 : {ep, 1'b0};

    always @(posedge clk) begin
        if (rst) begin
            tp_a <= 0; tp_b <= 0; tp_c <= 0; np <= 0; mixer <= 0;
            vol_a <= 0; vol_b <= 0; vol_c <= 0; ep <= 0; shape <= 0;
            e_step <= 0; e_attack <= 0; e_hold <= 1; e_alt <= 0; e_holding <= 1;
        end else begin
            if (tick) begin
                // tone
                if (cnt_a + 1'b1 >= ta) begin cnt_a <= 0; out_a <= !out_a; end else cnt_a <= cnt_a + 1'b1;
                if (cnt_b + 1'b1 >= tb) begin cnt_b <= 0; out_b <= !out_b; end else cnt_b <= cnt_b + 1'b1;
                if (cnt_c + 1'b1 >= tc) begin cnt_c <= 0; out_c <= !out_c; end else cnt_c <= cnt_c + 1'b1;
                // noise
                if (cnt_n + 1'b1 >= tn) begin
                    cnt_n <= 0;
                    pre_n <= !pre_n;
                    if (pre_n) rng <= {rng[0] ^ rng[3], rng[16:1]};
                end else cnt_n <= cnt_n + 1'b1;
                // envelope
                if (cnt_e + 1'b1 >= te) begin
                    cnt_e <= 0;
                    if (!e_holding) begin
                        if (e_step == 0) begin
                            if (e_alt) e_attack <= ~e_attack;
                            if (e_hold) e_holding <= 1'b1;
                            else        e_step <= 4'd15;
                        end else
                            e_step <= e_step - 1'b1;
                    end
                end else cnt_e <= cnt_e + 1'b1;
            end

            if (wr) begin
                case (wr_reg)
                    4'd0:  tp_a[7:0]  <= wr_data;
                    4'd1:  tp_a[11:8] <= wr_data[3:0];
                    4'd2:  tp_b[7:0]  <= wr_data;
                    4'd3:  tp_b[11:8] <= wr_data[3:0];
                    4'd4:  tp_c[7:0]  <= wr_data;
                    4'd5:  tp_c[11:8] <= wr_data[3:0];
                    4'd6:  np         <= wr_data[4:0];
                    4'd7:  mixer      <= wr_data[5:0];
                    4'd8:  vol_a      <= wr_data[4:0];
                    4'd9:  vol_b      <= wr_data[4:0];
                    4'd10: vol_c      <= wr_data[4:0];
                    4'd11: ep[7:0]    <= wr_data;
                    4'd12: ep[15:8]   <= wr_data;
                    4'd13: begin
                        // a write restarts the envelope, even with the same shape
                        shape     <= wr_data[3:0];
                        cnt_e     <= 0;
                        e_step    <= 4'd15;
                        e_holding <= 1'b0;
                        e_attack  <= wr_data[2] ? 4'hF : 4'h0;
                        if (!wr_data[3]) begin     // Continue = 0: hold at the end, at 0
                            e_hold <= 1'b1;
                            e_alt  <= wr_data[2];
                        end else begin
                            e_hold <= wr_data[0];
                            e_alt  <= wr_data[1];
                        end
                    end
                    default: ;                     // 14, 15: the I/O port
                endcase
            end
        end
    end

    // ---- output levels
    wire [3:0] env = e_step ^ e_attack;
    wire on_a = (out_a | mixer[0]) & (rng[0] | mixer[3]);
    wire on_b = (out_b | mixer[1]) & (rng[0] | mixer[4]);
    wire on_c = (out_c | mixer[2]) & (rng[0] | mixer[5]);
    wire [3:0] lev_a = vol_a[4] ? env : vol_a[3:0];
    wire [3:0] lev_b = vol_b[4] ? env : vol_b[3:0];
    wire [3:0] lev_c = vol_c[4] ? env : vol_c[3:0];

    function [12:0] dac(input [3:0] v);
        case (v)       // Ayumi's AY-3-8910 levels * 6000
            4'd0:  dac = 13'd0;    4'd1:  dac = 13'd60;   4'd2:  dac = 13'd87;   4'd3:  dac = 13'd126;
            4'd4:  dac = 13'd184;  4'd5:  dac = 13'd273;  4'd6:  dac = 13'd387;  4'd7:  dac = 13'd644;
            4'd8:  dac = 13'd760;  4'd9:  dac = 13'd1230; 4'd10: dac = 13'd1753; 4'd11: dac = 13'd2237;
            4'd12: dac = 13'd2955; 4'd13: dac = 13'd3812; 4'd14: dac = 13'd4834; default: dac = 13'd6000;
        endcase
    endfunction

    always @(posedge clk) begin
        a <= on_a ? dac(lev_a) : 13'd0;
        b <= on_b ? dac(lev_b) : 13'd0;
        c <= on_c ? dac(lev_c) : 13'd0;
    end
endmodule
