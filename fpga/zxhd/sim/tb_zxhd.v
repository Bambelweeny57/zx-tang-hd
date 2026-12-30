// Test bench for zx_core: a Spectrum's Z80 bus and the four 74LVC245s.
//
// The Z80 side runs a list of operations from ops.hex (written by
// tools/sim_zxhd.py): memory writes, OUTs, INs with an expected value, waits
// for a T-state in the frame, and frame captures. Between operations it does
// opcode fetches and refresh cycles, as a real Z80 would, so they can't be
// mistaken for writes.
//
// The '245s are modelled with 6 ns switching delays. The bench stops with an
// error if two drivers are ever on the shared pins (sb) at once, or if the
// data '245 drives the Spectrum's data bus while the Z80 is driving it.
//
// Captured frames (720 x 576 RGB) are written to frameN.rgb.
`timescale 1ps / 1ps
module tb;
    parameter MODEL128 = 0;
    localparam T_PS      = MODEL128 ? 281937 : 285714;     // 3.5469 or 3.5 MHz
    localparam FRAME_T   = MODEL128 ? 70908 : 69888;

    // ---- clocks: 67.5 MHz bus, 27 MHz pixels
    reg clk_bus = 0, clk_pix = 0;
    always #7407  clk_bus = !clk_bus;
    always #18519 clk_pix = !clk_pix;

    // ---- the Spectrum's bus
    reg  [15:0] za = 16'hFFFF;
    reg   [7:0] zd_out = 8'hFF;
    reg         zd_en = 0;                 // Z80 driving the data bus
    reg  iorq_n = 1, rd_n = 1, wr_n = 1, mreq_n = 1, m1_n = 1, int_n = 1, reset_n = 0;
    wire  [7:0] zd;
    assign zd = zd_en ? zd_out : 8'bz;

    // ---- the '245s (A side = FPGA's sb pins, B side = Spectrum)
    wire  [7:0] sb;
    wire oe_al_n, oe_ah_n, oe_d_n, dir_d;
    wire #6000 al_on = !oe_al_n;
    wire #6000 ah_on = !oe_ah_n;
    wire #6000 d_in  = !oe_d_n && !dir_d;   // Spectrum to FPGA
    wire #6000 d_out = !oe_d_n && dir_d;    // FPGA to Spectrum
    assign sb = al_on ? za[7:0]  : 8'bz;
    assign sb = ah_on ? za[15:8] : 8'bz;
    assign sb = d_in  ? zd       : 8'bz;
    assign zd = d_out ? sb       : 8'bz;
    pullup pu[7:0] (sb);

    // ---- the design
    reg  [9:0] x = 0, y = 0;
    wire [7:0] r, g, b;
    wire model128, ulaplus, driving;
    zx_core dut (
        .clk_bus(clk_bus), .clk_pix(clk_pix),
        .sb(sb), .oe_al_n(oe_al_n), .oe_ah_n(oe_ah_n), .oe_d_n(oe_d_n), .dir_d(dir_d),
        .iorq_n(iorq_n), .rd_n(rd_n), .wr_n(wr_n), .mreq_n(mreq_n), .m1_n(m1_n),
        .int_n(int_n), .reset_n(reset_n),
        .x(x), .y(y), .r(r), .g(g), .b(b),
        .model128_px(model128), .ulaplus_px(ulaplus), .driving(driving),
        .uart_rx(1'b1), .button(1'b0)
    );

    // ---- the PC link in control, with ENTER (half-row 6, bit 0) and SYMBOL
    // SHIFT (half-row 7, bit 1) held: IN from even ports must give those keys
    initial begin
        force dut.link.control = 1'b1;
        force dut.link.keys = 40'h1040000000;
    end

    // ---- contention checks
    integer errors = 0;
    wire fpga_drives = dut.bus.sb_oe;
    always @(*) begin
        if ((al_on + ah_on + d_in + fpga_drives) > 1) begin
            $display("ERROR %0t ps: %0d drivers on sb (al %b ah %b d %b fpga %b)",
                     $time, al_on + ah_on + d_in + fpga_drives, al_on, ah_on, d_in, fpga_drives);
            errors = errors + 1;
        end
        if (d_out && zd_en) begin
            $display("ERROR %0t ps: data '245 and Z80 both drive the data bus", $time);
            errors = errors + 1;
        end
    end

    // ---- Spectrum time: T-states since /INT, and /INT itself (32 T long)
    reg zclk = 0;
    always #(T_PS / 2) zclk = !zclk;
    integer tstate = FRAME_T - 1000;
    always @(posedge zclk) begin
        tstate <= (tstate == FRAME_T - 1) ? 0 : tstate + 1;
        int_n  <= !(tstate == FRAME_T - 1 || tstate < 31);
    end

    // ---- Z80 machine cycles (timing from the Z80 data sheet)
    reg [15:0] pc = 16'h8000;
    reg  [6:0] rreg = 0;

    task fetch;                          // M1: 4 T, opcode read then refresh
        begin
            @(posedge zclk) za <= pc; m1_n <= 0;
            @(negedge zclk) mreq_n <= 0; rd_n <= 0;
            @(posedge zclk);
            @(posedge zclk) mreq_n <= 1; rd_n <= 1; m1_n <= 1; za <= {9'd0, rreg};
            @(negedge zclk) mreq_n <= 0;
            @(posedge zclk);
            @(negedge zclk) mreq_n <= 1;
            pc = pc + 1; rreg = rreg + 1;
        end
    endtask

    task mem_write(input [15:0] a, input [7:0] d);   // 3 T
        begin
            @(posedge zclk) za <= a;
            @(negedge zclk) mreq_n <= 0; zd_out <= d; zd_en <= 1;
            @(posedge zclk);
            @(negedge zclk) wr_n <= 0;
            @(posedge zclk);
            @(negedge zclk) wr_n <= 1; mreq_n <= 1;
            #20000 zd_en <= 0;
        end
    endtask

    task io_write(input [15:0] a, input [7:0] d);    // 4 T (T1 T2 TW T3)
        begin
            @(posedge zclk) za <= a;
            @(negedge zclk) zd_out <= d; zd_en <= 1;
            @(posedge zclk) iorq_n <= 0; wr_n <= 0;
            @(posedge zclk);
            @(posedge zclk);
            @(negedge zclk) iorq_n <= 1; wr_n <= 1;
            #20000 zd_en <= 0;
        end
    endtask

    reg [7:0] in_value;
    task io_read(input [15:0] a, output [7:0] d);    // 4 T, data read at the end
        begin
            @(posedge zclk) za <= a;
            @(posedge zclk) iorq_n <= 0; rd_n <= 0;
            @(posedge zclk);
            @(posedge zclk);
            @(negedge zclk) d = zd; iorq_n <= 1; rd_n <= 1;
        end
    endtask

    // ---- picture capture: the same 864 x 625 timing as top.v
    always @(posedge clk_pix) begin
        if (x == 863) begin
            x <= 0;
            y <= (y == 624) ? 10'd0 : y + 1'b1;
        end else
            x <= x + 1'b1;
    end
    reg  [9:0] x3 [0:2];
    reg  [9:0] y3 [0:2];
    always @(posedge clk_pix) begin
        x3[0] <= x; x3[1] <= x3[0]; x3[2] <= x3[1];
        y3[0] <= y; y3[1] <= y3[0]; y3[2] <= y3[1];
    end

    integer capture_req = -1, capturing = -1, cap_file = 0;
    reg [8*16-1:0] cap_name;
    always @(posedge clk_pix) begin
        // r, g, b now belong to the pixel at (x3[2], y3[2])
        if (capturing < 0 && capture_req >= 0 && x3[2] == 0 && y3[2] == 0) begin
            capturing = capture_req;
            capture_req = -1;
            $sformat(cap_name, "frame%0d.rgb", capturing);
            cap_file = $fopen(cap_name, "wb");
        end
        if (capturing >= 0 && x3[2] < 720 && y3[2] < 576)
            $fwrite(cap_file, "%c%c%c", r, g, b);
        if (capturing >= 0 && x3[2] == 719 && y3[2] == 575) begin
            $fclose(cap_file);
            $display("%0t ps: captured frame %0d", $time, capturing);
            capturing = -1;
        end
    end

    // ---- the operation list
    // Each line (32 bits, hex): kind [31:28], addr [27:8], data [7:0]
    //   0 memory write   1 OUT   2 IN, expect data   3 capture the next output frame (data = number)
    //   4 wait for T-state addr of the frame          5 wait for the capture to finish
    //   6 check model128 == data                      7 check ulaplus == data
    reg [31:0] ops [0:65535];
    integer n, kind;
    reg [19:0] a;
    reg  [7:0] d;
    initial begin
        for (n = 0; n < 65536; n = n + 1) ops[n] = 32'hFFFFFFFF;
        $readmemh("ops.hex", ops);
        #2000000 reset_n = 1;                 // 2 us of reset
        for (n = 0; ops[n] !== 32'hFFFFFFFF; n = n + 1) begin
            kind = ops[n][31:28];
            a    = ops[n][27:8];
            d    = ops[n][7:0];
            case (kind)
            0: begin fetch; mem_write(a[15:0], d); end
            1: begin fetch; fetch; io_write(a[15:0], d); end
            2: begin
                fetch; fetch; io_read(a[15:0], in_value);
                if (in_value !== d) begin
                    $display("ERROR: IN (0x%h) gave %h, expected %h", a, in_value, d);
                    errors = errors + 1;
                end else
                    $display("IN (0x%h) = %h ok", a, in_value);
            end
            3: capture_req = d;
            4: while (tstate != a) @(posedge zclk);   // until the beam gets there
            5: begin
                while (capture_req >= 0 || capturing >= 0) fetch;
            end
            6: if (model128 !== d[0]) begin
                $display("ERROR: model128 is %b, expected %b", model128, d[0]);
                errors = errors + 1;
            end
            7: if (ulaplus !== d[0]) begin
                $display("ERROR: ulaplus is %b, expected %b", ulaplus, d[0]);
                errors = errors + 1;
            end
            endcase
        end
        $display("done: %0d operations, %0d errors", n, errors);
        $finish;
    end
endmodule
