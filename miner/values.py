"""Recognize a whole displayed measurement, without editing fragments of identifiers."""

import re

_NUM = r"[+−-]?(?:\d+(?:,\d{3})*(?:\.\d*)?|\.\d+)(?:[eE][+−-]?\d+)?"
_UNIT = (
    r"(?:%|‰|[kKMBTG]|[kKMGT]i?B(?:/s)?|[kMGT]?B/s|[kMGT]?Hz|[kMGT]?FLOPs?"
    r"|[kM]?W[h]?|mAh|[mµμ]?J|[mµμ]?s|ns|sec(?:onds?)?|min(?:utes?)?|hrs?|hours?"
    r"|days?|[dhm]|[mk]?g|[cm]?m|km|tokens?(?:/s)?|tok/s|samples?/s|fps|dB|°[CF]?"
    r"|小时|分钟|秒|毫秒|天|万|亿)"
)
_VALUE = rf"{_NUM}(?:{_UNIT})?"
_MEASUREMENT = re.compile(
    rf"(?:[<>≤≥≈~$€£¥])?{_VALUE}"
    rf"(?:(?:±|\+/-|/|–|—|--?|\+|×){_VALUE}|×10\^[+−-]?\d+|\({_VALUE}\)|×)?"
    r"(?:[↑↓]|\^?\*{1,3})?"
)
_DURATION = re.compile(
    r"(?:\d+(?:\.\d+)?(?:days?|[dhms]|hrs?|hours?|min(?:utes?)?|sec(?:onds?)?|ms|小时|分钟|秒|毫秒|天)){2,5}"
    r"|\d{1,4}(?::\d{1,2}){1,2}(?:\.\d+)?"
)
_FORMAT = re.compile(
    r"\\(?:text(?:bf|it|sf|rm|sc|tt|normal|subscript|superscript)?|mathbf|mathrm|mathit|mathsf"
    r"|bf|bfseries|itshape|underline|emph|boldmath|small|scriptsize|tiny|footnotesize"
    r"|mbox|num|hl|tbf|sota|greenbold|bluegain|best|second|ensuremath)\b"
)
_SYMBOLS = {
    r"\pm": "±",
    r"\times": "×",
    r"\cdot": "×",
    r"\%": "%",
    r"\leq": "≤",
    r"\geq": "≥",
    r"\approx": "≈",
    r"\uparrow": "↑",
    r"\downarrow": "↓",
    r"\mu": "μ",
    r"\sim": "~",
    r"\$": "$",
}
_COMMAND = re.compile(r"\\(?:[A-Za-z]+|[%$])")
_SPACE = re.compile(r"\s|~|\\(?:[,;:! ()]|quad\b|qquad\b|thinspace\b)")
_QUANTITY = re.compile(
    r"\\(?:SI|qty)(?:\[[^]]*\])?\s*\{([^{}]+)\}\s*\{(?:[^{}]|\{[^{}]*\})*\}"
)


def is_measurement(tex: str) -> bool:
    """Classify a normalized copy. TeX for labels, variables and unknown macros stays intact."""
    if len(tex) > 512 or not any(c.isdigit() for c in tex):
        return False
    quantity = _QUANTITY.fullmatch(tex)
    if quantity:
        tex = quantity[1]
    text = _FORMAT.sub("", tex)
    text = re.sub(r"(?<!\\)\$", "", text)
    text = _SPACE.sub("", text)
    text = _COMMAND.sub(lambda match: _SYMBOLS.get(match[0], match[0]), text)
    text = text.replace("{", "").replace("}", "")
    return bool(_MEASUREMENT.fullmatch(text) or _DURATION.fullmatch(text))
