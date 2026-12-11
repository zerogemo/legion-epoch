# LEGION EPOCH Community 0.3.0

**An evidence-led control plane for heterogeneous AI-agent fleets.**

EPOCH is not another worker agent. It gives operators a common inventory, capability graph, evidence ledger and lifecycle gate above agents, MCP servers and local services.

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
