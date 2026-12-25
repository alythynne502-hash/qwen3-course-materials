"""P5 server runner and paired measurement window engine.

Reuses the P4 ResourceSampler, tokenizer helpers and prompt construction.
Adds streaming requests (client-side TTFT), per-window server residency and a
generic paired-window runner shared by P5-B/C/D/F.
"""
from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "common"))
from env_paths import get_llama_dir, get_models_dir, get_workspace_root  # noqa: E402

PROJECT = get_workspace_root()
LLAMA = get_llama_dir()
MODELS = get_models_dir()

sys.path.insert(0, str(ROOT / "scripts" / "p4"))
from p4_common import ResourceSampler, make_prompt, tokenize  # noqa: E402

P5 = ROOT / "results" / "p5"
TMP = P5 / "tmp"


def load_config(name="experiment_config.json"):
    return json.loads((ROOT / "configs" / "p5" / name).read_text(encoding="utf-8"))


def resolve(path_str):
    p = Path(path_str)
    if p.is_relative_to("llama.cpp"):
        return LLAMA / p.relative_to("llama.cpp")
    if p.is_relative_to("models"):
        return MODELS / p.relative_to("models")
    return PROJECT / p


def build_exe(build_dir, name="llama-server.exe"):
    return Path(build_dir) / "bin" / "Release" / name


class ServerRunner:
    def __init__(self, build_dir, model, port, args, ctx, log_dir,
                 tag="srv", env_extra=None):
        self.exe = build_exe(build_dir)
        self.model = Path(model)
        self.port = port
        self.args = list(args)
        self.ctx = ctx
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.tag = tag
        self.proc = None
        self.startup_s = None
        self.health = None
        self.props = None
        self.log_path = self.log_dir / f"{tag}_{int(time.time() * 1000)}.log"
        self.env = None
        if env_extra:
            self.env = dict(os.environ)
            self.env.update({k: str(v) for k, v in env_extra.items()})

    def base_args(self):
        return [
            str(self.exe), "-m", str(self.model),
            "--host", "127.0.0.1", "--port", str(self.port),
            "-c", str(self.ctx), "--no-warmup", "--metrics",
            *self.args,
        ]

    def start(self, timeout=420):
        if not self.exe.exists():
            raise RuntimeError(f"missing {self.exe}")
        t0 = time.time()
        self._log = open(self.log_path, "wb")
        self.proc = subprocess.Popen(
            self.base_args(), cwd=str(self.exe.parent),
            stdout=self._log, stderr=subprocess.STDOUT, env=self.env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        deadline = t0 + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"server exited rc={self.proc.returncode}; see {self.log_path}")
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    body = r.read().decode("utf-8", "replace")
                if r.status == 200:
                    self.health = json.loads(body or "{}")
                    self.startup_s = time.time() - t0
                    try:
                        self.props = get_props(self.port)
                    except Exception:
                        self.props = None
                    return self
            except Exception:
                pass
            time.sleep(0.25)
        self.stop()
        raise RuntimeError(f"server startup timeout; see {self.log_path}")

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=30)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            try:
                self.proc.wait(timeout=5)
            except Exception:
                pass
        try:
            if getattr(self, "_log", None):
                self._log.close()
        except Exception:
            pass
        self.proc = None


