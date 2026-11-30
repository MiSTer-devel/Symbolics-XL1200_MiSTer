# The console at the far end of the serial line (rtl/xl/xl_console.sv): the
# bytes it sends for keys and mouse and in answer to the processor's
# commands, against emu/console.cpp given the same events, and the break
# (h-c-FUNCTION).
#   make && ./obj_dir/Vxl_console
VERILATOR ?= verilator
XL := $(abspath ../../rtl/xl)
EMU := $(abspath ../../emu)

obj_dir/Vxl_console: $(XL)/xl_console.sv tb_console.cpp $(EMU)/console.cpp $(EMU)/console.h $(EMU)/keyboard.h
	$(VERILATOR) --cc --exe --build -j 8 -O2 -Wno-fatal -Wno-WIDTHTRUNC -Wno-WIDTHEXPAND -Wno-UNUSEDSIGNAL \
	  -CFLAGS "-std=c++17 -O2 -I$(EMU)" --top-module xl_console $(XL)/xl_console.sv tb_console.cpp $(EMU)/console.cpp

clean:
	rm -rf obj_dir
