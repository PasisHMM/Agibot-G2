# Garment type from rules (no new model) and garment-aware wording (2026-12-17)

Branch: `feature/garment-rules` (from `main` `435aff3`). **Local only, not pushed.** The user asked for a new branch when it is pushed.

## Goal
Stop saying "shirt" for every garment. With what we already have (YOLO pose keypoints and pixels), recognize a few upper-garment types, and let the robot sentence, the fixed Llama greeting and the Llama answers use them.

## Rules (`g2_shirt_color/garment.py`)
| Evidence | Result |
|---|---|
| forearm (elbow → wrist, 25–70 %) is skin, upper arm (shoulder → elbow, 45–85 %) is not skin | short sleeves → **t-shirt** |
| forearm and upper arm are skin | **sleeveless top** |
| forearm is not skin (same or other fabric) | **long-sleeved top** |
| middle strip of the torso (u 0.40–0.60) differs from both side strips (ΔE ≥ 28), sides match (ΔE ≤ 16), and the clothes are not patterned | **jacket** (color named from the side strips, `inner_color` from the middle) |
| no clear evidence, both arms disagree, arm too dark, or the garment itself is skin-colored (beige / brown / orange / pink: skin test unreliable) | **top** |

- Skin uses the same YCrCb range as the existing `skin_mask` filter. Arm pixels get the same white-balance and exposure gains as the torso.
- Burst (on-demand trigger): the type is voted over the frames and needs a majority; otherwise the word is "top". The votes are logged in `burst.garment_votes`.
- Config: the `garment:` section in `configs/default.yaml` (enabled by default). `garment.enabled: false` brings back the old "shirt" wording.

## Wording changes
- `dialogue.make_sentence`: "You have a nice {color} {t-shirt | long-sleeved top | sleeveless top | top}." For a jacket it says "…nice {jacket color} jacket over a {inner} top." The unsure and unknown sentences use the garment word too. Without garment info (rules off, old results) the text stays as before ("shirt").
- Llama:
  - The fixed greeting is now `Nice to meet you {name}, You have a nice {color} {garment}!`, with the jacket color for jackets.
  - The system prompt has a new rule: use `upper_garment.type`, say "top" or "clothes" if unknown, never call every garment a shirt, and mention the inner top for jackets.
  - The context per person includes `upper_garment` (type, sleeves, open_front, garment_color, inner_color).
  - The template fallback lists "clothes: blue t-shirt, …".
- `perception.build_perception`: new `upper_garment` field per visible person. `shirt_color` is kept, so the dashboard, memory and evaluation still work.
- `compact()` keeps `garment`, so `results.jsonl` on the robot records it. `exposure_gain` per person is now kept as well.
- Docs: `configs/llm.yaml` comment, `docs/USABILITY_TEST_FULL_DEMO.md` (expected greeting), `docs/OLLAMA_LLAMA.md`, and lab guide v2 P8.6 example.

## Validation
- `pytest -q`: **167 passed, 1 skipped**. New file `tests/test_garment.py` has 13 tests:
  - synthetic people: t-shirt with light and darker skin, long sleeves in blue and white, sleeveless;
  - a beige garment never guesses sleeves;
  - open blue jacket over a white top: type, colors and sentence;
  - a plain torso is not a jacket;
  - switching the rules off restores "shirt";
  - sentence wording;
  - the burst majority vote;
  - the burst result uses the voted type;
  - perception → Llama context → fixed greeting → fallback.
- `test_logic.py`: one expected sentence changed from "red shirt" to "red top". The synthetic person there has no arm keypoints.
- Real sample photos, with the YOLO model on the laptop:
  - `zidane.jpg`: two men in dark suits → "long-sleeved top" (correct sleeves). The open suit jacket was **not** detected: the middle strip is mostly the dark tie, so it differs from the sides by only ΔE 9–12.
  - `bus.jpg`: beige clothes → "top" (skin test correctly skipped); a dark-clothed person with forearms not visible → "top".

## Limits and risks
- Untested on robot pictures. Dark, backlit frames (2026-12-16) will often give "top", because arms are too dark or have too little contrast.
- Jacket detection needs a clearly different middle strip. Suits with a tie, closed jackets and a jacket of the same color as the top are not detected. They come out as "long-sleeved top".
- A long-sleeved top under a T-shirt, rolled-up sleeves, gloves, or arms crossing the body can mislead the sleeve rule. Both arms must agree, otherwise the word is "top".
- The YCrCb skin range is a coarse heuristic. It was checked here for one light and one darker skin tone only.

## Next
- Check on the labeled robot pictures (`*_raw.png` from `--save-raw`, plan Part C3). Record the garment type next to the real garment, then tune the `garment:` thresholds in a robot profile if needed.
- Push `feature/garment-rules` as its own branch when the user says so.

## Update: skin tones (same day, after the user asked about Black people)

**Problem found.** I measured the first version on seven skin tones (very light to deepest) against black, navy, white and red torsos, in normal light and at 60 % brightness.
- The old YCrCb range (Cr 135–175, Cb 85–135) **missed** a medium tone (198, 134, 66) and the deepest tone (45, 34, 30) in normal light, and a very dark tone in dim light.
- A missed skin test made the forearm "not skin", which the first version turned into **"long-sleeved top"**. So people whose skin the test missed would have got a **wrong** word, not just a neutral one.

**Fix:**
1. **Wider skin range:** Chai & Ngan, Cr 133–173, Cb 77–127. Skin is now detected for all seven tones in normal light, and for six of seven in dim light. The deepest tone in dim light gives "unknown", which means no decision.
2. **"Long sleeves" needs positive evidence.** The forearm must match the torso fabric. A forearm of "another color" gives no vote, because it could be a sleeve or skin the test missed. The result is then "top", never a wrong word.
3. **Black or very dark clothing** (torso median V < `dark_torso_v` = 70): a "same fabric" forearm is not trusted, because dark skin and black fabric look alike. Such people get "top" instead of "long-sleeved top". The cost: a black long-sleeved top is now called "top".

**New tests:**
- 7 tones × 4 torso colors: a t-shirt is recognized for every tone.
- 7 × 4 in a dim frame (50 %): bare arms are never called "long-sleeved".
- Black long sleeves give "top".
- `pytest -q`: **224 passed, 1 skipped**.

**Remaining limits:**
- Brown, khaki, camel, pink and olive **fabrics** fall inside the skin range. They were already inside the old range for brown, khaki, pink and olive. So a sleeve in one of these colors over a torso of another color can be taken for bare skin, and the person is called "t-shirt".
- On the deepest tones in backlit frames the rule gives "top".
- The tones are synthetic RGB values. Real robot pictures of people with different skin tones are still needed (plan C3).
