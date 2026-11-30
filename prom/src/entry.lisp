;;;; SPDX-License-Identifier: MIT
;;;; entry.lisp -- the Device PROM's entry: status lights, main-board cache, console, boot data area

(:label boot-entry)
;; Entered by the Boot ROM in FEP mode on the boot stack (*BOOT-STACK-BASE*), after it has
;; copied this PROM into memory and noted its version in BOOT-DEVICE-PROM-VERSION.
;; 1. Early POST milestone on the status lights
(merlin-led #x01)

;; 2. Enable Merlin-II Main-Board Memory Cache Mode 2 (PMA 0x0A000004 <- 0x02)
;;    Prevents Genera's cache-disabled hardware warning on boot.
(pma-write PMA-CACHE-CTRL #x02)
(merlin-led #x02)

;; 3. The console: video timing and a clear screen, the link to the keyboard
(call-void console-init)

;; 4. BOOT-DATA-AREA (0xF804096E..0xF8040978; the kernel's load leaves it alone).  The kernel
;;    takes BOOT-COLOR-STARTUP-FILE-DPN and BOOT-SELECTED-CONSOLE-TYPE only when they are fixnums
;;    (READ-SYNC-FILE, MAKE-CONSOLE-STREAM); NIL has it look for the file and the console itself.
;;    0xF8040976, BOOT-DEVICE-PROM-VERSION, is the Boot ROM's and stays.
(gvar-store VMA-BOOT-SPY-CMD    (push-fixnum 0))
(gvar-store VMA-BOOT-SPY-STATUS (push-fixnum 0))
(gvar-store VMA-BOOT-CRASH-ACTION (push-fixnum 2))
(gvar-store #xF8040971 (word :cdr :jump :dtp :nil :data VMA-NIL))
(gvar-store #xF8040972 (word :cdr :jump :dtp :nil :data VMA-NIL))
(gvar-store #xF8040973 (word :cdr :jump :dtp :nil :data VMA-NIL))
(gvar-store #xF8040974 (word :cdr :jump :dtp :nil :data VMA-NIL))
(gvar-store VMA-BOOT-FEP-KERNEL-DPN (word :cdr :jump :dtp :nil :data VMA-NIL))
(gvar-store #xF8040977 (word :cdr :jump :dtp :nil :data VMA-NIL))
(gvar-store #xF8040978 (word :cdr :jump :dtp :nil :data VMA-NIL))

;; 5. Call main boot orchestrator (does not return on success).  The boot communication area
;;    (0xFFFE0000) is the Boot ROM's own words and is not written here.
(call-void boot-main)

;; Error halt fallback (LED 0x0F)
(:label boot-fatal-halt)
(merlin-led #x0F)
(halt)
(branch boot-fatal-halt)
