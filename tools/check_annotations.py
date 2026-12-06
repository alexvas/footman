#!/usr/bin/env python3
"""Check prohibited annotation types; Ruff ANN401 checks direct signature Any.

With no arguments, scan Python files under src, tools, and tests. Explicit file
or directory arguments override those defaults. This is a syntactic check, not
an alias resolver or a substitute for Ruff's annotation checks.
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

DEFAULT_PATHS = (Path("src"), Path("tools"), Path("tests"))


class AnnotationChecker(ast.NodeVisitor):
    """Collect imports and inspect annotation expressions in a single file."""

    def __init__(self, path: Path, tree: ast.Module) -> None:
        self.path = path
        self.any_names = {"Any"}
        self.object_names = {"object"}
        self.typing_modules = {"typing"}
        self.builtins_modules = {"builtins"}
        self.diagnostics: list[tuple[int, int, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "typing":
                        self.typing_modules.add(alias.asname or alias.name)
                    elif alias.name == "builtins":
                        self.builtins_modules.add(alias.asname or alias.name)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if node.module == "typing" and alias.name == "Any":
                        self.any_names.add(alias.asname or alias.name)
                    elif node.module == "builtins" and alias.name == "object":
                        self.object_names.add(alias.asname or alias.name)

    def kind(self, node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            if node.id in self.any_names:
                return "Any"
            if node.id in self.object_names:
                return "object"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.attr == "Any" and node.value.id in self.typing_modules:
                return "Any"
            if node.attr == "object" and node.value.id in self.builtins_modules:
                return "object"
        return None

    def check_annotation(self, annotation: ast.expr, *, signature: bool) -> None:
        def inspect(node: ast.AST, *, root: bool = False) -> None:
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                try:
                    parsed = ast.parse(node.value, mode="eval").body
                except SyntaxError:
                    return
                inspect(parsed, root=root)
                return
            kind = self.kind(node)
            if kind is not None:
                if not (signature and root and kind == "Any"):
                    self.diagnostics.append(
                        (annotation.lineno, annotation.col_offset + 1, kind)
                    )
                return
            # Literal values and Annotated metadata are values, not types.
            if isinstance(node, ast.Subscript):
                inspect(node.value)
                name = (
                    node.value.id
                    if isinstance(node.value, ast.Name)
                    else node.value.attr
                    if isinstance(node.value, ast.Attribute)
                    else ""
                )
                if name == "Literal":
                    return
                if name == "Annotated" and isinstance(node.slice, ast.Tuple):
                    if node.slice.elts:
                        inspect(node.slice.elts[0])
                    return
                inspect(node.slice)
                return
            for child in ast.iter_child_nodes(node):
                inspect(child)

        inspect(annotation, root=True)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        args = node.args
        for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
            if arg.annotation is not None:
                self.check_annotation(arg.annotation, signature=True)
        for arg in (args.vararg, args.kwarg):
            if arg is not None and arg.annotation is not None:
                self.check_annotation(arg.annotation, signature=True)
        if node.returns is not None:
            self.check_annotation(node.returns, signature=True)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self.check_annotation(node.annotation, signature=False)
        self.generic_visit(node)


def python_files(paths: list[Path]) -> list[Path]:
    files: set[Path] = set()
    for path in paths:
        if path.is_dir():
            files.update(path.rglob("*.py"))
        elif path.is_file() and path.suffix == ".py":
            files.add(path)
        else:
            raise ValueError(f"not a Python file or directory: {path}")
    return sorted(files)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths", nargs="*", type=Path, help="Python files or directories"
    )
    args = parser.parse_args()
    try:
        files = python_files(args.paths or list(DEFAULT_PATHS))
        failed = False
        for path in files:
            try:
                source = path.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(path))
            except (OSError, UnicodeError, SyntaxError) as exc:
                print(f"{path}: {exc}", file=sys.stderr)
                failed = True
                continue
            checker = AnnotationChecker(path, tree)
            checker.visit(tree)
            for line, column, kind in sorted(checker.diagnostics):
                print(f"{path}:{line}:{column}: prohibited annotation type {kind}")
                failed = True
        return int(failed)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
