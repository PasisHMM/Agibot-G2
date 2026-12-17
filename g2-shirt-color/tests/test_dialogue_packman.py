"""Packman dialogue behavior with MOCKED Llama and MOCKED vision (no model, no camera).

These tests check the routing, presets, name state and the exact messages sent to Llama. They do NOT show
that a real Llama recognizes unseen paraphrases or answers factual questions well: that is
scripts/llm_dialogue_check.py (real Ollama, run on the lab PC). Test numbers refer to the task list (1-39).
"""
from __future__ import annotations

import json
import time

import pytest

from g2_shirt_color.intents import (DAY_PRESETS, GREETING_PRESETS, SUIT_PRESET, PresetPicker, classify,
                                   extract_introduction, parse_router_tag)
from g2_shirt_color.llm import LlmAgent, LLMError, MockBackend, load_llm_config

CFG = load_llm_config(overrides={"backend": "mock"})
GREET_BASE = "Hello, {name}, nice to meet you! My name is Packman!"
CLOTHING_WORDS = ("shirt", "t-shirt", "jacket", "suit", "blue", "red", "garment", "clothes", "wearing")


# ------------------------------------------------------------------------------------------ mocks
def perception(people, t=None):
    return {"schema_version": "1.0", "timestamp": time.time() if t is None else t, "source": "isaac_sim",
            "visible_people": people}


def visitor(color="blue", garment="t-shirt", status="ok", target=True, note_reason=None, conf=0.9):
    p = {"track_id": 1, "person_index": 1, "status": status, "shirt_color": color, "color_confidence": conf,
         "detection_confidence": 0.95, "distance_m": 1.4, "relative_position": "center", "bearing_deg": 0.0,
         "selected_target": target, "facing_camera": True,
         "upper_garment": None if garment is None else {"type": garment, "sleeves": "short", "open_front": False,
                                                        "garment_color": color, "inner_color": None}}
    if status != "ok":
        p["reason"] = note_reason or "no torso visible (shoulders not detected)"
    return p


BLUE_SHIRT = perception([visitor("blue", "shirt")])
SUIT = perception([visitor("dark gray", "suit")])


class FakeLlama:
    """Mock Llama: answers general questions with a fixed short text, can play the semantic router (tags for
    phrases in `tags`), and records every message list it receives."""

    def __init__(self, answers=None, tags=None):
        self.answers = answers or {}
        self.tags = tags or {}
        self.calls: list[list[dict]] = []

    def __call__(self, msgs):
        self.calls.append(msgs)
        user = msgs[-1]["content"].removeprefix("<user_input>").removesuffix("</user_input>")
        if "[[INTRO" in msgs[0]["content"] and user in self.tags:      # router instruction present
            return self.tags[user]
        for k, v in self.answers.items():
            if k.lower() in user.lower():
                return v
        return "A short answer."

    def prompt_text(self, i=-1) -> str:
        return "\n".join(m["content"] for m in self.calls[i])

    def system_text(self, i=-1) -> str:
        return "\n".join(m["content"] for m in self.calls[i] if m["role"] == "system")


def agent(llama=None, perc=BLUE_SHIRT, **cfg):
    llama = llama or FakeLlama()
    be = MockBackend(reply=llama)
    a = LlmAgent(be, dict(CFG, **cfg))
    if perc is not None:
        a.update_perception(perc)
    return a, llama


def greetings(name, color, garment):
    return {t.format(name=name, color=color, garment=garment) for t in GREETING_PRESETS}


def days(name):
    return {w.format(name=name) if name else wo for w, wo in DAY_PRESETS}


def no_camera_data(text: str) -> bool:
    return "shirt_color" not in text and "upper_garment" not in text and "SENSOR OBSERVATIONS" not in text


# ------------------------------------------------------------------------------------------ 1-6 greeting presets
def test_01_02_intro_with_regular_garment_uses_name_color_garment_and_packman():
    a, llama = agent()
    r = a.ask("Hi, my name is Anna.")
    assert r["text"] in greetings("Anna", "blue", "shirt") and "Packman" in r["text"]
    assert r["intent"] == "intro" and r["meta"]["rule"] == "greeting" and llama.calls == []   # no LLM call


