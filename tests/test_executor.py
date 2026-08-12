"""Regression tests for tool command building.

Covers the three bug classes fixed during the lab assessment:
- dnsx ``-l`` (list file) flag written as ``-l <host>`` instead of being
  appended as a bare positional (which dnsx ignores).
- assetfinder ``--subs-only`` emitted exactly once (duplicate flag bug).
- host extraction: tools that expect a host must never receive the full
  URL; naabu keeps the host:port pair.
"""

from ares.tools.network.dnsx import DNSxTool
from ares.tools.network.naabu import NaabuTool
from ares.tools.network.nmap import NmapTool
from ares.tools.recon.assetfinder import AssetfinderTool

URL = "http://127.0.0.1:8080"


class TestDNSx:
    def test_host_via_list_flag(self):
        cmd = DNSxTool().build_command(URL)
        assert cmd == ["dnsx", "-silent", "-l", "127.0.0.1"]

    def test_no_bare_positional_target(self):
        cmd = DNSxTool().build_command(URL)
        assert "http://127.0.0.1:8080" not in cmd


class TestAssetfinder:
    def test_subs_only_flag_once(self):
        cmd = AssetfinderTool().build_command(URL)
        assert cmd == ["assetfinder", "--subs-only", "127.0.0.1"]
        assert cmd.count("--subs-only") == 1

    def test_url_scheme_stripped(self):
        cmd = AssetfinderTool().build_command(URL)
        assert "http" not in cmd


class TestNmap:
    def test_host_extracted_from_url(self):
        cmd = NmapTool().build_command(URL, unprivileged=True)
        assert "127.0.0.1" in cmd
        assert "http://" not in " ".join(cmd)


class TestNaabu:
    def test_keeps_host_port_pair(self):
        cmd = NaabuTool().build_command(URL)
        assert cmd == ["naabu", "-host", "127.0.0.1:8080", "-json", "-silent"]

