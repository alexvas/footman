from typing import Any, Any as Dynamic, Literal, Annotated
import typing as t


def direct(a: Any, b: Dynamic, c: t.Any, d: "Any", *args: Any, **kwargs: Dynamic) -> t.Any:
    pass


def ordinary(value: list[str | int]) -> None:
    pass


literal: Literal["object", "Any"]
metadata: Annotated[str, "object"]
