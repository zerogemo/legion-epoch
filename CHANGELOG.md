# Changelog

## 0.3.0 — 2026-12-12

- Add an optional MCP Streamable HTTP interface for local agents and MCP clients.
- Add six read-only tools for fleet status, project discovery, capability coverage, evidence gaps, multi-root census and ledger verification.
- Bind the MCP service to loopback only by default; refuse non-loopback hosts.
- Add a systemd user-service template with read-only filesystem, no-new-privileges, network and resource restrictions.
- Add MCP client integration tests and an optional dependency file.
- Retain multi-root NVMe discovery, explicit manifest enrollment, E1+/E2+ evidence separation and non-mutating governance.

No remote MCP exposure, agent execution, service control, production repair, auto-promotion or data deletion is enabled.
