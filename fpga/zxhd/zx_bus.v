// Spectrum bus interface: watches the Z80 bus through four 74LVC245s.
//
// Three of the '245s share the same 8 FPGA pins (sb): one for A0-A7, one for
// A8-A15, one for D0-D7. Only one is switched on (/OE low) at a time. The
// fourth '245 carries the strobes on their own pins and is always on.
//
// When a write or a read strobe starts, the sequencer switches the three
// '245s on in turn and reads each byte: 4 clocks per '245 at 67.5 MHz
// (on, settle, sample, off), so the next '245 is never switched on until the
// previous one is off. For a write the data comes first: the Z80 only holds
// it while /WR is low, and /WR is low for just 1 T-state (282 ns on a 128K).
// Read last, about 220 ns after /WR fell, it was too late on the Harlequin
// 128K: bits from ROM code's writes came out 0 (2026-12-30). Now the data is
// read about 90 ns after /WR falls, then the address, which the Z80 holds
// for the whole cycle. For a read (IN) only the address is needed.
//
// For an IN from port 0xFF3B (ULAplus data) the FPGA answers: it turns the
// data '245 around (DIR high = FPGA to Spectrum) and drives the value. The
// FPGA's own outputs are gated by the raw /IORQ and /RD pins, so they switch
// off within a few ns of the read ending, not three clocks later.
//
// While the PC link is in control it also answers IN from even ports, as the
// ULA does: keys from the link (half-rows picked by A8-A15 low, as on the
// Spectrum), bit 6 the tape's EAR, bits 5 and 7 high. The ULA answers too,
// but behind the 470 ohm resistors between it and the CPU's data bus (R1-R8
// on the 48K, R66-R73 on the Harlequin 128), so the '245 wins without harm.
// Never on a +2A/+3: their gate array is on the CPU's bus itself.
module zx_bus (
    input             clk,          // 67.5 MHz
    // shared pins and the three '245s' enables
    inout       [7:0] sb,
    output reg        oe_al_n = 1'b1,   // A0-A7  '245
    output reg        oe_ah_n = 1'b1,   // A8-A15 '245
    output reg        oe_d_n  = 1'b1,   // D0-D7  '245
    output reg        dir_d   = 1'b0,   // data '245: 0 = Spectrum to FPGA, 1 = FPGA to Spectrum
    // strobes, straight from the control '245
    input             iorq_n,
    input             rd_n,
    input             wr_n,
    input             mreq_n,
    input             m1_n,
    // bus events: one-clock pulses with the captured address and data
    output reg        ev_memw = 1'b0,   // memory write
    output reg        ev_iow  = 1'b0,   // I/O write (OUT)
    output reg [15:0] ev_addr = 16'h0,
    output reg  [7:0] ev_data = 8'h0,
    // value the FPGA returns for IN from port 0xFF3B
    input       [7:0] rd_value,
    // the PC link (bus clock domain)
    input             ula_control,      // answer IN from even ports
    input      [39:0] keys,             // 1 = pressed, 5 bits a half-row
    input             ear,
    output            driving           // high while answering a read (for an LED)
);
    localparam [15:0] PORT_ULAPLUS_DATA = 16'hFF3B;

    // ---- strobes into our clock domain (2 flip-flops, a third for edges)
    reg [2:0] s_iorq = 3'b111, s_rd = 3'b111, s_wr = 3'b111, s_mreq = 3'b111, s_m1 = 3'b111;
    always @(posedge clk) begin
        s_iorq <= {s_iorq[1:0], iorq_n};
        s_rd   <= {s_rd[1:0],   rd_n};
        s_wr   <= {s_wr[1:0],   wr_n};
        s_mreq <= {s_mreq[1:0], mreq_n};
        s_m1   <= {s_m1[1:0],   m1_n};
    end

    // Cycle types, from the synchronised strobes. An interrupt acknowledge
    // (/M1 and /IORQ low) has /RD high, so it isn't mistaken for an IN.
    wire memw   = !s_mreq[1] && !s_wr[1];
    wire memw_d = !s_mreq[2] && !s_wr[2];
    wire iow    = !s_iorq[1] && !s_wr[1];
    wire iow_d  = !s_iorq[2] && !s_wr[2];
    wire ior    = !s_iorq[1] && !s_rd[1] && s_m1[1];
    wire ior_d  = !s_iorq[2] && !s_rd[2] && s_m1[2];

    // ---- the sequencer
    localparam IDLE = 3'd0, CAPTURE = 3'd1, DONE = 3'd2, TURN = 3'd3,
               DRIVE = 3'd4, RELEASE = 3'd5, WAIT_END = 3'd6;
    localparam KIND_MEMW = 2'd0, KIND_IOW = 2'd1, KIND_IOR = 2'd2;

    reg [2:0] state = IDLE;
    reg [1:0] kind  = KIND_MEMW;
    reg [1:0] group = 2'd0;      // 0 = A0-A7, 1 = A8-A15, 2 = D0-D7
                                 // writes: 2, 0, 1; reads: 0, 1
    reg [1:0] phase = 2'd0;
    reg [7:0] lo = 0, hi = 0, data = 0;
    reg [7:0] drive_value = 0;
    reg       drive_out = 1'b0;  // FPGA outputs on (before the raw gate)

    // A8-A15 always comes last
    wire last_group = (group == 2'd1);

    // keyboard: the keys of every half-row whose address line is low
    reg [4:0] cols;
    integer row;
    always @(*) begin
        cols = 5'd0;
        for (row = 0; row < 8; row = row + 1)
            if (!hi[row]) cols = cols | keys[row*5 +: 5];
    end
    wire [7:0] ula_value = {1'b1, ear, 1'b1, ~cols};

    always @(posedge clk) begin
        ev_memw <= 1'b0;
        ev_iow  <= 1'b0;

        case (state)
        IDLE: begin
            phase <= 2'd0;
            if (memw && !memw_d) begin
                kind <= KIND_MEMW; group <= 2'd2; state <= CAPTURE;
            end else if (iow && !iow_d) begin
                kind <= KIND_IOW;  group <= 2'd2; state <= CAPTURE;
            end else if (ior && !ior_d) begin
                kind <= KIND_IOR;  group <= 2'd0; state <= CAPTURE;
            end
        end

        CAPTURE: begin
            phase <= phase + 1'b1;
            case (phase)
            2'd0: begin                            // switch this group's '245 on
                oe_al_n <= (group != 2'd0);
                oe_ah_n <= (group != 2'd1);
                oe_d_n  <= (group != 2'd2);
            end
            2'd1: ;                                // let the pins settle
            2'd2: case (group)                     // read the byte
                2'd0:    lo   <= sb;
                2'd1:    hi   <= sb;
                default: data <= sb;
            endcase
            2'd3: begin                            // all off again
                oe_al_n <= 1'b1;
                oe_ah_n <= 1'b1;
                oe_d_n  <= 1'b1;
                if (last_group)
                    state <= DONE;
                else
                    group <= (group == 2'd2) ? 2'd0 : group + 1'b1;
            end
            endcase
        end

        DONE: begin
            ev_addr <= {hi, lo};
            ev_data <= data;
            case (kind)
            KIND_MEMW: begin ev_memw <= 1'b1; state <= WAIT_END; end
            KIND_IOW:  begin ev_iow  <= 1'b1; state <= WAIT_END; end
            default:
                if ({hi, lo} == PORT_ULAPLUS_DATA && ior) begin
                    // Turn the data '245 round first; drive on the next clock
                    drive_value <= rd_value;
                    dir_d       <= 1'b1;
                    oe_d_n      <= 1'b0;
                    state       <= TURN;
                end else if (ula_control && !lo[0] && ior) begin
                    drive_value <= ula_value;
                    dir_d       <= 1'b1;
                    oe_d_n      <= 1'b0;
                    state       <= TURN;
                end else
                    state <= WAIT_END;
            endcase
        end

        TURN: begin
            drive_out <= 1'b1;
            state     <= DRIVE;
        end

        DRIVE:
            if (!ior) begin                        // the read has ended
                drive_out <= 1'b0;
                state     <= RELEASE;
            end

        RELEASE: begin                             // '245 back to Spectrum to FPGA, and off
            dir_d  <= 1'b0;
            oe_d_n <= 1'b1;
            state  <= IDLE;
        end

        WAIT_END:                                  // don't capture the same strobe twice
            if (!memw && !iow && !ior)
                state <= IDLE;

        default: state <= IDLE;
        endcase
    end

    // FPGA drives the shared pins only while answering, and lets go the
    // moment /IORQ or /RD rises (raw pins, not synchronised).
    wire sb_oe = drive_out && !iorq_n && !rd_n;
    assign sb = sb_oe ? drive_value : 8'bz;
    assign driving = drive_out;
endmodule
