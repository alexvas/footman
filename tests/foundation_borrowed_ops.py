"""Exact P5 exceptions shared by the legacy foundation policy guards."""

import ast

_APPROVED = {
    "DescriptorOps": """
def fsync(self, fd: int) -> None: ...
""",
    "PosixDescriptorOps": """
def fsync(self, fd: int) -> None:
    return os.fsync(fd)

def replaceat(
    self, src_directory_fd: int | None, src_name: str,
    dst_directory_fd: int | None, dst_name: str,
) -> None:
    return os.replace(src_name, dst_name, src_dir_fd=src_directory_fd, dst_dir_fd=dst_directory_fd)
""",
}


def borrowed_policy_nodes(
    filename: str, tree: ast.Module
) -> tuple[set[ast.FunctionDef | ast.AsyncFunctionDef], set[ast.Attribute]]:
    """Recognize only exact methods directly in the two designated classes."""
    if filename != "operations.py":
        return set(), set()
    definitions, attributes = set(), set()
    for name, approved in _APPROVED.items():
        classes = [
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == name
        ]
        if len(classes) != 1:
            continue
        for expected in ast.parse(approved).body:
            assert isinstance(expected, (ast.FunctionDef, ast.AsyncFunctionDef))
            methods = [
                node
                for node in classes[0].body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == expected.name
            ]
            if len(methods) == 1 and ast.dump(methods[0]) == ast.dump(expected):
                definitions.add(methods[0])
                attributes.update(
                    item
                    for item in ast.walk(methods[0])
                    if isinstance(item, ast.Attribute)
                )
    return definitions, attributes


def source_without_borrowed_fsync(filename: str, source: str) -> str:
    """Mask only the verified OS attribute in the text-based authority guard."""
    _, attributes = borrowed_policy_nodes(filename, ast.parse(source))
    lines = source.encode().splitlines(keepends=True)
    token = b"os.fsync"
    for node in attributes:
        if node.attr == "fsync":
            line = lines[node.lineno - 1]
            start = node.col_offset
            assert line[start : start + len(token)] == token
            lines[node.lineno - 1] = (
                line[:start] + b" " * len(token) + line[start + len(token) :]
            )
    return b"".join(lines).decode()
