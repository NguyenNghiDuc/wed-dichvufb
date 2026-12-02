"""Tests for the fail-closed CodeQL path-graph log guard."""

from __future__ import annotations

import unittest

from check_codeql_path_graph_log import find_path_graph_errors, validate_path_graph_log


class CodeQLPathGraphLogTest(unittest.TestCase):
    RULE = "java/csrf-unprotected-request-type"
    CLEAN_LOG = (
        'Interpreted pathproblem query "HTTP request type unprotected from CSRF" '
        f'({RULE}) at path /tmp/results.bqrs.\n'
        "Exported results to SARIF (131ms).\n"
    )

    def test_detects_missing_start_node_error_with_runner_prefix(self) -> None:
        log = (
            "2026-12-01T04:19:36.702Z ERROR: While processing path-problem rule "
            f"{self.RULE}, got start node that does not appear in graph: loginPage."
        )
        errors = find_path_graph_errors(log, self.RULE)
        self.assertEqual(len(errors), 1)
        self.assertIn("loginPage", errors[0][1])

    def test_ignores_errors_for_other_rules(self) -> None:
        log = (
            "ERROR: While processing path-problem rule java/unvalidated-url-forward, "
            "got start node that does not appear in graph: forward."
        )
        self.assertEqual(find_path_graph_errors(log, self.RULE), [])

    def test_accepts_clean_log(self) -> None:
        self.assertEqual(validate_path_graph_log(self.CLEAN_LOG, self.RULE), [])

    def test_detects_multiple_distinct_errors(self) -> None:
        log = "\n".join(
            f"ERROR: While processing path-problem rule {self.RULE}, missing node: {name}."
            for name in ("loginPage", "registerPage", "edit")
        )
        self.assertEqual(len(find_path_graph_errors(log, self.RULE)), 3)

    def test_deduplicates_github_error_annotation(self) -> None:
        raw = (
            f"ERROR: While processing path-problem rule {self.RULE}, "
            "got start node that does not appear in graph: loginPage."
        )
        annotation = f"##[error]{raw}"
        self.assertEqual(len(find_path_graph_errors(raw + "\n" + annotation, self.RULE)), 1)

    def test_detects_warning_level_graph_error(self) -> None:
        log = (
            f"WARNING: While processing path-problem rule {self.RULE}, "
            "got start node that does not appear in graph: loginPage."
        )
        self.assertEqual(len(find_path_graph_errors(log, self.RULE)), 1)

    def test_detects_note_level_multiline_graph_error_in_rule_context(self) -> None:
        log = (
            f"NOTE: While processing path-problem rule {self.RULE},\n"
            "  got start node that does not appear in graph: registerPage.\n"
        )
        self.assertEqual(len(find_path_graph_errors(log, self.RULE)), 1)

    def test_does_not_attribute_other_rule_graph_error_to_csrf(self) -> None:
        log = (
            f"ERROR: While processing path-problem rule java/unvalidated-url-forward,\n"
            "  got start node that does not appear in graph: forward.\n"
        )
        self.assertEqual(find_path_graph_errors(log, self.RULE), [])

    def test_unrelated_error_does_not_create_false_positive(self) -> None:
        log = self.CLEAN_LOG + "ERROR: Maven dependency warning\n"
        self.assertEqual(validate_path_graph_log(log, self.RULE), [])

    def test_missing_query_interpretation_fails_closed(self) -> None:
        problems = validate_path_graph_log("Exported results to SARIF (10ms).", self.RULE)
        self.assertIn(f"CodeQL log does not confirm interpretation of {self.RULE}", problems)

    def test_missing_sarif_export_fails_closed(self) -> None:
        problems = validate_path_graph_log(self.CLEAN_LOG.split("Exported results")[0], self.RULE)
        self.assertIn("CodeQL log does not confirm SARIF export completion", problems)

    def test_missing_query_and_export_fails_closed(self) -> None:
        self.assertEqual(
            validate_path_graph_log("CodeQL completed without details.", self.RULE),
            [
                f"CodeQL log does not confirm interpretation of {self.RULE}",
                "CodeQL log does not confirm SARIF export completion",
            ],
        )


if __name__ == "__main__":
    unittest.main()
