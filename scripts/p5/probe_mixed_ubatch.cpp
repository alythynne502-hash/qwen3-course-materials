// P5-A A6 probe: construct mixed prefill/decode ubatches directly through the
// public llama API. With two active sequences b12855 selects split_equal(),
// which equalizes per-sequence token counts per ubatch; llama-server therefore
// decomposes a "1 decode token + long prompt" llama_batch into a 1-token-per-
// sequence ubatch plus a remainder, so the strict mixed multi-token shape has
// to be built explicitly.
//
// Phases (n_threads 8, n_threads_batch 16, n_ubatch 512):
//  1. prime sequence 0 (8 tokens)
//  2. mixed multi-token ubatch: seq0 continues 2 tokens, seq1 prefills 2 tokens
//  3. mixed 1+prefill batch:   seq0 decodes 1 token, seq1 prefills 8 tokens
//  4. control pure decode:     seq0 decodes 1 token
//
// Usage: probe_mixed_ubatch.exe <model.gguf>
// Requires LLAMA_POOL_DIAG=1 in the environment (diagnostic build only).
#include "llama.h"

#include <cstdio>
#include <cstring>
#include <vector>

struct probe_ctx {
    llama_context * ctx;
    const std::vector<llama_token> & ids;
    int next;      // next unused token id
    int pos[4];    // next position per sequence
};

static bool submit(probe_ctx & p, const char * label,
                   const std::vector<std::pair<int, int>> & layout) {
    // layout: (seq_id, n_tokens) in batch order
    int total = 0;
    for (auto & l : layout) total += l.second;
    llama_batch b = llama_batch_init(total, 0, 4);
    int k = 0;
    for (auto & l : layout) {
        for (int i = 0; i < l.second; ++i) {
            if (p.next >= (int) p.ids.size()) {
                std::fprintf(stderr, "PROBE_ERROR token pool exhausted\n");
                llama_batch_free(b);
                return false;
            }
            b.token[k] = p.ids[p.next++];
            b.pos[k] = p.pos[l.first]++;
            b.n_seq_id[k] = 1;
            b.seq_id[k][0] = l.first;
            b.logits[k] = 0;
            ++k;
        }
    }
    b.logits[total - 1] = 1;
    b.n_tokens = total;
    int rc = llama_decode(p.ctx, b);
    std::fprintf(stderr, "PROBE_CALL %s n_tokens=%d rc=%d\n", label, total, rc);
    llama_batch_free(b);
    return rc == 0;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        std::fprintf(stderr, "usage: %s <model.gguf>\n", argv[0]);
        return 2;
    }
    llama_backend_init();

    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    llama_model * model = llama_model_load_from_file(argv[1], mp);
    if (!model) {
        std::fprintf(stderr, "PROBE_ERROR model load failed\n");
        return 1;
    }

    llama_context_params cp = llama_context_default_params();
    cp.n_ctx = 2048;
    cp.n_batch = 2048;
    cp.n_ubatch = 512;
    cp.n_seq_max = 4;
    cp.n_threads = 8;
    cp.n_threads_batch = 16;
    llama_context * ctx = llama_init_from_model(model, cp);
    if (!ctx) {
        std::fprintf(stderr, "PROBE_ERROR context init failed\n");
        return 1;
    }

    const llama_vocab * vocab = llama_model_get_vocab(model);
    static const char * text =
        "The quick brown fox jumps over the lazy dog. "
        "Performance analysis requires controlled repeatable measurements. "
        "Quantized inference keeps most weights in low precision storage while "
        "retaining acceptable accuracy on ordinary language modelling tasks. "
        "Thread pool selection must follow the structure of each micro-batch: "
        "prompt processing is throughput bound, token generation is latency bound, "
        "and multi-sequence decode carries only one token per sequence. "
        "A reproducible experiment records every configuration parameter and the "
        "background load present on the machine during each measurement window.";
    std::vector<llama_token> ids(256);
    int n = llama_tokenize(vocab, text, (int) std::strlen(text), ids.data(),
                           (int) ids.size(), true, true);
    if (n <= 0) {
        std::fprintf(stderr, "PROBE_ERROR tokenize failed\n");
        return 1;
    }
    ids.resize(n);
    if (ids.size() < 64) {
        std::fprintf(stderr, "PROBE_ERROR too few tokens\n");
        return 1;
    }

    probe_ctx p{ctx, ids, 0, {0, 0, 0, 0}};
    bool ok = true;
    // 1. prime seq0 with 8 tokens (8 output tokens)
    ok &= submit(p, "prime", {{0, 8}});
    // 2. mixed multi-token: seq0 2-token continuation + seq1 2-token prefill
    ok &= submit(p, "mixed_multi", {{0, 2}, {1, 2}});
    // 3. 1-token decode concurrent with 8-token prefill (split_equal case)
    ok &= submit(p, "decode_with_prefill", {{0, 1}, {1, 8}});
    // 4. control: pure single-token decode
    ok &= submit(p, "decode", {{0, 1}});

    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
    return ok ? 0 : 1;
}
