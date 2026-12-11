# Install EPOCH Community 0.3.2

## Requirements

- Linux with systemd (Ubuntu 22.04+ recommended).
- Python 3.10+; core inventory and ledger use the standard library.
- Bubblewrap (bwrap) for isolated candidate execution.
- Optional Ollama for local candidate synthesis.

## Setup

    unzip legion-epoch-community-0.3.2.zip
    cd LEGION_EPOCH_COMMUNITY_0.3.2
    cp ecosystem.example.json ecosystem.json
    mkdir -p state workcells/quarantine
    chmod 700 state workcells workcells/quarantine

Adjust ecosystem.json to your own declared agents and services. Do not copy production secrets into this file.

## Inventory roots

Default roots are HOME plus /mnt/legion/agents when present. Override or extend them with a colon-separated environment variable:

    export LEGION_EPOCH_AGENT_ROOTS="$HOME:/mnt/legion/agents:/opt/agents"

## Run and verify

    python3 -B -m unittest discover -s tests -v
    python3 -B epoch.py cycle
    python3 -B epoch.py status
    python3 -B epoch.py verify
    python3 -B audit_assets.py --write

The latest audit receipt is saved under state/asset_audit_latest.json; dated receipts are under evidence/reviews/. These are local machine inventory files. Do not publish them without reviewing for host paths and project names.

## Dashboard

Install the included service files in ~/.config/systemd/user/, then:

    systemctl --user daemon-reload
    systemctl --user enable --now legion-epoch.timer
    systemctl --user enable --now legion-epoch-dashboard.service

Open http://127.0.0.1:8899/. The dashboard binds to loopback only.

## Candidate isolation

Only use candidate testing where Bubblewrap is installed and the host isolation probes pass. Passing tests do not authorize production promotion. EPOCH leaves production changes to a separate, explicitly authorized deployment process.


## MCP client integration (optional)

Install the optional SDK, then start the local read-only MCP bridge:

    python3 -m pip install -r requirements-mcp.txt
    python3 -B mcp_server.py --host 127.0.0.1 --port 8912

Connect the MCP client to the Streamable HTTP endpoint http://127.0.0.1:8912/mcp. The included systemd user-service template assumes the installation folder is ~/legion-epoch and must be copied to ~/.config/systemd/user/legion-epoch-mcp.service. Adjust the install path if needed, reload the user manager and enable it manually. The service must remain loopback-only.

## Archive and quarantine inventory

Run python3 -B audit_assets.py --write to produce the extended asset receipt. It lists current project roots separately from graveyard and quarantine contents; archived SQLite databases are inspected read-only. The process does not restore, execute, move or delete archive entries.

Read AGENT_MODEL.md before adding worker or super-agent manifests. It defines the enrollment, evidence and delegated-authority boundaries.

## Local stdio MCP transport (0.3.2)

Use the bundled MCP_CLIENT_CONFIG_EXAMPLE.json as a template. Replace the example absolute path with the installed mcp_server.py path. This starts an isolated MCP process over stdin/stdout and requires no listening TCP port. It exposes the same six read-only EPOCH tools.

The Streamable HTTP transport remains available on loopback only for clients that require a URL.
