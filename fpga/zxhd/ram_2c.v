// Simple dual-port RAM with separate write and read clocks; yosys maps it to
// the GW1NR-9's block RAM. The read data appears one read clock after the
// address.
module ram_2c #(
    parameter AW = 14,
    parameter DW = 8
) (
    input               wclk,
    input               we,
    input      [AW-1:0] waddr,
    input      [DW-1:0] wdata,
    input               rclk,
    input      [AW-1:0] raddr,
    output reg [DW-1:0] rdata
);
    reg [DW-1:0] mem [0:(1 << AW) - 1];

    // Start cleared. The block RAM is zero after configuration anyway, so this
    // is for simulation only (yosys won't unroll a loop this long).
`ifndef SYNTHESIS
    integer i;
    initial for (i = 0; i < (1 << AW); i = i + 1) mem[i] = {DW{1'b0}};
`endif

    always @(posedge wclk)
        if (we) mem[waddr] <= wdata;

    always @(posedge rclk)
        rdata <= mem[raddr];
endmodule
