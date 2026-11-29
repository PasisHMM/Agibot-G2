# LinkSoul AgentSDK (Python) + AgiBot G2: custom replies after "Hi Genie"

> Status: desk research only (2026-11-29). Nothing here has been tested on our G2. Main voice path for the project is the on-robot GDK (see ROBOT_DEPLOY.md, phase 4); LinkSoul is the backup.

Goal: our own program (1) connects to the LinkSoul cloud, (2) receives the user's ASR text, and ideally camera frames, after the wake word, and (3) makes the G2 say our own text (for example "Hello Anna, nice to meet you! You have a nice dark blue shirt.") in place of the built-in assistant.

Research date: 2026-11-29. Read-only research. Nothing has been run against a real robot or a real account. This file contains no secrets.

## Sources

| ID | Source |
|---|---|
| S1 | Sample repo: https://github.com/AgibotTech/agibot_agentsdk_sample_code (local clone: `main.py`, `skill_handler.py`, `handlers/*.py`, `config.json`, `README_EN.md`, `requirements.txt`, `pyproject.toml`) |
| S2 | Python SDK v1.4.0 docs: https://open.agibot.com/docs/linksoul/agentsdk_docs/python/v140/en/ (also `/zh/`). The pages under it are `guide/quickstart`, `guide/passive_callbacks`, `guide/active_operations`, `guide/taskflow_payload`, `guide/skills`, `guide/robot_states`, `api/agent_sdk`, `api/passive_callbacks`, `api/active_requests`, `api/enums`, `examples/passive_examples`, `examples/active_examples`, `faq` and `changelog` |
| S3 | Python SDK v1.5.0 docs (marked "recommended" but still alpha): https://open.agibot.com/docs/linksoul/agentsdk_docs/python/v150/en/ (same page names) |
| S4 | LinkSoul User Manual (English), "SDK Development" chapter: https://open.agibot.com/docs/linksoul/manual |
| S5 | LinkSoul docs hub: https://open.agibot.com/docs/linksoul |
| S6 | LinkSoul Quick Start: https://robotfaq.vercel.app/docs/linksoul-manual-quick-start-v1.0 |
| S7 | OMP servers and regions: https://robotfaq.vercel.app/docs/omp-servers |
| S8 | Bind robots: https://robotfaq.vercel.app/docs/bind_quickly |
| S9 | G2 GDK Python API: https://robotfaq.vercel.app/docs/G2-python-api |
| S10 | G2 Developer Getting Started and G2 demo pages; G2 release notes v2.3.x |

---

## a. Account and console steps

There are two portals. You need both.

1. **AgiBot / AIMA Open Platform** at https://open.agibot.com. The page title is "智元AIMA开放平台" and the site is Chinese-first.
   - Log in or register. LinkSoul offers phone number + SMS code, or email + email code, with no separate sign-up step (S4, "Registration and Login"). The Open Platform appears to use the same AIMA account, but this is not verified.
   - Open the console at **https://open.agibot.com/cn/console/apps**.
   - **Create an application and apply for the "AgentSDK" capability.** The application issues **App ID, App Key and App Secret** (S4 "Configuring SDK Templates and Agents"; S2/S3 FAQ Q2).
   - The App Secret is shown **only once, at creation**. Save it immediately (S4).
   - The text "apply for the AgentSDK capability" suggests there may be an approval step. Its duration and criteria are not documented.
