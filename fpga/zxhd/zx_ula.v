// The Spectrum's video state, rebuilt from the bus events (67.5 MHz domain).
//
//  - Screen writes: memory writes to 0x4000-0x5AFF (RAM bank 5), and on a 128K
//    to 0xC000-0xDAFF while bank 5 or 7 is paged in there, go to the shadow
//    screen memory (bank 5 at 0x0000, bank 7 at 0x2000 in our RAM).
//  - Border: bits 0-2 of OUT to any even port. Recorded against Spectrum time
//    (T-states since /INT) in 4 T-state slots, so the video side can draw
//    loading stripes and other mid-frame border changes where they happened.
//    Two records: one is written during a Spectrum frame while the picture
//    shows the other, complete one; they swap at /INT, so the border never
//    tears where the picture overtakes the Spectrum.
//  - 48K or 128K: told apart by the frame length (69888 T at 3.5 MHz =
//    19.968 ms, or 70908 T at 3.5469 MHz = 19.992 ms).
//  - 128K paging: port 0x7FFD (A15 = 0, A14 = 1, A1 = 0, as the +2A/+3 decode
//    it; the 128K itself ignores A14, but software always writes 0x7FFD, and
//    the +2A's other paging port 0x1FFD has A14 = 0), bits 0-2 the bank at 0xC000,
//    bit 3 the screen (bank 7 if set), bit 5 locks paging until reset.
//    Ignored on a 48K, so 48K software can't confuse it.
//  - ULAplus: register port 0xBF3B, data port 0xFF3B; 64-entry palette and the
//    mode register (bit 0 = palette on). Reading 0xFF3B returns the selected
//    register's value. /RESET turns the palette off.
//  - AY-3-8912: register select OUT 0xFFFD (A15 = 1, A14 = 1, A1 = 0), data
//    OUT 0xBFFD (A15 = 1, A14 = 0, A1 = 0), as the 128K decodes them; also on
//    a 48K, for AY interfaces at the same ports. Each data write goes to
//    zx_ay (pixel clock) as register + data + a toggle. Only registers 0-15
//    are the chip's: with a higher one selected, data writes are ignored.
//  - FLASH: swaps every 16 frames (counted from /INT).
module zx_ula (
    input             clk,          // 67.5 MHz
    input             int_n,        // raw pins from the control '245
    input             reset_n,
    input             ev_memw,
    input             ev_iow,
    input      [15:0] ev_addr,
    input       [7:0] ev_data,
    output      [7:0] rd_value,     // for IN 0xFF3B

    // shadow screen memory write port (16K x 8)
    output reg        vram_we = 1'b0,
    output reg [13:0] vram_addr = 0,
    output reg  [7:0] vram_data = 0,
    // border slots write port: one 3-bit colour per 4 T-states, and which
    // of the two records is being written (the other one is complete)
    // event log: border changes and palette writes with their T-states, one
    // log per Spectrum frame (bord_buf picks which), replayed by the picture
    output reg        bord_buf = 1'b0,
    output reg        log_we = 1'b0,
    output reg [11:0] log_addr = 0,
    output reg [31:0] log_data = 0,
    output reg [11:0] log_cnt0 = 0,     // entries in log 0 / 1 when it was finished
    output reg [11:0] log_cnt1 = 0,
    // palette write port
    output reg        pal_we = 1'b0,
    output reg  [5:0] pal_addr = 0,
    output reg  [7:0] pal_data = 0,

    output reg        model128 = 1'b0,
    output reg  [5:0] page = 6'd0,
    output            ulaplus_on,
    output            flash,
    output reg        beeper = 1'b0,    // bit 4 of the last OUT to the ULA (the speaker)
    output reg        ay_wr = 1'b0,     // toggles once per AY data write
    output reg  [3:0] ay_reg = 0,
    output reg  [7:0] ay_data = 0,
    output            ay_reset,
    output      [2:0] border_out,       // for the PC link's status
    output      [7:0] umode_out
);
    // ---- /INT and /RESET into our clock domain
    reg [2:0] s_int = 3'b111;
    reg [1:0] s_reset = 2'b11;
    always @(posedge clk) begin
        s_int   <= {s_int[1:0], int_n};
        s_reset <= {s_reset[0], reset_n};
    end
    wire int_start = !s_int[1] && s_int[2];
    wire in_reset  = !s_reset[1];
    assign ay_reset = in_reset;
    reg [7:0] ay_sel = 8'h00;   // the selected AY register

    // ---- frame length (48K or 128K) and FLASH
    // 48K: 19.968 ms = 1347840 clocks; 128K: 19.992 ms = 1349428. Split at 1348634.
    localparam [20:0] FRAME_128K = 21'd1348634;
    reg [20:0] since_int = 0;
    reg  [4:0] frames = 0;
    always @(posedge clk) begin
        if (int_start) begin
            bord_buf  <= !bord_buf;
            model128  <= since_int > FRAME_128K;
            since_int <= 0;
            frames    <= frames + 1'b1;
        end else if (since_int != 21'h1FFFFF)
            since_int <= since_int + 1'b1;
    end
    assign flash = frames[4];

    // ---- Spectrum time: T-states since /INT, from a phase accumulator.
    // The CPU clock on the edge connector stops during memory contention, so
    // it can't be counted; real time is what the border needs anyway.
    // Increment per 67.5 MHz clock, 24-bit fraction: f_cpu / 67.5 MHz * 2^24.
    localparam [23:0] INC_48K  = 24'd869930;    // 3.5 MHz
    localparam [23:0] INC_128K = 24'd881587;    // 3.5469 MHz
    reg [16:0] tstate = 0;
    reg [23:0] tfrac  = 0;
    always @(posedge clk) begin
        if (int_start) begin
            tstate <= 0;
            tfrac  <= 0;
        end else begin
            {tstate, tfrac} <= {tstate, tfrac} + (model128 ? INC_128K : INC_48K);
        end
    end

    // ---- the event log. Entry: {border?, T-state (17), palette entry (6),
    // value (8)}; a border entry has the colour in bits 2-0. Each frame's log
    // starts with the whole palette and the border colour at time 0, so the
    // picture starts every frame right even if it skipped one. Up to 2048
    // entries a frame (an OUT takes 11 T, so a frame has at most ~6000; real
    // raster effects use one or a few a line). Address and data are set a
    // clock before the write enable (see the stray-pixel note below).
    reg  [2:0] border = 3'd7;
    reg        bev = 1'b0, pev = 1'b0;      // a border change / palette write now
    reg  [2:0] bev_col = 0;
    assign border_out = border;

    // ---- ULAplus registers
    reg [7:0] ureg  = 8'h00;     // selected register (group and entry)
    reg [7:0] umode = 8'h00;     // mode register
    assign ulaplus_on = umode[0];
    assign umode_out  = umode;

    // Our own copy of the palette for reading it back
    reg [7:0] pal_copy [0:63];
    reg [7:0] pal_read = 0;
    always @(posedge clk) begin
        if (pal_we) pal_copy[pal_addr] <= pal_data;
        pal_read <= pal_copy[ureg[5:0]];
    end
    assign rd_value = (ureg[7:6] == 2'b00) ? pal_read :
                      (ureg[7:6] == 2'b01) ? umode : 8'h00;

    // ---- screen writes: which of our two banks, if any?
    wire [12:0] offset    = ev_addr[12:0];
    wire        in_screen = !ev_addr[13] && offset < 13'h1B00;   // first 6912 bytes of the 16K
    wire        at_4000   = ev_addr[15:14] == 2'b01;
    wire        at_c000   = ev_addr[15:14] == 2'b11 && model128;
    wire        c000_is5  = page[2:0] == 3'd5;
    wire        c000_is7  = page[2:0] == 3'd7;

    // Writes to the block RAMs: address and data are set a clock before the
    // write enable, and held until the next write. With all three changing on
    // the same clock, one bit's block RAM sometimes still saw the previous
    // address: the attribute byte written next (0x47) cleared a bit of the
    // bitmap byte just written, on the 48K and the 128K alike (2026-12-30).
    reg [11:0] wcount = 0;
    reg        snap = 1'b0, lph = 1'b0, log_go = 1'b0;
    reg  [6:0] snap_i = 0;
    reg        ev_pend = 1'b0;
    reg [31:0] ev_word = 0;
    always @(posedge clk) begin
        log_we <= log_go;
        log_go <= 1'b0;
        lph    <= !lph;
        if (int_start) begin
            if (bord_buf) log_cnt1 <= wcount; else log_cnt0 <= wcount;
            wcount <= 0;
            snap   <= 1'b1;
            snap_i <= 0;
        end else if (!lph && (snap || ev_pend) && wcount != 12'd2048) begin
            log_addr <= {bord_buf, wcount[10:0]};
            log_go   <= 1'b1;
            wcount   <= wcount + 1'b1;
            if (snap) begin
                log_data <= snap_i[6] ? {1'b1, 17'd0, 11'd0, border}
                                      : {1'b0, 17'd0, snap_i[5:0], pal_copy[snap_i[5:0]]};
                snap_i   <= snap_i + 1'b1;
                if (snap_i[6]) snap <= 1'b0;
            end else begin
                log_data <= ev_word;
                ev_pend  <= 1'b0;
            end
        end
        // after the write above, so an event arriving as one is written isn't lost
        if (bev) begin ev_pend <= 1'b1; ev_word <= {1'b1, tstate, 11'd0, bev_col}; end
        if (pev) begin ev_pend <= 1'b1; ev_word <= {1'b0, tstate, pal_addr, pal_data}; end
`ifdef SIM_LOG
        if (log_we) $display("LOG %0d @%0d: %h", log_addr, tstate, log_data);
`endif
    end

    reg vram_go = 1'b0, pal_go = 1'b0;

    always @(posedge clk) begin
        vram_we <= vram_go;
        pal_we  <= pal_go;
        vram_go <= 1'b0;
        pal_go  <= 1'b0;
        bev     <= 1'b0;
        pev     <= pal_go;                  // pal_addr and pal_data are set by now

        if (in_reset) begin
            page  <= 6'd0;
            ureg  <= 8'h00;
            umode <= 8'h00;
            ay_sel <= 8'h00;
        end else begin
            if (ev_memw && in_screen && (at_4000 || (at_c000 && (c000_is5 || c000_is7)))) begin
                vram_go   <= 1'b1;
                vram_addr <= {at_c000 && c000_is7, offset};
                vram_data <= ev_data;
            end

            if (ev_iow) begin
                if (!ev_addr[0]) begin
                    border <= ev_data[2:0];
                    beeper <= ev_data[4];
                    if (ev_data[2:0] != border) begin
                        bev     <= 1'b1;
                        bev_col <= ev_data[2:0];
                    end
                end
                if (model128 && !ev_addr[15] && ev_addr[14] && !ev_addr[1] && !page[5])
                    page <= ev_data[5:0];
                if (ev_addr[15] && !ev_addr[1]) begin
                    if (ev_addr[14])
                        ay_sel <= ev_data;
                    else if (ay_sel[7:4] == 4'd0) begin
                        ay_reg  <= ay_sel[3:0];
                        ay_data <= ev_data;
                        ay_wr   <= !ay_wr;
                    end
                end
                if (ev_addr == 16'hBF3B)
                    ureg <= ev_data;
                if (ev_addr == 16'hFF3B) begin
                    if (ureg[7:6] == 2'b00) begin
                        pal_go   <= 1'b1;
                        pal_addr <= ureg[5:0];
                        pal_data <= ev_data;
                    end else if (ureg[7:6] == 2'b01)
                        umode <= ev_data;
                end
            end
        end
    end
endmodule
