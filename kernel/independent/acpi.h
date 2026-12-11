#ifndef GHOST_ACPI_H
#define GHOST_ACPI_H
#include <stdint.h>
int acpi_test(void);
int acpi_init(uint32_t info);
void acpi_status(void);
void acpi_cpus(void);
int acpi_apic_test(void);
int acpi_timer_test(void);
int acpi_power(unsigned reboot);
void apic_interrupt(void);
void apic_irq_entry(void);
void apic_spurious_entry(void);
#endif
