"""Packman dialogue: intent recognition, visitor name, response presets (standard library only, no LLM here).

Intents
  intro      the visitor introduces themselves ("Hi, I'm Anna", "You can call me Anna")  -> greeting preset
  day        "How was your day?" and paraphrases                                         -> small-talk preset
  visual     questions about the visitor's own clothes / appearance                      -> Llama WITH camera data
  general    everything else                                                             -> Llama WITHOUT camera data

Recognition is two-stage (see llm.LlmAgent.ask):
  1. rules here: normalized text, regular expressions, a stop list for false names, fuzzy matching against
     canonical small-talk phrases (speech-to-text errors). Fast, no model call.
  2. inputs the rules do not recognize go to Llama with a short routing instruction (ROUTER_RULES): Llama
     either answers directly (general question, no extra call) or replies with a tag [[INTRO: Name]],
     [[DAY]] or [[VISUAL]] for paraphrases the rules missed. Tags are validated here (parse_router_tag).
"""
from __future__ import annotations

import difflib
import itertools
import random
import re
from dataclasses import dataclass, field

ROBOT_NAME = "Packman"

# ------------------------------------------------------------------------------------------ presets
GREETING_PRESETS = (
    "Hello, {name}, nice to meet you! My name is Packman! You have nice {color} {garment}!",
    "Hello, {name}, nice to meet you! My name is Packman! I like your {color} {garment}!",
    "Hello, {name}, nice to meet you! My name is Packman! Your {color} {garment} suits you well!",
)
SUIT_PRESET = "Hello, {name}, nice to meet you! My name is Packman! Your suit looks classy!"
GREETING_ONLY = "Hello, {name}, nice to meet you! My name is Packman!"
# visual fallbacks of the introduction (same wording as dialogue.make_sentence, the existing robot fallbacks)
STEP_CLOSER = " Please step a little closer so I can see you."
COLOR_UNSURE = " I can see you, but I can't tell the color of your {garment} reliably from here."
SEVERAL_PEOPLE = " I can see several people, so I'm not sure which one of you is {name}."

DAY_PRESETS = (
    ("It was nice, {name}, I just stood here and spoke to other visitors.",
     "It was nice, I just stood here and spoke to other visitors."),
    ("Thank you for asking, {name}! But nothing special happened today.",
     "Thank you for asking! But nothing special happened today."),
)


class PresetPicker:
    """Round-robin (default, never the same preset twice in a row) or random choice of a preset index."""

    def __init__(self, mode: str = "round_robin", seed: int | None = None):
        self.mode = mode
        self._cycles: dict[str, itertools.cycle] = {}
        self._rng = random.Random(seed)

    def pick(self, key: str, n: int) -> int:
        if self.mode == "random":
            return self._rng.randrange(n)
        if key not in self._cycles:
            self._cycles[key] = itertools.cycle(range(n))
        return next(self._cycles[key])


# ------------------------------------------------------------------------------------------ normalizing
_ASR_FIXES = [  # common speech-to-text spellings -> canonical words
    (r"\bi m\b", "i'm"), (r"\bim\b", "i'm"), (r"\bi'?am\b", "i am"), (r"\bmy names\b", "my name is"),
    (r"\bmy name's\b", "my name is"), (r"\bhows\b", "how's"), (r"\bwhats\b", "what's"), (r"\bur\b", "your"),
    (r"\byou're day\b", "your day"), (r"\byour're\b", "your"), (r"\bwanna\b", "want to"),
    (r"\bcolour\b", "color"), (r"\bt shirt\b", "t-shirt"), (r"\btshirt\b", "t-shirt"),
]


