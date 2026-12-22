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

Once DMB activates, every P2PKH spend must use this process. New P2PKH outputs are forbidden. **There is no deadline to move existing coins.** DMB depends on the [witness reservation](DIP-P2MR.md#p2pkh-witness-reservation) in the first P2MR deployment.

This is a draft. See [what still needs testing](#before-activation).

## Example with two old addresses

Alice has two unspent coins. She chooses the 60 DOGE coin as input zero. Both old keys approve a fresh SHRINCS migration key. Alice saves the joint signature **before** sending the record to a miner.

```mermaid
flowchart TD
    A["60 DOGE · input 0"] --> C["One MuSig2 approval"]
    B["40 DOGE · input 1"] --> C
    C --> D["Miner publishes 36 bytes at block 100,000"]
    D -->|"Wait 1,440 mainnet blocks"| E["Sweep at 101,440 or later if DMB is active"]
    E --> F["99.90 DOGE to a new policy D address"]
    E --> G["0.10 DOGE fee"]
    style D fill:#fff1cf,color:#603b00,stroke:#a86c00
    style F fill:#dcfce7,color:#14532d,stroke:#15803d
```

Publication leaves both coins unspent. The miner may charge separately. Alice saves the publication transaction and its inclusion proof. Her migration key approves the move. Spending the new coins requires both policy D keys.

| What happens next? | Wallet action |
|---|---|
| A peer disconnects | Send the same signed bytes again. |
| Alice raises the fee to 0.20 DOGE | Pay 99.80 DOGE. Sign the new sweep with SHRINCS and both old keys. |
| Alice changes the destination | Sign the new sweep with SHRINCS and both old keys. |

Keep the original commitment and joint signature in all three cases. Normal replacement rules apply.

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

**One key, two addresses.** Alice received coins using both encodings of the same key. She needs both addresses in the commitment. The node counts two inputs for fees and verification work.

```mermaid
flowchart LR
    A["33-byte key"] --> K["Keep both encodings in K"]
    B["65-byte key"] --> K
    A --> P["Same point after compression"]
    B --> P
    K --> M["Message M"]
    P --> S["One MuSig2 signer"]
    S --> V["Verify S over M"]
    M --> V
```

Exact repeats appear once in `K`. For inputs A, B, B, the wallet can omit the last B coin if it keeps input zero and one B coin. It cannot omit both B coins.

### Single-use commitment

The record commits to both `M` and `S`. A signature created later cannot complete an unsigned record. Every opening spends the same first coin. Normal unspent output checks prevent a second confirmed sweep on the same chain. Copying the record does not restore the coin. A reorganization can undo the spend.

This rule needs no new permanent index. It cannot prevent a wallet from reusing a signing position offline.

## Proof and signing order

1. Check the proof, key list, saved signature `S` and on-chain record before signing.
2. Sign the payment digest below with SHRINCS. Use transaction order for both lists. Each amount is a signed 64-bit integer in the smallest DOGE unit. Use the previous output's script for each input.
3. Put the signature in the witness. Sign each legacy input with ECDSA using `SIGHASH_ALL`.

```text
prefix  = "DMS2" || PQKey || proof || S
input   = outpoint || amount:i64 || V(previous_scriptPubKey) || sequence:u32
output  = amount:i64 || V(scriptPubKey)
message = genesis_wire || version:i32 || locktime:u32
          || CompactSize(n) || input[0] || ... || input[n-1]
          || CompactSize(m) || output[0] || ... || output[m-1] || V(prefix)
digest  = T("DogePQ/DMB2/Authorize", message)
```

Each outpoint uses the same encoding as `A`. The payment digest excludes the scriptSigs and the SHRINCS signature. The tag and prefix are literal protocol bytes.

## Node checks

1. Run the [block-wide budget precheck](#block-wide-budget-precheck) before signature checks.
2. Parse the complete stripped carrier `Tx_C`. Require more than 64 bytes and the exact record at output `vout`. Require `position < 2^depth` and position zero for coinbase.
3. Start with SHA256d of `Tx_C`. Combine with each sibling using SHA256d. Read position bits from low to high. A zero bit puts the running hash on the left. Match the ancestor's transaction Merkle root at height `h`. Check the delay.
4. Rebuild the policy B root, first coin binding, key list and message. Check `C` against the record before key aggregation. Verify `S`, the SHRINCS payment signature and every legacy signature. Apply normal input spending and undo rules.

### Why a later soft fork works

The [first deployment](DIP-P2MR.md#p2pkh-witness-reservation) must accept this witness format as opaque data. DMB then adds restrictions. Every valid DMB block must still pass the earlier rules for the same parent. A P2MR-only peer may decline to relay the transaction. Validators must include witness and branch context in cache decisions.

### Finding DMB peers

**`NODE_DMB` is an optional hint for finding peers that relay sweeps.** `NODE_WITNESS` alone only tells us that a peer supports witness data. A DMB node with witness and transaction relay enabled may advertise `NODE_DMB`. A P2MR-only node leaves it unset. A peer can still decline a sweep. The flag changes no consensus rules and is never required at handshake.

The experimental build uses bit 24. No permanent bit is assigned. `-dmbrelay=0` disables the hint, peer preference and wallet trigger.

**Peer selection.** If seven of eight automatic outbound slots are full and none has a DMB relay peer, prefer one for the last slot. A peer that declines transaction relay does not count. Keep the first eligible candidate. If it lacks the hint, sample up to 32 more addresses locally for DMB and witness support. Apply the usual filters. Use the original candidate if no match appears. Never disconnect a peer to make room.

### Automatic wallet rebroadcast

The prototype can announce a pending sweep to a new peer without signing again. This is optional wallet behavior. It uses no new SHRINCS signing position and changes no consensus rules.

1. After the first `verack` on a new outbound connection, Core calls `CWallet::DMBPeerReady` if both nodes advertise DMB and allow transaction relay. The peer must also advertise `NODE_WITNESS`. Inbound connections, short probes and one-time connections do not trigger this check. Core skips it during initial sync, block import and reindexing.
2. The wallet looks for a single witness item starting with `DMS2` on the first input. All inputs must belong to this wallet and be spendable by it. The wallet skips confirmed, conflicted and abandoned transactions. The local mempool must already contain the same transaction ID and witness hash.
3. The wallet queues an `inv` message for that peer. If the peer requests the transaction, Core sends the original signed bytes from the mempool. A queued announcement alone does not prove delivery.

The wallet respects `-walletbroadcast=0`. To limit scans, the prototype skips new connections for five seconds after each wallet scan. It does not schedule a later retry for a skipped connection. This interval is experimental. These checks apply only to the connection event. Periodic wallet rebroadcast keeps its existing rules. A peer may associate a sweep with the sender.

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

## Before activation

- Verify uncompressed and mixed legacy key encodings against the same rules used in the release build. Test nonempty Merkle branches.
- Measure scan costs on large wallets. Test stale service flags, connections during the cooldown and long gaps between connections.
- Finalize wire and signing vectors, verifier versions, deployment rules and costs. Test with a P2MR-only release, pruned nodes and reorganizations across both activations.
- Test all three publication routes, the exact output ban, delay boundaries, wrong branches, malformed carriers and oversized recovery proofs.
- Test singleton and repeated keys, alternative encodings, changed networks, missing signers, invalid signatures, swapped first coins, wrong birth heights and duplicate spends.
- Test exact limits and one unit over, late signature failure, parallel queues, cache hits and same-block spends. Include different hardware and larger output vectors.
- Test both conflict arrival orders, lost signatures, interrupted signing and restored backups. Confirm no retry reopens a signing position.

## Calibration and tests

In local tests, [both earlier builds](#two-stage-soft-fork-tests) accepted all 30 blocks that passed DMB. The [wallet](#outbound-peer-preference-tests) delivered 11 of 16 sweeps without a known peer. Delivery means the receiver accepted the transaction into its mempool.

<details>
<summary>Verification costs and block tests</summary>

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

</details>

<details>
<summary>Activation, reorganizations and mining</summary>

### Two-stage soft fork tests

In a separate local regtest experiment, P2MR activated at height 2,190 and DMB at 2,200. A miner included the record in the Dogecoin coinbase at 2,190. The sweep used two old keys, one MuSig2 approval and a SHRINCS payment signature.

The initial test used compressed keys and a coinbase proof with no siblings. Legacy accepted 40 of 40 blocks, P2MR-only accepted 36 and DMB accepted 30. Both earlier builds accepted all 30. The chain did not signal for the old SegWit deployment. [Later tests](#connectblock-tests) covered both key formats.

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

DMB uses the P2MR witness rules. Use the same `IsWitnessEnabled` check for blocks and coinbase commitments. The [P2MR activation test](DIP-P2MR.md#one-segwit-activation) explains the legacy regtest conflict and how to avoid it.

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

Activation removed a legacy payment and its child. A separate P2MR spend stayed. An orphaned record failed both block and mempool checks. With old signalling on and off, both earlier builds accepted all 32 DMB-valid candidates per run. All 156 disconnects were clean.

#### ActivateBestChain tests

In four later runs from regtest genesis, the local Core prototype selected the chain automatically. P2MR activated at 2,100. DMB activated at 2,200 or, in the control runs, at 2,180. The record was in block 2,190. These heights were for testing only.

| Blocks disconnected | Result with the revised checks |
|---:|---|
| 1 | The confirmed replacement sweep and a native P2MR spend returned to the mempool and the next template. |
| 3 | The record survived. Both transactions stayed in the pool and template without a rebroadcast. |
| 13 | The record disappeared. Core removed the sweep, kept the native spend and rejected the old proof on resubmission. |
| 105 | Both activations and the native funding block rolled back. The new branch recreated the coin. The native spend needed a rebroadcast and was then mined. |

Checking each temporary tip lost a valid sweep in the three-block test. Checking the selected branch fixed it. Core kept the first branch at equal work and rejected a higher-work branch with an invalid proof. All four runs passed level-4 `VerifyDB` and 57 template checks in total.

#### Mining payouts and templates

Before DMB activates, change every P2PKH Dogecoin payout. Check the actual coinbase in proposal mode, including after a reorg. This rule excludes the AuxPoW parent coinbase.

#### AuxPoW and RPC template cache tests

| Event | What the five local RPC tests showed |
|---|---|
| First DMB block | A P2PKH reward failed. P2SH worked. A patched `createauxblock` accepted P2MR and rejected the wrong network. |
| Tip changed | Request fresh work. Both RPCs used the new tip. A one-block rollback restored both spends. A twelve-block rollback removed the sweep. |
| Same tip, new transaction | The first observed refresh took 6 seconds for `getblocktemplate` and 61 for `createauxblock`. |
| Stale job | Before refresh, `submitauxblock` returned true three times without adding a block to the active chain. After refresh the job was unknown. |
| Fee bump | An older job confirmed the original sweep even after the pool received its replacement. |

All five runs passed level-4 `VerifyDB`. These tests used synthetic parents and local RPC calls.

</details>

<details>
<summary>Block relay, peer discovery and wallet rebroadcast</summary>

#### Three-node P2P tests

Three separate nodes exchanged transactions and blocks over TCP. The [legacy witness setting](DIP-P2MR.md#three-node-p2p-tests) determined whether the oldest node could follow the chain.

| Event | Legacy with stripped blocks | P2MR-only | DMB |
|---|---|---|---|
| Pending ordinary P2PKH payment at activation | Kept | Kept | Removed |
| Standalone native spend | Rejected | Accepted | Sent |
| Standalone sweep | Rejected | Rejected | Accepted |
| Valid block containing both | Accepted | Accepted and forwarded | Accepted |

After one block rolled back, DMB restored both spends. After twelve, the record disappeared and only the native spend remained. Both earlier nodes accepted a block that violated DMB. All three later selected the valid branch with more work.

#### Relay between two DMB nodes

A P2MR-only peer could share a DMB address but would not forward the sweep. After a direct connection opened, resending the same bytes delivered the sweep. Both DMB nodes then accepted the larger replacement. The optional service bit alone did not change peer selection.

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

In five wallet trials the connection closed after the announcement. Connecting to a known peer delivered all five sweeps. The wallet skipped inbound peers, peers without DMB support, unrelated funds and disabled broadcasting. After replacement it sent only the new sweep.

The separate four-trial series used 20 nodes and longer pauses. These small local tests cannot predict mainnet delivery.

</details>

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

## Related work

[DropKick](https://conduition.io/bitcoin/dropkick/) describes header-anchored commitments, batching and delayed disclosure. [BIP 327](https://bips.dev/327/) specifies MuSig2 signing and key aggregation. [BIP 340](https://bips.dev/340/) specifies signature verification. DMB applies the delayed disclosure design to Dogecoin’s reserved witness field and policy B commitment.
