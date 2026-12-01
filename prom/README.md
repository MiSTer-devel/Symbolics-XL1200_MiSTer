# The Device PROM

The second stage of the core's boot PROM: it brings up the console, finds a
FEP kernel on a SCSI disk or a CD-ROM, loads it and starts it. The first
stage, the Boot ROM, is in [tools/bootprom.py](../tools/bootprom.py), which
also assembles this one and writes `rtl/xl/boot_prom.mem`:

    python3 tools/bootprom.py rtl/xl/boot_prom.mem

That needs [SBCL](https://www.sbcl.org/) (`IVASM_LISP=ecl` or `clisp` for
another Lisp). `python3 tools/bootprom.py --device-prom OUT.bin` writes the
Device PROM alone, in the "IFEP prom" format of Symbolics' own.

## Where it comes from

`src/` is the boot PROM of [unya/xl1200-emu](https://github.com/unya/xl1200-emu)
(`prom/src`, version 1.1) and `ivasm/` its assembler (`tools/ivasm`), both at
commit 8417308 and under the MIT license in [LICENSE](LICENSE). The boot
logic is theirs as it was: the countdown and the menu, the FEP file system's
label, headers and block maps, the CD's boot record and directories, the
kernel's load map and checksum, the screen font.

## What is different here

The hardware is driven the way Symbolics' own code drives it, where their
emulator took less:

- Full-word instructions and entry words carry cdr code 3 (`ivasm`): a word
  with cdr code 0 goes on into its own second half. Every one of the I328
  kernel's 9,575 full-word instructions and 1,299 entry words has 3 or 2.
- `PUSH`'s short immediate is unsigned (`ivasm`): `push-fixnum -1` takes a
  full word.
- The chips on the I/O board's 8-bit bus are read in two steps, `io-read`
  in `scsi-wd33c93a.lisp`: a write to the register's read address starts
  the read, the address then reads back as a fixnum (Genera's
  `READ-WD33C93-REGISTER`, `i-sys/merlin-scsi-hardware.lisp`).
- The WD33C93 is set up as the FEP sets it up: own ID 7 and the chip's
  Reset command, where a pulse on its reset pin alone leaves ID 0, the boot
  disk's own.
- The console is set up as the FEP sets it up (`console-init`): the SCN2674
  loaded with the 80 MHz monitor's timing and turned on, the screen
  cleared, the DUSCC's channel A programmed for the console link, the
  AM9517 putting the console's bytes in buffer memory. Keys are read from
  there, not from the DUSCC's receiver.
- The keyboard's break stays off (serial control bit 2) until the FEP runs.
- A drive's unit attention, its answer to the first command after power-on
  or a disc change, is taken with REQUEST SENSE and the command sent again;
  the wait for the chip is several seconds, for a slow disk.
- The menu probes an address again when it is picked and the scan had found
  nothing there.
- The boot communication area is the Boot ROM's and isn't written;
  `BOOT-DEVICE-PROM-VERSION` is left as the Boot ROM set it.
- The boot data area is in the block the Boot ROM sets aside
  (`VMA-BOOT-SPY-BLOCK` in `hw-defs.lisp`), not at F8040940 in the trap
  vector page, where a Genera world's load writes over it
  ([docs/NOTES.md](../docs/NOTES.md#the-boot-prom-in-two-stages-nov-30-2026)).
