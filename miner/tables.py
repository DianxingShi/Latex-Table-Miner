"""Structural scanning independent of the renderer, GUI and any model provider."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .values import is_measurement

FLOATS = {
    "table",
    "table*",
    "sidewaystable",
    "sidewaystable*",
    "wraptable",
    "tablehere",
}
GRIDS = {
    "tabular",
    "tabular*",
    "tabularx",
    "NiceTabular",
    "NiceTabular*",
    "NiceTabularX",
    "tabulary",
    "longtable",
    "longtable*",
    "supertabular",
    "supertabular*",
    "xltabular",
    "tblr",
    "longtblr",
    "tabu",
    "longtabu",
}
WIDTH_GRIDS = {
    "tabular*",
    "tabularx",
    "tabulary",
    "supertabular*",
    "xltabular",
    "NiceTabular*",
    "NiceTabularX",
}
ENV = re.compile(r"\\(begin|end)\s*\{([a-zA-Z]+\*?)\}")
META = re.compile(r"\\(captionof|caption|label)\*?(?![A-Za-z])")
RULES = re.compile(
    r"\\(?:toprule|bottomrule|midrule|hline|addlinespace)\b(?:\s*\[[^]]*\])?"
    r"|\\(?:cmidrule|cline)(?:\([^)]*\))?\s*\{[^{}]*\}"
    r"|\\(?:rowcolor|cellcolor)(?:\[[^]]*\])?\{[^}]*\}"
)
ROW = re.compile(r"\\\\\*?(?:\s*\[[^\]]*\])?|\\tabularnewline\b")
CELL = re.compile(r"(?<!\\)&")


def group(text: str, start: int, opening="{") -> tuple[str, int] | None:
    """Read a possibly multiline argument, including nested and escaped braces."""
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text) or text[start] != opening:
        return None
    stack = ["}" if opening == "{" else "]"]
    i = start + 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            stack.append("}")
        elif c == "[" and stack[-1] == "]":
            stack.append("]")
        elif c == stack[-1]:
            stack.pop()
            if not stack:
                return text[start + 1 : i], i + 1
        i += 1
    return None


def skip_optional(text, start):
    opt = group(text, start, "[")
    return opt[1] if opt else start


def metadata(text: str) -> tuple[str, str, str]:
    caption = label = ""
    parts = []
    last = 0
    for match in META.finditer(text):
        if match.start() < last:
            continue
        pos = match.end()
        if match[1] == "captionof":
            kind = group(text, pos)
            if not kind or kind[0] != "table":
                continue
            pos = kind[1]
        arg = group(text, skip_optional(text, pos))
        if not arg:
            continue
        if match[1] == "label":
            label = label or arg[0]
        else:
            caption = caption or arg[0]
            nested = re.search(r"\\label\s*\{([^}]+)\}", caption)
            if nested:
                label = label or nested[1]
                caption = caption.replace(nested[0], "")
        parts.append(text[last : match.start()])
        last = arg[1]
        # longtable captions consume a row separator.
        if match[1] != "label":
            br = re.match(r"\s*(?:\\label\{([^}]*)\}\s*)?\\\\", text[last:])
            if br:
                label = label or br[1] or ""
                last += br.end()
    return "".join(parts) + text[last:], plain(caption), label


def plain(tex: str) -> str:
    tex = tex.replace(r"\%", "%").replace(r"\&", "&").replace(r"\_", "_")
    tex = re.sub(r"\^?\\dagger\b", "†", tex)
    tex = re.sub(r"\\href\{[^}]*\}", "", tex)
    tex = re.sub(r"\\url\{([^}]*)\}", r"\1", tex)
    tex = re.sub(r"\\(?:multirow|multicolumn)\s*\{[^{}]*\}\s*\{[^{}]*\}", "", tex)
    tex = re.sub(r"\\(?:cite\w*|ref|label)\{[^}]*\}", "", tex)
    tex = re.sub(
        r"\\(?:text\w*|emph|small|footnotesize|bf|it|sc|mathrm|mathbf|mathit|underline|shortstack)\b",
        "",
        tex,
    )
    tex = re.sub(r"\\([a-zA-Z]+)", r" \1 ", tex)
    return " ".join(re.sub(r"[\\{}$~]", " ", tex).split())


def columns(body: str, opener: re.Match) -> tuple[str, int]:
    pos = skip_optional(body, opener.end())
    if opener[2] in WIDTH_GRIDS:
        width = group(body, pos)
        if width:
            pos = skip_optional(body, width[1])
    return group(body, pos) or ("", pos)


def grid_span(body: str) -> tuple[int, int]:
    """Locate the first grid's data, excluding column specs, width and options."""
    envs = ENV.finditer(body)
    for m in envs:
        if m[1] != "begin" or m[2] not in GRIDS:
            continue
        _, pos = columns(body, m)
        depth = 1
        for other in envs:
            if other[2] == m[2]:
                depth += 1 if other[1] == "begin" else -1
                if depth == 0:
                    return pos, other.start()
        return pos, len(body)
    return 0, len(body)


