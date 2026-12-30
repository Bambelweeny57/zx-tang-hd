// HDMI output with data islands: like hdmi_out (DVI), plus an AVI InfoFrame
// (720x576p50, 4:3, full-range RGB) so the TV picks the aspect ratio by
// itself, and 48 kHz stereo L-PCM audio.
//
// Each line's horizontal blanking (144 pixels after the 720 active ones)
// carries two data islands of one packet each, then the video preamble and
// guard band that HDMI needs before every active line:
//
//   hx 720-723  control                    hx 768-771  control
//   hx 724-731  data island preamble       hx 772-779  data island preamble
//   hx 732-733  guard band                 hx 780-781  guard band
//   hx 734-765  packet A: audio samples    hx 782-813  packet B: AVI InfoFrame
//   hx 766-767  guard band                             (line 0), Audio InfoFrame
//                                                      (line 1), clock
//                                                      regeneration (every 16
//                                                      lines), else null
//                                          hx 814-815  guard band
//   hx 816-853  control,  hx 854-861 video preamble,  hx 862-863 video guard
//   band (only before active lines).
//
// Audio: 48 kHz exactly from the 27 MHz pixel clock, so the clock
// regeneration values are fixed: N = 6144, CTS = 27000. A line is 1/31250 s,
// so each line has 1 or 2 new samples; packet A carries up to 4.
//
// Packet bits, ECC (BCH, G(x) = 1 + x^6 + x^7 + x^8) and TERC4 as in the
// HDMI 1.4 spec, section 5.2.3; the bit order follows hdl-util/hdmi.
module hdmi_tx (
    input         clk_pix,
    input         clk_ser,
    input         reset,
    input   [7:0] r, g, b,
    input         de,
    input         hsync,
    input         vsync,
    input   [9:0] hx,          // position of the pixel on r, g, b (same timing as de)
    input   [9:0] vy,
    input  [15:0] aud_l,       // signed samples, pixel clock domain
    input  [15:0] aud_r,
    input         aud_tick,    // one clock: a new sample pair is on aud_l, aud_r
    output        tmds_clk_p, tmds_clk_n,
    output  [2:0] tmds_d_p, tmds_d_n
);
    // ---- where we are in the line
    wire next_active = (vy == 10'd624) || (vy < 10'd575);
    wire isl_pre  = (hx >= 724 && hx < 732) || (hx >= 772 && hx < 780);
    wire isl_gb   = hx == 732 || hx == 733 || hx == 766 || hx == 767 ||
                    hx == 780 || hx == 781 || hx == 814 || hx == 815;
    wire pkt_a    = hx >= 734 && hx < 766;
    wire pkt_b    = hx >= 782 && hx < 814;
    wire in_pkt   = pkt_a || pkt_b;
    wire vid_pre  = next_active && hx >= 854 && hx < 862;
    wire vid_gb   = next_active && hx >= 862;
    wire [9:0] hp = pkt_a ? hx - 10'd734 : hx - 10'd782;
    wire [4:0] i  = hp[4:0];                       // character within the packet

    // ---- audio samples waiting for the next packet A
    reg [15:0] sl [0:3], sr [0:3];
    reg  [3:0] sb_flag = 0;                        // B: first frame of a 192-frame block
    reg  [3:0] sc = 0;                             // channel status bit for that frame
    reg  [2:0] nsamp = 0;
    reg  [7:0] frame = 0;                          // IEC 60958 frame, 0-191
    // Channel status: bit 2 (no copyright asserted), bits 24-27 = 48 kHz (0100)
    wire cs_bit = (frame == 8'd2) || (frame == 8'd25);

    // ---- the packet being sent
    reg [23:0] hdr = 0;
    reg [55:0] sub0 = 0, sub1 = 0, sub2 = 0, sub3 = 0;
    reg  [7:0] ecc_h = 0, ecc0 = 0, ecc1 = 0, ecc2 = 0, ecc3 = 0;

    function [7:0] next_ecc(input [7:0] ecc, input bit_in);
        next_ecc = (ecc >> 1) ^ ((ecc[0] ^ bit_in) ? 8'b10000011 : 8'd0);
    endfunction
    function [7:0] next_ecc2(input [7:0] ecc, input b0, input b1);
        next_ecc2 = next_ecc(next_ecc(ecc, b0), b1);
    endfunction

    // One audio subpacket: left and right as 24-bit words (16 bits at the top),
    // then V, U, C, P for each (V = 0 valid, U = 0, P even parity).
    function [55:0] audio_sub(input [15:0] lft, input [15:0] rgt, input c);
        reg pl, pr;
        begin
            pl = ^{lft, c};
            pr = ^{rgt, c};
            audio_sub = {pr, c, 1'b0, 1'b0, pl, c, 1'b0, 1'b0, rgt, 8'h00, lft, 8'h00};
        end
    endfunction

    // InfoFrames: header, and PB0 (checksum) .. PB13 for subpackets 0 and 1
    localparam [7:0] AVI_HB0 = 8'h82, AVI_HB1 = 8'h02, AVI_HB2 = 8'h0D;
    localparam [7:0] AVI_PB1 = 8'h10,   // RGB, active format present
                     AVI_PB2 = 8'h58,   // ITU 601, 4:3, active format = picture
                     AVI_PB3 = 8'h08,   // full-range RGB
                     AVI_PB4 = 8'd17,   // VIC 17: 720x576p50 4:3
                     AVI_PB5 = 8'h00;
    localparam [7:0] AVI_SUM = 8'h00 - (AVI_HB0 + AVI_HB1 + AVI_HB2 + AVI_PB1 +
                                         AVI_PB2 + AVI_PB3 + AVI_PB4 + AVI_PB5);
    localparam [7:0] AUD_HB0 = 8'h84, AUD_HB1 = 8'h01, AUD_HB2 = 8'h0A;
    localparam [7:0] AUD_PB1 = 8'h01;   // 2 channels, coding and rate from the stream
    localparam [7:0] AUD_SUM = 8'h00 - (AUD_HB0 + AUD_HB1 + AUD_HB2 + AUD_PB1);
    localparam [19:0] ACR_N = 20'd6144, ACR_CTS = 20'd27000;
    localparam [55:0] ACR_SUB = {ACR_N[7:0], ACR_N[15:8], 4'h0, ACR_N[19:16],
                                 ACR_CTS[7:0], ACR_CTS[15:8], 4'h0, ACR_CTS[19:16], 8'h00};

    integer k;
    always @(posedge clk_pix) begin
        // a new sample: into the next free slot (the packet load below takes
        // priority and restarts the list with this sample)
        if (aud_tick) frame <= (frame == 8'd191) ? 8'd0 : frame + 1'b1;

        if (hx == 10'd733) begin
            // packet A: the waiting samples (or a null packet)
            hdr  <= (nsamp == 0) ? 24'h0 :
                    {sb_flag, 4'b0000, 3'b000, 1'b0, (4'b1111 >> (3'd4 - nsamp)), 8'h02};
            sub0 <= (nsamp > 0) ? audio_sub(sl[0], sr[0], sc[0]) : 56'h0;
            sub1 <= (nsamp > 1) ? audio_sub(sl[1], sr[1], sc[1]) : 56'h0;
            sub2 <= (nsamp > 2) ? audio_sub(sl[2], sr[2], sc[2]) : 56'h0;
            sub3 <= (nsamp > 3) ? audio_sub(sl[3], sr[3], sc[3]) : 56'h0;
            if (aud_tick) begin
                sl[0] <= aud_l; sr[0] <= aud_r;
                sb_flag <= {3'b000, frame == 8'd0};
                sc      <= {3'b000, cs_bit};
                nsamp   <= 3'd1;
            end else begin
                sb_flag <= 0; sc <= 0; nsamp <= 3'd0;
            end
        end else begin
            if (aud_tick && nsamp < 3'd4) begin
                sl[nsamp[1:0]] <= aud_l;
                sr[nsamp[1:0]] <= aud_r;
                sb_flag[nsamp[1:0]] <= (frame == 8'd0);
                sc[nsamp[1:0]]      <= cs_bit;
                nsamp <= nsamp + 1'b1;
            end
            if (hx == 10'd781) begin
                // packet B
                if (vy == 10'd0) begin
                    hdr  <= {AVI_HB2, AVI_HB1, AVI_HB0};
                    sub0 <= {8'h00, AVI_PB5, AVI_PB4, AVI_PB3, AVI_PB2, AVI_PB1, AVI_SUM};
                    sub1 <= 56'h0; sub2 <= 56'h0; sub3 <= 56'h0;
                end else if (vy == 10'd1) begin
                    hdr  <= {AUD_HB2, AUD_HB1, AUD_HB0};
                    sub0 <= {8'h00, 8'h00, 8'h00, 8'h00, 8'h00, AUD_PB1, AUD_SUM};
                    sub1 <= 56'h0; sub2 <= 56'h0; sub3 <= 56'h0;
                end else if (vy[3:0] == 4'd8) begin
                    hdr  <= 24'h000001;
                    sub0 <= ACR_SUB; sub1 <= ACR_SUB; sub2 <= ACR_SUB; sub3 <= ACR_SUB;
                end else begin
                    hdr  <= 24'h0;
                    sub0 <= 56'h0; sub1 <= 56'h0; sub2 <= 56'h0; sub3 <= 56'h0;
                end
            end
        end

        // ECC: computed as the bits go out, sent in the last characters
        if (hx == 10'd733 || hx == 10'd781) begin
            ecc_h <= 0; ecc0 <= 0; ecc1 <= 0; ecc2 <= 0; ecc3 <= 0;
        end else if (in_pkt) begin
            if (i < 5'd24) ecc_h <= next_ecc(ecc_h, hdr[i]);
            if (i < 5'd28) begin
                ecc0 <= next_ecc2(ecc0, sub0[{i, 1'b0}], sub0[{i, 1'b1}]);
                ecc1 <= next_ecc2(ecc1, sub1[{i, 1'b0}], sub1[{i, 1'b1}]);
                ecc2 <= next_ecc2(ecc2, sub2[{i, 1'b0}], sub2[{i, 1'b1}]);
                ecc3 <= next_ecc2(ecc3, sub3[{i, 1'b0}], sub3[{i, 1'b1}]);
            end
        end
    end

    // ---- this character's bits
    wire [4:0] ie = i - 5'd28;                     // parity character 0-3
    wire [2:0] ih = i[2:0];                        // header parity bit (i - 24)
    wire hbit = (i < 5'd24) ? hdr[i] : ecc_h[ih];
    function [1:0] sbits(input [55:0] s, input [7:0] e, input [4:0] c, input [4:0] p);
        sbits = (c < 5'd28) ? {s[{c, 1'b1}], s[{c, 1'b0}]} : {e[{p[1:0], 1'b1}], e[{p[1:0], 1'b0}]};
    endfunction
    wire [1:0] s0 = sbits(sub0, ecc0, i, ie), s1 = sbits(sub1, ecc1, i, ie),
               s2 = sbits(sub2, ecc2, i, ie), s3 = sbits(sub3, ecc3, i, ie);

    // ---- per channel: mode and data
    // mode 0 video, 1 control (c), 2 TERC4 (t), 3 fixed guard word (gw)
    wire [1:0] mode = de ? 2'd0 : in_pkt ? 2'd2 : (isl_gb || vid_gb) ? 2'd3 : 2'd1;
    wire [3:0] t0 = isl_gb ? {2'b11, vsync, hsync} : {i != 5'd0, hbit, vsync, hsync};
    wire [3:0] t1 = {s3[0], s2[0], s1[0], s0[0]};
    wire [3:0] t2 = {s3[1], s2[1], s1[1], s0[1]};
    // preambles: data island CTL0..3 = 1010, video 1000
    wire [1:0] c1 = (isl_pre || vid_pre) ? 2'b01 : 2'b00;
    wire [1:0] c2 = isl_pre ? 2'b01 : 2'b00;
    // guard words: video 1011001100 / 0100110011 / 1011001100; data island
    // channel 0 TERC4, channels 1 and 2 0100110011
    wire [9:0] gw0 = 10'b1011001100;               // used for the video guard band only
    wire [9:0] gw12 = 10'b0100110011;
    wire [9:0] gw2 = vid_gb ? 10'b1011001100 : 10'b0100110011;
    wire [1:0] mode0 = (mode == 2'd3 && isl_gb) ? 2'd2 : mode;   // island guard on ch 0 is TERC4

    wire [9:0] sym [0:2];
    tmds_encoder enc_b (.clk(clk_pix), .d(b), .c({vsync, hsync}), .de(de), .q(sym[0]),
                        .mode(mode0), .t(t0), .gw(gw0));
    tmds_encoder enc_g (.clk(clk_pix), .d(g), .c(c1), .de(de), .q(sym[1]),
                        .mode(mode), .t(t1), .gw(gw12));
    tmds_encoder enc_r (.clk(clk_pix), .d(r), .c(c2), .de(de), .q(sym[2]),
                        .mode(mode), .t(t2), .gw(gw2));

    genvar ch;
    generate
        for (ch = 0; ch < 3; ch = ch + 1) begin : g_ch
            wire ser;
            OSER10 #(.GSREN("false"), .LSREN("true")) oser (
                .Q(ser),
                .D0(sym[ch][0]), .D1(sym[ch][1]), .D2(sym[ch][2]), .D3(sym[ch][3]), .D4(sym[ch][4]),
                .D5(sym[ch][5]), .D6(sym[ch][6]), .D7(sym[ch][7]), .D8(sym[ch][8]), .D9(sym[ch][9]),
                .PCLK(clk_pix),
                .FCLK(clk_ser),
                .RESET(reset)
            );
            ELVDS_OBUF obuf (.I(ser), .O(tmds_d_p[ch]), .OB(tmds_d_n[ch]));
        end
    endgenerate

    wire ser_clk;
    OSER10 #(.GSREN("false"), .LSREN("true")) oser_clk (
        .Q(ser_clk),
        .D0(1'b1), .D1(1'b1), .D2(1'b1), .D3(1'b1), .D4(1'b1),
        .D5(1'b0), .D6(1'b0), .D7(1'b0), .D8(1'b0), .D9(1'b0),
        .PCLK(clk_pix),
        .FCLK(clk_ser),
        .RESET(reset)
    );
    ELVDS_OBUF obuf_clk (.I(ser_clk), .O(tmds_clk_p), .OB(tmds_clk_n));
endmodule