def normalize(text: str) -> str:
    """Lowercase, unify apostrophes, drop punctuation except ' and -, collapse spaces, fix common ASR forms."""
    t = (text or "").replace("’", "'").replace("`", "'").lower()
    t = re.sub(r"[^\w\s'\-]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    for pat, rep in _ASR_FIXES:
        t = re.sub(pat, rep, t)
    return t


# ------------------------------------------------------------------------------------------ names
NOT_NAMES = {
    "fine", "good", "ok", "okay", "here", "not", "so", "very", "a", "an", "the", "happy", "sorry", "great",
    "well", "back", "just", "from", "your", "going", "looking", "new", "sure", "ready", "tired", "hungry", "glad",
    "excited", "student", "doing", "wearing", "interested", "curious", "fun", "also", "still", "really", "too",
    "in", "at", "on", "with", "and", "but", "or", "to", "for", "of", "about", "afraid", "bored", "busy", "cold",
    "hot", "late", "early", "lost", "done", "free", "right", "wrong", "sad", "angry", "nervous", "scared",
    "confused", "impressed", "amazed", "thinking", "trying", "waiting", "standing", "visiting", "working",
    "studying", "learning", "asking", "talking", "speaking", "packman", "robot", "human", "person", "man",
    "woman", "boy", "girl", "teacher", "professor", "engineer", "visitor", "it", "that", "this", "there",
    "what", "who", "how", "why", "when", "where", "you", "he", "she", "they", "we", "me", "my", "is", "are",
    "was", "been", "be", "pleased", "delighted", "honored", "honoured", "nice", "hello", "hi", "hey", "fan",
    "big", "huge", "sick", "ill", "home", "out", "off", "up", "down", "all", "almost", "never", "always",
    "kidding", "joking", "serious", "alone", "together", "old", "young", "single", "married", "allergic",
}
_NAME_TOKEN = r"([A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'\-]*)"
# strong cues: the words name a name explicitly
_STRONG = re.compile(r"\b(?:my name is|you can call me|just call me|call me|i go by|i'm called|i am called)\s+"
                     + _NAME_TOKEN, re.IGNORECASE)
# weak cues: "I'm X" / "I am X" / "this is X" (X could be an adjective: needs the stop list + context checks)
_WEAK = re.compile(r"\b(?:i'm|i am|it's|it is|this is)\s+" + _NAME_TOKEN, re.IGNORECASE)
# someone else's name: never the visitor's own introduction
_OTHER_PERSON = re.compile(r"\b(?:friend|friend's|brother|sister|mother|father|mom|dad|wife|husband|son|daughter|"
                           r"colleague|boss|someone|somebody|anyone|anybody|his|her|their|your)\b[\w\s']{0,12}"
                           r"\b(?:name is|named|called)\b", re.IGNORECASE)
_PREDICATE_NEXT = {"to", "in", "at", "with", "about", "for", "of", "by", "that", "because", "very", "so", "a",
                   "an", "the", "not", "really", "going", "being", "too"}


def _clean_name(word: str) -> str | None:
    w = word.strip("'-")
    if not w or w.lower() in NOT_NAMES or len(w) < 2 or not w[0].isalpha():
        return None
    if len(w) > 4 and w.lower().endswith("ing"):        # "I'm visiting", "I'm running" -> not a name
        return None
    if w.isupper():                                      # "HELLO I AM ANNA" (speech-to-text in capitals)
        w = w.lower()
    return w[:1].upper() + w[1:]


def _with_surname(text: str, end: int, first: str) -> str:
    """'I'm Anna Schmidt' -> 'Anna Schmidt' (only if the second word is capitalized in the original)."""
    m = re.match(r"\s+([A-ZÀ-ÖØ-Þ][a-zß-öø-ÿ'\-]+)(?=\s*(?:[,.!?;:]|$|and\b|from\b|nice\b))", text[end:])
    if m and m.group(1).lower() not in NOT_NAMES:
        return f"{first} {m.group(1)}"
    return first


def extract_introduction(text: str) -> tuple[str | None, str]:
    """(visitor name, the text after the introduction) or (None, ""). Rules only, no LLM."""
    if not text or _OTHER_PERSON.search(text):
        return None, ""
    raw = text.replace("’", "'")
    raw = re.sub(r"\b[Ii] m\b", "I'm", raw)
    raw = re.sub(r"\b[Ii]m\b", "I'm", raw)
    raw = re.sub(r"\b[Mm]y name's\b", "my name is", raw)
    raw = re.sub(r"\b[Mm]y names\b", "my name is", raw)
    m = _STRONG.search(raw)
    if m:
        n = _clean_name(m.group(1))
        if n:
            full = _with_surname(raw, m.end(), n)
            return full, raw[m.end() + len(full) - len(n):]
    for m in _WEAK.finditer(raw):
        n = _clean_name(m.group(1))
        if not n:
            continue
        rest = raw[m.end():].lstrip()
        nxt = re.match(r"([A-Za-z']+)", rest)
        if nxt and not rest.startswith((",", ".", "!", "?", ";", ":")) and nxt.group(1).lower() in _PREDICATE_NEXT:
            continue                                        # "I'm Interested in robots" style predicates
        if m.group(0).lower().startswith(("it", "this")) and not re.search(r"\b(hello|hi|hey|here|good (?:morning|afternoon|evening))\b", raw,
                                                                          re.I):
            continue                                        # "this is X" only as a greeting ("hi, this is Max")
        full = _with_surname(raw, m.end(), n)
        return full, raw[m.end() + len(full) - len(n):]
    return None, ""


# ------------------------------------------------------------------------------------------ small talk: day
_DAY_RE = [
    r"\bhow (?:was|is|has|'s|s|did|has been)? ?(?:your|you) day\b",
    r"\bhow(?:'s| is| has| was)? your day (?:been|going|so far|today)?\b",
    r"\bhow did (?:your|the) day go\b",
    r"\bdid you have a (?:good|nice|great|fine|busy|long) day\b",
    r"\bhow are things(?: going)?(?: for you)? today\b",
    r"\bhow (?:has|was|is) (?:today|this day) (?:been|going)?(?: for you)?\b",
    r"\bhow(?:'s| is) it going today\b",
    r"\bhad a (?:good|nice|great) day\b",
]
_DAY_CANON = ["how was your day", "how has your day been", "how is your day going", "how's your day going",
              "did you have a good day", "how are things going today", "how has your day been so far",
              "how was your day packman"]


def is_day_question(norm: str) -> bool:
    if any(re.search(p, norm) for p in _DAY_RE):
        return True
    # speech-to-text errors: fuzzy match of the short question against the canonical phrases
    core = re.sub(r"^(?:so|and|well|hey|hi|hello|packman|okay|ok)\s+", "", norm)
    core = re.sub(r"\s+(?:packman|today)$", "", core)
    if "day" not in core.split() and not re.search(r"\bd[ae]y\b", core):
        return False
    return max(difflib.SequenceMatcher(None, core, c).ratio() for c in _DAY_CANON) >= 0.8


# ------------------------------------------------------------------------------------------ visual questions
_GARMENTS = (r"(?:shirt|t-shirt|top|jacket|coat|sweater|hoodie|pullover|jumper|blouse|suit|outfit|clothes|clothing|"
             r"dress|vest|cardigan|sweatshirt|polo|tie|look)")
_VISUAL_RE = [
    rf"\bmy {_GARMENTS}s?\b",                                             # "what color is my shirt", "my outfit"
    r"\b(?:am i|i am|i'm|do i have|have i got)\b.{0,20}\b(?:wearing|dressed|have on|got on)\b",
    r"\bwhat (?:clothes|clothing) (?:do i|am i)\b",
    r"\bwhat (?:am i|i'm|i am) wearing\b",
    r"\bhow do i look\b",
    r"\b(?:can|do) you see me\b",
    r"\bwhat do i look like\b",
    r"\bdescribe (?:me|my (?:clothes|outfit|look))\b",
    r"\bwhat colou?r (?:am i wearing|are my clothes|is my)\b",
    r"\bi'm wearing\b|\bi am wearing\b",
]


def is_visual_question(norm: str) -> bool:
    """The visitor asks about their own clothes / appearance (needs the camera). Words like 'shirt' alone are
    not enough: 'How are shirts manufactured?' is a general question."""
    return any(re.search(p, norm) for p in _VISUAL_RE)


# ------------------------------------------------------------------------------------------ routing
@dataclass
class Intent:
    kind: str                       # intro | day | visual | general
    name: str | None = None         # intro: the new visitor name
    rest: str = ""                  # intro: text after the introduction ("Hi, I'm Max. What's 2+2?")
    source: str = "rules"           # rules | llm
    extra: dict = field(default_factory=dict)


def classify(text: str) -> Intent | None:
    """Rules only. None = the rules are not sure -> Llama routes it (general answer or a tag)."""
    norm = normalize(text)
    if not norm:
        return Intent("general")
    name, rest = extract_introduction(text)
    if name:
        rest = rest.strip(" ,.!;:-")
        rest = re.sub(r"^(?:and\s+)?(?:nice|pleased|glad|happy) to meet you[\s,.!]*", "", rest, flags=re.I).strip()
        return Intent("intro", name=name, rest=rest)
    if is_day_question(norm):
        return Intent("day")
    if is_visual_question(norm):
        return Intent("visual")
    return None


# Llama routing instruction for inputs the rules did not recognize (no extra model call for general questions)
ROUTER_RULES = """Before you answer, decide what the visitor's message is:
- If the visitor introduces themselves with their own name, reply with exactly [[INTRO: <their name>]] and nothing else.
- If the visitor asks how your day was or is going, reply with exactly [[DAY]] and nothing else.
- If the visitor asks about their own clothes, outfit or appearance (something only your camera could tell),
  reply with exactly [[VISUAL]] and nothing else.
- Otherwise answer the message directly. Never output these tags for anything else."""
_TAG_RE = re.compile(r"\[\[\s*(INTRO|DAY|VISUAL)\s*(?::\s*([^\]]*))?\]\]", re.IGNORECASE)
_FIRST_PERSON = re.compile(r"\b(?:i|i'm|im|me|my|myself|mine)\b", re.IGNORECASE)


def parse_router_tag(llm_text: str, user_text: str) -> Intent | None:
    """Intent from a Llama routing tag, validated. None = no (valid) tag: the text is a normal answer."""
    m = _TAG_RE.search(llm_text or "")
    if not m:
        return None
    kind = m.group(1).lower()
    if kind == "intro":
        name = _clean_name(((m.group(2) or "").strip().split() or [""])[0])
        # the name must really be in the visitor's words, said about themselves ("Who is Donald Trump?" never)
        if (not name or not re.search(rf"\b{re.escape(name)}\b", user_text, re.IGNORECASE)
                or not _FIRST_PERSON.search(user_text) or _OTHER_PERSON.search(user_text)):
            return Intent("general", source="llm", extra={"rejected_tag": m.group(0)})
        return Intent("intro", name=name, source="llm")
    return Intent(kind, source="llm")


def strip_tags(text: str) -> str:
    return re.sub(r"\s{2,}", " ", _TAG_RE.sub("", text or "")).strip()


# ------------------------------------------------------------------------------------------ preset texts
def _target(context: dict) -> tuple[dict | None, str]:
    """(target person, why not) from the visual context (llm.build_context)."""
    if context.get("observation_status") != "current":
        return None, "no_observation"
    people = context.get("currently_visible_people") or []
    if not people:
        return None, "nobody"
    if len(people) == 1:
        return people[0], ""
    p = next((q for q in people if q.get("selected_target")), None)
    return (p, "") if p is not None else (None, "several")


def greeting_text(name: str, context: dict, pick: PresetPicker) -> tuple[str, dict]:
    """Introduction answer: compliment presets / suit preset / the existing visual fallbacks."""
    p, why = _target(context)
    base = GREETING_ONLY.format(name=name)
    if p is None:
        if why == "several":
            return base + SEVERAL_PEOPLE.format(name=name), {"preset": "several_people"}
        return base, {"preset": "greeting_only", "reason": why}        # no camera / nobody: no invented clothes
    if p.get("note"):                                                     # torso not visible / too small
        return base + STEP_CLOSER, {"preset": "step_closer"}
    g = p.get("upper_garment") or {}
    garment = (g.get("type") or "shirt").strip()       # no garment rules -> the earlier word "shirt"
    if garment.lower() == "suit":
        return SUIT_PRESET.format(name=name), {"preset": "suit"}
    color = g.get("garment_color") if garment == "jacket" and g.get("garment_color") else p.get("shirt_color")
    if not color or str(color).lower() in ("unknown", "none", "multicolor / pattern"):
        return base + COLOR_UNSURE.format(garment=garment), {"preset": "color_unsure"}
    i = pick.pick("greeting", len(GREETING_PRESETS))
    return GREETING_PRESETS[i].format(name=name, color=color, garment=garment), {"preset": f"greeting_{i}"}


def day_text(name: str | None, pick: PresetPicker) -> tuple[str, dict]:
    i = pick.pick("day", len(DAY_PRESETS))
    with_name, without = DAY_PRESETS[i]
    return (with_name.format(name=name) if name else without), {"preset": f"day_{i}"}
