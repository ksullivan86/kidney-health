"""Reading a recipe: schema.org ``Recipe`` data, ingredient lines, search words and amounts (design note 30 §3). Pure.

* :func:`ld_json_blocks`: the ``<script type="application/ld+json">`` blocks of a page, read with the standard library's
  ``html.parser`` (nothing on the page runs). Its twin ``ldJsonBlocks`` is used by the iPhone app, which reads a page itself.
* :func:`find_recipe`: the first ``Recipe`` in those blocks (a plain object, an array, an ``@graph`` or a ``mainEntity``).
* :func:`recipe_from_jsonld`: its name, the servings it makes, its steps (within the saved-meal limits) and its ingredient lines.
  The page's own ``nutrition`` is ignored (it rarely lists potassium or phosphorus).
* :func:`parse_line`: one ingredient line → amount, unit, food words and the note after a comma.
* :func:`search_terms`: the food words → the searches to try, best first.
* :func:`recipe_servings`: an amount and unit → servings of one food, only where the food's serving allows it; else ``None``.
* :func:`lines_of_text`: pasted ingredients → lines (headings such as "For the sauce:" left out).

Every function has a JavaScript twin, ``app/static/js/engine/recipe_import.js``, pinned by ``tests/data/lists_recipes_vectors.json``
and ``tests/data/recipe_page_vectors.json`` (their ``gen_*.py``).
"""
from __future__ import annotations

import html
import json
import math
import re
import unicodedata
from html.parser import HTMLParser
from typing import Any

MAX_LINES = 60  # ingredient lines read from a page or a paste
MAX_LINE_CHARS = 300
MAX_NAME_CHARS = 200  # a saved meal's name (app/models.py)
MAX_STEPS = 20  # the saved-meal limits (app/models.py MAX_RECIPE_STEPS, MAX_RECIPE_STEP_CHARS)
MAX_STEP_CHARS = 500
MAX_TEXT_CHARS = 4000  # one text value read from the page, before cleaning
MAX_DEPTH = 6
MAX_SERVINGS_MADE = 100
MAX_BLOCKS = 20
MAX_BLOCK_CHARS = 1_048_576

# --------------------------------------------------------------------------- #
# Text
# --------------------------------------------------------------------------- #

_TAG = re.compile(r"<[^<>]*>")  # [^<>] keeps it linear on text full of "<"
_SPACE = re.compile(r"\s+")
_SPACE_BEFORE_MARK = re.compile(r" ([.,;:!?)])")
_CONTROL = re.compile(r"[\u0000-\u001f\u007f-\u009f\ud800-\udfff]")  # and half an emoji: it cannot be sent or stored
_HIDDEN = re.compile(r"[\u200b-\u200f\u2060-\u2064\ufeff]")  # zero-width characters some sites put in their lines


def text_of(value: Any) -> str:
    """Plain text of a page value: tags and entities removed, spaces collapsed. Not a string → empty."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    text = str(value)[:MAX_TEXT_CHARS]
    text = html.unescape(_TAG.sub(" ", text))
    text = _CONTROL.sub(" ", text)
    return _SPACE_BEFORE_MARK.sub(r"\1", _SPACE.sub(" ", text)).strip()


# --------------------------------------------------------------------------- #
# The page
# --------------------------------------------------------------------------- #


class _LdJson(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self._buf: list[str] | None = None
        self._size = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "script" or len(self.blocks) >= MAX_BLOCKS:
            return
        kind = next((v or "" for k, v in attrs if k == "type"), "")
        if kind.split(";", 1)[0].strip().lower() == "application/ld+json":
            self._buf, self._size = [], 0

    def handle_data(self, data: str) -> None:
        if self._buf is not None and self._size <= MAX_BLOCK_CHARS:
            self._buf.append(data)
            self._size += len(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._buf is not None:
            if self._size <= MAX_BLOCK_CHARS:
                self.blocks.append("".join(self._buf))
            self._buf = None


def ld_json_blocks(page: str) -> list[Any]:
    """The JSON values of the page's ``application/ld+json`` scripts; a block that is not JSON is skipped."""
    parser = _LdJson()
    try:
        parser.feed(page)
        parser.close()
    except Exception:  # html.parser is lenient; anything it still refuses means no recipe
        pass
    out: list[Any] = []
    for block in parser.blocks:
        try:
            out.append(json.loads(block.strip()))
        except (ValueError, RecursionError):
            continue
    return out


def is_recipe(node: Any) -> bool:
    kind = node.get("@type") if isinstance(node, dict) else None
    kinds = kind if isinstance(kind, list) else [kind]
    return any(isinstance(k, str) and k.rsplit("/", 1)[-1].rsplit(":", 1)[-1] == "Recipe" for k in kinds)


