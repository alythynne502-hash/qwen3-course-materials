// P6-A: reachability probe for the abstract shared-sequence counterexample.
//
// Batch 1: two sequences share the same 4-token prefix (each token has
//          n_seq_id = 2, seq_id = {0, 1}).
// Batch 2: token 4 is shared by seq 0 and seq 1, token 5 belongs to seq 0
//          only.  This yields n_tokens = 2, n_seqs_unq = 2 while sequence 0
//          carries two tokens, i.e. the predicate n_tokens > n_seqs_unq is
//          false even though the ubatch contains prompt-processing work.
//
// Requires the diagnostic build (LLAMA_POOL_DIAG=1).  Used only to observe
// routing, never for performance measurement.
#include "llama.h"

#include <cstdio>
#include <cstring>
#include <vector>

static bool submit(llama_context * ctx, const std::vector<llama_token> & ids,
                   int & next, const std::vector<std::vector<llama_seq_id>> & layout,
                   const char * label) {
    const int n_tokens = (int) layout.size();
    llama_batch b = llama_batch_init(n_tokens, 0, 4);
    for (int i = 0; i < n_tokens; ++i) {
        b.token[i] = ids[next++];
        b.pos[i] = next - 1; // prefix positions are 0..3, then 4, 5
        b.n_seq_id[i] = (int32_t) layout[i].size();
        for (size_t s = 0; s < layout[i].size(); ++s) {
            b.seq_id[i][s] = layout[i][s];
        }
        b.logits[i] = 0;
    }
    b.logits[n_tokens - 1] = 1;
    b.n_tokens = n_tokens;

    const int rc = llama_decode(ctx, b);
    std::fprintf(stderr, "PROBE_CALL %s n_tokens=%d rc=%d\n", label, n_tokens, rc);
    llama_batch_free(b);
    return rc == 0;
}

int main(int argc, char ** argv) {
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
    cp.kv_unified = true;
    llama_context * ctx = llama_init_from_model(model, cp);
    if (!ctx) {
        std::fprintf(stderr, "PROBE_ERROR context init failed\n");
        return 1;
    }

    const llama_vocab * vocab = llama_model_get_vocab(model);
    static const char * text =
        "The quick brown fox jumps over the lazy dog. "
        "Thread pool selection must follow the structure of each micro-batch: "
        "prompt processing is throughput bound, token generation is latency bound, "
        "and multi-sequence decode carries one token per sequence. "
        "A reproducible experiment records every configuration parameter.";
    std::vector<llama_token> ids(128);
    int n = llama_tokenize(vocab, text, (int) std::strlen(text), ids.data(),
                           (int) ids.size(), true, true);
    if (n < 16) {
        std::fprintf(stderr, "PROBE_ERROR tokenize failed\n");
        return 1;
    }
    ids.resize(n);

    int next = 0;
    bool ok = true;
    ok &= submit(ctx, ids, next,
                 {{0, 1}, {0, 1}, {0, 1}, {0, 1}}, "shared_prefix");
    ok &= submit(ctx, ids, next,
                 {{0, 1}, {0}}, "shared_token_plus_one");

    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
    return ok ? 0 : 1;
}