2. **LinkSoul (灵心) platform.** This is where the agent and the robot binding are configured.
   - The China / production site, used by sample S1, is https://linksoul.agibot.com/zh-cn/agent.
   - Regional sites (S6, S7):

     | Region | LinkSoul site | Robot OMP server |
     |---|---|---|
     | Europe | https://linksoul-eu.agibot.com/ | `emqx-eu.agibot.com` |
     | North America | https://linksoul-us-east.agibot.com/ | `emqx-us-east.agibot.com` |
     | Singapore | https://linksoul-sg.agibot.com/ | `emqx-sg.agibot.com` |

   - **The robot, the LinkSoul site and LinkCraft must all be in the same region** (S7).
   - Steps (S4 "SDK Development"):
     1. Switch to the organization that owns the robot. A robot is usually already listed under **Device Management**.
        - If it is not, use **Device Management -> add device via verification code**. The robot gives a 6-digit code by voice; the code is valid for 5 minutes (S8).
        - A device belongs to only one organization at a time.
     2. Go to **Agent Center -> Agent Templates -> "Add Agent Template"**.
        - Set **Template type = "SDK Integration Creation"**.
        - Set **"Associated Application"** to the application you created on open.agibot.com.
        - Confirm.
     3. **Create an agent from this SDK template.** The fields that matter (S4 table):
        - **Device Wake Word.** Set the wake word here; see unknown U3.
        - **Input Format** = **"ASR recognition result"**, so we receive text rather than raw audio.
        - **Image Input** = on, which enables the interactive video/image stream.
        - **Voice Timbre** = **on, with a voice selected**. "When turned on ... the device will use the currently configured voice to broadcast the **text** content returned by the SDK." If it is off, the device plays only the audio we return.
        - **Skill Invocation Method**: "System Auto-Response" or "Agent Invocation". The v1.5 changelog says "Agent Invocation" forwarding was removed and replaced by Function Call + Arbiter.
        - **User Information Recognition**: "System Auto-Response" or "Recognition Info Passed to Agent". Use the second to get face identity (for "Anna") in your code.
        - Robot name, city, hotwords, and the knowledge base (retrieval API scoped by **Agent Code**).
     4. Record the agent's **Agent Code**.
        - Sample S1 uses the Agent Code only for knowledge-base retrieval (`knowledge_retriever.py`). It is **not** passed to `AgentSdk.create`.
        - At runtime the SDK reports the agent as `agent_id`, for example `AGENT_0000001`, in `on_robot_online` (S3 quickstart, "Core concepts").
     5. **Bind the agent to the robot.** Either:
        - **Agent Center -> My Agents -> "..." -> Bind Device**, or
        - **Device Management -> device "..." -> Bind Agent** (S4, S6).
        - Binding is one agent to one device, and the models must match. It syncs to the robot in about 5-10 s (S6).
        - If the status is stuck at "Initializing": check the robot is online, re-issue the binding, switch networks, and check that the region matches (S6).
        - "The SDK agent needs to be bound to a specific device before the custom service can take effect on that device" (S4).
     6. After the SDK connects, click **"Test Connectivity"** on the agent edit page. Then use **Conversation Debugging** or the simulated robot chat to test before trying the real robot (S4, S1 README).
   - The serial number is not entered by hand. The robot is identified through its organization and device list. The S3 FAQ mentions "one appId hosts multiple agents (multiple sn)".

**China-region concern.** The console URL contains `/cn/`. The documented SDK gateway is a single endpoint, `wss://open.agibot.com/...`, and no per-region gateway is documented. Sample S1 says it "uses the production LinkSoul services. Application credentials, agents, knowledge bases, and runtime settings must all come from the production environment". It links the China LinkSoul site. **It is unverified whether an EU, US or SG LinkSoul site offers the "SDK Integration Creation" template, and whether it can link an open.agibot.com application.** See U1.

**Cost.** No pricing is published for the Open Platform application, the AgentSDK capability or LinkSoul in any source read. The LinkSoul manual documents only quotas. Examples: 1000 agents; personal organization: 2 knowledge bases and 100 faces; 1 skill package per agent. Any LLM, VLM or ASR you call from your own code is billed by that provider. Treat cost as **unknown** and ask AgiBot support (U8).

---

## b. Installation and runtime

- **Package:** `linksoul-agentsdk`. It is **not on public PyPI**; `pip install linksoul_agentsdk` fails (S3 FAQ 1.5). Download it from the docs page:
  - v1.4.0 (the version sample S1 is tested with, `linksoul-agentsdk==1.4.0a0`):
    - https://open.agibot.com/docs/agentsdk_docs/python/v1.4.0/dist/linksoul_agentsdk-1.4.0a0-py3-none-any.whl
    - sdist: `.../linksoul_agentsdk-1.4.0a0.tar.gz`
  - v1.5.0 (labelled "recommended" but "in-development ... do not use in production"):
    - https://open.agibot.com/docs/agentsdk_docs/python/v1.5.0/dist/linksoul_agentsdk-1.5.0a1-py3-none-any.whl
  - Pure-Python wheel (`py3-none-any`). The only dependency is `websocket-client>=1.7.0`, which is installed automatically.
