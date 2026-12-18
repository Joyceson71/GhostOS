CC = gcc
LD = ld
BUILD = build
FAULTS = write rodata nx null smep smap guard idt canary doublefault layout aliaswrite aliasexec redhead redtail slabuaf pageuaf nmistack mcstack
ifeq ($(KASAN),1)
ifeq ($(BUILD),build)
$(error KASAN requires a distinct BUILD directory, e.g. BUILD=build/kasan)
endif
FAULTS += kasanread kasanwrite kasanpage kasanunder kasanwide
endif
FAULT_ELFS = $(addprefix $(BUILD)/ghost-native-,$(addsuffix .elf,$(FAULTS)))
CFLAGS = -m64 -std=c11 -O2 -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-pie -mcmodel=kernel -fstack-protector-strong -mstack-protector-guard=global -fno-asynchronous-unwind-tables -mno-red-zone -mgeneral-regs-only
ifeq ($(PCID),1)
ifeq ($(BUILD),build)
$(error PCID requires a distinct BUILD directory, e.g. BUILD=build/pcid)
endif
CFLAGS += -DGHOST_EXPERIMENTAL_PCID
endif
ifeq ($(MAGAZINE),1)
ifeq ($(BUILD),build)
$(error MAGAZINE requires a distinct BUILD directory, e.g. BUILD=build/magazine)
endif
CFLAGS += -DGHOST_TABLE_MAGAZINE
endif
ifeq ($(ATOMIC_PAGES),1)
ifeq ($(BUILD),build)
$(error ATOMIC_PAGES requires a distinct BUILD directory)
endif
ifeq ($(MAGAZINE),1)
$(error ATOMIC_PAGES and MAGAZINE are alternative allocator configurations)
endif
CFLAGS += -DGHOST_ATOMIC_PAGES
endif
ifeq ($(HW_LAB),1)
ifeq ($(BUILD),build)
$(error HW_LAB requires a distinct BUILD directory)
endif
CFLAGS += -DGHOST_HW_LAB
endif
BASE_CFLAGS := $(CFLAGS)
ifeq ($(KASAN),1)
CFLAGS += -DGHOST_KASAN -fsanitize=kernel-address --param=asan-instrumentation-with-call-threshold=0 --param=asan-stack=0 --param=asan-globals=0 --param=asan-instrument-allocas=0
RUNTIME_CFLAGS = $(BASE_CFLAGS) -DGHOST_KASAN
else
RUNTIME_CFLAGS = $(BASE_CFLAGS)
endif
.PHONY: all check iso test-iso panic-iso
all: $(BUILD)/ghost-native.elf
$(BUILD):
	mkdir -p "$@"
$(BUILD)/mp_sched.o: mp_sched.c mp_sched.h sdk/include/ghost_start.h smp.h acpi.h process.h user.h memory.h paging.h console.h elf.h sdk/include/ghost_abi.h vfs.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/mp_entry.o: mp_entry.S | $(BUILD)
	$(CC) -m64 -c $< -o $@
$(BUILD)/smp.o: smp.c smp.h acpi.h paging.h console.h hal.h memory.h mp_sched.h user.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/ap_start.o: ap_start.S | $(BUILD)
	$(CC) -m64 -c $< -o $@
$(BUILD)/acpi.o: acpi.c acpi.h dmar.h ivrs.h ivrs_topology.h aml_static.h smp.h paging.h console.h hal.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/iommu.o: iommu.c iommu.h dma_policy.h iova_plan.h amd_controller.h spin_guard.h memory.h pci.h acpi.h paging.h layout.h hal.h console.h smp.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/storage.o: storage.c storage.h block.h scsi.h usb.h console.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/nvme.o: nvme.c iommu.h memory.h console.h storage.h pci.h paging.h hal.h timer.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/ahci.o: ahci.c storage.h pci.h paging.h hal.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/audio.o: audio.c audio.h console.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/hda.o: hda.c audio.h pci.h paging.h hal.h timer.h console.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/scsi.o: scsi.c scsi.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/fat32.o: fat32.c fat32.h scsi.h vfs.h storage.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/usb.o: usb.c usb.h keyboard.h mouse.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/xhci.o: xhci.c memory.h usb.h scsi.h pci.h iommu.h paging.h hal.h keyboard.h mouse.h console.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/virtio_net.o: virtio_net.c netdev.h pci.h hal.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/net.o: net.c net.h netdev.h timer.h console.h hal.h process.h paging.h user.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/toolkit.o: toolkit.c toolkit.h gui.h | $(BUILD)
	$(CC) $(BASE_CFLAGS) -mcmodel=small -fno-stack-protector -Os -c $< -o $@
