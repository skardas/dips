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

Doge Migration Bind (DMB) lets a wallet migrate funds from multiple P2PKH addresses with one SHRINCS signature, provided their public keys have remained private until the spend. The sweep must reveal exactly the distinct serialized public keys committed by the wallet. Each commitment is valid for at most one confirmed sweep on a given chain. It binds the batch to one existing P2PKH output that the sweep must consume. Nodes use existing block headers and the outputs being spent. They need no additional claim index or record of past public key disclosures. The wallet needs no prior P2MR balance.

The recommended wallet policy dedicates a fresh SHRINCS key to each sweep. It uses at most one stateful signing position for that key and retains stateless recovery under the same commitment. This limits the signing state a wallet must manage while keeping the destination and fee subject to the owner’s approval at spend time.

## Motivation and activation

An ordinary migration discloses the legacy public key before the transaction confirms. DMB lets a wallet commit to a SHRINCS key before that disclosure and choose the fee and destinations later. The wallet still needs an independent source of funding for the commitment.

Let `H_P` denote activation of the prerequisite DIP and `H_D` the first block enforcing DMB. Require **H_D > H_P** and an independent deployment decision. Never infer DMB activation from P2MR activation. If the prerequisite is inactive on the candidate parent’s chain, DMB must remain inactive. No height is assigned.

- **Preparation.** From `H_P` until `H_D`, ordinary P2PKH spends remain valid. Nodes enforce only the reserved witness framing. A wallet may publish its commitment and save the confirmed transaction and block branch. It should wait for enforcement before revealing a hidden key. Allow at least DELAY blocks of public preparation before enforcement.
- **Enforcement.** From `H_D`, determine coverage from the spent outputs even when witness data is absent. An empty or malformed proof fails for every covered spend. P2MR spends under A, B, C and D continue under the first DIP.
- **Reorganizations.** Evaluate both deployments and the anchor against the candidate branch. On a tip change, recheck affected mempool transactions for the next block. Remove invalid spends and their descendants.

## Commitment delay

`DELAY` is a consensus parameter measured in blocks. The proposed values apply to every batch size and both SHRINCS signing modes.