- **Python:** the docs say 3.8+ (hub) and 3.9+ (quickstart); sample S1 requires **>=3.10**. Use 3.10 to 3.12.
- **Install** (Windows PowerShell, from S1 README):
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install --upgrade pip
  python -m pip install C:\path\to\linksoul_agentsdk-1.4.0a0-py3-none-any.whl
  python -m pip install openai==2.48.0   # only if you call an OpenAI-compatible LLM like the sample
  ```
- **Where it runs: any machine with internet access.** That can be a PC, a server or a container. It does **not** run on the robot and needs no LAN access to it.
  - The path is cloud to cloud: Robot -> Interaction Gateway -> LinkskyGateway -> your AgentSdk -> back (S3 architecture).
  - The robot only needs its normal internet and OMP connection.
- **Network:**
  - Outbound **WSS (TLS, port 443)** to `wss://open.agibot.com/api/V1/open-portal/app/wss/agent-sdk`.
  - If you use the knowledge base: HTTPS to `https://open.agibot.com/api/V1/open-portal/app/retriever/search/agent_kb`.
  - Your own LLM or VLM endpoint.
  - Authentication is HMAC-SHA256 with headers `X-App-Id`, `X-App-Key`, `X-Timestamp`, `X-Nonce`, `X-Signature` and `X-Callback-Types`.
  - **The system clock must be accurate**, because timestamp drift causes 401/403 errors (S3 FAQ 1.2). Proxies must not strip these headers.
  - The old v1.3 gateway, `wss://agentsdk.agibot.com/v1/agentsdk`, no longer accepts connections.
- **Credentials:** pass them as environment variables `AGIBOT_APP_ID`, `AGIBOT_APP_KEY`, `AGIBOT_APP_SECRET` and `AGIBOT_AGENT_CODE` (S1 `.env.example`). Never commit them or print them in logs.

---

## c. Minimal working script

Callback choice:
- `AsrVideo2VlmCallback` / `register_asr_video2_vlm` is the callback sample S1 uses. It gives ASR text plus video/image frames, and we reply with **text** through `on_vlm_*`.
- With "Voice Timbre" enabled on the agent, the robot speaks that text with its own TTS.
- `on_request(agent_id, event_id, flag, text, buf, param, response)` is called several times:
  - **flag 3** = ASR text (`text` is set, `buf` is None)
  - **flag 4** = H264 video frame (`buf`)
  - **flag 5** = image frame (`buf`) (S3 passive guide)
- Video passthrough can also arrive in `on_video_frame(agent_id, event_id, flag, buf, is_key_frame, local_ts, param)`, where flag 2 = H264 and flag 3 = image.

**Mandatory response order** for a turn you answer (S3 "Strict ordering"):
1. `on_interrupt(event_id, "chat", None)`
2. `on_vlm_item_delta(event_id, item_id, text)`, one or more times
3. `on_vlm_item_done(event_id, item_id)`
4. `on_vlm_done(event_id)`

Calling these "in reverse leaves the robot stuck on the previous reply". To stay silent ("rejected"), call nothing.

