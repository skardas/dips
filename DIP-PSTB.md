# PSTB v2 — Pre-Signed Transaction Binding with a spendable commitment

| DIP field | Value |
|---|---|
| Number | Unassigned |
| Status | Discussion draft, no activation proposed |
| Layer | Consensus, proposed soft fork |
| Prerequisites | [SegWit and P2MR](DIP-P2MR.md), enforced block-based sequence locks |
| Alternative | [PMKB](DIP-PMKB.md). Choose one migration rule. |

## Decision

**Spend the commitment as the last input of the migration payment.** Its previous output supplies the commitment, height and unspent status. A block-based relative lock enforces the delay. The wallet supplies no historical carrier transaction or Merkle path. Reorganizations use the normal UTXO view and sequence-lock revalidation.

The trade is one live coin per outstanding commitment and a different signing contract. [PSTB v1](https://github.com/skardas/dips/blob/24dcfb6b0763d3228158e72bc0e1587f53124169/DIP-PSTB.md) committed to the final signed transaction ID. That ID would now include the very outpoint being created. **V2 commits to the exact signed legacy portion of the payment.** Only the commitment outpoint is filled in later. A final SHRINCS signature covers the complete transaction. V1 records, signatures, test results and cost tables do not carry over.

A new plan can include an [optional delayed refund](#5-optional-delayed-refund). It gives one preselected policy B key a second way to spend just the funding coin. A refund leaves the old P2PKH coins untouched.

## Example

Alice has 100 DOGE in two old P2PKH outputs. She agrees with a publisher on a 1 DOGE commitment output and a single 100.90 DOGE payment to Bob. The sweep fee is 0.10 DOGE. The publisher's separate funding fee and any reimbursement are outside this example. The 1 DOGE value is illustrative.

```mermaid
flowchart TD
    A["Alice signs the two legacy inputs and all outputs privately"] --> B["Publisher funds the exact P2MR root and amount"]
    B --> C["Block 100 · commitment becomes a UTXO"]
    C --> D["Block 1,539 · too early"]
    D --> E["Block 1,540 · spend both old coins and the commitment"]
    E --> F["Bob receives 100.90 DOGE"]
```

Assume activation before block 100 and the proposed mainnet delay. The example block numbers describe eligibility for inclusion. Broadcasting does not guarantee confirmation. Alice needs no previous P2MR balance if a sponsor funds the output. The sponsor can reclaim the funding only if the signed plan names the sponsor as refund owner and the refund conditions are met.

## Consensus rules

### Deployment and scope

Let `H_S` be the first enforced block, strictly later than P2MR activation. Determine activation on the candidate parent's branch. Require active [BIP 68](https://bips.dev/68/) sequence locks and the first DIP's reserved-leaf semantics. Allocate **leaf version d6** provisionally for PSTB alone, with control byte **d7**. Deployment must not conflict with another assignment or with PMKB enforcement. No existing d2 policy or global opcode changes.

Include both d6 formats from the first enforcement of this draft. This tightens the original P2MR reserved leaf rules. A build already enforcing the earlier sweep-only d6 draft rejects the new format. Do not mix those regtest deployments. Adding refunds after enforcement of that older rule would require a separate deployment design.

| Network | N (blocks) | Earliest eligible block for a commitment created at h |
|---|---:|---|
| Mainnet | 1,440 | h + 1,440 |
| Testnet | 144 | h + 144 |
| Regtest | 10 | h + 10 |

From `H_S`, apply the following rules in addition to all existing checks.

1. Reject new exact P2PKH outputs (`76 a9 14 <20 bytes> 88 ac`), including change, zero-value outputs and Dogecoin coinbase payouts. This does not apply to the AuxPoW parent coinbase.
2. For each non-coinbase transaction, inspect the actual spent outputs and revealed native P2MR leaves. **Any exact P2PKH input requires the full sweep below.** Every d6 spend must be either the final input of a valid sweep or the sole input of a valid delayed refund under section 5. Reject any other combination, including the PMKB reserved witness. Other transactions retain their existing rules.
3. Require commitment creation height `h >= H_S`. No pre-activation commitment qualifies. Existing P2PKH coins have no deadline, but their first possible sweep is at least N blocks after activation. This temporary spending interruption requires explicit deployment review. Announce the change well in advance. Do not fund reserved leaves or distribute signed templates before enforcement.

A first-DIP node already accepts the mixed transaction with empty legacy witnesses and a native reserved leaf satisfying the root check. PSTB tightens that leaf's semantics and P2PKH spends. It does not use or widen the [PMKB witness reservation](DIP-P2MR.md#p2pkh-witness-reservation). Earlier relay policy may still reject it. Compatibility must be tested with actual binaries.

### Encoding and sweep transaction shape

Use canonical CompactSize `CS`, `V(x) = CS(len(x)) || x`, and the [P2MR tagged hash T](DIP-P2MR.md#single-leaf-commitment). Concatenate in wire order. Integer widths are little-endian. Hashes are raw bytes. Hex constants are bytes. Use standard Dogecoin money ranges, checked sums and minimal pushes. Reject unexpected fields, lengths, trailing bytes and noncanonical encodings.

| Field | Required value |
|---|---|
| Version, locktime | 2, 0 |
| Inputs 0 through n−1 | n ≥ 1 distinct exact P2PKH prevouts in the signed order. Sequence 0xffffffff. Empty witness. |
| Each legacy scriptSig | Exactly two minimal pushes, a valid DER ECDSA signature ending in 0x81 and the corresponding serialized public key. Preserve legacy-valid key encodings. |
| Last input n | Exactly one native P2MR d6 commitment, empty scriptSig, sequence exactly N, witness below |
| Outputs | At least one payment followed by exactly one authorization output, last, value zero and script `6a 20 <M>`. No other OP_RETURN outputs. Ordinary output checks and the P2PKH ban apply. |
| Commitment witness | Exactly four items `[P, signature, body, d7]`. No annex or siblings. Apply first-DIP framing and item limits. |

### 1. Sign the payment template offline

Use a fresh 48-byte SHRINCS migration key P. Derive R as its [policy B root](DIP-P2MR.md#single-leaf-commitment). G is the genesis hash. Pick the exact positive commitment value B in base units. For each legacy input use its outpoint, UTXO creation height, amount, script and exact public key bytes. Include every row, even for repeated keys.

```text
prev(i) = prev_txid_wire || vout:u32
coin(i) = amount:i64 || V(previous_scriptPubKey)
row(i)  = prev(i) || birth(i):u32 || coin(i) || V(pk(i))
M0      = T("DogePQ/PSTB/v2/Authorization",
            G || R || B:i64 || N:u32 || CS(n) || row(0) || ... || row(n-1))
M       = M0                                      # original plan
M       = T("DogePQ/PSTB/v2/RefundPlan", M0 || F)  # refundable plan
```

For a refundable plan, choose a policy B refund key P_f and verify its 32-byte root F before signing. Prefer a fresh key separate from the migration key. Every legacy signer must check the refund owner, the fixed delay and the correct M variant. The actual body length selects the variant at validation. A publisher cannot substitute its own key on a valid sweep.

Build all outputs including M. Each legacy key signs with **SIGHASH_ALL | SIGHASH_ANYONECANPAY (0x81)**. Use the ordinary legacy signature algorithm. This commits each signer to its own input and every output, including M. Every signer must independently verify the ordered manifest behind M, the destination, B and the total fee. The flag alone does not authenticate the other inputs. Consensus reconstructs M and verifies it against the signed output.

```text
T0 = stripped serialization with exactly the n signed legacy inputs and all outputs
X  = SHA256d(T0)
C  = T("DogePQ/PSTB/v2/Record", M || X)
```

T0 omits the last input entirely and encodes the count n. There is no placeholder input, witness marker, flag or stack. Preserve every scriptSig byte. T0 is a private signing template, never a broadcast transaction. Adding the last input preserves the legacy signatures. Adding, removing or reordering a legacy input breaks the manifest check. Changing any signed input encoding also changes X.

### 2. Create the spendable commitment

```text
base = 50 53 54 42 || N:u32 || C
body = base                                       # original, 40 bytes
body = base || F                                  # refundable, 72 bytes
root = T("TapLeaf", d6 || V(body))
scriptPubKey = 52 20 || root                      # 34 bytes
```

The publisher needs only this script and B. A dedicated payment, an unrelated transaction or a Dogecoin coinbase can create the output. The funding transaction must independently satisfy the active rules. The wallet checks the actual outpoint and value before relying on them. Require B > 0 and exact equality to the committed value. Dust, relay and sponsorship terms are separate wallet considerations. No independent publisher signature is required for a sweep. A sponsor expecting a refund must verify the exact funding script against C, N and its own F before paying. The outer address alone does not prove the refund terms.

### 3. Check age and authorize release

Append the commitment outpoint as the last input. Its coin must be unspent in the candidate branch. Require `0 < birth(i) < h` for every legacy input. Reject unknown heights. Apply a **fixed CSV condition** to this input only. Its sequence must equal N, with disable and time flags clear. Require block-based BIP 68 sequence locks to pass, equivalently `candidate_height >= h + N` for this input. Enforce ordinary coinbase maturity as well. At h + N − 1 reject, at h + N the delay passes. Evaluate eligibility for the next block in the mempool.

This is a restricted leaf rule with [BIP 112](https://bips.dev/112/) semantics and an exact sequence requirement. The P2MR leaf interpreter must enforce it. Placing an opcode byte in an opaque body or relying on a wallet's choice of sequence does not enforce a delay. No general-purpose script interpreter is assumed.

```text
Y = SHA256d(stripped serialization of the complete sweep including the last input)
D = T("DogePQ/PSTB/v2/Release",
      G || Y || CS(n+1) || coin(0) || ... || coin(n) || root)
```

Use D as the signer digest under the [P2MR SHRINCS profile](DIP-P2MR.md#shrincs-context-and-signer-encoding), with the same context, indicator and exact signature lengths. This authenticates the selected commitment outpoint and all actual spent amounts and scripts. The witness itself is excluded from Y. A different outpoint with the same root and value requires a new release signature and its own maturity check.

### 4. Validate the sweep

1. Apply the shared block precheck below. Enforce the transaction shape, all normal input and output rules, sequence locks, maturity and the selected branch's activation state. Never infer eligibility from a transaction-supplied height.
2. Reconstruct R and M using the actual UTXOs, signed keys, network and delay. Check the last output. Remove only the final input and reserialize to obtain X. Rebuild C, the complete body and the root. Require equality to the revealed body and to the native commitment program. Apply the common P2MR root and control checks.
3. Check each ordinary ECDSA signature against the complete transaction with exactly 0x81. Verify the SHRINCS signature against P and D. Reject any failure. Include the actual last input amount when computing the fee.
4. Spend all inputs using ordinary UTXO and undo rules. Recheck after disconnects and on each candidate branch. Cache entries must respect spent data, witness, activation and branch context. No historical transaction lookup, separate commitment index, new block header field or extra coinbase commitment is needed.

### 5. Optional delayed refund

Alice may designate herself or a sponsor **before signing**. The designated party backs up the funding outpoint, C, the network, the refund address and the policy B signing backup. They can recover an unspent commitment without the signed template, migration secret or legacy public keys, even after the legacy coins have moved. The original 40-byte body has no such path. Funding a transaction confers no refund authority by itself.

| Network | First sweep | First refund for a 72-byte body |
|---|---:|---:|
| Mainnet | h + 1,440 | h + 43,200 (about 30 days) |
| Testnet | h + 144 | h + 4,320 |
| Regtest | h + 10 | h + 300 |

Use the candidate branch's confirmation height h. Apply ordinary coinbase maturity in addition to both delays. A refund requires **all** of these checks.

1. Spend exactly one confirmed native P2MR output created at or after H_S. Require transaction version 2, locktime 0, empty scriptSig, sequence exactly **30 × N** and candidate height at least h + 30 × N. Enforce block-based relative locks. Reject any extra or disabled sequence bits. Neither the sender nor the publisher can shorten the delay.
2. Require exactly four witness elements `[P_f, signature, body, d7]` with no annex or siblings. Require the exact 72-byte body, tag, network N and d6 leaf hash matching the spent program. Parse C as opaque bytes. Derive F from the supplied 48-byte SHRINCS public key P_f using the policy B root function and require equality to the final 32 bytes of body.
3. Require exactly one output with script `52 20 || F` and value strictly positive and at most the spent amount. The difference is the fee. A refund cannot redirect the money or add legacy inputs, change, data or additional funding inputs.
4. Verify the ordinary P2MR SHRINCS profile over the following domain-separated digest. The input outpoint and return amount are covered by Y_f. The actual previous amount and script are covered by coin(0).

```text
Y_f = SHA256d(stripped serialization of the refund transaction)
D_f = T("DogePQ/PSTB/v2/Refund", G || Y_f || coin(0))
```

5. Apply normal UTXO consumption, undo and branch checks. Re-evaluate age and unspent status for the next block after a reorganization. A refund and a sweep spending the same commitment conflict even if included in the same candidate block.

**Refund eligibility leaves the sweep open.** From that height onward, either transaction can confirm first. The other loses that funding input. A pending refund gives no guarantee of cancellation. A sponsor holding the refund key can end the migration opportunity for that outpoint after the delay. A separate publication of the same plan has its own outpoint, age and signatures.

For example, refunding a 0.10 DOGE commitment with a 0.02 DOGE fee returns 0.08 DOGE. The original publication fee is separate. Estimate the actual signed size against both relay and mining fee rates before funding. A 0.01 DOGE commitment may leave no standard refund after fees. A refund requires a signed transaction. Nothing is returned or removed automatically. A lost key, inadequate funding for dust and fees or unavailable signing data can still leave an unspent coin indefinitely.

A stateless refund has 94 stripped bytes and 5,905 serialized witness bytes, plus the two-byte marker and flag. This gives **6,283 WU or 1,571 vB**. With a 1,000,000 koinu per 1,000 vB template floor and a 1,000,000 koinu return, the wallet needs at least **2,571,000 koinu (0.02571 DOGE)** for this example. This estimate assumes a lower relay floor and no dust surcharge. Rates and actual signature sizes can change. An external signer should compare the fee to the signed size before broadcast.

### Verification budget

Keep the [shared precheck](DIP-P2MR.md#block-wide-budget-precheck), weight, stripped-size and legacy sigop limits. For this draft retain a conservative legacy hashing allowance for all inputs even though each 0x81 preimage contains only one legacy input. O is the serialized output vector length including count and M. Q is 200 for stateful and 750 for stateless SHRINCS.

```text
L_bound = 8 + byte_length(CS(n+1)) + 41*(n+1) + O + 25 + 4
cost    = Q + n * ceil(L_bound / 512)
```

For a refund the total cost is Q alone. For a sweep use the formula above. Charge Q once to the commitment input and the remaining work at transaction level. Do not charge d6 a second time as a d2 spend. Check framing, bounded sizes and costs before starting or queuing signature checks. Use checked 64-bit arithmetic. Reject overflow or totals above 16,000 per input, 40,000 per transaction or 400,000 per block shared with native P2MR. These are proposed accounting units, not CPU measurements. Benchmark manifest reconstruction, serialization, UTXO reads, hashing and verification before deployment.

With one P2MR destination and the manifest, O = 87. At 695 legacy inputs plus the commitment, the stateless cost is 39,670 units. At 696 it jumps to 40,422. [Relay weight can bind earlier](README.md#batch-limits). The refund option adds 32 witness bytes to a sweep and leaves its verification cost unchanged.

## Wallet operation and limits

| Event | Required handling |
|---|---|
| Prepare | Verify activation, all keys, prevouts, birth heights, fee and destination. Prefer verified P2MR recipients. The root alone does not reveal the recipient's policy. Back up the exact signed T0, migration secret and state, network, B, inputs and funding outpoint. Test restoration. |
| Wait | Keep T0, public keys and leaf data private. Check the active tip, all inputs, commitment amount and maturity before release. Wait for all batches sharing a key. A delay gives the owner a head start. A relay may prefer a conflicting sweep already in its pool with an older commitment, but miners can include any valid sweep. |
| Fee or destination changes | Changing the sweep fee or destination changes T0 and requires a new commitment and delay. To raise the package fee while keeping the sweep unchanged, see [optional CPFP](#optional-cpfp). A new plan cannot cancel a released payment. Avoid overlapping batches. An unavailable input invalidates the plan. |
| Reorganization | A surviving outpoint with unchanged data needs a fresh age check. If legacy birth heights change, rebuild M. A replacement funding outpoint needs a fresh release signature. If funding disappears, stop and reassess exposure before restarting. |
| Signing retry | Rebroadcast identical bytes where possible. Never reuse stateful signing positions. Follow P2MR backup rules. Prefer stateless signing when appropriate. |
| Abandoned funding | Check the body format and refund height. For a refundable plan, retain C and the refund key backup independently of T0. Cancel automatic sweep submission before requesting a refund. Previously broadcast transactions may still confirm. Original plans can strand B permanently. |

### Optional CPFP

A wallet can use child pays for parent (CPFP) to encourage miners to confirm a mature, unconfirmed sweep. The sweep is the parent. Its bytes, fee and signatures stay unchanged. Only the child needs a new signature or signatures. No new commitment or additional wait is needed. CPFP adds no consensus rule or mandatory output.

1. **Plan before signing T0.** Prefer an existing P2MR change output the wallet can spend. If the sweep pays only Bob, Bob can use his output for CPFP. Alice cannot raise the fee herself unless she controls a spendable output. In the example above, adding change after signing would require a new plan.
2. **Price the child.** Spend the selected unconfirmed output back to a wallet-controlled P2MR address. For a parent and child with no other unconfirmed ancestors, divide their combined fees by their combined virtual size to get the package fee rate. Check the signed sizes, fee budget, dust threshold and local relay limits before broadcasting.
3. **Submit and check.** If the node already has the parent, submit the child. If the parent falls below the node's fee floor, submit both in parent-first order to a node that supports package admission. Check acceptance of both transactions. Local acceptance does not guarantee peer relay or mining.

For example, a 1,000 vB sweep paying 0.01 DOGE and a 500 vB child paying 0.02 DOGE together pay 0.03 DOGE for 1,500 vB, or 0.02 DOGE per 1,000 vB. The sweep still pays 0.01 DOGE.

### Security assumptions and deployment review

- The old signing keys must be secure when preparing the payment. Publication grants no exclusivity. No guarantee is made for prior disclosure, conflicting valid authorizations, censorship or deep reorganizations.
- Before enforcement, reserved leaves do not check the new signature. Legacy validators alone cannot enforce the manifest or prevent reuse of detached 0x81 signatures. Restrict funding and signing to a settled activation. Reorgs across activation and disclosure of signed templates require explicit review.
- The migration rule applies even when no legacy witness is present. Only a valid delayed refund can consume the commitment separately. A matching extra output does not confer signing authority. A copied plan cannot release a different payment under the same commitment.
- The proposed 2-of-3 extension in [the earlier draft](https://github.com/skardas/dips/blob/24dcfb6b0763d3228158e72bc0e1587f53124169/DIP-PSTB.md#2-of-3-quorum-anchors-proposed-extension) is outside v2. No subset selection is permitted.

## Test coverage and open work

See [the comparison](README.md#migration-options) and [the executable vectors](tests/test_pstb.py). The fixture uses synthetic UTXOs. Its refundable mainnet-format example has h = 100, N = 1,440, a 1 DOGE commitment and a 0.01 DOGE refund fee. At height 43,300, D_f in raw byte order is `3e80ccdf885e2f9b74a80ce3a0da512209fe88b187dc12d3c6b372a89ab4e561`. The [experimental DogeGo branch](https://github.com/skardas/dogego/tree/dip-pstb/core) implements the regtest path. Independent validation is still required before selecting this design.

- Cross-check both signature modes, exact bytes, admission and block acceptance on independent implementations. Exercise P2MR-only and upgraded nodes, activation boundaries, stripped peers, pruning, AuxPoW, reorgs and competing spends.
- Test invalid witness flags, missing or repeated commitment inputs, wrong roots, amount changes, invalid signatures, output ordering, CSV bypass flags, time locks and coinbase maturity. Check resource boundaries and worst-case costs.
- Review the funding incentive, abandoned-output cost, initial delay, backup safety, minimum fee policy, activation rollback and the 0x81 signing contract. No security audit or mainnet readiness is claimed.

## References

- [Dogecoin legacy signature serialization](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/script/interpreter.cpp)
- [BIP 68](https://bips.dev/68/), [BIP 112](https://bips.dev/112/) and [BIP 141](https://bips.dev/141/)
- [PMKB alternative](DIP-PMKB.md) and [common P2MR rules](DIP-P2MR.md)
