// Test bench for hdmi_tx: two frames of 720x576p50 timing and a test tone.
// Writes sym.txt (position, then the three channels' 10-bit characters);
// tools/sim_hdmi.py runs it and decodes the data islands.
`timescale 1ns/1ps
module tb;
  reg clk = 0; always #18.5 clk = ~clk;
  reg [9:0] hx = 0, vy = 0;
  always @(posedge clk) begin
    if (hx == 863) begin hx <= 0; vy <= (vy == 624) ? 0 : vy + 1; end else hx <= hx + 1;
  end
  wire de = hx < 720 && vy < 576;
  wire hs = !(hx >= 732 && hx < 796);
  wire vs = !(vy >= 581 && vy < 586);
  // a test tone: a 1 kHz square wave as the samples (right = inverted left)
  reg [10:0] ph = 0; reg tick = 0; reg [15:0] smp = 0; reg [5:0] n = 0;
  always @(posedge clk) begin
    tick <= 0;
    if (ph + 2 >= 1125) begin ph <= ph + 2 - 1125; tick <= 1; n <= (n == 47) ? 0 : n + 1;
      smp <= (n < 24) ? 16'h1234 : 16'hEDCC; end else ph <= ph + 2;
  end
  wire cp, cn; wire [2:0] dp, dn;
  hdmi_tx dut (.clk_pix(clk), .clk_ser(clk), .reset(1'b0), .r(8'h40), .g(8'h80), .b(8'hC0),
    .de(de), .hsync(hs), .vsync(vs), .hx(hx), .vy(vy), .aud_l(smp), .aud_r(~smp),
    .aud_tick(tick), .tmds_clk_p(cp), .tmds_clk_n(cn), .tmds_d_p(dp), .tmds_d_n(dn));
  reg [9:0] hx_p = 0, vy_p = 0;
  always @(posedge clk) begin hx_p <= hx; vy_p <= vy; end
  integer f;
  initial begin
    f = $fopen("sym.txt", "w");
    repeat (864 * 625 * 2 + 10) @(posedge clk) begin
      // sym is one clock behind the inputs: log with the previous position
      $fwrite(f, "%0d %0d %h %h %h\n", hx_p, vy_p, dut.sym[0], dut.sym[1], dut.sym[2]);
    end
    $fclose(f); $finish;
  end
endmodule
