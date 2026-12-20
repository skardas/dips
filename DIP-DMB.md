# DMB — Migrating P2PKH funds with one SHRINCS signature

| DIP field | Value |
|---|---|
| Number | Unassigned |
| Short name | DMB |
| Layer | Consensus (proposed soft fork) |
| Type | Standards Track |
| Status | Draft for discussion |
| Requires | [Post-AI and post-quantum migration for Dogecoin](DIP-P2MR.md) |
| Deployment | Separate activation after SegWit and P2MR |

## Abstract

Doge Migration Bind (DMB) lets a wallet migrate funds from multiple P2PKH addresses with one SHRINCS signature, provided their public keys have remained private until the spend. Each commitment is valid for at most one confirmed sweep on a given chain. It binds the batch to one existing P2PKH output that the sweep must consume. Nodes use existing block headers and the outputs being spent. They need no additional claim index or record of past public key disclosures. The wallet needs no prior P2MR balance.

The recommended wallet policy dedicates a fresh SHRINCS key to each sweep. It uses at most one stateful signing position for that key and retains stateless recovery under the same commitment. This limits the signing state a wallet must manage while keeping the destination and fee subject to the owner’s approval at spend time.

## Motivation and activation

An ordinary migration discloses the legacy public key before the transaction confirms. DMB lets a wallet commit to a SHRINCS key before that disclosure and choose the fee and destinations later. The wallet still needs an independent source of funding for the commitment.

Let `H_P` denote activation of the prerequisite DIP and `H_D` the first block enforcing DMB. Require **H_D > H_P** and an independent deployment decision. Never infer DMB activation from P2MR activation. If the prerequisite is inactive on the candidate parent’s chain, DMB must remain inactive. No height is assigned.

- **Preparation.** From `H_P` until `H_D`, ordinary P2PKH spends remain valid. Nodes enforce only the reserved witness framing. A wallet may publish its commitment and save the confirmed transaction and block branch. It should wait for enforcement before revealing a hidden key. Allow at least DELAY blocks of public preparation before enforcement.
- **Enforcement.** From `H_D`, determine coverage from the spent outputs even when witness data is absent. An empty or malformed proof fails for every covered spend. P2MR spends under A, B, C and D continue under the first DIP.
- **Reorganizations.** Evaluate both deployments and the anchor against the candidate branch. On a tip change, recheck affected mempool transactions for the next block. Remove invalid spends and their descendants.

## Two transactions

1. **Commit.** The wallet generates a dedicated SHRINCS key pair for the batch. It binds each legacy public key to the same single-leaf P2MR policy B root. The wallet selects a confirmed P2PKH output from the intended sweep, reserves it locally and binds its outpoint and creation height to the Merkle root `M`. A publisher records the resulting digest `B` in a 38-byte script, `OP_RETURN PUSH36 "DMBU" <B>`. The publisher must leave the selected output unspent. The commitment transaction must draw on a separate funding source that does not reveal any of the public keys being migrated. The publisher needs no access to the wallet’s signing keys.
2. **Migrate.** Once the commitment reaches a depth of `DELAY` blocks, the wallet chooses the destinations and fee. It must spend the selected output as `vin[0]`. It can include additional P2PKH outputs covered by the same root. The legacy inputs fund the fee.

```text
vin[0..n)    P2PKH    scriptSig = <ECDSA_ALL> <pk>
vin[0]       witness = [ "DMS2" || PQKey || proof || signature ]
vin[1..n)    witness = []
vout[0..m)   payments
```

The first DIP reserves exactly this shape. Only input zero carries one witness item. Its complete length, including the four-byte prefix, must be at most 8,192 bytes. Reject additional items. A wallet must check the final size before disclosure and plan smaller batches if necessary. PQKey is the 48-byte SHRINCS public key. No companion input, annex or data output is required in the spend.

## Binding and proof encoding

