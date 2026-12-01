"""The core's boot PROM image: a Boot ROM stage and the Device PROM it starts.

A real XL1200 boots in two stages (sysdf1.lisp names both): the Boot ROM at
the processor's reset address copies the Device PROM into memory and starts
it, and the Device PROM finds a FEP kernel on a disk or a CD and starts
that.  No dump of either exists in the open, so:

- the Boot ROM stage here is ours: the boot communication area as data,
  then code that copies the Device PROM's sections to their addresses,
  notes its version in the boot data area and enters it on the boot stack;
- the Device PROM is prom/src (after unya's xl1200-emu, MIT, prom/README.md),
  assembled by prom/ivasm with SBCL into the format Symbolics' own Device
  PROMs have ("IFEP prom": Genera reads its version in
  cp/fep-file-commands.lisp).

    python3 tools/bootprom.py OUT.mem [DEVICE-PROM]
        OUT.mem      one line per PROM word from 0: 10 hex digits, {cdr, type, data}
        DEVICE-PROM  an assembled Device PROM to use as it is; without it
                     prom/src is assembled (needs sbcl)
    python3 tools/bootprom.py --device-prom OUT.bin
        only assemble prom/src into its "IFEP prom" file
"""
import os, re, shutil, struct, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ivasm import Asm

PROM_VMA = 0xFFFE0000          # VMA=PMA, physical 0x07FE0000
ENTRY_VMA = PROM_VMA + 0o100   # %INIT-PC
DEVICE_WORD = 0o1000           # where the Device PROM's words start in the PROM
PROM_RAM_WORDS = 4096          # the PROM block RAM in the core

FIX, LOC, PHYS, EVEN_PC = 0o10, 0o31, 0o40, 0o46
CYC_RAW = 11

# The boot stack, and above it the block for the boot data area (sysdf1
# BOOT-DATA-AREA, 0o56 words into it), which prom/src/hw-defs.lisp places:
# the same words under the FEP's overlays (0xF8001000) the VLM's life support
# gives the stack alone.
STACK_BASE, STACK_SIZE = 0xF8000100, 0xE00
BOOT_PROM_VERSION = 1          # ours; a real Boot ROM's number isn't known

PROM_DIR = os.path.join(HERE, '..', 'prom')


def assemble_device_prom(out):
    """prom/src -> an "IFEP prom" file, with prom/ivasm under SBCL."""
    if not shutil.which(os.environ.get('IVASM_LISP', 'sbcl')):
        sys.exit("bootprom: assembling prom/src needs sbcl (or IVASM_LISP=ecl|clisp); "
                 "or pass an assembled Device PROM")
    r = subprocess.run([os.path.join(PROM_DIR, 'ivasm', 'bin', 'ivasm'), 'asm',
                        os.path.join(PROM_DIR, 'src', 'boot-prom.lisp'), '-o', out],
                       capture_output=True, text=True)
    if r.returncode or not os.path.exists(out):
        sys.exit("bootprom: prom/ivasm failed:\n" + r.stdout + r.stderr)


def read_device_prom(path):
    """An "IFEP prom" file: (version, [(vma, [(tag, data), ...]), ...], entry vma)."""
    b = open(path, 'rb').read()
    if b[:9] != b'IFEP prom':
        sys.exit(f"bootprom: {path} is not an IFEP prom file")
    version = struct.unpack_from('<I', b, 9)[0]
    off, sections = 30, []
    while True:
        vma, n = struct.unpack_from('<II', b, off)
        off += 8
        if n == 0xFFFFFFFF:
            return version, sections, vma
        body = b[off: off + 5 * n]
        if sum(body) & 0xFFFFFFFF != struct.unpack_from('<I', b, off + 5 * n)[0]:
            sys.exit(f"bootprom: {path}: checksum of the section at {vma:08x}")
        sections.append((vma, [(body[5 * i + 4], struct.unpack_from('<I', body, 5 * i)[0])
                               for i in range(n)]))
        off += 5 * n + 4


def spy_block():
    """*BOOT-SPY-BLOCK-ADDRESS*, as the Device PROM's source has it."""
    src = open(os.path.join(PROM_DIR, 'src', 'hw-defs.lisp')).read()
    m = re.search(r'\(defconst\s+VMA-BOOT-SPY-BLOCK\s+#x([0-9A-Fa-f]+)\)', src)
    block = int(m.group(1), 16)
    if not STACK_BASE + STACK_SIZE <= block <= 0xF8001000 - 0x100:
        sys.exit(f"bootprom: the boot data block at {block:08x} isn't between the boot stack and the overlays")
    return block


def comm_area():
    """Boot communication area: the first words of the PROM (sysdf1)."""
    p = {i: (FIX, 0) for i in range(0o100)}        # unprogrammed: fixnum 0 (serial number 0)
    p[0] = (PHYS, 0x07FE0000 + 0o70)               # *boot-emb-communication-area*: none
    p[1] = (FIX, 0o1011)                           # *boot-system-type*: XL1200
    p[2] = (LOC, STACK_BASE)                       # *boot-stack-base*
    p[3] = (FIX, STACK_SIZE)                       # *boot-stack-size*
    p[4] = (FIX, 0)                                # *boot-spy-pc*
    p[7] = (LOC, spy_block())                      # *boot-spy-block-address*
    p[10] = (FIX, BOOT_PROM_VERSION)               # *boot-prom-version*
    return p


