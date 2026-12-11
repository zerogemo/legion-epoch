# EPOCH agent enrollment contract 0.1

Any runtime can join EPOCH by publishing one small manifest at the top level of its home project directory.

File name: legion-epoch.json

    {
      "schema": "legion-epoch-agent/0.1",
      "id": "agent-example",
      "version": "0.1.0",
      "entrypoint": "agent.py",
      "units": ["agent-example.service"],
      "capabilities": ["document_classification", "customer_support"],
      "contracts": {"input": "json", "output": "json"},
      "permissions": {"network": false, "filesystem_write": false, "service_control": false}
    }

## What EPOCH reads

- Schema, id, version, capability identifiers, systemd unit identifiers, and a relative entrypoint path.
- A SHA-256 digest of the manifest and a small presence check for the entrypoint.
- Runtime state only from the named systemd units. A folder or manifest is not proof of execution.
- Capability claims are declarations by the owner until independent tests and signed outcome telemetry exist.

## What EPOCH does not do

- It does not execute the entrypoint or inspect source files.
- It does not treat missing manifests as healthy agents.
- It does not trust permission flags as a security attestation.
- It does not start, stop, restart, merge, delete, deploy, or publish the agent.
- It does not receive prompts, tool calls, raw logs, or credentials.

## Runtime adapters

An OpenClaw gateway, Hermes Agent, DeepSeek-based worker, or custom MCP service can be represented with this same manifest. This is an enrollment contract, not a native integration with those runtimes. A production adapter must additionally send signed run events using a separately specified telemetry contract.