$(BUILD)/toolkit_entry.o: toolkit_entry.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/%-client.o: %_app.c toolkit.h gui.h | $(BUILD)
	$(CC) $(BASE_CFLAGS) -mcmodel=small -fno-stack-protector -Os -c $< -o $@
$(BUILD)/%-client.elf: $(BUILD)/%-client.o $(BUILD)/toolkit.o $(BUILD)/toolkit_entry.o $(BUILD)/string.o user_app.ld
	$(LD) -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T user_app.ld -o $@ $(filter %.o,$^)
$(BUILD)/workspace_elf.o: workspace_elf.S $(BUILD)/desktop-client.elf $(BUILD)/files-client.elf $(BUILD)/editor-client.elf | $(BUILD)
	$(CC) -m64 -fno-pie -DDESKTOP_ELF='"$(BUILD)/desktop-client.elf"' -DFILES_ELF='"$(BUILD)/files-client.elf"' -DEDITOR_ELF='"$(BUILD)/editor-client.elf"' -c $< -o $@
$(BUILD)/gui.o: gui.c gui.h graphics.h process.h paging.h user.h console.h mouse.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/gui-app.o: gui_app.c gui.h | $(BUILD)
	$(CC) $(BASE_CFLAGS) -mcmodel=small -fno-stack-protector -c $< -o $@
$(BUILD)/gui-app.elf: $(BUILD)/gui-app.o user_app.ld
	$(LD) -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T user_app.ld -o $@ $<
$(BUILD)/gui_elf.o: gui_elf.S $(BUILD)/gui-app.elf | $(BUILD)
	$(CC) -m64 -fno-pie -DGUI_ELF_PATH='"$(BUILD)/gui-app.elf"' -c $< -o $@
$(BUILD)/wm.o: wm.c wm.h graphics.h console.h mouse.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/graphics.o: graphics.c graphics.h mouse.h paging.h console.h hal.h keyboard.h wm.h gui.h process.h timer.h memory.h user.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/mouse.o: mouse.c mouse.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/keyboard.o: keyboard.c keyboard.h hal.h timer.h mouse.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/vga.o: vga.c vga.h hal.h pci.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/pci.o: pci.c pci.h iommu.h acpi.h hal.h console.h spin_guard.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/block.o: block.c block.h pci.h hal.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/diskfs.o: diskfs.c diskfs.h block.h ramfs.h vfs.h storage.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/console.o: console.c console.h timer.h hal.h keyboard.h vga.h graphics.h net.h usb.h scsi.h fat32.h audio.h storage.h acpi.h smp.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/shell.o: shell.c shell.h iommu.h timer.h sdk/include/ghost_start.h console.h process.h paging.h vfs.h ramfs.h memory.h block.h diskfs.h keyboard.h vga.h pci.h graphics.h mouse.h net.h usb.h scsi.h fat32.h audio.h storage.h acpi.h smp.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/shell-app.o: shell_app.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/shell-app.elf: $(BUILD)/shell-app.o user_app.ld
	$(LD) -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T user_app.ld -o $@ $<
$(BUILD)/shell_elf.o: shell_elf.S $(BUILD)/shell-app.elf | $(BUILD)
	$(CC) -m64 -fno-pie -DSHELL_ELF_PATH='"$(BUILD)/shell-app.elf"' -c $< -o $@
$(BUILD)/vfs.o: vfs.c vfs.h ramfs.h process.h paging.h user.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/ramfs.o: ramfs.c ramfs.h vfs.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/ipc.o: ipc.c ipc.h process.h memory.h user.h paging.h vfs.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/string.o: string.c | $(BUILD)
	$(CC) $(BASE_CFLAGS) -mcmodel=small -fno-stack-protector -c $< -o $@
