# Changelog

## 0.2.0 — 2026-12-12

- Discover project directories across the home directory and additional roots.
- Support LEGION_EPOCH_AGENT_ROOTS for multiple, user-configured inventory roots.
- Keep folders unclassified unless a valid legion-epoch.json manifest is present.
- Preserve UNOBSERVED for agents without attributable runtime evidence.
- Add a read-only asset census with path-level classification and duplicate-name reporting.
- Add regression tests for missing manifests, valid manifests, duplicate identities, hidden folders and symlinks.
- Add an MIT license and update install/release guidance.

No production mutations, auto-enrollment, auto-repair, auto-promotion or data deletion were added.