def test_03_greeting_presets_rotate():
    a, _ = agent()
    texts = [a.ask(f"Hi, I'm {n}.")["text"] for n in ("Anna", "Anna", "Anna")]
    assert set(texts) == greetings("Anna", "blue", "shirt")          # round robin: all three, none repeated
    rnd = PresetPicker("random", seed=1)
    assert {rnd.pick("g", 3) for _ in range(50)} == {0, 1, 2}


def test_04_suit_always_special_preset_without_color():
    a, _ = agent(perc=SUIT)
    for n in ("Max", "Tom", "Lena"):
        r = a.ask(f"Hey, I'm {n}.")
        assert r["text"] == SUIT_PRESET.format(name=n) and "gray" not in r["text"] and '"' not in r["text"]


@pytest.mark.parametrize("perc,expected_end", [
    (perception([visitor(status="skipped")]), " Please step a little closer so I can see you."),
    (perception([visitor(color="unknown")]), " I can see you, but I can't tell the color of your t-shirt reliably"
                                             " from here."),
    (perception([visitor(target=False), dict(visitor("red", target=False), track_id=2)]),
     " I can see several people, so I'm not sure which one of you is Anna."),
])
def test_05_existing_visual_fallbacks_kept(perc, expected_end):
    a, _ = agent(perc=perc)
    assert a.ask("Hi, my name is Anna.")["text"] == GREET_BASE.format(name="Anna") + expected_end


@pytest.mark.parametrize("perc", [None, perception([]), perception([visitor()], t=time.time() - 60)],
                         ids=["camera_unavailable", "nobody", "stale"])
def test_06_no_invented_garment_or_color(perc):
    a, _ = agent(perc=perc)
    r = a.ask("Hi, my name is Anna.")
    assert r["text"] == GREET_BASE.format(name="Anna")
    assert not any(w in r["text"].lower() for w in CLOTHING_WORDS)


# ------------------------------------------------------------------------------------------ 7-12 names
def test_07_08_09_name_persists_and_is_replaced():
    a, llama = agent()
    a.ask("Hi, my name is Anna.")
    for q in ("What is the capital of Germany?", "Tell me a joke.", "Do you like music?"):
        assert a.ask(q)["visitor_name"] == "Anna"
        assert "visitor's name is Anna" in llama.system_text()
    a.update_perception(SUIT)
    r = a.ask("Hi, my name is Max.")
    assert r["visitor_name"] == "Max" and r["text"] == SUIT_PRESET.format(name="Max")
    assert a.ask("How was your day?")["text"] in days("Max")
    a.ask("What can you do?")
    assert "visitor's name is Max" in llama.system_text() and "Anna" not in llama.prompt_text()


@pytest.mark.parametrize("q", ["Do you know someone named Anna?", "My friend's name is Lisa.",
                               "Who is Donald Trump?", "What is your name?", "I'm happy to be here.",
                               "I'm wearing a blue shirt.", "Is Berlin bigger than Paris?"])
def test_10_other_names_do_not_change_the_visitor(q):
    a, _ = agent()
    a.ask("Hi, my name is Max.")
    assert a.ask(q)["visitor_name"] == "Max"


def test_11_name_updates_without_vision():
    for perc in (None, perception([visitor(status="skipped")])):
        a, _ = agent(perc=perc)
        a.ask("I'm Anna.")
        a.ask("Call me Max.")
        assert a.visitor_name == "Max"


def test_12_old_names_in_history_never_reach_llama():
    a, llama = agent()
    a.ask("Hi, my name is Anna.")
    a.ask("Tell me a joke, Anna.")
    a.ask("Hello, I am Max.")
    a.ask("What is artificial intelligence?")
    p = llama.prompt_text()
    assert "Anna" not in p and "visitor's name is Max" in p       # history of the previous visitor dropped


# ------------------------------------------------------------------------------------------ 13-17 small talk
def test_13_day_with_name():
    a, _ = agent()
    a.ask("Hi, my name is Anna.")
    assert a.ask("How was your day?")["text"] in days("Anna")


