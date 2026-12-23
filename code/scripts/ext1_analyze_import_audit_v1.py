#!/usr/bin/env python
"""ext1 analyze-stage import audit v1 (instruction CC_instruction_ext1_analyze_fix_v1.md, F2). No data is read.

Run with the analysis environment's python (/data1/test/venvs/b31-probe/bin/python):
  1. static: every import statement (module level AND inside functions/methods) of scripts/ext1_analysis_v4.py and of
     every local module (scripts/*.py) it imports, transitively. Each statement is marked `on_analyze_path` when it is at
     module level of a module the analyze stage loads, or inside a function the analyze stage can call: the call graph
     starts at cmd_analyze and follows names called in function bodies, within a module and across local modules
     (alias.function for `import X as alias`, and `from X import f`);
  2. dynamic: each imported module name is imported in this interpreter; `from X import a` names are checked to exist;
  3. writes artifacts/ext1_analyze_fix_records/import_audit_v1.json (refuses to overwrite).
  --target=ext1_analysis_v3 (check of the audit itself: it must report the 2026-12-07 failure) writes
  import_audit_v1.ext1_analysis_v3.json; run it with PYTHONPATH=<ReadyNeuro>/src, the path v3 inserts at run time.
"""

from __future__ import annotations

import ast
import importlib
import json
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
TARGET = "ext1_analysis_v4"
OUT = REPO / "artifacts" / "ext1_analyze_fix_records" / "import_audit_v1.json"
sys.path.insert(0, str(SCRIPTS))


def is_local(mod: str) -> bool:
    return (SCRIPTS / f"{mod.split('.')[0]}.py").exists()


class Mod:
    def __init__(self, name: str):
        self.name = name
        self.tree = ast.parse((SCRIPTS / f"{name}.py").read_text())
        self.funcs = {}                       # qualified name -> node (functions, classes, methods as Class.method)
        for n in self.tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.funcs[n.name] = n
        self.imports = []                     # {module, names, function (outermost def/class, None = module), line}

        def visit(node, owner):
            for ch in ast.iter_child_nodes(node):
                o = owner
                if owner is None and isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    o = ch.name
                if isinstance(ch, ast.Import):
                    self.imports.extend({"module": a.name, "alias": a.asname or a.name.split(".")[0], "names": None,
                                         "function": owner, "line": ch.lineno} for a in ch.names)
                elif isinstance(ch, ast.ImportFrom) and ch.level == 0:
                    self.imports.append({"module": ch.module, "alias": None, "names": [(a.name, a.asname or a.name) for a in ch.names],
                                         "function": owner, "line": ch.lineno})
                visit(ch, o)
        visit(self.tree, None)

    def callees(self, f: str) -> tuple[set[str], set[tuple[str, str]]]:
        """(same-module functions, (local module, function)) referenced in f's body."""
        same, other = set(), set()
        aliases = {i["alias"]: i["module"] for i in self.imports if i["alias"] and is_local(i["module"])}
        from_names = {asn: (i["module"], n) for i in self.imports if i["names"] and is_local(i["module"]) for n, asn in i["names"]}
        for n in ast.walk(self.funcs[f]):
            if isinstance(n, ast.Name):
                if n.id in self.funcs:
                    same.add(n.id)
                if n.id in from_names:
                    other.add(from_names[n.id])
            elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in aliases:
                other.add((aliases[n.value.id], n.attr))
        return same, other


def main() -> int:
    global TARGET, OUT
    for a in sys.argv[1:]:
        if a.startswith("--target="):
            TARGET = a.split("=", 1)[1]
            OUT = OUT.with_name(f"import_audit_v1.{TARGET}.json")
    if OUT.exists():
        sys.exit(f"{OUT} exists")
    mods: dict[str, Mod] = {}

    def get(name):
        if name not in mods:
            mods[name] = Mod(name)
        return mods[name]
    # every local module reachable through any import (transitively)
    todo = [TARGET]
    while todo:
        m = get(todo.pop())
        for i in m.imports:
            top = i["module"].split(".")[0]
            if is_local(top) and top not in mods:
                todo.append(top)
    # call graph from cmd_analyze
    reached, todo = set(), [(TARGET, "cmd_analyze")]
    loaded = {TARGET}
    while todo:
        mod, f = todo.pop()
        if (mod, f) in reached or f not in get(mod).funcs:
            continue
        reached.add((mod, f))
        same, other = get(mod).callees(f)
        todo += [(mod, g) for g in same]
        for om, g in other:
            loaded.add(om.split(".")[0])
            todo.append((om.split(".")[0], g))
    # modules whose module-level code runs in the analyze stage: TARGET, local modules imported by reached functions or at
    # module level of a loaded module (transitively)
    changed = True
    while changed:
        changed = False
        for name in list(loaded):
            for i in get(name).imports:
                top = i["module"].split(".")[0]
                if is_local(top) and top not in loaded and (i["function"] is None or (name, i["function"]) in reached):
                    loaded.add(top)
                    changed = True
    rows = []
    for name, m in sorted(mods.items()):
        for i in m.imports:
            on = name in loaded and (i["function"] is None or (name, i["function"]) in reached)
            rows.append({"imported_by": name, "module": i["module"], "names": [n for n, _ in i["names"]] if i["names"] else None,
                         "function": i["function"], "line": i["line"], "on_analyze_path": on})
    results = {}
    for mod in sorted({r["module"] for r in rows}):
        try:
            m = importlib.import_module(mod)
            results[mod] = {"ok": True, "file": getattr(m, "__file__", None)}
        except BaseException as e:                                   # noqa: BLE001 (report every failure)
            results[mod] = {"ok": False, "error": f"{type(e).__name__}: {e}", "traceback_tail": traceback.format_exc().splitlines()[-3:]}
    for r in rows:
        r["import_ok"] = results[r["module"]]["ok"]
        r["missing_names"] = []
        if r["names"] and r["import_ok"]:
            m = importlib.import_module(r["module"])
            for n in r["names"]:
                if not hasattr(m, n):
                    try:
                        importlib.import_module(f"{r['module']}.{n}")
                    except BaseException:                            # noqa: BLE001
                        r["missing_names"].append(n)
    fail = [r for r in rows if not r["import_ok"] or r["missing_names"]]
    rec = {"interpreter": sys.executable, "python": sys.version.split()[0], "target": f"scripts/{TARGET}.py",
           "functions_reached_from_cmd_analyze": sorted(f"{m}.{f}" for m, f in reached),
           "local_modules_loaded_by_analyze": sorted(loaded), "local_modules_scanned": sorted(mods),
           "n_import_statements": len(rows), "n_on_analyze_path": sum(r["on_analyze_path"] for r in rows),
           "modules": results, "failures_on_analyze_path": [r for r in fail if r["on_analyze_path"]],
           "failures_off_analyze_path": [r for r in fail if not r["on_analyze_path"]],
           "import_statements": rows}
    rec["analyze_path_all_ok"] = not rec["failures_on_analyze_path"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1, default=str))
    print(json.dumps({k: rec[k] for k in ("interpreter", "local_modules_loaded_by_analyze", "n_import_statements", "n_on_analyze_path",
                                          "analyze_path_all_ok")}, indent=1))
    print("failures on the analyze path:", [(r["imported_by"], r["function"], r["line"], r["module"]) for r in rec["failures_on_analyze_path"]])
    print("failures off the analyze path:", sorted({(r["imported_by"], r["function"], r["module"]) for r in rec["failures_off_analyze_path"]}))
    print(f"-> {OUT}")
    return 0 if rec["analyze_path_all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