def get_props(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request("GET", "/props")
        resp = conn.getresponse()
        return json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


def stream_completion(port, tokens, n_predict, seed=42, timeout=1800,
                      sampling=None, start_delay=0.0, extra_payload=None):
    """POST /completion with stream=true; returns client timings + server timings."""
    if start_delay:
        time.sleep(start_delay)
    samp = {"temperature": 0.0, "top_k": 1, "top_p": 1.0,
            "min_p": 0.0, "typical_p": 1.0}
    samp.update(sampling or {})
    payload = {
        "prompt": tokens,
        "n_predict": int(n_predict),
        "seed": int(seed),
        "ignore_eos": True,
        "cache_prompt": False,
        "stream": True,
        **samp,
    }
    if extra_payload:
        payload.update(extra_payload)
    body = json.dumps(payload).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    t_send = time.perf_counter()
    rec = {
        "http_status": None, "client_send_time": t_send,
        "first_token_time": None, "completion_time": None,
        "content": "", "content_sha1": None, "chunk_count": 0,
        "timings": {}, "error": None,
    }
    try:
        conn.request("POST", "/completion", body=body,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        rec["http_status"] = resp.status
        if resp.status != 200:
            raw = resp.read().decode("utf-8", "replace")
            rec["error"] = f"http {resp.status}: {raw[:500]}"
            rec["completion_time"] = time.perf_counter()
            return rec
        content_parts = []
        last_content = None
        while True:
            line = resp.readline()
            if not line:
                break
            text = line.decode("utf-8", "replace").strip()
            if not text or text.startswith(":"):
                continue
            if not text.startswith("data:"):
                continue
            data = text[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            piece = obj.get("content") or ""
            if piece:
                if rec["first_token_time"] is None:
                    rec["first_token_time"] = time.perf_counter()
                content_parts.append(piece)
                last_content = time.perf_counter()
            tl = obj.get("timings")
            if tl:
                rec["timings"] = tl
            if obj.get("stop"):
                rec["completion_time"] = time.perf_counter()
                break
        if rec["completion_time"] is None:
            rec["completion_time"] = last_content or time.perf_counter()
        rec["content"] = "".join(content_parts)
        rec["chunk_count"] = len(content_parts)
    except Exception as e:
        rec["error"] = repr(e)
        rec["completion_time"] = time.perf_counter()
    finally:
        conn.close()
    if rec["first_token_time"] is None:
        rec["first_token_time"] = rec["completion_time"]
    return rec


def finalize_request(rec, port, prompt_len, requested_gen):
    import hashlib
    rec = dict(rec)
    tl = rec.get("timings") or {}
    predicted = tl.get("predicted_n")
    prompt_n = tl.get("prompt_n")
    e2e_ms = (rec["completion_time"] - rec["client_send_time"]) * 1000.0
    ttft_ms = (rec["first_token_time"] - rec["client_send_time"]) * 1000.0
    n = predicted if predicted is not None else rec.get("chunk_count") or 0
    pred_ms = tl.get("predicted_ms")
    if pred_ms is not None and n > 1:
        tpot_ms = pred_ms / (n - 1)
    elif n > 1:
        tpot_ms = (rec["completion_time"] - rec["first_token_time"]) * 1000.0 / (n - 1)
    else:
        tpot_ms = None
    ok = (rec.get("http_status") == 200 and bool(predicted)
          and prompt_n == prompt_len)
    rec.update({
        "prompt_tokens": prompt_n,
        "generated_tokens": n,
        "requested_tokens": requested_gen,
        "server_prompt_ms": tl.get("prompt_ms"),
        "server_predicted_ms": pred_ms,
        "ttft_ms": ttft_ms,
        "tpot_ms": tpot_ms,
        "e2e_ms": e2e_ms,
        "ok": ok,
        "count_mismatch": (predicted is not None and predicted != requested_gen),
        "content_sha1": hashlib.sha1(rec["content"].encode("utf-8")).hexdigest(),
        "content_chars": len(rec["content"]),
    })
    rec.pop("client_send_time", None)
    rec.pop("first_token_time", None)
    rec.pop("completion_time", None)
    rec.pop("timings", None)
    return rec


def run_group(port, token_lists, n_predict, timeout=1800, seed=42,
              start_delays=None):
    """Send one request group concurrently (barrier-synchronized starts)."""
    n = len(token_lists)
    results = [None] * n
    barrier = threading.Barrier(n)

    def worker(i, toks):
        barrier.wait()
        delay = (start_delays[i] if start_delays else 0.0)
        try:
            results[i] = stream_completion(
                port, toks, n_predict, seed=seed, timeout=timeout,
                start_delay=delay)
        except Exception as e:
            results[i] = {"http_status": None, "error": repr(e),
                          "content": "", "timings": {}, "chunk_count": 0,
                          "client_send_time": time.perf_counter(),
                          "first_token_time": time.perf_counter(),
                          "completion_time": time.perf_counter()}

    threads = [threading.Thread(target=worker, args=(i, t))
               for i, t in enumerate(token_lists)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall_s = time.perf_counter() - t0
    return results, wall_s


def window_metrics(reqs, wall_s):
    oks = [r for r in reqs if r.get("ok")]
    total_tokens = sum(r.get("generated_tokens") or 0 for r in oks)
    mean = lambda xs: (sum(xs) / len(xs)) if xs else None

    def decode_tps(r):
        n = r.get("generated_tokens") or 0
        ms = r.get("server_predicted_ms")
        if n > 1 and ms:
            return (n - 1) / (ms / 1000.0)
        tpot = r.get("tpot_ms")
        return 1000.0 / tpot if tpot else None

    return {
        "total_generated_tokens": total_tokens,
        "window_wall_time_s": wall_s,
        "aggregate_output_throughput": total_tokens / wall_s if wall_s else None,
        "request_throughput": len(oks) / wall_s if wall_s else None,
        "sum_request_decode_tps": sum(
            x for x in (decode_tps(r) for r in oks) if x is not None) if oks else None,
        "mean_ttft_ms": mean([r["ttft_ms"] for r in oks]),
        "mean_tpot_ms": mean([r["tpot_ms"] for r in oks if r.get("tpot_ms") is not None]),
        "mean_e2e_ms": mean([r["e2e_ms"] for r in oks]),
        "valid_requests": len(oks),
        "total_requests": len(reqs),
    }


def default_extra_args(cond, experiment_cfg):
    gen = experiment_cfg["generic"]
    args = [
        "-np", str(cond["np"]),
        "-t", str(cond["threads"]),
        "-tb", str(cond["threads_batch"]),
        "-b", str(cond.get("n_batch", gen["n_batch"])),
        "-ub", str(cond.get("n_ubatch", gen["n_ubatch"])),
        "-ngl", str(cond.get("ngl", 0)),
        "-fa", str(cond.get("flash_attn", gen["flash_attn"])),
    ]
    if cond.get("kv_type_k"):
        args += ["-ctk", str(cond["kv_type_k"]), "-ctv", str(cond["kv_type_v"])]
    if cond.get("extra_args"):
        args += list(cond["extra_args"])
    return args


def token_cache_path(model_key):
    return P5 / "tmp" / f"tokens_{model_key}.json"


def get_base_ids(server, model_key, base_text):
    cache = token_cache_path(model_key)
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    ids = tokenize(server.port, base_text)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(ids), encoding="utf-8")
    return ids


def execute_window(cond, side, pair_id, cfg, raw_dir, log_dir, port,
                   base_ids, base_text, diag_env=None):
    """Start a fresh server, warm up with the same group, then measure once."""
    raw_dir = Path(raw_dir)
    log_dir = Path(log_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    build_dir = resolve(cfg["binaries"][side][cond["backend"]])
    args = default_extra_args(cond, cfg)
    tag = f"{cond['scenario_id']}_{side}_p{pair_id}"
    srv = ServerRunner(build_dir, resolve(cfg["models"][cond["model"]]),
                       port, args, cond["ctx"], log_dir, tag=tag,
                       env_extra=diag_env)
    record = {
        "scenario_id": cond["scenario_id"], "condition": cond,
        "side": side, "pair_id": pair_id,
        "server_args": None, "server_startup_s": None, "props": None,
        "warmup": None, "requests": [], "wall_s": None,
        "resource": None, "error": None,
    }
    try:
        srv.start(timeout=cfg["generic"]["server_start_timeout_s"])
        record["server_args"] = srv.base_args()
        record["server_startup_s"] = srv.startup_s
        record["props"] = srv.props
        if not base_ids:
            base_ids = get_base_ids(srv, cond["model"], base_text)
        # warmup uses a different rotation so the measured prompt cannot hit
        # the slot prefix cache left by warmup (LCP from token 0 is zero)
        warm_toks = [make_prompt(base_ids, cond["length"],
                                 seed=cond.get("prompt_seed", 0) + 50000 +
                                 101 * q + 1000 * pair_id)
                     for q in range(cond["np"])]
        toks = [make_prompt(base_ids, cond["length"],
                            seed=cond.get("prompt_seed", 0) + 101 * q +
                            1000 * pair_id)
                for q in range(cond["np"])]
        w = cfg["generic"]["warmup_predict"]
        wres, wwall = run_group(srv.port, warm_toks, w, timeout=cfg["generic"]["timeout_s"])
        record["warmup"] = {
            "wall_s": wwall,
            "oks": sum(1 for r in wres if r.get("http_status") == 200),
            "requests": len(wres),
        }
        sampler = ResourceSampler(srv.proc.pid, workdir=TMP).start()
        try:
            tres, wall = run_group(srv.port, toks, cond["gen"],
                                   timeout=cfg["generic"]["timeout_s"])
        finally:
            res = sampler.stop()
        reqs = [finalize_request(r, srv.port, cond["length"], cond["gen"])
                for r in tres]
        for i, r in enumerate(reqs):
            r.update({
                "request_id": f"{cond['scenario_id']}_{side}_p{pair_id}_q{i}",
                "scenario_id": cond["scenario_id"],
                "pair_id": pair_id, "implementation": side,
                "backend": cond["backend"], "model": cond["model"],
                "quantization": cond.get("quantization"),
                "kv_type_k": cond.get("kv_type_k"),
                "kv_type_v": cond.get("kv_type_v"),
                "n_threads": cond["threads"],
                "n_threads_batch": cond["threads_batch"],
                "n_batch": cond.get("n_batch", cfg["generic"]["n_batch"]),
                "n_ubatch": cond.get("n_ubatch", cfg["generic"]["n_ubatch"]),
                "parallel": cond["np"], "queue": i,
            })
        record.update({
            "requests": reqs, "wall_s": wall, "resource": res,
            **window_metrics(reqs, wall),
        })
    except Exception as e:
        record["error"] = repr(e)
    finally:
        srv.stop()
        record["server_log"] = str(srv.log_path)
    out = raw_dir / f"{cond['scenario_id']}_{side}_p{pair_id}.json"
    out.write_text(json.dumps(record, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    return record


def run_condition(cond, cfg, raw_dir, log_dir, pairs, port_alloc,
                  base_text, on_window=None, sides=("orig", "opt"),
                  diag_env=None, pair_start=0, skip_window=None):
    """Run paired windows with alternating order ORIG->OPT / OPT->ORIG."""
    windows = []
    base_ids = None
    for pair_id in range(pair_start, pair_start + pairs):
        order = ("orig", "opt") if pair_id % 2 == 0 else ("opt", "orig")
        for side in [s for s in order if s in sides]:
            if skip_window and skip_window(cond, side, pair_id):
                continue
            port = port_alloc()
            rec = execute_window(
                cond, side, pair_id, cfg, raw_dir, log_dir, port,
                base_ids, base_text, diag_env=diag_env)
            if rec.get("props") is None:
                # tokenization cache only needs one successful server
                pass
            if base_ids is None and rec.get("error") is None:
                cache = token_cache_path(cond["model"])
                if cache.exists():
                    base_ids = json.loads(cache.read_text(encoding="utf-8"))
            windows.append(rec)
            if on_window:
                on_window(rec)
            reqs = rec.get("requests") or []
            oks = sum(1 for r in reqs if r.get("ok"))
            agg = rec.get("aggregate_output_throughput")
            print(f"    p{pair_id} {side} ok={oks}/{len(reqs)} "
                  f"wall={rec.get('wall_s')} agg={agg} err={rec.get('error')}",
                  flush=True)
    return windows


def nvidia_snapshot():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    try:
        out = subprocess.run(
            [exe, "--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw,clocks.sm",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5).stdout.strip()
        if not out:
            return {}
        p = [x.strip() for x in out.splitlines()[0].split(",")]
        def num(v):
            try:
                return float(v)
            except ValueError:
                return None
        return {"gpu_util_percent": num(p[0]), "gpu_mem_used_mib": num(p[1]),
                "gpu_temp_c": num(p[2]), "gpu_power_w": num(p[3]),
                "gpu_clock_sm_mhz": num(p[4])}
    except Exception:
        return {}
