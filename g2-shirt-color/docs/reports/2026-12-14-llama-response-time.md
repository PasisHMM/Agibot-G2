# Llama response time on the lab PC — 2026-12-14

Follows [2026-12-14-lab-pc-progress-ollama.md](2026-12-14-lab-pc-progress-ollama.md).
Question: why does an answer that is not the greeting template take ~4.6 s, and does Ollama use the GPU?

## Setup at the time of measuring

- Lab PC: NVIDIA RTX 6000 Ada (48 GB, ~960 GB/s memory bandwidth).
- Ollama with `llama3.3:70b`, `num_ctx: 3072` (`configs/llm.yaml`).
- The full demo was running: Isaac Sim + YOLO + Llama bridge.

## Does Ollama use the GPU? Yes, 100%

| Check | Result |
|---|---|
| `ollama ps` | `llama3.3:70b  43 GB  100% GPU  3072` |
| `nvidia-smi` per process | `llama-server` 41.7 GB, Isaac Sim 3.5 GB, YOLO 0.5 GB |
| GPU load during the demo | ~62 %, 47.4 of 49.1 GB memory |

With the old `num_ctx: 4096`, 3–4 % of the model was on the CPU; `3072` fits it completely (commit `6bcb5e1`).

## Where the time goes

Example from `conversations.jsonl`: "how was your day" → **4637 ms**, prompt 501 tokens, answer 44 tokens.
The greeting template answers take 0 ms (no LLM call).

A request of the same size sent to Ollama directly (`/api/chat`, 44 answer tokens):

| Step | Time |
|---|---|
| Model load | 0 s (already in GPU memory, `keep_alive: 30m`) |
| Reading the prompt (~670 tokens) | 1.0 s first time; 0.10–0.13 s when the start of the prompt is unchanged (Ollama reuses it) |
| **Writing the answer (44 tokens)** | **4.2–4.3 s, ~10.3 tokens/s** |
| Total | 4.4–5.3 s |

**More than 90 % of the time is writing the answer**, one token (about ¾ of a word) at a time.

## Why only ~10 tokens/s

For every generated token the GPU reads all ~42 GB of model weights from its memory:
- Upper limit with ~960 GB/s: about 20 tokens/s; real setups with this GPU typically reach ~15 when it runs alone.
- Isaac Sim shares the same GPU and renders as fast as it can (~100–130 fps). That brings Llama down to ~10 tokens/s.

This is normal for a 70B model on one GPU, not a configuration problem. Not measured: Llama speed with Isaac Sim
stopped. That would show the sim's exact share.

## Options to make answers faster (not applied yet)

| Option | Expected effect | Cost |
|---|---|---|
| Shorter answers: one short sentence instead of up to three (system prompt / `num_predict` in `configs/llm.yaml`) | ~1.5–2 s per answer | less detail per answer |
| Smaller model: `ollama pull llama3.1:8b` (4.9 GB), run with `--model llama3.1:8b` | under 1 s per answer | noticeably simpler answers |
| `demo_full.sh --max-fps 60` (limits the Isaac Sim render loop) | modest; not measured | camera topic at about half the sim rate, so YOLO gets fewer frames |

## How to check it yourself

```bash
ollama ps                                                  # PROCESSOR column: 100% GPU
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
# per answer: latency_ms, prompt_eval_count, eval_count
python3 -c "import json;[print(d['latency_ms'],d.get('meta')) for d in map(json.loads,open('outputs/full_demo_<time>/conversations.jsonl'))]"
```

The `conversations.jsonl` file is in `~/geniesim_workspace/genie_sim/g2sc/outputs/full_demo_<time>/` on the host.
