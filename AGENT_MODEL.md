# The LEGION EPOCH agent model

## 1. Agent

An **agent** is an identifiable software actor with a bounded purpose and a callable contract. An agent has:

- an owner or trust domain;
- a stable identity, version and runtime;
- one or more declared capabilities;
- typed inputs and outputs;
- explicit data, tool, network and execution permissions;
- a record of runs, errors and outcomes;
- evidence describing what it has actually demonstrated.

A directory named agent-foo, a Python file, a database, a model, a process or an HTTP endpoint is not, by itself, an agent. It is an asset or an observation. EPOCH requires an explicit manifest for enrollment and separate evidence for runtime and functionality.

## 2. Super-agent

A **super-agent** is an agent whose task includes coordinating or delegating work to other agents. It can:

- decompose a goal into bounded sub-missions;
- select and sequence agents by their declared and verified capabilities;
- pass scoped task envelopes and only the data needed by each worker;
- combine results while retaining source and uncertainty;
- detect missing, conflicting or failed contributions.

A super-agent is not automatically more trustworthy, more capable or more privileged than its workers. Delegation does not silently transfer authority. Every child task inherits only the permissions explicitly granted for that task, audience, budget and expiry.

## 3. Meta-agent

A **meta-agent** operates at the fleet or ecosystem level rather than only completing one task. It governs the conditions under which agents and super-agents are discovered, trusted, composed, evaluated, evolved and retired.

A meta-agent must:

1. Observe assets, identities, runtimes, dependencies and declared capabilities.
2. Distinguish declaration, local observation, functional test, signed corroboration and independently verified outcome.
3. Build a capability and dependency graph with provenance.
4. Identify missing capabilities, overlaps, stale evidence, failure patterns and economic waste.
5. Produce bounded plans and delegate permissible investigations to suitable agents.
6. Design new capabilities only when evidence identifies a real unmet need.
7. Test candidates in isolated workcells against a fixed reference and independent controls.
8. Preserve a reviewable lifecycle history, including rejected and inconclusive results.
9. Measure quality, latency, cost and value separately from uptime and self-reported claims.
10. Protect human principals, agent identities, data, tools and transactions through least privilege, consent, revocation and recovery.

It is not a superuser, a self-certifying authority, an unrestricted shell agent or a guarantee of safe autonomous behaviour.

## 4. EPOCH's role

**LEGION EPOCH is the meta-agent and control plane.** It does not replace task-performing agents or duplicate their orchestration loops. It sits above them.

| Layer | Responsibility | Example |
|---|---|---|
| Worker agent | Complete one bounded task | Collect data, classify an artifact, verify a record |
| Super-agent | Coordinate multiple bounded tasks | Decompose a mission and combine worker outputs |
| Meta-agent / EPOCH | Govern the fleet and its evolution | Enroll identities, verify evidence, map capabilities, evaluate candidates, measure value and control lifecycle |

EPOCH can discover OpenClaw, Hermes, MCP-based and custom agents through manifests and runtime adapters. A manifest is a common enrollment contract, not a claim that every runtime is natively integrated.

## 5. Evidence states

EPOCH keeps these dimensions separate:

- PRESENT: a project path or artifact exists.
- ENROLLED: a valid identity manifest is available.
- OBSERVED: runtime or interface evidence was collected from an attributable source.
- FUNCTIONALLY_TESTED: a defined task contract was exercised against test cases.
- E2_VERIFIED: signed independent functional evidence has been verified against a pinned key.
- E3_CORROBORATED: producer evidence is cross-checked by an independent observer.
- E4_OUTCOME_VERIFIED: a task outcome has been independently verified.
- VALUE_MEASURED: quality, cost, revenue or time saved is measured with a stated source and uncertainty.

A project path, a passing health endpoint or a database containing rows cannot be promoted to a higher evidence state by inference. UNKNOWN and UNOBSERVED are not healthy.

## 6. Lifecycle and authority

A typical lifecycle is:

DISCOVERED → MANIFEST_VALID → RUNTIME_OBSERVED → CONTRACT_TESTED → EVIDENCE_VERIFIED → REVIEW_ELIGIBLE → HUMAN_APPROVED

A candidate may instead be REJECTED, INCONCLUSIVE, QUARANTINED, REVOKED or RETIRED. These are explicit outcomes, not hidden failures.

The default community release is read-only with respect to production. Candidate tests remain in quarantine. No agent can approve its own promotion, expand its own permissions, revoke an independent observer or rewrite the evidence ledger through the exposed tools.

## 7. Economic discipline

An agent contributes value only when the measurement says how it was obtained. EPOCH distinguishes:

- owner-declared revenue from settled and reconciled revenue;
- estimated costs from metered costs;
- claimed time saved from measured time saved;
- task completion from accepted outcomes;
- uptime from useful work.

No positive ROI or revenue is asserted from a directory, a log line, an agent's own statement or a test purchase.

## 8. Community release boundary

Community 0.3.1 provides a single-host inventory, manifest-based enrollment, read-only runtime observations, a capability graph, an append-only evidence ledger, a dashboard, archive/quarantine census and six read-only local MCP tools.

It does not include native runtime adapters for every framework, multi-host federation, independent signed outcome producers, a quorum of external observers, automatic production repair, automatic promotion, hosted multi-tenancy, security certification or verified ROI.
