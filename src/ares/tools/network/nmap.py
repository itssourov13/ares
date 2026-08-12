"""Nmap tool implementation."""

from __future__ import annotations

from typing import Any

from ares.config.defaults import DEFAULT_RETRIES
from ares.tools.base import BaseTool, ToolCapability, ToolResult
from ares.utils.helpers import extract_host


class NmapTool(BaseTool):
    name = "nmap"
    description = "Network discovery, port scanning, and service/version detection"
    category = "network"
    is_aggressive = True
    output_format = "xml"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        timing = kwargs.get("timing", "T4")
        args = ["nmap"]
        if kwargs.get("unprivileged"):
            args.append("--unprivileged")
        if kwargs.get("no_ping", True):
            args.append("-Pn")
        args.append(f"-{timing}")
        args.extend(["-sV", "-sC"])
        if not kwargs.get("unprivileged"):
            args.append("-O")  # requires root; aborts the scan when unprivileged
        args.extend(["-oX", "-", extract_host(target)])
        if kwargs.get("top_ports"):
            args.extend(["--top-ports", str(kwargs["top_ports"])])
        elif kwargs.get("ports"):
            args.extend(["-p", str(kwargs["ports"])])
        else:
            args.extend(["-p", "1-10000"])
        if kwargs.get("scripts"):
            args.append(f"--script={kwargs['scripts']}")
        return args

    async def execute(
        self,
        target: str,
        *,
        timeout: int | None = None,
        retries: int = DEFAULT_RETRIES,
        env: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> ToolResult:
        """Execute nmap, retrying with ``--unprivileged`` when the sandbox
        cannot determine a route for a privileged scan (e.g. no default
        route), which otherwise makes nmap fail with "No targets were
        specified" / "setup_target" and scan zero hosts."""
        if kwargs.get("unprivileged"):
            return await super().execute(target, timeout=timeout, retries=retries, env=env, **kwargs)

        result = await super().execute(target, timeout=timeout, retries=1, env=env, **kwargs)
        stderr = result.stderr or ""
        route_failed = "No targets were specified" in stderr or "setup_target" in stderr
        if route_failed:
            # nmap may still exit 0 after failing to resolve the target,
            # so the stderr markers must be checked regardless of rc.
            self._logger.warning("nmap target resolution failed; retrying with --unprivileged")
            kwargs["unprivileged"] = True
            return await super().execute(target, timeout=timeout, retries=retries, env=env, **kwargs)
        if result.success:
            return result
        return await super().execute(target, timeout=timeout, retries=retries, env=env, **kwargs)

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        try:
            import xml.etree.ElementTree as ET
            root = ET.fromstring(result.stdout)
            for host in root.findall(".//host"):
                ip = host.find("address")
                ip_str = ip.get("addr", "") if ip is not None else ""
                for port in host.findall(".//port"):
                    state = port.find("state")
                    if state is not None and state.get("state") == "open":
                        service = port.find("service")
                        findings.append({
                            "ip": ip_str,
                            "port": port.get("portid"),
                            "protocol": port.get("protocol"),
                            "service": service.get("name", "") if service is not None else "",
                            "version": service.get("version", "") if service is not None else "",
                            "type": "open_port",
                        })
        except Exception:
            for line in result.lines:
                if "/tcp" in line and "open" in line:
                    findings.append({"raw": line, "type": "port_line"})
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("port_scan", "TCP/UDP port discovery", ["-sS", "-sU"], "xml", True, False, True),
            ToolCapability("service_detection", "Service and version fingerprinting", ["-sV"], "xml", True, False, True),
        ]



