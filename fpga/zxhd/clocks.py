# Clock constraints for nextpnr (run with --pre-pack by tools/build.sh).
# nextpnr doesn't carry the crystal's frequency through the rPLL, so each
# clock net gets its own; without them it times everything against 12 MHz.
ctx.addClock("clk", 27)        # crystal
ctx.addClock("clk_ser", 135)   # TMDS serialiser (5x pixel clock)
ctx.addClock("clk_pix", 27)    # 720x576p50 pixel clock
ctx.addClock("clk_bus", 67.5)  # Spectrum bus sequencer