def find_recipe(node: Any, depth: int = 0) -> dict[str, Any] | None:
    """The first ``Recipe`` object in ``node`` (depth-first: the object, its ``@graph``, its ``mainEntity``, list items)."""
    if depth > MAX_DEPTH:
        return None
    if isinstance(node, list):
        for item in node[:200]:
            found = find_recipe(item, depth + 1)
            if found is not None:
                return found
        return None
    if not isinstance(node, dict):
        return None
    if is_recipe(node):
        return node
    for key in ("@graph", "mainEntity"):
        if key in node:
            found = find_recipe(node[key], depth + 1)
            if found is not None:
                return found
    return None


_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def yield_of(value: Any) -> float | None:
    """How many servings: the first number in ``recipeYield`` ("4 servings", ["4", "4 servings"], 6), 0 < n <= 100."""
    if isinstance(value, list):
        for item in value[:10]:
            got = yield_of(item)
            if got is not None:
                return got
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError:  # an integer of hundreds of digits; the JavaScript twin reads it as Infinity
            return None
    elif isinstance(value, str):
        match = _NUMBER.search(value[:200])
        if not match:
            return None
        number = float(match.group(0))
    else:
        return None
    if not math.isfinite(number) or not 0 < number <= MAX_SERVINGS_MADE:
        return None
    return number


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def split_step(text: str) -> list[str]:
    """A step of at most :data:`MAX_STEP_CHARS`, or several: split at sentence ends, a sentence that is still too long at a space."""
    if len(text) <= MAX_STEP_CHARS:
        return [text]
    out: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(text):
        while len(sentence) > MAX_STEP_CHARS:
            cut = sentence.rfind(" ", 0, MAX_STEP_CHARS + 1)
            cut = cut if cut > 0 else MAX_STEP_CHARS
            if current:
                out.append(current)
                current = ""
            out.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) <= MAX_STEP_CHARS:
            current = f"{current} {sentence}"
        else:
            if current:
                out.append(current)
            current = sentence
    if current:
        out.append(current)
    return [s for s in out if s]


def _step_texts(node: Any, depth: int, out: list[str]) -> None:
    if depth > MAX_DEPTH or len(out) > 200:
        return
    if isinstance(node, str):
        for part in node.split("\n"):
            text = text_of(part)
            if text:
                out.append(text)
        return
    if isinstance(node, list):
        for item in node[:200]:
            _step_texts(item, depth + 1, out)
        return
    if not isinstance(node, dict):
        return
    if "itemListElement" in node:  # HowToSection (or an ItemList of steps)
        _step_texts(node["itemListElement"], depth + 1, out)
        return
    text = text_of(node.get("text")) or text_of(node.get("name"))
    if text:
        out.append(text)


def steps_of(value: Any) -> tuple[list[str], bool]:
    """``(steps, cut)``: the instructions as at most 20 steps of at most 500 characters; ``cut`` when some were left out."""
    texts: list[str] = []
    _step_texts(value, 0, texts)
    steps: list[str] = []
    for text in texts:
        steps.extend(split_step(text))
    return steps[:MAX_STEPS], len(steps) > MAX_STEPS


def ingredient_lines(value: Any) -> tuple[list[str], bool]:
    """``(lines, cut)``: the ingredient lines as plain text, at most :data:`MAX_LINES` of :data:`MAX_LINE_CHARS`."""
    items = value if isinstance(value, list) else [value] if isinstance(value, str) else []
    lines: list[str] = []
    for item in items[:500]:
        text = text_of(item)
        if text and not is_page_code(text):
            lines.append(text[:MAX_LINE_CHARS])
    return lines[:MAX_LINES], len(lines) > MAX_LINES


_PAGE_CODE = re.compile(r"mso-|^/\*|\*/$|^\{|\}$|^(?:font|margin|padding)(?:-[a-z]+)*:|^(?:false|true|null|undefined)$", re.IGNORECASE)


def is_page_code(line: str) -> bool:
    """A bit of the page's own styling that ended up in its ingredient list."""
    return _PAGE_CODE.search(line) is not None


def is_heading(line: str) -> bool:
    """"For the sauce:" is a heading, not an ingredient."""
    return line.endswith(":") and not any(ch in "0123456789" for ch in line)


def lines_of_text(text: str) -> tuple[list[str], bool]:
    """``(lines, cut)``: pasted ingredients, one a line; empty lines and headings left out; at most :data:`MAX_LINES`."""
    lines = [normalise_line(raw)[:MAX_LINE_CHARS] for raw in (text or "").split("\n")]
    lines = [line for line in lines if line and not is_heading(line)]
    return lines[:MAX_LINES], len(lines) > MAX_LINES


