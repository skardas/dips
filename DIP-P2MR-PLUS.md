# P2MR Plus — Pay to Merkle Root for Dogecoin

**Draft for discussion · Proposed consensus soft fork · No activation date**

## Motivation

A wallet used to buy lunch and a wallet holding years of savings have different needs. For a small payment, the owner may want a short signature and one device. For savings, the owner may be willing to use two devices and larger signatures to protect the coins over a longer period. In either case, losing a device can mean losing access to the money.

P2MR Plus lets the receiver make three decisions when creating a Dogecoin address.

- **Which keys must sign?** Choose one or more signature schemes. Every scheme chosen must sign.
- **When can the coins be spent?** Choose immediate access or a waiting period that starts when the payment confirms.
- **What happens if a key is lost?** Optionally give a separate set of keys permission to spend after a longer wait.

The sender only needs the address. The receiver commits to the rules before sharing it. Changing those rules later requires spending the coins to a new output.

### Why let the receiver choose the signatures?

**Everyday payments.** A single ECDSA signature on P-521 is 132 bytes. It takes less space than any of the post-quantum options here. Owners with a device that already supports ECDSA on P-521 can use it for signing. P-521 provides classical security only. Keeping a small spending balance is a wallet recommendation. The protocol imposes no amount limit.

**Long-term savings.** A future large-scale quantum computer could put classical signatures at risk. A receiver can choose a hash-based signature (SHRINCS), a lattice-based signature (Falcon), or require both. Using both reduces reliance on any one post-quantum design. It also means carrying two signatures and keeping both keys available.

**Hybrid protection.** Some owners want to keep a classical signing device while adopting post-quantum signatures. They can add P-521, secp256k1 or both to any post-quantum choice. If one signing scheme fails, the other signature is still required. The trade-off is more verification work and another key to back up.

**Why allow secp256k1?** Dogecoin already uses this curve, and many owners have devices that support it. Those devices may still need an update to sign the digest defined here. Adding it costs 98 bytes per spend and keeps a familiar signature in place while newer schemes gain experience. It adds no quantum protection, because a large-scale quantum computer could break both secp256k1 and P-521. It also offers a lower classical security level than P-521, so it is always an additional signature and never the only one.

**An open set instead of a fixed list.** The receiver combines the supported schemes directly, so a new combination of them needs no consensus change. If confidence in a scheme drops, wallets can stop including it in new addresses. Existing outputs keep their original set until they are spent.

Post-quantum protection is **optional when creating the address**. Once chosen, every permitted way to spend requires the selected post-quantum signatures. A spender cannot fall back to classical signatures alone.

### Why have both a timelock and recovery?

A **payment timelock** lets the receiver set aside coins for a future expense. Even someone holding all the payment keys must wait. The sender can make the payment today without coming back later to release it.

A **recovery path** gives the owner another way to spend if a payment key is lost. A separate delay keeps the backup keys from spending immediately. While only the payment path is open, the owner can still move the coins if the backup is compromised.

**The recovery clock starts when the payment confirms.** The network has no way to know when a device goes missing. Once the delay expires, the recovery keys can spend even if the payment keys still work. No funds move automatically.

## Example — Alice's spending wallet and savings

Alice keeps a small balance for daily purchases in an address that requires only P-521 and has no delay. To pay for lunch, she signs once.

For savings, Alice requires SHRINCS and P-521. Her phone holds a SHRINCS key and a separate device holds a P-521 key. She stores a different SHRINCS and P-521 pair offline for recovery. She wants the savings locked for 144 blocks and the backup keys available after 1,440 blocks.

Her deposit confirms at height 100,000.

| Block height | Who can spend the deposit? |
|---|---|
| 100,000 through 100,143 | Nobody. The payment timelock is still active. |
| 100,144 through 101,439 | Alice can spend with both everyday devices. The offline keys still have to wait. |
| 101,440 onward | Either complete pair can spend. One key from each pair is insufficient. |

If Alice loses her phone at height 100,500, she can use both offline keys at 101,440 to move the savings to a fresh address. If she loses it at 102,000, she can recover immediately. Each new deposit has its own clock.

## Scope

