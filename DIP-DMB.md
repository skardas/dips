# DMB — P2PKH migration with MuSig2 authorization and SHRINCS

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

Doge Migration Bind (DMB) lets the holders of a set of legacy P2PKH keys jointly authorize a dedicated SHRINCS migration key before choosing the destination and fee. They sign a canonical list of those keys, the migration root and a specific first coin with MuSig2. A publisher records a 32-byte digest binding the message and the exact 64-byte signature. After the delay, the sweep reveals the authorization and proves the record was included in a Dogecoin block. SHRINCS authorizes the final payment. Every input still requires its own legacy ECDSA signature.

The first coin limits the commitment to one confirmed sweep per active history. Nodes need no claim or disclosure index. The wallet needs no prior P2MR balance. Enforcement retires new exact P2PKH outputs and leaves migration of existing coins open indefinitely.

## Motivation and activation

An ordinary migration discloses the legacy public key before the transaction confirms. DMB lets a wallet commit to a SHRINCS key before that disclosure and choose the fee and destinations later. The wallet can ask a publisher or miner to include the commitment in a transaction they already plan to create.

**Threat model.** A leaked public key or an extended public key that reveals it can let an insider prepare a competing public-key-only record before disclosure on chain. Here a usable opening requires a joint signature already bound into the published digest. A publisher can still post meaningless bytes. There is no unsigned fallback. Under the classical signing assumptions, someone with only public data cannot prepare an independently authorized competing opening. This advantage depends on the signing keys remaining secure until publication. A party with sufficient signing access can authorize a rival migration key. MuSig2 supplies joint authorization, not an independent proof of knowledge for every secret, a post-quantum signature or exclusive priority.

Let `H_P` denote activation of the prerequisite DIP and `H_D` the first block enforcing DMB. Require **H_D > H_P** and an independent deployment decision. Never infer DMB activation from P2MR activation. If the prerequisite is inactive on the candidate parent’s chain, DMB must remain inactive. No height is assigned.

- **Preparation.** From `H_P` until `H_D`, ordinary P2PKH spends remain valid. Nodes enforce only the reserved witness framing. A wallet may publish its commitment and save the confirmed transaction and block branch. It should wait for enforcement before revealing a hidden key. Allow at least DELAY blocks of public preparation before enforcement.
- **Enforcement.** From `H_D`, apply the output prohibition below to every transaction, including coinbase. Independently determine spend coverage from the spent outputs even when witness data is absent. An empty or malformed proof fails for every covered spend. P2MR spends under A, B, C and D continue under the first DIP.
- **Reorganizations.** Evaluate both deployments and the anchor against the candidate branch. On a tip change, recheck affected mempool transactions for the next block. Remove invalid spends and their descendants.

## Retirement of new P2PKH outputs

