import hashlib, json, pathlib, shutil, subprocess, sys
import pytest
from foundry import evidence as fe
from foundry import pipeline
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def test_jcs_sorts_keys_and_is_compact():
    assert fe.jcs({"b": 1, "a": [True, None, "x"]}) == b'{"a":[true,null,"x"],"b":1}'


def test_jcs_utf16_key_order():
    # RFC 8785 sorts by UTF-16 code units: U+20AC (euro) < U+1F600 surrogate pair (D83D...)
    assert fe.jcs({"\U0001F600": 1, "\u20ac": 2}).decode() == '{"\u20ac":2,"\U0001F600":1}'


@pytest.mark.parametrize("bad", [1.5, {"x": 0.1}, 2**60])
def test_jcs_rejects_floats_and_unsafe_ints(bad):
    with pytest.raises(fe.CanonicalizationError):
        fe.jcs(bad)


def test_commitment_is_keyed_and_tenant_scoped():
    root = b"r" * 32
    a = fe.commit(fe.derive_commitment_key(root, "t1", "identity"), b"u-chen")
    b = fe.commit(fe.derive_commitment_key(root, "t2", "identity"), b"u-chen")
    assert a != b and hashlib.sha256(b"u-chen").hexdigest() not in a


def _chain(n=5):
    k = Ed25519PrivateKey.generate()
    c = fe.ReceiptChain(signer=k, arbiter_id="a", tenant_id="t")
    for i in range(n):
        c.emit("permit", {"i": i}, now_ns=1_700_000_000_000_000_000 + i)
    return c, {fe.key_id(k.public_key()): k.public_key()}


def test_chain_verifies():
    c, keys = _chain()
    assert fe.verify_chain(c.receipts, keys) == []


def test_chain_detects_edit():
    c, keys = _chain()
    c.receipts[2]["body"]["i"] = 99
    assert any("#2" in e for e in fe.verify_chain(c.receipts, keys))


def test_chain_detects_drop():
    c, keys = _chain()
    del c.receipts[2]
    errs = fe.verify_chain(c.receipts, keys)
    assert any("chain break" in e for e in errs) and any("counter gap" in e for e in errs)


def test_chain_rejects_unknown_key():
    c, _ = _chain()
    other = Ed25519PrivateKey.generate().public_key()
    assert fe.verify_chain(c.receipts, {fe.key_id(other): other})


def test_unflagged_receipt_has_no_flags_field():
    c, _ = _chain(1)
    assert "flags" not in c.receipts[0]


def test_flags_are_signed_and_chained():
    c, keys = _chain(2)
    c.emit("permit", {"i": 2}, now_ns=1_700_000_000_000_000_002, flags=1)
    assert c.receipts[-1]["flags"] == 1 and fe.verify_chain(c.receipts, keys) == []
    c.receipts[-1]["flags"] = 0  # clearing a flag after signing breaks the signature
    assert any("#2" in e for e in fe.verify_chain(c.receipts, keys))
    del c.receipts[-1]["flags"]
    assert any("#2" in e for e in fe.verify_chain(c.receipts, keys))


@pytest.mark.parametrize("bad", [0x04, 0x05, -1, True, 1.0, "1"])
def test_emit_rejects_reserved_or_malformed_flags(bad):
    c, _ = _chain(0)
    with pytest.raises(ValueError):
        c.emit("permit", {}, flags=bad)
    assert c.receipts == [] and c.counter == 0


def _decisions(*flags):
    k = Ed25519PrivateKey.generate()
    c = fe.ReceiptChain(signer=k, arbiter_id="a", tenant_id="t")
    c.emit("session_open", {})
    for i, f in enumerate(flags):
        c.emit(("permit", "denial", "escalation")[i % 3], {"i": i}, flags=f)
    c.emit("attestation_gap", {}, flags=1)  # not a gate decision, so never counted
    return c.receipts


def test_coverage_counts_unflagged_gate_decisions_only():
    assert fe.contemporaneous_coverage_bp(_decisions(0, 0, 0, 0), boundary_actions_seen=4) == 10000
    assert fe.contemporaneous_coverage_bp(_decisions(0, 1, 0, 0), boundary_actions_seen=4) == 7500
    assert fe.contemporaneous_coverage_bp(_decisions(2, 1, 0, 0), boundary_actions_seen=4) == 5000
    assert fe.contemporaneous_coverage_bp(_decisions(0, 1, 0, 0), boundary_actions_seen=5) == 6000