def recipe_from_jsonld(recipe: dict[str, Any]) -> dict[str, Any]:
    """What the app keeps of a schema.org ``Recipe``: name, servings made, steps and ingredient lines."""
    name = text_of(recipe.get("name"))[:MAX_NAME_CHARS].strip() or None
    raw_lines = recipe.get("recipeIngredient")
    if raw_lines is None:
        raw_lines = recipe.get("ingredients")
    lines, lines_cut = ingredient_lines(raw_lines)
    steps, steps_cut = steps_of(recipe.get("recipeInstructions"))
    return {"name": name, "servings_made": yield_of(recipe.get("recipeYield")), "steps": steps, "steps_cut": steps_cut,
            "lines": lines, "lines_cut": lines_cut}


_TRACKING = re.compile(r"^(?:utm_[a-z_]+|fbclid|gclid|msclkid|igshid|mc_cid|mc_eid|_hsenc|_hsmi|lctg|lr_input|bvee|ueid)$", re.IGNORECASE)
_NEWSLETTER = re.compile(r"[?&](?:lctg|lr_input|bvee)=", re.IGNORECASE)


def plain_link(url: str) -> str:
    """A recipe page's link without what a newsletter or an advert added to follow the reader: that part can name the person."""
    head, mark, rest = url.partition("?")
    if not mark:
        return url
    query, hash_, fragment = rest.partition("#")
    mail = _NEWSLETTER.search(url) is not None
    kept = [part for part in query.split("&")
            if not _TRACKING.match(part.partition("=")[0]) and not (mail and part.partition("=")[0].lower() in ("hid", "did"))]
    return head + ("?" + "&".join(kept) if kept else "") + hash_ + fragment


# --------------------------------------------------------------------------- #
# Ingredient lines
# --------------------------------------------------------------------------- #

FRACTION_CHARS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5", "⅖": "2/5", "⅗": "3/5", "⅘": "4/5",
                  "⅙": "1/6", "⅚": "5/6", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8"}
_FRACTION_RE = re.compile(r"([0-9]?)([" + "".join(FRACTION_CHARS) + r"])")
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                "eleven": 11, "twelve": 12, "half": 0.5}
ARTICLE_WORDS = ("a", "an")  # "a pinch": 1, only before a unit
# Canonical unit → the words that name it (longest first when matching).
UNITS: dict[str, tuple[str, ...]] = {
    "fl_oz": ("fluid ounces", "fluid ounce", "fl. oz", "fl oz", "floz"),
    "g": ("grams", "gram", "gms", "gm", "gr", "g"),
    "kg": ("kilograms", "kilogram", "kilos", "kilo", "kgs", "kg"),
    "oz": ("ounces", "ounce", "ozs", "oz"),
    "lb": ("pounds", "pound", "lbs", "lb"),
    "ml": ("millilitres", "milliliters", "millilitre", "milliliter", "mls", "ml"),
    "l": ("litres", "liters", "litre", "liter", "l"),
    "cup": ("cups", "cup", "c"),
    "tbsp": ("tablespoons", "tablespoon", "tablespoos", "tableaspoons", "tableaspoon", "tbsps", "tbsp", "tbs", "tbl", "tb"),
    "tsp": ("teaspoons", "teaspoon", "teasoons", "teasoon", "tsps", "tsp", "ts"),
    "pinch": ("pinches", "pinch"),
    "dash": ("dashes", "dash"),
    "clove": ("cloves", "clove"),
    "slice": ("slices", "slice"),
    "piece": ("pieces", "piece"),
    "can": ("cans", "can", "tins", "tin"),
}
_UNIT_WORDS = sorted(((w, u) for u, ws in UNITS.items() for w in ws), key=lambda p: (-len(p[0]), p[0]))
CONTAINERS = ("cans", "can", "tins", "tin", "packages", "package", "pkgs", "pkg", "jars", "jar", "bags", "bag", "boxes", "box",
              "cartons", "carton", "bottles", "bottle", "packets", "packet", "containers", "container")
MASS_G = {"g": 1.0, "kg": 1000.0, "oz": 28.349523125, "lb": 453.59237}
VOLUME_ML = {"ml": 1.0, "l": 1000.0, "cup": 236.5882365, "tbsp": 14.78676478125, "tsp": 4.92892159375, "fl_oz": 29.5735295625}
COUNT_UNITS = ("piece", "slice", "clove", "can")

_NUM = r"[0-9]{1,3}(?:,[0-9]{3})+(?![0-9])|[0-9]+(?:\.[0-9]+|,[0-9]{1,2}(?![0-9]))?"  # "1,000", "1.5", "1,5"
_THOUSANDS = re.compile(r"[0-9]{1,3}(?:,[0-9]{3})+")
_QTY = re.compile(r"(?:([0-9]+)(?:\s+(?:and|&)\s+|\s+|-(?=[0-9]\s?/))([0-9]+)\s*/\s*([0-9]+)|([0-9]+)\s*/\s*([0-9]+)|(" + _NUM + r"))")
_RANGE_WORDS = ("- to ", "-to-", "- or ", "-", "–", "—", "to", "or")
_LETTERS = re.compile(r"[A-Za-z]+")
_PARENS = re.compile(r"\([^()]*\)")  # [^()] keeps it linear on text full of "("


