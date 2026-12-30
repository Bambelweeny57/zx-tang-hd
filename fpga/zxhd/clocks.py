# Clock constraints for nextpnr (run with --pre-pack by tools/build.sh).
# nextpnr doesn't carry the crystal's frequency through the rPLL, so each
# clock net gets its own; without them it times everything against 12 MHz.
# Yosys names a net after one of the wires on it, which can be a port inside
# a module (the pixel clock came out as "audio.clk"), so each clock has a
# list of names and the first one in the design gets the constraint.
CLOCKS = [
    (27,   ["clk"]),                                    # crystal
    (135,  ["clk_ser"]),                                # TMDS serialiser (5x pixel clock)
    (27,   ["clk_pix", "audio.clk", "hdmi.clk_pix"]),   # 720x576p50 pixel clock
    (67.5, ["clk_bus", "core.clk_bus"]),                # Spectrum bus sequencer
]
names = set(str(k) for k, _ in ctx.nets)
for mhz, cands in CLOCKS:
    found = [n for n in cands if n in names]
    if found:
        ctx.addClock(found[0], mhz)
    else:
        print("clocks.py: none of %s in the design" % cands)
