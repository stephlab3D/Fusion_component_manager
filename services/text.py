"""Normalisation de texte partagée par la classification et la recherche."""
from __future__ import annotations

import re
import unicodedata

_UNITS = ("uf|nf|pf|mf|uh|mh|nh|ohms?|kohms?|mohms?|v|kv|mv|a|ma|mah|ah|w|kw|mw|hz|khz|mhz|ghz|"
          "mm|cm|nm|ncm|kg|g|bar|mpa|rpm|k|t")
_NUMBER_UNIT = re.compile(rf"(?<![a-z\d.])(\d+(?:\.\d+)?)\s+({_UNITS})(?![a-z\d])")
_PIECES = re.compile(r"\d+(?:\.\d+)?|[a-z]+")
_WORD = re.compile(r"[a-z\d.]+")


def fold(text: str) -> str:
    """Minuscules, sans accents, µ→u, Ω→ohm, virgule décimale→point, 5.00→5."""
    text = text.replace("µ", "u").replace("μ", "u").replace("Ω", "ohm").replace("Ω", "ohm").replace("ø", "d").replace("Ø", "d")
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("×", "x")
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    text = re.sub(r"(\d+\.\d*?)0+(?!\d)", r"\1", text)       # 10.50 -> 10.5, 10.00 -> 10.
    return re.sub(r"(\d)\.(?!\d)", r"\1 ", text)


def join_units(text: str) -> str:
    """« 100 uf » devient « 100uf »."""
    return _NUMBER_UNIT.sub(r"\1\2", text)


def words(text: str) -> list[str]:
    return [w.strip(".") for w in _WORD.findall(join_units(fold(text))) if w.strip(".")]


def compact(text: str) -> str:
    return re.sub(r"[^a-z\d.]", "", fold(text))


def tokens(text: str) -> list[str]:
    """Mots et sous-ensembles utiles : « m4x20 » -> m4x20, m4, 4x, x20, 4, 20."""
    result = dict.fromkeys(words(text))
    for word in list(result):
        pieces = _PIECES.findall(word)
        if len(pieces) > 1:
            for piece in pieces:
                if len(piece) > 1 or piece.isdigit():
                    result[piece] = None
            for left, right in zip(pieces, pieces[1:]):
                result[left + right] = None
    return list(result)