def no_brackets(text: str) -> str:
    """``text`` without what stands in brackets, also in brackets inside brackets."""
    for _ in range(3):
        text = _PARENS.sub(" ", text)
    return text


def _range_end(rest: str) -> int | None:
    """Where the second number of a range starts ("2 to 3", "2-3"), or ``None``. Written without a regex so a line full of
    spaces cannot make it slow."""
    s = rest.lstrip()
    start = len(rest) - len(s)
    for sep in _RANGE_WORDS:
        if s.startswith(sep):
            after = s[len(sep):]
            tail = after.lstrip()
            if tail[:1] in "0123456789" and tail[:1]:
                return start + len(sep) + len(after) - len(tail)
    return None


def _leading_word(text: str) -> tuple[str, int] | None:
    """``(word, end)`` for ASCII letters at the start of ``text`` followed by a word break, ``end`` past the spaces after it."""
    match = _LETTERS.match(text)
    if match is None:
        return None
    end = match.end()
    if end < len(text) and (text[end].isalnum() or text[end] == "_"):
        return None  # no word break after the letters
    after = text[end:]
    return match.group(0), end + len(after) - len(after.lstrip())
_BULLET = re.compile(r"^[\s\-*•▢□☐·]+")


_LONG_DECIMAL = re.compile(r"(?<![\d.,])(\d{1,4})\.(\d{5,})(?![\d.,])")
_NEAR = ((1 / 8, "1/8"), (1 / 6, "1/6"), (1 / 4, "1/4"), (1 / 3, "1/3"), (3 / 8, "3/8"), (1 / 2, "1/2"), (5 / 8, "5/8"), (2 / 3, "2/3"),
         (3 / 4, "3/4"), (5 / 6, "5/6"), (7 / 8, "7/8"))


def _short_number(match: re.Match[str]) -> str:
    """Some pages write 1 1/3 as 1.3333333730698: the nearest cooking fraction, else three decimals."""
    whole = int(match.group(1))
    part = float(f"0.{match.group(2)}")
    for value, words in _NEAR:
        if abs(part - value) < 0.004:
            return f"{whole} {words}" if whole else words
    return f"{whole}.{match.group(2)[:3]}"


_OPEN_TWICE = re.compile(r"\( ?\(")
_COUNT_IN_BRACKETS = re.compile(r"^\(([0-9]{1,2})\) ?(?=[0-9A-Za-z])")  # "(2) 15-ounce cans"
_LOOSE_HYPHEN = re.compile(r"^([0-9][0-9./ ]*)- (?=(?:ounces?|oz|lbs?|pounds?|cups?|inch)\b)", re.IGNORECASE)  # "28- ounce can"
_GLUED_STOP = re.compile(r"^([0-9][0-9./ ]*(?:oz|lbs?|tbsp|tsp)\.)(?=[a-z])", re.IGNORECASE)  # "14 oz.crushed tomatoes"


def one_pair(text: str) -> str:
    """Some pages put every note in two pairs of brackets: ``((low sodium (or not)))`` → ``(low sodium (or not))``."""
    for _ in range(6):
        found = _OPEN_TWICE.search(text)
        if found is None:
            return text
        depth, end = 2, len(text)
        for i in range(found.end(), len(text)):
            depth += (text[i] == "(") - (text[i] == ")")
            if depth == 0:
                end = i
                break
        inside = text[found.end():end].rstrip()
        if end < len(text) and not inside.endswith(")"):  # "((a) b)": two notes, not one in two pairs
            return text
        text = f"{text[:found.start()]}({inside}{text[end + 1:]}"
    return text


_NUMBERED = re.compile(r"^[0-9]{1,2}\. (?=[A-Z][a-z])")  # "3. Cherries" of a numbered list is not three cherries
_OR_SO = re.compile(r"^([0-9]+)[- ]or[- ]so ", re.IGNORECASE)


def normalise_line(raw: str) -> str:
    """A line with its bullet gone, fractions as ``1/2`` (``1½`` → ``1 1/2``), the fraction slash as ``/``, spaces collapsed."""
    text = _SPACE.sub(" ", _CONTROL.sub(" ", _HIDDEN.sub("", raw or ""))).strip()
    text = _BULLET.sub("", text)
    text = _OR_SO.sub(r"\1 ", _NUMBERED.sub("", text))
    text = _LONG_DECIMAL.sub(_short_number, text)
    text = _FRACTION_RE.sub(lambda m: (m.group(1) + " " if m.group(1) else "") + FRACTION_CHARS[m.group(2)], text)
    text = _GLUED_STOP.sub(r"\1 ", _LOOSE_HYPHEN.sub(r"\1-", _COUNT_IN_BRACKETS.sub(r"\1 ", one_pair(text))))
    return _SPACE.sub(" ", text.replace("⁄", "/").replace("(s)", "s")).strip()


