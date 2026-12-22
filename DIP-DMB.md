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

## What changes?

Doge Migration Bind (DMB) lets a holder of old P2PKH coins approve a migration key before revealing the old public keys on chain. A **commitment** is a short public record of that approval. A **sweep** is the later transaction that spends the coins.

Once DMB activates, every P2PKH spend must use this process. New P2PKH outputs are forbidden. **There is no deadline to move existing coins.** DMB needs a separate activation after [SegWit and P2MR](DIP-P2MR.md).

## Example with two old addresses

Alice has 60 DOGE at one address and 40 DOGE at another. Each address has one unspent output. She wants to move both to a new policy D address.

| Step | What Alice does | What goes on chain |
|---|---|---|
| Prepare | Choose the 60 DOGE coin as input zero. Generate a fresh SHRINCS migration key. Use both old keys to make one MuSig2 signature. Save it. | Nothing yet |
| Publish | Give a miner the 36-byte record. The miner includes it at mainnet height 100,000. | One commitment output |
| Wait | Save the transaction and the proof that it was in the block. Keep the old keys private. | Both old coins remain unspent |
| Sweep | Assuming DMB is active, broadcast for block 101,440 or later. | Two inputs, one payment of 99.90 DOGE and a 0.10 DOGE fee |

The fee is illustrative. The miner may charge separately for publication.

```text
60 DOGE   input 0   old signature + public key    witness with proof and signatures
40 DOGE   input 1   old signature + public key    empty witness
          output    99.90 DOGE to Alice's new policy D address
          fee        0.10 DOGE
```

**What if the fee changes?** Alice can pay 99.80 DOGE to the same address and offer 0.20 DOGE as the fee. She keeps the original commitment, proof and MuSig2 signature. She signs the new payment with SHRINCS and both old keys. She can also change the destination. Normal replacement rules still apply.

**Why two new keys for policy D?** The migration key approves the move. The new address in this example has its own SHRINCS and Falcon keys. Alice needs both when she later spends the 99.90 DOGE.

## Activation and delay

Let `H_P` be the first P2MR block and `H_D` the first DMB block. Neither height is set. Require `H_D > H_P` and an active prerequisite on the candidate parent's chain.

