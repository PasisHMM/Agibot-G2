# Packman dialogue: presets, visitor name, intent routing, no camera data in general answers (2026-12-17)

**State:** committed on the local branch **`feature/packman-dialogue`** (from `feature/garment-rules`), **not pushed**. Section 13 adds the launch-script integration.
- The branch builds on `feature/garment-rules`, because the greeting uses its `upper_garment.type` garment words.
- **Tested:** mocked unit tests only.
- **Not tested:** a real Llama. Ollama is not installed on this laptop (`127.0.0.1:11434` refused). The real-model check `scripts/llm_dialogue_check.py` is ready for the lab PC.
- Nothing was run with a camera, YOLO, ROS, Isaac Sim or the robot.

## 1–2. Modified files

| File | Change |
|---|---|
| `g2_shirt_color/intents.py` (**new**) | Intent rules: `intro` / `day` / `visual`, otherwise `None`, which means the Llama router decides. Also: name extraction with false-name protection, speech-to-text normalization, fuzzy small-talk matching, the Llama router instruction and tag validation, the greeting / suit / small-talk presets with the existing visual fallbacks, and round-robin or random preset choice. |
| `g2_shirt_color/llm.py` | New Packman `SYSTEM_PROMPT`: persona, short answers, neutral, current name, no clothing talk unless asked. The old perception rules moved to `VISUAL_RULES` and are sent only for visual questions. New `build_general_messages()` sends no camera data and filters the history. `build_messages()` (visual) also gets the visitor name. `LlmAgent.ask()` has been rewritten as the intent router, with the visitor name state and the history policy. `greeting_name`/`greeting_answer` remain as compatibility wrappers. `build_context()` gets `visitor_name`. `fallback_answer` uses the stored name. New config keys: `preset_selection`, `semantic_router`. |
| `llm_bridge.py` | The log/console tag shows `PRESET` for small-talk presets. `/llm/response` also carries `intent` and `visitor_name`. Greetings keep `meta.rule == "greeting"`, so the wave hook still works. |
| `tests/test_llm.py` | 5 tests updated for the deliberately changed behaviour: Packman greeting presets instead of "Nice to meet you X, …shirt!", "My name is Anna" now counts as an introduction, visual prompt layout, general fallback without clothes. |
| `tests/test_dialogue_packman.py` (**new**) | 109 mocked tests for task scenarios 1–39 and the priority lab scenario. |
| `scripts/llm_dialogue_check.py` (**new**) | **Real Llama** check for the lab PC. It runs the priority scenario, unseen paraphrases and general knowledge, with heuristic PASS/FAIL checks and a JSON log. |

Not touched: camera, YOLO, color/garment recognition, `ros2_node.py`, Isaac Sim, the robot app `g2_app.py` (its template sentence, see limits), speech, motion, `configs/llm.yaml`. The defaults are in code.

## 3. Why Llama described clothing in unrelated conversations (actual code, before)

1. **Every request carried the full camera data.** `build_messages()` always added a system message with the JSON observations: visible people, `shirt_color`, `upper_garment`, distances, `previously_observed` people from memory. This went with every question, including "What is the capital of Germany?".
2. **The system prompt was perception-centred for every question.** It started with "Your visual perception is provided by … YOLO", "Use the supplied structured observations as the source of truth", and had rules for naming garments and colors. With the data right there, the model treated describing it as its job.
3. **The history repeated clothing.** The greeting answer ("…nice red shirt!") and earlier visual answers were sent back in every later prompt.
4. **The failure fallback always listed people and clothing colors.** `fallback_answer()` did this whatever the question was.
5. **The name was not state.** `user_said_name` was parsed per message, and only for "hello + my name is / I am"; nothing remembered it. Old names lived only in the history.

## 4. How visual context is routed now

`LlmAgent.ask()` decides the intent **before** building the prompt:

