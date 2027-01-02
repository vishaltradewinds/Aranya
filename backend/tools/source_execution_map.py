#!/usr/bin/env python3
"""Read-only, source-only Python execution-surface inventory.

This utility parses Python with ast; it never imports target modules, executes
application code, connects to a database, starts subprocesses, or writes files.
It is an inventory aid, not a sound call-graph or security proof.
"""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

SIGNALS = {
    "database": {"create_engine", "engine_from_config", "connect", "execute", "exec_driver_sql", "commit", "rollback", "begin", "begin_nested", "SessionLocal", "init_db", "add", "add_all", "merge", "delete", "flush", "bulk_save_objects", "bulk_insert_mappings", "bulk_update_mappings", "create_all", "drop_all"},
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "create_subprocess_exec", "create_subprocess_shell"},
    "network": {"urlopen", "urlretrieve", "request", "get", "post", "put", "delete", "connect", "publish", "subscribe"},
    "filesystem": {"open", "write_text", "write_bytes", "unlink", "mkdir", "rmdir", "replace", "rename"},
    "object_storage": {"put_object", "get_object", "upload_file", "download_file"},
    "scheduling": {"create_task", "BackgroundTasks", "schedule", "add_job", "AsyncIOScheduler", "APScheduler"},
}
ENV_NAMES = {"getenv", "environ"}
ROUTE_DECORATORS = {"get", "post", "put", "patch", "delete", "websocket", "api_route"}


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        left = dotted(node.value)
        return f"{left}.{node.attr}" if left else node.attr
    if isinstance(node, ast.Call):
        return dotted(node.func)
    return ""


class InventoryVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.imports: set[str] = set()
        self.calls: list[dict[str, object]] = []
        self.routes: list[dict[str, str]] = []
        self.entrypoint = False
        self.env_keys: set[str] = set()
        self.function_stack: list[str] = []
        self.condition_stack: list[str] = []
        self.router_mounts: list[dict[str, object]] = []

    def visit_Import(self, node: ast.Import) -> None:
        self.imports.update(alias.name for alias in node.names)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        prefix = "." * node.level + (node.module or "")
        self.imports.add(prefix)

    def visit_Call(self, node: ast.Call) -> None:
        name = dotted(node.func)
        if name.endswith('.include_router') and node.args:
            router = node.args[0]
            self.router_mounts.append({
                'line': node.lineno,
                'router_expression': ast.unparse(router) if hasattr(ast, 'unparse') else dotted(router),
                'factory': dotted(router.func) if isinstance(router, ast.Call) else dotted(router),
                'conditions': list(self.condition_stack),
            })
        leaf = name.rsplit(".", 1)[-1]
        groups = [group for group, names in SIGNALS.items() if leaf in names]
        if groups or leaf in ENV_NAMES:
            self.calls.append({"line": node.lineno, "function": self.function_stack[-1] if self.function_stack else "<module>", "call": name, "signals": groups or ["environment"]})
        if leaf in ENV_NAMES and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            self.env_keys.add(node.args[0].value)
        self.generic_visit(node)

    def _visit_route_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for decorator in node.decorator_list:
            name = dotted(decorator.func if isinstance(decorator, ast.Call) else decorator)
            leaf = name.rsplit(".", 1)[-1]
            if leaf not in ROUTE_DECORATORS:
                continue
            route = ""
            response_model = ""
            status_code = ""
            if isinstance(decorator, ast.Call):
                if decorator.args and isinstance(decorator.args[0], ast.Constant):
                    route = str(decorator.args[0].value)
                for keyword in decorator.keywords:
                    if keyword.arg in {"response_model", "status_code"}:
                        value = keyword.value
                        rendered = ast.unparse(value) if hasattr(ast, "unparse") else ""
                        if keyword.arg == "response_model":
                            response_model = rendered
                        else:
                            status_code = rendered
            self.routes.append({
                "line": decorator.lineno,
                "function": node.name,
                "method": leaf.upper(),
                "path": route,
                "response_model": response_model,
                "status_code": status_code,
            })
        self.function_stack.append(node.name)
        self.generic_visit(node)
        self.function_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_route_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_route_function(node)

    def visit_If(self, node: ast.If) -> None:
        if isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) and node.test.left.id == "__name__":
            if any(isinstance(op, ast.Eq) for op in node.test.ops):
                self.entrypoint = True
        condition = ast.unparse(node.test) if hasattr(ast, "unparse") else "<conditional>"
        self.condition_stack.append(condition)
        for statement in node.body:
            self.visit(statement)
        self.condition_stack.pop()
        if node.orelse:
            self.condition_stack.append(f"NOT ({condition})")
            for statement in node.orelse:
                self.visit(statement)
            self.condition_stack.pop()


def scan(path: Path, root: Path) -> dict[str, object]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        return {"path": path.relative_to(root).as_posix(), "parse_error": type(exc).__name__}
    visitor = InventoryVisitor()
    visitor.visit(tree)
    return {
        "path": path.relative_to(root).as_posix(),
        "lines": len(source.splitlines()),
        "imports": sorted(visitor.imports),
        "entrypoint_guard": visitor.entrypoint,
        "routes": sorted(visitor.routes, key=lambda item: (item["line"], item["path"])),
        "environment_keys": sorted(visitor.env_keys),
        "side_effect_signals": sorted(visitor.calls, key=lambda item: (item["line"], item["call"])),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", choices=("json", "summary"), default="json")
    args = parser.parse_args()
    root = args.root.resolve()
    scan_roots = [root / "backend", root / "infra"]
    scan_roots = [path for path in scan_roots if path.is_dir()]
    if not scan_roots:
        parser.error(f"expected backend/ or infra/ under --root: {root}")
    paths = sorted({
        path
        for scan_root in scan_roots
        for path in scan_root.rglob("*.py")
        if not any(part in {".git", ".venv", "venv", "__pycache__", "node_modules"} for part in path.parts)
    })
    records = [scan(path, root) for path in paths]
    if args.output == "summary":
        print(f"scan_roots={','.join(path.relative_to(root).as_posix() for path in scan_roots)}")
        print(f"python_files={len(records)}")
        print(f"parse_errors={sum('parse_error' in item for item in records)}")
        print(f"entrypoint_guards={sum(bool(item.get('entrypoint_guard')) for item in records)}")
        for group in SIGNALS:
            count = sum(any(group in call.get("signals", []) for call in item.get("side_effect_signals", [])) for item in records)
            print(f"{group}_files={count}")
    else:
        print(json.dumps({"root": str(root), "scan_roots": [path.relative_to(root).as_posix() for path in scan_roots], "files": records}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