At every height `H ≥ H_D` with DMB active, nodes MUST reject a Dogecoin block if **any output of any transaction, including the Dogecoin coinbase**, has a scriptPubKey matching exactly the 25 bytes `76 a9 14 <20 bytes> 88 ac`. Use the same byte test as the [P2PKH witness reservation](DIP-P2MR.md#p2pkh-witness-reservation). Check every amount, including zero, and every output position, including payments, change, publisher change and mining rewards. The rule applies even when no input spends P2PKH. It does not apply to the AuxPoW parent-chain coinbase or retroactively to a historical transaction supplied in a proof.

The rule stops new deposits to retired addresses whose keys may already be public. It does not restrict other script templates or certify their quantum resistance. Do not use a wallet script classifier to broaden the consensus match. For example, a 26-byte variant using a nonminimal push falls outside the exact template.

**Migration stays open indefinitely.** A holder of an existing P2PKH coin may publish a first commitment years after activation and migrate once it matures. No registration deadline, commitment expiry or new deployment height applies. A commitment published before enforcement with P2PKH change remains eligible under the ordinary anchor and spend checks.

**Transition.** During preparation, wallets should switch receiving and change to verified P2MR destinations. Exchanges and pools should replace deposit addresses and payout scripts. Review pre-signed payments and refunds that may confirm after enforcement. Obtain a new destination from the recipient. A legacy address alone cannot determine a P2MR root. Confirm ecosystem readiness before scheduling enforcement.

At tip `H_D − 1`, check mempool admission and mining templates for the next block. Remove transactions that would create prohibited outputs and their descendants. Reevaluate on branch changes. Enforce the rule during block validation even if a transaction bypasses relay.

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

## Publication and migration

1. **Commit.** Reserve one confirmed P2PKH output as the first input. Generate a fresh SHRINCS migration key. Have the legacy signers approve the [canonical message](#canonical-key-list-and-joint-authorization) and verify the resulting MuSig2 signature. Back up the exact signature privately. Give the publisher only the 36-byte record `"DMBU" || C`. Publish it in a 38-byte script and leave the first coin unspent.
2. **Migrate.** Once the next block meets the [activation and maturity conditions](#commitment-delay), the wallet chooses the destinations and fee. It must spend the selected output as `vin[0]`. It must spend at least one coin for every committed key and may include more coins under those same keys. The legacy inputs fund the fee.

```text
vin[0..n)    P2PKH    scriptSig = <ECDSA_ALL> <pk>
vin[0]       witness = [ "DMS2" || PQKey || proof || S || SHRINCS_signature ]
vin[1..n)    witness = []
vout[0..m)   payments
```

The first DIP reserves the outer framing and leaves the payload opaque. Only input zero carries one witness item. Its complete length, including the four-byte prefix, must be at most 8,192 bytes. Reject additional items. A wallet must check the final size before disclosure and verify that the actual anchor leaves room for the intended recovery mode. PQKey is the 48-byte SHRINCS public key. S is the mandatory 64-byte MuSig2 signature. The node derives the signer list from scriptSigs. No companion input, annex or data output is required in the spend.

### Commitment publication

Any otherwise valid Dogecoin transaction may carry the commitment output, including the Dogecoin coinbase. No dedicated funding transaction or extra input is required for the record. Publishers should use a zero-value output. The same exact script, first-coin binding, proof limits and delay apply to all three routes.

| Route | How to publish |
|---|---|
| Dedicated transaction | A publisher spends an independent coin, for example a P2MR input with P2MR change. |
| Existing transaction | Add the record while constructing an unrelated payment, before signing its outputs. Leave the first coin unspent and avoid revealing any batch key. Check fees, weight and relay policy again. |
| Dogecoin coinbase | A cooperating miner includes a separate output alongside the payout and any required witness commitment. Use transaction position zero and the actual output index. An AuxPoW parent-chain record does not qualify. |

An ordinary transaction still needs valid inputs. After enforcement, a wallet holding only P2PKH coins with no mature binding cannot fund its first publication through a standalone ordinary spend. It can request inclusion from another publisher or a miner. Inclusion is voluntary and may carry a service fee. A future sweep cannot pay an earlier transaction’s input cost retroactively.

Coinbase publication needs no spend of the miner’s reward. Coinbase spend maturity therefore adds no wait to the commitment delay. The miner must preserve the separate witness commitment and all existing coinbase rules. Nodes do not relay standalone coinbases.

Before disclosing any key, verify and retain the final stripped carrier transaction, output index and transaction Merkle branch against the active chain. Check the [actual proof size](#incremental-publication-cost) including unrelated outputs. If the carrier is too large, arrange a smaller publication and wait for that anchor to mature before disclosure.

## Binding and proof encoding

```text
T(tag, x) = SHA256(SHA256(tag) || SHA256(tag) || x)
V(x) = CompactSize(len(x)) || x
K = sorted unique serialized legacy public keys
list(K) = CompactSize(count(K)) || V(K[0]) || ... || V(K[last])
A = vin[0].prevout.txid_wire || vin[0].prevout.index:u32
M = T("DogePQ/DMB/Authorization", genesis_wire || R || A || birth:u32 || list(K))
S = 64-byte MuSig2 signature on M
C = T("DogePQ/DMB/Record", M || S)
scriptPubKey = 6a 24 44 4d 42 55 || C
proof = h:u32 || position:u32 || vout:u32 || V(Tx_C) || block_branch
```

Use ASCII tags, little-endian integers, canonical CompactSize and raw hash bytes. `genesis_wire` is the network genesis hash in Core serialization order. R is the 32-byte [single-leaf policy B root](DIP-P2MR.md#single-leaf-commitment) computed from PQKey. It authorizes migration independently of the custody address. Tx_C is the complete stripped carrier transaction, including scriptSigs, any coinbase scriptSig and all outputs. The branch is one byte of depth (0–32) followed by that many 32-byte siblings, bottom up. S follows the last sibling immediately. No signer list, key count, aggregate key or key membership path travels in the witness.

### Canonical key list and joint authorization

1. Take the nonempty list of original public key byte strings from the planned inputs. At validation, extract them from the second push of every scriptSig. Sort by unsigned lexicographic byte order and remove only byte-identical duplicates. Preserve each remaining serialization exactly. Encode K using [Core vector serialization](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/serialize.h#L638). Never reorder the transaction inputs.
2. Compute M once. Require at least one input for every entry of K and no additional distinct key. Extra coins under the same serialization leave K unchanged. All keys must be present, so the verifier hashes the full list directly. The transaction inclusion branch and policy B root retain their separate roles.
3. For signing only, parse each entry as a valid secp256k1 public key under the existing legacy rules. Reject parsing failures. Serialize each point in 33-byte compressed form, sort those encodings lexicographically and deduplicate again. Compressed and uncompressed encodings of one point remain distinct in K but require only one signer. Apply untweaked [BIP 327 KeyAgg](https://bips.dev/327/) to this ordered signer list, including for a singleton. Reject aggregation failure. Use its x-only aggregate key for [BIP 340 verification](https://bips.dev/340/) of S over the raw 32 bytes of M.
4. Each signer checks the exact key set, signer list, network, migration root, first outpoint and birth height before joining the MuSig2 session. Use fresh secret nonces for every session and never reuse them after failure or restart. Verify S before computing C. Commit to S itself so that producing a signature only after publication cannot complete an unsigned record. Consensus checks the final signature and cannot observe the signing ceremony.

The same M permits changes to fees, destinations and non-first coins that preserve K. The final payment signatures cover these choices. If a required key becomes unavailable or loses its last spendable output, the batch cannot open. A confirmed sweep can leave other outputs under a represented key behind.

### Single-use commitment

`A` is the 36-byte outpoint in transaction wire order. Its index selects the legacy coin. The proof field `vout` independently selects the commitment output in `Tx_C`. Read `birth` from the UTXO entry for `A` before spending it. Require a confirmed coin with `0 ≤ birth < h`, where `h` is the commitment block height. Use the candidate branch’s coin view. Neither A nor birth adds a witness field.

The final record hash covers 96 bytes, M followed by S. Reject records lacking this binding, including earlier draft formats. Wallets must republish incompatible preparations and wait for the new anchor before disclosing keys. The first DIP’s opaque DMS2 reservation is unchanged. No original-format sweep is accepted after DMB activation.

All openings require the same first coin under the hash binding assumption. Normal UTXO checks prevent a second spend even in the same block. Copying the record cannot restore that coin. A reorganization can undo a spend. Another commitment may use a different first coin. Consensus cannot enforce offline signing-position discipline.

### Cross-DIP test vector

Use mainnet genesis, PQKey bytes 00 through 2f from the policy B serialization example, one key, output index 0 and birth height 100. All values below use raw byte order. The synthetic PQKey tests serialization only. Verify the given S without requiring a fresh signing session to reproduce its bytes.

```text
R           = 4dd23efbec5bcbb8bc9edcb7b2d92a0459ccc55ad998284470980dc7216eeeca
list(K)     = 01210323314d19b5eff3c387a420b92c3c3135995d268ece08076a59de4e4dc5356876
A           = 9420811b10571bd4d42e5935ab6c275bf438572764ff9a3bf6ecb2fb251bd10d00000000
birth       = 64000000
M           = 7aed3247ae71b82378539c9b66db3b411c5f4c56f8becfc764e81d4f0991020b
xonly       = a3d5b2bb03e158d9dd4f28a160b791f95767e111ae8bde8276d9fe6bf339823f
S           = 432c3a27b1d15b4ac7c832fdffc2993864ed994450d3f8340e52b07cf4f37f2a017501c170682f8942d1d730891b70c92f1f59ba86419d098163df8efcae91c4
C           = b02a4cbb81432fe860d4ea5901066885e02fabfe4a1305268b39bef3b4e2e0ac
scriptPubKey = 6a24444d4255b02a4cbb81432fe860d4ea5901066885e02fabfe4a1305268b39bef3b4e2e0ac
```

## Proof and signing order

1. **Build the proof.** Serialize the anchor, length-prefixed Tx_C and block branch. Reconstruct the exact key set from the planned inputs, verify the saved S and compare C with the anchored record before signing. Use the same proof format in both signing modes.
2. **Sign with SHRINCS.** The proposed message uses the tag `DogePQ/DMB2/Authorize`. It covers the chain’s genesis hash, transaction version, locktime, ordered inputs (outpoint, amount, previous scriptPubKey and sequence), ordered payment outputs, and `"DMS2" || PQKey || proof || S`. Lists use CompactSize counts. Variable-length fields carry length prefixes. The message excludes the scriptSigs and the SHRINCS signature itself.
3. **Sign the legacy inputs.** Insert the SHRINCS signature into the first input’s witness, then sign each legacy input with ECDSA using `SIGHASH_ALL`. Changing the fee or a destination requires fresh SHRINCS and legacy payment signatures. Reuse the original S unchanged.

## Worked example

Suppose the candidate chain has P2MR active at height 100, DMB active at 200 and DELAY = 10. The activation heights are illustrative. The delay is the regtest parameter. The wallet selects Alice’s output from height 150 as the required first input. A publisher includes the commitment at height 195. An ordinary spend is still valid at 199. At 200 an ordinary P2PKH spend fails and the commitment is too young. At 205 it first satisfies the delay. For inputs with keys [Alice, Bob, Alice], the wallet commits to two distinct keys. The node encodes two distinct entries and derives their aggregate key. The witness carries the block proof, the original joint authorization and one SHRINCS payment signature. All three inputs require legacy signatures. Omitting Bob fails even with a fresh authorization. Omitting Alice’s second coin can pass if the payment is signed again. Putting that coin first fails the outpoint check.

## Additional node checks

From `H_D` onward, any non-coinbase transaction spending at least one output that matches the exact P2PKH template must follow the format above. Every input must spend an exact P2PKH output as defined by the first DIP. Require exactly two pushes in each scriptSig, the legacy signature ending in exactly `0x01` (SIGHASH_ALL without ANYONECANPAY) and the serialized public key. This rules out mixed-input transactions involving P2PKH and ordinary P2PKH spends by older wallets. Activation requires a community decision. All existing validation rules remain in force.

1. Check encoding and the [verification budget](#verification-budget) before expensive work. Parse Tx_C completely, require more than 64 bytes and verify that the indexed output is exactly the commitment script above. Require position < 2^depth. For a coinbase carrier require position zero. The field vout selects the record within the transaction independently of position. Fold SHA256d(Tx_C) with the block siblings using SHA256d and the position bits, least significant first. Match the Merkle root of the ancestor at h on the candidate parent’s chain. Require H ≥ h and H − h ≥ DELAY for candidate height H.
2. Look up the unspent first coin, require `birth < h` and derive R from PQKey. Reconstruct [K and M](#canonical-key-list-and-joint-authorization) once from all inputs. Compute C using the supplied S and require an exact match to the indexed record before aggregation.
3. Reconstruct the compressed signer list and verify S as specified above. Reject invalid keys, aggregation failures, wrong lengths and invalid signatures. Bound temporary storage by the input count.
4. Verify the SHRINCS payment signature and every ordinary legacy signature. Reject missing or trailing bytes. Apply normal input consumption and undo rules.

## Verification budget

DMB uses the [P2MR shared verification budget](DIP-P2MR.md#shared-verification-budget). A legacy P2PKH signature uses the original SIGHASH_ALL serialization even though the SHRINCS authorization travels in witness. Each input causes the legacy transaction data to be hashed again. An allowance based only on the number of SHRINCS checks would miss this work.

Native P2MR spends in the same block consume 2,650 units per P-521 verification and 350 per Falcon-padded-1024 verification. Policy D adds the SHRINCS charge for a total of 550 stateful or 1,100 stateless units per input. A DMB sweep requires both the joint authorization and the SHRINCS payment signature. Creating a P2MR output incurs no native signature charge. The destination policy is verified when that output is spent.

Let `n` count **all inputs**, including repeated keys. Let `O` be the byte length of the serialized output vector, including its CompactSize count, every amount, every script length prefix and every script. Let `L` be the number of bytes in the first hash pass for one legacy signature. Compute once per sweep using checked 64-bit integer arithmetic.

```text
L = 8 + CompactSizeLength(n) + 41 × n + O + 25 + 4
Q = 200 for stateful SHRINCS or 750 for stateless SHRINCS
J(n) = J_base + n × J_input
DMB_cost = Q + J(n) + n × ((L + 511) div 512)
```

**Open before activation.** Fix positive integer charges `J_base` for joint verification and `J_input` for key processing and aggregation. Count every input conservatively so the block precheck can price the work before parsing curve points. These parameters require integrated calibration. Never default them to zero. The fixed 64-byte signature does not make KeyAgg constant cost.

Here `div` is integer division rounded down. Version and locktime use eight bytes together. Each input contributes a 36-byte outpoint, a one-byte empty script length and a four-byte sequence. For the input being signed, substituting the exact 25-byte P2PKH script keeps the length prefix at one byte. The final four bytes encode the hash type. Neither the actual scriptSigs nor witness data enter `L`.

1. Validate the signing modes, signature lengths and framing. Charge `Q` once to input zero against the **16,000-unit input limit**.
2. Charge J(n) and the legacy hashing term once at transaction scope. Reject `DMB_cost > 40,000`. The formula already includes `Q`. Do not add it twice.
3. Add the sweep total once to the candidate block’s running native P2MR and DMB total. Reject totals above **400,000 units**. A sweep costing X fits with 400,000 − X units already used and fails with one more. Check the budget before scheduling expensive verification and charge the same work on cache hits.

The proposed 512-byte unit caps aggregate DMB first-pass hashing at 20,480,000 bytes per transaction and 204,800,000 bytes per block. Actual headroom is smaller after signature charges. The proposal relies on the existing proof and weight bounds for anchor processing and list serialization. Benchmark those assumptions and mixed native workloads before activation. These units do not predict elapsed time.

### Block-wide budget precheck

From `H_D`, include DMB in the [P2MR block-wide pass](DIP-P2MR.md#block-wide-budget-precheck) before executing or queuing any transaction signature checks, including legacy ECDSA. Use the parent UTXO view and earlier transactions in block order to identify exact P2PKH inputs. Reject mixed-input sweeps, missing or already spent coins, and newly created exact P2PKH outputs, including coinbase outputs.

For each sweep, validate the reserved witness framing and parse the bounded proof fields far enough to locate the two signatures unambiguously. Skip exactly 64 bytes for S after the branch, then check the SHRINCS indicator and exact length. Compute `Q`, `J(n)`, `L` and `DMB_cost` as above. Enforce all three limits in the same pass as native spends. Stop on malformed framing, overflow or excess. Before `H_D`, the reservation remains opaque beyond the first DIP’s framing rules.

After a successful pass, perform the full anchor, delay, first-coin, canonical list, MuSig2, SHRINCS and legacy checks. Count the sweep only once. Discard the temporary view and totals on success or failure. The precheck adds no persistent state.

## Soft-fork condition

For a fixed parent and network parameters, evaluate the first DIP in full before imposing any DMB restriction. For every transaction, let O mean that at least one new output matches exact P2PKH. Let P mean that the transaction is non-coinbase and spends at least one exact P2PKH output. Then the later rule is

```text
valid_after = valid_before AND NOT O AND
              (NOT P OR (all_inputs_P2PKH AND reserved_item_present
                         AND legacy_form_valid AND anchor_and_bindings_valid
                         AND first_coin_binding_valid
                         AND joint_signature_valid AND SHRINCS_valid AND within_DMB_limits))
```

Keep all pre-existing block checks and cost limits. Any new cost charge can only restrict acceptance. A proof-free ordinary P2PKH payment is a concrete example accepted before enforcement and rejected afterwards. This subset argument applies to nodes implementing the first DIP’s reservation. The unmodified SegWit prototype lacks it.

## Backward compatibility and relay

A node enforcing only the prerequisite DIP accepts every DMB witness as a bounded, opaque item. DMB narrows that set by requiring a valid proof. Nodes predating both DIPs see stripped blocks and check legacy signatures. A deployment of standard [BIP 141](https://bips.dev/141/) without the reservation would reject this carrier.

At enforcement, DMB-aware peers may relay valid proofs subject to fee and resource limits. First-DIP-only peers may decline relay even when they accept the block. Miners need a path to upgraded peers. ECDSA does not sign witness data. SHRINCS binds the proof to the payment. Validation caches must account for the witness and branch context.

### Older commitment preference

**Optional relay policy only.** After enforcement, a DMB-aware node may protect a valid sweep already in its mempool from replacement by a competing sweep anchored later. This preference provides **no consensus guarantee**. Block validation must ignore local mempool contents and arrival order. Miners may include either otherwise valid spend.

A node adopting this policy applies one additional replacement check.

1. Identify every directly conflicting DMB sweep in the mempool. Sharing any input outpoint is sufficient, even when the two batches have different first coins. Compare only verified openings valid for the next block on the same chain tip. A published digest alone establishes no preference.
2. For each conflict with a different binding digest `C`, compare the publication heights `h` proven by the two block branches. If any resident sweep has a strictly lower height than the candidate, decline the replacement and do not relay the candidate, even at a higher fee.
3. Otherwise apply ordinary replacement policy. An earlier anchor arriving second does not bypass signaling, fee, descendant or resource checks. Equal heights and retries under the same digest, including stateless fee bumps, receive ordinary treatment.

On a tip change, recheck anchor inclusion, maturity and input availability before applying the preference. Remove invalid entries under the usual reorganization rules. The preference ends when a sweep leaves the mempool. It requires no persistent claim index, extra witness bytes or commitment deadline.

**Example.** Two valid sweeps spend the same coin using different bindings at heights 180 and 211. A node holding the height-180 sweep declines a replacement anchored at 211. A node that saw only the height-211 sweep may relay it. Both nodes must accept an otherwise valid block containing the latter sweep, even if the earlier one was waiting locally.

## One stateful SHRINCS authorization per batch

### Security objective

A holder may want to publish a commitment before selecting a new custodian or completing a recovery test. Under [proposal #14](https://github.com/dogecoin/dips/pull/14/files), an eligible claim fixes the destination. Under DMB the holder commits to a **migration key** and later approves an exact payment. An offline signer can verify the recovered destination and the actual fee before authorizing the sweep, provided it has authenticated previous outputs. The publisher needs only the DMBU record.

Four distinct mechanisms contribute to this design.

| Mechanism | Benefit | Limit |
|---|---|---|
| Header proof and mature binding | Nodes verify the supplied proof against existing ancestors. They do not maintain a first-claim registry or a disclosure history. | Wallets retain proof data. Another mature binding can coexist. |
| MuSig2 approval | Binds the exact key set and migration authority before publication. | Classical security, coordinated signing and a private backup of S are required. |
| Full-transaction authorization | The signer approves a specific set of inputs, payment scripts, amounts and fee. Nodes need no claim-specific destination matching or fee allowance formula. | Other signature schemes could authorize the same message. The signer must check amounts and outputs. |
| SHRINCS with one stateful position per batch | A signer can permanently close the stateful path after one reservation and still authorize recovery with the same public key. No new commitment or delay is needed solely to change signing mode. | The signer must protect the reservation against rollback. The stateless path remains usable by whoever controls the key. |

### Wallet policy

This profile changes no consensus fields. A SHRINCS public key supports many signatures. The single-use object is the stateful signing position. A node cannot infer from the blockchain whether a signer previously used that position offline.

**Provisional wallet target by weight: 512 distinct addresses per commitment.** Check the calibrated joint verification budget before using this target. This is a wallet planning choice. Consensus sets no fixed address count. Before publishing, size the entire sweep with a stateless signature, including all coins under repeated keys and all intended outputs. Reduce the batch if necessary or if key availability is uncertain. One unavailable key can block the whole batch. See [capacity and comparison](#batch-capacity-and-publication-cost).

1. **Prepare a batch.** Assign a fresh, independently controlled migration key to one intended sweep. Bind only that batch’s legacy keys to it. Back up S with the batch metadata before publication and verify restoration. A seed alone may not reproduce S. Signing again generally changes C and requires a new publication and delay. Never use the migration key for destination custody or ordinary payments. Check that the signer can recover the migration key and that the destination wallet independently reproduces the intended address. One key per batch limits the scope of an isolated migration-key compromise. A shared compromised seed or signing device defeats that isolation.
2. **Check recovery capacity before disclosure.** Verify the anchor, actual input amounts, full output list, fee, and the remaining confirmation window. Allow room and fees for a stateless replacement. Plan separate commitments with distinct first coins for independent sweeps. Before publication and again before disclosure, verify access to all required keys and an eligible coin for each. Inventory all coins under each key. A confirmed sweep consumes the commitment even if it leaves a coin under a represented key behind.
3. **Reserve before signing.** Use position zero only for a provably fresh key. All devices must share one atomic, durable, rollback-resistant record bound to that key. Transition from AVAILABLE to CLOSED before the signer runs. Only the successful caller may use position zero, once. If freshness or storage integrity is uncertain, disable future stateful signing for that key and use stateless signing with a verified key or stop. Stateless fallback does not repair prior position reuse or key compromise. Restoring an old backup must never recreate AVAILABLE.
4. **Handle retries.** Cache the signed transaction securely. Rebroadcast identical bytes without signing again. After a crash, cancellation, changed fee, changed output or changed proof, keep the reservation closed. For a new authorization, verify the complete payment again and sign statelessly. Recreate the legacy signatures when their signed transaction changes.
5. **Retire the batch.** After the wallet’s confirmation policy is satisfied, mark the batch complete and retire the legacy keys from active use. Keep recovery material available through the wallet’s reorganization policy. A reorganization never resets a signing position. If the commitment is re-mined, rebuild the proof and recheck maturity. If the required coin disappears or changes creation height, the old binding cannot authorize a different coin. A new commitment and delay may be unsafe after disclosure.

The two states describe a logical decision per key. Implementations still need authenticated storage, key identity, crash consistency and coordination across devices. Wallets without those facilities should use stateless signing from the outset. See the [SHRINCS state-management guidance](https://github.com/SHRINCS/shrincs-bip/blob/main/docs/state.md).

### Example and safety boundary

A wallet commits to a dedicated migration key before choosing between two custodians. It later verifies custodian B’s address and signs a sweep to B. Changing the destination or increasing the fee invalidates that authorization for the modified payment. If the wallet needs a new fee, it can sign a new digest statelessly under the same mature binding while the required coin remains unspent and first. The commitment and key remain unchanged.

**A replacement cannot revoke the original signature.** Both conflicting transactions may be individually valid. Ordinary UTXO rules prevent both from confirming on the same chain when they share an input. Relay and mining of a replacement depend on policy. The wallet must assume any previously released transaction can still confirm. A retry cannot restart the disclosure window.

This policy does not enforce a single lifetime spend per key, prove key erasure, prevent censorship or protect omitted coins. Enforcing a global used-position registry would add consensus state and still miss signatures that never reached the chain. DMB does not introduce such a registry.

## Stateful signature savings

The same public key and transaction format support both SHRINCS modes. After the fixed 64-byte S, the first SHRINCS signature byte determines the signature length and verification path. No separate DMB flag is needed.

| Prototype indicator | Signature | DMS2 item with a 539-byte proof |
|---|---:|---:|
| 254 · stateful, depth 1 | 548 B | 1,203 B |
| 253 · stateful, depth 2 | 564 B | 1,219 B |
| 255 · stateless | 5,777 B | 6,432 B |

The 16-address example below uses a 12-byte anchor, a 141-byte stripped transaction with a one-byte length prefix and a 385-byte block branch. The proof is identical in size for one or sixteen keys with this publication and anchor. The item includes the four-byte prefix, 48-byte public key and 64-byte S. The depth-1 signature saves 5,229 bytes compared with stateless signing.

For 16 inputs, the marker, flag, item count, item length and 15 empty witness counts add 21 bytes outside the item. The three examples add 1,224, 1,240 and 6,453 weight units respectively (306, 310 and 1,614 additional vB at ordinary weight pricing). The [verification budget](#verification-budget) applies separately from weight and fee policy.

Stateless recovery leaves **2,299 bytes for the proof** within the 8,192-byte item limit. Check the actual stripped publication length, its CompactSize prefix and the block depth. Splitting the key set alone does not shrink this proof. Legacy inputs still increase transaction weight, verification work and fees.

## Comparison with proposal #14 and limitations

**Assessment.** DMB simplifies persistent node state and lets the owner approve the final payment. Proposal #14 provides stronger continuity for an eligible claim during a long confirmation delay. DMB prevents new exact P2PKH deposits at enforcement. DMB requires coordinated signing before publication, key aggregation and two additional signature checks per sweep. Neither design is simpler or safer in every respect.

The qualitative comparison uses [proposal #14 at ec8cfeb](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki) ([PR discussion](https://github.com/dogecoin/dips/pull/14)). Both are drafts. The benefits of a fixed destination depend on the owner having an eligible claim.

| Question | Proposal #14 | DMB |
|---|---|---|
| Which outputs are covered? | P2PKH and P2SH, subject to disclosure rules and exemptions. | Exact P2PKH only. After activation, a transaction spending any P2PKH output must use P2PKH inputs exclusively. |
| What goes on chain first? | One 80-byte claim payload per key or redeem script, in an 83-byte script. | A 36-byte payload in a 38-byte script can commit to a batch of keys. The commitment must leave the required coin unspent. |
| Who funds the first publication? | [Hidden, unclaimed coins alone cannot fund it after activation](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki#L108). The fee allowance applies to the later spend. | A wallet with only P2PKH coins and no mature binding needs help to publish unless it mines the block itself. No prior P2MR balance is required of the owner. |
| Can an existing payment or coinbase carry the record? | The [claim format](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki#L37) allows a publisher to add a 92-byte output per claim. | A [47-byte output](#incremental-publication-cost) covers the batch. The complete stripped carrier must fit the later proof. |
| Can the same commitment authorize later sweeps? | An eligible claim continues to govern matching outputs. | One confirmed sweep consumes the required first coin. Independent sweeps need distinct commitments. |
| How many addresses fit one sweep by weight? | Up to 675 in the single-output example. Each key needs its own claim. | Up to 663 with stateless recovery under one commitment. Wallets should start at 512 and check the actual inputs and outputs. See [assumptions](#batch-capacity-and-publication-cost). |
| Can a sweep omit a committed key? | Claims apply independently. A holder can spend a subset of eligible coins subject to the claim rules. | Every distinct committed key must appear. The node sorts and deduplicates the original scriptSig key bytes. One 64-byte joint signature covers the list. Other coins under a represented key may be omitted. |
| What must nodes remember? | Claim order and on-chain disclosures, with reorganization handling. | Existing headers and spent outputs suffice. Wallets retain S, the commitment transaction and its block Merkle branch. |
| How is authorization selected? | The first eligible claim determines the destination. | The spender opens a mature record with its MuSig2 signature and authorizes payment with SHRINCS. Multiple bindings can coexist. |
| When are payments and fees set? | The claim fixes the destination. Consensus limits the fee allowance. | The wallet chooses both at spend time. Changing either requires fresh signatures. |
| Can a holder change custodians after committing? | A qualifying claim continues to direct funds to its committed script. | Select a verified destination at signing time. An already signed payment cannot be revoked. |
| What state must a signer protect? | No additional rescue signature or stateful signing position is required. | One irreversible reservation per fresh batch key under the recommended profile, or stateless signing throughout. |
| How does recovery work? | Rebuild the spend to the claimed destination within the allowance. | Stateless retries require the original S, the verified migration key, every committed legacy key, a valid proof and the same unspent first coin. Recheck size and fees. |
| What does signature verification cost? | The sweep adds no PQ check. Separately funded claims add funding signatures per publication. | Each sweep adds KeyAgg, one BIP 340 check and one SHRINCS check. A shared commitment can reduce funding checks across keys. See [the 16-address example](#signature-verification-overhead). |
| How long must the owner wait? | At least N blocks after the claim. The draft leaves N open. | [1,440 blocks on mainnet, 144 on testnet and 10 on regtest](#commitment-delay). An already mature commitment needs no further delay at enforcement. |
| What does the delay protect? | The [depth rationale](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki#L88) focuses on reorganizations that could displace an earlier eligible claim. | Depth protects the anchor against shallow reorganizations and buys time for confirmation after disclosure. Even on a stable chain, a later binding can mature. |
| Who enforces priority? | Consensus checks the spend against the first eligible claim for the key or script, independently of local relay history. | [Optional relay policy](#older-commitment-preference) protects an earlier binding already in a node’s mempool. Consensus gives neither binding priority. |
| What if confirmation is delayed? | A qualifying earlier claim keeps its priority on the same chain. | After disclosure a competing binding can mature after DELAY. A miner can confirm it even if other nodes prefer the earlier sweep. |
| Can a transaction create new P2PKH outputs? | No general prohibition. The claim rule checks rescued inputs and their destinations. | From enforcement, reject exact P2PKH outputs in every transaction, including change and the Dogecoin coinbase. |
| What happens to later deposits? | An eligible claim can continue to govern later deposits under the same key or script. | New exact P2PKH deposits cannot confirm. Existing coins remain eligible for migration indefinitely, subject to the spend rules. |
| What if a key was already public? | Disclosure rules can exclude the output from rescue. | No secrecy is restored. Advance approval can still help if the owner can sign before anyone else obtains signing access. |
| What if a public key leaks off chain, for example through an xpub? | [Knowledge of the public key](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki#L96-L108) can suffice to claim first and fix a rival destination. Spending still requires a legacy signature. | Public data alone does not authorize a usable competing record under the classical assumptions. An insider with signing access may still prepare one. |
| What if an adversary gains signing power later? | An earlier eligible claim still constrains the destination. | A newly published rival record must wait the delay. Once mature it can compete. No first-record guarantee exists. |
| Deployment dependency | References #12 and needs claim and disclosure tracking. | Requires the first DIP’s P2PKH witness reservation and a second activation decision. |
| Validation evidence | The authors describe regtest coverage including claims, disclosure, races and reorganizations. We did not rerun their suite. | Signed [canonical-list fixtures](#verification-benchmarks). The earlier ConnectBlock tests predate MuSig2. New integrated and mixed-node tests remain open. |

**Disclosure timing in #14.** The claim-index section compares the claim height with the first indexed disclosure, including some non-spend pushes. The abstract and rationale distinguish prior publication from first spend and apply an N-block lead to the latter. For example, if a key appears in an unrelated push one block after the claim and N is greater than one, the two readings can disagree. The rationale and reported leak test preserve the earlier claim in this case. The table leaves this edge case unresolved. DMB avoids classifying disclosures, so its mandatory rule also burdens already exposed keys without restoring their secrecy.

### Signature verification overhead

**Sweep alone.** Both proposals verify one legacy signature per P2PKH input. DMB also reconstructs the signer list, aggregates the keys, verifies S once and checks one SHRINCS signature. #14 has no corresponding joint authorization. Claim indexing and proof processing have different costs.

**Matched publication costs after enforcement.** For both proposals, assume P2MR is active and each independent publication spends one native [policy B](DIP-P2MR.md#single-leaf-commitment) sponsor input and returns P2MR change. This is a comparison assumption, not a requirement of #14. The owner and sponsor use independent keys. The 239-byte legacy publication with P2PKH change is a preparation-only example. It cannot be mined after DMB enforcement.

| One publication | Stripped bytes | With stateful sponsor | With stateless sponsor |
|---|---:|---:|---:|
| DMB batch commitment | 141 | 302 vB | 1,610 vB |
| #14 single claim | 186 | 347 vB | 1,655 vB |

Both have 10 bytes of transaction framing, a 41-byte input and 43 bytes of change. The data output adds 47 bytes for DMB or 92 for each #14 claim. With no annex, the sponsor witness adds 96 bytes of framing, key and policy data plus the signature (548 or 5,777 bytes). Count the witness in publication weight. Only the stripped transaction enters the DMB proof.

**Complete migration of 16 addresses.** The following dedicated-publication example uses a stateful sponsor for both proposals. DMB row labels refer to the sweep signature alone. Assume one confirmed 148-byte input per distinct hidden compressed key, one common eligible 34-byte destination script, sufficient fee allowance and ordinary witness weight pricing.

| Migration | Publications + sweeps | Publication vB | Sweep vB | Total vB | ECDSA + SHRINCS + joint checks |
|---|---:|---:|---:|---:|---:|
| #14, separate claims | 16 + 1 | 5,552 | 2,421 | 7,973 | 16 + 16 + 0 |
| DMB, stateful | 1 + 1 | 302 | 2,727 | 3,029 | 16 + 2 + 1 |
| DMB, stateless | 1 + 1 | 302 | 4,035 | 4,337 | 16 + 2 + 1 |
| #14, bundled claims | 1 + 1 | 1,727 | 2,421 | 4,148 | 16 + 1 + 0 |

**Funding matters.** Stateful DMB uses 62.0% fewer vB than separately funded claims. Bundling reduces #14 to one sponsor check and makes it smaller than the stateless DMB route. Bundling assumes a miner accepts multiple data outputs despite [Dogecoin relay policy](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.cpp#L116). The figures model serialized sizes and checks, not fees or matched end-to-end timings.

**Recovery with one commitment.** A 539-byte proof gives a 1,203-byte stateful item or a 6,432-byte stateless item with 1,760 bytes to spare. A retry needs the original S, the same first coin, the complete key set and fresh payment signatures. No second publication is required.

### Incremental publication cost

When a payment or Dogecoin coinbase would already exist, count only the bytes added to that transaction plus the entire later sweep. The dedicated-publication tables instead count the full sponsor transaction. Neither measure includes off-chain charges.

| Record | Payload | Script | Added output | Added weight |
|---|---:|---:|---:|---:|
| DMB, one batch | 36 B | 38 B | 47 vB | 188 WU |
| #14, one claim | 80 B | 83 B | 92 vB | 368 WU |

Each output includes an eight-byte amount and one byte of script length. Assume unchanged output-count prefix width, input sizes and witness lengths. Crossing a CompactSize threshold or adding funding inputs costs more. The comparison assumes one free data-output slot per ordinary payment. Current relay policy restricts multiple data outputs in an ordinary transaction. Coinbase construction is separate from relay.

**Proof cost.** Only DMB carries the stripped publication in the sweep. For a 12-level transaction branch the proof takes `12 + CompactSizeLength(L) + L + 385` bytes, where L is the final stripped carrier length. With a 2,299-byte stateless proof budget, L can be at most **1,899 bytes** at that depth. Large pool payout transactions may exceed this limit.

| Example carrier | Before record, stripped | After record, stripped | DMB proof | Stateful item | Stateless item |
|---|---:|---:|---:|---:|---:|
| Native P2MR payment with two P2MR outputs | 137 B | 184 B | 582 B | 1,246 B | 6,475 B |
| Dogecoin coinbase with one P2MR payout and a witness commitment | 146 B | 193 B | 591 B | 1,255 B | 6,484 B |

**Incremental migration size in vB.** Each DMB column adds one record to the indicated carrier. The #14 column adds one claim per key across existing carriers, with no new funding inputs or output-count prefix expansion. It assumes sufficient willing publishers. The sweep assumptions match the dedicated examples.

| Addresses | #14, shared carriers | DMB payment, stateful | DMB payment, stateless | DMB coinbase, stateful | DMB coinbase, stateless |
|---:|---:|---:|---:|---:|---:|
| 16 | 3,893 | 2,785 | 4,092 | 2,787 | 4,095 |
| 512 | 122,935 | 76,319 | 77,626 | 76,321 | 77,629 |
| 663 | 159,175 | 98,705 | 100,012 | 98,707 | 100,014 |

For 16 addresses, #14 costs less than either stateless DMB route in this model. At 512 and 663 addresses the single batch record offsets the larger DMB sweep. The combined vB totals span two transactions. Sharing an existing carrier adds no signature check for publication under these assumptions. DMB still requires KeyAgg and both signatures. The estimates use Core transaction sizes and a 64-byte witness increment.

### Batch capacity and publication cost

**663 addresses fit by weight alone with stateless recovery** under the dedicated 16-address example’s assumptions. Each address contributes one confirmed 148-byte input, including a compressed public key and a 71-byte DER signature plus its sighash byte. The sweep creates one 43-byte serialized P2MR output. The 141-byte stripped publication and 12-level block branch keep the stateless item at 6,432 bytes regardless of the number of keys.

For 253 through 65,535 inputs, the input count takes three bytes. The stripped transaction occupies `55 + 148n` bytes. Witness serialization adds two marker and flag bytes, one stack count per input, a three-byte item length and the item itself. The [standard transaction weight limit](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.h#L34) [rejects equality](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.cpp#L72).

```text
weight = 4 × (55 + 148n) + n + 5 + item_bytes
       = 225 + 593n + item_bytes
stateless input limit = floor((399,999 − 225 − 6,432) / 593) = 663
```

| Addresses | Stateless sweep weight | Sweep vB | Weight policy result |
|---:|---:|---:|---|
| 512 | 310,273 WU | 77,569 | Provisional target with 22.4% headroom |
| 663 | 399,816 WU | 99,954 | Fits with 183 usable WU remaining |
| 664 | 400,409 WU | 100,103 | Exceeds the limit |

At 663 inputs, a second P2MR output raises the weight to 399,988 WU, still below the limit. Reserving the full 8,192-byte item allows 660 inputs with one output. A stateful signature alone allows 672, but a stateless replacement at that size would fail the weight check. Every additional UTXO costs another input even when the key repeats.

**Comparison with #14.** Using the same dedicated stateful sponsor and proposal revision as the 16-address benchmark, #14 fits 675 inputs by sweep weight alone because it carries no DMB witness. Its publication cost grows with the key count. The bundled rows assume a miner accepts multiple claim outputs despite the relay restriction. Each total sums separately confirmed transactions. The weight limit applies to each transaction individually.

| Addresses | Migration | Publications + sweeps | Publication vB | Sweep vB | Total vB | ECDSA + SHRINCS + joint checks |
|---:|---|---:|---:|---:|---:|---:|
| 512 | #14, separate claims | 512 + 1 | 177,664 | 75,831 | 253,495 | 512 + 512 + 0 |
| 512 | #14, bundled claims | 1 + 1 | 47,361 | 75,831 | 123,192 | 512 + 1 + 0 |
| 512 | DMB, stateful | 1 + 1 | 302 | 76,261 | 76,563 | 512 + 2 + 1 |
| 512 | DMB, stateless | 1 + 1 | 302 | 77,569 | 77,871 | 512 + 2 + 1 |
| 663 | #14, separate claims | 663 + 1 | 230,061 | 98,179 | 328,240 | 663 + 663 + 0 |
| 663 | #14, bundled claims | 1 + 1 | 61,253 | 98,179 | 159,432 | 663 + 1 + 0 |
| 663 | DMB, stateful | 1 + 1 | 302 | 98,647 | 98,949 | 663 + 2 + 1 |
| 663 | DMB, stateless | 1 + 1 | 302 | 99,954 | 100,256 | 663 + 2 + 1 |

**Scope.** Core `13ab626ec` serialized the transaction shapes. The 663- and 664-input tests also verified distinct ECDSA signatures over legacy transaction digests. In those capacity tests the witness contents were size placeholders. The separate [verification benchmarks](#verification-benchmarks) use signed fixtures. These estimates assume both deployments, updated relay rules and unchanged weight policy. Unmodified Core rejects the proposed P2MR output and legacy witness. Final validation budgets, actual signature lengths, proof size and wallet policy may change the usable batch size. The measurements establish neither current network acceptance nor a consensus maximum.

### What the UTXO binding changes

Ordinary double-spend checks already prevent two transactions from consuming the same coin. The SHRINCS digest already prevents changing the signed input list without a fresh authorization. The extra rule forces **all valid openings of one commitment to share an input**, even when the signer creates a new authorization. Without this rule, two separately signed sweeps of disjoint coins under the same legacy key could rely on the same mature record.

| Scenario | Effect of binding the first coin |
|---|---|
| A sweep confirms | The commitment cannot authorize any further sweep on that history, including a newly signed spend of other coins. No spent-commitment database is needed. |
| A commitment is copied or published again | The copy requires the same coin. Republishing the digest cannot restore eligibility after consumption. |
| A fee adjustment is needed | Keep the same first coin and S. Re-sign the payment. Only one conflict can confirm. The earlier signature remains valid for the earlier transaction. |
| A distinct key is missing or added | The reconstructed digest fails. A fresh signature cannot authorize a different key set under that commitment. |
| A coin is omitted under a represented key | The sweep can still confirm if it spends the required first coin. Any remaining coin needs another eligible commitment. |
| A wallet spends the first coin early or shares it between batches | Every commitment relying on that coin becomes unusable on the active chain. Wallets should reserve the coin against unrelated spends. |
| The transaction creating the required first coin is re-mined at another height | The old digest no longer matches. A fresh commitment and delay may be needed. A reorganization that merely undoes the sweep may instead restore the original coin. |
| A different binding exists | An independent commitment using another coin can remain eligible. The rule gives no exclusivity to a key, signing position or destination. |
| The owner is censored after disclosure | The original coin remains unspent. A rival binding may mature. The UTXO rule gives the owner no priority. |

**Example.** Alice has two outputs worth 60 and 40 DOGE under the same public key. She binds the batch to the 60 DOGE output. A sweep spending only that output can pass every consensus check. The remaining 40 DOGE still exist, but Alice cannot reuse the commitment and the key is now public. Under #14, an eligible claim continues to govern both outputs. For DMB, inventory all outputs and check the size of a stateless retry before the first disclosure.

**Engineering judgment.** Retain the binding when the desired policy is one confirmed sweep per commitment. Its marginal cost is 40 bytes in M and a check of existing coin metadata. Its principal cost is the loss of flexibility in coin selection and recovery. The index savings come from header-based proofs, independently of this added rule. No matched end-to-end benchmark establishes lower total validation cost.

## Verification benchmarks

### Canonical list and joint verification

Local macOS arm64 tests used Apple Clang `-O3`, Dogecoin Core `13ab626ec` for serialization and script verification, experimental SHRINCS `a932417e9` and [libsecp256k1 v0.6.0](https://github.com/bitcoin-core/secp256k1/releases/tag/v0.6.0) for MuSig2. The bundled Dogecoin library lacks MuSig2. Its optional Schnorr verifier separately accepted the four final signatures under supplied aggregate keys. This does not test KeyAgg in stock Core.

| Distinct keys | Earlier key tree (µs) | Canonical M (µs) | KeyAgg + BIP 340 median (ms) | Stateless WU |
|---:|---:|---:|---:|---:|
| 1 | 3.29 | 2.75 | 0.051 | 7,242 |
| 16 | 62.67 | 10.92 | 0.623 | 16,137 |
| 512 | 944.00 | 103.63 | 12.244 | 310,273 |
| 663 | 1,191.79 | 129.00 | 15.978 | 399,816 |

The paired binding measurements use 101 samples after five warm-ups, including sorting and deduplication. KeyAgg timing uses 21 samples after two warm-ups, including point parsing and final signature verification. It excludes signer-list preparation, the binding, legacy scripts and SHRINCS. At 512 keys the new binding saves about 0.84 ms, while joint verification adds about 12.24 ms. Removing the internal tree saves no witness bytes because it was reconstructed locally.

Each profile reused one S for the initial payment, a fee change and a destination change. All 3,576 legacy script checks passed. Changing PQKey, the first coin, birth or the signature failed the corresponding digest or verification check. Repeating or permuting the key list preserved M. Replacing a compressed encoding with its uncompressed equivalent changed M while retaining the same signer list. The 512-input run also verified one stateful and two stateless SHRINCS payments and rejected signatures against other payment digests. The remaining PQ keys and the weight payloads were serialization fixtures.

### Budget and capacity

For one 43-byte output and a 539-byte proof, `L = 41n + 84` for the input counts below. The final column is the maximum additional charge available under the 40,000-unit transaction limit.

| Inputs | SHRINCS mode | WU | Units before J(n) | Available for J(n) |
|---:|---|---:|---:|---:|
| 512 | Stateful | 305,044 | 21,704 | 18,296 |
| 512 | Stateless | 310,273 | 22,254 | 17,746 |
| 663 | Stateful | 394,587 | 36,002 | 3,998 |
| 663 | Stateless | 399,816 | 36,552 | 3,448 |

For example, six units per input alone would exceed the 663-input stateless allowance. This is a sensitivity check, not a proposed price. Both weight and the calibrated verification budget must pass.

### ConnectBlock benchmarks

The [previous mixed-block measurements](https://github.com/skardas/dips/blob/bdcdc21ac565dd4a6304103310fb95e659adfc49/DIP-DMB.md#connectblock-benchmarks) used the earlier key tree without S, KeyAgg or the block-wide precheck. The 901.80 ms highest valid median belongs to that experiment only. Its 3,999,886 WU block with ten 663-input sweeps and thirteen stateful policy D spends would now weigh 4,000,526 WU. It must fail the weight check. Rebuild the workloads with the new witness and calibrated J(n) before measuring integrated performance. No current ConnectBlock timings or worst-case bound are claimed.

## Implementation and acceptance tests

Neither Dogecoin checkout `13ab626ec` nor the SegWit prototype `a932417e9` enforces DMB. A local fixture exercised real ECDSA and both SHRINCS modes against a synthetic anchor with an illustrative digest. It does not establish block acceptance. Review the proposed network delays against measured inclusion and reorganization scenarios before deployment. Freeze verification budgets, digest encoding and signature vectors before deployment.

At `H_D − 1` and `H_D`, test P2PKH payments, change, zero-value outputs, coinbase rewards and blocks without any legacy spend. Test a pre-enforcement anchor with legacy change, a later P2MR-sponsored commitment, a dormant coin first registered well after enforcement, and an activation reorganization. Verify the exact template boundary and leave AuxPoW parent outputs outside the test.

Test a payment carrying a commitment and a Dogecoin coinbase carrying both the DMBU output and the witness commitment. Verify position zero with a nonzero output index, reject a wrong position, wrong output or parent-chain-only record, and test reorganization of the publication block. At depth 12 check stripped lengths 1,899 and 1,964 against the stateless item limit. Check that a carrier consuming the required first coin cannot authorize a sweep.

Test the hashing formula against Core serialization at input and output count boundaries, repeated keys, changed output lengths and both signing modes. Reject unsupported hash-type flags and arithmetic overflow. Test exact and over-limit totals, including mixed native P2MR and DMB blocks, cache hits, candidate block resets and reorganizations. Check that the 512- and 663-input fixtures fit the proposed limits. After calibration construct a mixed block whose last transaction crosses 400,000 units. Require zero queued jobs and zero signature checks. At exactly 400,000 require all checks, including rejection of a corrupted final signature. Include repeated keys to test the conservative input charge.

Consensus tests must reject a substituted first outpoint even under the same public key, an incorrect creation height, a coin created at or after h, a record without S and a second spend through a copied commitment. Check two conflicts in one block, conflicts across blocks, restoration after disconnect and two independent commitments using different coins. Test both signing modes against the same outer digest.

Test identical M for input permutations with the first coin fixed and for repeated keys. Include singleton and multi-key groups, CompactSize boundaries, compressed and uncompressed representations of one point, missing and additional distinct keys, and omitted non-first coins under a repeated key. Verify the aggregate key from the normalized signer list independently. Reject wrong network, wrong R, invalid points, failed KeyAgg, swapped authorizations, missing or extra signature bytes and trailing data. Test both SHRINCS modes with the same S. Recheck the proof and payment digest after changing the carrier.

Relay tests must cover both arrival orders, a higher-fee later binding, equal heights, same-digest stateless retries, and a candidate conflicting with several batches through non-first inputs. Test eviction, restart and a reorganization invalidating the older anchor. With the preference enabled and disabled, verify identical block acceptance and UTXO sets when the later binding confirms first.

Wallet tests must cover lost S, fresh MuSig2 nonces on aborted sessions, restoration of S, concurrent reservation attempts, failure between reservation and signing, stale backups, stateless recovery under the original commitment, different migration and custody keys, a modified destination, a changed fee and both sides of the 2,299-byte recovery bound. Check that the original authorization remains valid for its original digest after a replacement.

For each network, test rejection at `h + DELAY − 1` and eligibility at `h + DELAY` with enforcement already active. Check next-block mempool admission, a commitment mature before enforcement, a rival publication at first disclosure and a stateless retry under the same anchor. Re-mine the commitment at a later height and verify that maturity moves with it.

Test the block immediately before and at each activation. Cover an absent proof, a malformed reserved item, wrong anchors, missing keys, extra siblings, altered outputs, repeated keys, mixed inputs and the 8,192-byte boundary. Test a reorganization removing the anchor and one crossing each deployment. Compare chain tips and UTXO sets across legacy, P2MR-only and DMB nodes.

## Related work

[DropKick](https://conduition.io/bitcoin/dropkick/) describes header-anchored commitments, batching and delayed disclosure. [BIP 327](https://bips.dev/327/) specifies MuSig2 signing and key aggregation. [BIP 340](https://bips.dev/340/) specifies signature verification. DMB applies the delayed disclosure design to Dogecoin’s reserved witness field and policy B commitment.
