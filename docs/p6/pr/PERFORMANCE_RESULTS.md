# Performance results

All numbers below are measured values from the project records. They are not
predictions and not a claim of universal improvement. The latest-upstream
result is neutral; the fixed-revision result is conditional on CPU, context,
concurrency, and thread configuration.

## 1. Environment

| Item | Value |
|---|---|
| CPU | Intel Core i7-13620H, 6 P-cores + 4 E-cores, 16 threads |
| Memory | 15.65 GiB usable |
| GPU | NVIDIA GeForce RTX 4060 Laptop, 8,188 MiB |
| OS | Windows 10.0.26300 x64 (Windows 11 family) |
| Driver | 610.91 |
| CUDA | 13.2, V13.2.78 |
| Compiler | Visual Studio 18 / MSVC 19.51, toolset 14.51 |
| CMake | 4.3.3 |
| Python | 3.11.7 |
| Machine state | Shared machine; no BIOS, power-plan, or GPU-power-limit changes |

## 2. Code and build

| Item | Value |
|---|---|
| Upstream repository | `ggml-org/llama.cpp` |
| Project baseline | `9a278b02b83d476d7c9758c8c91e32392f896e66` (b12855) |
| Project optimized | `8326f614d1b0c48e64872dface44e1c115128d3a` (1-line predicate + comment) |
| P6 base | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| P6 patch | `8f85082d29315553268693c570473cdf52484570` (5 files, +136/−6) |
| Latest observed upstream | `d3178706c44cca43ac5f4c37b60715f9aa254938` (web only, not fetched) |
| CPU build | Release, `BUILD_SHARED_LIBS=OFF`, `GGML_CUDA=OFF` |
| CUDA build | Release, `GGML_CUDA=ON`, `CMAKE_CUDA_ARCHITECTURES=89` |
| Server flags | `-c 16384 -b 2048 -ub 512 -t 8 -tb 16 -fa on` |
| Offload | CPU `-ngl 0`; CUDA `-ngl 99` |

The latest-upstream CUDA build produced `llama-batched-bench` but not
`llama-server`; CUDA performance windows therefore use the project CUDA
build, and the latest-upstream CUDA evidence is functional only.

## 3. Model, workload, and measurement

- Model: Qwen3-1.7B Q4_K_M, GGUF 1,282,439,328 B; KV cache F16/F16.
- Generalization model: Qwen3-0.6B Q4_K_M, 484,219,808 B.
- Project main matrix: prompt 512 or 4096 tokens × concurrency 1/2/4 ×
  CPU/CUDA, 12 conditions.
- Generated tokens: 64 for correctness/smoke; 128 for performance.
- Sampling: `temperature=0`, `top_k=1`, `ignore_eos=true`,
  `cache_prompt=false`; each concurrent request has a distinct prompt to
  avoid prefix-cache sharing.
- Metrics: aggregate output throughput (generated tokens / wall time),
  server `predicted_per_token_ms` (TPOT), client TTFT and end-to-end time.
  TTFT includes queueing and is not pure prefill latency.
- Protocol: one server per window; unrecorded warmup; alternating
  original/optimized order; 5 pairs per condition, with 5 extra pairs for
  CPU 512 np4 (10 pairs). No token counts are summed across windows.
- Statistics: median of paired optimized/original ratios, 10,000-sample
  bootstrap 95% CI for the median, Wilcoxon signed-rank p value and
  rank-biserial as descriptive measures only.
- Resource monitoring: CPU/GPU utilization, temperature, available memory,
  background load; diagnostic builds were never used for performance.

## 4. Fixed-revision results (12 conditions)

Ratio = optimized / original; values below 1 for TPOT/E2E mean lower
latency. CI crossing 1 is treated as no detected difference.

