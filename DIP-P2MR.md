# Post-AI and post-quantum migration for Dogecoin

| DIP field | Value |
|---|---|
| Number | Unassigned |
| Short name | P2MR |
| Layer | Consensus (proposed soft fork) |
| Type | Standards Track |
| Status | Draft for discussion |
| Deployment | First Dogecoin SegWit activation, together with P2MR |
| Alternative later proposals | [PMKB](DIP-PMKB.md) or [PSTB v2](DIP-PSTB.md), subject to separate approval |

## What changes?

Dogecoin would activate SegWit and Pay-to-Merkle-Root (P2MR) together. SegWit carries signatures in a separate part of a transaction called the **witness**. P2MR lets the receiver choose which signatures will be needed to spend the coins.

Existing P2PKH addresses keep working. Either [migration option](README.md#migration-options) would change those rules only if activated separately. P2MR can work on its own.

**Draft status.** The original prototype and the patched test builds differ. The [release checklist](#before-activation) lists the remaining work. Do not send funds before activation.

## Example payment

Alice chooses policy D and backs up two independent keys. Her wallet puts both requirements in one leaf. Bob only needs the address to send 10 DOGE.

```mermaid
flowchart TD
    A["Alice · SHRINCS key"] --> C["One leaf requiring both signatures"]
    B["Alice · Falcon key"] --> C
    C --> D["Address commits to the 32-byte root"]
    D --> E["Bob sends 10 DOGE"]
    E --> F["Alice reveals the leaf and signs the spend twice"]
    F --> G{"Root matches and both signatures pass?"}
    G -->|Yes| H["Policy satisfied"]
    G -->|No| I["Reject"]
    style H fill:#dcfce7,color:#14532d,stroke:#15803d
    style I fill:#fee2e2,color:#7f1d1d,stroke:#b91c1c
```

## Choose one policy per address

| Policy | Required on every spend | Wallet consequence |
|---|---|---|
| A | ECDSA on P-521 | Small classical signature. No post-quantum protection. |
| B | SHRINCS | One hash-based signing key. This is the root format used by both migration drafts. |
| C | Falcon-padded-1024 | One lattice-based signing key. |
| D | SHRINCS **and** Falcon-padded-1024 | Generate independent keys. Losing either key without a usable backup locks the funds. |

![Four independent single-leaf P2MR addresses. A uses P-521, B uses SHRINCS, C uses Falcon-1024 and D requires both SHRINCS and Falcon-1024.](p2mr-overview.png)

Each column shows a different address. To change policy, spend the coins to a new address. The term “post-AI” describes the motivation for the proposal and gives no security guarantee.

## Specification

### Deployment boundary

Let `H_P` be the first block enforcing this DIP. Determine deployment state from the candidate block’s parent. Before `H_P`, existing rules apply. From `H_P` onward, nodes enforce the witness container, all four initial policies, the [leaf version rules](#future-leaf-versions) and the P2PKH witness reservation together. Mainnet and testnet heights and the signaling mechanism remain unassigned.

| Candidate block | Native P2MR | Ordinary P2PKH spending | Reserved P2PKH witness |
|---|---|---|---|
| Before `H_P` | No P2MR protection | Existing rules | Unavailable |
| From `H_P` until any later migration activation | Four policies enforced | Still valid | Optional and opaque |
| At and after a separately approved PMKB activation | Same four policies | Subject to [PMKB](DIP-PMKB.md) | Mandatory for covered spends |
| Alternatively, after PSTB activation | Same four policies plus a restricted d6 commitment | Subject to [PSTB v2](DIP-PSTB.md) | Empty legacy witnesses required |

PSTB uses the existing native reserved-leaf path on the final input of a sweep or the sole input of a refund. A P2MR-only validator checks the reserved leaf's commitment and any ordinary legacy scripts. The later PSTB rules enforce the fixed delays, payment or refund destination and corresponding authorization.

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

Policies A through D use leaf version `d2` and the encoding below. Hex constants denote bytes. `V(x)` means canonical CompactSize byte length followed by x. Tags are ASCII. Hashes use raw bytes.

```text
T(tag, x)     = SHA256(SHA256(tag) || SHA256(tag) || x)
K(s, pk)      = T("DogePQ/SegWitKey/v1", s || V(pk))
clause(s, pk) = s || 01 || 01 || K(s, pk)
body          = 00 || clause_count:u8 || clauses
R             = T("TapLeaf", d2 || V(body))
```

Flags must be zero. Each clause requires one signature from its sole committed key. Only the ordered suite lists A = [P-521], B = [SHRINCS], C = [Falcon] and D = [SHRINCS, Falcon] are valid. SHRINCS uses suite byte `04`. DogeGo profile v1 provisionally uses `05` for P-521 and `06` for Falcon-padded-1024. Network-wide allocation remains open. Changing a suite byte changes the commitment. Reject unknown suites, extra clauses, alternate orders, key paths, time locks inside the leaf and nonzero Merkle depth.

**Policy B example.** For a 48-byte public key P, the 37-byte body is `00 01 04 01 01 || K(04,P)`. The root is `T("TapLeaf", d2 || 25 || body)`, with hexadecimal length `25`. This same function derives the PMKB binding root without creating a funded output.

For a serialization-only test, let P be the 48 consecutive bytes from hex 00 through 2f. This fixture tests the commitment calculation only. It carries no claim of a spendable key.

```text
K = 37da5d10f981e8534e79960bd34ff16c60eac9d09c19ba7d52f06947b694acdb
R = 4dd23efbec5bcbb8bc9edcb7b2d92a0459ccc55ad998284470980dc7216eeeca
```

### Future leaf versions

A later soft fork can add a new signature algorithm or a rule that requires several signatures. The address format stays the same. Each address still commits to one leaf. The first deployment activates only `d2` and reserves the even versions from `d4` through `fe`. Reject all other versions. Later leaf activations leave policies A through D unchanged.

**Example — 2-of-3 SHRINCS.** Suppose a later soft fork activates `d4` for this rule. Alice, Bob and Carol each have a different SHRINCS key. Their wallet creates one address that commits to all three keys and requires two signatures.

| Who signs the same payment? | Result after activation |
|---|---|
| Alice and Bob, Alice and Carol, or Bob and Carol | Accept if both signatures are valid |
| Alice alone, even if she signs twice | Reject |

The node checks two distinct key positions and both signatures. Two stateless signatures cost 1,500 units under the current budget.

**Do not use a reserved version before activation.** Anyone who knows the leaf body can satisfy the root check without a signature. Wallets must wait for activation before issuing an address for that version. A sender cannot tell the version from the address alone.

### Spend verification

Apply these checks to every P2MR input in both the budget pass and spend verification.

1. Require the native program, an empty scriptSig and witness items of at most 8,192 bytes each. If the stack has at least three items and the last starts with `50`, set it aside as the annex. An annex is nonstandard for relay.
2. Require at least two remaining items. The last two are the body and a one-byte control. No sibling hashes are allowed. Require an odd control byte and clear its low bit to get the leaf version. For example, `d3` selects `d2` and `d5` selects `d4`.
3. Check that `T("TapLeaf", version || V(body))` equals the output root. Changing the version changes the root.
4. Determine activation from the candidate block’s parent. For a reserved, inactive version, skip interpretation of the body and arguments. Charge zero signature units and treat the spend as nonstandard for relay. All common block and transaction rules still apply.
5. For an active version, enforce its own rules and shared budget. Reject any failure. This lets upgraded nodes add checks while earlier nodes still accept valid spends.

For `d2`, require the stack `[hash_type, signer_items…, body, control, optional_annex]` in serialization order.

1. Parse the body and require one of the four allowed clause lists.
2. Require one signer item per clause in order. Each contains key index `00`, the public key and signature. Enforce the suite lengths and match each key commitment. Reject trailing data.
3. For the initial draft use full-transaction signing with an empty hash-type item. Bind the genesis hash, transaction version, locktime, ordered input outpoints, amounts, previous scripts, sequences, outputs, input index, root, leaf and any annex. Compute the [spend and signer digests](#spend-and-signer-digests) below. Both D signatures must authorize the same spend digest.
4. Enforce the [shared verification budget](#shared-verification-budget) before signature verification, including both checks for policy D. Then verify every required signature.

| Suite | Public key | Signature | Encoding |
|---|---:|---:|---|
| P-521 | 67 B | 132 B | Compressed SEC1, fixed-width r and s, low-S, SHA-512 over the signer digest |
| SHRINCS | 48 B | 5,777 B stateless | Stateful length depends on the signature indicator |
| Falcon-padded-1024 | 1,793 B | 1,280 B | Padded encoding only |

### SHRINCS context and signer encoding

In profile v1 a signer item is exactly `00 || public_key || signature`, with no inner length prefixes. SHRINCS v0.2.0 uses the fixed 23-byte ASCII context `dogecoin/segwit-p2mr/v1`. Split the public key into three 16-byte fields `pk_seed || sl_root || sf_root`. For signer digest M, the internal contextualized string is `00 17 || context || sf_root || M` in stateless mode and `00 17 || context || sl_root || M` in stateful mode. The prefix bytes are hexadecimal. The context is absent from the wire. The first signature byte is the indicator. Hex `ff` selects stateless mode. For every other indicator b, compute the exact length in bytes as follows.

```text
depth  = 255 - b
width  = min(8, ceil(depth / 8))
length = 17 + width + 514 + 16 * depth
```

### Spend and signer digests

Use the tagged hash T and string encoding V from [Single-leaf commitment](#single-leaf-commitment). All integers below use little-endian encoding. Hashes are 32 raw bytes. Use wire order for the genesis hash and previous transaction hashes. H is single SHA256. Each H over a list hashes the concatenation in transaction order without a count. Amounts are in the smallest unit.

```text
prevouts  = H(concat(prev_txid || vout:u32))
amounts   = H(concat(spent_value:i64))
scripts   = H(concat(V(spent_scriptPubKey)))
sequences = H(concat(sequence:u32))
outputs   = H(concat(value:i64 || V(scriptPubKey)))
msg       = 00 || genesis || 00 || version:i32 || locktime:u32
         || prevouts || amounts || scripts || sequences || outputs
         || spend_type:u8 || input_index:u32 || [H(V(annex))]
         || leaf_hash || 00 || ff ff ff ff || R
D_spend   = T("DogePQ/SegWitSpend/v1", msg)
M         = T("DogePQ/SegWitSign/v1", suite:u8 || clause_index:u8 || K || D_spend)
```

The first two zero bytes denote epoch and hash type. The last zero denotes key version and the following four bytes encode the code separator position. Use spend type `02` without an annex and omit the bracketed field entirely. With an annex use `03` and include its hash, counting the initial `50` in the annex length. Indices start at zero. For the single active leaf, `leaf_hash = R`. K is the current clause’s key commitment.

**Serialization vector.** Use the policy B example above for R and K, version 2, locktime 123, mainnet genesis (display hash `1a91e3dace36e2be3bf030a65679fe821aa1d6ef92e7c9902eb318182c355691`, reversed for serialization), and no annex. To test the two digest functions in isolation, supply a synthetic leaf hash of 32 bytes `ab` for both indices. This fixture is not a valid spend. Ranges below are inclusive hex byte sequences.

| Input | Previous hash | vout | Sequence (hex) | Spent value | Spent script |
|---|---|---:|---|---:|---|
| 0 | `00..1f` | 1 | `fffffffd` | 1000000000 | `52 20` followed by R |
| 1 | `20..3f` | 7 | `ffffffff` | 250000 | `76 a9 14`, twenty `11` bytes, `88 ac` |

Output 0 pays 900000000 to `52 20` followed by 32 zero bytes. Output 1 pays 5 to `6a0401020304`.

```text
D_spend[0] = b068503c7ba377f582780ae07c64b7e00ea692bd3196ce40f6e5761123bc2b14
D_spend[1] = 2410f8b2e3e94223e702c544262b6ddb8b04fef17785fee465a6cb837ffdf2f1
M[0,04,00] = f43653055ade7f45da81c18ec0ad84792aeeef2886e08aa3a13e058b2df7b3ff
```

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

For each active leaf, add the cost of every required signature. Read the SHRINCS mode from its indicator and check its length. Reject unknown suites.

**Example.** Policy D costs 200 + 350 = **550 units** with stateful SHRINCS or 750 + 350 = **1,100 units** with stateless SHRINCS. Two inputs using the second option cost 2,200 units. Creating the output costs no signature units.

Use checked 64-bit sums. Reject overflow and totals above a limit. Equality passes. Charge the same amount on cache hits. Apply input and transaction limits to mempool entries and all limits to block templates and blocks.

From `H_P`, count native P2MR spends. After a separate migration activation, include sweeps and any PSTB refunds in the **same block budget**. Count a PSTB d6 input once under its own rules.

### Block-wide budget precheck

Check the whole block before starting or queuing any signature checks, including legacy checks.

1. Start at zero. Skip the coinbase input. Resolve previous outputs in transaction order using the parent UTXO view and temporary changes. Apply coinbase maturity. Reject missing inputs, forward references and double spends. Identify each policy from the spent output.
2. Check framing and lengths. Apply the [leaf version rules](#spend-verification) before pricing the signatures. Count both policy D checks. After migration activation, include the applicable [PMKB](DIP-PMKB.md#block-wide-budget-precheck) or [PSTB](DIP-PSTB.md#verification-budget) cost.
3. Check input and transaction limits. Add each transaction once. Reject totals above 400,000. On success, use the same parent and block for full validation. Discard temporary accounting on every exit.

### P2PKH witness reservation

This is the only exception for ordinary non-witness inputs. It is part of the first deployment even if the second DIP is never adopted.

A non-coinbase transaction may carry a nonempty legacy witness only if **every** spent output is exactly `76 a9 14 <20 bytes> 88 ac`. The PMKB Witness on input zero must contain exactly one item beginning with ASCII `PMKB` (`50 4d 4b 42`) and measuring **4 through 8,192 bytes inclusive**, including that prefix. Every other witness must be empty. All ordinary script checks still apply. An entirely empty witness remains valid.

Check the reservation against the complete spent-output vector. For a matching transaction, pass an empty witness view to the legacy script checker for input zero only. Preserve the original transaction for wtxid, weight, coinbase commitment and later PMKB validation. Keep every legacy check enabled. All other inputs follow their usual witness rules. A first-DIP node must continue to recognize the reservation even after other nodes upgrade.

Before PMKB activates, the bytes after the prefix are opaque. Nodes enforce the framing, weight and block commitment only. Reserved items are nonstandard by default. Wallets must not broadcast migration proofs in this interval. A node implementing only this DIP must accept a later, otherwise valid PMKB block without understanding the proof.

**Why reserve this space now?** Standard BIP 141 rejects a nonempty P2PKH witness. This exception lets PMKB add checks later by narrowing what nodes already accept. Without the exception, the proposed later deployment would require changing the witness format or the upgrade plan.

## Wallet safety

Wait for activation. Restore the keys and check the address before accepting deposits. For D, test recovery of both keys. A normal P2PKH payment reveals the public key when broadcast.

Use stateless SHRINCS by default. Stateful signing uses numbered positions. Save each reservation before signing and prevent reuse across backups and devices. If the position is uncertain, use stateless signing with a verified key or stop. Review Falcon signing for side channels.

## Before activation

- The original prototype lacks the P2PKH witness reservation and the four-policy restriction. Ship both in the first release. Keep existing finality rules.
- Ratify suite assignments and the interoperability profile. Publish multi-client signing vectors and finalize costs and deployment rules.
- Test all four policies, wrong keys, changed payments, missing signatures, invalid leaves and extra siblings. Test reserved items of 3, 4, 8,192 and 8,193 bytes and items on the wrong input.
- Test a reserved leaf before and after activation and across a reorganization. Reject a changed version with the original root. Check that earlier nodes accept valid new spends and upgraded nodes reject missing or repeated signers.
- Test exact limits, overflow and one unit over each limit. Count queued jobs and verifier calls with warm and cold caches. An over-budget block must start neither. Test same-block spends, forward references and double spends.
- Test legacy peers with stripped blocks and upgraded peers with full blocks. Cover AuxPoW, compact blocks, pruning and reorganizations. Test each migration separately. Show that a P2MR-only release accepts all otherwise valid blocks under the candidate migration rules.

## Calibration

Single-input tests used the SHRINCS prototype at `a932417e9` and Core `13ab626ec` for transaction sizes. Each transaction had one P2MR output and no annex. Times cover signatures only.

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

200 units correspond to about 50 µs of depth-one SHRINCS work. Falcon's 95th percentile, rounded up in steps of 50 at that rate, gives 350 units. P-521 keeps its higher experimental floor of 2,650. These charges need tests on more hardware.

### Future leaf and precheck tests

Two local builds of `a932417e9` checked the same 25 candidate blocks. The earlier build treated `d4` as reserved. The upgraded build enforced the [2-of-3 SHRINCS](#future-leaf-versions) example from test height 2,200. This assignment applied only to the experiment.

- **Compatibility.** The earlier build accepted all 13 blocks the upgraded build accepted. After activation, all three signing pairs passed. The upgraded build rejected missing, repeated or invalid signatures. Both builds rejected a wrong root. All 30 `DisconnectBlock` calls restored the expected coins.
- **Budget.** With 400 units per stateful 2-of-3 input, 100 inputs (40,000 units) passed and 101 failed. A block at exactly 400,000 units passed. One more policy B input (400,200) failed.
- **Precheck.** Without it, the prototype checked 2,000 signatures before rejecting the 400,200-unit block in 121.89 ms. With the [block-wide precheck](#block-wide-budget-precheck), it rejected the block in 3.94 ms with zero signature checks and zero queued jobs. Timings are single samples.

### Legacy node compatibility

Use `IsWitnessEnabled` for both block checks and the coinbase witness commitment, so P2MR alone turns on SegWit.

Legacy Core `13ab626ec` still reads the old SegWit deployment state. With default regtest settings it [advertised](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/init.cpp#L1633-L1642) `NODE_WITNESS`, received full blocks and rejected them with `unexpected-witness`. With continuous signalling for the old SegWit bit, its [block check](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/validation.cpp#L3163) also rejected the stripped activation block with `bad-witness-nonce-size`.

Mainnet and testnet already set the old SegWit timeout to zero in this revision. In regtest, `-bip9params=segwit:0:0` fixed the service advertisement but not the block check. Only setting the timeout to zero before the [settings are copied](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/chainparams.cpp#L408-L430) fixed both. Upgraded nodes cannot change the rules an old peer enforces. With stripped blocks, legacy, P2MR-only and PMKB builds agreed on every valid block in local tests.

## References

The supplied *Dogecoin P2MR — One spending policy per address* community draft and diagram dated 20 December 2026 define the policy choices. [BIP 360](https://bips.dev/360/) motivates the root commitment. Signature references include [FIPS 186-5](https://csrc.nist.gov/pubs/fips/186-5/final), the [SHRINCS draft](https://github.com/SHRINCS/shrincs-bip/blob/aba7b302fbd97059a52f06c3feb2acde9d3f56e0/SHRINCS.md) and [Falcon parameter sets](https://openquantumsafe.org/liboqs/algorithms/sig/falcon.html).
