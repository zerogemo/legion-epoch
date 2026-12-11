# LEGION EPOCH architecture

## Category

Agent Ecosystem Evolution Plane — a governance and evolution control plane above heterogeneous agent runtimes.

## Operating layers

1. Execution substrates: OpenClaw, Hermes, DeepSeek workers, MCP servers, custom Python/Node agents. EPOCH does not replace them.
2. Enrollment adapters: a versioned manifest declares identity, capabilities, contracts, systemd unit mapping, and permission claims.
3. Ecosystem graph: capability providers, runtime evidence, gaps, and overlap candidates.
4. Proof ledger: append-only events and a SHA-256 chain for snapshots, candidate creation, tests, and decisions.
5. Evolution factory: local-model code synthesis, AST screening, independent acceptance tests, Bubblewrap execution, quarantine workcells.
6. Lifecycle governor: DISCOVERED, QUARANTINED, QUALIFYING, CANARY, ACTIVE, DEGRADED, RETIRING, RETIRED. Transitions require evidence and approval.
7. Economic feedback: revenue, operating cost, review time, and verified contribution per agent/capability.

## Decision loop

SENSE -> GRAPH -> SCORE EVIDENCE -> PROPOSE -> SYNTHESIZE -> TEST IN QUARANTINE -> ATTEST -> CANARY -> PROMOTE OR REJECT -> MEASURE VALUE

Every decision can be traced to a snapshot and its evidence. Unknown is a first-class state and cannot be silently converted into healthy, successful, or profitable.

## 0.1 implementation status

Implemented: Linux single-host inventory, curated capability graph, systemd timer, local dashboard, hash-chained event ledger, manifest contract, one deterministic candidate generator, optional local-model synthesizer, AST policy, Bubblewrap tests/runs, declared economic ledger.

Not implemented: signed agent run producers, native OpenClaw/Hermes/DeepSeek adapters, independent observer quorum, multi-host federation, automatic repair, real canary/rollback, verified ROI, multi-tenant cloud service.

## Commercial direction

The first sellable value is not a new chat interface. It is an auditable fleet baseline and lifecycle proof pack for teams running multiple agents and MCP servers. A paid pilot should measure time saved, duplicate capability removed, incident risk reduced, or measurable cost/revenue contribution before pricing or ROI claims are made.