def rows(body: str) -> list[list[str]]:
    start, end = grid_span(body)
    data = RULES.sub("", body[start : min(start + 14000, end)])
    data = re.sub(r"\\CodeBefore\b.*?\\Body\b", "", data, flags=re.DOTALL)
    data = re.sub(r"\\rotate\b", "", data)
    data = re.sub(r"\\shortstack\{([^{}]*)\}", lambda m: m[1].replace(r"\\", " "), data)
    out = []
    for line in ROW.split(data):
        cells = [plain(v)[:60] for v in CELL.split(line)[:16]]
        if any(cells):
            out.append(cells)
        if len(out) == 12:
            break
    return out


# Keep separators in structural arguments (e.g. shortstack and makecell) intact.
_DELIMITER = re.compile(r"(?P<row>" + ROW.pattern + r")|\\.|[{}&]")
_SPACING = re.compile(
    r"\\(?:[hv]space\*?\s*\{[^{}]*\}|rule(?:\[[^]]*\])?\{[^{}]*\}\{[^{}]*\})"
)
_LAYOUT = re.compile(
    r"\\(?:bf|bfseries|it|itshape|small|tiny|scriptsize|footnotesize|boldmath|displaystyle)\b"
    r"|\\color(?:\[[^]]*\])?\{[^{}]*\}|\\(?:,|;|!|quad\b|qquad\b)"
)
_WRAPPER = re.compile(
    r"\\(textbf|mathbf|textit|underline|emph|textsf|textrm|texttt|textnormal|mathrm|"
    r"mbox|ensuremath|textcolor|colorbox|multicolumn|multirow|makecell|hl|tbf|sota|"
    r"greenbold|best|second)\b"
)


def _mask_cell(cell: str, replacement: str, depth=0) -> str:
    """Keep layout, color and alignment arguments verbatim. Mask the complete value once."""
    if depth > 12 or not any(c.isdigit() for c in cell):
        return cell
    start = 0
    while start < len(cell):
        if cell[start].isspace() or cell[start] == "~":
            start += 1
            continue
        token = (
            RULES.match(cell, start)
            or _SPACING.match(cell, start)
            or _LAYOUT.match(cell, start)
        )
        if not token:
            break
        start = token.end()
    end = len(cell.rstrip())
    trailing = _SPACING.search(cell, start)
    if trailing and trailing.end() == end:
        end = trailing.start()
    if start >= end:
        return cell
    value = cell[start:end]
    wrapper = _WRAPPER.match(value)
    if wrapper or value.startswith("{"):
        pos = skip_optional(value, wrapper.end()) if wrapper else 0
        name = wrapper[1] if wrapper else ""
        skip = {"textcolor": 1, "colorbox": 1, "multicolumn": 2, "multirow": 2}.get(
            name, 0
        )
        for _ in range(skip):
            arg = group(value, pos)
            if not arg:
                return cell
            pos = skip_optional(value, arg[1])
        content = group(value, pos)
        if content and content[1] == len(value):
            inner = _mask_cell(content[0], replacement, depth + 1)
            return cell[: end - len(content[0]) - 1] + inner + cell[end - 1 :]
    if is_measurement(value):
        return cell[:start] + replacement + cell[end:]
    return cell