```text
T(tag, x) = SHA256(SHA256(tag) || SHA256(tag) || x)
leaf(pk, R) = T("DogePQ/Bind/Leaf", CompactSize(len(pk)) || pk || R)
branch(a,b) = T("DogePQ/Bind/Branch", min(a,b) || max(a,b))
A = vin[0].prevout.txid_wire || vin[0].prevout.index:u32
B = T("DogePQ/Bind/Batch", M || A || birth:u32)
scriptPubKey = 6a 24 44 4d 42 55 || B
proof = h:u32 || position:u32 || vout:u32 || CompactSize(len(Tx_C)) || Tx_C
        || block_branch || binding_branches
```

Use ASCII tags, little-endian integers, canonical CompactSize and raw hash bytes. R is the [single-leaf policy B root](DIP-P2MR.md#single-leaf-commitment) computed from PQKey. This authorizing key does not constrain the payment destinations. Compare binding siblings lexicographically and promote an unpaired node unchanged. A single leaf is its own root M. Tx_C is the exact stripped commitment transaction. Each branch starts with a one-byte depth (0–32) followed by that many 32-byte siblings, bottom up.

### Single-use commitment

`A` is the 36-byte outpoint in transaction wire order. Its index selects the legacy coin. The proof field `vout` independently selects the commitment output in `Tx_C`. Read `birth` from the UTXO entry for `A` before spending it. Require a confirmed coin with `0 ≤ birth < h`, where `h` is the commitment block height. Use the candidate branch’s coin view. Neither A nor birth adds a witness field.

The outer hash takes exactly 72 bytes of message data. The commitment script must match the encoding above byte for byte. A bare tree root or an earlier `DMB1` record cannot satisfy this rule. The first DIP’s `DMS2` witness reservation is unchanged.

Every valid opening of the same digest must identify the same coin under the binding assumption. Once a sweep consumes that coin, the normal UTXO check rejects a second spend, even in the same block. Copying the commitment into a different transaction does not restore the coin. Including its creation height distinguishes a later recreation of the same outpoint. No spent-commitment registry is needed.

The guarantee covers one digest on one active chain. A reorganization may undo the spend and restore the coin. Other commitments may bind the same keys to different coins. Consensus cannot observe offline signatures or guarantee that a signing position was used only once.

**Cross-DIP serialization check.** Use the policy B fixture from the first DIP and set pk to hex 02 followed by 32 bytes of hex 11. The binding branch has depth zero. The funding txid in wire order is the byte sequence 00 through 1f, the output index is 2, and the coin was created at height 150.

```text
M           = 488c9df05a6c8fce5b38d126f815ef547a9d378c497c5512e00558bdb96f5e9a
A           = 000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f02000000
birth       = 96000000
B           = 294c64ee43c5c85750242da273341363bae3ebdf52f2af2ef6e1ad28a0284835
scriptPubKey = 6a24444d4255294c64ee43c5c85750242da273341363bae3ebdf52f2af2ef6e1ad28a0284835
```

This example tests byte encoding only. It does not demonstrate key ownership.

## Proof and signing order

1. **Build the proof.** After the block branch, append one binding branch per distinct serialized public key in order of first appearance in the inputs. Repeated keys share a branch. Omit record counts and input indices.
2. **Sign with SHRINCS.** The proposed message uses the tag `DogePQ/DMB2/Authorize`. It covers the chain’s genesis hash, transaction version, locktime, ordered inputs (outpoint, amount, previous scriptPubKey and sequence), ordered payment outputs, and `"DMS2" || PQKey || proof`. Lists use CompactSize counts. Variable-length fields carry length prefixes. The message excludes the scriptSigs and the SHRINCS signature itself.
3. **Sign the legacy inputs.** Insert the SHRINCS signature into the first input’s witness, then sign each legacy input with ECDSA using `SIGHASH_ALL`. Changing the fee or a destination requires repeating both signing steps.

## Worked example

Suppose the candidate chain has P2MR active at height 100, DMB active at 200 and DELAY = 10. These are illustrative regtest values. The wallet selects Alice’s output from height 150 as the required first input. A publisher includes the commitment at height 195. An ordinary spend is still valid at 199. At 200 an ordinary P2PKH spend fails and the commitment is too young. At 205 it first satisfies the delay. For inputs with public keys [Alice, Bob, Alice], the witness contains two binding branches, Alice’s followed by Bob’s, and one SHRINCS signature. Each input still needs its own legacy signature. Putting Alice’s other output first fails the binding check even though the public key is identical.

## Additional node checks

From `H_D` onward, any non-coinbase transaction spending at least one output that matches the exact P2PKH template must follow the format above. Every input must spend an exact P2PKH output as defined by the first DIP. Require exactly two pushes in each scriptSig, the legacy signature with hash type ALL and the serialized public key. This rules out mixed-input transactions involving P2PKH and ordinary P2PKH spends by older wallets. Activation requires a community decision. All existing validation rules remain in force.

1. Check encoding and budgets. Parse Tx_C completely, require more than 64 bytes and verify that the indexed output is exactly the commitment script above. Require position < 2^depth. Fold SHA256d(Tx_C) with the block siblings using SHA256d and the position bits, least significant first. Match the Merkle root of the ancestor at h on the candidate parent’s chain. Require H ≥ h and H − h ≥ DELAY for candidate height H.
2. Compute the policy B root from `PQKey`. For each distinct `pk`, verify that the binding branch leads to the same inner root `M`.
3. Look up the unspent first input, enforce `birth < h` and recompute `B` as specified above. Reject any mismatch with the digest in the indexed output of `Tx_C`. Do not update the coin view during this check.
4. Verify the SHRINCS signature. Reject missing or trailing data. Charge the verification cost against both transaction and block budgets. Apply ordinary input consumption and undo rules as for any valid transaction.

## Soft-fork condition

For a fixed parent and network parameters, evaluate the first DIP in full before imposing any DMB restriction. For each non-coinbase transaction, let C mean that at least one spent output matches P2PKH. Then the later rule is

```text
valid_after = valid_before AND
              (NOT C OR (all_inputs_P2PKH AND reserved_item_present
                         AND legacy_form_valid AND anchor_and_bindings_valid
                         AND first_coin_binding_valid
                         AND signature_valid AND within_DMB_limits))
```

Keep all pre-existing block checks and cost limits. Any new cost charge can only restrict acceptance. A proof-free ordinary P2PKH payment is a concrete example accepted before enforcement and rejected afterwards. This subset argument applies to nodes implementing the first DIP’s reservation. The unmodified SegWit prototype lacks it.

## Backward compatibility and relay

A node enforcing only the prerequisite DIP accepts every DMB witness as a bounded, opaque item. DMB narrows that set by requiring a valid proof. Nodes predating both DIPs see stripped blocks and check legacy signatures. A deployment of standard [BIP 141](https://bips.dev/141/) without the reservation would reject this carrier.

At enforcement, DMB-aware peers may relay valid proofs subject to fee and resource limits. First-DIP-only peers may decline relay even when they accept the block. Miners need a path to upgraded peers. ECDSA does not sign witness data. SHRINCS binds the proof to the payment. Validation caches must account for the witness and branch context.

## One stateful authorization per batch

### Security objective

A holder may want to publish a commitment before selecting a new custodian or completing a recovery test. Under [proposal #14](https://github.com/dogecoin/dips/pull/14/files), an eligible claim fixes the destination. Under DMB the holder commits to a **migration key** and later approves an exact payment. An offline signer can verify the recovered destination and the actual fee before authorizing the sweep, provided it has authenticated previous outputs. The publisher needs only the commitment root.

Three distinct mechanisms contribute to this design.

| Mechanism | Benefit | Limit |
|---|---|---|
| Header proof and mature binding | Nodes verify the supplied proof against existing ancestors. They do not maintain a first-claim registry or a disclosure history. | Wallets retain proof data. Another mature binding can coexist. |
| Full-transaction authorization | The signer approves a specific set of inputs, payment scripts, amounts and fee. Nodes need no claim-specific destination matching or fee allowance formula. | Other signature schemes could authorize the same message. The signer must check amounts and outputs. |
| SHRINCS with one stateful position per batch | A signer can permanently close the stateful path after one reservation and still authorize recovery with the same public key. No new commitment or delay is needed solely to change signing mode. | The signer must protect the reservation against rollback. The stateless path remains usable by whoever controls the key. |

### Wallet policy

This profile changes no consensus fields. A SHRINCS public key supports many signatures. The single-use object is the stateful signing position. A node cannot infer from the blockchain whether a signer previously used that position offline.

1. **Prepare a batch.** Assign a fresh, independently controlled migration key to one intended sweep. Bind only that batch’s legacy keys to it. Never use the migration key for destination custody or ordinary payments. Check that the signer can recover the migration key and that the destination wallet independently reproduces the intended address. One key per batch limits the scope of an isolated migration-key compromise. A shared compromised seed or signing device defeats that isolation.
2. **Check recovery capacity before disclosure.** Verify the anchor, actual input amounts, full output list, fee, and the remaining confirmation window. Allow room and fees for a stateless replacement. Plan separate commitments with distinct first coins for independent sweeps. The commitment does not require every leaf to be spent. A partial sweep consumes the commitment and leaves omitted coins needing another mature binding. Keep each legacy key’s full balance together wherever possible.
3. **Reserve before signing.** Use position zero only for a provably fresh key. All devices must share one atomic, durable, rollback-resistant record bound to that key. Transition from AVAILABLE to CLOSED before the signer runs. Only the successful caller may use position zero, once. If freshness or storage integrity is uncertain, disable future stateful signing for that key and use stateless signing with a verified key or stop. Stateless fallback does not repair prior position reuse or key compromise. Restoring an old backup must never recreate AVAILABLE.
4. **Handle retries.** Cache the signed transaction securely. Rebroadcast identical bytes without signing again. After a crash, cancellation, changed fee, changed output or changed proof, keep the reservation closed. For a new authorization, verify the complete payment again and sign statelessly. Recreate the legacy signatures when their signed transaction changes.
5. **Retire the batch.** After the wallet’s confirmation policy is satisfied, mark the batch complete and stop receiving at the legacy addresses. Keep recovery material available through the wallet’s reorganization policy. A reorganization never resets a signing position. If the commitment is re-mined, rebuild the proof and recheck maturity. If the required coin disappears or changes creation height, the old binding cannot authorize a different coin. A new commitment and delay may be unsafe after disclosure.

The two states describe a logical decision per key. Implementations still need authenticated storage, key identity, crash consistency and coordination across devices. Wallets without those facilities should use stateless signing from the outset. See the [SHRINCS state-management guidance](https://github.com/SHRINCS/shrincs-bip/blob/main/docs/state.md).

### Example and safety boundary

A wallet commits to a dedicated migration key before choosing between two custodians. It later verifies custodian B’s address and signs a sweep to B. Changing the destination or increasing the fee invalidates that authorization for the modified payment. If the wallet needs a new fee, it can sign a new digest statelessly under the same mature binding while the required coin remains unspent and first. The commitment and key remain unchanged.

**A replacement cannot revoke the original signature.** Both conflicting transactions may be individually valid. Ordinary UTXO rules prevent both from confirming on the same chain when they share an input. Relay and mining of a replacement depend on policy. The wallet must assume any previously released transaction can still confirm. A retry cannot restart the disclosure window.

This policy does not enforce a single lifetime spend per key, prove key erasure, prevent censorship or protect later deposits. Enforcing a global used-position registry would add consensus state and still miss signatures that never reached the chain. DMB does not introduce such a registry.

## Stateful signature savings

The same public key and transaction format support both SHRINCS modes. The first signature byte determines the signature length and verification path. No separate DMB flag is needed.

| Prototype indicator | Signature | DMS2 payload with an 860-byte proof |
|---|---:|---:|
| 254 · stateful, depth 1 | 548 B | 1,460 B |
| 253 · stateful, depth 2 | 564 B | 1,476 B |
| 255 · stateless | 5,777 B | 6,689 B |

The example covers one address. Its proof contains a 12-byte anchor, a 142-byte length-prefixed transaction, a 385-byte block branch and a 321-byte binding branch. The table counts only the witness item contents. The depth-1 signature saves 5,229 bytes compared with the stateless signature. A single stateful signature covers all inputs in the migration transaction and consumes one signing position. Signature order alone does not determine depth.

For one input, the marker, flag, item count and item length add six bytes. The three examples add 1,466, 1,482 and 6,695 weight units respectively (367, 371 and 1,674 additional vB at ordinary weight pricing). Each further empty witness adds one byte. These are serialization measurements with synthetic payloads. PQ verification budgets and fees remain open.

For a complete witness item capped at 8,192 bytes, stateless recovery leaves **2,363 bytes for the proof** after subtracting the four-byte prefix, 48-byte key and 5,777-byte signature. With a 539-byte fixed proof and 321 bytes per distinct key, plan for at most five distinct keys if the same batch must fit both modes. A depth-1 signature alone would fit 21. Multiple UTXOs for one key share a branch.

## Comparison with proposal #14 and limitations

**Assessment.** DMB simplifies persistent node state and lets the owner approve the final payment. Proposal #14 provides stronger continuity for an eligible claim during a long confirmation delay and for later deposits. DMB shifts work to the wallet and requires post-quantum signature verification for each sweep. Neither design is simpler or safer in every respect.

The qualitative comparison uses [proposal #14 at 36c7f5f](https://github.com/dogecoin/dips/blob/36c7f5f2f99c7198ab2f7d65f600d574be646ca7/dip-xanimo-pqrescue.mediawiki) ([PR discussion](https://github.com/dogecoin/dips/pull/14)). Both are drafts. The benefits of a fixed destination depend on the owner having an eligible claim.

| Question | Proposal #14 | DMB |
|---|---|---|
| Which outputs are covered? | P2PKH and P2SH, subject to disclosure rules and exemptions. | Exact P2PKH only. After activation, a transaction spending any P2PKH output must use P2PKH inputs exclusively. |
| What goes on chain first? | One 80-byte claim payload per key or redeem script, in an 83-byte script. | A 36-byte payload in a 38-byte script can commit to a batch of keys. The commitment must leave the required coin unspent. |
| Who funds publication? | A separate source or publisher may be necessary to avoid disclosure or satisfy existing claim rules. | A separate source or publisher must avoid disclosing the batch keys. No pre-funded P2MR balance is needed. |
| Can the same commitment authorize later sweeps? | An eligible claim continues to govern matching outputs. | One confirmed sweep consumes the required first coin. Independent sweeps need distinct commitments. |
| What must nodes remember? | Claim order and on-chain disclosures, with reorganization handling. | Existing headers and spent outputs suffice. Wallets retain the commitment transaction and Merkle branches. |
| How is authorization selected? | The first eligible claim determines the destination. | The spender proves a mature binding and supplies a SHRINCS signature. Multiple bindings can coexist. |
| When are payments and fees set? | The claim fixes the destination. Consensus limits the fee allowance. | The wallet chooses both at spend time. Changing either requires fresh signatures. |
| Can a holder change custodians after committing? | A qualifying claim continues to direct funds to its committed script. | Select a verified destination at signing time. An already signed payment cannot be revoked. |
| What state must a signer protect? | No additional rescue signature or stateful signing position is required. | One irreversible reservation per fresh batch key under the recommended profile, or stateless signing throughout. |
| How does recovery work? | Rebuild the spend to the claimed destination within the allowance. | Stateless retries require the verified migration key, a valid proof and the same unspent first coin. Recheck size and fees. |
| What does signature verification cost? | The sweep adds no PQ check. Separately funded claims add funding signatures per publication. | Each sweep adds one SHRINCS check. A shared commitment can reduce funding checks across keys. See [the 16-address example](#signature-verification-overhead). |
| What if confirmation is delayed? | A qualifying earlier claim keeps its priority on the same chain. | Once the key is public, a competing binding can mature after DELAY. Confirmation before that point is not guaranteed. |
| Are later deposits protected? | The qualifying claim continues to direct payments for that key or script. | No lasting protection after disclosure. Sweep the balance and retire the address. |
| What if a key was already public? | Disclosure rules can exclude the output from rescue. | No secrecy advantage remains. The mandatory spending rule still applies. |
| What if a key leaked privately? | Someone with that knowledge might obtain the first eligible claim. | No exclusive first claim, but a rival may already have a mature binding. |
| Deployment dependency | References #12 and needs claim and disclosure tracking. | Requires the first DIP’s P2PKH witness reservation and a second activation decision. |
| Validation evidence | The authors describe regtest coverage including claims, disclosure, races and reorganizations. We did not rerun their suite. | Local serialization and signature fixtures only. Mixed-node activation remains untested. |

**Disclosure timing in #14.** The claim-index section compares the claim height with the first indexed disclosure, including some non-spend pushes. The abstract and rationale distinguish prior publication from first spend and apply an N-block lead to the latter. For example, if a key appears in an unrelated push one block after the claim and N is greater than one, the two readings can disagree. The rationale and reported leak test preserve the earlier claim in this case. The table leaves this edge case unresolved. DMB avoids classifying disclosures, so its mandatory rule also burdens already exposed keys without restoring their secrecy.

### Signature verification overhead

**Sweep alone.** Both proposals verify the legacy signature on every P2PKH input. DMB also verifies one SHRINCS signature per sweep, regardless of the number of keys. In a local benchmark, verifying 16 ECDSA signatures took 466 µs. Adding one stateful SHRINCS signature raised the median to 512 µs.

**Complete migration of 16 addresses.** Count the signatures that fund publication as well. With one independently funded publication per key, [proposal #14 at ec8cfeb](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki) requires 16 funding signatures. DMB can publish one root for all 16 keys with a single funding signature.

Assume one confirmed UTXO per distinct, previously hidden compressed key, a 148-byte P2PKH input per coin, and one common eligible 34-byte destination script per sweep. Each publication uses one separate 148-byte sponsor input and a 34-byte change output. Sizes include the proposed witness discount. The last row models a miner accepting all 16 claim outputs in one transaction.

| Migration | Publications + sweeps | Publication vB | Sweep vB | Total vB | ECDSA + SHRINCS checks | Median signature time |
|---|---:|---:|---:|---:|---:|---:|
| #14, separate claims | 16 + 1 | 4,544 | 2,421 | 6,965 | 32 + 0 | 951 µs |
| DMB, stateful, 16 | 1 + 1 | 239 | 3,252 | 3,491 | 17 + 1 | 549 µs |
| DMB, stateful, 8 + 8 | 2 + 2 | 478 | 3,488 | 3,966 | 18 + 2 | 623 µs |
| DMB, stateless, 8 + 8 | 2 + 2 | 478 | 6,102 | 6,580 | 18 + 2 | 1,172 µs |
| #14, bundled claims | 1 + 1 | 1,664 | 2,421 | 4,085 | 17 + 0 | 496 µs |

**Funding matters.** The single stateful batch saved 15 funding checks and reduced median signature time by about 42% relative to separate claims. Bundled claims were faster to verify than DMB. [Dogecoin relay policy](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.cpp#L116) rejected the bundled publication with `multi-op-return`. This restriction is policy only. Adding claims to transactions already being funded can also reduce the incremental cost of #14.

**Recovery matters.** With a 239-byte commitment transaction and a 12-level block Merkle branch, the fixed proof occupies 637 bytes. Sixteen depth-four key paths add 2,064 bytes. The stateful witness item fits at 3,301 bytes, but a stateless retry would need 8,530 bytes, exceeding the 8,192-byte limit. For this proof, plan two independent commitments of eight keys each with different first coins before disclosure. Each stateless item then fits at 7,242 bytes. Spending the first coin consumes its commitment, so a wallet cannot split one commitment across two sweeps.

**Measurement scope.** Sizes use synthetic transactions serialized by Dogecoin Core `13ab626ec`. Timings use valid signatures over fixture digests with the SHRINCS verifier from `a932417e9`, 30 warm-up rounds and 300 measured rounds per case without a signature cache. Each row counts one confirmed migration path. Timings exclude transaction hashing, proof verification, claim indexing and other node work. They do not predict full validation time or fees.

### What the UTXO binding changes

Ordinary double-spend checks already prevent two transactions from consuming the same coin. The SHRINCS digest already prevents changing the signed input list without a fresh authorization. The extra rule forces **all valid openings of one commitment to share an input**, even when the signer creates a new authorization. Without this rule, two separately signed sweeps of disjoint coins under the same legacy key could rely on the same mature tree.

| Scenario | Effect of binding the first coin |
|---|---|
| A sweep confirms | The commitment cannot authorize any further sweep on that history, including a newly signed spend of other coins. No spent-commitment database is needed. |
| A commitment is copied or published again | The copy requires the same coin. Republishing the digest cannot restore eligibility after consumption. |
| A fee adjustment is needed | Keep the same first coin and sign again. Only one conflict can confirm. The earlier signature remains valid for the earlier transaction. |
| Only part of the batch is swept | The first coin is consumed even if the wallet omits other coins. The root proves membership, not completeness. Remaining coins need another eligible commitment. |
| A wallet spends the first coin early or shares it between batches | Every commitment relying on that coin becomes unusable on the active chain. Wallets should reserve the coin against unrelated spends. |
| The funding transaction is re-mined at another height | The old digest no longer matches. A fresh commitment and delay may be needed. A reorganization that merely undoes the sweep may instead restore the original coin. |
| A different binding exists | An independent commitment using another coin can remain eligible. The rule gives no exclusivity to a key, signing position or destination. |
| The owner is censored after disclosure | The original coin remains unspent. A rival binding may mature. The UTXO rule gives the owner no priority. |

**Example.** Alice has two outputs worth 60 and 40 DOGE under the same public key. She binds the batch to the 60 DOGE output. A sweep spending only that output can pass every consensus check. The remaining 40 DOGE still exist, but Alice cannot reuse the commitment and the key is now public. Under #14, an eligible claim continues to govern both outputs. For DMB, inventory all outputs and check the size of a stateless retry before the first disclosure.

**Engineering judgment.** Retain the binding when the desired policy is one confirmed sweep per commitment. Its marginal cost is one tagged hash over 72 bytes and a check of existing coin metadata. Its principal cost is the loss of flexibility in coin selection and recovery. The index savings come from header-based proofs, independently of this added rule. No matched end-to-end benchmark establishes lower total validation cost.

## Implementation and acceptance tests

Neither Dogecoin checkout `13ab626ec` nor the SegWit prototype `a932417e9` enforces DMB. A local fixture exercised real ECDSA and both SHRINCS modes against a synthetic anchor with an illustrative digest. It does not establish block acceptance. Freeze DELAY, verification budgets, digest encoding and signature vectors before deployment.

Consensus tests must reject a substituted first outpoint even under the same public key, an incorrect creation height, a coin created at or after h, a bare inner root and a second spend through a copied commitment. Check two conflicts in one block, conflicts across blocks, restoration after disconnect and two independent commitments using different coins. Test both signing modes against the same outer digest.

Wallet tests must cover concurrent reservation attempts, failure between reservation and signing, stale backups, stateless recovery under the original commitment, different migration and custody keys, a modified destination, a changed fee and both sides of the 2,363-byte recovery bound. Check that the original authorization remains valid for its original digest after a replacement.

Test the block immediately before and at each activation. Cover an absent proof, a malformed reserved item, a valid proof at DELAY − 1 and DELAY, wrong anchors, missing keys, extra siblings, altered outputs, repeated keys, mixed inputs and the 8,192-byte boundary. Test a reorganization removing the anchor and one crossing each deployment. Compare chain tips and UTXO sets across legacy, P2MR-only and DMB nodes.

## Related work

[DropKick](https://conduition.io/bitcoin/dropkick/) describes header-anchored commitments, batching and delayed disclosure. DMB applies those ideas to Dogecoin’s reserved witness field and policy B commitment.
