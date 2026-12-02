#!/usr/bin/env python3
"""Fail-closed validation of CodeQL CSRF path-graph interpretation logs."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_QUERY = re.compile(
    r"Interpreted\s+path[- ]?problem\s+query\b.*?\((?P<rule>[^)]+)\)",
    re.IGNORECASE,
)
_EXPORT = re.compile(r"Exported\s+results\s+to\s+SARIF\s*\(", re.IGNORECASE)
_RULE_CONTEXT = re.compile(
    r"While\s+processing\s+path-problem\s+rule\s+(?P<rule>[^,\s]+)",
    re.IGNORECASE,
)
_GRAPH_NODE = re.compile(
    r"got\s+start\s+node\s+that\s+does\s+not\s+appear\s+in\s+graph"
    r"(?:\s*:\s*(?P<node>[^.\s,]+))?",
    re.IGNORECASE,
)
_SEVERITY = re.compile(r"\b(?:ERROR|WARNING|WARN|NOTE)\s*:", re.IGNORECASE)


def find_path_graph_errors(log_text: str, rule_id: str) -> list[tuple[int, str]]:
    """Find target-rule path-graph failures, including wrapped/annotated log lines.

    GitHub Actions may repeat a raw CodeQL error as an annotation. De-duplicate
    by missing node so the count reflects distinct failures, not presentation copies.
    """
    errors: list[tuple[int, str]] = []
    seen: set[tuple[str, str]] = set()
    current_rule: str | None = None

    for line_number, line in enumerate(log_text.splitlines(), start=1):
        query_match = _QUERY.search(line)
        if query_match:
            current_rule = None

        rule_match = _RULE_CONTEXT.search(line)
        if rule_match:
            current_rule = rule_match.group("rule")

        graph_match = _GRAPH_NODE.search(line)
        detail = line[rule_match.end():].strip(" ,") if rule_match else ""
        explicit_target_error = (
            rule_match is not None
            and rule_match.group("rule") == rule_id
            and _SEVERITY.search(line) is not None
            and bool(detail)
            and graph_match is None
        )
        contextual_graph_error = current_rule == rule_id and graph_match is not None

        if not (explicit_target_error or contextual_graph_error):
            continue

        node = graph_match.group("node") if graph_match else None
        if node:
            key = (rule_id, node.casefold())
        else:
            normalized = re.sub(r"^\s*##\[(?:error|warning|notice)\]\s*", "", line, flags=re.I)
            normalized = re.sub(r"^\S+Z\s+", "", normalized)
            key = (rule_id, normalized.strip().casefold())
        if key in seen:
            continue
        seen.add(key)
        errors.append((line_number, line.strip()))

    return errors


def validate_path_graph_log(log_text: str, rule_id: str) -> list[str]:
    """Require query interpretation and SARIF export, then reject graph errors."""
    problems: list[str] = []
    interpreted = any(match.group("rule") == rule_id for match in _QUERY.finditer(log_text))
    if not interpreted:
        problems.append(f"CodeQL log does not confirm interpretation of {rule_id}")
    if not _EXPORT.search(log_text):
        problems.append("CodeQL log does not confirm SARIF export completion")

    errors = find_path_graph_errors(log_text, rule_id)
    if errors:
        problems.append(f"Found {len(errors)} distinct path-graph export error(s) for {rule_id}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rule", required=True, help="Path-problem rule ID to inspect.")
    parser.add_argument("log_file", type=Path, help="Captured CodeQL interpret-results output.")
    args = parser.parse_args()

    try:
        log_text = args.log_file.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        print(f"::error::Cannot read CodeQL log {args.log_file}: {error}", file=sys.stderr)
        return 1

    problems = validate_path_graph_log(log_text, args.rule)
    errors = find_path_graph_errors(log_text, args.rule)
    for line_number, line in errors:
        print(f"::error file={args.log_file},line={line_number}::{line}", file=sys.stderr)
    for problem in problems:
        print(f"::error::{problem}", file=sys.stderr)
    if problems:
        return 1

    print(f"Confirmed {args.rule} interpretation and SARIF export; no path-graph errors found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
