# Building and testing

## What you need

- Python 3, make and a C++17 compiler (NumPy too for the world-file readers,
  `tools/world.py`, `tools/worldfile.py` and `tools/errortable.py`)
- [Verilator](https://verilator.org) 5.020 or newer, for the lint and the
  simulations
- For the core, Quartus Prime Lite 17.0.2, MiSTer's version
- For `MiSTer_xl1200`, the
  [Arm GNU 10.2 toolchain](https://developer.arm.com/downloads/-/gnu-a)
  (`gcc-arm-10.2-2020.11-x86_64-arm-none-linux-gnueabihf`)

## The core

1. Compile the `XL1200` project with Quartus.
2. The core is `output_files/XL1200.rbf`.

After changing the processor's states, run
`python3 tools/gen_ivory_states.py` first: it writes their enum,
`rtl/ivory/ivory_cpu_state_enum.svh` (the simulations' makefiles run it;
Quartus doesn't).

`sys/` is MiSTer's framework as it is in
[Template_MiSTer](https://github.com/MiSTer-devel/Template_MiSTer), at
its commit d6324f2 (Nov 20 2026); nothing in it is changed here.

**The design fills about 84% of the FPGA, so some fitter seeds don't fit or
miss timing**: change `SEED` in `XL1200.qsf` and build again. The seed
there is the release's, which was compiled with Quartus for Linux (the
`theypsilon/quartus-lite-c5:17.0.2.docker0` Docker image); Quartus for
Windows gives another result for the same seed, so expect to try a few
there.

## Tests

`make test` runs everything that needs no Symbolics software:

- the Verilator lint of `XL1200.sv` and `rtl/`
- the emulator's build and its CPU tests (`tools/cputest.py`)
- the floating-point unit: the model against the host's IEEE arithmetic, the
  RTL's arithmetic against the model, the RTL on its bus with its latencies
  (`sim/fpa`)
- the 82586 Ethernet chip with Main's mailbox (`sim/ether`)
- the calendar clock: MiSTer's timestamp to the chip's registers and the
  running clock, against the host's `gmtime` (`sim/nvram`)
- the SCSI chip with its disks and CD-ROM drive, driven as Genera drives
  it, on generated images (`sim/scsi`)
- the console: the bytes it sends for keys, mouse and commands, against the
  emulator's, and the h-c-FUNCTION break (`sim/console`)

The path to the clone can't have a space in it.

`rtl/xl/boot_prom.mem`, the boot PROM, is in the repository as built;
`python3 tools/bootprom.py rtl/xl/boot_prom.mem` builds it again from
[prom/](../prom/README.md) and needs [SBCL](https://www.sbcl.org/).

The rest need an XL1200 FEP disk image:

- `emu/xlemu -d DISK.dd`: the emulator from reset to the FEP prompt
  (`-c DISC.iso` puts a disc in its CD-ROM drive)
- `sim/ivory`: `make`, then `./obj_dir/Vivory_core ../../rtl/xl/boot_prom.mem DISK.dd`,
  the RTL processor in lockstep with the emulator
- `sim/system`: `make`, then `./obj_dir/Vxl_machine DISK.dd` (the whole
  machine in lockstep) or `./obj_free/Vxl_machine DISK.dd SECONDS` (free
  running, as on the MiSTer); `XLCD=DISC.iso` puts a disc in the drive
- A second opinion: [unya/xl1200-emu](https://github.com/unya/xl1200-emu),
  an emulator written apart from this one, runs the core's Device PROM
  (`python3 tools/bootprom.py --device-prom PROM.bin`, its `--rom`) and its
  disk images as they are (`--disk`)

## MiSTer_xl1200

MiSTer's main program with the core's Ethernet bridge and its clock as GMT:
the `xl1200` branch
of [jakesjews/Main_MiSTer](https://github.com/jakesjews/Main_MiSTer/tree/xl1200),
or [tools/mister/Main_MiSTer-xl1200.patch](../tools/mister/Main_MiSTer-xl1200.patch)
on [MiSTer-devel/Main_MiSTer](https://github.com/MiSTer-devel/Main_MiSTer).
With the toolchain's `bin` on `PATH`, `make` there builds `bin/MiSTer`.

## Files that can't be in the repository

Symbolics software is licensed, so these come from your own media; the
gitignored `research/media/` is the place for them:

- An XL1200 FEP disk image (a SCSI2SD dump with the I333 FEP kernel and its
  FLODs): the emulator, `sim/ivory`, `sim/system`, `tools/fepfs.py mkworld`;
  `emu/xlemu` looks for `research/media/disks/fepfs-lmfs-kernel.dd` without `-d`
- A Genera 8.3 world, `GENERA_8_3.ILOD` from the Genera 8.3 CD, to build a
  disk ([Building a disk](disk.md))
- For the reference VLM ([tools/world](../tools/world/README.md)),
  `Genera-8-5.vlod` and `VLM_debugger` from Open Genera 2.0

## On a MiSTer

`tools/mister/run.sh` copies and starts a core, takes screenshots and types
on it (`kbd.py`); `tools/mister/jtag.sh` loads a `.sof` over JTAG. They reach
the MiSTer as `MISTER` (default `root@mister`); `jtag.sh` runs Quartus in
Docker (`QUARTUS_IMAGE`) on `JTAG_HOST`, the Linux machine with the
USB-Blaster, or here.