def _number(match: re.Match[str]) -> float | None:
    if match.group(1) is not None:
        den = int(match.group(3))
        return int(match.group(1)) + int(match.group(2)) / den if den else None
    if match.group(4) is not None:
        den = int(match.group(5))
        return int(match.group(4)) / den if den else None
    raw = match.group(6)
    return float(raw.replace(",", "") if _THOUSANDS.fullmatch(raw) else raw.replace(",", "."))


_GLUED = re.compile(r"^(teaspoons?|tablespoons?|tbsp|cups?(?!cakes?|boards?|s\b))(?=[a-z])", re.IGNORECASE)


def take_quantity(text: str) -> tuple[float | None, str]:
    """``(number, rest)`` for a number at the start of ``text`` (a range keeps its first number); ``(None, text)`` otherwise."""
    match = _QTY.match(text)
    if match is None:
        return None, text
    value = _number(match)
    rest = text[match.end():]
    ranged = _range_end(rest)
    if ranged is not None:
        second = _QTY.match(rest[ranged:])
        if second is not None:
            rest = rest[ranged + second.end():]
    return value, rest.lstrip()


def take_unit(text: str) -> tuple[str | None, str]:
    """``(unit, rest)`` for a unit word at the start of ``text`` (an optional full stop and "of" after it)."""
    low = text.lower()
    for word, unit in _UNIT_WORDS:
        if low.startswith(word):
            after = low[len(word):]
            if after.startswith(".") or after.startswith("+ "):  # "1 tsp+ chilli flakes"
                after = after[1:]
            if after == "" or after[0] in " ,;)/*":
                rest = text[len(text) - len(after):].lstrip()
                if rest.lower().startswith("of "):
                    rest = rest[3:].lstrip()
                return unit, rest.lstrip("* ")
    match = _GLUED.match(text)  # "1 teaspoonvanilla": the page lost the space
    if match:
        return take_unit(match.group(1))[0], text[match.end():]
    return None, text


_HALF_OF = re.compile(r"^(?:of )?(?:an?|one) ", re.IGNORECASE)  # "half of a red onion"


def _word_number(text: str) -> tuple[float | None, str, bool]:
    found = _leading_word(text)
    if found is None:
        return None, text, False
    word, end = found[0].lower(), found[1]
    if word in NUMBER_WORDS:
        rest = text[end:]
        return float(NUMBER_WORDS[word]), _HALF_OF.sub("", rest) if word == "half" else rest, False
    if word in ARTICLE_WORDS:
        return 1.0, text[end:], True
    return None, text, False


def _package(text: str) -> tuple[float, str, str] | None:
    """``(size, unit, rest)`` for a package size before a container: ``(14.5 oz) can …`` or ``15-ounce cans …``."""
    match = _PARENS.match(text)
    inner, rest = (match.group(0)[1:-1].strip(), text[match.end():].lstrip()) if match else (text, "")
    size, after = take_quantity(inner)
    if size is None:
        return None
    after = after[1:].lstrip() if after[:1] in ("-", "–") else after
    unit, after = take_unit(after)
    if unit is None or (unit not in MASS_G and unit not in VOLUME_ML):
        return None
    if after.startswith("/"):  # "400 g / 14 oz can": the second size says the same
        again, tail = take_quantity(after[1:].lstrip())
        other, tail = _unit_of(tail) if again is not None else (None, tail)
        if other in MASS_G or other in VOLUME_ML:
            after = tail
    if match is None:
        rest = after
    elif after.strip().lower() in CONTAINERS:  # "2 (15-ounce cans) white beans"
        return size, unit, rest
    elif after.strip():
        return None
    word = _leading_word(rest)
    if word is None or word[0].lower() not in CONTAINERS:
        return (size, unit, rest) if match is None and rest else None  # "2 16 oz mushrooms"
    return size, unit, rest[word[1]:]


_LABEL = re.compile(r"^(?:optional\b[^:0-9]{0,30}|for (?:the )?[^:0-9]{1,30}|(?:garnish|toppings?|to serve)):\s*(?=\S)", re.IGNORECASE)
_EXTRA = re.compile(r"optional|garnish|topping|to serve|for (?:serving|garnish|topping)", re.IGNORECASE)
_AMOUNT_LAST = re.compile(r"^([^0-9:,()]{2,60}):\s*([0-9].*)$")
_ABOUT_FIRST = re.compile(r"^(?:(?:info|up to|about|approx(?:imately|\.)?|around|roughly|~|scant|heaping|heaped|generous|a generous|a scant|a heaping|a heaped)\s*)(?=[0-9])", re.IGNORECASE)
_HEAPED = re.compile(r"^(?:level|heaping|heaped|scant|generous|rounded|packed|large|small|big|full)\s+", re.IGNORECASE)
_SPOON = re.compile(r"^([Tt])\.?(?=\s)")  # "2 T butter" is tablespoons, "1 t salt" teaspoons
_TIMES = re.compile(r"^(?:[x×*]|,)\s*(?=[0-9])", re.IGNORECASE)
_AMOUNT_IN_NOTE = re.compile(r"^([^0-9,()]{2,60}),\s*([0-9][0-9./ ]*\s?(?:g|kg|oz|ounces?|lbs?|pounds?|ml|cups?|tbsp|tsp|tablespoons?|teaspoons?))$", re.IGNORECASE)


