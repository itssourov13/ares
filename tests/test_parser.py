"""Regression tests for LLM JSON extraction and finding deduplication."""

from ares.llm.base import _dedupe_findings, _extract_balanced_array


class TestExtractBalancedArray:
    """The extraction must stop at the *balanced* array close bracket, not
    over-capture into the trailing 'Return JSON' template (which contains
    its own ``[...]`` placeholder)."""

    def test_returns_array_before_trailing_template(self):
        text = (
            'FINDINGS: [{"title": "Open port 4000", "severity": "info"}]\n\n'
            'Return JSON list of findings:\n'
            '[{"title":"","severity":"","evidence":"","type":"","tool":"nmap"}]'
        )
        raw = _extract_balanced_array(text)
        assert raw == '[{"title": "Open port 4000", "severity": "info"}]'

    def test_handles_nested_brackets_inside_strings(self):
        text = (
            'FINDINGS: [{"title": "x [y] z", "evidence": "[escaped \\"]"}]\n'
            'Return JSON: [{"title": ""}]'
        )
        raw = _extract_balanced_array(text)
        assert raw.startswith('[{"title": "x [y] z"')

    def test_returns_empty_when_label_missing(self):
        assert _extract_balanced_array("no findings here") == ""

    def test_returns_empty_when_array_unterminated(self):
        text = 'FINDINGS: [{"title": "broken"}\nReturn JSON: [{"title": ""}]'
        assert _extract_balanced_array(text) == ""


class TestDedupeFindings:
    """Parser output dicts carry no title; keying on (title, target) alone
    would collapse every parser finding into one."""

    def test_untitled_parser_findings_are_kept_distinct(self):
        findings = [
            {"tool": "nmap", "type": "open_port", "port": "4000", "ip": "127.0.0.1"},
            {"tool": "nmap", "type": "open_port", "port": "8080", "ip": "127.0.0.1"},
            {"tool": "naabu", "type": "open_port", "port": "8080", "ip": "127.0.0.1"},
        ]
        deduped = _dedupe_findings(findings)
        assert len(deduped) == 3

    def test_identical_untitled_findings_collapse(self):
        findings = [
            {"tool": "nmap", "type": "open_port", "port": "4000", "ip": "127.0.0.1"},
            {"tool": "nmap", "type": "open_port", "port": "4000", "ip": "127.0.0.1"},
        ]
        deduped = _dedupe_findings(findings)
        assert len(deduped) == 1

    def test_titled_findings_key_on_title_and_target(self):
        findings = [
            {"title": "Open port", "target": "127.0.0.1:4000", "tool": "nmap"},
            {"title": "Open port", "target": "127.0.0.1:8080", "tool": "nmap"},
            {"title": "Open port", "target": "127.0.0.1:8080", "tool": "naabu"},
        ]
        deduped = _dedupe_findings(findings)
        assert len(deduped) == 2

