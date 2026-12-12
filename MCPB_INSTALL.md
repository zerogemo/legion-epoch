# LEGION EPOCH MCP Bundle

This bundle is a local, read-only MCP interface to an **existing Linux LEGION EPOCH installation**. It is not a standalone agent runtime and does not create, start, stop, repair, promote, or delete agents.

## Requirements

- Linux with the EPOCH installation already deployed.
- An existing EPOCH data directory containing both:
  - `state/latest.json`
  - `state/epoch.sqlite3`
- A desktop MCP host with MCPB 0.4 / UV-runtime support and `uv` available.

The installer asks for the existing EPOCH data directory. Do not select `/mnt/legion/agents` or the agent archive; select the folder that contains EPOCH's `state` directory.

## Install

Download the `.mcpb` asset from the [GitHub Releases](https://github.com/zerogemo/legion-epoch/releases) page and open it in a compatible MCPB host. During setup, select your EPOCH installation directory.

The bundle runs:

```sh
uv run --project <bundle-directory> python <bundle-directory>/mcp_server.py \
  --transport stdio --epoch-root <EPOCH-installation-directory>
```

The host/UV runtime resolves and installs the pinned project dependencies from `pyproject.toml`.

## Tools

- `epoch_status`
- `epoch_search_projects`
- `epoch_capability_graph`
- `epoch_evidence_gaps`
- `epoch_project_census`
- `epoch_verify_audit`

All six tools are read-only. They expose existing EPOCH evidence and never execute candidate code or mutate production agents.

## Trust boundaries

A directory is not an enrolled agent. A systemd RUNNING state is not a functional task test. E1+ liveness is not E2 signed functional proof. Declared value is not verified revenue. The bundle does not elevate local EPOCH permissions or provide a remote endpoint.