def test_14_15_day_without_name_natural_punctuation():
    a, _ = agent()
    texts = {a.ask("How was your day?")["text"] for _ in range(2)}
    assert texts == {"It was nice, I just stood here and spoke to other visitors.",
                     "Thank you for asking! But nothing special happened today."}
    assert not any("_Name_" in t or "{name}" in t or ", ," in t or ",!" in t for t in texts)


def test_16_day_presets_rotate():
    a, _ = agent()
    a.ask("I'm Anna.")
    assert {a.ask("How was your day?")["text"] for _ in range(4)} == days("Anna")


@pytest.mark.parametrize("perc", [None, perception([]), perception([visitor(status="skipped")]), SUIT, BLUE_SHIRT])
def test_17_day_independent_of_vision(perc):
    a, llama = agent(perc=perc)
    a.ask("My name is Anna.")
    r = a.ask("How has your day been?")
    assert r["text"] in days("Anna") and llama.calls == []
    assert not any(w in r["text"].lower() for w in CLOTHING_WORDS)


# ------------------------------------------------------------------------------------------ 18-24 visual routing
def test_18_general_question_with_yolo_gets_no_camera_data():
    a, llama = agent(FakeLlama(answers={"capital of germany": "The capital of Germany is Berlin."}))
    r = a.ask("What is the capital of Germany?")
    assert r["text"] == "The capital of Germany is Berlin." and r["intent"] == "general"
    assert no_camera_data(llama.prompt_text()) and "blue" not in llama.prompt_text()


@pytest.mark.parametrize("perc", [None, perception([]), perception([visitor(status="skipped")]),
                                  perception([visitor(color="unknown", conf=0.1)])],
                         ids=["no_camera", "nobody", "no_torso", "low_confidence"])
def test_19_20_general_question_without_usable_vision(perc):
    a, llama = agent(FakeLlama(answers={"joke": "Why did the robot go on vacation? It needed to recharge!"}),
                     perc=perc)
    r = a.ask("Tell me a joke.")
    assert r["ok"] and r["text"].startswith("Why did the robot") and "closer" not in r["text"]
    assert no_camera_data(llama.prompt_text())


@pytest.mark.parametrize("q", ["What am I wearing?", "What color is my shirt?", "Do you like my outfit?",
                               "Can you see my jacket?", "What clothes do I have on?",
                               "Can you tell what color my shirt is?", "What do you think of my clothes?"])
def test_21_clothing_questions_get_visual_context(q):
    a, llama = agent()
    r = a.ask(q)
    assert r["intent"] == "visual"
    p = llama.prompt_text()
    assert "SENSOR OBSERVATIONS" in p and '"shirt_color": "blue"' in p and '"type": "shirt"' in p


def test_22_24_switching_has_no_visual_leakage():
    a, llama = agent()
    a.ask("Hi, my name is Anna.")                        # greeting compliment (blue shirt) in history
    a.ask("What color is my shirt?")                     # visual turn in history
    a.ask("Who is Donald Trump?")
    general_prompt = llama.prompt_text()
    assert no_camera_data(general_prompt) and "blue" not in general_prompt
    assert "Hello, Anna, nice to meet you! My name is Packman!" in general_prompt  # greeting kept, compliment cut
    a.ask("Can you see my jacket?")
    assert "SENSOR OBSERVATIONS" in llama.prompt_text()
    a.ask("Tell me a joke.")
    assert no_camera_data(llama.prompt_text()) and "blue" not in llama.prompt_text()


@pytest.mark.parametrize("q", ["How are shirts manufactured?", "What does the color blue symbolize?",
                               "Why do people wear suits to weddings?", "Where does denim come from?"])
def test_23_clothing_words_in_general_questions(q):
    a, llama = agent()
    r = a.ask(q)
    assert r["intent"] == "general" and no_camera_data(llama.prompt_text())


# ------------------------------------------------------------------------------------------ 25-32 recognition
INTRO_FORMS = ["Hello, I am Anna.", "Hi, my name is Anna.", "Hey, I'm Anna.", "My name's Anna.",
               "I'm Anna, nice to meet you.", "Nice to meet you, I'm Anna.", "You can call me Anna.",
               "Hey there, my name is Anna.", "Let me introduce myself. I'm Anna.",
               "HELLO I AM ANNA", "hi im anna", "hi i m anna", "hi my names anna", "Good morning! This is Anna.",
               "I go by Anna.", "hello, i am anna!!"]
