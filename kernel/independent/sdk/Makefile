CC = gcc
AR = ar
LD = ld
BUILD = build
CFLAGS = -m64 -std=c11 -Os -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-pie -fno-stack-protector -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -mno-red-zone -Iinclude
HEADERS = $(wildcard include/*.h)
OBJECTS = $(addprefix $(BUILD)/,runtime.o string.o heap.o stdio.o)
.PHONY: all
all: $(BUILD)/libghostc.a $(BUILD)/crt0.o
$(BUILD):
	mkdir -p "$@"
$(BUILD)/%.o: src/%.c $(HEADERS) | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/crt0.o: src/crt0.S | $(BUILD)
	$(CC) -m64 -fno-pie -c $< -o $@
$(BUILD)/libghostc.a: $(OBJECTS)
	$(AR) rcs $@ $^

.PHONY: app
app: all
	@test -n "$(APP)" -a -n "$(OUT)" || { echo "Usage: make app APP=/path/main.c OUT=/path/main.elf"; exit 1; }
	$(CC) $(CFLAGS) -c "$(APP)" -o "$(OUT).o"
	$(LD) -m elf_x86_64 -nostdlib --gc-sections --strip-all -z max-page-size=0x1000 -T ../user_app.ld -o "$(OUT)" "$(BUILD)/crt0.o" "$(OUT).o" "$(BUILD)/libghostc.a"
	@rm -f "$(OUT).o"

.PHONY: wide dynamic-examples
wide: all
	@test -n "$(APP)" -a -n "$(OUT)"
	$(CC) $(CFLAGS) -c "$(APP)" -o "$(OUT).o"
	$(LD) -m elf_x86_64 -nostdlib --gc-sections --strip-all -z max-page-size=0x1000 -T wide.ld -o "$(OUT)" "$(BUILD)/crt0.o" "$(OUT).o" "$(BUILD)/libghostc.a"
	@rm -f "$(OUT).o"

PICFLAGS = -m64 -Os -Wall -Wextra -Werror -ffreestanding -fPIC -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -mno-red-zone -Iinclude
dynamic-examples: $(BUILD)/libghost.so $(BUILD)/dynamic.elf
$(BUILD)/shared.o: examples/shared.c $(HEADERS) | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/dynamic.o: examples/dynamic.c $(HEADERS) | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/libghost.so: $(BUILD)/shared.o shared.ld
	$(LD) -shared -z now --hash-style=sysv --strip-all -soname libghost.so -T shared.ld -o $@ $<
$(BUILD)/dynamic.elf: $(BUILD)/dynamic.o $(BUILD)/libghost.so dynamic.ld
	$(LD) -pie --no-dynamic-linker -z now --hash-style=sysv --strip-all -e _start -T dynamic.ld -o $@ $< -L"$(BUILD)" -lghost

.PHONY: runtime-link-examples
runtime-link-examples: $(BUILD)/rtlink.elf $(BUILD)/libextra.so $(BUILD)/chain.so $(BUILD)/cycle.so
$(BUILD)/extra.o: examples/extra.c | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/chain.o: examples/chain.c | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/cycle.o: examples/cycle.c | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/libextra.so: $(BUILD)/extra.o shared.ld
	$(LD) -shared -z now --hash-style=sysv --strip-all -soname libextra.so -T shared.ld -o $@ $<
$(BUILD)/chain.so: $(BUILD)/chain.o $(BUILD)/libextra.so shared.ld
	$(LD) -shared -z now --hash-style=sysv --strip-all -soname libghost.so -T shared.ld -o $@ $< -L"$(BUILD)" -lextra
$(BUILD)/cycle.so: $(BUILD)/cycle.o $(BUILD)/chain.so shared.ld
	$(LD) -shared -z now --hash-style=sysv --strip-all -soname libextra.so -T shared.ld -o $@ $< "$(BUILD)/chain.so"
$(BUILD)/rtlink.o: examples/runtime_link.c $(HEADERS) | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILD)/rtlink.elf: $(BUILD)/rtlink.o wide.ld
	$(LD) -m elf_x86_64 -nostdlib --strip-all -z max-page-size=0x1000 -T wide.ld -o $@ $<

.PHONY: isolation-example
isolation-example: $(BUILD)/isolation.elf
$(BUILD)/isolation.o: examples/isolation.c $(HEADERS) | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/isolation.elf: $(BUILD)/isolation.o shared.ld
	$(LD) -shared --no-undefined -z now --hash-style=sysv --strip-all -e _start -T shared.ld -o $@ $<


# Build a separate PIC archive; the legacy SDK archive stays unchanged.
.PHONY: pie
pie:
	@test -n "$(APP)" -a -n "$(OUT)"
	$(MAKE) BUILD="$(BUILD)/pic" CFLAGS="$(CFLAGS) -fPIC -fvisibility=hidden" all
	$(CC) $(CFLAGS) -fPIC -fvisibility=hidden -c "$(APP)" -o "$(OUT).o"
	$(LD) -shared --no-undefined -z now --hash-style=sysv --gc-sections -u __ghost_stdio_exit --strip-all -e _start -T shared.ld -o "$(OUT)" "$(BUILD)/pic/crt0.o" "$(OUT).o" "$(BUILD)/pic/libghostc.a"
	@rm -f "$(OUT).o"

.PHONY: memory-next-example
memory-next-example: $(BUILD)/memnext.elf
$(BUILD)/memnext.o: examples/memory_next.c $(HEADERS) | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/memnext.elf: $(BUILD)/memnext.o shared.ld
	$(LD) -shared --no-undefined -z now --hash-style=sysv --strip-all -e _start -T shared.ld -o $@ $<

.PHONY: security-example
security-example: $(BUILD)/security.elf
$(BUILD)/security.o: examples/security.c $(HEADERS) | $(BUILD)
	$(CC) $(PICFLAGS) -c $< -o $@
$(BUILD)/security.elf: $(BUILD)/security.o shared.ld
	$(LD) -shared --no-undefined -z now --hash-style=sysv --strip-all -e _start -T shared.ld -o $@ $<
