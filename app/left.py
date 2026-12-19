"""Left some: the values of a logged food after taking off what was not eaten (design note 52).

Pure maths, shared by the routes in :mod:`app.log` and mirrored in ``app/static/js/engine/left.js`` (vectors in
``tests/data/left_some.json``). The app makes up no numbers here: a leftover that is another food (trimmed fat, skin) uses that
food's own values from the food database.
"""
from __future__ import annotations

from typing import Mapping

from .nutrients import NUTRIENT_KEYS, scale_nutrients

Values = Mapping[str, float | None]


def eaten_grams(weighed_g: float, left_g: float) -> float:
    """What was eaten. ``ValueError`` when the leftover is not less than what was weighed, or either is not positive."""
    if not (weighed_g > 0 and left_g > 0):
        raise ValueError("weights must be more than 0")
    if left_g >= weighed_g:
        raise ValueError("the leftover must weigh less than what was logged")
    return weighed_g - left_g


def after_leftover(food: Values, food_serving_g: float, weighed_g: float, left_g: float,
                   left_food: Values | None = None, left_serving_g: float | None = None) -> dict[str, float | None]:
    """The entry's values. ``food`` and ``left_food`` are per serving; ``left_food`` None means the same food.

    * The same food: the values of ``weighed_g - left_g`` grams of it.
    * Another food: the values of ``weighed_g`` grams of the food, less those of ``left_g`` grams of the leftover food, never
      below zero. A value the leftover food does not list is not taken off; one the food does not list stays unknown.
    """
    eaten = eaten_grams(weighed_g, left_g)
    if left_food is None:
        return scale_nutrients(food, eaten / food_serving_g)
    if not left_serving_g or left_serving_g <= 0:
        raise ValueError("the leftover food needs a serving weight")
    whole = scale_nutrients(food, weighed_g / food_serving_g)
    off = scale_nutrients(left_food, left_g / left_serving_g)
    out: dict[str, float | None] = {}
    for key in NUTRIENT_KEYS:
        if whole[key] is None or off[key] is None:
            out[key] = whole[key]
        else:
            out[key] = max(0.0, float(whole[key]) - float(off[key]))
    return out