```python
# linksoul_g2_reply.py  -- minimal custom-reply agent (SDK 1.4.0a0 API, also valid on 1.5.0a1)
import json, logging, os, threading, time

from linksoul_agentsdk import AgentAuthCallback, AgentMeta, AgentParam, AgentSdk, IdGenerator
from linksoul_agentsdk.passive import AsrVideo2VlmCallback, AsrVideo2VlmResponse

SDK_URL = "wss://open.agibot.com/api/V1/open-portal/app/wss/agent-sdk"
log = logging.getLogger("g2")


class Auth(AgentAuthCallback):
    def on_auth_state(self, app_id: str, code: int, msg: str) -> None:
        log.info("auth ok" if code == 0 else f"auth FAILED code={code} msg={msg}")


class Brain(AsrVideo2VlmCallback):
    def __init__(self, sdk: AgentSdk) -> None:
        super().__init__(sdk)
        self.last_image: dict[str, bytes] = {}   # agent_id -> latest image bytes
        self.online_agents: set[str] = set()
        self.lock = threading.Lock()

    # --- lifecycle -------------------------------------------------------
    def on_robot_online(self, agent_id: str, agent_meta: AgentMeta) -> None:
        log.info("robot online agent_id=%s wakeup=%s", agent_id, agent_meta.get_wakeup_word())
        self.online_agents.add(agent_id)

    def on_robot_offline(self, agent_id: str) -> None:
        self.online_agents.discard(agent_id)

    # --- main passive callback --------------------------------------------
    def on_request(self, agent_id, event_id, flag, text, buf, param: AgentParam,
                   response: AsrVideo2VlmResponse):
        if flag in (4, 5):                       # 4 = H264 frame, 5 = image frame
            if flag == 5 and buf:
                with self.lock:
                    self.last_image[agent_id] = buf   # format unverified (likely JPEG) -> see U5
            return
        if flag != 3 or not text:                # 3 = final ASR text
            return

        log.info("ASR agent=%s event=%s text=%r", agent_id, event_id, text)
        with self.lock:
            image = self.last_image.get(agent_id)
        reply = self.make_reply(text, image)     # your logic / VLM call
        if not reply:
            return                               # "rejected": call nothing -> robot stays silent

        item_id = IdGenerator.generate_item_id()
        response.on_interrupt(event_id, "chat", None)       # 1. MUST be first
        response.on_vlm_item_delta(event_id, item_id, reply) # 2. text (may be streamed in chunks)
        response.on_vlm_item_done(event_id, item_id)         # 3.
        response.on_vlm_done(event_id)                       # 4.

    def make_reply(self, text: str, image: bytes | None) -> str:
        # Replace with face-ID / VLM logic. Fixed text for the first end-to-end test:
        return "Hello Anna, nice to meet you! You have a nice dark blue shirt."

    # --- optional hooks -------------------------------------------------------
    def on_video_frame(self, agent_id, event_id, flag, buf, is_key_frame, local_ts, param):
        if flag == 3 and buf:                    # image passthrough
            with self.lock:
                self.last_image[agent_id] = buf

    def on_face_info(self, agent_id, event_id, param: AgentParam):
        log.info("face info agent=%s", agent_id)  # needs "Recognition Info Passed to Agent"

    def on_state(self, agent_id, event_id, state_name, state_value):
        if state_name in ("tts_status", "listening_status", "speaker"):
            log.info("state %s = %s", state_name, state_value)   # JSON string


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    sdk = AgentSdk.create(
        url=SDK_URL,
        app_id=os.environ["AGIBOT_APP_ID"],
        app_key=os.environ["AGIBOT_APP_KEY"],
        app_secret=os.environ["AGIBOT_APP_SECRET"],
    )
    sdk.register_auth(Auth())
    brain = Brain(sdk)
    sdk.register_asr_video2_vlm(brain)   # register BEFORE initialize()
    sdk.initialize()                     # opens WSS, auto-reconnect
    try:
        while True:
            time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        sdk.release()


if __name__ == "__main__":
    main()
```

Expected logs, in order (S1 "Verify"):
1. Initialization completes.
2. `auth ok` (`on_auth_state` code 0).
3. `robot online agent_id=...`
4. After "Hi Genie, ...": `ASR ... text=...`
5. The robot speaks.

If initialization completes but authentication never succeeds, check that all three credentials come from the same application, that the clock is correct, and that the network allows the connection.

Other variants:
- **Text only:** use `Asr2LlmCallback` with `on_request(agent_id, event_id, text, param, response)` and the order `on_interrupt -> on_llm_item_delta -> on_llm_item_done -> on_llm_done` (S3 quickstart).
- **Synthesized audio:** `Asr2TtsCallback` / `AsrVideo2TtsCallback` also allow `on_tts_item_delta(event_id, item_id, audio_bytes)` if you synthesize the audio yourself. Use this with "Voice Timbre" off.
- **Gestures:** `response.on_skill(event_id, item_id, "action", "wave_hands", AgentParam.create().set_string("action", "wave_hands"))`, preceded by `on_interrupt(event_id, "action", None)`. The skill catalogue is in `guide/skills`.
- **Streaming:** sample S1 streams LLM chunks as repeated `on_vlm_item_delta` calls on one `item_id`. It can send a short filler ("Let me think...") as its own item before the real answer.
- **One agent at a time:** each `agent_id` has its own worker thread, so requests from one robot are handled in order. `response.on_*` is thread-safe. Responses are evicted 120 s after the last use.

### Speaking without a user utterance (the "active" API)

**Yes, through Task Flow.** It is the only public active API in v1.4 and later. It sends a `tts` action (S2/S3 `guide/active_operations`, `guide/taskflow_payload`). It needs the target `agent_id` (from `on_robot_online`), and it must run **after** `initialize()`.