| Intent | Llama call | Camera data in the prompt |
|---|---|---|
| `intro` (rules or Llama tag) | none: greeting preset | used by the application for the compliment / fallback; never sent to Llama |
| `day` | none: small-talk preset | none |
| `visual` (rules or Llama tag) | 1 call (2 if found by the router) | **yes**: `VISUAL_RULES` + current observations + full history |
| `general` | 1 call (the router call itself) | **no**: no observations, no visual rules; history without visual turns, greetings without compliments |

- YOLO keeps running and `update_perception()` is unchanged. Only its use in prompts is filtered.
- Stale observations were already marked `stale` by `build_context()` and are never described as current. For greetings they now give the plain greeting without clothes.
- The mocked tests check the **messages sent to the mocked Llama**: no `shirt_color`, `upper_garment` or `SENSOR OBSERVATIONS` in general prompts.

## 5. Visitor name

- `LlmAgent.visitor_name` holds the latest explicitly introduced name.
- Every introduction, from the rules or from a validated Llama tag, replaces it, even without camera data.
- On a **new** name the dialogue history is cleared, so the previous visitor's name and clothing can never reach the prompt.
- Other questions never change the name.
- Each Llama prompt gets "The current visitor's name is X." (or "has not told you their name yet; do not guess one"). The system prompt says to use it only now and then and never use an earlier name.
- The day preset uses the stored name; without a name it uses the name-less wording.
- False-name protection:
  - another person's name ("my friend's name is…", "someone named…") is rejected;
  - a stop list catches adjectives and words like "happy", "wearing", "interested";
  - words ending in "-ing" are rejected;
  - "I'm X to/in/at…" predicates are rejected;
  - "this is X" counts only together with a greeting.
- A Llama `[[INTRO: X]]` tag counts only if X is in the visitor's words, the visitor speaks about themselves, and no other person is meant. So "Who is Donald Trump?" can never set the name.

## 6. Intent recognition and input variations

1. **Rules** (no model call, about 0 ms):
   - normalization: case, apostrophes, punctuation, "im / i m / my names / ur / colour / t shirt";
   - regular expressions for introductions (strong and weak cues), small talk and visual questions;
   - **fuzzy matching** (difflib ≥ 0.8) of short day questions against canonical phrases, for speech-to-text errors such as "how wuz your day".
   - Visual questions must refer to the **visitor's own** clothes or looks ("my shirt", "what am I wearing", "how do I look"). Clothing words alone ("How are shirts manufactured?") are general.
2. **Llama router** for everything the rules do not recognize. The same call that answers a general question carries a short instruction (`ROUTER_RULES`): output `[[INTRO: name]]`, `[[DAY]]` or `[[VISUAL]]`, otherwise answer normally.
   - General questions therefore cost **no extra call**.
   - Previously unseen paraphrases of the preset intents are recognized by meaning, not by our word lists.
   - Tags are validated and stripped, so they are never spoken.
   - Only a `[[VISUAL]]` or rejected-`[[INTRO]]` tag needs a second call.
3. **Several intents in one message:** "Hi, I'm Max. What's the capital of Germany?" gives the greeting preset plus the rest of the message, routed separately: a day preset, a visual call, or a general call without camera data.

## 7. Short answers without cutting presets

- The system prompt asks for one sentence, at most two short ones, unless more detail is requested. It also asks for no lists or introductions, and neutral factual answers.
- `num_predict` and `max_response_chars` are unchanged and apply only to Llama text through `sanitize()`.
- Presets are built by the application and **never** pass through `sanitize()`. A test with `max_response_chars=20` checks that greeting and small-talk presets stay complete.

## 8. Example conversations

**Mocked** run of the priority scenario (`test_priority_lab_scenario_mocked`). The general and visual answers come from the mock, not from a real model:

