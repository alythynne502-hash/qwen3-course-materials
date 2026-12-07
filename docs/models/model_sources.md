# P1 model sources

## Deployed artifacts

| Role | Repository | Revision | File | Local size (bytes) | Status |
|---|---|---|---|---|---|
| Primary | `lmstudio-community/Qwen3-1.7B-GGUF` (ModelScope) | `6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4` | `Qwen3-1.7B-Q4_K_M.gguf` | 1,282,439,328 | downloaded, GGUF magic verified |
| Supplementary | `lmstudio-community/Qwen3-0.6B-GGUF` (ModelScope) | `c9563381d1f8c417cbed52088e96fe687e75f20f` | `Qwen3-0.6B-Q4_K_M.gguf` | 484,219,808 | downloaded, GGUF magic verified |

The official `Qwen/Qwen3-1.7B-GGUF` repository does not publish a Q4_K_M file, so a clearly identified third-party conversion is used. HuggingFace was unreachable from this machine (DNS resolution failure and request timeouts, including the hf-mirror), therefore ModelScope was used with a pinned revision per repository.

Licenses: Qwen3-0.6B GGUF repository declares apache-2.0. The Qwen3-1.7B GGUF repository metadata omits a separate license; the base model `Qwen/Qwen3-1.7B` is apache-2.0 and is recorded as such with this caveat.

Provenance (API URLs, remote SHA256, byte sizes, GGUF magic checks) is machine-recorded in `results/p1/environment/model_sources.json`. Model weights are gitignored and never committed.

Official references:

- https://modelscope.cn/models/lmstudio-community/Qwen3-1.7B-GGUF
- https://modelscope.cn/models/lmstudio-community/Qwen3-0.6B-GGUF
- https://huggingface.co/Qwen/Qwen3-1.7B
- https://huggingface.co/Qwen/Qwen3-0.6B
- https://github.com/QwenLM/Qwen3/blob/main/docs/source/run_locally/llama.cpp.md