def test_coverage_edge_cases():
    assert fe.contemporaneous_coverage_bp(_decisions()) is None
    assert fe.contemporaneous_coverage_bp(_decisions(), boundary_actions_seen=0) is None
    assert fe.contemporaneous_coverage_bp(_decisions(), boundary_actions_seen=3) == 0
    for bad in (1, -1, True, "4", 2.0):
        with pytest.raises(ValueError):
            fe.contemporaneous_coverage_bp(_decisions(0, 0), boundary_actions_seen=bad)


def test_buyer_coverage_never_infers_denominator_from_receipts():
    for rows in (_decisions(0), _decisions(0, 1), _decisions(1), _decisions()):
        assert fe.contemporaneous_coverage_bp(rows) is None
        gc = fe.contemporaneous_coverage(rows)
        assert (gc["status"], gc["denominator"], gc["denominator_source"], gc["bp"]) == ("unknown", None, None, None)
    # two timely decisions out of three counted demo attempts (flags 0, 1, 0)
    gc = fe.contemporaneous_coverage(_decisions(0, 1, 0), 3, "demo_counter")
    assert gc == {"status": "rate", "numerator": 2, "denominator": 3, "denominator_source": "demo_counter", "bp": 6666}
    with pytest.raises(ValueError):
        fe.contemporaneous_coverage(_decisions(0), 1)  # a known denominator must name its source
    with pytest.raises(ValueError):
        fe.contemporaneous_coverage(_decisions(0), 1, "receipts")
    with pytest.raises(ValueError):
        fe.contemporaneous_coverage(_decisions(0), None, "demo_counter")


def test_buyer_coverage_distinguishes_empty_from_zero_timely():
    empty = fe.contemporaneous_coverage(_decisions(), 0, "independent_inventory")
    assert empty == {"status": "no_rate", "numerator": 0, "denominator": 0,
                     "denominator_source": "independent_inventory", "bp": None}
    zero = fe.contemporaneous_coverage(_decisions(), 3, "independent_inventory")
    assert zero == {"status": "rate", "numerator": 0, "denominator": 3,
                    "denominator_source": "independent_inventory", "bp": 0}
    late = fe.contemporaneous_coverage(_decisions(1, 2, 1), 3, "operator_inventory")
    assert (late["status"], late["numerator"], late["bp"]) == ("rate", 0, 0)  # late never counts as timely
    for gc in (empty, zero, late, fe.contemporaneous_coverage(_decisions(0))):
        assert fe.validate_gate_coverage(gc) is gc


@pytest.mark.parametrize("change", [
    {"status": "rate"},                                    # unknown dressed up as a rate
    {"bp": 10000},                                         # unknown with a percentage
    {"status": "no_rate", "denominator": 0},               # no_rate without a source
    {"status": "rate", "denominator": 3, "denominator_source": "demo_counter", "bp": 6667},  # wrong floor
    {"status": "rate", "denominator": 1, "denominator_source": "demo_counter", "bp": 10000},  # numerator > denominator
    {"status": "rate", "denominator": 3, "denominator_source": "receipts", "bp": 6666},       # unnamed source
    {"numerator": True},
    {"extra": 1},
])
def test_gate_coverage_rejects_inconsistent_statements(change):
    gc = dict(fe.contemporaneous_coverage(_decisions(0, 1, 0)), **change)
    with pytest.raises(ValueError):
        fe.validate_gate_coverage(gc)


EXPECTED_ABC = [(n, "ref-" + n) for n in "ABC"]


def _attempts(*rows):
    """Signed chain of gate decisions; each row is (attempt id, decision type, flags)."""
    k = Ed25519PrivateKey.generate()
    c = fe.ReceiptChain(signer=k, arbiter_id="a", tenant_id="t")
    c.emit("session_open", {})
    for i, (name, rtype, flags) in enumerate(rows):
        c.emit(rtype, {"attempt_id": name, "input_commitment": "ref-" + name},
               now_ns=1_797_336_000_000_000_000 + i, flags=flags)
    assert fe.verify_chain(c.receipts, {fe.key_id(k.public_key()): k.public_key()}) == []
    return c.receipts