```python
import json
from linksoul_agentsdk import IdGenerator
from linksoul_agentsdk.enums import FlowMode
from linksoul_agentsdk.active import TaskFlowRequest, FlowStartCallback

class StartCb(FlowStartCallback):
    def on_start_request_ack(self, flow_id, event_id, code, msg):  print("req ack", code, msg)
    def on_start_execute_ack(self, flow_id, event_id, code, msg):  print("exec ack", code, msg)

def say(sdk, agent_id: str, text: str) -> None:
    flow_id = IdGenerator.generate_flow_id()
    flow = TaskFlowRequest(sdk, agent_id, flow_id, FlowMode.SIMPLE)
    sdk.register_task_flow(flow)
    payload = [{"type": "action_group", "execution_mode": "sequential",
                "actions": [{"action_type": "tts",
                             "config": {"tts": text, "interrupt": True,
                                        "execution_scenarios": {"time": 10000}}}]}]
    flow.start_request(json.dumps(payload, ensure_ascii=False), StartCb(), timeout=15000)
    # later: sdk.unregister_task_flow(flow_id)
```

More about Task Flow:
- The payload must be a JSON **array**.
- Without `execution_scenarios`, the TTS action is fire-and-forget. With it, the SDK waits for the robot to report kCompleted, kCancelled or kFailed.
- Other action types: `motion` (`{"id": 59}`), `emoticon` (`{"id": 5}`), and `setting` (`{"active_wakeup": true}`, which starts listening without the wake word).
- The `wakeup_behavior_status` state shows that the wake-up behaviour can be overridden from the cloud, for example with a custom "I'm here" TTS line.

---

## d. Overriding the built-in assistant, latency and language

- **Override.** With an agent created from an **SDK Integration** template and bound to the robot:
  - The platform hands each turn to our SDK. "Once online the SDK takes over its semantics / skill / task-flow handling" (S3 glossary, "Agent").
  - The only spoken reply is the one we return. If we return nothing, the robot says nothing.
  - Registering a callback on an ordinary agent (Default or Role template) does **not** override it. The agent has to be created from an SDK template.
- **Exceptions that stay on the platform:**
  - Built-in skills when "Skill Invocation Method = System Auto-Response". In v1.5 these appear as `on_function_call`; reply with `response.on_arbiter(event_id, ArbiterDecision.OVERRIDE.value, None)` to take a skill over, or `DELEGATE` to let the platform handle it.
  - Face greetings when "User Information Recognition = System Auto-Response". Otherwise they arrive in `on_face_info` / `on_greet_signal` and are answered with `GreetResponse.on_greet_vlm_delta(...)` / `on_greet_vlm_done(...)`. The "stranger greeting" switch must be enabled for that callback to fire.
  - The idle "inner monologue" and random actions. Disable them in the agent if they are available (S6).
- **Behaviour when our process is offline is unknown** (U4).
- **Latency:**
  - The path is robot -> AgiBot cloud -> our process -> AgiBot cloud -> robot TTS, plus our own LLM/VLM time. Nothing about this is measured.
  - Mitigations:
    - (1) Stream the reply in chunks.
    - (2) Send an immediate filler item, as sample S1's `waiting_replies` does.
    - (3) Keep a cached last frame so no image has to be fetched after the ASR arrives.
    - (4) Host the program close to the gateway. It is probably in mainland China (unverified).
  - The sample uses LLM timeouts of 3-10 s with a spoken timeout fallback.
  - The sample ignores new requests while `tts_status.state == "playing"`, except for "stop".
- **Language / English:**
  - In the agent, set **Interaction Language** / persona to English (S6).
  - G2 firmware 2.3.0 added "seamless bilingual Chinese and English conversation without manual switching" (S10 release notes).
  - The ASR language for SDK-template agents is not documented (U6).
  - Pick an English voice under "Voice Timbre".
  - Sample S1 selects its prompt language at startup with `"locale_file": "config/locales/en-US.json"`. That is the application's language only, not the robot's.
  - The fallback GDK has `Interaction().set_language(Language.kLanguageEnglish)`.
- **Getting "Anna" and "dark blue shirt":**
  - Name: register Anna under **Resource Center -> User Info Management** (photo + name) and set "Recognition Info Passed to Agent". Read `on_face_info`, or the `speaker` state (`persons[].user_name`, `face_uid`).
  - Shirt colour: the platform's `vision_perception` state has **no** clothing attributes and "raw images ... are not uploaded". It must come from the flag 5 image frames, or the flag 4 H264 frames, sent to your own VLM.

---

## e. Fallback on the robot without the cloud (GDK `play_tts`)

From S9 and S10. GDK v2.6.3, Python package `agibot_gdk`.