$(BUILD)/entry.o: entry.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/kernel.o: kernel.c memory.h paging.h timer.h scheduler.h user.h process.h ipc.h vfs.h console.h shell.h keyboard.h graphics.h mouse.h wm.h gui.h net.h usb.h scsi.h fat32.h audio.h storage.h acpi.h smp.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/kernel-test.o: kernel.c memory.h paging.h timer.h scheduler.h user.h process.h ipc.h vfs.h console.h shell.h keyboard.h graphics.h mouse.h wm.h gui.h net.h usb.h scsi.h fat32.h audio.h storage.h acpi.h smp.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -DGHOST_TEST_EXIT -c $< -o $@
$(BUILD)/exceptions.o: exceptions.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/scheduler.o: scheduler.c scheduler.h timer.h paging.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/user.o: user.c user.h paging.h memory.h process.h timer.h ipc.h vfs.h console.h gui.h net.h usb.h scsi.h fat32.h audio.h storage.h acpi.h smp.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/process.o: process.c process.h elf.h sdk/include/ghost_abi.h paging.h memory.h user.h timer.h ipc.h vfs.h console.h gui.h ramfs.h net.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/elf.o: elf.c elf.h sdk/include/ghost_abi.h process.h user.h paging.h vfs.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/user_app.o: user_app.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/user-app.elf: $(BUILD)/user_app.o user_app.ld
	$(LD) -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T user_app.ld -o $@ $<
$(BUILD)/user_elf.o: user_elf.S $(BUILD)/user-app.elf | $(BUILD)
	$(CC) -m64 -fno-pie -DUSER_ELF_PATH='"$(BUILD)/user-app.elf"' -c $< -o $@
$(BUILD)/user_entry.o: user_entry.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/user_program.o: user_program.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/context.o: context.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/timer.o: timer.c timer.h hal.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/irq.o: irq.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/paging.o: paging.c paging.h memory.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/memory.o: memory.c memory_atomic.inc memory.h kasan.h smp.h | $(BUILD)
	$(CC) $(RUNTIME_CFLAGS) -c $< -o $@
$(BUILD)/kasan.o: kasan.c kasan.h | $(BUILD)
	$(CC) $(RUNTIME_CFLAGS) -c $< -o $@
$(BUILD)/kernel-string.o: string.c | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/ghost-native.elf: $(BUILD)/entry.o $(BUILD)/exceptions.o $(BUILD)/memory.o $(BUILD)/kasan.o $(BUILD)/paging.o $(BUILD)/timer.o $(BUILD)/irq.o $(BUILD)/scheduler.o $(BUILD)/context.o $(BUILD)/user.o $(BUILD)/user_entry.o $(BUILD)/user_program.o $(BUILD)/process.o $(BUILD)/elf.o $(BUILD)/user_elf.o $(BUILD)/kernel-string.o $(BUILD)/ipc.o $(BUILD)/vfs.o $(BUILD)/ramfs.o $(BUILD)/console.o $(BUILD)/shell.o $(BUILD)/shell_elf.o $(BUILD)/pci.o $(BUILD)/iommu.o $(BUILD)/block.o $(BUILD)/diskfs.o $(BUILD)/keyboard.o $(BUILD)/vga.o $(BUILD)/graphics.o $(BUILD)/mouse.o $(BUILD)/wm.o $(BUILD)/gui.o $(BUILD)/gui_elf.o $(BUILD)/workspace_elf.o $(BUILD)/virtio_net.o $(BUILD)/net.o $(BUILD)/usb.o $(BUILD)/xhci.o $(BUILD)/scsi.o $(BUILD)/fat32.o $(BUILD)/audio.o $(BUILD)/hda.o $(BUILD)/storage.o $(BUILD)/nvme.o $(BUILD)/ahci.o $(BUILD)/acpi.o $(BUILD)/smp.o $(BUILD)/ap_start.o $(BUILD)/mp_sched.o $(BUILD)/mp_entry.o $(BUILD)/kernel.o linker.ld kaslr_reloc.py
	$(LD) --emit-relocs -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T linker.ld -o $@ $(filter %.o,$^)
	python3 kaslr_reloc.py $@
	objcopy --remove-relocations='*' $@