def _permits(names):
    return _attempts(*[(n, "permit", 0) for n in names])


@pytest.mark.parametrize("names, matched, bp, missing, unexpected, duplicates", [
    ("ABC", 3, 10000, [], 0, []),
    ("ABX", 2, 6666, ["C"], 1, []),
    ("XYZ", 0, 0, ["A", "B", "C"], 3, []),
    ("AAC", 2, 6666, ["B"], 0, ["A"]),
])
def test_attempt_coverage_matches_each_expected_attempt(names, matched, bp, missing, unexpected, duplicates):
    rows = _permits(names)
    r = fe.attempt_coverage(rows, EXPECTED_ABC)
    assert (r["status"], r["expected"], r["matched"], r["coverage_bp"]) == ("rate", 3, matched, bp)
    assert r["missing"] == missing and len(r["unexpected"]) == unexpected and r["duplicates"] == duplicates
    # the count-only helper cannot tell these sets apart; that is why it is volume, not coverage
    assert fe.contemporaneous_coverage_bp(rows, boundary_actions_seen=3) == 10000


def test_attempt_coverage_without_inventory_or_with_an_empty_one():
    assert fe.attempt_coverage(_permits("ABC"))["status"] == "unknown"
    assert fe.attempt_coverage(_permits("ABC"))["coverage_bp"] is None
    empty = fe.attempt_coverage(_permits(""), [])
    assert (empty["status"], empty["expected"], empty["coverage_bp"]) == ("no_rate", 0, None)


def test_attempt_coverage_withholds_late_and_disputed_attempts():
    rows = _attempts(("A", "permit", 0), ("B", "permit", 1), ("C", "permit", 0), ("C", "denial", 0))
    r = fe.attempt_coverage(rows, EXPECTED_ABC)
    assert (r["matched"], r["coverage_bp"], r["late"], r["disputed"]) == (1, 3333, ["B"], ["C"])


def test_attempt_coverage_needs_the_input_commitment_too():
    rows = _permits("ABC")
    r = fe.attempt_coverage(rows, [("A", "ref-A"), ("B", "other"), ("C", "ref-C")])
    assert (r["matched"], r["missing"], len(r["unexpected"])) == (2, ["B"], 1)


def test_attempt_coverage_rejects_a_repeated_inventory_entry():
    with pytest.raises(ValueError):
        fe.attempt_coverage(_permits("A"), [("A", "ref-A"), ("A", "ref-A")])


@pytest.mark.parametrize("n", range(1, 33))
def test_inclusion_proofs_all_sizes(n):
    leaves = [f"leaf{i}".encode() for i in range(n)]
    root = fe.merkle_root(leaves)
    for i in range(n):
        assert fe.verify_inclusion(leaves[i], i, n, fe.inclusion_proof(leaves, i), root)
    if n > 1:
        assert not fe.verify_inclusion(b"forged", 0, n, fe.inclusion_proof(leaves, 0), root)


def test_dsse_threshold():
    k1, k2 = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    keys = {fe.key_id(k.public_key()): k.public_key() for k in (k1, k2)}
    st = {"_type": "https://in-toto.io/Statement/v1", "subject": [], "predicateType": "x", "predicate": {}}
    assert fe.dsse_verify(fe.dsse_sign(st, [k1, k2]), keys, threshold=2) == st
    with pytest.raises(ValueError):
        fe.dsse_verify(fe.dsse_sign(st, [k1]), keys, threshold=2)


def test_dsse_kms_size_guard():
    k = Ed25519PrivateKey.generate()
    with pytest.raises(ValueError, match="4096"):
        fe.dsse_sign({"blob": "x" * 5000}, [k])


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    out = tmp_path_factory.mktemp("b") / "bundle"
    pipeline.run(out)
    return out


def _verify(d):
    return subprocess.run([sys.executable, "verify_bundle.py", "."], cwd=d, capture_output=True, text=True)


def test_bundle_verifies(bundle):
    r = _verify(bundle)
    assert r.returncode == 0, r.stdout


def _packet_and_receipts(d):
    packet = json.loads((d / "underwriting_packet.json").read_text())
    receipts = [json.loads(l) for l in (d / "receipts.ndjson").read_text().splitlines() if l.strip()]
    return packet, receipts