| Condition | Throughput ratio [95% CI] (positive/n) | TPOT ratio | E2E ratio | TTFT ratio |
|---|---|---|---|---|
| CPU l512 np1 | 0.992 [0.942, 1.013] (2/5) | 1.003 | 1.008 | 1.041 |
| CPU l512 np2 | **1.057 [1.004, 1.098] (5/5)** | **0.916** | **0.946** | 1.008 |
| CPU l512 np4 | **1.042 [1.012, 1.074] (10/10)** | **0.928** | **0.960** | 1.006 |
| CPU l4096 np1 | 0.993 [0.979, 1.019] (2/5) | 0.998 | 1.007 | 1.002 |
| CPU l4096 np2 | 1.052 [0.996, 1.121] (4/5) | **0.921** | 0.951 | 0.973 |
| CPU l4096 np4 | 0.996 [0.931, 1.093] (1/5) | 1.025 | 1.005 | 0.984 |
| CUDA l512 np1 | 1.062 [0.986, 1.106] (3/5) | 0.941 | 0.941 | 0.939 |
| CUDA l512 np2 | 1.003 [0.983, 1.050] (3/5) | 1.002 | 0.997 | 1.005 |
| CUDA l512 np4 | 1.007 [0.966, 1.069] (3/5) | 0.992 | 0.993 | 0.993 |
| CUDA l4096 np1 | 1.002 [0.987, 1.041] (3/5) | 1.005 | 0.998 | 0.983 |
| CUDA l4096 np2 | 1.001 [0.925, 1.003] (3/5) | 1.010 | 1.000 | 0.996 |
| CUDA l4096 np4 | 0.999 [0.992, 1.004] (2/5) | 1.001 | 1.000 | 0.999 |

Key readings:

- CPU 512 np4: +4.2% throughput, TPOT −7.2%, E2E −4.0%; 10/10 positive
  throughput/TPOT/E2E pairs; Wilcoxon two-sided p = 0.002.
- CPU 512 np2: +5.7% throughput; 5/5 positive.
- CPU 4096 np2: +5.2% throughput but CI crosses 1; TPOT −7.9% (5/5),
  consistent with a decode-layer gain diluted by prompt time.
- Single request: 0.992/0.993 on CPU, CI crossing 1.
- CUDA: all 12 CIs cross 1; the largest point estimate (+6.2% at l512 np1)
  had only 3/5 positive pairs and is treated as noise.

The earlier exploratory P4 E7 measured +27.9% on CPU np4 l512 in a less
controlled single-batch protocol. That value is **not** used as evidence
here and must not be combined with the formal +4.2%.

## 5. Latest-upstream results (P6-D)

Separate worktrees and builds; one server per window; alternating order;
prompt 512, generated 128, KV F16, `-t 8 -tb 16 -b 2048 -ub 512`.

| Condition | Version pair | Pairs | Original median (tok/s) | Patched median (tok/s) | Ratio median | 95% CI | Direction |
|---|---|---|---|---|---|---|---|
| PM1 CPU 1.7B np4 | latest upstream | 3 | 27.602 | 27.578 | 1.0120 | [0.9763, 1.0435] | 2 positive, 1 negative |
| PM2 CPU 1.7B np1 | latest upstream | 1 | 16.641 | 16.181 | 0.9724 | not applicable | 0 positive, 1 negative |
| PM3 CUDA 1.7B np4 | project build | 1 | 345.072 | 348.275 | 1.0093 | not applicable | 1 positive, 0 negative |

PM1 is neutral: the point estimate is +1.2%, but the CI crosses 1 and the
individual pairs were 1.0435, 0.9763, 1.0120. This does not reproduce the
project +4.2%. PM2 is a single pair where both versions should choose the
same pool; it is noise. PM3 has one pair and is direction-only.

## 6. Generalization and negative results

Qwen3-1.7B Q4_K_M CPU np4, 5 pairs unless noted:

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

The lower-bit weight quantizations show consistent negative results in this
setup. A plausible explanation is that decode becomes more memory-bound and
the extra thread coordination outweighs any benefit, but this is a
hypothesis, not a proven mechanism. The ablation H2 (t16/tb8) was
inconclusive: np1 0.994 [0.958, 1.015], np4 0.972 [0.791, 1.132].

## 7. Resource variation

- Shared machine; background load cannot be fully isolated. One H2 np4
  window was affected by a background process, widening its CI.
- CUDA clock ramp: per-process CV up to 26–27% for short PP512 windows in
  P3, and up to 59.4% in the worst condition; CUDA rankings are
  direction-only.
- CPU windows generally had lower variance, but no window was assumed
  stable without checking repeatability.
- There is no Nsight-level profiler. No kernel-level attribution is made.
- All experiments are from a single machine and a single campaign; no
  cross-day repetition.

## 8. What the numbers do not show

- No universal speedup: CPU single-request and most CUDA conditions are
  neutral; low-bit quantization can regress.
- No claim that the latest upstream reproduces +4.2%; its measured result is
  neutral.
- No claim about shared-token performance; that case is covered by unit
  tests and routing evidence, not a model benchmark.
- No claim about other models, GPUs, operating systems, or server loads.