- **Before enforcement**, allow at least one delay period for preparation. P2PKH payments still work. Wallets may publish records. Move receiving, change and mining payouts to new addresses. Review refunds and pre-signed transactions.
- **From enforcement**, reject every new exact P2PKH output, even zero-value outputs, change and Dogecoin coinbase rewards. Match only `76 a9 14 <20 bytes> 88 ac`. This rule also applies to transactions without P2PKH inputs. It excludes the AuxPoW parent coinbase and historical transactions in proofs.
- **For every candidate block**, check activation, input coins and proofs on its own branch. Mempools and miners use the rules for the next block on the selected branch. See [automatic mempool checks](#automatic-mempool-checks).

| Network | DELAY (blocks) | Rationale |
|---|---:|---|
| Mainnet | 1,440 | About one day at Dogecoin’s [60-second target spacing](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/chainparams.cpp#L90) |
| Testnet | 144 | About 2 hours 24 minutes at target spacing for public integration tests |
| Regtest | 10 | Short, reproducible maturity and reorganization tests |

A record in block `h` first qualifies at `max(H_D, h + DELAY)`. Use block heights. Records can be published at any time after activation and never expire. A retry with the same mature record needs no new wait.

Waiting gives the record time to survive shallow reorganizations. If a rival first publishes at 101,440, its earliest mainnet sweep is at 102,880. Earlier exposure can shorten that window. **Consensus gives no priority to the first record.**

## How to publish

Back up the exact joint signature `S` and check that you can restore it. A seed alone may produce a different signature. Give the publisher only `"DMBU" || C`. Leave the first coin unspent. Use a zero-value output where possible.

| Route | How to publish |
|---|---|
| Dedicated transaction | A publisher spends an independent coin, for example a P2MR input with P2MR change. |
| Existing transaction | Add the record while constructing an unrelated payment, before signing its outputs. Leave the first coin unspent and avoid revealing any batch key. Check fees, weight and relay policy again. |
| Dogecoin coinbase | A cooperating miner includes a separate output alongside the payout and any required witness commitment. Use transaction position zero and the actual output index. An AuxPoW parent-chain record does not qualify. |

The extra output takes 47 bytes if the output count prefix stays the same. A miner need not spend the reward, so coinbase maturity adds no delay. Keep the Dogecoin witness commitment separate.

A wallet needs no prior P2MR balance. After enforcement, a holder with only P2PKH coins and no mature record needs another publisher or must mine the record. The future sweep cannot fund an earlier transaction.

## Sweep format

If any spent output matches the exact P2PKH script, **all inputs must spend that script type**. Detect this from the spent outputs even if the witness is missing. Each scriptSig has exactly two pushes. The ECDSA signature must end in `01` (SIGHASH_ALL).

```text
vin[0..n)    P2PKH    scriptSig = <ECDSA_ALL> <pk>
vin[0]       witness = [ "DMS2" || PQKey || proof || S || SHRINCS_signature ]
vin[1..n)    witness = []
vout[0..m)   payments
```

Only input zero carries a witness. Require one item of at most 8,192 bytes including the prefix. No companion input is needed. `PQKey` is the 48-byte SHRINCS public key. Reject extra items and trailing bytes. All ordinary validation rules still apply.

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

A sweep can use compressed keys (33 bytes), uncompressed keys (65 bytes) or both. Keep the original bytes for each P2PKH check and for the commitment. Only the MuSig2 signer list uses compressed points throughout.

1. Read the public key bytes from every scriptSig. Sort in unsigned byte order and remove exact duplicates. This gives `K`. Keep the transaction inputs in their original order.
2. Compute `M` using the full list. The first coin must be the one named by `A`. Read its creation height `birth` from the unspent coin. Require `0 ≤ birth < h`.
3. For the signer list, parse each key under legacy secp256k1 rules. Compress each point to 33 bytes, sort again and remove duplicates. Apply untweaked [BIP 327 KeyAgg](https://bips.dev/327/) even for one key. Reject invalid keys or aggregation failure.
4. Verify the 64-byte `S` over the raw 32 bytes of `M` with the aggregate x-only key using [BIP 340](https://bips.dev/340/). Every signer should check the network, root, keys, first coin and height. Always use fresh MuSig2 nonces, including after a failed session.

**Example.** Inputs with keys A, B, B give the list A, B if A sorts first. Alice may omit the last B coin. She cannot omit both B coins or replace the first coin. Two encodings of the same point count twice in the byte list but only once in the signer list.

### Single-use commitment

The record commits to both `M` and `S`. A signature created later cannot complete an unsigned record. Every opening spends the same first coin. Normal unspent output checks prevent a second confirmed sweep on the same chain. Copying the record does not restore the coin. A reorganization can undo the spend.

This rule needs no new permanent index. It cannot prevent a wallet from reusing a signing position offline.

## Proof and signing order

1. **Build the proof.** Serialize the anchor, length-prefixed Tx_C and block branch. Reconstruct the exact key set from the planned inputs, verify the saved S and compare C with the anchored record before signing. Use the same proof format in both signing modes.
2. **Sign with SHRINCS.** The proposed message uses the tag `DogePQ/DMB2/Authorize`. It covers the chain’s genesis hash, transaction version, locktime, ordered inputs (outpoint, amount, previous scriptPubKey and sequence), ordered payment outputs, and `"DMS2" || PQKey || proof || S`. Lists use CompactSize counts. Variable-length fields carry length prefixes. The message excludes the scriptSigs and the SHRINCS signature itself.
3. **Sign the legacy inputs.** Insert the SHRINCS signature into the first input’s witness, then sign each legacy input with ECDSA using `SIGHASH_ALL`. Changing the fee or a destination requires fresh SHRINCS and legacy payment signatures. Reuse the original S unchanged.

## Node checks

1. Run the [block-wide budget precheck](#block-wide-budget-precheck) before signature checks.
2. Parse the complete stripped carrier `Tx_C`. Require more than 64 bytes and the exact record at output `vout`. Require `position < 2^depth` and position zero for coinbase.
3. Start with SHA256d of `Tx_C`. Combine with each sibling using SHA256d. Read position bits from low to high. A zero bit puts the running hash on the left. Match the ancestor's transaction Merkle root at height `h`. Check the delay.
4. Rebuild the policy B root, first coin binding, key list and message. Check `C` against the record before key aggregation. Verify `S`, the SHRINCS payment signature and every legacy signature. Apply normal input spending and undo rules.

### Why a later soft fork works

The [first deployment](DIP-P2MR.md#p2pkh-witness-reservation) must accept this witness format as opaque data. DMB then adds restrictions. Every valid DMB block must still pass the earlier rules for the same parent. A P2MR-only peer may decline to relay the transaction. Validators must include witness and branch context in cache decisions.

### Finding DMB peers

**`NODE_DMB` is an optional hint for finding peers that relay sweeps.** `NODE_WITNESS` alone only tells us that a peer supports witness data. A DMB node with witness and transaction relay enabled may advertise `NODE_DMB`. A P2MR-only node leaves it unset. A peer can still decline a sweep. The flag changes no consensus rules and is never required at handshake.

The prototype uses bit 24 for local tests only. No permanent bit is assigned. The option `-dmbrelay=0` turns off both the announcement and the preference.

**Peer selection.** When seven of the usual eight automatic outbound slots are full and none of those peers advertises DMB, prefer a DMB peer for the last slot. Keep the first eligible candidate. If it lacks the hint, check up to 32 more addresses locally for a peer advertising both witness and DMB support. Apply the usual connection filters. If no match appears, use the original candidate. When all slots are full, wait for an opening. Keep existing connections.

### Automatic wallet rebroadcast

The prototype can announce a pending sweep to a new peer without signing again. This is optional wallet behavior. It uses no new SHRINCS signing position and changes no consensus rules.

1. After the first `verack` on a new outbound connection, Core calls `CWallet::DMBPeerReady` if both nodes advertise DMB and allow transaction relay. The peer must also advertise `NODE_WITNESS`. Inbound connections, short probes and one-time connections do not trigger this check. Core skips it during initial sync, block import and reindexing.
2. The wallet looks for a single witness item starting with `DMS2` on the first input. All inputs must belong to this wallet and be spendable by it. The wallet skips confirmed, conflicted and abandoned transactions. The local mempool must already contain the same transaction ID and witness hash.
3. The wallet queues an `inv` message for that peer. If the peer requests the transaction, Core sends the original signed bytes from the mempool. A queued announcement alone does not prove delivery.

The wallet respects `-walletbroadcast=0`. To limit scans, the prototype skips new connections for five seconds after each wallet scan. It does not schedule a later retry for a skipped connection. This interval is experimental. Regular periodic rebroadcast continues unchanged.

Keep normal discovery enabled. During rollout, the sender can use `-addnode` to open an outbound connection to a known DMB relay peer. See the [regtest comparison](#outbound-peer-preference-tests).

### Older commitment preference

A node may apply this optional relay rule after activation. Miners can still include a different valid sweep.

1. Compare the new sweep with each valid mempool sweep spending any of the same coins. Use only verified proofs valid for the next block.
2. If a different record already in the mempool has a lower publication height, decline the replacement even at a higher fee.
3. Otherwise use ordinary replacement rules. This includes equal heights and fee changes under the same record. Recheck after a tip change. Preference ends when the transaction leaves the mempool.

## Wallet recovery

- Use a fresh migration key for each batch. Keep it separate from custody keys. Check that every old key has a spendable coin and that the full batch fits in stateless mode.
- **Stateful signing** uses a numbered position. For a fresh key, durably close position zero before signing. Only one device may succeed. All devices and backups must respect the closed state.
- **Stateless signing** needs no position. Use it for a new payment after a fee change, crash or uncertain state if the key is safe. Otherwise stop. This cannot repair previous reuse. Rebroadcasting identical bytes needs no new signature.
- **A fee bump does not cancel the first sweep.** A miner may still confirm it. Only sign replacements if either payment is acceptable.
- Keep all recovery data through possible reorganizations. Never reopen a position. Recheck the proof and maturity if the record moves. A lost first coin or changed birth height may require a new record. Publishing again after disclosure can be unsafe.

| Prototype indicator | Signature | DMS2 item with a 539-byte proof |
|---|---:|---:|
| 254 · stateful, depth 1 | 548 B | 1,203 B |
| 253 · stateful, depth 2 | 564 B | 1,219 B |
| 255 · stateless | 5,777 B | 6,432 B |

The proof in this example is 12 bytes of fields, one length byte, a 141-byte stripped transaction and 385 bytes for a depth-12 branch. The total is 539 bytes. Stateless recovery allows at most 2,299 proof bytes. At depth 12, the stripped transaction can be at most 1,899 bytes. Check the actual publication before revealing keys.

## Verification budget

Use the [shared P2MR limits](DIP-P2MR.md#shared-verification-budget). One joint signature has a fixed size, but the node must process the keys. Each old ECDSA signature also requires hashing the legacy transaction again.

Let `n` count **all inputs**, including repeated keys. Let `O` be the byte length of the serialized output vector, including its count, amounts, script lengths and scripts. `L` is the length of one legacy signing message.

```text
L = 8 + CompactSizeLength(n) + 41 × n + O + 25 + 4
Q = 200 for stateful SHRINCS or 750 for stateless SHRINCS
J(n) = 50 + 24 × n
DMB_cost = Q + J(n) + n × ((L + 511) div 512)
```

Charge the same 24 units per input for all key formats. Two inputs from one signer still count as two inputs. Use checked 64-bit arithmetic. Integer division rounds down. The 8 bytes cover version and locktime. Each input contributes 41 bytes with an empty script. Add 25 bytes for the current P2PKH script and 4 for the hash type. Exclude scriptSigs and witness data.

### Block-wide budget precheck

From `H_D`, include each sweep in the [same pass as P2MR](DIP-P2MR.md#block-wide-budget-precheck). Before then, the reserved payload stays opaque.

1. Check the witness frame and proof lengths. Skip exactly 64 bytes after the branch for `S`. Check the SHRINCS indicator and signature length.
2. Charge `Q` to input zero against 16,000 units. Add the joint and legacy hashing costs at transaction level. Reject a total above 40,000.
3. Add the sweep total once to the block. Reject malformed data, overflow or totals above 400,000 before starting or queuing any signature check.

### How many inputs fit?

**Start with 512 inputs per batch.** Check the actual transaction in stateless mode before publishing. One missing key can block the whole batch.

For one P2MR output, `O = 44`. At 512 inputs, `L = 21,076` bytes. Round up to 42 chunks of 512 bytes per input. A stateless sweep costs `750 + 12,338 + 512 × 42 = 34,592` units.

| Inputs | Stateful units | Stateless units | Result under the draft budget |
|---:|---:|---:|---|
| 512 | 34,042 | 34,592 | Both fit |
| 560 | 39,450 | 40,000 | Last size with stateless recovery |
| 561 | 39,520 | 40,070 | Stateful only |
| 567 | 39,940 | 40,490 | Last stateful size |
| 568 | 40,010 | 40,560 | Both fail |
| 663 | 51,964 | 52,514 | Both fail |

These are calculated limits for one output. More outputs can raise the cost. Uncompressed keys add weight because they are longer. They leave `L` unchanged because the legacy signing message excludes the public keys.

Check relay policy separately. In the [block tests](#connectblock-tests), a 663-input stateless sweep weighed 398,117 WU with compressed keys, 440,513 WU with mixed keys and 483,001 WU with uncompressed keys. Only the first fit the 400,000 WU standard transaction limit. All three exceeded the verification budget.

## Comparison with proposal #14 and limitations

Compare [proposal #14 at ec8cfeb](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki) with this draft.

| Question | Proposal #14 | DMB |
|---|---|---|
| Which coins? | Eligible P2PKH and P2SH | Exact P2PKH only |
| What is published? | One claim per key or script, 92 bytes per output | One 47-byte output per batch |
| What must nodes track? | Claim order and disclosures | Existing headers and unspent coins |
| Who has priority? | First eligible claim under consensus | Optional mempool preference only |
| When is the destination set? | At claim time, with a fee allowance | At sweep time, with a new signature for changes |
| Can a key be left out? | Claims apply independently | Every committed key must appear |
| How long is the wait? | Parameter still open | 1,440 mainnet blocks |
| Can new P2PKH outputs be created? | No general ban | Forbidden at enforcement |

A leaked public key can allow someone to file a rival claim under #14. Spending still requires a legacy signature. DMB requires joint approval before publication while the old signing keys remain secure. A signer with enough access can still prepare a rival record. MuSig2 is classical and gives no independent proof of possession for each secret. It cannot restore secrecy to exposed keys.

### Example with 16 addresses

Assume one 148-byte input per key, one common P2MR destination and a stateful policy B sponsor for each publication. A dedicated publication costs 302 virtual bytes (vB) for DMB or 347 vB for one claim. The DMB sweep uses the 539-byte proof.

| Migration | Publications + sweeps | Publication vB | Sweep vB | Total vB | ECDSA + SHRINCS + joint checks |
|---|---:|---:|---:|---:|---:|
| #14, separate claims | 16 + 1 | 5,552 | 2,421 | 7,973 | 16 + 16 + 0 |
| DMB, stateful | 1 + 1 | 302 | 2,727 | 3,029 | 16 + 2 + 1 |
| DMB, stateless | 1 + 1 | 302 | 4,035 | 4,337 | 16 + 2 + 1 |
| #14, bundled claims | 1 + 1 | 1,727 | 2,421 | 4,148 | 16 + 1 + 0 |

The checks include sponsor signatures. DMB adds aggregation work even with a single joint signature. Bundled claims assume a miner accepts multiple data outputs despite [relay policy](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/policy/policy.cpp#L116). They are smaller than stateless DMB in this example. These sizes exclude service fees.

## Calibration and tests

### ConnectBlock tests

A local Dogecoin build based on `a932417e9` tested one sweep per block. It used synthetic regtest history, a coinbase proof with no Merkle siblings, inline script checks and undo writes. Each input used a different key. Mixed sweeps alternated formats, starting with a compressed key.

The first two timing columns cover full `ConnectBlock` calls after the contextual check. Each case had five warm-ups and 61 measured runs. The last column shows the higher of the two 95th percentiles for MuSig2 verification, including key normalization. This time is part of the full call.

**The 663-input times are diagnostic only.** The test skipped the transaction cost limit to measure the full work. With the limit enabled, all 663-input cases stopped before signature checks.

| Inputs | Legacy keys | Stateful median (ms) | Stateless median (ms) | Joint p95 (ms) |
|---:|---|---:|---:|---:|
| 512 | Compressed | 98.543 | 94.672 | 23.069 |
| 512 | Uncompressed | 94.822 | 91.675 | 21.662 |
| 512 | Mixed | 94.460 | 94.841 | 23.921 |
| 663 | Compressed | 140.946 | 146.647 | 30.469 |
| 663 | Uncompressed | 139.633 | 140.492 | 27.064 |
| 663 | Mixed | 140.255 | 144.273 | 27.795 |

**Why 24 units?** The test allowed 2 µs per unit for joint verification. The previous 17 units per input gave 17.508 ms at 512 inputs and 22.642 ms at 663. Both fell short. With a fixed charge of 50, 24 was the smallest whole number per input that covered every measured joint p95. It gives 24.676 ms and 31.924 ms. These estimates cover joint work only. Repeat the tests on more hardware and near the block limit before activation.

**Replay with the new price.** The timing runs used the previous price. A separate build replayed each signed transaction once with `50 + 24 × n`. All six 512-input cases passed. All six 663-input cases exceeded 40,000 units. The replay checked decisions only.

**Same key, two addresses.** A separate two-input test accepted both key formats in either order. When the same point appeared in both forms, the commitment kept both encodings and MuSig2 used one signer. Swapping the encodings between those inputs preserved the committed set but failed the legacy P2PKH checks.

### Two-stage soft fork tests

In a separate local regtest experiment, P2MR activated at height 2,190 and DMB at 2,200. A miner included the record in the Dogecoin coinbase at 2,190. The sweep used two old keys, one MuSig2 approval and a SHRINCS payment signature.

The legacy build accepted 40 of 40 candidates, the P2MR-only build accepted 36 and the DMB build accepted 30. Both earlier builds accepted all 30. The test chain did not signal for the old SegWit deployment.

| Candidate at height 2,200 | P2MR-only | DMB |
|---|---|---|
| Valid sweep with a record from 2,190 | Accept | Accept |
| Record from 2,191, only nine blocks old | Accept | Reject |
| Invalid SHRINCS payment signature | Accept | Reject |
| Ordinary P2PKH spend or a new P2PKH mining reward | Accept | Reject |
| Valid sweep and a separate native P2MR spend | Accept | Accept |

The first test restored the expected coins in all 72 disconnects. Two pending transactions needed manual checks. A legacy payment stayed after DMB activated, and a sweep stayed after DMB turned off. Both failed when submitted again.

**Fee bump.** A stateless retry was larger. Raising the total fee from 1 to 1.5 DOGE failed because the fee per virtual byte fell. In a separate trial, raising it from 0.1 to 2 DOGE succeeded. These are test amounts. Wallets should price the full replacement before signing.

#### One SegWit activation

DMB uses the witness rules already active under P2MR. Use the same `IsWitnessEnabled` check for block validation and coinbase witness commitments. With the old SegWit bit always on, legacy Core rejected the stripped block at 2,190 with `bad-witness-nonce-size`. On a fresh regtest chain, setting the old timeout to zero before copying network settings fixed the conflict. Changing it at runtime missed two copies. Mainnet and testnet already used zero in the tested revision. See the [P2MR compatibility results](DIP-P2MR.md#one-segwit-activation).

#### Automatic mempool checks

A reorg can briefly turn DMB off while Core disconnects blocks. Removing sweeps at each temporary tip can lose a valid payment. The revised prototype uses the following local policy. It needs no new permanent index.

1. Keep P2MR witness checks in `UpdateTip`. At the end of each `ActivateBestChainStep`, check DMB if its activation state changed or the step disconnected any blocks. Use the selected tip while Core still holds `cs_main`.
2. Check the migration witness format and output rules for the next block. Remove invalid transactions and their descendants. This assumes P2MR-only nodes refuse to relay unverified sweeps.
3. After a reorg, run `removeForReorg` even if DMB stayed active. Recheck the record, Merkle proof, first coin's creation height and delay on the selected branch. Only an unchanged sweep already verified under DMB can reuse its signature results during cleanup.

For example, the next block moved from 2,201 back to 2,200. The regtest delay was 10 blocks. We tested each record separately.

| Record height | Before rollback | After rollback | Mempool result |
|---|---:|---:|---|
| 2,190 | 11 blocks | 10 blocks | Keep the sweep |
| 2,191 | 10 blocks | 9 blocks | Remove the sweep |

At DMB activation, a legacy payment and its child left the pool. An independent P2MR spend stayed. Disconnecting a block with a confirmed replacement returned the replacement to the pool. Rolling back below DMB removed a pending sweep but kept the P2MR spend. On another branch at 2,200, the record was missing. The node rejected the old proof both in a block and on fresh mempool admission.

With old signalling off and again with it on, the legacy test build with timeout zero accepted 42 of 42 candidates, P2MR-only accepted 38 and DMB accepted 32. Both earlier builds accepted all 32. All 156 disconnects across the three builds and two histories were clean. These earlier tests selected branches manually.

#### ActivateBestChain tests

In four later runs from regtest genesis, the local Core prototype selected the chain automatically. P2MR activated at 2,100. DMB activated at 2,200 or, in the control runs, at 2,180. The record was in block 2,190. These heights were for testing only.

| Blocks disconnected | Result with the revised checks |
|---:|---|
| 1 | The confirmed replacement sweep and a native P2MR spend returned to the mempool and the next template. |
| 3 | The record survived. Both transactions stayed in the pool and template without a rebroadcast. |
| 13 | The record disappeared. Core removed the sweep, kept the native spend and rejected the old proof on resubmission. |
| 105 | Both activations and the native funding block rolled back. The new branch recreated the coin. The native spend needed a rebroadcast and was then mined. |

In the three-block test, Core rolled back from 2,201 to 2,198 before selecting the branch ending at 2,202. With activation at 2,200, the earlier code dropped the sweep. The identical sweep passed when sent again. With activation at 2,180, DMB stayed active and both versions kept it.

Core kept the first branch at equal work and switched to a valid branch with more work. A competing branch with more work but an invalid proof failed validation. Core restored the previous valid tip. Each run reached 2,205 and passed two level-4 `VerifyDB` checks.

#### Mining payouts and templates

**Before the first DMB block, miners and pools must replace any P2PKH Dogecoin payout** with a valid script they control, such as P2MR. Check every Dogecoin coinbase output before building the next template, including after a reorg. The ban does not apply to the AuxPoW parent coinbase.

The same P2PKH reward worked before activation. After activation, `CreateNewBlock` failed with `migration-frame` and did not select another address. With a valid payout, the first DMB template excluded the legacy payment and its child but kept the independent P2MR spend.

Across the four runs, 57 template checks passed. These four runs tested the block assembler directly.

#### AuxPoW and RPC template cache tests

Five further regtest runs tested mining RPCs with the experimental validation code. The handlers from Core `13ab626ec` omitted both pending witness spends. The SegWit prototype included the native spend and the sweep. Its `getblocktemplate` response listed `segwit_p2mr` but did not announce DMB. Pools should check the next block's rules and test the **actual Dogecoin coinbase** in proposal mode before sending work to miners.

| Dogecoin reward after DMB activation | Test result |
|---|---|
| P2PKH | The proposal and AuxPoW job creation failed. The local fix gave a clear payout error. |
| P2SH | The prototype mined the reward. This test only checked compatibility. |
| Native P2MR | The proposal passed. A local fix let `createauxblock` read the address, reject a wrong-network address and mine the reward. |

The synthetic parent block paid P2PKH. The Dogecoin block still passed. The payout ban applies only to Dogecoin outputs.

**When the tip changes, request fresh work.** Both RPCs used the new tip immediately on request. With the same tip after a mempool change, the first observed refresh was at 6 seconds for `getblocktemplate` and 61 seconds for `createauxblock`. These checks do not cancel older jobs.

| Event | Observed result |
|---|---|
| One block disconnected | Both fresh templates included the confirmed sweep and native spend again. |
| Twelve blocks disconnected | The record disappeared. Both templates kept only the native spend. |
| Old proposal submitted to `getblocktemplate` | The node returned `inconclusive-not-best-prevblk`. This request did not clear the AuxPoW cache. |
| Old AuxPoW job submitted before refresh | At activation and after both reorgs, `submitauxblock` returned `true` but none of the three blocks joined the active chain. |
| Same jobs submitted after refresh | The node returned `block hash unknown`. |

The local RPC fix checked the previous block hash, the processing result and the validation callback. It returned `false` for all three old tips. Pools should still verify that the block joined the active chain.

**Fee bump example.** The mempool replaced sweep A with a higher-fee sweep B. A miner already had a job containing A. Both jobs used the same previous block. Even after the node issued a new job with B, the miner confirmed A at height 2,200. A wallet must allow for either sweep to confirm.

All five runs passed level-4 `VerifyDB`. They used in-process RPC calls and synthetic parent blocks. They did not test live pools, HTTP, peer relay or concurrent miners.

#### Three-node P2P tests

Four local regtest runs used separate legacy, P2MR-only and DMB processes. Each had its own mempool and chainstate. After height 2,098, only one node received each new block or transaction by RPC. The others used TCP. P2MR activated at 2,100 and DMB at 2,200 in the experimental builds.

Default legacy regtest advertised `NODE_WITNESS`, rejected the full block at 2,100 with `unexpected-witness` and disconnected. The other three runs disabled that advertisement and legacy received stripped blocks. See the [P2MR test settings](DIP-P2MR.md#three-node-p2p-tests) for the limits of the runtime option.

| Test | Legacy | P2MR-only | DMB |
|---|---|---|---|
| Ordinary payment before DMB | Sent | Accepted | Accepted |
| Same payment when DMB became active for the next block | Kept | Kept | Removed |
| Native P2MR spend | Rejected | Accepted | Sent |
| Standalone sweep with a P2MR output | Rejected when connected directly | Rejected | Accepted locally |
| Block containing both spends | Accepted stripped | Accepted and forwarded | Accepted full |

When P2MR-only was the only link between DMB and legacy, the sweep stopped there. With all three connected directly, legacy rejected the 348-byte stripped transaction with `scriptpubkey`. P2MR-only rejected the 1,227-byte full transaction with `migration-policy`.

| Blocks disconnected | Result |
|---:|---|
| 1 | DMB restored both spends. P2MR-only restored only the native spend. |
| 12 | The record disappeared. DMB removed the sweep and kept the native spend. |
| 1 on the earlier nodes | At 2,204, both earlier nodes accepted a P2PKH spend with a P2PKH output. DMB rejected the block with `migration-frame` and stayed at 2,203. All three selected a valid branch with more work at 2,205. Their mempools still differed. |
| 107 | Both activations rolled back. The new branch recreated the funding coin. After resubmission, all three accepted the native spend in block 2,207. |

Across the three compatible runs, all 21 level-4 `verifychain` checks passed.

#### Relay between two DMB nodes

A separate local regtest used two DMB nodes (A and B) and one P2MR-only node (P). Each ran its own daemon and mempool. The test supplied peer addresses and let Core choose outbound connections in the discovery runs.

| Test | Result |
|---|---|
| A and B connected only through P | P forwarded the 738-byte P2MR spend and rejected the sweep. |
| A connected directly to B after sending | B still lacked the sweep after three seconds. A resubmitted the same signed bytes with `sendrawtransaction`. B accepted the 1,227-byte sweep. Three seconds was an observation, not a retry rule. |
| B raised the fee | A received the 6,456-byte replacement from B. Both nodes removed the original from their mempools and included the replacement in their block templates. |
| A learned both addresses | A connected to P and B automatically. Only B accepted the sweep. When A learned only P's address and P had no other address to share, B stayed disconnected. |
| Only P received B's address from the test | The first run timed out after 60 seconds. On retry, P forwarded B's address after 49 seconds. A connected to B and sent the sweep directly. |
| B advertised an extra service bit with peer preference disabled | A could see B's claim during the handshake. A still connected to both peers. The bit alone gave B no priority. |

The test used local TCP connections. It did not measure public network discovery times or the chance of finding a DMB peer. See [Finding DMB peers](#finding-dmb-peers) for wallet guidance.

#### Outbound peer preference tests

We ran 16 local trials per setup. Four DMB sender and receiver pairs shared 18 P2MR-only nodes. Each sender could choose from those 18 nodes and its own receiver. Each sender submitted a 1,227-byte sweep before it had a DMB connection. The test disconnected three of eight outbound peers twice and let Core refill the slots.

We checked the receiver's mempool six seconds after the second refill. In the first two setups, the test driver then resubmitted the sweep once by RPC. In the third, the driver submitted the sweep only once at the start. A real Dogecoin wallet handled rebroadcast. We checked all 1,227 bytes, including the witness, on each successful delivery.

| Local regtest result | Normal selection | DMB preference | DMB preference + automatic wallet |
|---|---:|---:|---:|
| DMB connection seen at least once | 7/16 | 16/16 | 16/16 |
| DMB connection open at the check | 5/16 | 11/16 | 8/16 |
| Delivered by the check, before any RPC retry | 0/16 | 0/16 | 11/16 |
| Delivered without a known peer, address listed from the start | 5/8 | 5/8 | 7/8 |
| Delivered without a known peer, address listed after all slots filled | 0/8 | 6/8 | 4/8 |
| Delivered without adding a known peer | 5/16 | 11/16 | 11/16 |
| Needed a known peer | 11/16 | 5/16 | 5/16 |
| Delivered after all steps | 16/16 | 16/16 | 16/16 |
| Separate trials with longer pauses, delivered without adding a peer | 3/4 | 4/4 | 4/4 |

**The wallet matched the 11 deliveries achieved with a manual retry.** Three receivers already had the sweep when their connections closed. In the other five trials that lost their connection, the sender sent `inv` but disconnected before sending the full transaction. In each case, the sender used `addnode` to reconnect to the receiver. The wallet then delivered the sweep without another RPC submission.

The separate four-trial series used 20 nodes. The first two setups retried after the initial connections and each refill. The wallet setup kept the same pauses and relied on the connection event. Peer selection and timing varied between runs. These small samples cannot predict mainnet delivery rates.

**Address discovery.** Only three P2MR-only neighbors received the DMB address from the test. With peer preference alone, one run timed out at 60 seconds. In the second run, the address arrived after 24.46 seconds and a manual retry delivered the sweep in 2.94 seconds. In the two wallet runs, the address arrived after 4.77 and 18.11 seconds. Both sweeps arrived automatically.

**Five wallet controls.** The wallet queued no announcement when broadcasting was off, the sweep belonged to another wallet, the connection was inbound or the peer lacked `NODE_DMB`. After a fee increase, the receiver got only the 6,456-byte replacement.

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

## Before activation

- Measure scan costs on large wallets. Test stale service flags, connections during the cooldown and long gaps between connections.
- Finalize wire and signing vectors, verifier versions, deployment rules and costs. Test with a P2MR-only release, pruned nodes and reorganizations across both activations.
- Test all three publication routes, the exact output ban, delay boundaries, wrong branches, malformed carriers and oversized recovery proofs.
- Test singleton and repeated keys, alternative encodings, changed networks, missing signers, invalid signatures, swapped first coins, wrong birth heights and duplicate spends.
- Test exact limits and one unit over, late signature failure, parallel queues, cache hits and same-block spends. Include different hardware and larger output vectors.
- Test both conflict arrival orders, lost signatures, interrupted signing and restored backups. Confirm no retry reopens a signing position.

## Related work

[DropKick](https://conduition.io/bitcoin/dropkick/) describes header-anchored commitments, batching and delayed disclosure. [BIP 327](https://bips.dev/327/) specifies MuSig2 signing and key aggregation. [BIP 340](https://bips.dev/340/) specifies signature verification. DMB applies the delayed disclosure design to Dogecoin’s reserved witness field and policy B commitment.
