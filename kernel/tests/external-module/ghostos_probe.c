// SPDX-License-Identifier: GPL-2.0-only
#include <linux/init.h>
#include <linux/module.h>

static int __init ghostos_probe_init(void)
{
	pr_info("ghostos_probe: external module initialized\n");
	return 0;
}

static void __exit ghostos_probe_exit(void)
{
	pr_info("ghostos_probe: external module exited\n");
}

module_init(ghostos_probe_init);
module_exit(ghostos_probe_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("GhostKernel external module build fixture");