| Visitor | Packman | intent | name |
|---|---|---|---|
| Hi, my name is Anna. | Hello, Anna, nice to meet you! My name is Packman! You have nice blue shirt! | intro | Anna |
| How has your day been? | It was nice, Anna, I just stood here and spoke to other visitors. | day | Anna |
| Who is Donald Trump? | *(mock)* Donald Trump is an American politician and businessman who became the 47th president. | general | Anna |
| What color is my shirt? | *(mock)* Your shirt is blue. | visual | Anna |
| Tell me a joke. | *(mock)* Why did the robot go on vacation? To recharge! | general | Anna |
| *(detection → suit)* Hey, I'm Max. | Hello, Max, nice to meet you! My name is Packman! Your suit looks classy! | intro | Max |
| How was your day? | Thank you for asking, Max! But nothing special happened today. | day | Max |
| Who is Donald Trump? | *(mock)* … | general | Max |
| How's your day going? | It was nice, Max, I just stood here and spoke to other visitors. | day | Max |

Other behaviour, mocked:
- "Hi, I'm Max. What is the capital of Germany?" → greeting preset + "The capital of Germany is Berlin."
- No camera: "Hi, my name is Anna." → "Hello, Anna, nice to meet you! My name is Packman!"
- Torso not visible → "… Packman! Please step a little closer so I can see you."
- Unknown color → "… I can see you, but I can't tell the color of your t-shirt reliably from here."
- Several people and no target → "… I can see several people, so I'm not sure which one of you is Anna."

## 9. Real answer to "Who is Donald Trump?"

**Not available.** No local Llama on this laptop. Run on the lab PC (Ollama with llama3.3:70b):
```bash
cd ~/Agibot-G2/g2-shirt-color && python3 scripts/llm_dialogue_check.py
```
It prints every answer and the PASS/FAIL checks:
- Trump answer: general intent, mentions president/politician/businessman, no clothing words, at most 2 sentences;
- unseen paraphrases;
- general knowledge.

It saves `outputs/llm_dialogue_check_<time>.json`. Accuracy and neutrality must also be judged by reading the answer.

## 10. Test results (laptop, `g2-shirt-color/.venv`)

- `g2-shirt-color`: **333 passed, 0 failed, 1 skipped** (was 224 + 1).
  - New: `tests/test_dialogue_packman.py`, **109 passed**.
  - `tests/test_llm.py`: **13 passed**, 5 of them updated.
- `g2-gestures`: **36 passed, 2 skipped** (unchanged).
- `scripts/llm_dialogue_check.py`: **not run against a model** ("Ollama / model not available: nothing was tested").
- All of the above are **mocked** tests. They show the routing, the presets, the name state and the exact prompt contents. They do **not** show that a real Llama recognizes unseen paraphrases, gives accurate answers or keeps them short.

## 11. Limits, open issues, possible regressions

- **"suit" is never produced by our vision code.** The garment rules give t-shirt / long-sleeved top / sleeveless top / jacket / top. The suit preset works as soon as `upper_garment.type == "suit"` arrives, but today the real pipeline never sends it, and the vision code was deliberately not changed. A dark suit currently becomes "jacket" or "top".
- **Preset wording is kept exactly as specified**, including "You have nice blue shirt!" (no "a").
- The robot app now has the Packman dialogue as well (section 13). `--dialogue template` keeps the old sentence.
- **Router quality depends on the model.** llama3.3:70b should follow the tag instruction; llama3.2:3b may answer instead of tagging, or tag wrongly. Tags are validated, and a wrong tag never sets a false name.
- **Regressions by design:**
  - "My name is Anna" (no hello) is now an introduction;
  - greetings without measured colors no longer go to Llama but to fixed fallbacks;
  - a new visitor clears the dialogue history;
  - after an LLM failure, general questions get "Sorry, I can't answer that right now." instead of a list of people;
  - the old greeting text "Nice to meet you X, You have a nice … !" is gone.
- **Rules can miss unusual introductions,** e.g. names after "I am" followed by a predicate word in our stop list. Those go to the Llama router.

## 12. To verify in the lab

