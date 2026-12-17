# Regulators, auditors and insurers

For regulators, internal audit, external assessors, brokers and carriers reviewing demo evidence.

> **Start here:** Generate a bundle, verify it offline, then change one receipt byte in a copy and verify again.

## Verify it yourself

1. In a running dashboard, open Verify. A `bundle.json` is checked on-device.
2. From a running API, download `GET /api/runs/{id}/bundle.zip`.
3. Unzip it, install Python and `cryptography` if needed, then run
   `python3 verify_bundle.py .`. The zip contains the offline verifier and its
   evidence helper; it does not need network access.
4. Copy the extracted directory, change one byte in the copied
   `receipts.ndjson`, and run the verifier again. It should report the failed
   check. Keep the original unchanged.

The dashboard can also use **Also verify on server** in live mode. For a standalone
demo bundle, use `foundry-demo --out /tmp/b --json` and `foundry-verify /tmp/b`.

An uploaded selection is retained: displayed checks, JSON download and server verification
all use that same bundle. Server results identify its filename and SHA-256 prefix and are
cleared when the selection or API changes. ZIP download is offered only for the current run,
not as a substitute for an uploaded file. Invalid JSON disables download/server actions.

Python/API verification rejects malformed manifests and unsafe filesystem paths as a
`structure` failure. Artifacts must be regular files, without symlink components, inside the
bundle. Checked files share a 2,000,000-byte limit, including metadata; uploaded file bytes
have the same total limit. Manifest shape and names are validated before artifact/key access.
These filesystem restrictions do not describe the browser's in-memory verifier.

If an available OPA executable fails, times out or returns invalid/empty test evidence,
the demo pipeline stops before signing: the CLI reports an inconclusive verifier and the
API returns 503 without a downloadable run. This is not a policy pass. An installation
without OPA still labels its CI-recorded demo results as `recorded`; it does not establish
a fresh local OPA run.

## Files in a generated bundle

The API ZIP from the generated run contains `manifest.json`,
`statement.dsse.json`, `receipts.ndjson`, `checkpoint.json`,
`inclusion_bundle_signed.json`, `underwriting_packet.json`,
`devin_payloads.dryrun.json`, `pipeline_log.txt`, `foundry_evidence.py` and
`verify_bundle.py`. Its `keys/` directory has
`arbiter.ed25519.pub.hex`, `signing_officer.ed25519.pub.hex` and
`witness.ed25519.pub.hex`. Its `artifacts/` directory has
`docs/ai_code_change.md`, `policy/ai_code_change.rego`,
`tests/acceptance_test.rego`, and `reports/auditor.json` plus
`reports/verifier.json`. The CLI output with `--json` also has `bundle.json`.
Neither bundle contains private signing keys.

## What the checks establish

| Check | Establishes | Does not establish |
|---|---|---|
| `manifest` | Artifact bytes match listed SHA-256 digests | That an artifact is correct |
| `statement` | Two signatures verify and bind the listed subjects | That signers made a sound decision |
| `receipts` | Signatures, chain links and counters verify | That every action was observed |
| `non-egress` | Receipt bodies omit raw-content fields checked by the verifier | That no other system retained data |
| `checkpoint` | Receipt log root and size match a witness-signed checkpoint | Independent notary service or full log completeness |
| `inclusion` | The bundle-signing receipt is included and binds the statement | Policy quality, legal status or safety |
| `underwriting-packet` | Packet canonical digest matches exactly one signed, checkpointed receipt after bundle signing | Accuracy of self-assessed metrics or a release approval |

Missing, modified, swapped or malformed packets fail explicitly. Underwriting metrics are
hidden unless bundle verification, including packet integrity, succeeds. Both verifiers
validate consumed JSON structures; malformed objects fail recoverably rather than crashing.

## What a failure looks like

Tampering with one receipt signature failed the `receipts` and `checkpoint` checks:

```text
FAIL receipts: #0: signature/canonicalization failure (InvalidSignature); #1: chain break (prev mismatch); #1: counter gap (got 2, want 1)
FAIL checkpoint: Merkle root/size mismatch
```

These are integrity checks, not proof of completeness, policy correctness, safety,
control effectiveness or legal status. See
[assurance boundaries](../../docs/BLUEPRINT.md#151-what-this-design-does-not-prove)
and [What this is not](../../README.md#what-this-is-not).

## Underwriting evidence

The packet reports gate coverage, denial rate, human override rate, attestation
gaps, review latency, verifier distribution and incidents. Coverage is measured
against boundary-crossing actions observed in flow logs, and a gate decision whose
receipt carries a late-evidence flag counts as not covered. Tier examples run from
T1 to T4; see [metrics and tiering](../../docs/BLUEPRINT.md#133-metrics-integers-in-basis-points-or-seconds).
AIUC-1 pillar coverage is self-assessed mapping, not certification.

The design touches OVERT 1.1 agentic controls, IEC 62443 zones and conduits,
AIUC-1 pillars, ISO/IEC 42001 and NIST AI RMF. These references describe mappings
and design intent; they are not endorsements, certifications or claims of
conformance.

## Questions to ask an operator

- Who controls the signing keys, and is there an independent witness?
- Does gate coverage compare receipts with flow logs, or only count receipts?
- Which actions happen inside the Devin VM and sit outside gate visibility?
- What evidence supports the requirement and each risk-tier decision?
- Who approved the policy, and who signed the exact approved bytes?

[Back to Home](README.md)
