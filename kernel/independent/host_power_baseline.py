#!/usr/bin/env python3
"""Read-only Linux host inventory. Not a native GhostKernel measurement."""
from pathlib import Path
import platform
import time
CPU=Path('/sys/devices/system/cpu')
def read(p):
    try:return p.read_text().strip()
    except OSError:return 'unavailable'
print('Linux host baseline only:',platform.release())
info=read(Path('/proc/cpuinfo')).split('\n\n')[0]
for line in info.splitlines():
    if line.startswith('model name'):print(line)
    if line.startswith('flags'):
        flags=set(line.split(':',1)[1].split())
        print('CPU capabilities:', ' '.join(f'{x}={int(x in flags)}' for x in ('pcid','invpcid','arat','cppc','constant_tsc','nonstop_tsc')))
print('Idle driver:',read(CPU/'cpuidle/current_driver'))
for p in sorted((CPU/'cpu0/cpuidle').glob('state*')):
    print('Idle state',read(p/'name'),'exit latency us',read(p/'latency'))
f=CPU/'cpu0/cpufreq'
for x in ('scaling_driver','scaling_governor','energy_performance_preference','cpuinfo_min_freq','cpuinfo_max_freq','scaling_min_freq','scaling_max_freq'):
    print(x+':',read(f/x))
print('Observed frequency samples kHz:',end=' ',flush=True)
for i in range(3):
    print(read(f/'scaling_cur_freq'),end=' ',flush=True);time.sleep(.5)
print('\nNo settings changed. Samples are workload-dependent; no power or native-kernel claims.')
