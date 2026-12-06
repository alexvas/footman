from typing import Any as Dynamic
from builtins import object as Root
import typing as t
import builtins as b


def invalid(a: object, b: Root, c: b.object, d: list[Dynamic], e: "list[t.Any]") -> list[object]:
    pass


one: Dynamic
two: t.Any
three: "object"
four: list["Any"]
