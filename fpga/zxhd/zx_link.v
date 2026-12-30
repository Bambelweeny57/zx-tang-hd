// The PC link: a serial port through the Tang Nano's USB chip (the COM port
// next to its JTAG), 115200 baud 8N1, run on the 27 MHz pixel clock.
// tools/link.py speaks it.
//
// Commands (one byte, then its arguments); every command is answered:
//   'H'                 -> "ZXHD"
//   'S'                 -> 'S', model128, page (0x7FFD), border, ULAplus mode,
//                          flags (bit 0 PC in control, bit 1 EAR, bit 2 tape
//                          playing), tape FIFO free (2 bytes, little-endian)
//   'R' a(2) n(2)       -> n bytes of the shadow screen from a (bank 5 at
//                          0x0000, bank 7 at 0x2000)
//   'P'                 -> the 64 ULAplus palette entries
//   'K' r0..r7          -> 'K'. The key matrix: row r = half-row r of the
//                          Spectrum's keyboard (A8 low = row 0 .. A15 = row 7),
//                          bits 0-4 the keys, 1 = pressed
//   'O' b               -> 'O'. Bit 0: the PC is in control (answers IN from
//                          even ports, as the ULA, with these keys and the
//                          tape's EAR bit). Only on machines where that's
//                          safe (48K, 128K, Harlequin: not a +2A/+3).
//   'T' n w(2) * n      -> 'T', free (2 bytes). n (1-255) pulse words into
//                          the tape FIFO: bits 14-0 a length in T-states at
//                          3.5 MHz (0 counts as 1), bit 15 set = keep the EAR
//                          level after it (for long pauses), else it flips.
//   'E' b               -> 'E'. Empty the tape FIFO, EAR level = bit 0.
//   'W' a(3) n w(2)*2n  -> 'W' once written. n pairs (1-8, 0 = 8) of 16-bit
//                          words into the PSRAM from die address a (bits
//                          20-0; bit 23 = register space)
//   'Q' a(3) n          -> 4n bytes: n pairs of words read from the PSRAM
//   'L' b               -> 'L'. PSRAM write latency: CK cycles from the
//                          command to the data (bits 4-0)
//   'D' b               -> 'D'. Bit 0: HD on (Scale2x smoothing); the Tang's
//                          buttons also turn it on and off. Bit 1: show the
//                          PSRAM's test image over the screen
//
// 'S' flags also give: bit 3 HD on, bit 4 PSRAM ready, bit 5 a PSRAM read
// timed out (sticky), bit 6 RWDS showed double latency, bit 7 the test image
// on.
//
// The screen and palette RAMs' read ports belong to the picture; the link
// borrows them while the picture is in its horizontal blanking.
module zx_link (
    input             clk,          // 27 MHz
    input             rx,
    output            tx,
    input       [9:0] x,            // the picture's position
    // status, already in this clock domain
    input             model128,
    input       [5:0] page,
    input       [2:0] border,
    input       [7:0] umode,
    // the borrowed read ports
    output            borrow,       // the link owns the read ports this clock
    output reg [13:0] vram_addr = 0,
    input       [7:0] vram_q,
    output reg  [5:0] pal_addr = 0,
    input       [7:0] pal_q,
    // to the bus side
    output reg [39:0] keys = 0,     // 1 = pressed
    output reg        control = 1'b0,
    output reg        ear = 1'b0,
    // HD
    input             button,        // a pulse for each press
    output reg        hd = 1'b0,     // off at power-up
    output reg        img = 1'b0,    // the PSRAM test image
    // the PSRAM, through zx_hd (its side in the bus clock domain)
    output reg        ps_req = 1'b0, // toggles for each request
    output reg        ps_wr = 1'b0,
    output reg        ps_regs = 1'b0,
    output reg [20:0] ps_addr = 0,
    output reg  [2:0] ps_n = 0,
    output reg  [4:0] ps_wlat = 5'd11,
    output    [255:0] ps_wbuf,
    input             ps_ack,        // = ps_req once done (bus clock domain)
    input     [255:0] ps_rbuf,       // held once acknowledged
    input             ps_ready,
    input             ps_timeout,
    input             ps_lat2x
);
    reg [15:0] wbuf [0:15];
    genvar gi;
    generate for (gi = 0; gi < 16; gi = gi + 1) begin : wb
        assign ps_wbuf[gi*16 +: 16] = wbuf[gi];
    end endgenerate
    reg [1:0] s_ack = 0, s_ready = 0, s_tout = 0, s_l2x = 0;
    always @(posedge clk) begin
        s_ack   <= {s_ack[0], ps_ack};
        s_ready <= {s_ready[0], ps_ready};
        s_tout  <= {s_tout[0], ps_timeout};
        s_l2x   <= {s_l2x[0], ps_lat2x};
    end

    // ---- serial port
    localparam DIV = 234;           // 27 MHz / 115200 = 234.4 (0.16% off)
    wire [7:0] rx_data;
    wire       rx_ok;
    reg  [7:0] tx_data = 0;
    reg        tx_go = 1'b0;
    wire       tx_busy;
    link_uart #(.DIV(DIV)) uart (.clk(clk), .rx(rx), .tx(tx), .rx_data(rx_data), .rx_ok(rx_ok),
                                 .tx_data(tx_data), .tx_go(tx_go), .tx_busy(tx_busy));

    // ---- the read ports, during horizontal blanking
    assign borrow = x >= 10'd724 && x < 10'd856;

    // ---- tape FIFO and player
    reg  [11:0] wr = 0, rd = 0;     // one bit more than the address: full or empty
    reg         fifo_we = 1'b0;
    reg  [15:0] fifo_wdata = 0;
    wire [15:0] fifo_q;
    ram_2c #(.AW(11), .DW(16)) fifo (
        .wclk(clk), .we(fifo_we), .waddr(wr[10:0]), .wdata(fifo_wdata),
        .rclk(clk), .raddr(rd[10:0]), .rdata(fifo_q)
    );
    wire [11:0] used = wr - rd;
    wire [11:0] free = 12'd2048 - used;

    // 3.5 MHz T-states from 27 MHz: 7 / 54
    reg [5:0] tph = 0;
    wire ttick = tph + 6'd7 >= 6'd54;
    always @(posedge clk) tph <= ttick ? tph + 6'd7 - 6'd54 : tph + 6'd7;

    // A word written at wr is in the RAM a clock later, and the RAM's output
    // shows it a clock after that: avail lags used by one clock for that.
    reg avail = 1'b0;
    always @(posedge clk) begin
        if (fifo_we) wr <= wr + 1'b1;
        avail <= used != 0;
    end

    reg [14:0] cnt = 0;
    reg        busy = 1'b0, keep = 1'b0, q_ok = 1'b0;
    reg        tape_clear = 1'b0, clear_level = 1'b0;
    always @(posedge clk) begin
        q_ok <= 1'b1;                       // fifo_q is mem[rd] one clock after rd moves
        if (tape_clear) begin
            rd   <= wr;
            busy <= 1'b0;
            ear  <= clear_level;
            q_ok <= 1'b0;
        end else if (!busy) begin
            if (avail && used != 0 && q_ok) begin
                cnt  <= (fifo_q[14:0] == 0) ? 15'd1 : fifo_q[14:0];
                keep <= fifo_q[15];
                busy <= 1'b1;
                rd   <= rd + 1'b1;
                q_ok <= 1'b0;
            end
        end else if (ttick) begin
            if (cnt == 15'd1) begin
                busy <= 1'b0;
                if (!keep) ear <= !ear;
            end else
                cnt <= cnt - 1'b1;
        end
    end

    // ---- commands
    localparam C_IDLE = 4'd0, C_ARGS = 4'd1, C_TAPE = 4'd2, C_REPLY = 4'd3,
               C_FETCH = 4'd4, C_WAIT = 4'd5, C_SEND = 4'd6,
               C_PSDATA = 4'd7, C_PSGO = 4'd8, C_PSWAIT = 4'd9;
    reg  [5:0] pbyte = 0, plast = 0;
    reg  [3:0] cs = C_IDLE;
    reg  [7:0] cmd = 0;
    reg  [3:0] nargs = 0, argi = 0;
    reg  [7:0] arg [0:7];
    reg  [7:0] tape_n = 0;
    reg        tape_hi = 1'b0;
    reg  [7:0] tape_lo = 0;
    reg [15:0] rcount = 0, ridx = 0;    // reply bytes: how many, which
    reg  [7:0] rbyte = 0;
    reg  [1:0] fetch = 0;

    function [3:0] args_of(input [7:0] c);
        case (c)
            "R", "W", "Q": args_of = 4'd4;
            "K": args_of = 4'd8;
            "O", "E", "T", "L", "D": args_of = 4'd1;
            default: args_of = 4'd0;
        endcase
    endfunction

    // the n-th reply byte of a fixed reply (not R or P)
    function [7:0] fixed(input [7:0] c, input [3:0] i);
        case (c)
            "H": case (i) 0: fixed = "Z"; 1: fixed = "X"; 2: fixed = "H"; default: fixed = "D"; endcase
            "S": case (i)
                    0: fixed = "S";
                    1: fixed = {7'd0, model128};
                    2: fixed = {2'd0, page};
                    3: fixed = {5'd0, border};
                    4: fixed = umode;
                    5: fixed = {img, s_l2x[1], s_tout[1], s_ready[1], hd, busy, ear, control};
                    6: fixed = free[7:0];
                    default: fixed = {4'd0, free[11:8]};
                 endcase
            "T": case (i) 0: fixed = "T"; 1: fixed = free[7:0]; default: fixed = {4'd0, free[11:8]}; endcase
            "K", "O", "E", "W", "L", "D": fixed = c;
            default: fixed = "?";
        endcase
    endfunction

    function [15:0] reply_len(input [7:0] c);
        case (c)
            "H": reply_len = 16'd4;
            "S": reply_len = 16'd8;
            "T": reply_len = 16'd3;
            "P": reply_len = 16'd64;
            default: reply_len = 16'd1;
        endcase
    endfunction

    integer k;
    always @(posedge clk) begin
        tx_go      <= 1'b0;
        fifo_we    <= 1'b0;
        tape_clear <= 1'b0;
        if (button) hd <= !hd;

        case (cs)
        C_IDLE:
            if (rx_ok) begin
                cmd   <= rx_data;
                nargs <= args_of(rx_data);
                argi  <= 0;
                cs    <= (args_of(rx_data) == 0) ? C_REPLY : C_ARGS;
                ridx  <= 0;
                rcount <= reply_len(rx_data);
            end

        C_ARGS:
            if (rx_ok) begin
                arg[argi[2:0]] <= rx_data;
                argi <= argi + 1'b1;
                if (argi + 1'b1 == nargs) begin
                    if (cmd == "W") begin
                        pbyte <= 0;
                        plast <= {(rx_data[2:0] == 0), rx_data[2:0], 2'b00} - 1'b1;
                        cs    <= C_PSDATA;
                    end else if (cmd == "Q")
                        cs <= C_PSGO;
                    else if (cmd == "T") begin
                        tape_n  <= rx_data;
                        tape_hi <= 1'b0;
                        cs      <= (rx_data == 0) ? C_REPLY : C_TAPE;
                    end else
                        cs <= C_REPLY;
                end
            end

        C_TAPE:
            if (rx_ok) begin
                if (!tape_hi) begin
                    tape_lo <= rx_data;
                    tape_hi <= 1'b1;
                end else begin
                    tape_hi    <= 1'b0;
                    fifo_wdata <= {rx_data, tape_lo};
                    fifo_we    <= (free != 0);
                    tape_n     <= tape_n - 1'b1;
                    if (tape_n == 8'd1) cs <= C_REPLY;
                end
            end

        C_PSDATA:                   // the words to write, low byte first
            if (rx_ok) begin
                if (pbyte[0]) wbuf[pbyte[5:1]][15:8] <= rx_data;
                else          wbuf[pbyte[5:1]][7:0]  <= rx_data;
                pbyte <= pbyte + 1'b1;
                if (pbyte == plast) cs <= C_PSGO;
            end

        C_PSGO: begin               // hand the request to the bus side
            ps_wr   <= (cmd == "W");
            ps_regs <= arg[2][7];
            ps_addr <= {arg[2][4:0], arg[1], arg[0]};
            ps_n    <= arg[3][2:0];
            ps_req  <= !ps_req;
            cs      <= C_PSWAIT;
        end

        C_PSWAIT:
            if (s_ack[1] == ps_req) cs <= C_REPLY;

        C_REPLY: begin              // act on the command, then start the reply
            case (cmd)
                "K": for (k = 0; k < 8; k = k + 1) keys[k*5 +: 5] <= arg[k][4:0];
                "O": control <= arg[0][0];
                "E": begin tape_clear <= 1'b1; clear_level <= arg[0][0]; end
                "R": begin
                    vram_addr <= {arg[1][5:0], arg[0]};
                    rcount    <= {arg[3], arg[2]};
                end
                "P": pal_addr <= 6'd0;
                "L": ps_wlat <= arg[0][4:0];
                "D": begin hd <= arg[0][0]; img <= arg[0][1]; end
                "Q": rcount <= {(arg[3][2:0] == 0), arg[3][2:0], 2'b00};
                default: ;
            endcase
            cs <= C_FETCH;
        end

        C_FETCH:                    // the next reply byte
            if (cmd == "R" && rcount == 0)
                cs <= C_IDLE;
            else if (ridx == rcount && cmd != "R")
                cs <= C_IDLE;
            else if (cmd == "R" || cmd == "P") begin
                if (borrow && x < 10'd850) begin
                    fetch <= 2'd0;
                    cs    <= C_WAIT;
                end
            end else begin
                rbyte <= (cmd == "Q") ? ps_rbuf[{ridx[5:0], 3'b000} +: 8] : fixed(cmd, ridx[3:0]);
                cs    <= C_SEND;
            end

        C_WAIT: begin               // address out, data one clock later
            fetch <= fetch + 1'b1;
            if (fetch == 2'd1) begin
                rbyte <= (cmd == "R") ? vram_q : pal_q;
                cs    <= C_SEND;
            end
        end

        C_SEND:
            if (!tx_busy && !tx_go) begin
                tx_data <= rbyte;
                tx_go   <= 1'b1;
                ridx    <= ridx + 1'b1;
                if (cmd == "R") begin
                    vram_addr <= vram_addr + 1'b1;
                    rcount    <= rcount - 1'b1;
                end
                if (cmd == "P") pal_addr <= pal_addr + 1'b1;
                cs <= C_FETCH;
            end

        default: cs <= C_IDLE;
        endcase
    end
endmodule

// 8N1 serial port. DIV clocks a bit.
module link_uart #(
    parameter DIV = 234
) (
    input            clk,
    input            rx,
    output reg       tx = 1'b1,
    output reg [7:0] rx_data = 0,
    output reg       rx_ok = 1'b0,
    input      [7:0] tx_data,
    input            tx_go,
    output           tx_busy
);
    // receive
    reg [2:0] s_rx = 3'b111;
    always @(posedge clk) s_rx <= {s_rx[1:0], rx};
    wire r = s_rx[2];

    reg [15:0] rc = 0;
    reg  [3:0] rbit = 0;
    reg        rbusy = 1'b0;
    reg  [7:0] rsh = 0;
    always @(posedge clk) begin
        rx_ok <= 1'b0;
        if (!rbusy) begin
            if (!r) begin                    // start bit: sample in the middle of each bit
                rbusy <= 1'b1;
                rc    <= DIV / 2;
                rbit  <= 0;
            end
        end else if (rc != 0)
            rc <= rc - 1'b1;
        else begin
            rc <= DIV - 1;
            rbit <= rbit + 1'b1;
            case (rbit)
                4'd0: if (r) rbusy <= 1'b0;  // not a start bit after all
                4'd9: begin                  // stop bit
                    rbusy <= 1'b0;
                    if (r) begin rx_data <= rsh; rx_ok <= 1'b1; end
                end
                default: rsh <= {r, rsh[7:1]};
            endcase
        end
    end

    // send
    reg [15:0] tc = 0;
    reg  [3:0] tbit = 0;
    reg        tbusy = 1'b0;
    reg  [8:0] tsh = 9'h1FF;
    assign tx_busy = tbusy;
    always @(posedge clk) begin
        if (!tbusy) begin
            if (tx_go) begin
                tbusy <= 1'b1;
                tx    <= 1'b0;               // start bit
                tsh   <= {1'b1, tx_data};
                tc    <= DIV - 1;
                tbit  <= 0;
            end
        end else if (tc != 0)
            tc <= tc - 1'b1;
        else begin
            tc <= DIV - 1;
            if (tbit == 4'd9) begin
                tbusy <= 1'b0;
                tx    <= 1'b1;
            end else begin
                tx   <= tsh[0];
                tsh  <= {1'b1, tsh[8:1]};
                tbit <= tbit + 1'b1;
            end
        end
    end
endmodule
