"""Create reproducible, self-contained table documents with a small preamble."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .tables import ENV, GRIDS, columns, group, skip_optional

DECLARATION = re.compile(
    r"\\(newcommand|renewcommand|providecommand|DeclareRobustCommand|DeclareMathOperator"
    r"|newcolumntype|def|definecolor|colorlet)\*?(?![A-Za-z@])\s*"
)
COMMAND = re.compile(r"\\[a-zA-Z@]+")
PACKAGE_RULES = {
    "ctex": r"[\u3400-\u9fff]",
    "booktabs": r"\\(?:toprule|midrule|bottomrule|cmidrule|addlinespace|specialrule|aboverulesep|belowrulesep)\b",
    "multirow": r"\\multirow\b",
    "xcolor": r"\\(?:definecolor|colorlet|color|textcolor|rowcolors?|cellcolor|columncolor|colorbox|fcolorbox|arrayrulecolor)\b",
    "graphicx": r"\\(?:resizebox|scalebox|rotatebox|reflectbox|includegraphics)\b",
    "array": r"\\(?:newcolumntype|arraybackslash|extrarowheight)\b|[><!]\{|[mb]\{\d",
    "amsmath": r"\\(?:text|DeclareMathOperator|substack|tfrac|dfrac|operatorname|eqref|boldsymbol|overset|underset|implies)\b|\{(?:aligned|smallmatrix|cases)\}",
    "amssymb": r"\\(?:checkmark|timesbox|mathbb|mathfrak|varnothing|square|blacksquare|boxtimes|bigstar|triangleq|leqslant|geqslant|blacktriangle|blacktriangledown|circlearrowleft)\b",
    "pifont": r"\\ding\b",
    "xspace": r"\\xspace\b",
    "makecell": r"\\(?:makecell|thead|Xhline|diaghead|multirowcell|rothead)\b",
    "tabularx": r"\{tabularx\}",
    "nicematrix": r"\{Nice(?:Tabular\*?|TabularX|Array|Matrix)\}",
    "tabulary": r"\{tabulary\}",
    "longtable": r"\{longtable\*?\}",
    "supertabular": r"\{supertabular\*?\}",
    "xltabular": r"\{xltabular\}",
    "tabularray": r"\{(?:long)?tblr\}",
    "tabu": r"\{(?:long)?tabu\}",
    "threeparttable": r"\{(?:threeparttable|tablenotes)\}|\\tnote\b",
    "adjustbox": r"\\adjustbox\b|\{adjustbox\}",
    "siunitx": r"\\(?:SI|si|num|qty|unit|sisetup|numrange)\b|S\[table-|\\begin\{tabular\*?\}\s*\{[ lrc|S]*S[ lrc|S]*\}",
    "diagbox": r"\\diagbox\b",
    "hhline": r"\\hhline\b",
    "arydshln": r"\\(?:hdashline|cdashline)\b",
    "bm": r"\\bm\b",
    "url": r"\\(?:url|path)\b",
    "ulem": r"\\(?:uline|uuline|sout|uwave|dashuline)\b",
    "soul": r"\\(?:hl|st|ul)\b",
    "nicefrac": r"\\nicefrac\b",
    "xfrac": r"\\sfrac\b",
    "enumitem": r"\\begin\{(?:enumerate|itemize)\}\[",
    "mathtools": r"\\(?:coloneqq|mathclap|mathrlap|mathllap)\b",
    "multicol": r"\{multicols\}",
    "tikz": r"\\tikz\b|\{tikzpicture\}",
}
RULES = {name: re.compile(pattern) for name, pattern in PACKAGE_RULES.items()}
FALLBACKS = {
    r"\cmark": r"\providecommand{\cmark}{\ding{51}}",
    r"\xmark": r"\providecommand{\xmark}{\ding{55}}",
    r"\href": r"\providecommand{\href}[2]{#2}",
    r"\hypersetup": r"\providecommand{\hypersetup}[1]{}",
    r"\texorpdfstring": r"\providecommand{\texorpdfstring}[2]{#1}",
    r"\phantomsection": r"\providecommand{\phantomsection}{}",
    r"\hypertarget": r"\providecommand{\hypertarget}[2]{#2}",
    r"\hyperlink": r"\providecommand{\hyperlink}[2]{#2}",
    r"\hyperref": r"\providecommand{\hyperref}[2][]{#2}",
    r"\autoref": r"\providecommand{\autoref}[1]{\ref{#1}}",
    r"\nameref": r"\providecommand{\nameref}[1]{\ref{#1}}",
    r"\transparent": r"\providecommand{\transparent}[1]{}",
    r"\cref": r"\providecommand{\cref}[1]{\ref{#1}}",
    r"\Cref": r"\providecommand{\Cref}[1]{\ref{#1}}",
    r"\citetext": r"\providecommand{\citetext}[1]{(#1)}",
    r"\tablefootnote": r"\providecommand{\tablefootnote}[1]{\footnote{#1}}",
}
CITE_ALIASES = {
    "citet",
    "citep",
    "citealp",
    "citealt",
    "parencite",
    "textcite",
    "autocite",
    "Citep",
    "Citet",
    "Citealp",
    "Citealt",
}
for alias in CITE_ALIASES:
    FALLBACKS["\\" + alias] = (
        rf"\ProvideDocumentCommand{{\{alias}}}{{s o o m}}"
        r"{\IfValueT{#3}{#2~}\cite{#4}\IfValueT{#2}{\IfNoValueTF{#3}{, #2}{, #3}}}"
    )
for alias in ("citeauthor", "citeyear", "citeyearpar", "Citeauthor", "citefullauthor"):
    FALLBACKS["\\" + alias] = rf"\ProvideDocumentCommand{{\{alias}}}{{s m}}{{?}}"
BLOCKED = re.compile(
    r"\\(?:input|include|includeonly|includegraphics|openin|openout|write|read|immediate|catcode"
    r"|directlua|special|usepackage|RequirePackage|documentclass|endinput|scantokens|csname|loop)\b|\^\^"
)


def definitions(source: str):
    """Yield balanced, possibly multiline definitions in source order."""
    last = 0
    for match in DECLARATION.finditer(source):
        if match.start() < last:
            continue
        kind = match[1]
        pos = match.end()
        first = group(source, pos)
        if first:
            name, pos = first
        else:
            command = COMMAND.match(source, pos)
            if not command:
                continue
            name, pos = command[0], command.end()
        if kind == "def":
            params = re.match(r"(?:\s*#[1-9])*", source[pos : pos + 40])
            pos += params.end()
        for _ in range(2):
            pos = skip_optional(source, pos)
        for _ in range(2 if kind == "definecolor" else 1):
            value = group(source, pos)
            if not value:
                break
            pos = value[1]
        else:
            last = pos
            definition = source[match.start() : pos]
            if (
                len(definition) < 4096
                and not BLOCKED.search(definition)
                and not re.search(r"\\[a-zA-Z]*@", definition)
            ):
                yield name.strip(), kind, definition


class Preamble:
    def __init__(self, source: str, citation_numbers: dict[str, int] | None = None):
        self.citation_numbers = citation_numbers or {}
        self.defs = {}
        for name, kind, definition in definitions(source):
            # Conference styles frequently redirect \cite to \citep (and vice versa).
            # Keep the article class's built-in citation and text size commands.
            if name in {
                r"\cite",
                r"\citep",
                r"\citet",
                r"\ref",
                r"\label",
                r"\small",
                r"\scriptsize",
                r"\footnotesize",
                r"\tiny",
                r"\normalsize",
                r"\large",
            }:
                continue
            if name and not (kind == "providecommand" and name in self.defs):
                self.defs[name] = (kind, definition)
        # Colour options can be global or forwarded by the document template.
        opts = re.findall(r"\\documentclass\s*\[([^]]*)\]", source)
        opts.extend(
            re.findall(r"\\PassOptionsToPackage\s*\{([^}]+)\}\s*\{xcolor\}", source)
        )
        for options, names in re.findall(
            r"\\(?:usepackage|RequirePackage)\s*\[([^]]*)\]\s*\{([^}]+)\}", source
        ):
            if "xcolor" in {name.strip() for name in names.split(",")}:
                opts.append(options)
        self.options = {
            opt.strip() for group_opts in opts for opt in group_opts.split(",")
        } & {"dvipsnames", "svgnames", "x11names"}

    def dependencies(self, body: str) -> list[str]:
        found = {name for name, _, _ in definitions(body)}
        lines = []
        pending = [body]
        while pending:
            text = pending.pop()
            names = set(COMMAND.findall(text))
            specs = [
                columns(text, m)[0]
                for m in ENV.finditer(text)
                if m[1] == "begin" and m[2] in GRIDS
            ]
            for name, (kind, definition) in self.defs.items():
                if name in found:
                    continue
                needed = name in names
                if kind == "newcolumntype":
                    needed = any(name in spec for spec in specs)
                elif kind in ("definecolor", "colorlet"):
                    needed = bool(
                        re.search(r"(?:\{|!)" + re.escape(name) + r"[}!]", text)
                    )
                if needed:
                    found.add(name)
                    pending.append(definition)
                    lines.append(name)
        # Preserve source ordering for definitions like colorlet that evaluate immediately.
        selected = [
            definition for name, (_, definition) in self.defs.items() if name in lines
        ]
        used = body + "\n" + "\n".join(selected)
        commands = set(COMMAND.findall(used))
        if r"\citenum" in commands - found:
            # natbib's \citenum returns an unbracketed number. The author's
            # wrapper often supplies brackets and superscript formatting itself.
            selected.extend(
                [
                    r"\makeatletter",
                    r"\providecommand{\citenum}[1]{\@ifundefined{b@#1}{?}{\@nameuse{b@#1}}}",
                    r"\makeatother",
                ]
            )
            keys = set(re.findall(r"\{([A-Za-z0-9_.:+/-]+)\}", used))
            for key in sorted(keys & self.citation_numbers.keys()):
                number = self.citation_numbers[key]
                if type(number) is int and 0 < number < 10000:
                    selected.append(rf"\bibcite{{{key}}}{{{number}}}")
        selected.extend(
            line for name, line in sorted(FALLBACKS.items()) if name in commands - found
        )
        return selected


@dataclass(frozen=True)
class Document:
    tex: str
    packages: tuple[str, ...]


def document(body: str, preamble: Preamble, extra: str = "") -> Document:
    deps = preamble.dependencies(body)
    text = "\n".join([*deps, extra, body])
    packages = tuple(name for name, rule in RULES.items() if rule.search(text))
    color = sorted(preamble.options)
    if re.search(r"\\(?:rowcolors?|cellcolor|columncolor|arrayrulecolor)\b", text):
        color.append("table")
    options = {
        "xcolor": "[" + ",".join(color) + "]" if color else "",
        "ulem": "[normalem]",
        "ctex": "[UTF8,scheme=plain,fontset=fandol]",
    }
    imports = [f"\\usepackage{options.get(name, '')}{{{name}}}" for name in packages]
    tex = "\n".join(
        [
            r"\documentclass{article}",
            *imports,
            *deps,
            extra,
            r"\pagestyle{empty}",
            r"\setlength{\textwidth}{470pt}",
            r"\setlength{\textheight}{2100pt}",
            r"\setlength{\parindent}{0pt}",
            r"\begin{document}",
            r"\special{papersize=2000pt,2400pt}",
            body,
            r"\end{document}",
            "",
        ]
    )
    return Document(tex, packages)


def grids_only(body: str) -> str | None:
    """As a last local retry, drop broken wrappers while retaining *all* grids."""
    grids = []
    stack = []
    for m in ENV.finditer(body):
        if m[2] not in GRIDS:
            if (
                "tabular" in m[2].lower()
                or "table" in m[2].lower()
                and m[2] not in {"threeparttable", "threeparttablex", "tablenotes"}
            ):
                return None
            continue
        if m[1] == "begin":
            if not stack:
                start = m.start()
            stack.append(m[2])
        else:
            if not stack or stack.pop() != m[2]:
                return None
            if not stack:
                grids.append(body[start : m.end()])
    return "\n\\par\n".join(grids) if grids and not stack else None
