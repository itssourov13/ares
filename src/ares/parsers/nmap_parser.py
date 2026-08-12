"""Parser for nmap output (normal and ``-oX`` XML)."""

from __future__ import annotations

import re
from typing import Any

from ares.parsers.base import BaseParser, ParseResult


_PORT_RE = re.compile(
    r"^(\d+)/(tcp|udp)\s+(\S+)\s+(\S+)\s+(.*)$"
)
_TRACEROUTE_RE = re.compile(r"^TRACEROUTE", re.IGNORECASE)


class NmapParser(BaseParser):
    """Parse nmap textual output into host/port/service entries."""

    name = "nmap"

    def parse(self, output: str, **kwargs: Any) -> ParseResult:
        entries: list[dict[str, Any]] = []
        current_host: str | None = None
        current_status = "up"
        in_ports = False

        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            host_match = re.match(r"Nmap scan report for (.+)", line)
            if host_match:
                current_host = host_match.group(1)
                in_ports = False
                continue
            if line.startswith("Host is"):
                current_status = line.split("(")[0].replace("Host is", "").strip()
                continue
            if _TRACEROUTE_RE.match(line) or line.startswith("PORT"):
                in_ports = True
                continue

            port_match = _PORT_RE.match(line)
            if port_match and in_ports:
                port, proto, state, service, version = port_match.groups()
                entries.append({
                    "host": current_host or "",
                    "port": int(port),
                    "protocol": proto,
                    "state": state,
                    "service": service,
                    "version": version.strip(),
                    "status": current_status,
                })
                continue

            # NSE script output: "| vulners: ..." or "|_http-title: ..."
            if in_ports and line.startswith("|"):
                script_line = line.lstrip("|").strip()
                if entries and script_line:
                    last = entries[-1]
                    last.setdefault("scripts", []).append(script_line)

        return ParseResult(tool=self.name, entries=entries, raw=output)


class NmapXmlParser(BaseParser):
    """Parse nmap ``-oX`` XML output."""

    name = "nmap_xml"

    def parse(self, output: str, **kwargs: Any) -> ParseResult:
        entries: list[dict[str, Any]] = []
        import xml.etree.ElementTree as ET

        try:
            root = ET.fromstring(output)
        except ET.ParseError as exc:
            return ParseResult(tool=self.name, entries=[], raw=output, error=str(exc))

        for host in root.iter("host"):
            host_entry: dict[str, Any] = {"host": "", "status": "", "ports": []}
            addr = host.find("address")
            if addr is not None:
                host_entry["host"] = addr.get("addr", "")
            status = host.find("status")
            if status is not None:
                host_entry["status"] = status.get("state", "")
            for port_elem in host.iter("port"):
                port_id = port_elem.get("portid", "")
                protocol = port_elem.get("protocol", "")
                state_el = port_elem.find("state")
                state = state_el.get("state", "") if state_el is not None else ""
                service_el = port_elem.find("service")
                service = service_el.get("name", "") if service_el is not None else ""
                version = service_el.get("version", "") if service_el is not None else ""
                host_entry["ports"].append({
                    "port": port_id,
                    "protocol": protocol,
                    "state": state,
                    "service": service,
                    "version": version,
                })
            if host_entry["host"]:
                entries.append(host_entry)

        return ParseResult(tool=self.name, entries=entries, raw=output)

