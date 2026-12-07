# P1-A hardware environment

Checked at 2026-11-30T11:39:51+08:00 on Windows. Values below are a point-in-time resource snapshot, not a performance baseline.

| Item | Observed value | Collection method |
|---|---:|---|
| CPU | 13th Gen Intel Core i7-13620H | Windows registry |
| Physical / hybrid topology | 10 cores (6 P-cores + 4 E-cores), 16 logical processors | CPU model specification; logical count from `NUMBER_OF_PROCESSORS` |
| RAM total | 15.65 GiB | `GlobalMemoryStatusEx` |
| RAM available | 0.71 GiB | `GlobalMemoryStatusEx` |
| RAM load | 95% | `GlobalMemoryStatusEx` |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU | `nvidia-smi` |
| GPU memory total | 8,188 MiB | `nvidia-smi` |
| GPU memory used | 977 MiB | `nvidia-smi` |
| GPU utilization | 33% | `nvidia-smi` |
| GPU temperature / power | 60 C / 12 W (limit shown as 50 W) | `nvidia-smi` |
| C: free | 46,827,732,992 bytes | `Get-PSDrive` |
| D: free | 147,711,709,184 bytes | `Get-PSDrive` |

## Constraints

The available RAM was below 1 GiB during the check. Do not start parallel compilation, model conversion, or multiple simultaneous model loads in this state. No user process was terminated. Before a build or inference run, close only nonessential applications under the operator's control and record a new RAM/VRAM snapshot. Use a single build job until enough memory is available.

`nvidia-smi` listed no GPU compute processes despite the observed graphics-memory usage. The driver runs in WDDM mode, so allocation and utilization are sampled device-level values rather than process-attributable inference measurements.

## Update 2026-12-07 (P1-D/P1-E build and P1-G/H runs)

| Item | Observed value |
|---|---|
| NVIDIA driver | 610.91 |
| GPU memory used before builds | 3,147 MiB (desktop applications, incl. chat clients) |
| Free physical memory during builds | ~0.95–1.15 GiB; builds forced to `--parallel 1` |

The same constraints apply: GPU is shared with interactive desktop applications, so P1-G/P1-H numbers are smoke-level measurements, not a clean performance baseline. No user process was terminated at any point.
