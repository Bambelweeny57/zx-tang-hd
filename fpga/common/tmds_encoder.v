// TMDS 8b/10b encoder for one DVI/HDMI channel (DVI 1.0 spec, section 3.3).
// During active video it encodes 8 bits of colour with DC balance; during
// blanking it sends one of four control words (hsync and vsync on channel 0).
// For HDMI (hdmi_tx) blanking can also carry TERC4 data-island characters
// and fixed guard band words (HDMI 1.4 section 5.4.3).
module tmds_encoder (
    input            clk,
    input      [7:0] d,     // pixel data
    input      [1:0] c,     // control bits, sent while de is low
    input            de,    // display enable (active video)
    input      [1:0] mode,  // while de is low: 1 control, 2 TERC4 (t), 3 guard word (gw)
    input      [3:0] t,
    input      [9:0] gw,
    output reg [9:0] q = 10'b1101010100
);
    reg [9:0] terc4;
    always @(*)
        case (t)
            4'h0: terc4 = 10'b1010011100;
            4'h1: terc4 = 10'b1001100011;
            4'h2: terc4 = 10'b1011100100;
            4'h3: terc4 = 10'b1011100010;
            4'h4: terc4 = 10'b0101110001;
            4'h5: terc4 = 10'b0100011110;
            4'h6: terc4 = 10'b0110001110;
            4'h7: terc4 = 10'b0100111100;
            4'h8: terc4 = 10'b1011001100;
            4'h9: terc4 = 10'b0100111001;
            4'hA: terc4 = 10'b0110011100;
            4'hB: terc4 = 10'b1011000110;
            4'hC: terc4 = 10'b1010001110;
            4'hD: terc4 = 10'b1001110001;
            4'hE: terc4 = 10'b0101100011;
            default: terc4 = 10'b1011000011;
        endcase

    // Stage 1: transition-minimised 9-bit word
    wire [3:0] n1d = d[0] + d[1] + d[2] + d[3] + d[4] + d[5] + d[6] + d[7];
    wire use_xnor = (n1d > 4'd4) || (n1d == 4'd4 && d[0] == 1'b0);

    wire [8:0] qm;
    assign qm[0] = d[0];
    genvar i;
    generate
        for (i = 1; i < 8; i = i + 1) begin : g_qm
            assign qm[i] = use_xnor ? ~(qm[i-1] ^ d[i]) : (qm[i-1] ^ d[i]);
        end
    endgenerate
    assign qm[8] = ~use_xnor;

    // Stage 2: DC balance, tracked by a running disparity count
    wire [3:0] n1q = qm[0] + qm[1] + qm[2] + qm[3] + qm[4] + qm[5] + qm[6] + qm[7];
    wire signed [4:0] diff = $signed({1'b0, n1q}) - 5'sd4;   // (ones - zeros) / 2
    reg  signed [4:0] cnt = 0;                                 // disparity / 2

    always @(posedge clk) begin
        if (!de && mode == 2'd2) begin
            cnt <= 0;
            q   <= terc4;
        end else if (!de && mode == 2'd3) begin
            cnt <= 0;
            q   <= gw;
        end else if (!de) begin
            cnt <= 0;
            case (c)
                2'b00: q <= 10'b1101010100;
                2'b01: q <= 10'b0010101011;
                2'b10: q <= 10'b0101010100;
                2'b11: q <= 10'b1010101011;
            endcase
        end else if (cnt == 0 || diff == 0) begin
            q   <= {~qm[8], qm[8], qm[8] ? qm[7:0] : ~qm[7:0]};
            cnt <= qm[8] ? cnt + diff : cnt - diff;
        end else if ((cnt > 0 && diff > 0) || (cnt < 0 && diff < 0)) begin
            q   <= {1'b1, qm[8], ~qm[7:0]};
            cnt <= cnt + $signed({4'b0, qm[8]}) - diff;
        end else begin
            q   <= {1'b0, qm[8], qm[7:0]};
            cnt <= cnt - $signed({4'b0, ~qm[8]}) + diff;
        end
    end
endmodule
