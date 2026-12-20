# Post-AI and post-quantum migration for Dogecoin

| DIP field | Value |
|---|---|
| Number | Unassigned |
| Short name | P2MR |
| Layer | Consensus (proposed soft fork) |
| Type | Standards Track |
| Status | Draft for discussion |
| Deployment | First Dogecoin SegWit activation, together with P2MR |
| Related proposal | [Doge Migration Bind](DIP-DMB.md), independently activated later |

## Abstract

This proposal introduces segregated witness and Pay-to-Merkle-Root (P2MR) in one Dogecoin deployment. A recipient chooses a signing policy before receiving funds. Each address commits to one leaf and one policy. Existing P2PKH holders can continue spending normally or move their funds to P2MR.

The first deployment reserves a narrowly defined witness field for a possible later migration rule. It neither requires a migration proof nor gives an ordinary P2PKH spend the protection described in the DMB proposal. P2MR remains usable if DMB never activates.

## Motivation

Wallets and custodians need a way to select different signature schemes without changing the payment format for senders. The term “post-AI” describes the motivation for offering alternatives as computational capabilities evolve. It makes no claim of resistance to AI-assisted attacks. Policy A provides classical authentication only.

![Four independent single-leaf P2MR addresses. A uses P-521, B uses SHRINCS, C uses Falcon-1024 and D requires both SHRINCS and Falcon-1024.](p2mr-overview.png)

| Policy | Required on every spend | Wallet consequence |
|---|---|---|
| A | ECDSA on P-521 | Small classical signature. No post-quantum protection. |
| B | SHRINCS | One hash-based signing key. This is the root format used by DMB. |
| C | Falcon-padded-1024 | One lattice-based signing key. |
| D | SHRINCS **and** Falcon-padded-1024 | Generate independent keys. Losing either key without a usable backup locks the funds. |

## Specification

### Deployment boundary

Let `H_P` be the first block enforcing this DIP. Determine deployment state from the candidate block’s parent. Before `H_P`, existing rules apply. From `H_P` onward, nodes enforce the witness container, all four P2MR policies and the reservation below together. Mainnet and testnet heights and the signaling mechanism remain unassigned.

| Candidate block | Native P2MR | Ordinary P2PKH spending | Reserved P2PKH witness |
|---|---|---|---|
| Before `H_P` | No P2MR protection | Existing rules | Unavailable |
| From `H_P` until any later DMB activation | Four policies enforced | Still valid | Optional and opaque |
| At and after a separately approved DMB activation | Same four policies | Subject to [DMB](DIP-DMB.md) | Mandatory for covered spends |

Wallets must wait for activation before sending funds to P2MR. No address or software update retroactively changes an existing output’s policy.

### Witness container

