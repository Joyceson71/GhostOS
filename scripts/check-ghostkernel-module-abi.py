#!/usr/bin/env python3
"""Static symbol contract fixtures without a built kernel."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-module-abi.py")))
row="0x00000000\t_printk\tvmlinux\tEXPORT_SYMBOL\t\n"
table=m["exports"](row)
assert m["imports"]("_printk U\n",table)==["_printk"]
for bad in ("",row+row,row.replace("0x00000000","bad"),row.replace("EXPORT_SYMBOL","OTHER"),row.replace("\t_printk\t","\t\t")):
    try:m["exports"](bad)
    except ValueError:pass
    else:raise AssertionError("Bad export table accepted")
for text,source in (("missing U\n",row),("_printk w\n",row),("_printk U\n_printk U\n",row),
                    ("_printk U\n",row.replace("vmlinux","drivers/other")),
                    ("_printk U\n",row.replace("EXPORT_SYMBOL\t","EXPORT_SYMBOL\tNS")),
                    ("_printk U\n",row.replace("0x00000000","0x12345678")),("",row)):
    try:m["imports"](text,m["exports"](source))
    except ValueError:pass
    else:raise AssertionError("Bad symbol contract accepted")
print("Module ABI fixtures passed: one valid and twelve rejected symbol cases.")
