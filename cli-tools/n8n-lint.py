#!/usr/bin/env python3
"""Validate an n8n workflow JSON export and warn if error handling is thin.

Stdlib only. Does not print or generate a full workflow — it only lints one.

  python3 cli-tools/n8n-lint.py path/to/workflow.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ERROR_TYPE_HINTS = (
    "n8n-nodes-base.errorTrigger",
    "errorTrigger",
    "n8n-nodes-base.stopAndError",
    "stopAndError",
)


def as_list_nodes(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = workflow.get("nodes")
    if not isinstance(nodes, list):
        return []
    return [n for n in nodes if isinstance(n, dict)]


def lint(workflow: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    warnings: list[str] = []

    if "nodes" not in workflow:
        errors.append("Missing top-level 'nodes' array.")
    if "connections" not in workflow:
        errors.append("Missing top-level 'connections' object.")

    nodes = as_list_nodes(workflow)
    if "nodes" in workflow and not nodes:
        errors.append("'nodes' is empty — not a usable workflow.")

    names = []
    types = []
    for i, node in enumerate(nodes):
        name = node.get("name")
        ntype = str(node.get("type", ""))
        if not name:
            errors.append(f"Node index {i} has no 'name'.")
        else:
            names.append(str(name))
        if not ntype:
            errors.append(f"Node {name!r} (index {i}) has no 'type'.")
        types.append(ntype.lower())
        if "parameters" not in node:
            warnings.append(f"Node {name!r} has no 'parameters' object.")

    if names and len(names) != len(set(names)):
        warnings.append("Duplicate node names — n8n connections may be ambiguous.")

    connections = workflow.get("connections")
    if connections is not None and not isinstance(connections, dict):
        errors.append("'connections' must be an object.")
    elif isinstance(connections, dict) and nodes:
        connected = set()
        for src, spec in connections.items():
            connected.add(str(src))
            if not isinstance(spec, dict):
                warnings.append(f"connections[{src!r}] is not an object.")
                continue
            for bucket in spec.values():
                if not isinstance(bucket, list):
                    continue
                for group in bucket:
                    if not isinstance(group, list):
                        continue
                    for edge in group:
                        if isinstance(edge, dict) and edge.get("node"):
                            connected.add(str(edge["node"]))
        dangling = [n for n in names if n not in connected]
        if len(names) > 1 and dangling:
            warnings.append(
                "Nodes never referenced in connections: " + ", ".join(dangling[:8])
            )

    type_blob = " ".join(types)
    has_error_node = any(hint.lower() in type_blob for hint in ERROR_TYPE_HINTS)
    settings = workflow.get("settings") if isinstance(workflow.get("settings"), dict) else {}
    has_error_workflow = bool(settings.get("errorWorkflow"))
    continue_on_fail = any(
        node.get("continueOnFail") or (node.get("onError") in {"continueErrorOutput", "continueRegularOutput"})
        for node in nodes
    )

    httpish = [n for n in nodes if "httprequest" in str(n.get("type", "")).lower()]
    if not has_error_node and not has_error_workflow:
        warnings.append(
            "No Error Trigger node and no settings.errorWorkflow — "
            "failures may fail silently in production bursts."
        )
    if httpish and not continue_on_fail and not has_error_node:
        warnings.append(
            "HTTP Request node(s) present without continueOnFail / error output — "
            "Ollama timeouts can stall the whole execution."
        )
    if not any("webhook" in str(n.get("type", "")).lower() for n in nodes):
        warnings.append("No Webhook node detected — bench against --url may not match this file.")

    return [f"ERROR: {e}" for e in errors] + [f"WARN: {w}" for w in warnings]


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint an n8n workflow JSON export.")
    parser.add_argument("workflow", help="Path to .json workflow export")
    args = parser.parse_args()
    path = Path(args.workflow)
    if not path.is_file():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 1
    if not isinstance(data, dict):
        print("ERROR: workflow root must be a JSON object.", file=sys.stderr)
        return 1

    findings = lint(data)
    node_count = len(as_list_nodes(data))
    print(f"file: {path}")
    print(f"nodes: {node_count}")
    if not findings:
        print("OK: JSON looks like an n8n workflow; error-handling hints present.")
        return 0
    for line in findings:
        print(line)
    has_error = any(line.startswith("ERROR:") for line in findings)
    return 1 if has_error else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        sys.exit(130)
