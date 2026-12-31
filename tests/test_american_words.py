"""The words on screen are American ("check the box", "color", "canceled"). Owner, 2026-12-30: "we are not in the UK".

Names in the code and in the API (``ticked``, ``favourite``) stay as they are, and so do lists of words the app understands.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
BRITISH = re.compile(
    r"(?<![\w\-./#{$[])(?:un)?(?:tick(?:s|ed|ing)?|mum|colour(?:s|ed)?|favourites?|flavour\w*|neighbour\w*|behaviour|savoury|cancell(?:ed|ing)|labell(?:ed|ing)"
    r"|centimetres?|millilitres?|litres?|metres?|fibre|grey|aluminium|licences?|recognised?|personalised?|summarised?|organised?|glycaemic|afterwards|porridge)\b(?![\w=:([/]|\.\w)", re.I)
# Text a person reads: a comment, or a string with a space in it.
TOKEN = re.compile(r"//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`", re.S)
UNDERSTOOD = ("additives", "guidance/pattern", "guidance/hypo", "recipe_kitchen", "recipe_foods", "recipe_steps", "voice.js", "off.js", "lab_import", "mock/barcode")


def _strings(js: str):
    for m in TOKEN.finditer(js):
        text = re.sub(r"\$\{[^{}]*\}", " ", m.group(0))
        if not text.startswith("/") and re.search(r"[a-z,.] [A-Za-z]", text) and "\\b" not in text and "${" not in text:
            yield text


def test_the_screens_say_it_in_american_english():
    found = []
    for path in sorted((STATIC / "js").rglob("*.js")):
        name = path.relative_to(STATIC).as_posix()
        if "vendor" in name or any(part in name for part in UNDERSTOOD):
            continue
        for text in _strings(path.read_text("utf-8")):
            if (m := BRITISH.search(text)) and not re.search(r"\w+-\w*tick|class", text):
                found.append(f"{name}: {m.group(0)}: {text[:90]}")
    page = re.sub(r"<!--.*?-->|<[^>]*>", " ", (STATIC / "index.html").read_text("utf-8"), flags=re.S)
    found += [f"index.html: {page[max(0, m.start() - 40):m.end() + 40].strip()}" for m in BRITISH.finditer(page)]
    assert not found, "\n".join(found)


def test_the_check_finds_british_words():
    assert BRITISH.search("Tick the box") and BRITISH.search("Untick both") and BRITISH.search("The colour shows") and BRITISH.search("it was cancelled")
    assert not BRITISH.search("Check the box") and not BRITISH.search("The color shows") and not BRITISH.search("a sticky note")
