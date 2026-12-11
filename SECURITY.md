# Security model and limits

## Trust boundaries

- Host collection reads systemd unit metadata, process-name counts, memory/disk counters, and declared manifest files.
- It does not collect process command lines, process environments, prompts, tool arguments, raw logs, tool outputs, credentials, or network payloads.
- The monitor service has no TCP address family; it can use local Unix sockets for systemd.
- The dashboard binds to 127.0.0.1 only and has no write routes.
- Candidate generation uses a local Ollama endpoint only. Model output is untrusted.
- Generated candidate modules pass a restrictive AST check before they are written.
- Candidate tests and execution use Bubblewrap with an unshared network namespace, a read-only candidate mount, and no host home mount.
- A candidate remains quarantined. No production service is started, stopped, restarted, edited, merged, deleted, or deployed.

## Evidence

The SQLite event store is append-only by database triggers and uses a SHA-256 hash chain. This makes accidental or direct record edits detectable by verification; it is not cryptographic proof against an administrator who can replace the entire database.

Agent manifests are declarations, not attestations. A running systemd unit is not proof of a good task outcome. User-declared economic metrics are not independent verification.

## Current limits

- Single host only.
- No native adapter or signed event producer for OpenClaw, Hermes, DeepSeek or arbitrary MCP agents yet; the manifest is the enrollment contract.
- No independent observer quorum or production canary has been qualified.
- No automatic repairs or autonomous production changes.
- Bubblewrap is a user-space isolation boundary, not a substitute for a dedicated VM or hardened multi-tenant sandbox.
- Local model source generation can fail or produce code that does not pass its contract tests.


## MCP interface

The optional MCP server binds to 127.0.0.1 only and refuses non-loopback bind addresses. It is read-only and exposes no arbitrary shell, filesystem write, service-control, agent-execution or candidate-promotion tool. Do not put it behind a public reverse proxy or bind it to a public interface. Any remote/federated deployment requires an independently authenticated and authorized transport that is not included in this community release.

## Archive and quarantine inventory

Archive and quarantine inspection is read-only. SQLite connections are opened in read-only mode; the census never restores, executes, moves, deletes or promotes archived and quarantined projects. A name match is not a content-integrity or safe-restoration proof.

The stdio transport creates no TCP listener. The Streamable HTTP transport is still restricted to loopback addresses and refuses any public/non-loopback bind.