def _amount_first(text: str) -> str:
    """"Optional: 1 tsp sugar" → "1 tsp sugar", and "green cabbage: 500 g, minced" → "500 g green cabbage, minced"."""
    label = _LABEL.match(text)
    if label:
        text = text[label.end():]
        if text[:1] not in "0123456789" and _EXTRA.match(label.group(0)):  # "Optional toppings: cilantro": keep that it is up to the cook
            text = f"{text} (optional)"
    text = _ABOUT_FIRST.sub("", text)
    match = _AMOUNT_LAST.match(text)
    if match is None:
        match = _AMOUNT_IN_NOTE.match(text)
        return f"{match.group(2)} {match.group(1).strip()}" if match else text
    amount, comma, note = match.group(2).partition(",")
    return f"{amount.strip()} {match.group(1).strip()}{comma}{note}"


def _unit_of(rest: str) -> tuple[str | None, str]:
    """:func:`take_unit`, also for "heaping cup", "-ounce" and a cook's "T" and "t"."""
    spoon = _SPOON.match(rest)
    if spoon:
        return ("tbsp" if spoon.group(1) == "T" else "tsp"), rest[spoon.end():].lstrip()
    unit, after = take_unit(rest)
    if unit is None:
        skip = _HEAPED.match(rest)
        start = skip.end() if skip else 1 if rest[:1] in ("-", "–") else 0
        if start:
            other, tail = take_unit(rest[start:])
            if other in VOLUME_ML or (other in MASS_G and not skip):
                return other, tail
    return unit, after


def _first_comma(text: str) -> tuple[str, str, str]:
    """``str.partition`` at the first comma that is not inside brackets ("wine (sherry, mirin or sake), warm")."""
    depth = 0
    for i, ch in enumerate(text):
        if ch == "(" and ")" in text[i:]:
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and not depth:
            return text[:i], ",", text[i + 1:]
    return text, "", ""


def parse_line(raw: str) -> dict[str, Any]:
    """One ingredient line → ``{text, amount, unit, food_text, note}``. ``amount`` is ``None`` when the line has no number."""
    text = _amount_first(normalise_line(raw)[:MAX_LINE_CHARS])
    amount, rest = take_quantity(text)
    article = False
    if amount is None:
        amount, rest, article = _word_number(text)
    unit: str | None = None
    if amount is not None:
        times = _TIMES.match(rest)  # "2 x 400 g cans"
        package = _package(rest[times.end():] if times else rest)
        if package is not None:
            size, unit, rest = package
            amount = amount * size
        else:
            unit, rest = _unit_of(rest)
            if unit is None and article:  # "a few sprigs": not a number after all
                amount, rest = None, text
            elif unit is not None and rest.startswith("/"):  # "350 g/12 oz flour": the second measure says the same
                other, after = take_quantity(rest[1:].lstrip())
                other_unit, after = take_unit(after) if other is not None else (None, after)
                if other_unit is not None:
                    rest = after
    else:
        unit, rest = None, text
    head, _, tail = _first_comma(rest)
    food = _SPACE.sub(" ", no_brackets(head)).strip(" .;:-")
    note = tail.strip() or None
    while note and not _food_words(food):  # "boneless, skinless chicken breasts": the food's name comes after the comma
        head, _, tail = note.partition(",")
        more = _SPACE.sub(" ", no_brackets(head)).strip(" .;:-")
        if food and not _food_words(more):
            break
        food, note = f"{food} {more}".strip(), tail.strip() or None
    return {"text": text, "amount": amount, "unit": unit, "food_text": food, "note": note}


# --------------------------------------------------------------------------- #
# Search words
# --------------------------------------------------------------------------- #

DROP_PHRASES = ("to taste", "for serving", "for garnish", "for frying", "as needed", "if desired", "plus more", "at room temperature",
                "or more", "optional", "divided")
