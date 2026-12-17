# Changelog

## 0.1.0 (unreleased, incubating)

- The underwriting packet now carries `metrics.gate_coverage`: status (`rate`, `unknown` or
  `no_rate`), numerator, denominator, denominator source and bp, inside the signed packet (ADR 0009,
  OVERT RC2 council P2, step 1). The denominator never comes from the receipts: a run with no
  inventory reports `unknown`, a confirmed empty period `no_rate`, and only an explicit demo mode
  (`--demo-counter`, used by `scripts/build_demo_data.py`) reports a rate, labelled `demo_counter`.
  `validate_gate_coverage` rejects inconsistent statements. `contemporaneous_coverage_bp` returns
  None instead of inferring a denominator, and `attempt_coverage` reports `rate` instead of
  `measured`. `gate_coverage_bp` stays an integer for older readers, with a limitation saying when it
  is only a legacy count-only figure. Verifier and dashboard changes come in a second step.
- Add `attempt_coverage`, which matches each expected attempt by `attempt_id` and
  `input_commitment` before crediting it: each attempt counts once, missing attempts stay in the
  denominator, and unexpected, duplicate, disputed and late records are listed. No inventory gives
  unknown coverage and an empty inventory gives no rate. `contemporaneous_coverage_bp` is documented
  as a count-only (volume) ratio. Demo output is unchanged.
- Receipts may carry an optional, signed `flags` field for late-evidence flags (omitted when zero;
  bit 2 reserved and refused). `gate_coverage_bp` is now computed from unflagged gate decisions
  instead of a fixed 10000, per ADR 0009 (still Proposed). Both bundle verifiers reject malformed or
  reserved flags. Demo output is unchanged.
- Add ADR 0009 (Proposed) on measurement-root custody for the production path, a note under the
  BLUEPRINT §9.4 assurance ladder, and matching notes for Beacon, One Receipt and practice. The
  OVERT 2.0 steward decision on operator-held roots stays open.
- Bind underwriting packets to their signed, checkpointed receipt and validate consumed
  runtime JSON shapes in both verifiers. Hide unverified packet metrics. Keep uploaded
  Verify selections consistent across display, download and server checks, with stale-response guards.
- Align empty/null/malformed delegation evaluation in Python and TypeScript with unchanged
  Rego; extend the OPA parity corpus without changing existing decisions.
- Scope memory-only API tokens to normalized destinations; clear them on switching/offline,
  require explicit remote plaintext HTTP consent and reject authenticated redirects.
- Require reusable CI on the tagged revision and independently protected release approval
  before image publication. Include shared web changes in unsigned native PR validation.

- Reject unsafe/malformed bundle manifests before artifact access; constrain verifier reads to
  regular, non-symlink files inside the bundle with a cumulative 2,000,000-byte budget. Fix SPA
  sibling-prefix path containment. Abort inconclusive OPA runs before bundle signing, with
  internal execution deadlines and explicit CLI/API errors rather than a passing verdict.
- Group Dependabot updates into one pull request per ecosystem per interval (weekly on Monday for
  GitHub Actions, npm and pip; monthly for cargo and docker) instead of one PR per package.
- Container image moves to the estate's two standard bases: the web build stage on `node:22-alpine`
  (was `node:22-bookworm-slim`) and the runtime on `python:3.12-slim` (was `python:3.14-slim-bookworm`,
  which CI never tested; `requires-python >= 3.11`).
- Add the persona wiki, DeepWiki page map, Devin review guidance and skills, macOS blueprint,
  policy request form, and documentation link checker.
- Publish the static dashboard demo to GitHub Pages with bundled demo evidence only.
- Add a Start here role picker (shareable `#/start/<role>` links) and a Policy page that shows the plain-language policy, its rule and tests, and who approved and signed, all from the signed bundle.
- Fix dashboard accessibility issues found by axe (receipt list semantics, keyboard-scrollable code panes, warning-pill contrast) and add social preview tags.
- Add the 90-second demo walkthrough and dashboard demo-testing notes to foundry-build.
- Governed four-agent policy pipeline (manager, policy writer, test verifier, compliance auditor)
  with a Rego role-boundary gate, separation-of-duties checks, signed hash-chained receipts, an
  RFC 6962 Merkle checkpoint, DSSE dual-signed bundles and an offline verifier.
- FastAPI service, React dashboard with on-device verification, Tauri desktop and mobile shell.
- Hosting: local container (macOS, Windows, Linux), Google Cloud Run (default), Azure Container
  Apps, AWS ECS Fargate, Kubernetes, Fly.io, and Devin app deployments.
- Gate parity corpus (1,005 decisions, 28 approval sets) holding OPA, Python and TypeScript to the
  same answers.
- Security fix before first release: the Rego gate failed open when a delegation omitted
  `parent_scope`, and relied on a fallback rule when the delegating agent had no `may_delegate_to`
  or the target agent was unknown. Found by the parity corpus; now fails closed with regression tests.
