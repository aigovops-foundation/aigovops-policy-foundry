# ADR 0009: Measurement-root custody for the production path

- Status: **Proposed**, waiting on the OVERT 2.0 steward decision
- Date: 2026-12-07

## Context
The production row of the assurance ladder (BLUEPRINT §9.4) relies on "binary measurement per
OVERT §18" for an AAL-4 candidacy. ADR 0004 settles who notarises; it does not settle who holds the
measurement root.

Changes proposed during the OVERT 2.0 RC1 comment period (comments close 2 January 2027, none
adopted yet) separate the two:

- A Level 3 or Level 4 claim would declare `Measurement Root: Third-Party-Held | Operator-Held |
  Not-Assessed`. Not-Assessed counts as Operator-Held.
- Operator-Held evidence would show that the root reported a value after the challenge, not that the
  reference code ran. A qualified assessor confirms the declaration from documents.
- The stewards have not yet decided whether an Operator-Held root still supports AAL-4 for ATT-2.2
  evidence (disclose and keep the level) or caps it at AAL-3 (grade by level).
- Any receipt carrying a non-zero late-evidence flag would be left out of contemporaneous coverage.

## Open questions (not decided here)
1. Who holds the measurement root on the production path: Acme, the hosting provider, or a third
   party.
2. Whether a hosting provider whose hardware the operator rents counts as Third-Party-Held or as
   acting under the operator's direction. The proposal does not say.
3. Which outcome of the steward decision applies. Under "grade by level", an Operator-Held or
   Not-Assessed root rules out an AAL-4 claim for the production row.

## Proposal
Name the root holder in BLUEPRINT §9.4 before the production row is described as an AAL-4 candidate
to anyone outside the maintainers. When late-evidence flags are added to Foundry receipts (for
example on `attestation_gap` receipts), compute `gate_coverage_bp` from unflagged receipts only.
Revisit this ADR when OVERT 2.0 is final.

## Implementation status
The coverage part is implemented, behind this ADR's Proposed status:

- Foundry receipts may carry an optional integer `flags` (BLUEPRINT §9.2). It is omitted when zero,
  so unflagged receipts keep their exact bytes, and it is covered by the receipt signature. Bit 2
  (0x04) is reserved; `ReceiptChain.emit` refuses it, and both bundle verifiers reject a malformed
  or reserved value.
- The numerator of gate coverage is the number of unflagged gate decisions (`permit`, `denial`,
  `escalation`); a decision with any late-evidence flag never counts (BLUEPRINT §13.3).
- The denominator never comes from the receipts. The signed packet carries
  `metrics.gate_coverage` with `status` (`rate`, `unknown` or `no_rate`), `numerator`,
  `denominator`, `denominator_source` and `bp`. With no count the status is `unknown` and the
  denominator, source and bp are null. A count of 0 is `no_rate` (a confirmed empty period, bp
  null). A positive count gives a `rate` with `bp = floor(numerator × 10000 / denominator)`. A
  known denominator names its source: `independent_inventory`, `operator_inventory` or
  `demo_counter`. `validate_gate_coverage` rejects a statement whose status, counts and bp disagree.
  The statement sits inside the packet, so changing it after sealing breaks the packet's binding to
  its signed, checkpointed receipt and the bundle fails verification.
- The demo pipeline has no inventory, so its coverage is `unknown`. Only with an explicit demo
  mode (`run(..., demo_counter=True)`, `foundry-demo --demo-counter`, used by
  `scripts/build_demo_data.py`) does it count gate calls before each receipt is written and report a
  rate labelled `demo_counter`. A demo counter is instrumentation, not an independent inventory, and
  the packet's limitations say so.
- `gate_coverage_bp` stays an integer so older readers keep working. When `gate_coverage` has a
  rate it is the same number; otherwise it is the legacy count-only figure (unflagged gate
  decisions ÷ gate decisions), and the packet's limitations say it is not a coverage rate. A legacy
  integer is not evidence of an independently established population.
- `contemporaneous_coverage_bp` returns None when it is given no count (unknown) or a count of 0 (no
  rate); it no longer infers a denominator or returns 10000 for an empty period.
- No Foundry code sets a flag yet. The committed demo bundle has not been regenerated in this
  change, so it is still a legacy packet without `gate_coverage`; it verifies as before.
- `attempt_coverage` matches gate decisions to an inventory of expected attempts by `attempt_id`
  and `input_commitment`. Each attempt is credited at most once and only from unflagged records;
  missing attempts stay in the denominator. With no inventory the result is unknown, and an empty
  inventory has no rate. It reports the same status words (`rate`, `unknown`, `no_rate`).
  `contemporaneous_coverage_bp` compares counts only, so a set of unrelated records can fill its
  numerator; treat it as volume, not coverage.

Still open: naming the root holder in BLUEPRINT §9.4, and open questions 1 to 3 above. Also open,
as a second step for the compatibility rollout: bump the underwriting-packet schema version; have
both bundle verifiers check `gate_coverage` with the same rules as `validate_gate_coverage` and show
Unknown, No rate or k of n (marking a demo counter); show an integer-only legacy packet's coverage as
legacy-unverified with no percentage; and allow a null `gate_coverage_bp` only when the status is
not a rate. Until then the Underwriting page still shows `gate_coverage_bp`. Flag values other than
the reserved bit are not mapped to OVERT 2.0 until it is final.

## Agreed by
- [ ] Maintainers  - [ ] Review Circle (conflict disclosures recorded)

## Related notes for other Foundation repos
The same proposals touch three other Foundation repos. Nothing there breaks today, because each
cites OVERT 1.0 or 1.1. The notes below are collected here so maintainers can review them in one
place; each would land in its own repo as a separate change once agreed.

**aigovops-beacon**
- `agent/overt-liaison.md`: add an "Open item: OVERT 2.0 RC1" section listing the measurement-root
  custody declaration (§18.2, new §18.2.1), the late-evidence flag change and reserved bit 2
  (§21.5), the connectivity declaration (RES-5.5) and device-key pinning (G.3.4), with a reminder to
  keep mapping against 1.1 until 2.0 is final.
- `docs/PROFILE_REGISTRATION.md`: add a short "If OVERT 2.0 lands as drafted" note. The claim grammar
  would gain a `Measurement Root` line at Level 3 and Level 4 and a `Connectivity` line at AAL-4;
  neither applies to Beacon's AAL-1 target.

**One-ai-Receipt-aigovops-foundation**
- `spec/ONE-RECEIPT-SPEC.md` §4.6: add a non-normative note that a `tee-quote` or `rats-evidence`
  attestation shows what the measurement root reported after the challenge, and that whether it also
  shows the reference code ran depends on who holds the root. One Receipt does not carry or infer
  that declaration yet.
- `spec/delta-matrix.md`: add an OVERT 2.0 watch line covering `runtime.environment.attestation`,
  the on-device profile that uploads when online (late-evidence flags, reserved bit 2) and
  device-resident signing keys. Until 2.0 is final, no One Receipt field maps to an OVERT flag value.
- An optional `environment.measurement_root` field (`third-party-held`, `operator-held`,
  `not-assessed`) is drafted for review in One Receipt, not merged. It is an interface change; the
  verifier warns on it and never changes the verified level.

**practice**
- `docs/reference/STANDARDS-MAP.md`: add a "Watch: OVERT 2.0" row. If adopted, level 400 gains one
  check: read the claim's Measurement Root line before saying what a stranger's evidence proves. The
  400 to AAL-4 mapping stays as written until 2.0 is final.