STOP_WORDS = frozenset((
    "of", "and", "the", "a", "an", "with", "without", "into", "in", "for", "to", "about", "plus", "more", "taste", "some",
    "fresh", "freshly", "large", "medium", "small", "extra", "big", "chopped", "diced", "minced", "sliced", "grated", "shredded",
    "peeled", "crushed", "finely", "roughly", "coarsely", "thinly", "thickly", "cut", "cubed", "cubes", "pieces", "piece",
    "halved", "quartered", "trimmed", "rinsed", "drained", "packed", "softened", "melted", "beaten", "boneless", "skinless",
    "uncooked", "raw", "organic", "ripe", "clove", "cloves", "sprig", "sprigs", "handful", "pinch", "dash", "heaping", "level",
    "generous", "good", "quality", "can", "cans", "package", "jar", "bunch", "head", "stalk", "stalks", "inch", "inches", "few",
    "dried", "virgin", "lean", "bone", "skin",
))
_WORD = re.compile(r"[a-zà-ÿ]+")


def stem(word: str) -> str:
    """A plural made singular enough for a substring search ("berries" → "berr", "tomatoes" → "tomato", "eggs" → "egg")."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3]
    if len(word) > 4 and word.endswith("oes"):
        return word[:-2]
    if word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


CHILI_WORDS = frozenset(("chili", "chilis", "chilies", "chile", "chiles", "chilli", "chillis", "chillies"))  # one word, spelled many ways


def words_of(text: str) -> list[str]:
    """Every word of ``text`` in lower case, without accents and plurals: the form the ingredient table is written in."""
    plain = "".join(ch for ch in unicodedata.normalize("NFD", (text or "").lower()) if not "\u0300" <= ch <= "\u036f")
    out = []
    for word in re.findall(r"[a-z]+|[0-9]+", plain.replace("'", "").replace("’", "")):
        if word not in ("of", "and", "the", "a", "an"):
            if word in CHILI_WORDS:
                word = "chili"
            out.append("leaf" if word in ("leaves", "leaf") else "half" if word == "halves" else stem(word))
    return out


# Words that describe a food but do not name it. A search for one of them alone finds something else ("whole-wheat orzo" found
# whole-wheat bread, "reduced-sodium chicken stock" found 2% milk), so it is never tried by itself.
WEAK_WORDS = frozenset((
    "low", "reduced", "lower", "less", "no", "non", "free", "fat", "sodium", "added", "whole", "wheat", "grain", "multigrain", "baby",
    "young", "ground", "crumbled", "cooked", "frozen", "canned", "instant", "quick", "plain", "unsalted", "salted", "unsweetened",
    "sweetened", "dry", "dark", "light", "white", "black", "red", "green", "yellow", "orange", "purple", "brown", "golden", "hot",
    "cold", "warm", "sweet", "sour", "smoked", "roasted", "toasted", "thick", "thin", "store", "bought", "homemade", "prepared",
    "all", "purpose", "seasoned", "italian", "greek", "french", "mexican",
))
# Another name for the same food, as the food list has it.
SAME_FOOD = {"stock": "broth", "scallion": "green onion"}


def _food_words(food_text: str) -> list[str]:
    """The words of ``food_text`` that a food search can use, singular, at most the last five."""
    text = (food_text or "").lower()
    text = _PARENS.sub(" ", text)
    text = text.split(",", 1)[0].split("/", 1)[0]
    text = re.split(r"\bor\b", text, maxsplit=1)[0]
    for phrase in DROP_PHRASES:
        text = text.replace(phrase, " ")
    words: list[str] = []
    for word in _WORD.findall(text):
        if word in STOP_WORDS or len(word) < 2:
            continue
        word = stem(word)
        if word not in words:
            words.append(word)
    return words[-5:]


def search_terms(food_text: str) -> list[str]:
    """The searches to try for an ingredient's food words, best first: all words, the last two, the last one, the first one, each
    followed by the food's other name (:data:`SAME_FOOD`). A word that only describes the food is not tried alone."""
    words = _food_words(food_text)
    if not words:
        return []
    out: list[str] = []
    for part in (words, words[-2:], words[-1:], words[:1]):
        if len(words) > 1 and all(word in WEAK_WORDS for word in part):
            continue
        for query in (" ".join(part), " ".join(SAME_FOOD.get(word, word) for word in part)):
            if query not in out:
                out.append(query)
    return out


_READY_MADE = re.compile(r"\b(?:fried|fast food|breaded|breading)\b", re.IGNORECASE)


def is_pickle(name: str, food_text: str) -> bool:
    """A pickle for a line that does not ask for one ("fresh dill" is the herb)."""
    return (name or "").lower().startswith("pickle") and "pickle" not in (food_text or "").lower()


def is_ready_made(name: str, food_text: str) -> bool:
    """A fried or fast-food form of a food the recipe does not ask for. It is suggested last: "chicken breasts" in a soup are not
    batter-fried ones."""
    return bool(_READY_MADE.search(name or "")) and not _READY_MADE.search(food_text or "")


# --------------------------------------------------------------------------- #
# Amounts
# --------------------------------------------------------------------------- #

