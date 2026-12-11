# Changelog

## 0.3.1 — 2026-12-12

- Distinguish current agent-project paths from archived graveyard and quarantined projects.
- Inventory archived and quarantined SQLite databases using read-only quick checks; count table rows, file sizes and placeholder-sized databases.
- Report archive name overlaps with current paths as review signals, never as proof that an archive is safe to restore.
- Extend the dashboard and MCP asset-census tool with archive and quarantine summaries.
- Fix MCP product probes to accept both JSON and SSE response bodies and pass the server-negotiated MCP protocol version.
- Add regression coverage for archive, quarantine, JSON/SSE MCP transports and protocol-version negotiation.

No archived or quarantined folder is restored, moved, executed, or deleted.

## 0.3.0 — 2026-12-12

- Add an optional MCP Streamable HTTP interface for local agents and MCP clients.
- Add six read-only tools for fleet status, project discovery, capability coverage, evidence gaps, multi-root census and ledger verification.
- Bind the MCP service to loopback only by default; refuse non-loopback hosts.
- Add a systemd user-service template with read-only filesystem, no-new-privileges, network and resource restrictions.
- Add MCP client integration tests and an optional dependency file.
- Retain multi-root NVMe discovery, explicit manifest enrollment, E1+/E2+ evidence separation and non-mutating governance.

No remote MCP exposure, agent execution, service control, production repair, auto-promotion or data deletion is enabled.

## 0.3.2 — 2026-12-12

- Add stdio transport for local MCP clients alongside loopback-only Streamable HTTP.
- Add an example local MCP client configuration.
- Add transport-selection and non-loopback bind-guard tests.
- Validate HTTP expected-status policy before connecting to the endpoint, so invalid 404/401-style liveness contracts fail deterministically even when no listener exists.
- Keep the same six read-only EPOCH MCP tools in both transports.

No network-exposed MCP listener, arbitrary shell, production service control, agent execution or automatic promotion is introduced.
