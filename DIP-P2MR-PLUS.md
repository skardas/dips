# P2MR Plus — Hybrid signatures, time-locked payments and recovery

**Draft for discussion · Proposed consensus soft fork after [P2MR](DIP-P2MR.md) · No activation date**

## What changes?

A receiver can add P-521 to any of the three post-quantum P2MR policies, delay a payment, or set up a separate set of recovery keys. The receiver makes these choices **before sharing the address**. A sender pays the same kind of Dogecoin address as in P2MR.

For example, Alice keeps her everyday keys on two devices and a second set of keys offline. She chooses B+ for both paths. She can spend with her everyday SHRINCS and P-521 keys immediately. If she loses a device, she can use both offline keys once the payment has aged 1,440 blocks.

**The clock starts when the payment confirms.** If Alice loses a device after 2,000 blocks, the recovery keys already work. The network cannot tell whether a device is lost. Recovery never transfers funds automatically and never disables the payment keys.

## Choose a payment policy

| Policy | Required signatures, in wire order | Suite bytes |
|---|---|---|
| A | ECDSA on P-521 | `05` |
| B | SHRINCS | `04` |
| B+ | SHRINCS **and** P-521 | `04 05` |
| C | Falcon-padded-1024 | `06` |
| C+ | Falcon-padded-1024 **and** P-521 | `06 05` |
| D | SHRINCS **and** Falcon-padded-1024 | `04 06` |
| D+ | SHRINCS **and** Falcon-padded-1024 **and** P-521 | `04 06 05` |

The plus sign means P-521 is optional when creating the address and mandatory on every spend once selected. Policy A remains available for small everyday payments. It provides classical security only. Consensus sets no value limit. No path accepts secp256k1.

## Payment and recovery

Each output has one payment path and at most one recovery path. A path requires **all** its signatures. Once both paths are mature, **either** can spend the entire output to any destination allowed by the network. The first confirmed spend consumes the output.

- **Ordinary payment.** Choose a zero payment delay and omit recovery.
- **Time-locked payment.** Choose a payment delay of 144 blocks. An output confirmed at height 100,000 first becomes spendable at 100,144. No separate release transaction is needed.
- **Payment with recovery.** Add an independent recovery path with a longer delay. For example, payment can open at 100,144 and recovery at 101,440. Both delays count from 100,000.

Recovery must retain every signature suite required for payment and include at least one post-quantum suite. For example, B+ can recover through B+ or D+ with fresh keys. D+ can recover only through a fresh D+. A can recover through B+, C+ or D+. This rule prevents a delayed path from dropping a required factor. It also means recovery covers lost keys, while a failure affecting an entire required signature suite can still lock the coins.

## Consensus rules

### Activation and compatibility