def test_packet_coverage_comes_from_receipts(bundle):
    packet, receipts = _packet_and_receipts(bundle)
    decisions = sum(r["type"] in fe.GATE_DECISION_TYPES for r in receipts)
    # legacy integer for older readers: count-only, and labelled as such in the limitations
    assert packet["metrics"]["gate_coverage_bp"] == fe.contemporaneous_coverage_bp(receipts, decisions) == 10000
    assert any("legacy count-only" in s for s in packet["limitations"])


def test_pipeline_without_inventory_reports_unknown(bundle):
    packet, receipts = _packet_and_receipts(bundle)
    gc = fe.validate_gate_coverage(packet["metrics"]["gate_coverage"])
    assert (gc["status"], gc["denominator"], gc["denominator_source"], gc["bp"]) == ("unknown", None, None, None)
    assert gc == fe.contemporaneous_coverage(receipts)
    assert _verify(bundle).returncode == 0


@pytest.fixture(scope="module")
def demo_bundle(tmp_path_factory):
    out = tmp_path_factory.mktemp("demo") / "bundle"
    pipeline.run(out, demo_counter=True)
    return out


def test_demo_packet_labels_counter(demo_bundle):
    packet, receipts = _packet_and_receipts(demo_bundle)
    gc = fe.validate_gate_coverage(packet["metrics"]["gate_coverage"])
    decisions = sum(r["type"] in fe.GATE_DECISION_TYPES for r in receipts)
    assert gc == {"status": "rate", "numerator": decisions, "denominator": decisions,
                  "denominator_source": "demo_counter", "bp": 10000}
    assert packet["metrics"]["gate_coverage_bp"] == gc["bp"]
    assert any("demo_counter" in s for s in packet["limitations"])
    assert _verify(demo_bundle).returncode == 0


@pytest.mark.parametrize("field, value", [("denominator_source", "independent_inventory"),
                                          ("status", "unknown"), ("denominator", 99)])
def test_coverage_statement_is_sealed(demo_bundle, tmp_path, field, value):
    d = tmp_path / "b"
    shutil.copytree(demo_bundle, d)
    packet = json.loads((d / "underwriting_packet.json").read_text())
    packet["metrics"]["gate_coverage"][field] = value
    (d / "underwriting_packet.json").write_text(json.dumps(packet, indent=2))
    r = _verify(d)
    assert r.returncode != 0 and "FAIL underwriting-packet" in r.stdout


def test_mutation_kills_all_rules(bundle):
    rep = json.loads((bundle / "artifacts/reports/verifier.json").read_text())
    assert rep["mutation_score_bp"] == 10000 and rep["verdict"] == "pass"


@pytest.mark.parametrize("tamper", ["policy", "receipt", "drop_sig", "checkpoint", "flag"])
def test_bundle_tamper_detected(bundle, tmp_path, tamper):
    d = tmp_path / "t"
    shutil.copytree(bundle, d)
    if tamper == "policy":
        p = d / "artifacts/policy/ai_code_change.rego"
        p.write_text(p.read_text().replace('"ot-l2", ', ""))
    elif tamper == "receipt":
        lines = (d / "receipts.ndjson").read_text().splitlines()
        r = json.loads(lines[5]); r["body"]["agent"] = "attacker"; lines[5] = json.dumps(r)
        (d / "receipts.ndjson").write_text("\n".join(lines) + "\n")
    elif tamper == "drop_sig":
        e = json.loads((d / "statement.dsse.json").read_text()); e["signatures"] = e["signatures"][:1]
        (d / "statement.dsse.json").write_text(json.dumps(e))
    elif tamper == "flag":
        lines = (d / "receipts.ndjson").read_text().splitlines()
        r = json.loads(lines[5]); r["flags"] = 1; lines[5] = json.dumps(r)
        (d / "receipts.ndjson").write_text("\n".join(lines) + "\n")
    elif tamper == "checkpoint":
        c = json.loads((d / "checkpoint.json").read_text()); c["size"] -= 1
        (d / "checkpoint.json").write_text(json.dumps(c))
    r = _verify(d)
    assert r.returncode != 0 and "FAIL" in r.stdout
