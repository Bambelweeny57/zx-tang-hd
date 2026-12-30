// Test bench for zx_link: sends commands over the serial line as the PC
// would and checks the answers, the keys and the tape's EAR pulses.
// Run by tools/sim_link.py; prints "PASS" or "FAIL ..." lines.
`timescale 1ns/1ps
module tb;
  reg clk = 0; always #18.5185 clk = ~clk;   // 27 MHz
  localparam BIT = 234;                      // clocks a bit

  reg [9:0] x = 0;
  always @(posedge clk) x <= (x == 863) ? 0 : x + 1;

  // model RAMs: screen byte = low byte of its address ^ 0x5A, palette = index + 0x40
  wire        borrow;
  wire [13:0] vaddr;
  wire  [5:0] paddr;
  reg   [7:0] vq = 0, pq = 0;
  always @(posedge clk) begin
    vq <= vaddr[7:0] ^ 8'h5A ^ {2'b0, vaddr[13:8]};
    pq <= {2'b0, paddr} + 8'h40;
  end
  // the picture must not get a borrowed address outside the blanking
  integer fails = 0;

  reg rx = 1;
  wire tx;
  wire [39:0] keys;
  wire control, ear;
  zx_link dut (.clk(clk), .rx(rx), .tx(tx), .x(x), .model128(1'b1), .page(6'h0F),
               .border(3'd5), .umode(8'h01), .borrow(borrow), .vram_addr(vaddr), .vram_q(vq),
               .pal_addr(paddr), .pal_q(pq), .keys(keys), .control(control), .ear(ear),
               .button(1'b0), .ps_ack(1'b0), .ps_rbuf(256'd0), .ps_ready(1'b0),
               .ps_timeout(1'b0), .ps_lat2x(1'b0));

  task send(input [7:0] b);
    integer i;
    begin
      rx = 0; repeat (BIT) @(posedge clk);
      for (i = 0; i < 8; i = i + 1) begin rx = b[i]; repeat (BIT) @(posedge clk); end
      rx = 1; repeat (BIT) @(posedge clk);
    end
  endtask

  // receive one byte from tx (waits up to 'limit' clocks for the start bit)
  task recv(output [7:0] b, output ok);
    integer i, n;
    begin
      ok = 0; n = 0;
      while (tx && n < 2000000) begin @(posedge clk); n = n + 1; end
      if (!tx) begin
        repeat (BIT / 2) @(posedge clk);
        for (i = 0; i < 8; i = i + 1) begin repeat (BIT) @(posedge clk); b[i] = tx; end
        repeat (BIT) @(posedge clk);
        ok = tx;
      end
    end
  endtask

  task expect_bytes(input integer n, input [8*16-1:0] want, input [8*8-1:0] what);
    integer i; reg [7:0] b; reg ok;
    begin
      for (i = 0; i < n; i = i + 1) begin
        recv(b, ok);
        if (!ok || b !== want[8*(n-1-i) +: 8]) begin
          $display("FAIL %0s byte %0d: got %02x (ok %0d), want %02x", what, i, b, ok, want[8*(n-1-i) +: 8]);
          fails = fails + 1;
        end
      end
    end
  endtask

  // EAR edges, timed in T-states (3.5 MHz)
  realtime last_edge = 0;
  integer edges = 0;
  real lens [0:15];
  always @(ear) begin
    if (edges < 16) lens[edges] = ($realtime - last_edge) * 3.5 / 1000.0;
    last_edge = $realtime;
    edges = edges + 1;
  end

  integer i, j; reg [7:0] b; reg ok;
  initial begin
    repeat (1000) @(posedge clk);

    send("H"); expect_bytes(4, "ZXHD", "H");
    send("S"); expect_bytes(8, {8'h53, 8'h01, 8'h0F, 8'h05, 8'h01, 8'h00, 8'h00, 8'h08}, "S");

    // read 20 screen bytes from 0x1AF8
    send("R"); send(8'hF8); send(8'h1A); send(20); send(0);
    for (i = 0; i < 20; i = i + 1) begin
      recv(b, ok);
      j = 14'h1AF8 + i;
      if (!ok || b !== ((j & 8'hFF) ^ 8'h5A ^ (j >> 8))) begin
        $display("FAIL R byte %0d: got %02x, want %02x", i, b, (j & 8'hFF) ^ 8'h5A ^ (j >> 8)); fails = fails + 1;
      end
    end
    send("P");
    for (i = 0; i < 64; i = i + 1) begin
      recv(b, ok);
      if (!ok || b !== i + 8'h40) begin $display("FAIL P %0d: %02x", i, b); fails = fails + 1; end
    end

    // keys: row 6 bit 0 (ENTER), row 7 bit 1 (SYMBOL SHIFT); control on
    send("K"); send(0); send(0); send(0); send(0); send(0); send(0); send(8'h01); send(8'h02);
    expect_bytes(1, "K", "K");
    send("O"); send(1); expect_bytes(1, "O", "O");
    if (keys !== 40'h1040000000) begin
      $display("FAIL keys %010x", keys); fails = fails + 1;
    end
    if (!control) begin $display("FAIL control not on"); fails = fails + 1; end

    // tape: EAR low, then pulses 2168, 667, 735, 855 and a held 1000 (no flip), then 1710
    send("E"); send(0); expect_bytes(1, "E", "E");
    edges = 0; last_edge = $realtime;
    send("T"); send(6);
    send(8'h78); send(8'h08);   // 2168
    send(8'h9B); send(8'h02);   // 667
    send(8'hDF); send(8'h02);   // 735
    send(8'h57); send(8'h03);   // 855
    send(8'hE8); send(8'h83);   // 1000, keep level
    send(8'hAE); send(8'h06);   // 1710
    expect_bytes(1, "T", "T");      // then the free count: the player is already taking them
    recv(b, ok); recv(b, ok);
    repeat (27 * 8000) @(posedge clk);
    // edges[0] is from the start, the rest are pulse lengths (the held 1000
    // adds to the 1710 after it: 5 edges)
    if (edges != 5) begin $display("FAIL tape: %0d edges, want 5", edges); fails = fails + 1; end
    else begin
      if (lens[1] < 664 || lens[1] > 670) begin $display("FAIL pulse 667: %f", lens[1]); fails = fails + 1; end
      if (lens[2] < 732 || lens[2] > 738) begin $display("FAIL pulse 735: %f", lens[2]); fails = fails + 1; end
      if (lens[3] < 852 || lens[3] > 858) begin $display("FAIL pulse 855: %f", lens[3]); fails = fails + 1; end
      if (lens[4] < 2706 || lens[4] > 2714) begin $display("FAIL pulse 1000+1710: %f", lens[4]); fails = fails + 1; end
      $display("pulses (T): %0.1f %0.1f %0.1f %0.1f", lens[1], lens[2], lens[3], lens[4]);
    end
    if (fails == 0) $display("PASS"); else $display("FAIL %0d", fails);
    $finish;
  end

  // the borrowed address must only be used in the blanking
  always @(posedge clk) if (borrow && x < 724) begin $display("FAIL borrow at x %0d", x); fails = fails + 1; end
endmodule