This proposal introduces a limited form of Segregated Witness (SegWit) to carry signatures, a native witness version 2 output and a choice of required signatures from four suites. Existing pay-to-public-key-hash (P2PKH) addresses keep working. Owners choose whether to move their coins.

## Signature sets

The receiver chooses a set of signature suites for each path. Every suite in the set must sign.

![P2MR Plus signature sets. One leaf holds a payment path and an optional recovery path, each with its own set. The table lists the 14 valid combinations of SHRINCS, Falcon-1024, P-521 and secp256k1 with their key and signature sizes. secp256k1 alone is not valid.](p2mr-plus-signature-sets.png)

| Order | Suite | Suite byte | Type |
|---|---|---|---|
| 1 | SHRINCS | `04` | Post-quantum, hash-based |
| 2 | Falcon-padded-1024 | `06` | Post-quantum, lattice-based |
| 3 | ECDSA on P-521 | `05` | Classical |
| 4 | ECDSA on secp256k1 | `07` | Classical, additional signature only |

A set is valid when it meets all of these rules.

- It contains one to four suites from the table, each at most once.
- Its suites appear in the table order. SHRINCS with P-521 and secp256k1 is encoded as `04 05 07`.
- It contains at least one suite other than secp256k1.

These rules give 14 valid sets. A set provides post-quantum protection only if it includes SHRINCS or Falcon. P-521 alone and P-521 with secp256k1 are classical.

Each output has exactly one payment path and at most one recovery path. Recovery must include every payment suite and at least one of SHRINCS or Falcon. Each path uses separate keys. For example, a payment set of SHRINCS and P-521 permits recovery with the same two suites, optionally adding Falcon, secp256k1 or both. A P-521 payment requires P-521 and at least one post-quantum suite for recovery. If a required signing algorithm becomes unusable, both paths may be affected.

Once a path opens, its key holders can spend the entire output to any permitted destination. Neither path has priority. The first confirmed spend consumes the output.

## Specification

### Activation

Let `H` be the first block enforcing this proposal. Determine activation from the candidate block's parent. Before `H`, existing consensus rules apply. From `H`, enforce the witness format, block commitment, signature sets, timelocks and verification limits together. Apply the spend rules to all matching inputs regardless of when the output was created. Activation heights, signaling and network identifiers remain subject to review.