$(BUILD)/ghost-native-test.elf: $(BUILD)/entry.o $(BUILD)/exceptions.o $(BUILD)/memory.o $(BUILD)/kasan.o $(BUILD)/paging.o $(BUILD)/timer.o $(BUILD)/irq.o $(BUILD)/scheduler.o $(BUILD)/context.o $(BUILD)/user.o $(BUILD)/user_entry.o $(BUILD)/user_program.o $(BUILD)/process.o $(BUILD)/elf.o $(BUILD)/user_elf.o $(BUILD)/kernel-string.o $(BUILD)/ipc.o $(BUILD)/vfs.o $(BUILD)/ramfs.o $(BUILD)/console.o $(BUILD)/shell.o $(BUILD)/shell_elf.o $(BUILD)/pci.o $(BUILD)/iommu.o $(BUILD)/block.o $(BUILD)/diskfs.o $(BUILD)/keyboard.o $(BUILD)/vga.o $(BUILD)/graphics.o $(BUILD)/mouse.o $(BUILD)/wm.o $(BUILD)/gui.o $(BUILD)/gui_elf.o $(BUILD)/workspace_elf.o $(BUILD)/virtio_net.o $(BUILD)/net.o $(BUILD)/usb.o $(BUILD)/xhci.o $(BUILD)/scsi.o $(BUILD)/fat32.o $(BUILD)/audio.o $(BUILD)/hda.o $(BUILD)/storage.o $(BUILD)/nvme.o $(BUILD)/ahci.o $(BUILD)/acpi.o $(BUILD)/smp.o $(BUILD)/ap_start.o $(BUILD)/mp_sched.o $(BUILD)/mp_entry.o $(BUILD)/kernel-test.o linker.ld kaslr_reloc.py
	$(LD) --emit-relocs -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T linker.ld -o $@ $(filter %.o,$^)
	python3 kaslr_reloc.py $@
	objcopy --remove-relocations='*' $@
check: all $(BUILD)/ghost-native-test.elf $(BUILD)/ghost-native-panic.elf $(FAULT_ELFS)
	grub-file --is-x86-multiboot2 $(BUILD)/ghost-native.elf
	grub-file --is-x86-multiboot2 $(BUILD)/ghost-native-test.elf
	test -z "$$(nm -u $(BUILD)/ghost-native.elf)"
	test -z "$$(nm -u $(BUILD)/ghost-native-test.elf)"
	@set -e; for image in $(BUILD)/ghost-native-panic.elf $(FAULT_ELFS); do grub-file --is-x86-multiboot2 "$$image"; test -z "$$(nm -u "$$image")"; done
iso: check
	mkdir -p $(BUILD)/iso/boot/grub
	cp $(BUILD)/ghost-native.elf $(BUILD)/iso/boot/kernel.elf
	cp grub.cfg $(BUILD)/iso/boot/grub/grub.cfg
	grub-mkrescue -o $(BUILD)/ghost-native.iso $(BUILD)/iso
test-iso: check
	mkdir -p $(BUILD)/test-iso/boot/grub
	cp $(BUILD)/ghost-native-test.elf $(BUILD)/test-iso/boot/kernel.elf
	cp grub.cfg $(BUILD)/test-iso/boot/grub/grub.cfg
	grub-mkrescue -o $(BUILD)/ghost-native-test.iso $(BUILD)/test-iso

