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

## What changes?

Dogecoin would activate SegWit and Pay-to-Merkle-Root (P2MR) together. SegWit carries signatures in a separate part of a transaction called the **witness**. P2MR lets the receiver choose which signatures will be needed to spend the coins.

Existing P2PKH addresses keep working. [DMB](DIP-DMB.md) would change those rules only if activated separately. P2MR can work on its own.

## Example payment

1. Alice chooses policy D. Her wallet creates two independent keys and backs up both.
2. Her wallet combines the two signing requirements into one record, called a **leaf**. Its 32-byte hash is the **root** in her address.
3. Bob sends 10 DOGE to that address. He only needs the address.
4. Alice spends the 10 DOGE. Her wallet reveals the leaf and signs the same payment with both keys. A node checks the root and both signatures. If either signature is missing, the spend fails.

## Choose one policy per address

| Policy | Required on every spend | Wallet consequence |
|---|---|---|
| A | ECDSA on P-521 | Small classical signature. No post-quantum protection. |
| B | SHRINCS | One hash-based signing key. This is the root format used by DMB. |
| C | Falcon-padded-1024 | One lattice-based signing key. |
| D | SHRINCS **and** Falcon-padded-1024 | Generate independent keys. Losing either key without a usable backup locks the funds. |

![Four independent single-leaf P2MR addresses. A uses P-521, B uses SHRINCS, C uses Falcon-1024 and D requires both SHRINCS and Falcon-1024.](p2mr-overview.png)

Each column shows a different address. To change policy, spend the coins to a new address. Policy A is classical. The term “post-AI” describes the motivation for the proposal and gives no security guarantee.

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

Nodes limit signature work as well as transaction size. These draft limits apply alongside weight, stripped size and legacy signature operation limits.

| Parameter | Units |
|---|---:|
| Maximum per input | 16,000 |
| Maximum per transaction | 40,000 |
| Maximum per block, shared across both deployments | 400,000 |
| One P-521 verification | 2,650 |
| One Falcon-padded-1024 verification | 350 |
| One stateful SHRINCS verification | 200 |
| One stateless SHRINCS verification | 750 |

For each input, add the cost of every required signature. Read the SHRINCS mode from its indicator and check its length. Reject unknown suites.

**Example.** Policy D costs 200 + 350 = **550 units** with stateful SHRINCS or 750 + 350 = **1,100 units** with stateless SHRINCS. Two inputs using the second option cost 2,200 units. Creating the output costs no signature units.

Use checked 64-bit sums. Reject overflow and totals above a limit. Equality passes. Charge the same amount on cache hits. Apply input and transaction limits to mempool entries and all limits to block templates and blocks.

