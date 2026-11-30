;;;; SPDX-License-Identifier: MIT
;;;; boot-prom.lisp — Clean-Room Open-Source XL1200 SCSI & ISO-9660 CD-ROM Boot PROM
;;;;
;;;; After the boot PROM of unya/xl1200-emu (prom/README.md says what differs).  Assembles
;;;; with prom/ivasm into a checksummed IFEP prom container, the format of Symbolics' Device
;;;; PROMs; tools/bootprom.py puts it in the core's PROM behind the Boot ROM stage, which
;;;; copies it to its address and enters it at boot-entry.

(module :arch :ivory-rev4
        :format :ifep-prom
        :entry boot-entry
        :meta (:prom-version "J"
               :header-words (#x00000001 #x01F80410 #x4A000000 #x08000001 #x00000053))

  (section :vma #xF8007162 :name :code
    (:include "hw-defs.lisp")
    (:include "entry.lisp")
    (:include "console.lisp")
    (:include "scsi-wd33c93a.lisp")
    (:include "fep-loader.lisp")
    (:include "fepfs-boot.lisp")
    (:include "iso9660-boot.lisp")
    (:include "boot-main.lisp")
    (:include "font8x8.lisp")))
