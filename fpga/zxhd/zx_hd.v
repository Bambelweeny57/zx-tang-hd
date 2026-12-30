// HD: the PSRAM and what is drawn from it.
//
// Stage 1 (V1.0): a 256 x 192 test image in the PSRAM (RGB565, line t at
// die address t * 128, 256 words) is drawn over the Spectrum's screen area
// while HD is on. Each line is fetched into a two-line buffer in the two
// output lines before it is shown (16 reads of 16 words, about 46 us of the
// 64). The PC link reads and writes the PSRAM between the fetches.
//
// PSRAM side on clk_bus (67.5 MHz), picture side on clk_pix (27 MHz). The
// picture is three clocks behind x and y, as zx_video's.
module zx_hd (
    input             clk_bus,
    input             clk_pix,
    // picture side (clk_pix)
    input       [9:0] x,
    input       [9:0] y,
    input             hd_on,
    output reg        show = 1'b0,    // draw r, g, b instead of the normal picture
    output reg  [7:0] r = 0,
    output reg  [7:0] g = 0,
    output reg  [7:0] b = 0,
    // the PC link (its signals are in clk_pix but held while a request is open)
    input             lk_req,         // toggles for each request
    input             lk_wr,
    input             lk_regs,
    input      [20:0] lk_addr,
    input       [2:0] lk_n,
    input       [4:0] lk_wlat,
    input     [255:0] lk_wbuf,        // 16 words to write
    output reg        lk_ack = 1'b0,  // = lk_req once the request is done
    output reg [255:0] lk_rbuf = 0,   // the words read
    output            ps_ready,
    output            ps_timeout,
    output            ps_lat2x,
    // the PSRAM pins
    output      [1:0] O_psram_ck,
    output      [1:0] O_psram_ck_n,
    output      [1:0] O_psram_cs_n,
    output      [1:0] O_psram_reset_n,
    inout       [1:0] IO_psram_rwds,
    inout      [15:0] IO_psram_dq
);
    localparam PAPER_X0 = 104, PAPER_Y0 = 96;

    // ================= picture side
    // Ask for line t two output lines before it is shown (y = 94 + 2t).
    reg       v_req = 1'b0;
    reg [7:0] v_line = 0;
    wire [9:0] yq = y - (PAPER_Y0 - 2);
    always @(posedge clk_pix)
        if (x == 0 && !y[0] && y >= PAPER_Y0 - 2 && y < PAPER_Y0 + 382) begin
            v_line <= yq[8:1];
            v_req  <= !v_req;
        end

    wire [9:0] yy = y - PAPER_Y0;
    wire [9:0] xx = x - PAPER_X0;
    wire in_paper = y >= PAPER_Y0 && y < PAPER_Y0 + 384 && x >= PAPER_X0 && x < PAPER_X0 + 512;
    wire [8:0]  lb_raddr = {yy[1], xx[8:1]};
    wire [15:0] lb_q;

    reg        sel1 = 1'b0, sel2 = 1'b0;
    reg [15:0] w2 = 0;
    always @(posedge clk_pix) begin
        sel1 <= in_paper && hd_on;
        sel2 <= sel1;
        w2   <= lb_q;
        show <= sel2;
        r    <= {w2[15:11], w2[15:13]};
        g    <= {w2[10:5],  w2[10:9]};
        b    <= {w2[4:0],   w2[4:2]};
    end

    // ================= PSRAM side
    reg [2:0] s_vreq = 0, s_lreq = 0;
    reg [1:0] s_on = 0;
    always @(posedge clk_bus) begin
        s_vreq <= {s_vreq[1:0], v_req};
        s_lreq <= {s_lreq[1:0], lk_req};
        s_on   <= {s_on[0], hd_on};
    end

    reg        vpend = 1'b0;
    reg  [7:0] vline = 0;
    reg  [3:0] vburst = 0;

    reg        start = 1'b0, p_wr = 1'b0, p_regs = 1'b0, owner_link = 1'b0, active = 1'b0;
    reg [20:0] p_addr = 0;
    reg  [2:0] p_n = 0;
    wire       busy, rvalid;
    wire [3:0] widx, ridx;
    wire [15:0] rdata;

    zx_psram psram (
        .clk(clk_bus), .start(start), .wr(p_wr), .regs(p_regs), .addr(p_addr), .n(p_n),
        .wlat(lk_wlat), .busy(busy), .ready(ps_ready),
        .widx(widx), .wdata(lk_wbuf[{widx, 4'd0} +: 16]),
        .rvalid(rvalid), .ridx(ridx), .rdata(rdata),
        .timeout(ps_timeout), .lat2x(ps_lat2x),
        .O_psram_ck(O_psram_ck), .O_psram_ck_n(O_psram_ck_n), .O_psram_cs_n(O_psram_cs_n),
        .O_psram_reset_n(O_psram_reset_n), .IO_psram_rwds(IO_psram_rwds), .IO_psram_dq(IO_psram_dq)
    );

    // the line buffer: two lines of 256 words
    reg        lb_we = 1'b0;
    reg  [8:0] lb_waddr = 0;
    reg [15:0] lb_wdata = 0;
    ram_2c #(.AW(9), .DW(16)) linebuf (
        .wclk(clk_bus), .we(lb_we), .waddr(lb_waddr), .wdata(lb_wdata),
        .rclk(clk_pix), .raddr(lb_raddr), .rdata(lb_q)
    );

    always @(posedge clk_bus) begin
        start <= 1'b0;
        lb_we <= 1'b0;

        // a new line wanted (the old one is dropped if it isn't done)
        if (s_vreq[2] != s_vreq[1]) begin
            vline  <= v_line;               // held for 64 us: safe to take
            vburst <= 0;
            vpend  <= s_on[1];
        end

        if (rvalid) begin
            if (owner_link)
                lk_rbuf[{ridx, 4'd0} +: 16] <= rdata;
            else begin
                lb_we    <= 1'b1;
                lb_waddr <= {vline[0], vburst, ridx};
                lb_wdata <= rdata;
            end
        end

        if (active && !busy && !start) begin            // a transfer has finished
            active <= 1'b0;
            if (owner_link)
                lk_ack <= s_lreq[1];
            else begin
                vburst <= vburst + 1'b1;
                if (vburst == 4'd15) vpend <= 1'b0;
            end
        end else if (!active && !busy && ps_ready) begin
            if (vpend && s_vreq[2] == s_vreq[1]) begin
                start      <= 1'b1;
                active     <= 1'b1;
                owner_link <= 1'b0;
                p_wr       <= 1'b0;
                p_regs     <= 1'b0;
                p_addr     <= {6'd0, vline, vburst, 3'd0};
                p_n        <= 3'd0;             // 8 pairs, 16 words
            end else if (s_lreq[1] != lk_ack) begin
                start      <= 1'b1;
                active     <= 1'b1;
                owner_link <= 1'b1;
                p_wr       <= lk_wr;
                p_regs     <= lk_regs;
                p_addr     <= lk_addr;
                p_n        <= lk_n;
            end
        end
    end
endmodule
