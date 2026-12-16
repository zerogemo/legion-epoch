# LEGION EPOCH Community 0.3.2

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-zerogemo-legion-epoch-975f9190/badge.svg)](https://www.tensorblock.co/mcp/servers/github-zerogemo-legion-epoch-975f9190)

**An evidence-led control plane for heterogeneous AI-agent fleets.**

EPOCH is not another worker agent. It gives operators a common inventory, capability graph, evidence ledger and lifecycle gate above agents, MCP servers and local services.

## The agent model

Read AGENT_MODEL.md for precise definitions of an agent, super-agent and meta-agent, and the evidence and authority boundaries that EPOCH enforces.

## What it does

- Inventories declared entities and discovers agent-like project folders.
- Scans the home directory and optional additional roots such as /mnt/legion/agents.
- Treats folders as assets, not agents: a valid legion-epoch.json manifest is required for enrollment.
- Reports systemd runtime separately from presence and enrollment.
- Builds a capability graph with declared and observed providers kept separate.
- Records snapshots and decisions in an append-only SHA-256 hash-chained SQLite ledger.
- Produces read-only plans for evidence gaps and capability overlap.
- Provides a loopback-only read-only dashboard.
- Supports isolated candidate tests through Bubblewrap; candidate promotion is never automatic.

## Quick start

Requirements: Linux, Python 3.10+, systemd. Bubblewrap is needed only for isolated candidate workflows.

    cp ecosystem.example.json ecosystem.json
    mkdir -p state workcells/quarantine
    chmod 700 state workcells workcells/quarantine
    python3 -B epoch.py cycle
    python3 -B epoch.py status
    python3 -B epoch.py verify
    python3 -B audit_assets.py --write

Open the dashboard after starting the included user service:

    http://127.0.0.1:8899/

### Additional inventory roots

Set a colon-separated list of roots on Linux:

    export LEGION_EPOCH_AGENT_ROOTS="$HOME:/mnt/legion/agents:/opt/agent-fleet"
    python3 -B epoch.py cycle
    python3 -B audit_assets.py --write

By default, EPOCH scans the home directory and adds /mnt/legion/agents only when that directory exists.

## Agent enrollment

Place legion-epoch.json in an agent project folder. Use AGENT_CONTRACT.md and examples/agent-example/ as the contract reference. A folder without a valid manifest remains unclassified; its runtime is UNOBSERVED.

## Evidence levels

- Declared: supplied by the owner.
- Observed: directory or runtime state visible to the collector.
- E1+: unsigned local liveness/interface evidence.
- E2: independently measured functional evidence with verified signatures.
- E3: producer-signed evidence corroborated by another observer.
- E4: independently verified task outcome.

A passing HTTP probe is not a functional task test. A running service is not proof of quality. Revenue and hours saved remain unverified unless a trusted evidence source verifies them.

## Safety and scope

The standard cycle is read-only with respect to production agents. EPOCH does not start, stop, restart, edit, merge, delete, deploy, publish or automatically promote production agents. Candidate generation is experimental; Bubblewrap is a user-space boundary, not a substitute for a hardened VM or multi-tenant sandbox.

This is a self-hosted single-host community release. It does not claim native runtime adapters, multi-host federation, signed task-outcome producers, production self-healing, security certification, SLA or verified ROI.

## License

MIT. See LICENSE.


## Optional MCP interface

Version 0.3 adds a read-only MCP Streamable HTTP bridge with six tools: fleet status, project search, capability graph, evidence gaps, asset census and audit verification. Install the optional dependency with:

    python3 -m pip install -r requirements-mcp.txt

Run locally:

    python3 -B mcp_server.py --host 127.0.0.1 --port 8912

The endpoint is http://127.0.0.1:8912/mcp. A user-level systemd template is included. The bridge has no tools to execute agents, change services, promote candidates or mutate production. Never expose the loopback server directly to the internet.

## Archive and quarantine accounting (0.3.2)

The current-path census is separate from historical graveyard archives and quarantined folders. Archived and quarantined databases receive read-only SQLite quick checks and table-row counts. Folder-name matches with current paths are review leads only; they do not prove content duplication, recovery safety or live functionality. EPOCH never restores, executes or removes archived/quarantined folders automatically.

The MCP project census exposes both current and archived/quarantined workspace counts. It reports name overlaps as review leads only, without restoring archived projects.

Community 0.3.2 includes archive and quarantine accounting. The release test suite currently passes 53 tests; the MCP bridge was also exercised through a local Streamable HTTP client.

## MCP transport choices (0.3.2)

For local MCP clients such as Claude Desktop, Cursor or a local agent runtime, prefer stdio. Example client configuration is included in MCP_CLIENT_CONFIG_EXAMPLE.json:

    python3 -B mcp_server.py --transport stdio

For a separate local MCP client using Streamable HTTP:

    python3 -B mcp_server.py --transport streamable-http --host 127.0.0.1 --port 8912

Both transports expose the same six read-only tools. The HTTP transport refuses non-loopback bind addresses; do not expose port 8912 directly to the internet.

## Official MCP Registry

LEGION EPOCH is published in the [official Model Context Protocol Registry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.zerogemo%2Flegion-epoch/versions/0.3.2) as `io.github.zerogemo/legion-epoch@0.3.2`.

- [Installable Linux MCPB bundle](https://github.com/zerogemo/legion-epoch/releases/download/mcpb-v0.3.2/legion-epoch-0.3.2.mcpb)
- [Bundle SHA-256](https://github.com/zerogemo/legion-epoch/releases/download/mcpb-v0.3.2/legion-epoch-0.3.2.mcpb.sha256)
- [Published server.json](server.json)

## Installable MCP Bundle (Linux)

LEGION EPOCH can also be installed as a local MCPB extension in hosts that support MCPB 0.4 and the UV runtime. This package connects to an **existing** EPOCH installation; it does not install EPOCH itself or create a fleet.

1. Download the `.mcpb` asset from [LEGION EPOCH releases](https://github.com/zerogemo/legion-epoch/releases).
2. Open it in your MCPB-compatible desktop host.
3. Select the existing `LEGION_EPOCH_V0_1` directory containing `state/latest.json` and `state/epoch.sqlite3`.
4. The host starts the six read-only tools over stdio.

The bundle runs on Linux because the EPOCH host inventory relies on Linux and systemd. It excludes EPOCH's state database, agent workcells, credentials, test fixtures and logs. See [MCPB installation and trust boundaries](MCPB_INSTALL.md).

## Optional community support

The LEGION EPOCH Community release is MIT-licensed and free to use. Optional pay-what-you-want support helps maintain the project and its public releases: [Support LEGION EPOCH](https://gemmo.gumroad.com/l/acoypt?utm_source=github&utm_medium=readme&utm_campaign=epoch_community).