| Network | DELAY (blocks) | Rationale |
|---|---:|---|
| Mainnet | 1,440 | About one day at Dogecoin’s [60-second target spacing](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/chainparams.cpp#L90) |
| Testnet | 144 | About 2 hours 24 minutes at target spacing for public integration tests |
| Regtest | 10 | Short, reproducible maturity and reorganization tests |

For a commitment included at height `h`, the first eligible DMB block is `max(H_D, h + DELAY)`. Use the candidate chain’s heights, never elapsed time. For mempool admission, evaluate the next block at `tip + 1`. Commitments may be published after enforcement and do not expire. A wallet can prepare in advance and broadcast as soon as the next block is eligible. A stateless retry using the same mature anchor requires no additional wait.

**Security rationale.** Waiting before disclosure buries the commitment under more blocks. The same delay also gives the owner time to confirm before a competing binding published after disclosure can mature. For a one-time migration, one day allows time to detect stalled propagation, adjust fees and rebroadcast. A shorter wait reduces that margin. A longer wait also delays users who have not prepared in advance. The mainnet value is a design choice pending measurements of inclusion delays and merge-mined reorganizations.

**Mainnet example.** Assume enforcement is active and a commitment confirms at height 100,000. Its sweep first qualifies at 101,440. If the key stays private until broadcast just before that block and a competing commitment lands in 101,440, the competing sweep first qualifies at 102,880. The owner can confirm in any of the 1,440 intervening block opportunities, starting at 101,440. A fee bump does not restart this window.

Earlier disclosure or a pre-existing competing binding can shorten or eliminate that window. Recheck the anchor and maturity after a reorganization. No finite delay guarantees inclusion, finality or priority during sustained censorship. The [relay preference](#older-commitment-preference) cannot force a miner to include the owner’s sweep.

## Two transactions

1. **Commit.** The wallet generates a dedicated SHRINCS key pair for the batch. It binds each legacy public key to the same single-leaf P2MR policy B root. The wallet selects a confirmed P2PKH output from the intended sweep, reserves it locally and binds its outpoint and creation height to the Merkle root `M`. A publisher records the resulting digest `B` in a 38-byte script, `OP_RETURN PUSH36 "DMBU" <B>`. The publisher must leave the selected output unspent. The commitment transaction must draw on a separate funding source that does not reveal any of the public keys being migrated. The publisher needs no access to the wallet’s signing keys.
2. **Migrate.** Once the next block meets the [activation and maturity conditions](#commitment-delay), the wallet chooses the destinations and fee. It must spend the selected output as `vin[0]`. It must spend at least one coin for every committed key and may include more coins under those same keys. The legacy inputs fund the fee.

```text
vin[0..n)    P2PKH    scriptSig = <ECDSA_ALL> <pk>
vin[0]       witness = [ "DMS2" || PQKey || proof || signature ]
vin[1..n)    witness = []
vout[0..m)   payments
```

The first DIP reserves exactly this shape. Only input zero carries one witness item. Its complete length, including the four-byte prefix, must be at most 8,192 bytes. Reject additional items. A wallet must check the final size before disclosure and verify that the actual anchor leaves room for the intended recovery mode. PQKey is the 48-byte SHRINCS public key. No companion input, annex or data output is required in the spend.

## Binding and proof encoding

```text
T(tag, x) = SHA256(SHA256(tag) || SHA256(tag) || x)
leaf(pk, R) = T("DogePQ/Bind/Leaf", CompactSize(len(pk)) || pk || R)
branch(a,b) = T("DogePQ/Bind/Branch", min(a,b) || max(a,b))
A = vin[0].prevout.txid_wire || vin[0].prevout.index:u32
B = T("DogePQ/Bind/Batch", M || A || birth:u32)
scriptPubKey = 6a 24 44 4d 42 55 || B
proof = h:u32 || position:u32 || vout:u32 || CompactSize(len(Tx_C)) || Tx_C
        || block_branch
```

Use ASCII tags, little-endian integers, canonical CompactSize and raw hash bytes. R is the [single-leaf policy B root](DIP-P2MR.md#single-leaf-commitment) computed from PQKey. This authorizing key does not constrain the payment destinations. Tx_C is the exact stripped commitment transaction. The block branch starts with a one-byte depth (0–32) followed by that many 32-byte siblings, bottom up. The proof ends there. No key count, leaf indices, membership paths or selection mask follow it.

### Exact-set commitment

The wallet constructs `M` from the intended legacy keys before publication. A verifier reconstructs it from the public key pushed by each input’s scriptSig. Both must use the same algorithm.

1. Sort the nonempty list of serialized public keys lexicographically by unsigned bytes and remove byte-identical duplicates. Preserve each serialization exactly. A compressed key and an uncompressed encoding of the same point are distinct entries.
2. Compute `leaf(pk, R)` once per remaining key in that order. Do not sort the resulting row of hashes.
3. Pair adjacent entries from left to right. For each pair, apply `branch` using unsigned lexicographic order on the two raw hashes. Promote an unpaired last entry unchanged. Preserve the order of pairs and repeat until one hash remains. That hash is `M`. A single leaf is its own root.

Require the resulting outer digest `B` to match the published commitment. Missing or additional distinct keys fail this check. Repetition does not change the root. Every input still needs its own valid legacy signature. Sorting is local to tree construction and must never reorder transaction inputs.

This rule enforces participation by every committed key. It cannot prove that the wallet included every UTXO for a represented key. If any required key loses its last spendable coin or becomes unavailable, the entire batch is blocked under that commitment.

### Single-use commitment

`A` is the 36-byte outpoint in transaction wire order. Its index selects the legacy coin. The proof field `vout` independently selects the commitment output in `Tx_C`. Read `birth` from the UTXO entry for `A` before spending it. Require a confirmed coin with `0 ≤ birth < h`, where `h` is the commitment block height. Use the candidate branch’s coin view. Neither A nor birth adds a witness field.

The outer hash takes exactly 72 bytes of message data. The commitment script must match the encoding above byte for byte. A bare tree root or an earlier `DMB1` record cannot satisfy this rule. The first DIP’s `DMS2` witness reservation is unchanged.

Every valid opening of the same digest must identify the same coin under the binding assumption. Once a sweep consumes that coin, the normal UTXO check rejects a second spend, even in the same block. Copying the commitment into a different transaction does not restore the coin. Including its creation height distinguishes a later recreation of the same outpoint. No spent-commitment registry is needed.

The guarantee covers one digest on one active chain. A reorganization may undo the spend and restore the coin. Other commitments may bind the same keys to different coins. Consensus cannot observe offline signatures or guarantee that a signing position was used only once.

**Cross-DIP serialization check.** Use the policy B fixture from the first DIP and set pk to hex 02 followed by 32 bytes of hex 11. The only leaf is M. The funding txid in wire order is the byte sequence 00 through 1f, the output index is 2, and the coin was created at height 150.

```text
M           = 488c9df05a6c8fce5b38d126f815ef547a9d378c497c5512e00558bdb96f5e9a
A           = 000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f02000000
birth       = 96000000
B           = 294c64ee43c5c85750242da273341363bae3ebdf52f2af2ef6e1ad28a0284835
scriptPubKey = 6a24444d4255294c64ee43c5c85750242da273341363bae3ebdf52f2af2ef6e1ad28a0284835
```

For a second serialization check, define K(i) as byte `02` followed by 32 copies of the single byte i. Use the same policy B fixture. Inputs [K(3), K(1), K(2), K(1)] reduce to [K(1), K(2), K(3)]. Pair the first two leaves and promote the third. The expected inner roots are

```text
M for K(1) through K(3)  = 4ae09589953e2411cf668c5578ca61b9a3e319b5fe85bc5e689824d0edc3505d
M for K(1) through K(16) = 908f4729a8fdb59393051f368678ca47244de570b4f4b2db52c99e575c1251b3
```

These synthetic byte strings test serialization only. They need not encode valid curve points.

## Proof and signing order

1. **Build the proof.** Serialize the anchor, length-prefixed Tx_C and block branch. Reconstruct the exact key set from the planned inputs and check the outer digest before signing. Use the same proof format in both signing modes.
2. **Sign with SHRINCS.** The proposed message uses the tag `DogePQ/DMB2/Authorize`. It covers the chain’s genesis hash, transaction version, locktime, ordered inputs (outpoint, amount, previous scriptPubKey and sequence), ordered payment outputs, and `"DMS2" || PQKey || proof`. Lists use CompactSize counts. Variable-length fields carry length prefixes. The message excludes the scriptSigs and the SHRINCS signature itself.
3. **Sign the legacy inputs.** Insert the SHRINCS signature into the first input’s witness, then sign each legacy input with ECDSA using `SIGHASH_ALL`. Changing the fee or a destination requires repeating both signing steps.

## Worked example

Suppose the candidate chain has P2MR active at height 100, DMB active at 200 and DELAY = 10. The activation heights are illustrative. The delay is the regtest parameter. The wallet selects Alice’s output from height 150 as the required first input. A publisher includes the commitment at height 195. An ordinary spend is still valid at 199. At 200 an ordinary P2PKH spend fails and the commitment is too young. At 205 it first satisfies the delay. For inputs with keys [Alice, Bob, Alice], the wallet commits to two distinct keys. The node computes two leaves and one branch from the inputs. The witness carries the block proof and one SHRINCS signature. All three inputs require legacy signatures. Omitting Bob fails even with a fresh authorization. Omitting Alice’s second coin can pass if the payment is signed again. Putting that coin first fails the outpoint check.

## Additional node checks

From `H_D` onward, any non-coinbase transaction spending at least one output that matches the exact P2PKH template must follow the format above. Every input must spend an exact P2PKH output as defined by the first DIP. Require exactly two pushes in each scriptSig, the legacy signature with hash type ALL and the serialized public key. This rules out mixed-input transactions involving P2PKH and ordinary P2PKH spends by older wallets. Activation requires a community decision. All existing validation rules remain in force.

1. Check encoding and budgets. Parse Tx_C completely, require more than 64 bytes and verify that the indexed output is exactly the commitment script above. Require position < 2^depth. Fold SHA256d(Tx_C) with the block siblings using SHA256d and the position bits, least significant first. Match the Merkle root of the ancestor at h on the candidate parent’s chain. Require H ≥ h and H − h ≥ DELAY for candidate height H.
2. Compute the policy B root from `PQKey`. Reconstruct `M` using the [exact-set algorithm](#exact-set-commitment) over all inputs. Bound temporary storage by the input count and account for sorting, leaf hashing and branch hashing in validation budgets.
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

### Older commitment preference

**Optional relay policy only.** After enforcement, a DMB-aware node may protect a valid sweep already in its mempool from replacement by a competing sweep anchored later. This preference provides **no consensus guarantee**. Block validation must ignore local mempool contents and arrival order. Miners may include either otherwise valid spend.

A node adopting this policy applies one additional replacement check.

1. Identify every directly conflicting DMB sweep in the mempool. Sharing any input outpoint is sufficient, even when the two batches have different first coins. Compare only verified openings valid for the next block on the same chain tip. A published digest alone establishes no preference.
2. For each conflict with a different binding digest `B`, compare the publication heights `h` proven by the two block branches. If any resident sweep has a strictly lower height than the candidate, decline the replacement and do not relay the candidate, even at a higher fee.
3. Otherwise apply ordinary replacement policy. An earlier anchor arriving second does not bypass signaling, fee, descendant or resource checks. Equal heights and retries under the same digest, including stateless fee bumps, receive ordinary treatment.

On a tip change, recheck anchor inclusion, maturity and input availability before applying the preference. Remove invalid entries under the usual reorganization rules. The preference ends when a sweep leaves the mempool. It requires no persistent claim index, extra witness bytes or commitment deadline.

**Example.** Two valid sweeps spend the same coin using different bindings at heights 180 and 211. A node holding the height-180 sweep declines a replacement anchored at 211. A node that saw only the height-211 sweep may relay it. Both nodes must accept an otherwise valid block containing the latter sweep, even if the earlier one was waiting locally.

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

**Recommended starting target: 512 distinct addresses per commitment.** This is a wallet planning choice. Consensus sets no fixed address count. Before publishing, size the entire sweep with a stateless signature, including all coins under repeated keys and all intended outputs. Reduce the batch if necessary or if key availability is uncertain. One unavailable key can block the whole batch. See [capacity and comparison](#batch-capacity-and-publication-cost).

1. **Prepare a batch.** Assign a fresh, independently controlled migration key to one intended sweep. Bind only that batch’s legacy keys to it. Never use the migration key for destination custody or ordinary payments. Check that the signer can recover the migration key and that the destination wallet independently reproduces the intended address. One key per batch limits the scope of an isolated migration-key compromise. A shared compromised seed or signing device defeats that isolation.
2. **Check recovery capacity before disclosure.** Verify the anchor, actual input amounts, full output list, fee, and the remaining confirmation window. Allow room and fees for a stateless replacement. Plan separate commitments with distinct first coins for independent sweeps. Before publication and again before disclosure, verify access to all required keys and an eligible coin for each. Inventory all coins under each key. A confirmed sweep consumes the commitment even if it leaves a coin under a represented key behind.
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

| Prototype indicator | Signature | DMS2 item with a 637-byte proof |
|---|---:|---:|
| 254 · stateful, depth 1 | 548 B | 1,237 B |
| 253 · stateful, depth 2 | 564 B | 1,253 B |
| 255 · stateless | 5,777 B | 6,466 B |

The 16-address example below uses a 12-byte anchor, a 239-byte transaction with a one-byte length prefix and a 385-byte block branch. The proof is identical in size for one or sixteen keys with this publication and anchor. The item includes the four-byte prefix and 48-byte public key. The depth-1 signature saves 5,229 bytes compared with stateless signing.

For 16 inputs, the marker, flag, item count, item length and 15 empty witness counts add 21 bytes outside the item. The three examples add 1,258, 1,274 and 6,487 weight units respectively (315, 319 and 1,622 additional vB at ordinary weight pricing). PQ verification budgets and fees remain open.

Stateless recovery leaves **2,363 bytes for the proof** within the 8,192-byte item limit. Check the actual stripped publication length, its CompactSize prefix and the block depth. Splitting the key set alone does not shrink this proof. Legacy inputs still increase transaction weight, verification work and fees.

## Comparison with proposal #14 and limitations

**Assessment.** DMB simplifies persistent node state and lets the owner approve the final payment. Proposal #14 provides stronger continuity for an eligible claim during a long confirmation delay and for later deposits. DMB shifts work to the wallet and requires post-quantum signature verification for each sweep. Neither design is simpler or safer in every respect.

The qualitative comparison uses [proposal #14 at ec8cfeb](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki) ([PR discussion](https://github.com/dogecoin/dips/pull/14)). Both are drafts. The benefits of a fixed destination depend on the owner having an eligible claim.

| Question | Proposal #14 | DMB |
|---|---|---|
| Which outputs are covered? | P2PKH and P2SH, subject to disclosure rules and exemptions. | Exact P2PKH only. After activation, a transaction spending any P2PKH output must use P2PKH inputs exclusively. |
| What goes on chain first? | One 80-byte claim payload per key or redeem script, in an 83-byte script. | A 36-byte payload in a 38-byte script can commit to a batch of keys. The commitment must leave the required coin unspent. |
| Who funds publication? | A separate source or publisher may be necessary to avoid disclosure or satisfy existing claim rules. | A separate source or publisher must avoid disclosing the batch keys. No pre-funded P2MR balance is needed. |
| Can the same commitment authorize later sweeps? | An eligible claim continues to govern matching outputs. | One confirmed sweep consumes the required first coin. Independent sweeps need distinct commitments. |
| How many addresses fit one sweep by weight? | Up to 675 in the single-output example. Each key needs its own claim. | Up to 663 with stateless recovery under one commitment. Wallets should start at 512 and check the actual inputs and outputs. See [assumptions](#batch-capacity-and-publication-cost). |
| Can a sweep omit a committed key? | Claims apply independently. A holder can spend a subset of eligible coins subject to the claim rules. | Every distinct committed key must appear. The node rebuilds the tree from scriptSigs with zero per-key proof bytes. Other coins under a represented key may be omitted. |
| What must nodes remember? | Claim order and on-chain disclosures, with reorganization handling. | Existing headers and spent outputs suffice. Wallets retain the commitment transaction and its block Merkle branch. |
| How is authorization selected? | The first eligible claim determines the destination. | The spender proves a mature binding and supplies a SHRINCS signature. Multiple bindings can coexist. |
| When are payments and fees set? | The claim fixes the destination. Consensus limits the fee allowance. | The wallet chooses both at spend time. Changing either requires fresh signatures. |
| Can a holder change custodians after committing? | A qualifying claim continues to direct funds to its committed script. | Select a verified destination at signing time. An already signed payment cannot be revoked. |
| What state must a signer protect? | No additional rescue signature or stateful signing position is required. | One irreversible reservation per fresh batch key under the recommended profile, or stateless signing throughout. |
| How does recovery work? | Rebuild the spend to the claimed destination within the allowance. | Stateless retries require the verified migration key, every committed legacy key, a valid proof and the same unspent first coin. Recheck size and fees. |
| What does signature verification cost? | The sweep adds no PQ check. Separately funded claims add funding signatures per publication. | Each sweep adds one SHRINCS check. A shared commitment can reduce funding checks across keys. See [the 16-address example](#signature-verification-overhead). |
| How long must the owner wait? | At least N blocks after the claim. The draft leaves N open. | [1,440 blocks on mainnet, 144 on testnet and 10 on regtest](#commitment-delay). An already mature commitment needs no further delay at enforcement. |
| What does the delay protect? | The [depth rationale](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki#L88) focuses on reorganizations that could displace an earlier eligible claim. | Depth protects the anchor against shallow reorganizations and buys time for confirmation after disclosure. Even on a stable chain, a later binding can mature. |
| Who enforces priority? | Consensus checks the spend against the first eligible claim for the key or script, independently of local relay history. | [Optional relay policy](#older-commitment-preference) protects an earlier binding already in a node’s mempool. Consensus gives neither binding priority. |
| What if confirmation is delayed? | A qualifying earlier claim keeps its priority on the same chain. | After disclosure a competing binding can mature after DELAY. A miner can confirm it even if other nodes prefer the earlier sweep. |
| Are later deposits protected? | The qualifying claim continues to direct payments for that key or script. | No lasting protection after disclosure. Sweep the balance and retire the address. |
| What if a key was already public? | Disclosure rules can exclude the output from rescue. | No secrecy advantage remains. The mandatory spending rule still applies. |
| What if a key leaked privately? | Someone with that knowledge might obtain the first eligible claim. | No exclusive first claim, but a rival may already have a mature binding. |
| Deployment dependency | References #12 and needs claim and disclosure tracking. | Requires the first DIP’s P2PKH witness reservation and a second activation decision. |
| Validation evidence | The authors describe regtest coverage including claims, disclosure, races and reorganizations. We did not rerun their suite. | Local serialization and signature fixtures only. Mixed-node activation remains untested. |

**Disclosure timing in #14.** The claim-index section compares the claim height with the first indexed disclosure, including some non-spend pushes. The abstract and rationale distinguish prior publication from first spend and apply an N-block lead to the latter. For example, if a key appears in an unrelated push one block after the claim and N is greater than one, the two readings can disagree. The rationale and reported leak test preserve the earlier claim in this case. The table leaves this edge case unresolved. DMB avoids classifying disclosures, so its mandatory rule also burdens already exposed keys without restoring their secrecy.

### Signature verification overhead

**Sweep alone.** Both proposals verify the legacy signature on every P2PKH input. DMB also verifies one SHRINCS signature per sweep, regardless of the number of keys. In a local benchmark, verifying 16 ECDSA signatures took 460 µs. Adding one stateful SHRINCS signature raised the median to 512 µs.

**Complete migration of 16 addresses.** Count the signatures that fund publication as well. With one independently funded publication per key, [proposal #14 at ec8cfeb](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki) requires 16 funding signatures. DMB can publish one root for all 16 keys with a single funding signature.

Assume one confirmed UTXO per distinct, previously hidden compressed key, a 148-byte P2PKH input per coin, and one common eligible 34-byte destination script per sweep. Each publication uses one separate 148-byte sponsor input and a 34-byte change output. Sizes include the proposed witness discount. The last row models a miner accepting all 16 claim outputs in one transaction.

| Migration | Publications + sweeps | Publication vB | Sweep vB | Total vB | ECDSA + SHRINCS checks | Median signature time |
|---|---:|---:|---:|---:|---:|---:|
| #14, separate claims | 16 + 1 | 4,544 | 2,421 | 6,965 | 32 + 0 | 941 µs |
| DMB, stateful | 1 + 1 | 239 | 2,736 | 2,975 | 17 + 1 | 538 µs |
| DMB, stateless | 1 + 1 | 239 | 4,043 | 4,282 | 17 + 1 | 810 µs |
| #14, bundled claims | 1 + 1 | 1,664 | 2,421 | 4,085 | 17 + 0 | 488 µs |

**Funding matters.** The single stateful batch saved 15 funding checks, reduced total virtual size by 57.3% and reduced median signature time by about 43% relative to separate claims. Bundled claims were faster to verify than DMB. [Dogecoin relay policy](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.cpp#L116) rejected the bundled publication with `multi-op-return`. This restriction is policy only. Adding claims to transactions already being funded can also reduce the incremental cost of #14.

**Recovery with one commitment.** The node derives 16 leaves and computes 15 internal hashes. The complete proof remains 637 bytes. With a 548-byte stateful signature the item occupies 1,237 bytes. A 5,777-byte stateless signature brings it to 6,466 bytes, leaving 1,726 bytes free. Both alternatives use one commitment and one sweep. A replacement requires the same unspent first coin, the complete key set and fresh authorizations. A confirmed sweep consumes the commitment.

**Measurement scope.** Sizes use synthetic transactions serialized by Dogecoin Core `13ab626ec`. Timings use valid signatures over fixture digests with the SHRINCS verifier from `a932417e9`, 30 warm-up rounds and 300 measured rounds per case without a signature cache. Each row counts one confirmed migration path. Timings exclude transaction hashing, proof verification, claim indexing and other node work. They do not predict full validation time or fees.

### Batch capacity and publication cost

**663 addresses fit one sweep with stateless recovery** under the 16-address example’s assumptions. Each address contributes one confirmed 148-byte input, including a compressed public key and a 71-byte DER signature plus its sighash byte. The sweep creates one 43-byte serialized P2MR output. The 239-byte publication and 12-level block branch keep the stateless item at 6,466 bytes regardless of the number of keys.

For 253 through 65,535 inputs, the input count takes three bytes. The stripped transaction occupies `55 + 148n` bytes. Witness serialization adds two marker and flag bytes, one stack count per input, a three-byte item length and the item itself. The [standard transaction weight limit](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.h#L34) [rejects equality](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.cpp#L72).

```text
weight = 4 × (55 + 148n) + n + 5 + item_bytes
       = 225 + 593n + item_bytes
stateless input limit = floor((399,999 − 225 − 6,466) / 593) = 663
```

| Addresses | Stateless sweep weight | Sweep vB | Weight policy result |
|---:|---:|---:|---|
| 512 | 310,307 WU | 77,577 | Recommended starting target with 22.4% headroom |
| 663 | 399,850 WU | 99,963 | Fits with 149 usable WU remaining |
| 664 | 400,443 WU | 100,111 | Exceeds the limit |

At 663 inputs, a second P2MR output raises the weight to 400,022 WU. Reserving the full 8,192-byte item allows 660 inputs with one output. A stateful signature alone allows 672, but a stateless replacement at that size would fail the weight check. Every additional UTXO costs another input even when the key repeats.

**Comparison with #14.** Using the same funding model and proposal revision as the 16-address benchmark, #14 fits 675 inputs by sweep weight alone because it carries no DMB witness. Its publication cost grows with the key count. The bundled rows assume a miner accepts multiple claim outputs despite the relay restriction. Each total sums separately confirmed transactions. The weight limit applies to each transaction individually.

| Addresses | Migration | Publications + sweeps | Publication vB | Sweep vB | Total vB | ECDSA + SHRINCS checks |
|---:|---|---:|---:|---:|---:|---:|
| 512 | #14, separate claims | 512 + 1 | 145,408 | 75,831 | 221,239 | 1,024 + 0 |
| 512 | #14, bundled claims | 1 + 1 | 47,298 | 75,831 | 123,129 | 513 + 0 |
| 512 | DMB, stateful | 1 + 1 | 239 | 76,270 | 76,509 | 513 + 1 |
| 512 | DMB, stateless | 1 + 1 | 239 | 77,577 | 77,816 | 513 + 1 |
| 663 | #14, separate claims | 663 + 1 | 188,292 | 98,179 | 286,471 | 1,326 + 0 |
| 663 | #14, bundled claims | 1 + 1 | 61,190 | 98,179 | 159,369 | 664 + 0 |
| 663 | DMB, stateful | 1 + 1 | 239 | 98,656 | 98,895 | 664 + 1 |
| 663 | DMB, stateless | 1 + 1 | 239 | 99,963 | 100,202 | 664 + 1 |

**Scope.** Core `13ab626ec` serialized the transaction shapes. The 663- and 664-input tests also verified distinct ECDSA signatures over legacy transaction digests. Witness contents were size placeholders. These estimates assume both deployments, updated relay rules and unchanged weight policy. Unmodified Core rejects the proposed P2MR output and legacy witness. Final validation budgets, actual signature lengths, proof size and wallet policy may change the usable batch size. The measurements establish neither current network acceptance nor a consensus maximum.

### What the UTXO binding changes

Ordinary double-spend checks already prevent two transactions from consuming the same coin. The SHRINCS digest already prevents changing the signed input list without a fresh authorization. The extra rule forces **all valid openings of one commitment to share an input**, even when the signer creates a new authorization. Without this rule, two separately signed sweeps of disjoint coins under the same legacy key could rely on the same mature tree.

| Scenario | Effect of binding the first coin |
|---|---|
| A sweep confirms | The commitment cannot authorize any further sweep on that history, including a newly signed spend of other coins. No spent-commitment database is needed. |
| A commitment is copied or published again | The copy requires the same coin. Republishing the digest cannot restore eligibility after consumption. |
| A fee adjustment is needed | Keep the same first coin and sign again. Only one conflict can confirm. The earlier signature remains valid for the earlier transaction. |
| A distinct key is missing or added | The reconstructed digest fails. A fresh signature cannot authorize a different key set under that commitment. |
| A coin is omitted under a represented key | The sweep can still confirm if it spends the required first coin. Any remaining coin needs another eligible commitment. |
| A wallet spends the first coin early or shares it between batches | Every commitment relying on that coin becomes unusable on the active chain. Wallets should reserve the coin against unrelated spends. |
| The funding transaction is re-mined at another height | The old digest no longer matches. A fresh commitment and delay may be needed. A reorganization that merely undoes the sweep may instead restore the original coin. |
| A different binding exists | An independent commitment using another coin can remain eligible. The rule gives no exclusivity to a key, signing position or destination. |
| The owner is censored after disclosure | The original coin remains unspent. A rival binding may mature. The UTXO rule gives the owner no priority. |

**Example.** Alice has two outputs worth 60 and 40 DOGE under the same public key. She binds the batch to the 60 DOGE output. A sweep spending only that output can pass every consensus check. The remaining 40 DOGE still exist, but Alice cannot reuse the commitment and the key is now public. Under #14, an eligible claim continues to govern both outputs. For DMB, inventory all outputs and check the size of a stateless retry before the first disclosure.

**Engineering judgment.** Retain the binding when the desired policy is one confirmed sweep per commitment. Its marginal cost is one tagged hash over 72 bytes and a check of existing coin metadata. Its principal cost is the loss of flexibility in coin selection and recovery. The index savings come from header-based proofs, independently of this added rule. No matched end-to-end benchmark establishes lower total validation cost.

## Implementation and acceptance tests

Neither Dogecoin checkout `13ab626ec` nor the SegWit prototype `a932417e9` enforces DMB. A local fixture exercised real ECDSA and both SHRINCS modes against a synthetic anchor with an illustrative digest. It does not establish block acceptance. Review the proposed network delays against measured inclusion and reorganization scenarios before deployment. Freeze verification budgets, digest encoding and signature vectors before deployment.

Consensus tests must reject a substituted first outpoint even under the same public key, an incorrect creation height, a coin created at or after h, a bare inner root and a second spend through a copied commitment. Check two conflicts in one block, conflicts across blocks, restoration after disconnect and two independent commitments using different coins. Test both signing modes against the same outer digest.

Test identical roots for input permutations with the first coin fixed and for repeated keys. Compare roots separately from signature validation. Test odd widths, a single leaf, different encodings of the same point, missing and extra distinct keys, and an omitted non-first coin under a repeated key. Reject inserted membership paths and trailing bytes. Verify that both 16-key signing modes fit the same reservation.

Relay tests must cover both arrival orders, a higher-fee later binding, equal heights, same-digest stateless retries, and a candidate conflicting with several batches through non-first inputs. Test eviction, restart and a reorganization invalidating the older anchor. With the preference enabled and disabled, verify identical block acceptance and UTXO sets when the later binding confirms first.

Wallet tests must cover concurrent reservation attempts, failure between reservation and signing, stale backups, stateless recovery under the original commitment, different migration and custody keys, a modified destination, a changed fee and both sides of the 2,363-byte recovery bound. Check that the original authorization remains valid for its original digest after a replacement.

For each network, test rejection at `h + DELAY − 1` and eligibility at `h + DELAY` with enforcement already active. Check next-block mempool admission, a commitment mature before enforcement, a rival publication at first disclosure and a stateless retry under the same anchor. Re-mine the commitment at a later height and verify that maturity moves with it.

Test the block immediately before and at each activation. Cover an absent proof, a malformed reserved item, wrong anchors, missing keys, extra siblings, altered outputs, repeated keys, mixed inputs and the 8,192-byte boundary. Test a reorganization removing the anchor and one crossing each deployment. Compare chain tips and UTXO sets across legacy, P2MR-only and DMB nodes.

## Related work

[DropKick](https://conduition.io/bitcoin/dropkick/) describes header-anchored commitments, batching and delayed disclosure. DMB applies those ideas to Dogecoin’s reserved witness field and policy B commitment.
