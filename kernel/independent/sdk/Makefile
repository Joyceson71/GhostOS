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
