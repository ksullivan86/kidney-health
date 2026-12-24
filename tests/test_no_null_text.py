"""No screen shows the word "null" where a part is missing.

The app's own ``h()`` helper (js/core.js) skips ``null``, but the browser's ``Element.append`` writes it out as the text "null".
So an argument such as ``cond ? h('p', ...) : null`` passed straight to ``.append(...)`` showed "null" on the screen when the
condition was false (found on the recipe import screen, 2026-12-10). This scans every script for that shape."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "app" / "static" / "js"
CALL = re.compile(r"[\w$)\]]\.(?:append|prepend|replaceChildren|replaceWith|before|after)\(")  # also after a call, as in clear(box).append(


def top_level_args(text: str, start: int) -> list[str]:
    """The arguments of the call whose ``(`` ends just before ``start``, split at top-level commas (strings skipped)."""
    args, cur, depth, quote, i = [], [], 1, None, start
    while i < len(text) and depth:
        c = text[i]
        if quote:
            cur.append(c)
            if c == "\\":
                cur.append(text[i + 1])
                i += 1
            elif c == quote:
                quote = None
        elif c in "'\"`":
            quote = c
            cur.append(c)
        elif c in "([{":
            depth += 1
            cur.append(c)
        elif c in ")]}":
            depth -= 1
            if depth:
                cur.append(c)
        elif c == "," and depth == 1:
            args.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    args.append("".join(cur))
    return args


def test_no_ternary_hands_null_to_the_browsers_append():
    found = []
    for path in sorted(ROOT.rglob("*.js")):
        if "vendor" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for m in CALL.finditer(text):
            for arg in top_level_args(text, m.end()):
                if re.search(r":\s*null\s*$", arg.strip()):
                    found.append(f"{path.relative_to(ROOT)}:{text.count(chr(10), 0, m.start()) + 1}")
    assert not found, f"use '' instead of null in these append() arguments: {found}"
