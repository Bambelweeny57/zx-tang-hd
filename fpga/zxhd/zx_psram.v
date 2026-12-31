// HyperRAM controller for the Tang Nano 9K's in-package PSRAM (two 32 Mbit
// x8 HyperRAM dies, W955D8MBYA), with no DDR primitives: the fabric clock
// (67.5 MHz) runs at 8 times the PSRAM clock (8.4 MHz), so the controller
// changes DQ midway between CK edges and samples it as it likes.
//
// Both dies get the same clock, chip select and command, one on DQ[7:0] and
// the other on DQ[15:8], so together they act as one 16-bit-wide memory: a
// 16-bit word on every CK edge, two words (a "pair") per die address. Die
// addresses are 21 bits (2M pairs = 4M words = 8 MB).
//
// A transfer is 1 to 8 pairs (2 to 16 words) from a die address, short
// enough to keep chip select low for under 4 us (the device refreshes while
// it is high). Writes: the data starts wlat CK cycles after the command
// (settable from the link; 11 on the Tang, whose dies come up with latency
// 6, fixed, so doubled: the count includes the last command clock).
// Reads time themselves: the device toggles RWDS with each word, and the
// word is taken about half a CK edge later, whatever the latency.
//
// Interface: when !busy, pulse start with wr, addr, n (pairs, 0 = 8) and
// regs (register space: ID0 at 0x000000, CR0 at 0x000800). Write data: the
// controller shows the word index on widx and takes wdata, the same clock.
// Read data: rvalid for a clock with ridx and rdata.
module zx_psram (
    input             clk,            // 67.5 MHz
    input             start,
    input             wr,
    input             regs,
    input      [20:0] addr,
    input       [2:0] n,              // pairs, 0 = 8
    input       [4:0] wlat,           // write latency in CK cycles after the command
    output            busy,
    output reg        ready = 1'b0,   // the power-up wait is over
    output reg  [3:0] widx = 0,
    input      [15:0] wdata,
    output reg        rvalid = 1'b0,
    output reg  [3:0] ridx = 0,
    output reg [15:0] rdata = 0,
    output reg        timeout = 1'b0, // a read never got its data (sticky)
    output reg        lat2x = 1'b0,   // RWDS was high during the last command
    // the PSRAM pins
    output      [1:0] O_psram_ck,
    output      [1:0] O_psram_ck_n,
    output      [1:0] O_psram_cs_n,
    output      [1:0] O_psram_reset_n,
    inout       [1:0] IO_psram_rwds,
    inout      [15:0] IO_psram_dq
);
    reg        ck = 1'b0, cs_n = 1'b1, rst_n = 1'b0;
    reg        dq_oe = 1'b0, rwds_oe = 1'b0;
    reg [15:0] dq_out = 0;
    assign O_psram_ck      = {ck, ck};
    assign O_psram_ck_n    = {!ck, !ck};
    assign O_psram_cs_n    = {cs_n, cs_n};
    assign O_psram_reset_n = {rst_n, rst_n};
    assign IO_psram_dq     = dq_oe ? dq_out : 16'bz;
    assign IO_psram_rwds   = rwds_oe ? 2'b00 : 2'bzz;   // 0 = write every byte

    // inputs, registered at the pins
    reg [15:0] dq_in = 0;
    reg  [1:0] rw_in = 0;
    reg        rw_d = 1'b0;
    always @(posedge clk) begin
        dq_in <= IO_psram_dq;
        rw_in <= IO_psram_rwds;
        rw_d  <= rw_in[0];
    end

    localparam S_INIT = 3'd0, S_IDLE = 3'd1, S_SETUP = 3'd2, S_CMD = 3'd3,
               S_WRITE = 3'd4, S_READ = 3'd5, S_END = 3'd6;
    reg  [2:0] st = S_INIT;
    reg [16:0] wait_cnt = 0;
    reg  [1:0] ph = 0;            // 4 clocks per half CK cycle
    reg  [6:0] edge_n = 0;        // CK edges so far in this transfer
    reg  [6:0] data_edge = 0;     // first write data edge
    reg  [4:0] words = 0;         // words in this transfer
    reg [47:0] ca = 0;
    reg        t_wr = 1'b0;
    reg  [4:0] got = 0;
    reg  [2:0] cap = 0;           // capture pipeline after an RWDS edge
    reg        listen = 1'b0;

    assign busy = st != S_IDLE || start;

    // The device takes CA and write data on both CK edges; the controller
    // sets DQ at ph 2, two clocks before the edge at ph 0.
    // The write data window, worked out a clock ahead (edge_n only changes at
    // ph 0 and is used at ph 2): the sums and compares are too slow for one.
    reg in_data = 1'b0, last_data = 1'b0;
    always @(posedge clk) begin
        in_data   <= edge_n + 1'b1 >= data_edge && edge_n + 1'b1 < data_edge + words;
        last_data <= edge_n == data_edge + words - 1'b1;
    end

    always @(posedge clk) begin
        rvalid <= 1'b0;
        // An RWDS edge seen at rw_in: take DQ as sampled 2-3 clocks after it
        // (30-44 ns; the next edge comes 59 ns after it).
        cap    <= {cap[1:0], listen && (rw_in[0] != rw_d)};
        if (cap[1] && st == S_READ && got != words) begin
            rdata  <= dq_in;
            ridx   <= got[3:0];
            rvalid <= 1'b1;
            got    <= got + 1'b1;
        end

        case (st)
        S_INIT: begin                         // reset low 2 us, then wait 1 ms
            wait_cnt <= wait_cnt + 1'b1;
            if (wait_cnt == 17'd135) rst_n <= 1'b1;
            if (wait_cnt == 17'd67500) begin st <= S_IDLE; ready <= 1'b1; end
        end

        S_IDLE:
            if (start) begin
                t_wr      <= wr;
                words     <= {(n == 0), n, 1'b0};          // 2 * pairs
                data_edge <= 7'd7 + {1'b0, wlat, 1'b0};
                // CA: R/W#, address space, linear burst, then the address
                ca        <= {!wr, regs, 1'b1, 11'd0, addr[20:3], 13'd0, addr[2:0]};
                cs_n      <= 1'b0;
                dq_oe     <= 1'b1;
                dq_out    <= {2{!wr, regs, 1'b1, 5'd0}};
                ph        <= 0;
                edge_n    <= 0;
                got       <= 0;
                widx      <= 0;
                listen    <= 1'b0;
                st        <= S_SETUP;
            end

        S_SETUP: begin                        // CA byte 0 settles before the first edge
            ph <= ph + 1'b1;
            if (ph == 2'd3) begin
                ca <= {ca[39:0], 8'd0};
                st <= S_CMD;
            end
        end

        S_CMD, S_WRITE, S_READ: begin
            ph <= ph + 1'b1;
            if (ph == 2'd0) begin             // a CK edge
                ck     <= !ck;
                edge_n <= edge_n + 1'b1;
                if (edge_n == 7'd1) lat2x <= rw_in[0];
            end
            if (ph == 2'd2) begin             // set DQ for the next edge
                if (st == S_CMD) begin
                    if (edge_n < 7'd6) begin
                        dq_out <= {ca[47:40], ca[47:40]};
                        ca     <= {ca[39:0], 8'd0};
                    end else if (t_wr)
                        st <= S_WRITE;
                    else begin
                        st    <= S_READ;
                        dq_oe <= 1'b0;
                    end
                end
                if (st == S_WRITE || (st == S_CMD && edge_n >= 7'd6 && t_wr)) begin
                    // edge_n edges done: the next one is edge_n + 1
                    if (in_data) begin
                        dq_out  <= wdata;
                        rwds_oe <= 1'b1;
                        widx    <= widx + 1'b1;
                    end
                    if (last_data) st <= S_END;
                end
                if (st == S_READ) begin
                    if (edge_n == 7'd8) listen <= 1'b1;
                    if ((got == words && !ck) || edge_n == 7'd100) begin
                        if (got != words) timeout <= 1'b1;
                        st <= S_END;
                    end
                end
            end
        end

        S_END: begin                          // hold, then deselect
            ph <= ph + 1'b1;
            listen <= 1'b0;
            if (ph == 2'd3) begin
                cs_n    <= 1'b1;
                dq_oe   <= 1'b0;
                rwds_oe <= 1'b0;
                st      <= S_IDLE;
            end
        end

        default: st <= S_IDLE;
        endcase
    end
endmodule
