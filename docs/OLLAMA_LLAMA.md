# Llama on the lab PC (Ollama): where it is and how to use it

Last checked: 2026-12-14, on the lab PC (`Precision-5860-Tower`, user `sf`).

The robot's language model (Llama) runs on the lab PC itself, through a program called **Ollama**. It runs
outside the Genie Sim Docker container; the simulation reaches it over the local network address
`http://127.0.0.1:11434`.

## Where everything is

| What | Where |
|---|---|
| Ollama program | `/usr/local/bin/ollama` (version 0.40.22) |
| Ollama background service | `ollama` (systemd). It starts by itself when the PC boots. |
| Downloaded models (the 42 GB file) | `/usr/share/ollama/.ollama/models` (owned by the `ollama` user; normal users can't open it) |
| Address the simulation uses | `http://127.0.0.1:11434` |
| Project setting that picks the model | `~/Agibot-G2/g2-shirt-color/configs/llm.yaml` |
| Project code that talks to Llama | `~/Agibot-G2/g2-shirt-color/g2_shirt_color/llm.py` and `~/Agibot-G2/g2-shirt-color/llm_bridge.py` |
| Answers of each demo run | `~/geniesim_workspace/genie_sim/g2sc/outputs/full_demo_<date_time>/llm.log` and `conversations.jsonl` |

## The installed model

- **`llama3.3:70b`**: 70.6 billion parameters, 42 GB on disk, 4-bit compressed (Q4_K_M).
  It's the only model installed.
- It's the largest Llama that fits in the GPU's memory (48 GB) next to Isaac Sim. Larger ones (Llama 4, 405b) are too
  big for this PC.
- While it's loaded it uses about 42 GB of the GPU's 48 GB.

## Everyday commands (in a normal terminal on the lab PC)

```bash
ollama list                    # models on disk
```
```bash
ollama ps                      # model currently loaded; "100% GPU" is what you want
```
```bash
ollama stop llama3.3:70b       # unload it from GPU memory (nothing is deleted)
```
```bash
systemctl status ollama        # is the service running?
```
```bash
sudo systemctl restart ollama  # restart the service if it hangs
```
```bash
journalctl -u ollama -n 50     # recent Ollama log lines
```

**Unloading is not deleting.** After `ollama stop`, the model stays on disk. The next demo start loads it back into
the GPU by itself, which takes about 1–1.5 minutes. **Nothing has to be downloaded again.**

## Using it with the simulation

- Full demo with Llama (the default):
  ```bash
  cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh
  ```
  At the start it "warms up" Llama (loads it into the GPU) and waits for up to 4 minutes.
- Without Llama:
  ```bash
  cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --no-llm
  ```
- **Ask the robot something:** use the dashboard at http://127.0.0.1:8080 in a browser, or, inside the container
  (`cd ~/geniesim_workspace/genie_sim && geniesim docker5.1 into`):
  ```bash
  ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hello, my name is Anna'}"
  ```
  Answers appear on `ros2 topic echo /llm/response` (in another container terminal), in the dashboard, and in
  `llm.log`. ROS commands only work **inside the container**, not in a normal PC terminal.
- **Packman dialogue** (`g2_shirt_color/intents.py`, `llm.py`): the robot is called Packman.
  - Introductions ("Hi, I'm X", "You can call me X", …) get a fixed greeting, rotating between
    "Hello, X, nice to meet you! My name is Packman! You have nice _color_ _garment_!" / "… I like your _color_ _garment_!"
    / "… Your _color_ _garment_ suits you well!"; a suit gets "… Your suit looks classy!". Instant, no Llama.
  - "How was your day?" and variations: two fixed answers with the visitor's name. Instant.
  - Questions about the visitor's own clothes go to Llama **with** the camera data; everything else goes to Llama
    **without** camera data (short, one or two sentences). Phrasings the rules don't know are routed by Llama itself.
  - The visitor's name is remembered until the next introduction. Greeting presets off: `greeting_template: false`.
  - Real-model check: `python3 scripts/llm_dialogue_check.py` (or `demo_full.sh --dialogue-check`).

## Settings (`g2-shirt-color/configs/llm.yaml`)

| Setting | Value | Meaning |
|---|---|---|
| `ollama.model` | `llama3.3:70b` | which model to use |
| `ollama.host` | `http://127.0.0.1:11434` | where Ollama listens |
| `keep_alive` | `30m` | model stays in GPU memory 30 min after the last question |
| `num_ctx` | `3072` | memory for the conversation. **Don't raise to 4096**: part of the model then moves to the CPU and gets slower. |
| `num_predict` | `160` | maximum answer length (tokens) |
| `temperature` | `0.2` | low = more factual, less creative answers |
| `timeout_s` | `120` | how long to wait for one answer |
| `greeting_template` | `true` | the fixed greeting rule above |

## Speed (measured with Isaac Sim and YOLO running)

| What | Time |
|---|---|
| First load into the GPU | ~76 s |
| Normal answer (about 2–3 sentences) | 4.5–5 s |
| Greeting rule | instant |

Llama produces about 10 tokens (word pieces) per second. That's the hardware limit for a model this big while Isaac
Sim shares the GPU; it's not a fault. Faster options if needed:
- a smaller model, `llama3.1:8b` (under 1 s per answer, less smart):
  ```bash
  ollama pull llama3.1:8b
  ```
  Then set `model: llama3.1:8b` in `llm.yaml`.
- shorter answers (lower `num_predict`).

## If something is wrong

| Problem | What to check |
|---|---|
| Demo says Llama isn't reachable | `systemctl status ollama`; if it isn't running: `sudo systemctl restart ollama` |
| Answers take minutes | `ollama ps`: if it doesn't show `100% GPU`, the GPU is full. Close other Isaac Sim windows, then `ollama stop llama3.3:70b` and start the demo again. |
| Isaac Sim crashes with a "CUDA error" | GPU memory is full. Llama takes 42 GB; don't run two Isaac Sims at once while it's loaded. |
| Demo warns "only ~5000 MiB GPU memory free" | Normal while Llama is loaded. |
| Model missing from `ollama list` | `ollama pull llama3.3:70b` (42 GB download) |

To reinstall Ollama itself (needs sudo and internet):
```bash
curl -fsSL https://ollama.com/install.sh | sh
```