DAY_FORMS = ["How was your day?", "How has your day been?", "How's your day going?", "How has your day been so far?",
             "Did you have a good day?", "How are things going today?", "How was your day, Packman?",
             "So, how's your day been?", "HOW WAS YOUR DAY", "how was ur day", "how wuz your day",
             "how was you're day", "Hey Packman, how did your day go?", "how is your day today"]
VISUAL_FORMS = ["What am I wearing?", "Can you tell me what I'm wearing?", "What clothes do I have on?",
                "What color is my shirt?", "Can you tell what color my shirt is?", "Do you like my outfit?",
                "What do you think of my clothes?", "what colour is my t shirt", "How do I look?"]
NOT_PRESET = ["What is your name?", "Do you know someone named Anna?", "My friend's name is Max.",
              "Who is Donald Trump?", "I'm happy to be here.", "How are shirts manufactured?",
              "What does the color blue symbolize?", "Why do people wear suits to weddings?", "How are you?",
              "Tell me a joke.", "What is the capital of Germany?", "How many days does a week have?",
              "I'm interested in robots.", "Hi, it's raining today."]


@pytest.mark.parametrize("t", INTRO_FORMS)
def test_25_26_27_28_intro_variations(t):
    i = classify(t)
    assert i and i.kind == "intro" and i.name == "Anna", (t, i)


@pytest.mark.parametrize("t", DAY_FORMS)
def test_25_26_28_day_variations(t):
    i = classify(t)
    assert i and i.kind == "day", (t, i)


@pytest.mark.parametrize("t", VISUAL_FORMS)
def test_25_31_visual_variations(t):
    i = classify(t)
    assert i and i.kind == "visual", (t, i)


@pytest.mark.parametrize("t", NOT_PRESET)
def test_30_unrelated_inputs_never_trigger_presets(t):
    i = classify(t)
    assert i is None or i.kind == "general", (t, i)


def test_29_unseen_paraphrases_via_llama_router_tags():
    """Plumbing only (mocked tags). Whether real Llama emits these tags: scripts/llm_dialogue_check.py."""
    tags = {"Folks around here know me as Anna.": "[[INTRO: Anna]]",
            "Has today treated you well?": "[[DAY]]",
            "Is the thing I have on today nice?": "[[VISUAL]]"}
    a, llama = agent(FakeLlama(tags=tags))
    assert all(classify(t) is None for t in tags)                 # the rules do not know these phrases
    r = a.ask("Folks around here know me as Anna.")
    assert r["intent"] == "intro" and r["text"] in greetings("Anna", "blue", "shirt") and a.visitor_name == "Anna"
    r = a.ask("Has today treated you well?")
    assert r["intent"] == "day" and r["text"] in days("Anna") and len(llama.calls) == 2   # one call each
    r = a.ask("Is the thing I have on today nice?")
    assert r["intent"] == "visual" and "SENSOR OBSERVATIONS" in llama.prompt_text()
    assert len(llama.calls) == 4                                  # router call + visual call


def test_router_tags_are_validated():
    # Llama claims an introduction, but the visitor talks about someone else -> general, name unchanged
    assert parse_router_tag("[[INTRO: Donald]]", "Who is Donald Trump?").kind == "general"
    assert parse_router_tag("[[INTRO: Bob]]", "Hi, I'm Anna").kind == "general"   # name not in the text
    assert parse_router_tag("Berlin.", "What is the capital?") is None
    a, llama = agent(FakeLlama(tags={"Who is Donald Trump?": "[[INTRO: Donald]]"},
                               answers={"trump": "Donald Trump is an American politician and businessman."}))
    a.ask("Hi, I'm Max.")
    r = a.ask("Who is Donald Trump?")
    assert a.visitor_name == "Max" and r["text"].startswith("Donald Trump is") and "[[" not in r["text"]


def test_32_intro_followed_by_question():
    a, llama = agent(FakeLlama(answers={"capital of germany": "The capital of Germany is Berlin."}))
    r = a.ask("Hi, I'm Max. What is the capital of Germany?")
    first = r["text"].split(" The capital")[0]
    assert first in greetings("Max", "blue", "shirt") and r["text"].endswith("The capital of Germany is Berlin.")
    assert a.visitor_name == "Max" and no_camera_data(llama.prompt_text())
    r = a.ask("Hey, I'm Lena, how was your day?")
    assert a.visitor_name == "Lena" and any(r["text"].endswith(d) for d in days("Lena"))


