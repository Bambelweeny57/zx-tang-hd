// Do-nothing stand-ins for the Gowin primitives, for simulating hdmi_tx.
module OSER10 #(parameter GSREN="false", parameter LSREN="true") (output Q,
  input D0,D1,D2,D3,D4,D5,D6,D7,D8,D9, input PCLK, FCLK, RESET);
  assign Q = 1'b0;
endmodule
module ELVDS_OBUF (input I, output O, OB); assign O = I; assign OB = ~I; endmodule