def _mask_grid(data: str, replacement: str) -> tuple[str, int]:
    pieces = []
    depth = cursor = count = 0
    header = True
    single_column = not CELL.search(data)
    has_cells = False
    for token in _DELIMITER.finditer(data):
        if token[0] == "{":
            depth += 1
        elif token[0] == "}":
            depth = max(0, depth - 1)
        if depth or not (token[0] == "&" or token["row"]):
            continue
        cell = data[cursor : token.start()]
        masked = cell if header else _mask_cell(cell, replacement)
        count += masked != cell
        pieces.extend((masked, token[0]))
        cursor = token.end()
        if token["row"]:
            if has_cells or single_column:
                header = False
            has_cells = False
        else:
            has_cells = True
    last = data[cursor:]
    masked = last if header else _mask_cell(last, replacement)
    pieces.append(masked)
    return "".join(pieces), count + (masked != last)


def mask_table(body: str, replacement: str) -> tuple[str, int]:
    """Mask each grid independently and report the number of changed data cells."""
    if replacement not in ("-", " "):
        raise ValueError("Unsupported replacement")
    result = []
    cursor = count = 0
    for m in ENV.finditer(body):
        if m.start() < cursor or m[1] != "begin" or m[2] not in GRIDS:
            continue
        start, end = grid_span(body[m.start() :])
        start += m.start()
        end += m.start()
        masked, changed = _mask_grid(body[start:end], replacement)
        result.extend((body[cursor:start], masked))
        count += changed
        cursor = end
    return "".join(result) + body[cursor:], count


def mask_values(body: str, replacement: str) -> str:
    return mask_table(body, replacement)[0]


@dataclass(frozen=True)
class Table:
    env: str
    caption: str
    label: str
    body: str
    original: str

    def card(self, index: int) -> dict:
        return {
            "index": index,
            "caption": self.caption[:360],
            "label": self.label[:120],
            "env": self.env,
            "graphics": bool(re.search(r"\\[a-zA-Z]*includegraphics\b", self.body)),
            "rows": rows(self.body),
        }


def discover(source: str) -> list[Table]:
    """One result per outer table. Bare grids are accepted outside figures."""
    results = []
    stack = []
    doc = re.search(r"\\begin\s*\{document\}", source)
    for m in ENV.finditer(source, doc.start() if doc else 0):
        env = m[2]
        if m[1] == "begin":
            if env in FLOATS:
                # A new float also provides recovery after a missing \end{table}.
                stack = [pair for pair in stack if pair[0] not in FLOATS | GRIDS]
            stack.append((env, m))
            continue
        start = next(
            (i for i in range(len(stack) - 1, -1, -1) if stack[i][0] == env), None
        )
        if start is None:
            continue
        opener = stack[start][1]
        del stack[start:]
        if env not in FLOATS | GRIDS:
            continue
        if any(
            parent
            in FLOATS
            | GRIDS
            | {"figure", "figure*", "subfigure", "algorithm", "minipage"}
            for parent, _ in stack
        ):
            continue
        original = source[opener.start() : m.end()]
        if env in FLOATS:
            pos = skip_optional(source, opener.end())
            if env == "wraptable":
                for _ in range(2):
                    arg = group(source, skip_optional(source, pos))
                    if arg:
                        pos = arg[1]
            inner = source[pos : m.start()]
        else:
            inner = original
            # Single-column grids in articles often typeset examples, not data.
            if env in {"tabular", "tabular*", "tabularx"} and not CELL.search(inner):
                continue
        body, caption, label = metadata(inner)
        body = re.sub(
            r"\\(?:centering|center)\b|\\(?:begin|end)\s*\{center\}|\\vspace\*?\s*\{[^{}]*\}",
            "",
            body,
        )
        body = re.sub(
            r"\\(?:begin\{adjustwidth\*?\}\s*\{[^}]*\}\s*\{[^}]*\}|end\{adjustwidth\*?\})",
            "",
            body,
        )
        if body.strip():
            results.append(Table(env, caption, label, body.strip(), original))
    return results