$(BUILD)/kernel-panic.o: kernel.c memory.h paging.h timer.h scheduler.h user.h process.h ipc.h vfs.h console.h shell.h keyboard.h graphics.h mouse.h wm.h gui.h net.h usb.h scsi.h fat32.h audio.h storage.h acpi.h smp.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -DGHOST_TEST_EXIT -DGHOST_TEST_PANIC -c $< -o $@
$(BUILD)/ghost-native-panic.elf: $(BUILD)/entry.o $(BUILD)/exceptions.o $(BUILD)/memory.o $(BUILD)/kasan.o $(BUILD)/paging.o $(BUILD)/timer.o $(BUILD)/irq.o $(BUILD)/scheduler.o $(BUILD)/context.o $(BUILD)/user.o $(BUILD)/user_entry.o $(BUILD)/user_program.o $(BUILD)/process.o $(BUILD)/elf.o $(BUILD)/user_elf.o $(BUILD)/kernel-string.o $(BUILD)/ipc.o $(BUILD)/vfs.o $(BUILD)/ramfs.o $(BUILD)/console.o $(BUILD)/shell.o $(BUILD)/shell_elf.o $(BUILD)/pci.o $(BUILD)/iommu.o $(BUILD)/block.o $(BUILD)/diskfs.o $(BUILD)/keyboard.o $(BUILD)/vga.o $(BUILD)/graphics.o $(BUILD)/mouse.o $(BUILD)/wm.o $(BUILD)/gui.o $(BUILD)/gui_elf.o $(BUILD)/workspace_elf.o $(BUILD)/virtio_net.o $(BUILD)/net.o $(BUILD)/usb.o $(BUILD)/xhci.o $(BUILD)/scsi.o $(BUILD)/fat32.o $(BUILD)/audio.o $(BUILD)/hda.o $(BUILD)/storage.o $(BUILD)/nvme.o $(BUILD)/ahci.o $(BUILD)/acpi.o $(BUILD)/smp.o $(BUILD)/ap_start.o $(BUILD)/mp_sched.o $(BUILD)/mp_entry.o $(BUILD)/kernel-panic.o linker.ld kaslr_reloc.py
	$(LD) --emit-relocs -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T linker.ld -o $@ $(filter %.o,$^)
	python3 kaslr_reloc.py $@
	objcopy --remove-relocations='*' $@
panic-iso: $(BUILD)/ghost-native-panic.elf
	grub-file --is-x86-multiboot2 $(BUILD)/ghost-native-panic.elf
	mkdir -p $(BUILD)/panic-iso/boot/grub
	cp $(BUILD)/ghost-native-panic.elf $(BUILD)/panic-iso/boot/kernel.elf
	cp grub.cfg $(BUILD)/panic-iso/boot/grub/grub.cfg
	grub-mkrescue -o $(BUILD)/ghost-native-panic.iso $(BUILD)/panic-iso

# Separate destructive controls, never linked into the normal kernel.
.PHONY: fault-isos
fault-isos: $(addprefix $(BUILD)/ghost-native-,$(addsuffix .iso,$(FAULTS)))
$(BUILD)/kernel-fault-%.o: kernel.c layout.h memory.h paging.h timer.h scheduler.h user.h process.h ipc.h vfs.h console.h shell.h keyboard.h graphics.h mouse.h wm.h gui.h net.h usb.h scsi.h fat32.h audio.h storage.h acpi.h smp.h mp_sched.h | $(BUILD)
	$(CC) $(CFLAGS) -DGHOST_TEST_EXIT -DGHOST_TEST_$$(echo $* | tr a-z A-Z) -c $< -o $@
$(BUILD)/ghost-native-%.elf: $(BUILD)/entry.o $(BUILD)/exceptions.o $(BUILD)/memory.o $(BUILD)/kasan.o $(BUILD)/paging.o $(BUILD)/timer.o $(BUILD)/irq.o $(BUILD)/scheduler.o $(BUILD)/context.o $(BUILD)/user.o $(BUILD)/user_entry.o $(BUILD)/user_program.o $(BUILD)/process.o $(BUILD)/elf.o $(BUILD)/user_elf.o $(BUILD)/kernel-string.o $(BUILD)/ipc.o $(BUILD)/vfs.o $(BUILD)/ramfs.o $(BUILD)/console.o $(BUILD)/shell.o $(BUILD)/shell_elf.o $(BUILD)/pci.o $(BUILD)/iommu.o $(BUILD)/block.o $(BUILD)/diskfs.o $(BUILD)/keyboard.o $(BUILD)/vga.o $(BUILD)/graphics.o $(BUILD)/mouse.o $(BUILD)/wm.o $(BUILD)/gui.o $(BUILD)/gui_elf.o $(BUILD)/workspace_elf.o $(BUILD)/virtio_net.o $(BUILD)/net.o $(BUILD)/usb.o $(BUILD)/xhci.o $(BUILD)/scsi.o $(BUILD)/fat32.o $(BUILD)/audio.o $(BUILD)/hda.o $(BUILD)/storage.o $(BUILD)/nvme.o $(BUILD)/ahci.o $(BUILD)/acpi.o $(BUILD)/smp.o $(BUILD)/ap_start.o $(BUILD)/mp_sched.o $(BUILD)/mp_entry.o $(BUILD)/kernel-fault-%.o linker.ld kaslr_reloc.py
	$(LD) --emit-relocs -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T linker.ld -o $@ $(filter %.o,$^)
	python3 kaslr_reloc.py $@
	objcopy --remove-relocations='*' $@