_SERVING_VOLUME = (("fl oz", "fl_oz"), ("fluid ounce", "fl_oz"), ("cups", "cup"), ("cup", "cup"), ("tablespoon", "tbsp"),
                   ("tbsp", "tbsp"), ("teaspoon", "tsp"), ("tsp", "tsp"), ("ml", "ml"))
# Grams in one cup of the built-in foods whose own serving is a count or a weight ("1 medium (61 g)"), from USDA SR Legacy's
# household portions (food_portion.csv, April 2018): the chopped, crumbled or grated cup where USDA has one, else the sliced or plain
# one; for ripe olives, 16 tablespoons. By fdc_id. Pinned with the JS twin by the vectors.
CUP_G = {
    167587: 168, 167871: 140, 168153: 180, 168162: 174, 168165: 145, 168386: 168, 168390: 180, 168558: 143, 168576: 90,
    168599: 137, 169094: 134, 169097: 180, 169105: 195, 169118: 140, 169230: 136, 169415: 118, 169418: 128, 169421: 137,
    169426: 123, 169914: 143, 169928: 154, 169949: 165, 169988: 101, 169999: 149, 170178: 134, 170182: 109, 170187: 117,
    170393: 128, 170457: 180, 170567: 92, 170853: 140, 170886: 245, 171251: 132, 171285: 245, 171287: 243, 171450: 140,
    171477: 140, 171688: 125, 171697: 165, 171705: 146, 171715: 108, 172183: 243, 172187: 220, 172448: 252, 173033: 230,
    173414: 132, 173420: 150, 173424: 136, 173709: 154, 173941: 130, 173944: 150, 174205: 118, 174209: 145, 175139: 149,
}
# Grains and lentils the list has cooked. A recipe's "1 cup rice" is dry, and dry holds about three times the carbohydrate, so the app
# gives no amount for them unless the line says cooked.
_COOKED_FOOD = re.compile(r"^(?:rice|pasta|egg noodles|couscous|quinoa|barley|oatmeal|cream of wheat|grits|lentils|split peas)\b.*\bcooked\b",
                          re.IGNORECASE)
_COOKED_LINE = re.compile(r"\b(?:cooked|canned|cans?|leftover|prepared)\b", re.IGNORECASE)
_MASS_WORDS = ("oz", "ounce", "g", "gram", "grams", "lb", "pound", "kg")


def serving_quantity(serving_desc: str) -> tuple[float, str] | None:
    """``"1/2 cup (79 g)"`` → ``(0.5, "cup (79 g)")``; None when it does not start with a number."""
    qty, rest = take_quantity(normalise_line(serving_desc or ""))
    if qty is None or qty <= 0:
        return None
    return qty, rest.lower()


def _round2(value: float) -> float:
    return math.floor(value * 100 + 0.5) / 100


def sold_dry(name: str, line: str) -> bool:
    """The food is a cooked grain and the line does not say cooked: its amount is the person's to give."""
    return bool(_COOKED_FOOD.search(name or "")) and not re.search(r"\buncooked\b", name, re.IGNORECASE) and (
        not _COOKED_LINE.search(line or ""))


def recipe_servings(amount: float | None, unit: str | None, serving_desc: str, serving_g: float | None,
                    fdc_id: int | None = None) -> float | None:
    """Servings of a food for an ingredient's amount and unit, or ``None`` when the food's serving does not allow it (never a
    guess): weight through the gram weight, volume through a volume serving or USDA's weight of a cup (:data:`CUP_G`), a count through
    a count serving."""
    if amount is None or not amount > 0 or not math.isfinite(amount):
        return None
    servings: float | None = None
    if unit in MASS_G:
        grams = float(serving_g or 0)
        if grams > 0:
            servings = amount * MASS_G[unit] / grams
    elif unit in VOLUME_ML:
        quantity = serving_quantity(serving_desc)
        if quantity is not None:
            qty, rest = quantity
            serving_unit = next((u for word, u in _SERVING_VOLUME if rest.startswith(word)), None)
            if serving_unit is not None:
                servings = amount * VOLUME_ML[unit] / (qty * VOLUME_ML[serving_unit])
        if servings is None and fdc_id in CUP_G and float(serving_g or 0) > 0:
            servings = amount * VOLUME_ML[unit] / VOLUME_ML["cup"] * CUP_G[fdc_id] / float(serving_g or 0)
    elif unit is None or unit in COUNT_UNITS:
        quantity = serving_quantity(serving_desc)
        if quantity is not None:
            qty, rest = quantity
            match = _WORD.match(rest)
            word = match.group(0) if match else ""
            if unit is None:
                fits = bool(word) and word not in _MASS_WORDS and not any(rest.startswith(w) for w, _ in _SERVING_VOLUME)
            else:
                fits = stem(word) == unit
            if fits:
                servings = amount / qty
    if servings is None:
        return None
    rounded = _round2(servings)
    return rounded if 0.01 <= rounded <= 1000 else None