Let `H_+` be the first block enforcing Plus. Require active P2MR and [BIP 68](https://bips.dev/68/) with `H_+ > H_P`. Determine activation from the candidate parent. Deployment parameters and the leaf allocation remain provisional.

Assign reserved leaf version `d4` with one-byte control `d5`. Before activation, apply the [reserved leaf rules](DIP-P2MR.md#future-leaf-versions). **Do not fund a Plus address before activation.** Anyone who knows the body can then spend without a signature. From activation, enforce these rules on every `d4` spend, including spends of older outputs. An earlier P2MR node checks the same root and treats the arguments as opaque. Its relay policy may reject the spend.

Keep the native witness v2 program, Bech32m address, one leaf, empty scriptSig and all [P2MR witness and block rules](DIP-P2MR.md#witness-container). Both paths fit in one body. There are no sibling hashes, key path, general script interpreter or new opcodes. No block header, AuxPoW, coinbase commitment or UTXO format changes are required.

Existing `d2` outputs retain their original rules. A user must spend to a new address to opt in. [PSTB](DIP-PSTB.md) can activate separately. Its `d6` commitment, sweep and refund remain unchanged. A sweep or refund still pays the specified `d2` policy B root. The owner can then spend that output to Plus.

### Leaf encoding

Use the [P2MR definitions of T, V, K and clause](DIP-P2MR.md#single-leaf-commitment). Hex constants represent bytes. Integers are unsigned and little-endian. Counts occupy exactly one byte.

```text
body          = 00 || unit:u8 || path_count:u8 || payment || [recovery]
path          = delay:u16 || clause_count:u8 || clauses
clause(s, pk) = s || 01 || 01 || K(s, pk)
R             = T("TapLeaf", d4 || V(body))
scriptPubKey  = 52 20 || R
```

1. Require format byte `00`. Unit `00` counts blocks and `01` counts intervals of 512 seconds. Both paths use the same unit. Require unit `00` if all delays are zero.
2. Require path count 1 or 2. Payment comes first. Include recovery exactly when the count is 2. Require its delay to be strictly greater than the payment delay.
3. Parse **both** paths when present, even if only one is used. Each list contains 1 to 3 clauses in exactly one order from the policy table. Reject repeated 32-byte key commitments anywhere in the body. Enforce the recovery suite requirements above.
4. Reject all other formats, unknown values, truncated fields and trailing bytes. Each clause is 35 bytes. The body ranges from 41 to 219 bytes. Check the root against the spent program.

### Witness and signatures

Use the [P2MR framing and annex rules](DIP-P2MR.md#spend-verification). The witness in serialization order is

```text
[empty_hash_type, selector, signer_items…, body, d5, optional_annex]
```

1. Require an empty hash-type item. The selector is exactly one byte, `00` for payment or `01` for recovery. Reject an absent path. Apply the selected delay below.
2. Require exactly one signer item per selected clause in order. Use the base encoding `00 || public_key || signature`, key checks, signature encodings and SHRINCS context. Reject extra items, missing items and commitment mismatches. The 8,192-byte limit applies to each item separately.
3. Use the [P2MR spend and signer digests](DIP-P2MR.md#spend-and-signer-digests) with `leaf_hash = R`. Number clauses across the entire body starting at zero. For payment use local index `i`. For recovery use `payment.clause_count + i`. The index in the signer digest is distinct from the zero key index in each signer item. The signed root covers both paths and delays. The global index binds each signature to its path.
4. Apply the [shared P2MR budget](DIP-P2MR.md#shared-verification-budget) before signature verification. Charge all selected clauses exactly once, including on cache hits. Charge no signature units for the unused path. Combine Plus, base P2MR and active PSTB costs in the same transaction and block totals. Use the same parser in the block-wide precheck and full validation. Verify every selected signature against its own signer digest.

### Relative timelocks

For a selected delay of zero, impose no additional version or sequence restriction. Ordinary transaction finality, sequence locks and coinbase maturity still apply.

For a positive delay `d`, require transaction version 2 and the exact 32-bit input sequence below. This template enforces the delay directly without requiring a new deployment of [CHECKSEQUENCEVERIFY](https://bips.dev/112/).

```text
unit 00    nSequence = d
unit 01    nSequence = 0x00400000 | d
```

Reject any other sequence, including disabled locks, a different unit or additional bits. Apply BIP 68 to the transaction. For each locked input, let `h` be its confirmation height on the candidate branch and `H` the candidate height. Let `MTP(k)` denote median time past at height k.

- Block mode requires `H >= h + d`.
- Time mode requires `MTP(H - 1) >= MTP(max(h - 1, 0)) + 512 * d`.

Use checked 64-bit arithmetic. An output created in the candidate block has zero age. Mempools and block templates evaluate the next block. Recheck activation, confirmation heights and median times after a reorganization. Discard stale eligibility decisions, including when activation rolls back.

## Wallet guidance

- Show both policies and delays before issuing the address. The address alone hides them. Spending reveals the full body, including unused key commitments. A payer who needs to verify a delay must obtain the body and check the root.
- Generate independent recovery keys and keep their backup separately. Test restoration of the full body, key derivation details and signing keys for both paths before funding. Distinct commitments alone cannot establish separate custody. Follow [P2MR signer safety](DIP-P2MR.md#wallet-safety).
- Show recovery as a second spending authority. Anyone controlling those keys can move the funds once the delay expires. To revoke that authority, spend to a new output before recovery matures. A delayed recovery path cannot stop an immediate payment by someone who controls the payment keys.
- Preserve the chosen policies on change unless the owner explicitly approves a change. Each new output starts its own clock. Warn before locking change. Never silently replace a hybrid policy with a single signature.
- Wait for activation on the active chain before issuing or funding Plus addresses. Pause on rollback below activation. A disclosed body may then be spendable under the earlier reserved rules.

## Interoperability checks

For a serialization fixture, use B+ on both paths, payment delay 0 and recovery delay 1,440 blocks. Concatenate the following hex lines. The four key commitments are synthetic test data. This fixture exercises encoding and signer indexing only.

```text
000002
000002
04010137da5d10f981e8534e79960bd34ff16c60eac9d09c19ba7d52f06947b694acdb
050101ebb03fb55eecbaeb387af07e8ba368c7bb323e49e44669eea2932bf6026f3916
a00502
04010107e8bfccc5284822d0d2b99ab423e8d4f1ad25fffe12c33babd0279a43780999
050101e1d031d58e2fa430835eff28686ddbd848a241c821901285967eade587980d46
```

The body is 149 bytes. With a synthetic `D_spend` of 32 bytes `ab`, the first recovery signer uses suite `04` and global index 2.

```text
R      = eac6d45a53e2cc17516e611b49e1a2915d5ee5ab0439cbc526421b48d74651dd
M[2]   = 216ec757e17ed83106f3ded8385c4dab1f8c76b9d3ebe3bd647c38e7e27cb0c7
```

Before deployment, submit identical AuxPoW candidates to independent implementations on the same parent. Compare acceptance and tip hashes. Cover all seven policies, both selectors, missing signatures, mixed paths, weakened recovery policies, duplicate keys, wrong indices and budget boundaries. Test one unit early and exact maturity for both clocks, competing spends, reorganization across activation and maturity, unchanged `d2` and `d6` behavior and compatibility with P2MR-only nodes.