$(BUILD)/ghost-native-%.iso: $(BUILD)/ghost-native-%.elf grub.cfg
	grub-file --is-x86-multiboot2 $<
	mkdir -p $(BUILD)/$*-iso/boot/grub
	cp $< $(BUILD)/$*-iso/boot/kernel.elf
	cp grub.cfg $(BUILD)/$*-iso/boot/grub/grub.cfg
	grub-mkrescue -o $@ $(BUILD)/$*-iso

.PHONY: graphics-iso
$(BUILD)/entry-graphics.o: entry.S | $(BUILD)
	$(CC) -m64 -fno-pie -DGHOST_GRAPHICS -c $< -o $@
$(BUILD)/ghost-graphics.elf: $(BUILD)/ghost-native.elf $(BUILD)/entry-graphics.o
	$(LD) --emit-relocs -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T linker.ld -o $@ $(BUILD)/entry-graphics.o $(BUILD)/exceptions.o $(BUILD)/memory.o $(BUILD)/kasan.o $(BUILD)/paging.o $(BUILD)/timer.o $(BUILD)/irq.o $(BUILD)/scheduler.o $(BUILD)/context.o $(BUILD)/user.o $(BUILD)/user_entry.o $(BUILD)/user_program.o $(BUILD)/process.o $(BUILD)/elf.o $(BUILD)/user_elf.o $(BUILD)/kernel-string.o $(BUILD)/ipc.o $(BUILD)/vfs.o $(BUILD)/ramfs.o $(BUILD)/console.o $(BUILD)/shell.o $(BUILD)/shell_elf.o $(BUILD)/pci.o $(BUILD)/iommu.o $(BUILD)/block.o $(BUILD)/diskfs.o $(BUILD)/keyboard.o $(BUILD)/vga.o $(BUILD)/graphics.o $(BUILD)/mouse.o $(BUILD)/wm.o $(BUILD)/gui.o $(BUILD)/gui_elf.o $(BUILD)/workspace_elf.o $(BUILD)/virtio_net.o $(BUILD)/net.o $(BUILD)/usb.o $(BUILD)/xhci.o $(BUILD)/scsi.o $(BUILD)/fat32.o $(BUILD)/audio.o $(BUILD)/hda.o $(BUILD)/storage.o $(BUILD)/nvme.o $(BUILD)/ahci.o $(BUILD)/acpi.o $(BUILD)/smp.o $(BUILD)/ap_start.o $(BUILD)/mp_sched.o $(BUILD)/mp_entry.o $(BUILD)/kernel.o
	python3 kaslr_reloc.py $@
	objcopy --remove-relocations='*' $@
	grub-file --is-x86-multiboot2 $@
graphics-iso: check $(BUILD)/ghost-graphics.elf
	mkdir -p $(BUILD)/graphics-iso/boot/grub
	cp $(BUILD)/ghost-graphics.elf $(BUILD)/graphics-iso/boot/kernel.elf
	cp grub-graphics.cfg $(BUILD)/graphics-iso/boot/grub/grub.cfg
	grub-mkrescue -o $(BUILD)/ghost-graphics.iso $(BUILD)/graphics-iso

.PHONY: sdk sdk-examples
sdk:
	$(MAKE) -C sdk BUILD="$(abspath $(BUILD))/sdk"
sdk-examples: sdk
	@set -e; for app in runtime heap files process; do \
	    $(MAKE) -C sdk BUILD="$(abspath $(BUILD))/sdk" app APP="$(CURDIR)/sdk/examples/$$app.c" OUT="$(abspath $(BUILD))/sdk/$$app.elf"; \
	done

.PHONY: sdk-wide
sdk-wide: sdk
	$(MAKE) -C sdk BUILD="$(abspath $(BUILD))/sdk" wide APP="$(CURDIR)/sdk/examples/wide.c" OUT="$(abspath $(BUILD))/sdk/wide.elf"
	$(MAKE) -C sdk BUILD="$(abspath $(BUILD))/sdk" dynamic-examples

