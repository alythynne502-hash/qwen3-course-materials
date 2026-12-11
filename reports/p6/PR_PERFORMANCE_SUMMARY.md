# Performance summary

All numbers are measured project records, not predictions. The latest-upstream
independent result is neutral. The fixed-revision course result is conditional
on CPU, context, concurrency, and thread configuration.

## 1. Measurement setup

| Item | Value |
|---|---|
| Machine | Intel Core i7-13620H, 6 P-cores + 4 E-cores, 16 threads |
| Memory | 15.65 GiB usable |
| GPU | NVIDIA GeForce RTX 4060 Laptop, 8,188 MiB |
| OS | Windows 10.0.26300 x64 |
| Compiler | Visual Studio 18 / MSVC 19.51, x64 Release |
| CPU model | Qwen3-1.7B Q4_K_M, KV F16/F16 |
| Server flags | `-c 16384 -b 2048 -ub 512 -np 4 -t 8 -tb 16 -fa on` |
| Workload | 512 prompt tokens, 128 generated tokens per request |
| Sampling | `temperature=0`, `top_k=1`, `ignore_eos=true`, `cache_prompt=false` |
| Protocol | one server per window; alternating original/patched order; paired ratios |
| Statistics | median paired ratio; 10,000-sample bootstrap 95% CI; Wilcoxon p value descriptive |

The machine is shared; background load and GPU clock ramp limit precision.
CUDA results are direction-only where the confidence interval crosses 1.

## 2. Fixed-revision course result

This is the P5 result on a fixed revision with a one-line predicate variant.
It is not a claim about the latest upstream.

| Condition | Throughput ratio [95% CI] | Positive/n | TPOT ratio | E2E ratio |
|---|---|---:|---:|---:|
| CPU l512 np1 | 0.992 [0.942, 1.013] | 2/5 | 1.003 | 1.008 |
| CPU l512 np2 | **1.057 [1.004, 1.098]** | 5/5 | **0.916** | **0.946** |
| CPU l512 np4 | **1.042 [1.012, 1.074]** | 10/10 | **0.928** | **0.960** |
| CPU l4096 np1 | 0.993 [0.979, 1.019] | 2/5 | 0.998 | 1.007 |
| CPU l4096 np2 | 1.052 [0.996, 1.121] | 4/5 | **0.921** | 0.951 |
| CPU l4096 np4 | 0.996 [0.931, 1.093] | 1/5 | 1.025 | 1.005 |

Key reading: CPU l512 np4 is +4.2% throughput, TPOT −7.2%, E2E −4.0%, with
10/10 positive pairs and Wilcoxon two-sided p=0.002. CPU l512 np2 is +5.7%
(5/5). CPU single request is neutral (0.992/0.993, CI crossing 1).

## 3. CUDA

All 12 CUDA condition confidence intervals crossed 1. Point estimates ranged
from 0.999 to 1.062; the largest positive point estimate had only 3/5
positive pairs and is treated as noise. **No CUDA improvement is claimed.**
The only CUDA statement is that no clear regression was observed.

## 4. Independent P6 reproduction on the newer base

Separate worktrees and builds, one server per window, alternating order,
`51b2562cd` base, CPU, prompt 512, generated 128.

| Condition | Version pair | Pairs | Original median (tok/s) | Patched median (tok/s) | Ratio | 95% CI | Direction |
|---|---|---|---:|---:|---:|---|---|
| PM1 CPU 1.7B np4 | newer base | 3 | 27.602 | 27.578 | 1.0120 | [0.9763, 1.0435] | 2 positive, 1 negative |
| PM2 CPU 1.7B np1 | newer base | 1 | 16.641 | 16.181 | 0.9724 | not applicable | 1 negative |
| PM3 CUDA 1.7B np4 | project build | 1 | 345.072 | 348.275 | 1.0093 | not applicable | 1 positive |

PM1 is neutral: the point estimate is +1.2%, but the CI crosses 1 and the
individual pairs were 1.0435, 0.9763, 1.0120. This does **not** reproduce the
course +4.2%. PM2 is a single pair where both versions select the same pool;
it is noise. PM3 has one pair and is direction-only.

## 5. Generalization and negative results

CPU Qwen3-1.7B Q4_K_M np4 unless noted:

| Condition | Ratio | 95% CI | Positive/n |
|---|---:|---|---:|
| 0.6B CPU np1 | 0.999 | [0.864, 1.149] | 2/5 |
| 0.6B CPU np4 | 1.123 | [0.978, 1.284] | 4/5 |
| 0.6B CUDA np4 | 0.997 | [0.989, 1.117] | 1/5 |
| Q8_0 CPU np4 | 0.980 | [0.968, 1.099] | 2/5 |
| Q5_K_M CPU np4 | **0.953** | [0.936, 0.964] | 0/5 |
| Q3_K_M CPU np4 | **0.926** | [0.880, 0.976] | 0/5 |
| KV F16 l4096 np4 | 0.973 | [0.931, 1.093] | 1/3 |
| KV Q8_0 l4096 np4 | **1.042** | [1.024, 1.070] | 3/3 |
| KV Q8_0/Q4_0 l4096 np4 | 0.981 | [0.940, 0.991] | 0/3 |
| l8192 CPU np2 | 0.973 | [0.946, 1.077] | 1/5 |

Lower-bit weight quantization shows consistent negative results in this setup.
A plausible explanation is that decode becomes more memory-bound and extra
thread coordination outweighs any benefit, but this is a hypothesis, not a
proven mechanism. The change is not a universal speedup.

## 6. H2 ablation

H2 (t16/tb8) remains inconclusive:

| Condition | Ratio | 95% CI |
|---|---:|---|
| H2 np1 | 0.994 | [0.958, 1.015] |
| H2 np4 | 0.972 | [0.791, 1.132] |

One H2 np4 window was affected by a background process, widening the CI. H2 is
not presented as a confirmed mechanism.

## 7. What the numbers do not show

- No universal speedup: CPU single-request and most CUDA conditions are
  neutral; low-bit quantization can regress.
- No claim that the latest upstream reproduces +4.2%; its measured result is
  neutral.
- No claim about shared-token performance; that case is covered by unit tests
  and routing evidence, not a model benchmark.
- No claim about other models, GPUs, operating systems, or server loads.
- No claim of upstream approval or merge.