Adopt the transaction serialization and stripped peer view of [BIP 144](https://bips.dev/144/) and the transaction identifiers, witness Merkle tree, coinbase commitment and weight accounting of [BIP 141](https://bips.dev/141/), with the Dogecoin-specific rules below.

- Keep the 1,000,000-byte stripped block limit, 4,000,000 weight-unit limit and existing legacy signature-operation limits. Weight equals three times stripped size plus total serialized size.
- When witness data is present, require the witness commitment in the **Dogecoin coinbase**, including for AuxPoW blocks. A parent-chain coinbase cannot substitute for it. Reject missing or inconsistent commitments.
- Witness version 0 spends fail. Versions 1 and 3 through 16 retain reserved upgrade semantics and are nonstandard for relay. Witness version 2 requires the native 32-byte program below. Reject P2SH-wrapped P2MR spends.
- Non-witness inputs require an empty witness except for the explicit P2PKH reservation below. The coinbase reserved value follows the witness commitment rules.

### Address and output

The wallet derives the public keys for the chosen policy, builds one leaf and encodes its 32-byte root as a native witness version 2 [Bech32m](https://bips.dev/350/) address. Proposed human-readable prefixes are `doge`, `tdge` and `dcrt` for mainnet, testnet and regtest. The sender needs only the address.

```text
scriptPubKey = OP_2 PUSH32 <R>     # 52 20 <32 bytes>
scriptSig    = empty
```

The output has the same shape for all policies. At spend time the node checks the revealed leaf against the root. The sender cannot infer from the root alone whether the recipient chose a recoverable policy.

### Single-leaf commitment

The following draft encoding narrows the experimental SegWit P2MR parser. Hex constants denote bytes. `V(x)` means canonical CompactSize byte length followed by x. Tags are ASCII. Hashes use raw bytes.

```text
T(tag, x)     = SHA256(SHA256(tag) || SHA256(tag) || x)
K(s, pk)      = T("DogePQ/SegWitKey/v1", s || V(pk))
clause(s, pk) = s || 01 || 01 || K(s, pk)
body          = 00 || clause_count:u8 || clauses
R             = T("TapLeaf", d2 || V(body))
```

Flags must be zero. Each clause requires one signature from its sole committed key. Only the ordered suite lists A = [P-521], B = [SHRINCS], C = [Falcon] and D = [SHRINCS, Falcon] are valid. SHRINCS uses suite byte `04`. The P-521 and Falcon identifiers require allocation before interoperability testing. Reject unknown suites, extra clauses, alternate orders, key paths, time locks inside the leaf and nonzero Merkle depth.

**Policy B example.** For a 48-byte public key P, the 37-byte body is `00 01 04 01 01 || K(04,P)`. The root is `T("TapLeaf", d2 || 25 || body)`, with hexadecimal length `25`. This same function derives the DMB binding root without creating a funded output.

For a serialization-only test, let P be the 48 consecutive bytes from hex 00 through 2f. This fixture tests the commitment calculation only. It carries no claim of a spendable key.

```text
K = 37da5d10f981e8534e79960bd34ff16c60eac9d09c19ba7d52f06947b694acdb
R = 4dd23efbec5bcbb8bc9edcb7b2d92a0459ccc55ad998284470980dc7216eeeca
```

### Spend verification

The proposed stack, in serialization order, is `[hash_type, signer_items…, body, control, optional_annex]`. The one-byte control is `d3`, the prototype’s required low bit combined with leaf version `d2`. It contains no sibling hashes. An optional final annex begins with `50`, is signed, and is nonstandard for relay. No item may exceed 8,192 bytes.

1. Require the native program and empty scriptSig. Parse the stack exactly. Check depth zero, the allowed clause list and the recomputed root.
2. Require one signer item per clause in order. Each contains key index `00`, the public key and signature. Enforce the suite lengths and match each key commitment. Reject trailing data.
3. For the initial draft use full-transaction signing with an empty hash-type item. Bind the genesis hash, transaction version, locktime, ordered input outpoints, amounts, previous scripts, sequences, outputs, input index, root, leaf and any annex. Use the prototype’s `DogePQ/SegWitSpend/v1` digest and `DogePQ/SegWitSign/v1` signer separation. Both D signatures must authorize the same spend digest.
4. Enforce the [shared verification budget](#shared-verification-budget) before signature verification, including both checks for policy D. Then verify every required signature.

| Suite | Public key | Signature | Encoding |
|---|---:|---:|---|
| P-521 | 67 B | 132 B | Compressed SEC1, fixed-width r and s, low-S, SHA-512 over the signer digest |
| SHRINCS | 48 B | 5,777 B stateless | Stateful length depends on the signature indicator |
| Falcon-padded-1024 | 1,793 B | 1,280 B | Padded encoding only |

### Shared verification budget

The following proposed limits and SHRINCS charges come from prototype `a932417e9`. These integer units constrain validation work independently of fees, transaction weight, stripped size and legacy sigop limits. All existing limits remain in force.

| Parameter | Units |
|---|---:|
| Maximum per input | 16,000 |
| Maximum per transaction | 40,000 |
| Maximum per block, shared across both deployments | 400,000 |
| One P-521 verification | 2,650 |
| One Falcon-padded-1024 verification | 350 |
| One stateful SHRINCS verification | 200 |
| One stateless SHRINCS verification | 750 |

For each native P2MR input, validate the encoding and sum the costs of every required signer. Select the SHRINCS charge from the validated indicator and length. Policy D requires both signatures. Charge **550 units** for stateful SHRINCS plus Falcon (200 + 350) or **1,100 units** for stateless SHRINCS plus Falcon (750 + 350). Apply no discount or separate policy D limit. Reject unknown suites. The charges are fixed across nodes and independent of measured execution time.

Sum input costs within each transaction and transaction costs once per candidate block, starting from zero. Use checked 64-bit integer arithmetic. Reject malformed encodings, overflow or a total greater than the applicable limit. Equality is allowed. Charge the required work even on cache hits, independently of thread scheduling. Apply the same accounting in block validation and template construction. Check input and transaction limits for mempool admission.

**Deployment boundary.** From `H_P`, the first DIP charges only native P2MR verifications. The reserved P2PKH witness remains opaque to first-DIP-only nodes. From `H_D`, DMB-aware nodes additionally charge each [DMB sweep](DIP-DMB.md#verification-budget) to the **same** transaction and block limits. DMB adds its legacy hashing charge at transaction scope. There is no separate 400,000-unit allowance for migration. The counter resets for each candidate block and adds no persistent state.

### Verification benchmarks

These measurements inform the proposed charges. The harness used Core `13ab626ec` for serialization and weight, prototype `a932417e9` for spend digests and SHRINCS, and verifier code from `f71a82701` with OpenSSL 3 and liboqs `f4b96220` for P-521 and Falcon-padded-1024. It ran single-threaded on macOS arm64 with Apple Clang 21 and `-O3`, without a signature cache.

Each transaction has one input, one P2MR output and no annex. The signature columns report the median and 95th percentile of 301 ten-check batch averages after warm-up. For D, each check verifies **both** signatures over separate signer digests derived from the same spend. The loop includes transaction construction, witness checks, leaf and digest computation and signature verification. It reports the median of five passes over the stated input count.

| Policy | SHRINCS mode | Units | WU | Signature median (µs) | Signature p95 (µs) | Inputs per loop | Loop (ms) |
|---|---|---:|---:|---:|---:|---:|---:|
| A | — | 2,650 | 621 | 474.9 | 504.5 | 150 | 75.5 |
| B | Stateful, depth 1 | 200 | 1,020 | 50.1 | 56.5 | 2,000 | 117.8 |
| B | Stateful, depth 255 | 200 | 5,091 | 99.8 | 109.8 | 784 | 84.6 |
| B | Stateless | 750 | 6,249 | 313.8 | 339.7 | 533 | 175.8 |
| C | — | 350 | 3,497 | 64.1 | 80.7 | 1,142 | 88.0 |
| D | Stateful, depth 1 | 550 | 4,132 | 110.5 | 123.2 | 727 | 93.0 |
| D | Stateful, depth 255 | 550 | 8,203 | 161.1 | 178.6 | 487 | 86.9 |
| D | Stateless | 1,100 | 9,361 | 356.2 | 377.6 | 363 | 133.8 |

**Calibration.** The 200-unit depth-one SHRINCS reference took about 50 µs. At four units per microsecond, rounding the first run’s P-521 and Falcon p95 times up to multiples of 50 units gives 2,050 and 350. Retaining the earlier experimental charges as floors keeps P-521 at 2,650 and raises Falcon from 125 to 350. Depth 255 was measured in a second run with the same charges.

**Scope.** Reserve 4,000 WU for block overhead. The loop count is the smaller of `3,996,000 div WU` and `400,000 div units`, rounded down. Weight limits the two depth-255 rows. Packing multiple inputs into a transaction can change these counts. The harness rotated through 32 A fixtures, eight C fixtures and one per B and D mode. It rejected each independently corrupted D signature, a missing Falcon signer and a changed payment. Repeated checks of signed fixtures establish neither block acceptance nor a worst-case time for `ConnectBlock`. Before activation, repeat on slower ARM and x86-64 systems with distinct spends, mixed [DMB workloads](DIP-DMB.md#verification-benchmarks) and late failures in an integrated validator.

### P2PKH witness reservation

This is the only exception for ordinary non-witness inputs. It is part of the first deployment even if the second DIP is never adopted.

A non-coinbase transaction may carry a nonempty legacy witness only if **every** spent output is exactly `76 a9 14 <20 bytes> 88 ac`. Input zero must contain exactly one item beginning with ASCII `DMS2` and measuring **4 through 8,192 bytes inclusive**, including that prefix. Every other witness must be empty. All ordinary script checks still apply. An entirely empty witness remains valid.

Check the reservation against the complete spent-output vector. For a matching transaction, pass an empty witness view to the legacy script checker for input zero only. Preserve the original transaction for wtxid, weight, coinbase commitment and later DMB validation. Keep every legacy check enabled. All other inputs follow their usual witness rules. A first-DIP node must continue to recognize the reservation even after other nodes upgrade.

Before DMB activates, the bytes after the prefix are opaque. Nodes enforce the framing, weight and block commitment only. Reserved items are nonstandard by default. Wallets must not broadcast migration proofs in this interval. A node implementing only this DIP must accept a later, otherwise valid DMB block without understanding the proof.

## Rationale and compatibility

Standard BIP 141 would reject this P2PKH witness. Introducing the reservation with Dogecoin’s first witness deployment lets a later soft fork restrict an already accepted set of transactions. The cost is a bounded opaque data field before enforcement. Reserving the field gives no wallet protection on its own.

Legacy peers receive stripped blocks. Upgraded peers check the full witness data. An older node can accept a stripped payment without evaluating the new policy. A soft-fork deployment requires evidence that every newly valid block still passes legacy validation in that view.

## Wallet security and migration

Reconstruct the address from backed-up keys and policy before displaying it. For D, test recovery of both keys. Changing policy requires a spend to a new address. Ordinary migration reveals the legacy public key at broadcast and leaves a confirmation window.

Default to stateless SHRINCS. A stateful signer must reserve each position durably before use and prevent rollback across devices and backups. If it cannot establish the current state, use stateless signing with a verified key or stop. Falcon signing requires independent side-channel review.

## Implementation and acceptance tests

This is an unimplemented discussion draft. The prototype at `a932417e9` lacks the reservation and the four-policy restriction. Its existing witness version 2 rules alone are insufficient. Its mainnet-independent test features must not implicitly activate unrelated legacy script or finality changes. Preserve existing finality checks and explicitly specify any additional restrictions. A fixture must pass with an unmodified build of the eventual first-DIP release before scheduling DMB. Freeze suite identifiers, verifier revisions, byte-level digest vectors, cost limits and the deployment mechanism before activation. Test all four policies, missing D signatures, changed outputs, malformed keys, unknown clauses and extra siblings. Test the reservation at 3, 4, 8,192 and 8,193 bytes and on the wrong input. Exercise stripped and full peers, AuxPoW, compact blocks, pruning and reorganization across activation.

Test exact limits and one unit above each limit, checked additions, mixed signature modes and both policy D signers. Repeat with warm and cold caches. For later DMB integration, test a block whose native and migration subtotals each fit but whose combined total exceeds the limit. Verify that first-DIP-only nodes still treat the reservation as opaque.

## References

The supplied *Dogecoin P2MR — One spending policy per address* community draft and diagram dated 20 December 2026 define the policy choices. [BIP 360](https://bips.dev/360/) motivates the root commitment. Signature references include [FIPS 186-5](https://csrc.nist.gov/pubs/fips/186-5/final), the [SHRINCS draft](https://github.com/SHRINCS/shrincs-bip/blob/aba7b302fbd97059a52f06c3feb2acde9d3f56e0/SHRINCS.md) and [Falcon parameter sets](https://openquantumsafe.org/liboqs/algorithms/sig/falcon.html).
