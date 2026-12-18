"""What is wrong with a place file, and where."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Problem:
    line: int           # 1-based; 0 when it has no place in the file
    column: int         # 1-based; 0 for the whole line
    message: str
    warning: bool = False

    def __str__(self) -> str:
        where = f"{self.line}:{self.column}" if self.column else (
            f"{self.line}" if self.line else "-")
        kind = "warning" if self.warning else "error"
        return f"{where}: {kind}: {self.message}"


class PlaceError(ValueError):
    """A place file that cannot be used, with all that is wrong."""

    def __init__(self, problems: list[Problem], source: str = "") -> None:
        self.problems = problems
        self.source = source
        prefix = f"{source}:" if source else ""
        super().__init__(
            "\n".join(f"{prefix}{p}" for p in problems))