Require [BIP 68](https://bips.dev/68/) sequence locks for eligible transactions by `H`. On public networks require BIP 68 to be active before deployment. An opt-in regtest profile may start enforcement at `H`. Keep any earlier enforcement. This proposal leaves the activation schedules of BIP 112 and BIP 113 unchanged.

From `H`, enforce [BIP 147](https://bips.dev/147/) NULLDUMMY for both CHECKMULTISIG operations, including in legacy transactions. The extra stack item must be empty.

**Do not fund a P2MR Plus address before activation.** Earlier rules do not enforce its signatures or delays. Wallets must check the active chain before issuing or funding addresses and pause if a reorganization reverses activation.

### Witness and block format

Use [BIP 144](https://bips.dev/144/) transaction serialization and peer services. Peers without witness support receive stripped transactions and blocks. Use [BIP 141](https://bips.dev/141/) for transaction identifiers, witness Merkle roots and coinbase commitments, with the following Dogecoin rules.

- Keep the 1,000,000-byte stripped block limit and existing legacy signature operation limits. Require `3 × stripped_size + total_size <= 4,000,000` in weight units.
- When a block contains witness data, require a valid witness commitment in the **Dogecoin coinbase**. This includes merge-mined blocks. A parent-chain coinbase cannot supply the commitment. Keep the block header and AuxPoW proof format unchanged.
- Reject witness version 0 spends. Versions 1 and 3 through 16 retain reserved witness semantics and are nonstandard for relay. Version 2 requires the native 32-byte program below. Reject P2SH-wrapped version 2 spends.
- Require empty witnesses for ordinary non-witness inputs. Apply the BIP 141 reserved-value rule to the coinbase input.

### Address and output

The wallet builds one leaf containing the complete spending rules. Its hash is the 32-byte Merkle root `R`. Encode witness version 2 and `R` using [Bech32m](https://bips.dev/350/). Proposed prefixes are `doge` on mainnet, `tdge` on testnet and `dcrt` on regtest.

```text
scriptPubKey = OP_2 PUSH32 <R>     # 52 20 followed by 32 bytes
scriptSig    = empty
```

Every choice produces a 34-byte output script. The address hides the signature sets and delays. Spending reveals both paths, including the unused key commitments. A payer who needs to verify a lock must obtain the leaf body and check it against the address.

### Leaf encoding

Hex constants denote bytes. Integers are little-endian unless specified otherwise. `||` concatenates bytes. Brackets indicate optional fields. `V(x)` is the canonical CompactSize byte length of x followed by x. `H256` is a single SHA-256. Tags use ASCII and hashes use raw bytes.

```text
T(tag, x)     = H256(H256(tag) || H256(tag) || x)
K(s, pk)      = T("DogePQ/SegWitKey/v1", s || V(pk))
clause(s, pk) = s || 01 || 01 || K(s, pk)
path          = delay:u16 || clause_count:u8 || clauses
body          = 00 || unit:u8 || path_count:u8 || payment || [recovery]
R             = T("TapLeaf", d4 || V(body))
```

1. Require format byte `00`. Unit `00` counts blocks and `01` counts intervals of 512 seconds. Both paths use the same unit. Use `00` if all delays are zero.
2. Require one or two paths. Payment comes first. Include recovery exactly when the count is two. Require its delay to exceed the payment delay.
3. Parse all paths. Each contains one to four 35-byte clauses. Each clause holds a one-byte suite, the two fixed bytes `01 01` and one 32-byte key commitment. Require a valid [signature set](#signature-sets) in the specified order and reject unknown suites. Enforce the recovery requirements and reject duplicate key commitments anywhere in the body.
4. Reject unknown fields, truncation and trailing bytes. A valid body is 41 to 289 bytes long. There is no separate key path, Merkle sibling or general script interpreter.

### Spending an output

A witness is an ordered stack of byte strings. Limit each item to 8,192 bytes. If the stack has at least three items and its last item starts with `50`, remove that item as the annex and retain it for signing. An annex is nonstandard for relay.

Require at least two remaining items. The final two are the body and a one-byte odd control. Clear the control's low bit to obtain the leaf version. Require `T("TapLeaf", version || V(body))` to equal the spent program.

Version `d4` uses control `d5` and the rules below. Reserve even versions above `d4` through `fe`, plus `c0` and `c2`, for future soft forks. After checking the framing and root, skip interpretation of reserved bodies and arguments, charge zero signature units and treat the spend as nonstandard for relay. A future signature suite requires one of these versions. Reject all other versions. Wallets must never issue a reserved leaf. Anyone who knows its body can spend it without a signature.

For version `d4`, require exactly the following witness in serialization order.

```text
[empty_hash_type, selector, signer_items…, body, d5, optional_annex]
signer_item = 00 || public_key || signature
```

1. Parse the complete leaf. Require an empty hash-type item. The selector is one byte, `00` for payment or `01` for recovery. Reject a missing path or unknown selector. Check the selected delay.
2. Require one signer item per selected clause in order. The first byte is key index zero. Split the remaining bytes using the suite lengths below. Require `K(s, public_key)` to match the clause. Reject extra items and trailing data.
3. Apply the verification budget before checking signatures. Verify every selected signature against its own signer digest. A failure invalidates the spend.

### Relative timelocks

A zero delay adds no version or sequence constraint. Ordinary finality, sequence locks and coinbase maturity always apply.

For a positive delay `d`, require transaction version 2 and exactly the following input sequence. Reject disabled locks, a different unit and extra bits.

```text
unit 00    nSequence = d
unit 01    nSequence = 0x00400000 | d
```

Apply BIP 68. Let `h` be the output's confirmation height on the candidate branch, `B` the candidate height and `MTP(k)` the median time past at height k.

- Block mode requires `B >= h + d`.
- Time mode requires `MTP(B - 1) >= MTP(max(h - 1, 0)) + 512 * d`.

Use checked 64-bit arithmetic. A same-block output has age zero. Mempools and block templates evaluate the next block. Recalculate activation and maturity on the new branch after a reorganization.

### Spend and signer digests

All signatures on one input authorize the same transaction. Hash lists in transaction order without a count. Use wire order for the network genesis hash and previous transaction hashes. Amounts are in the smallest Dogecoin unit. Indices start at zero.

```text
prevouts  = H256(concat(prev_txid || vout:u32))
amounts   = H256(concat(spent_value:i64))
scripts   = H256(concat(V(spent_scriptPubKey)))
sequences = H256(concat(sequence:u32))
outputs   = H256(concat(value:i64 || V(scriptPubKey)))
msg       = 00 || genesis || 00 || version:i32 || locktime:u32
         || prevouts || amounts || scripts || sequences || outputs
         || spend_type:u8 || input_index:u32 || [H256(V(annex))]
         || R || 00 || ff ff ff ff || R
D_spend   = T("DogePQ/SegWitSpend/v1", msg)
M         = T("DogePQ/SegWitSign/v1", suite:u8 || clause_index:u8 || K || D_spend)
```

Use spend type `02` without an annex and omit the bracketed field. Otherwise use `03` and include the annex hash with the initial `50` in the length and data. The two occurrences of `R` represent the leaf hash and output root. They coincide because there is just one leaf.

Number clauses across the complete body. For local index `i`, use `i` on the payment path and `payment.clause_count + i` on the recovery path. This global index binds the signature to the selected path. The key index inside each signer item remains zero. Use the selected clause's suite and 32-byte commitment `K` to compute its signer digest `M`.

### Signature encodings

**P-521 (`05`).** Verify [ECDSA](https://csrc.nist.gov/pubs/fips/186-5/final) on P-521 over SHA-512 of `M`. Require a canonical 67-byte compressed SEC1 public key with prefix `02` or `03` representing a finite point on the curve. The signature is exactly 132 bytes, two unsigned 66-byte big-endian integers `r || s`. For group order `n`, require `1 <= r < n` and `1 <= s <= floor(n/2)`.

**secp256k1 (`07`).** Verify ECDSA on [secp256k1](https://www.secg.org/sec2-v2.pdf) using the 32 bytes of `M` directly as the message hash. Require a canonical 33-byte compressed SEC1 public key with prefix `02` or `03` representing a finite point on the curve. The signature is exactly 64 bytes, two unsigned 32-byte big-endian integers `r || s`. It is not DER encoded. For group order `n`, require `1 <= r < n` and `1 <= s <= floor(n/2)`.

**Falcon (`06`).** Verify Falcon-padded-1024 on the 32 bytes of `M`. Require a 1,793-byte public key starting with `0a` and a 1,280-byte padded signature starting with `3a`. Require valid key encoding and zero padding as in the [Falcon-padded-1024 reference profile](https://github.com/open-quantum-safe/liboqs/tree/0.12.0/src/sig/falcon).

**SHRINCS (`04`).** Use the [SHRINCS draft](https://github.com/bitcoin/bips/pull/2407) at revision `19e39029f73ff8a1b096ec67798d8d9675955406`. The 48-byte public key consists of three 16-byte fields `pk_seed || sl_root || sf_root`. Use the fixed ASCII context `dogecoin/segwit-p2mr/v1`. The verifier supplies this context locally. The contextualized input is `00 17 || context || sf_root || M` for stateless signatures and `00 17 || context || sl_root || M` for stateful signatures.

The first signature byte `b` determines the mode. Require exactly 5,777 bytes for `ff` (stateless). Otherwise require the following stateful length, including the indicator.

```text
depth  = 255 - b
width  = ceil(min(depth, 32) / 8)
length = 531 + width + 16 * depth
```

The stateful leaf index is an unsigned big-endian integer of `width` bytes following the indicator and 16-byte randomness. Require it to be below `2^min(depth, 32)`.

### Verification budget

Signature size and verification work are separate limits. Charge 2,650 units for P-521, 250 for secp256k1, 350 for Falcon, 750 for stateless SHRINCS and 200 for stateful SHRINCS. For example, a spend with stateless SHRINCS and P-521 costs 3,400 units. Adding secp256k1 raises it to 3,650. The secp256k1 cost is provisional until measured in Dogecoin Core. The unused recovery path costs zero units.

1. Before starting or queuing signature checks, resolve block inputs in transaction order against the parent UTXO set and temporary block changes. Skip the coinbase input. Check maturity and reject missing inputs, forward references and double spends.
2. Use the same witness parser for accounting and validation. Check framing, signature sets, signer lengths and SHRINCS mode. Count each required signature on the selected path once, including cache hits.
3. Use checked 64-bit sums. Reject overflow or totals exceeding **16,000 units per input**, **40,000 per transaction** or **400,000 per block**. Equality passes. Apply the first two limits to mempool entries and all three to block templates and blocks.
4. Discard temporary accounting on every exit. Validate all signatures against the same candidate block and parent used in the precheck.

## Wallet guidance

- Offer a few recommended signature sets instead of every combination. State clearly when a set has no post-quantum protection. Uncommon sets can make a wallet easier to recognize when it spends.
- Display both signature sets, delays and the earliest recovery time before accepting a deposit. For time-based locks, explain that median chain time can differ from wall-clock time.
- Back up the full leaf body, derivation information and signing keys. Test restoration of both paths. Different key commitments alone cannot prove separate custody. Keep recovery keys independent of the devices they replace.
- Prefer stateless SHRINCS. For stateful signing, persist each reservation before signing and prevent reuse across devices and backups. If the position is uncertain, stop stateful signing.
- Preserve the owner's signature sets and delays on change unless the owner explicitly approves a different one. Show when the change will become spendable. Every new output starts its own delay.
- A mature recovery path grants full spending authority. To revoke it, spend to a fresh output. Recovery cannot reverse a confirmed payment or prevent someone with the payment keys from spending once their delay expires.

## Serialization example

This example uses Alice's savings address with synthetic key commitments. Both paths require SHRINCS and P-521. The payment delay is 144 blocks and the recovery delay is 1,440 blocks. Concatenate the hex lines to obtain the 149-byte body.

```text
000002
900002
04010137da5d10f981e8534e79960bd34ff16c60eac9d09c19ba7d52f06947b694acdb
050101ebb03fb55eecbaeb387af07e8ba368c7bb323e49e44669eea2932bf6026f3916
a00502
04010107e8bfccc5284822d0d2b99ab423e8d4f1ad25fffe12c33babd0279a43780999
050101e1d031d58e2fa430835eff28686ddbd848a241c821901285967eade587980d46
```

Use a version 2 transaction with locktime zero, one input, one output and no annex. Use the Dogecoin mainnet genesis hash `1a91e3dace36e2be3bf030a65679fe821aa1d6ef92e7c9902eb318182c355691` in reverse byte order.

- Input 0 spends output 1 of the transaction whose hash in wire order is the 32 consecutive hex bytes `00` through `1f`. Its value is 100,000,000 and its script is `52 20 || R`. Select recovery with sequence 1,440.
- Output 0 pays 99,000,000 to `52 20` followed by 32 bytes `11`.

The recovery clauses have global indices 2 and 3. Expected values are

```text
R       = d77929d1e5f6d89ff00f8728432268d92191812cda3d09b00d9c64c481a85001
D_spend = f288e9d868ab32a5ffd759dbb06676bafb5da36f25d5928f60a88b9493f9b986
M[2]    = 113071e6ef19e8c6713e14dbe6eddffa4520c254284e22c0e0a1112969c3cd44
M[3]    = 5c371816b06c2e05f2f86b5949c18b58cc2821eec34e4a451091a45551ce1f15
```

## Before deployment

Review suite identifiers, verifier encodings, resource costs and the activation method. Publish signed examples for every valid signature set. Test both paths, mixed keys, missing signatures, secp256k1 alone, repeated or misordered suites, invalid recovery sets, annexes, budget boundaries and competing spends.

Compare identical AuxPoW candidates on the same parent across independent implementations. Check acceptance and tip hashes around activation and reorganization. Cover both clocks one unit early and at maturity, invalid witness commitments, legacy NULLDUMMY checks and stripped blocks on older nodes.