- [ ] `python3 scripts/llm_dialogue_check.py` on the lab PC (llama3.3:70b): all checks PASS. Read the Trump answer (factual, neutral, ≤ 2 sentences) and the unseen-paraphrase routing.
- [ ] Full demo (`demo_full.sh`): the dashboard question box with the priority scenario. `llm.log` shows `GREETING` / `PRESET` / `LLM`.
- [ ] Latency: general answers take one Llama call, as before (~4–6 s on 70b); the presets are instant.
- [ ] With the camera turned away / nobody in view: general questions get no "step closer"; an introduction gives the plain greeting.
- [ ] Wave hook (`llm_bridge.py --gesture`) still fires on greetings (`meta.rule == "greeting"`).
- [ ] Decide on a suit detector, or accept that the suit preset only works once vision provides "suit".

## 13. Integration into both launch paths (same day)

### Isaac Sim (`sim/demo_full.sh`)
- The demo already ran `llm_bridge.py` with `LlmAgent`, so the Packman dialogue is active automatically.
- New option `--dialogue-check`: after the Llama check, it runs `scripts/llm_dialogue_check.py` against the real model, writes `dialogue_check.log` and prints the RESULT and FAIL lines.
- New option `--gesture off|dry-run|udp`: passed to `llm_bridge.py`, which waves after Packman greetings.
- The RUNNING banner shows Packman example questions and the `llm.log` tags.
- The help range is updated.

### Real robot (`g2_app.py` + `lab_g2/g2_demo.sh`)
- `g2_app.py --dialogue llama` (default stays `template`):
  - **Every** utterance (web page, terminal, ASR) is answered through `LlmAgent`.
  - Each question still takes the 5-frame burst. Its result becomes Llama's current observation (`build_perception`), and continuous mode keeps it fresh between questions.
  - Answers come from an `AsyncAsker` thread, so Llama never blocks the camera loop.
  - Each answer is spoken, logged to `results.jsonl` (with `user`, `sentence` and `dialogue: {intent, ok, latency_ms, preset, …}`) and to `conversations.jsonl`, and shown on the web page.
  - The wave hook runs after greeting answers.
  - The Llama model is warmed up at start.
  - Options: `--llm-model`, `--llm-host`, `--llm-config`, `--llm-backend mock` for tests.
  - Fixed: a question that arrived during a burst used to be dropped. It now waits in the queue.
- `g2_demo.sh`:
  - `G2_DIALOGUE=llama` (default) or `template`.
  - `G2_LLM_MODEL`.
  - New step **P8.0** checks Ollama on the host and that the model is installed. It only warns; presets work without Llama.
  - `run_app` passes `--dialogue`.
  - The web-answer color questions (P8.6/P10.2) are asked only for greeting and visual answers, not for small talk or general answers.
  - New `G2_BRANCH` (default `main`): P7.1 checks out that branch of our code inside the container. This is needed to test this branch before it is merged. The guide shows the command.
  - Unchanged: the script still never moves the robot. The wave hook stays off in the lab script.
- Ollama runs on the lab PC host. The `g2dev` container uses `--network host`, so `127.0.0.1:11434` reaches it. Not verified in the lab.

### Docs
- Lab guide v3: "What changed in version 3" and the P8.0/P8.1 rows.
- `docs/USABILITY_TEST_FULL_DEMO.md`: Packman questions and expected answers.
- `docs/OLLAMA_LLAMA.md`: the Packman dialogue.

### Tests
- New `tests/test_g2_app_dialogue.py`. It runs `g2_app.py` with the sample image folder, the real YOLO model and a **mock** Llama. Six turns: intro → day → general → visual → new intro (Max) → day with Max. It checks the intents, names and log fields (1 passed, about 18 s).
- The `newresults` filter of `g2_demo.sh` was checked by hand on a sample `results.jsonl`: intro, visual and template entries are kept; day and general are skipped.
- `pytest -q`: **334 passed, 1 skipped**.
- `bash -n` on `g2_demo.sh` and `demo_full.sh`: OK.
- **Not run:** the real Ollama, Isaac Sim, the container and the robot.