# ------------------------------------------------------------------------------------------ 33-39 general knowledge
@pytest.mark.parametrize("perc", [BLUE_SHIRT, SUIT, None, perception([])], ids=["shirt", "suit", "no_camera", "nobody"])
def test_33_35_36_37_donald_trump_goes_to_llama_without_camera(perc):
    ans = ("Donald Trump is an American politician and businessman who served as the 45th president of the "
           "United States and became the 47th president.")
    a, llama = agent(FakeLlama(answers={"donald trump": ans}), perc=perc)
    a.ask("Hi, my name is Max.")
    r = a.ask("Who is Donald Trump?")
    assert r["text"] == ans and r["intent"] == "general" and len(llama.calls) == 1     # generated, no preset
    assert no_camera_data(llama.prompt_text()) and a.visitor_name == "Max"
    assert "one sentence, at most two short sentences" in llama.system_text()          # 34: length rule sent


def test_38_other_general_questions_use_the_short_answer_rule():
    a, llama = agent()
    for q in ("What is artificial intelligence?", "Can you explain how robots work?", "Do you like music?"):
        assert a.ask(q)["intent"] == "general"
        assert "at most two short sentences" in llama.system_text() and no_camera_data(llama.prompt_text())


def test_39_length_limit_never_cuts_presets():
    a, _ = agent(max_response_chars=20)                   # absurdly small LLM limit
    long_name = "Maximiliana"
    g = a.ask(f"Hi, my name is {long_name}.")["text"]
    assert g in greetings(long_name, "blue", "shirt")
    assert a.ask("How was your day?")["text"] in days(long_name)


def test_llm_failure_never_describes_clothes_for_general_questions():
    a = LlmAgent(MockBackend(error=LLMError("down")), CFG)
    a.update_perception(BLUE_SHIRT)
    r = a.ask("Who is Donald Trump?")
    assert not r["ok"] and "blue" not in r["text"] and "shirt" not in r["text"]


def test_no_placeholders_or_tags_spoken():
    a, _ = agent(FakeLlama(answers={"name": "My name is Packman. [[DAY]]"}))
    for q in ("What is your name?", "How was your day?", "Hi, I'm Anna.", "How was your day?"):
        t = a.ask(q)["text"]
        assert "_Name_" not in t and "{" not in t and "[[" not in t


# ------------------------------------------------------------------------------------------ lab scenario
def test_priority_lab_scenario_mocked():
    trump = "Donald Trump is an American politician and businessman who became the 47th president."
    llama = FakeLlama(answers={"donald trump": trump, "joke": "Why did the robot go on vacation? To recharge!",
                               "color is my shirt": "Your shirt is blue."})
    a, _ = agent(llama, perc=BLUE_SHIRT)
    log = []

    def say(q):
        r = a.ask(q)
        log.append((q, r["text"], r["intent"], r["visitor_name"]))
        return r

    assert say("Hi, my name is Anna.")["text"] in greetings("Anna", "blue", "shirt")
    assert say("How has your day been?")["text"] in days("Anna")
    r = say("Who is Donald Trump?")
    assert r["text"] == trump and no_camera_data(llama.prompt_text())
    r = say("What color is my shirt?")
    assert r["intent"] == "visual" and '"shirt_color": "blue"' in llama.prompt_text()
    r = say("Tell me a joke.")
    assert "shirt" not in r["text"] and no_camera_data(llama.prompt_text())
    a.update_perception(SUIT)
    assert say("Hey, I'm Max.")["text"] == SUIT_PRESET.format(name="Max")
    assert say("How was your day?")["text"] in days("Max")
    r = say("Who is Donald Trump?")
    assert r["text"] == trump and no_camera_data(llama.prompt_text()) and "classy" not in llama.prompt_text()
    assert r["visitor_name"] == "Max"
    assert say("How's your day going?")["text"] in days("Max")
    print(json.dumps(log, indent=1))
