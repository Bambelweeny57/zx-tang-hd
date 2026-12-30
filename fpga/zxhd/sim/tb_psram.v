// Test bench for the PSRAM path: zx_link + zx_hd + zx_psram against a
// behavioural model of the two HyperRAM dies. Over the serial line it writes
// and reads back the PSRAM, reads a configuration register and turns HD on;
// then it checks the test image drawn from the PSRAM, pixel by pixel.
// Run by tools/sim_psram.py; prints "PASS" or "FAIL ..." lines.
`timescale 1ns/1ps

// Two x8 HyperRAM dies side by side, as the controller drives them (same CK
// and CS#). LAT: initial latency in clocks; fixed latency, so always doubled.
// The latency is counted from the third CA clock, so the data starts 2 * LAT
// - 1 clocks after the 6 CA edges (as the W955D8MBYA on the Tang does: found
// on the board, 2026-12-30); output data and RWDS come TCKD after each edge.
module hyperram_model #(parameter LAT = 6, parameter TCKD = 5.0) (
    input  [1:0] ck,
    input  [1:0] cs_n,
    inout  [1:0] rwds,
    inout [15:0] dq
);
    reg [15:0] mem [0:65535];          // 32K pairs (both dies), enough for the test
    reg [47:0] ca = 0;
    integer    e = 0;
    reg        rw_oe = 0, rw_v = 0, dq_oe = 0;
    reg [15:0] dq_v = 0;
    assign rwds = rw_oe ? {rw_v, rw_v} : 2'bzz;
    assign dq   = dq_oe ? dq_v : 16'bz;
    integer writes = 0;

    wire        rd    = ca[47];
    wire        regsp = ca[46];
    wire [20:0] addr  = {ca[33:16], ca[2:0]};
    localparam  FIRST = 6 + 4 * LAT - 1;   // first data edge

    always @(negedge cs_n[0]) begin
        e = 0;
        #(TCKD) rw_oe = 1; rw_v = 1;        // RWDS high during CA: double latency
    end
    always @(posedge cs_n[0]) begin
        #(TCKD) rw_oe = 0; dq_oe = 0;
    end

    integer i;
    always @(ck[0]) if (!cs_n[0]) begin
        e = e + 1;
        if (e <= 6) ca = {ca[39:0], dq[7:0]};
        if (dq[15:8] !== dq[7:0] && e <= 6) $display("FAIL model: dies got different CA bytes");
        if (e == 6) begin
            if (ca[47]) #(TCKD) rw_v = 0;            // read: RWDS low in the latency
            else        #(TCKD) rw_oe = 0;           // write: the host drives it
        end else if (e >= FIRST) begin
            i = e - FIRST;
            if (!rd) begin
                if (rwds !== 2'b00) $display("FAIL model: RWDS %b during write data", rwds);
                mem[(addr * 2 + i) & 16'hFFFF] = dq;
                writes = writes + 1;
            end else begin
                #(TCKD);
                dq_oe = 1;
                rw_v  = ck[0];
                if (regsp) dq_v = (addr == 21'h800) ? (i[0] ? 16'h1F1F : 16'h8F8F) : 16'h0C0C;
                else       dq_v = mem[(addr * 2 + i) & 16'hFFFF];
            end
        end
    end
endmodule

module tb;
  reg clk_pix = 0; always #18.5185 clk_pix = ~clk_pix;   // 27 MHz
  reg clk_bus = 0; always #7.4074 clk_bus = ~clk_bus;    // 67.5 MHz
  localparam BIT = 234;

  // picture position, as top.v's counters (start a little above the paper)
  reg [9:0] x = 0, y = 88;
  always @(posedge clk_pix) begin
    if (x == 863) begin x <= 0; y <= (y == 624) ? 0 : y + 1; end
    else x <= x + 1;
  end

  reg rx = 1, button = 0;
  wire tx;
  wire [39:0] keys;
  wire control, ear, hd_on;
  wire ps_req, ps_wr, ps_regs, ps_ack, ps_ready, ps_timeout, ps_lat2x;
  wire [20:0] ps_addr; wire [2:0] ps_n; wire [4:0] ps_wlat;
  wire [255:0] ps_wbuf, ps_rbuf;
  wire [13:0] vaddr; wire [5:0] paddr; wire borrow;

  zx_link link (.clk(clk_pix), .rx(rx), .tx(tx), .x(x), .model128(1'b0), .page(6'h00),
                .border(3'd7), .umode(8'h00), .borrow(borrow), .vram_addr(vaddr), .vram_q(8'h00),
                .pal_addr(paddr), .pal_q(8'h00), .keys(keys), .control(control), .ear(ear),
                .button(button), .hd(hd_on),
                .ps_req(ps_req), .ps_wr(ps_wr), .ps_regs(ps_regs), .ps_addr(ps_addr), .ps_n(ps_n),
                .ps_wlat(ps_wlat), .ps_wbuf(ps_wbuf), .ps_ack(ps_ack), .ps_rbuf(ps_rbuf),
                .ps_ready(ps_ready), .ps_timeout(ps_timeout), .ps_lat2x(ps_lat2x));

  wire show; wire [7:0] r, g, b;
  wire [1:0] ck, ck_n, cs_n, rst_n, rwds; wire [15:0] dq;
  zx_hd hd (.clk_bus(clk_bus), .clk_pix(clk_pix), .x(x), .y(y), .hd_on(hd_on),
            .show(show), .r(r), .g(g), .b(b),
            .lk_req(ps_req), .lk_wr(ps_wr), .lk_regs(ps_regs), .lk_addr(ps_addr), .lk_n(ps_n),
            .lk_wlat(ps_wlat), .lk_wbuf(ps_wbuf), .lk_ack(ps_ack), .lk_rbuf(ps_rbuf),
            .ps_ready(ps_ready), .ps_timeout(ps_timeout), .ps_lat2x(ps_lat2x),
            .O_psram_ck(ck), .O_psram_ck_n(ck_n), .O_psram_cs_n(cs_n), .O_psram_reset_n(rst_n),
            .IO_psram_rwds(rwds), .IO_psram_dq(dq));
  pulldown (rwds[0]); pulldown (rwds[1]);
  hyperram_model ram (.ck(ck), .cs_n(cs_n), .rwds(rwds), .dq(dq));

  integer fails = 0;

  task send(input [7:0] v);
    integer i;
    begin
      rx = 0; repeat (BIT) @(posedge clk_pix);
      for (i = 0; i < 8; i = i + 1) begin rx = v[i]; repeat (BIT) @(posedge clk_pix); end
      rx = 1; repeat (BIT) @(posedge clk_pix);
    end
  endtask
  task recv(output [7:0] v, output ok);
    integer i, n;
    begin
      ok = 0; n = 0;
      while (tx && n < 2000000) begin @(posedge clk_pix); n = n + 1; end
      if (!tx) begin
        repeat (BIT / 2) @(posedge clk_pix);
        for (i = 0; i < 8; i = i + 1) begin repeat (BIT) @(posedge clk_pix); v[i] = tx; end
        repeat (BIT) @(posedge clk_pix);
        ok = tx;
      end
    end
  endtask
  task expect1(input [7:0] want, input [8*8-1:0] what);
    reg [7:0] v; reg ok;
    begin
      recv(v, ok);
      if (!ok || v !== want) begin
        $display("FAIL %0s: got %02x (ok %0d), want %02x", what, v, ok, want); fails = fails + 1;
      end
    end
  endtask

  // the test image: pixel (px, t) = word t * 256 + px
  function [15:0] pix(input integer t, input integer px);
    pix = (t * 16'h0123) ^ (px * 16'h0809) ^ 16'hA55A;
  endfunction

  // check every drawn pixel against the image (3 clocks behind x, y)
  reg [9:0] xd [0:2], yd [0:2];
  integer shown = 0, bad = 0, t, px;
  reg hd_check = 0;     // from the first whole frame with HD on
  reg [15:0] w;
  always @(posedge clk_pix) begin
    xd[0] <= x; xd[1] <= xd[0]; xd[2] <= xd[1];
    yd[0] <= y; yd[1] <= yd[0]; yd[2] <= yd[1];
  end
  always @(posedge clk_pix) begin
    #1;
    if (show && hd_check) begin
      t  = (yd[2] - 96) / 2;
      px = (xd[2] - 104) / 2;
      if (yd[2] < 96 || yd[2] >= 480 || xd[2] < 104 || xd[2] >= 616) begin
        if (bad < 5) $display("FAIL drawn outside the paper at %0d,%0d", xd[2], yd[2]);
        bad = bad + 1;
      end else begin
        w = pix(t, px);
        if (r !== {w[15:11], w[15:13]} || g !== {w[10:5], w[10:9]} || b !== {w[4:0], w[4:2]}) begin
          if (bad < 5) $display("FAIL pixel %0d,%0d: %02x%02x%02x want word %04x", px, t, r, g, b, w);
          bad = bad + 1;
        end
      end
      shown = shown + 1;
    end
  end

  integer i, k; reg [7:0] v; reg ok;
  reg [15:0] words [0:5];
  initial begin
    for (t = 0; t < 192; t = t + 1)
      for (px = 0; px < 256; px = px + 1)
        ram.mem[t * 256 + px] = pix(t, px);

    wait (ps_ready);
    repeat (100) @(posedge clk_pix);

    // write 3 pairs at die address 0x7F01 (outside the image), read them back
    for (i = 0; i < 6; i = i + 1) words[i] = 16'h1111 * (i + 1) ^ 16'h0F0F;
    send("W"); send(8'h01); send(8'h7F); send(8'h00); send(3);
    for (i = 0; i < 6; i = i + 1) begin send(words[i][7:0]); send(words[i][15:8]); end
    expect1("W", "W");
    for (i = 0; i < 6; i = i + 1)
      if (ram.mem[16'h7F01 * 2 + i] !== words[i]) begin
        $display("FAIL PSRAM word %0d: %04x, want %04x", i, ram.mem[16'h7F01 * 2 + i], words[i]);
        fails = fails + 1;
      end
    send("Q"); send(8'h01); send(8'h7F); send(8'h00); send(3);
    for (i = 0; i < 6; i = i + 1) begin
      expect1(words[i][7:0], "Q lo"); expect1(words[i][15:8], "Q hi");
    end

    // configuration register 0 (register space, 0x800)
    send("Q"); send(8'h00); send(8'h08); send(8'h80); send(1);
    expect1(8'h8F, "CR0 0"); expect1(8'h8F, "CR0 1"); expect1(8'h1F, "CR0 2"); expect1(8'h1F, "CR0 3");

    // status: PSRAM ready, no timeout, double latency seen
    send("S");
    for (i = 0; i < 8; i = i + 1) begin
      recv(v, ok);
      if (i == 5 && v !== 8'h50) begin $display("FAIL S flags %02x, want 50", v); fails = fails + 1; end
    end

    // HD on: wait for the paper to come round, then a whole paper
    send("D"); send(1); expect1("D", "D");
    if (!hd_on) begin $display("FAIL HD not on"); fails = fails + 1; end
    wait (y == 90); hd_check = 1;
    wait (y == 482);
    if (shown != 512 * 384) begin $display("FAIL %0d pixels drawn, want %0d", shown, 512 * 384); fails = fails + 1; end
    if (bad != 0) begin $display("FAIL %0d wrong pixels", bad); fails = fails + 1; end
    $display("drawn %0d pixels, %0d wrong", shown, bad);

    // a button press turns it off again
    @(negedge clk_pix) button = 1; @(negedge clk_pix) button = 0;
    @(posedge clk_pix);
    if (hd_on) begin $display("FAIL the button didn't turn HD off"); fails = fails + 1; end
    if (ps_timeout) begin $display("FAIL a PSRAM read timed out"); fails = fails + 1; end

    if (fails == 0) $display("PASS"); else $display("FAIL %0d", fails);
    $finish;
  end
endmodule
