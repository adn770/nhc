"""Reading YAML without its surprises, and remembering where things were.

- Every scalar is text. The checker gives it a type, so the hex ``0501``
  stays ``0501`` and ``no`` stays ``no``.
- Texts, maps and lists know their line, so problems can point at it.
- A plan may start with an indented row. YAML takes the first row's
  indentation for the whole block and then rejects any row further
  left; :func:`read` states the right indentation itself.
- A key given twice is a problem, not a silent loss.
"""

from __future__ import annotations

import re

import yaml

from nhc.authoring.problems import PlaceError, Problem


class Text(str):
    """A scalar, with the 1-based line and column where it starts.

    For a block (``plan: |``) that is its first row, left edge.
    """

    line: int = 0
    column: int = 0


class Map(dict):
    """A mapping; ``line`` is where it starts, keys are :class:`Text`."""

    line: int = 0


class Seq(list):
    line: int = 0


_PLAN = re.compile(r"^(\s*(?:- )?)plan:\s*\|\s*(?:#.*)?$")


def _state_indentation(text: str) -> str:
    """Write ``plan: |`` as ``plan: |N``, from the leftmost row."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        match = _PLAN.match(line)
        if match is None:
            continue
        parent = len(match[1])
        rows = []
        for row in lines[i + 1:]:
            if row.strip() and len(row) - len(row.lstrip(" ")) <= parent:
                break
            rows.append(row)
        widths = [len(r) - len(r.lstrip(" ")) for r in rows if r.strip()]
        if widths:
            step = min(min(widths) - parent, 9)
            lines[i] = line[:line.index("|") + 1] + str(step)
    return "\n".join(lines)


def read(text: str, source: str = "") -> Map:
    """Parse a place file into :class:`Map`, :class:`Seq`, :class:`Text`."""
    for n, line in enumerate(text.split("\n"), 1):
        if "\t" in line:
            raise PlaceError([Problem(
                n, line.index("\t") + 1, "a tab; use spaces")], source)
    fixed = _state_indentation(text)
    try:
        node = yaml.compose(fixed, Loader=yaml.SafeLoader)
    except yaml.MarkedYAMLError as e:
        mark = e.problem_mark or e.context_mark
        raise PlaceError([Problem(
            mark.line + 1 if mark else 0, mark.column + 1 if mark else 0,
            f"not valid YAML: {e.problem or e.context}")], source) from e
    problems: list[Problem] = []
    rows = fixed.split("\n")
    result = _convert(node, rows, problems)
    if not problems and not isinstance(result, Map):
        problems.append(Problem(1, 0, "a place file is a list of keys"))
    if problems:
        raise PlaceError(problems, source)
    return result


def _convert(node, rows: list[str], problems: list[Problem]):
    if node is None:
        return None
    line = node.start_mark.line + 1
    if isinstance(node, yaml.ScalarNode):
        out = Text(node.value)
        out.line, out.column = line, node.start_mark.column + 1
        if node.style == "|":
            out.line = line + 1
            header = rows[line - 1]
            step = re.search(r"\|(\d)", header)
            parent = len(header) - len(header.lstrip(" -"))
            out.column = parent + (int(step[1]) if step else 2) + 1
        return out
    if isinstance(node, yaml.SequenceNode):
        seq = Seq(_convert(n, rows, problems) for n in node.value)
        seq.line = line
        return seq
    out = Map()
    out.line = line
    for key_node, value_node in node.value:
        key = _convert(key_node, rows, problems)
        if key in out:
            problems.append(Problem(
                key.line, key.column, f'"{key}" is given twice'))
        out[key] = _convert(value_node, rows, problems)
    return out
