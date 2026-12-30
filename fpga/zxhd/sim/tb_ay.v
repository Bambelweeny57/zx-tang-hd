// Test bench for zx_audio's AY (zx_ay): writes the AY's registers as the bus
// side would, one scenario after another, and logs every 48 kHz sample to
// ay.txt ("S n" at each scenario's start, then "left right" per sample).
// tools/sim_ay.py runs it and measures pitch, level and stereo.
`timescale 1ns/1ps
module tb;
  reg clk = 0; always #18.5 clk = ~clk;   // 27 MHz

  reg model128 = 1, ay_wr = 0, ay_reset = 1;
  reg [3:0] ay_reg = 0;
  reg [7:0] ay_data = 0;
  wire [15:0] left, right;
  wire tick;
  zx_audio dut (.clk(clk), .enable(1'b1), .model128(model128), .beeper(1'b0),
                .ay_wr(ay_wr), .ay_reg(ay_reg), .ay_data(ay_data), .ay_reset(ay_reset),
                .left(left), .right(right), .tick(tick));

  integer f, scen = -1;
  always @(posedge clk) if (tick && scen >= 0)
    $fwrite(f, "%0d %0d\n", $signed(left), $signed(right));

  task wr(input [3:0] r, input [7:0] d);
    begin
      ay_reg = r; ay_data = d; ay_wr = !ay_wr;
      repeat (100) @(posedge clk);
    end
  endtask

  task start(input integer n);
    begin
      ay_reset = 1; repeat (10) @(posedge clk); ay_reset = 0; repeat (10) @(posedge clk);
      scen = n; $fwrite(f, "S %0d\n", n);
    end
  endtask

  task run_ms(input integer ms);
    repeat (ms * 27000) @(posedge clk);
  endtask

  initial begin
    f = $fopen("ay.txt", "w");
    // 0: channel A tone, period 424 (middle C on a 128K): left only
    start(0); wr(0, 8'd168); wr(1, 8'd1); wr(7, 8'h3E); wr(8, 8'd15); run_ms(40);
    // 1: channel C tone, period 100: right only
    start(1); wr(4, 8'd100); wr(7, 8'h3B); wr(10, 8'd15); run_ms(40);
    // 2: channel B tone, period 212, volume 12: both sides, equal
    start(2); wr(2, 8'd212); wr(7, 8'h3D); wr(9, 8'd12); run_ms(40);
    // 3: A as the envelope, triangle (shape 14), period 16, tone and noise off
    start(3); wr(11, 8'd16); wr(7, 8'h3F); wr(8, 8'h10); wr(13, 8'd14); run_ms(40);
    // 4: sawtooth down (shape 8), period 16
    start(4); wr(11, 8'd16); wr(7, 8'h3F); wr(8, 8'h10); wr(13, 8'd8); run_ms(40);
    // 5: one decay (shape 0), period 16: then silence
    start(5); wr(11, 8'd16); wr(7, 8'h3F); wr(8, 8'h10); wr(13, 8'd0); run_ms(40);
    // 6: noise on A, period 1
    start(6); wr(6, 8'd1); wr(7, 8'h37); wr(8, 8'd15); run_ms(40);
    // 7: a 48K's 1.75 MHz: channel A, period 424
    model128 = 0;
    start(7); wr(0, 8'd168); wr(1, 8'd1); wr(7, 8'h3E); wr(8, 8'd15); run_ms(40);
    $fclose(f);
    $finish;
  end
endmodule
