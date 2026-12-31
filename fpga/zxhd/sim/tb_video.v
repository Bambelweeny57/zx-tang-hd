// Test bench for zx_video on its own: a screen loaded from vram.hex (bank 5,
// 6912 bytes), smoothing on or off (SMOOTH), one frame of the screen area
// written to frame.hex as RRGGBB per output pixel, rows y 96-479, x 104-615.
// tools/sim_video.py makes the screen and checks the frame against Scale2x.
`timescale 1ns/1ps
module tb;
  parameter SMOOTH = 1;
  reg clk = 0; always #18.5185 clk = ~clk;

  reg [9:0] x = 0, y = 0;
  always @(posedge clk) begin
    if (x == 863) begin x <= 0; y <= (y == 624) ? 0 : y + 1; end
    else x <= x + 1;
  end

  reg [7:0] mem [0:16383];
  initial $readmemh("vram.hex", mem);
  wire [13:0] vaddr; reg [7:0] vq = 0;
  always @(posedge clk) vq <= mem[vaddr];

  wire [11:0] laddr; wire [5:0] paddr;
  wire [7:0] r, g, b;
  zx_video dut (.clk(clk), .x(x), .y(y), .model128(1'b0), .screen7(1'b0), .ulaplus_on(1'b0),
                .flash(1'b0), .bord_writing(1'b0), .smooth(SMOOTH[0]),
                .vram_addr(vaddr), .vram_q(vq),
                .log_addr(laddr), .log_q(32'd0), .log_cnt0(12'd0), .log_cnt1(12'd0),
                .pal_addr(paddr), .pal_q(8'h00),
                .r(r), .g(g), .b(b));

  // the colour comes 3 clocks after x, y
  reg [9:0] xd [0:2], yd [0:2];
  always @(posedge clk) begin
    xd[0] <= x; xd[1] <= xd[0]; xd[2] <= xd[1];
    yd[0] <= y; yd[1] <= yd[0]; yd[2] <= yd[1];
  end

  integer f, frames = 0;
  initial f = $fopen("frame.hex", "w");
  always @(posedge clk) begin
    #1;
    if (frames == 1 && yd[2] >= 96 && yd[2] < 480 && xd[2] >= 104 && xd[2] < 616)
      $fdisplay(f, "%02x%02x%02x", r, g, b);
    if (x == 0 && y == 0) begin
      frames = frames + 1;
      if (frames == 2) begin $fclose(f); $finish; end
    end
  end
endmodule