$(wildcard $(BUILD)/*.o): Makefile

$(BUILD)/kernel.o $(BUILD)/kernel-test.o $(BUILD)/kernel-panic.o $(BUILD)/paging.o $(BUILD)/block.o $(BUILD)/ahci.o $(BUILD)/nvme.o $(BUILD)/hda.o $(BUILD)/xhci.o $(BUILD)/virtio_net.o: layout.h


.PHONY: baremetal-iso
$(BUILD)/kernel-baremetal.o: kernel.c kasan.h memory.h layout.h | $(BUILD)
	$(CC) $(CFLAGS) -DGHOST_BAREMETAL -c $< -o $@
$(BUILD)/ghost-baremetal.elf: $(BUILD)/ghost-native.elf $(BUILD)/entry-graphics.o $(BUILD)/kernel-baremetal.o
	$(LD) --emit-relocs -m elf_x86_64 -nostdlib -z max-page-size=0x1000 -T linker.ld -o $@ $(BUILD)/entry-graphics.o $(BUILD)/exceptions.o $(BUILD)/memory.o $(BUILD)/kasan.o $(BUILD)/paging.o $(BUILD)/timer.o $(BUILD)/irq.o $(BUILD)/scheduler.o $(BUILD)/context.o $(BUILD)/user.o $(BUILD)/user_entry.o $(BUILD)/user_program.o $(BUILD)/process.o $(BUILD)/elf.o $(BUILD)/user_elf.o $(BUILD)/kernel-string.o $(BUILD)/ipc.o $(BUILD)/vfs.o $(BUILD)/ramfs.o $(BUILD)/console.o $(BUILD)/shell.o $(BUILD)/shell_elf.o $(BUILD)/pci.o $(BUILD)/iommu.o $(BUILD)/block.o $(BUILD)/diskfs.o $(BUILD)/keyboard.o $(BUILD)/vga.o $(BUILD)/graphics.o $(BUILD)/mouse.o $(BUILD)/wm.o $(BUILD)/gui.o $(BUILD)/gui_elf.o $(BUILD)/workspace_elf.o $(BUILD)/virtio_net.o $(BUILD)/net.o $(BUILD)/usb.o $(BUILD)/xhci.o $(BUILD)/scsi.o $(BUILD)/fat32.o $(BUILD)/audio.o $(BUILD)/hda.o $(BUILD)/storage.o $(BUILD)/nvme.o $(BUILD)/ahci.o $(BUILD)/acpi.o $(BUILD)/smp.o $(BUILD)/ap_start.o $(BUILD)/mp_sched.o $(BUILD)/mp_entry.o $(BUILD)/kernel-baremetal.o
	python3 kaslr_reloc.py $@
	objcopy --remove-relocations='*' $@
	grub-file --is-x86-multiboot2 $@
	test -z "$$(nm -u $@)"
baremetal-iso: $(BUILD)/ghost-baremetal.elf grub-baremetal.cfg
	mkdir -p $(BUILD)/baremetal-iso/boot/grub
	cp $(BUILD)/ghost-baremetal.elf $(BUILD)/baremetal-iso/boot/kernel.elf
	cp grub-baremetal.cfg $(BUILD)/baremetal-iso/boot/grub/grub.cfg
	grub-mkrescue -o $(BUILD)/ghost-baremetal.iso $(BUILD)/baremetal-iso

# A persistent image is never a normal make target that may be overwritten.
SYSTEM_IMAGE = $(BUILD)/ghost-system.raw
.PHONY: system-image
system-image: $(BUILD)/ghost-native.elf $(BUILD)/ghost-graphics.elf
	python3 -B mksystem.py $(BUILD)/ghost-native.elf "$(SYSTEM_IMAGE)" --graphics $(BUILD)/ghost-graphics.elf

.PHONY: hwlab-iso
hwlab-iso: $(BUILD)/ghost-graphics.elf grub-hwlab.cfg
	mkdir -p $(BUILD)/hwlab-iso/boot/grub
	cp $(BUILD)/ghost-graphics.elf $(BUILD)/hwlab-iso/boot/kernel.elf
	cp grub-hwlab.cfg $(BUILD)/hwlab-iso/boot/grub/grub.cfg
	grub-mkrescue -o $(BUILD)/ghost-hwlab.iso $(BUILD)/hwlab-iso