```python
import time
import agibot_gdk as gdk

if gdk.gdk_init() != gdk.GDKRes.kSuccess:
    raise RuntimeError("gdk_init failed")
try:
    it = gdk.Interaction()
    time.sleep(2)                                   # let DDS connect
    it.set_language(gdk.Language.kLanguageEnglish)  # enum path as documented: Language.kLanguageEnglish
    it.set_volume(70)
    it.play_tts("Hello Anna, nice to meet you! You have a nice dark blue shirt.")
    time.sleep(5)                                   # play_tts likely returns before audio ends (unverified)
finally:
    gdk.gdk_release()
```

- Other `Interaction` methods:
  - `set_wakeup_switch(bool)`
  - `set_call_mode(bool)` (continuous listening, no wake word)
  - `get_asr_text()` (in call mode)
  - `register_callback(...)` (ASR events; signature not documented)
  - `play_audio(path)`
  - `get_func_status()`
- A camera frame comes from `gdk.Camera().get_latest_image(gdk.CameraType.kHeadColor, 1000.0)`. Color frames are JPEG, so decode them with `cv2.imdecode`.
- **Where it runs:**
  - The demo page says "The GDK is only accessible from robot itself".
  - The developer guide says to connect a PC over Ethernet and install the GDK from the robot with `curl -sSL http://10.42.1.101:8849/install.sh | bash`, then `source ~/.cache/agibot/app/env.sh`. The host gets a static IP of `10.42.1.102/24`.
  - `Interaction` "requires cross-network-segment access; run with --privileged if inside a Docker container".
- **A fully offline pipeline with no LinkSoul** is: GDK ASR (`set_call_mode` / `get_asr_text` or `register_callback`) + `Camera` + our own model + `play_tts`. The built-in assistant may still answer in parallel; see U9.

---

## f. Unknowns to test on the real G2

| # | Unknown | How to test |
|---|---|---|
| U1 | Region. Can a G2 on EU, US or SG OMP be served by an SDK-template agent linked to an `open.agibot.com/cn` application, through the single `wss://open.agibot.com` gateway? Does registration need a Chinese phone number? | Check which OMP server the G2 uses (robot settings / Agibot Go). Look for "SDK Integration Creation" on that region's LinkSoul site and try to link the application. |
| U2 | Whether the G2 is supported by SDK-template agents. The manual's supported-model table lists only A2 (1.3+) and X2 (0.9+). G2 firmware 2.3.0 added "Lingxin platform" support. | Check that the model filter lets you bind the agent to the G2. |
| U3 | Wake word. Can "Hi Genie" be configured as "Device Wake Word" on an SDK agent for G2? The manual says "Yuanzheng Yuanzheng" stays as a fallback, and multilingual agents use "hi luka". | Bind, then test the wake word. |
| U4 | Behaviour when our SDK process is offline or slow. Silence, a built-in fallback, or an error tone? Is there a timeout? | Stop the script and talk to the robot. |
| U5 | Frame format and rate for flag 5 (JPEG? resolution?) and flag 4 (H264 key frames). Do frames arrive before or after the flag 3 text in a turn, and only while awake or continuously? | Log `len(buf)` and the first bytes (JPEG magic `FF D8`). Log timestamps per `event_id`. |
| U6 | ASR language for an SDK agent: English only, or automatic zh/en? English ASR quality. | Speak English and log `text`. |
| U7 | End-to-end latency from end of speech to start of TTS. | Timestamp `on_request` and the `tts_status` begin/playing states. |
| U8 | Cost and quotas of the Open Platform AgentSDK capability, approval time, and whether the App Secret can be rotated. | Ask AgiBot support. |
| U9 | Whether the GDK fallback `play_tts` coexists with the LinkSoul agent (both talking), and whether `set_wakeup_switch(False)` silences the built-in assistant. | Test on the robot. |
| U10 | v1.4.0a0 vs v1.5.0a1. Does the G2 firmware and gateway require 1.5 (Function Call/Arbiter) for skills? Is `on_robot_online` delivered on 1.4? | Start with 1.4.0a0 (the sample's version). Try 1.5.0a1 if callbacks stay silent. |
| U11 | Task Flow `tts` on the G2: does `agent_id` come from `on_robot_online`, and does it interrupt the current dialog? | Call `say()` after the robot comes online. |
| U12 | Whether `on_face_info` / the `speaker` state carries `user_name` for registered users on the G2. | Register a test user and log `param` and the state values. |
