# LEGION EPOCH Community — Product Positioning

## Category
Agent ecosystem governance and evidence control plane for self-hosted, heterogeneous agent fleets.

A worker agent performs a task. A super-agent delegates or coordinates tasks. A meta-agent governs the population: identity, capabilities, evidence, lifecycle, risk, and measured value across independent runtimes.

## 0.2 Community capabilities
- Multi-root project discovery for home and user-configured agent directories.
- Explicit manifest-based agent enrollment.
- Systemd runtime observations kept separate from project presence.
- Declared versus observed capability graph.
- Append-only SHA-256 evidence ledger.
- Read-only change plans and evidence-gap reporting.
- Loopback-only fleet dashboard.
- Quarantined candidate templates and isolated test workflow.

## Intended users
- Operators running multiple agent frameworks on Linux.
- Teams integrating MCP servers and custom agents.
- AI workflow builders who need fleet visibility before allowing delegation or autonomous changes.
- Security and SRE teams who need evidence-backed control rather than an agent count inferred from folders.

## Why this differs from an orchestrator
An orchestrator chooses and invokes workers. EPOCH evaluates whether a worker is known, what it is allowed to claim, which evidence supports it, whether its capabilities overlap, and what lifecycle decisions require review.

## Current limitations
This is a self-hosted, single-host community release. Enrollment is manifest-based, not a native OpenClaw/Hermes adapter. Runtime observations rely on systemd where configured. There is no multi-host federation, signed task-outcome producer, independent observer quorum, production canary/rollback qualification, hosted multi-tenant service, automatic repair, security certification, SLA, or verified ROI.

## Commercial routes
- Community release: MIT-licensed source and local self-hosted dashboard.
- Paid adoption work: a separately scoped fleet baseline or workflow-change acceptance pilot. A local scan is not a security certification or proof of customer ROI.


## MCP integration (0.3.2)

The optional read-only Streamable HTTP bridge exposes six tools to local MCP clients: current fleet status, project search, capability graph, evidence gaps and candidate blockers, asset census, and hash-chain verification. It binds to 127.0.0.1 by default. It does not expose a remote service, tool-execution broker, shell, production control, agent restart, promotion or self-repair interface.

## Archive-aware inventory (0.3.2)

The multi-root census distinguishes current project folders, graveyard archives and quarantined folders. It checks SQLite integrity read-only, counts retained rows, surfaces same-name current/archive paths for review, and keeps all archived and quarantined material outside the live agent count.

The product definition of agent, super-agent and meta-agent is normative in AGENT_MODEL.md.

## Local MCP client compatibility (0.3.2)

The optional read-only MCP bridge supports both stdio and Streamable HTTP on loopback. Stdio enables direct integration with local MCP-compatible agent clients without exposing a network listener. The HTTP mode explicitly refuses public bind addresses.