def build(version, sections, entry):
    a = Asm(ENTRY_VMA)

    def push(v):
        if 0 <= v < 256:
            a.i('push', '#', v)
        else:
            a.const((FIX, v & 0xFFFFFFFF))

    def loc(addr):
        a.const((LOC, addr))

    def read():                     # address on the stack -> its contents, cdr code and all
        a.i('%memory-read', CYC_RAW << 6)

    # Locals above the reset stack pointer (%INIT-SP): FP|1 ...
    I = 1
    for _ in range(12):
        a.i('push', '#', 0)

    # The Device PROM's sections, from the PROM to the addresses they run at
    word = DEVICE_WORD
    for k, (vma, words) in enumerate(sections):
        a.i('push', '#', 0); a.i('pop', 'FP', I)
        a.label(f'copy{k}')
        a.i('push', 'FP', I); push(len(words)); a.i('equal-number', 'POP')
        a.i('branch-true', f'copied{k}')
        loc(vma); a.i('%pointer-plus', 'FP', I)
        loc(PROM_VMA + word); a.i('%pointer-plus', 'FP', I); read()
        a.i('%memory-write', 'POP')
        a.i('increment', 'FP', I)
        a.i('branch', f'copy{k}')
        a.label(f'copied{k}')
        word += len(words)

    # Its version, where Genera's herald looks for it ("saved by Boot ROM")
    loc(spy_block() + 0o56 + 8); push(version); a.i('%memory-write', 'POP')   # BOOT-DEVICE-PROM-VERSION

    # The Device PROM's first frame on the boot stack, entered as if called
    # from here.  The stack cache shadows the frame before it is written
    # (spec: after loading a stack, the lower bound is FP; the FEP compares
    # the bound with *boot-stack-base* to tell whether it is running on its
    # own stack), with the overflow limit where Genera puts it, a maximum
    # frame above the bound.
    loc(STACK_BASE + 1); a.i('%write-internal-register', 5)         # stack cache lower bound
    loc(STACK_BASE + 1 + 112); a.i('%write-internal-register', 0o34) # stack cache overflow limit
    loc(STACK_BASE + 1); a.const((EVEN_PC, ENTRY_VMA)); a.i('%set-tag', '#', 0xC0 | EVEN_PC)
    a.i('%memory-write', 'POP')
    loc(STACK_BASE + 2); a.i('%read-internal-register', 0o14); a.i('%set-tag', '#', 0xC0 | FIX)
    a.i('%memory-write', 'POP')
    loc(STACK_BASE + 3)             # the Device PROM's entry, where LP|0 will be
    a.const((EVEN_PC, entry))
    a.i('%memory-write', 'POP')
    loc(STACK_BASE + STACK_SIZE - 0x100); a.i('%write-internal-register', 0o1004)
    loc(STACK_BASE + STACK_SIZE); a.i('%write-internal-register', 0o1005)
    a.const((EVEN_PC, ENTRY_VMA)); a.i('%write-internal-register', 0o12)
    push((3 << 30) | 2 | (1 << 18)); a.i('%write-internal-register', 0o14)
    loc(STACK_BASE + 1); a.i('%write-internal-register', 1)    # FP
    loc(STACK_BASE + 3); a.i('%write-internal-register', 2)    # LP
    loc(STACK_BASE + 2); a.i('%write-internal-register', 3)    # SP
    a.i('%jump', 'LP', 0)
    return a


def image(device=None):
    if device is None:
        with tempfile.TemporaryDirectory() as d:
            device = os.path.join(d, 'device-prom.bin')
            assemble_device_prom(device)
            version, sections, entry = read_device_prom(device)
    else:
        version, sections, entry = read_device_prom(device)
    a = build(version, sections, entry)
    code = a.assemble()
    words = dict(comm_area())
    for vma, w in code.items():
        words[vma - PROM_VMA] = w
    if max(words) >= DEVICE_WORD:
        sys.exit("bootprom: the Boot ROM stage runs into the Device PROM's words")
    at = DEVICE_WORD
    for _, ws in sections:
        for w in ws:
            words[at] = w
            at += 1
    if at > PROM_RAM_WORDS:
        sys.exit(f"bootprom: {at} words don't fit the core's {PROM_RAM_WORDS}-word PROM")
    return words, (version, sections, entry)


def main():
    args = sys.argv[1:]
    if args[:1] == ['--device-prom']:
        assemble_device_prom(args[1])
        version, sections, entry = read_device_prom(args[1])
        print(f"{args[1]}: Device PROM version {version}, entry {entry:08x}, "
              + ", ".join(f"{len(ws)} words at {vma:08x}" for vma, ws in sections))
        return
    out = args[0] if args else 'boot_prom.mem'
    words, (version, sections, entry) = image(args[1] if len(args) > 1 else None)
    # Padded with fixnum 0 to the size of the core's PROM block RAM (rtl/xl).
    with open(out, 'w') as f:
        for i in range(PROM_RAM_WORDS):
            tag, data = words.get(i, (FIX, 0))
            f.write(f"{tag:02x}{data:08x}\n")
    stage = max(k for k in words if k < DEVICE_WORD)
    used = DEVICE_WORD + sum(len(ws) for _, ws in sections)
    print(f"{out}: {PROM_RAM_WORDS} words; Boot ROM stage {0o100:o}-{stage:o} (octal), "
          f"Device PROM version {version} at {DEVICE_WORD:o}-{used - 1:o}, entry {entry:08x}")


if __name__ == '__main__':
    main()