Let `H_D` be the first block enforcing DMB. From `H_P`, count native P2MR spends. Only after DMB activates do upgraded nodes also count the [DMB transaction cost](DIP-DMB.md#verification-budget). Both share **one block budget**.

### Block-wide budget precheck

Before executing or queuing **any** transaction signature check for a candidate block, including legacy checks, verify that the entire block fits the active limits. Reject immediately on failure. The limits determine consensus validity. This ordering lets a validator reject an excess in the last transaction before spending CPU on earlier signatures.

1. Start at zero. Skip the coinbase input and include its outputs in the temporary view under the usual maturity rules. Resolve spent outputs in transaction order from the parent UTXO view and a temporary record of outputs created and spent earlier in the block. Reject missing, forward or already spent inputs. Classify each spend by the actual previous script. Witness bytes alone cannot establish the spending policy.
2. Check the framing and lengths needed to calculate costs. For P2MR, read the permitted clause list and signer encodings, including both D signers. Apply the input and transaction limits and add each transaction total once using checked arithmetic. Follow the deployment boundary above for reserved P2PKH witnesses. From `H_D`, DMB-aware nodes include the [sweep charge](DIP-DMB.md#block-wide-budget-precheck) in this pass.
3. Reject a total above 400,000. If the pass succeeds, run all ordinary and activated checks against the same block and parent, including leaf commitments and signatures. Do not add the charges a second time. Discard temporary accounting on every exit. No persistent index is required.

**Mixed block example.** Ten 600-input DMB sweeps cost 398,500 units in the [test case](DIP-DMB.md#connectblock-tests). Two stateful policy D spends bring the total to 399,600. A third raises it to 400,150. Reject that block before checking any signature.

### P2PKH witness reservation

This is the only exception for ordinary non-witness inputs. It is part of the first deployment even if the second DIP is never adopted.

A non-coinbase transaction may carry a nonempty legacy witness only if **every** spent output is exactly `76 a9 14 <20 bytes> 88 ac`. Input zero must contain exactly one item beginning with ASCII `DMS2` and measuring **4 through 8,192 bytes inclusive**, including that prefix. Every other witness must be empty. All ordinary script checks still apply. An entirely empty witness remains valid.

Check the reservation against the complete spent-output vector. For a matching transaction, pass an empty witness view to the legacy script checker for input zero only. Preserve the original transaction for wtxid, weight, coinbase commitment and later DMB validation. Keep every legacy check enabled. All other inputs follow their usual witness rules. A first-DIP node must continue to recognize the reservation even after other nodes upgrade.

Before DMB activates, the bytes after the prefix are opaque. Nodes enforce the framing, weight and block commitment only. Reserved items are nonstandard by default. Wallets must not broadcast migration proofs in this interval. A node implementing only this DIP must accept a later, otherwise valid DMB block without understanding the proof.

**Why reserve this space now?** Standard BIP 141 rejects a nonempty P2PKH witness. This exception lets DMB add checks later by narrowing what nodes already accept. Without the exception, the proposed later deployment would require changing the witness format or the upgrade plan.

### Verification benchmarks

Earlier single-input tests used the SHRINCS prototype at `a932417e9` and Core `13ab626ec` for transaction sizes. Each transaction had one P2MR output and no annex. Times below cover signatures only. The last column shows the 95th percentile across samples.

| Policy | SHRINCS mode | Units | Weight (WU) | Median (µs) | 95th percentile (µs) |
|---|---|---:|---:|---:|---:|
| A | None | 2,650 | 621 | 474.9 | 504.5 |
| B | Stateful, depth 1 | 200 | 1,020 | 50.1 | 56.5 |
| B | Stateful, depth 255 | 200 | 5,091 | 99.8 | 109.8 |
| B | Stateless | 750 | 6,249 | 313.8 | 339.7 |
| C | None | 350 | 3,497 | 64.1 | 80.7 |
| D | Stateful, depth 1 | 550 | 4,132 | 110.5 | 123.2 |
| D | Stateful, depth 255 | 550 | 8,203 | 161.1 | 178.6 |
| D | Stateless | 1,100 | 9,361 | 356.2 | 377.6 |

Native calibration used 200 units for about 50 µs of depth-one SHRINCS work. Rounding Falcon's 95th percentile up at that rate gives 350 units in steps of 50. P-521 keeps its higher experimental floor of 2,650. These charges need tests on more hardware.

## Wallet safety

Wait for activation. Restore the keys and check the address before accepting deposits. For D, test recovery of both keys. A normal P2PKH payment reveals the public key when broadcast.

Use stateless SHRINCS by default. Stateful signing uses numbered positions. Save each reservation before signing and prevent reuse across backups and devices. If the position is uncertain, use stateless signing with a verified key or stop. Review Falcon signing for side channels.

## Before activation

- The prototype lacks the reservation and the four-policy restriction. Finalize suite IDs, signature formats, digest test vectors, costs and deployment rules. Keep existing finality rules.
- Test all four policies, wrong keys, changed payments, missing signatures, invalid leaves and extra siblings. Test reserved items of 3, 4, 8,192 and 8,193 bytes and items on the wrong input.
- Test exact limits, overflow and one unit over each limit. Count queued jobs and verifier calls with warm and cold caches. An over-budget block must start neither. Test same-block spends, forward references and double spends.
- Test legacy peers with stripped blocks and upgraded peers with full blocks. Cover AuxPoW, compact blocks, pruning and reorganizations. Before DMB activation, show that a P2MR-only release accepts otherwise valid DMB blocks.

## References

The supplied *Dogecoin P2MR — One spending policy per address* community draft and diagram dated 20 December 2026 define the policy choices. [BIP 360](https://bips.dev/360/) motivates the root commitment. Signature references include [FIPS 186-5](https://csrc.nist.gov/pubs/fips/186-5/final), the [SHRINCS draft](https://github.com/SHRINCS/shrincs-bip/blob/aba7b302fbd97059a52f06c3feb2acde9d3f56e0/SHRINCS.md) and [Falcon parameter sets](https://openquantumsafe.org/liboqs/algorithms/sig/falcon.html).
