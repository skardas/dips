# PMKB — P2PKH Migration Key Binding

**Draft for discussion · Proposed soft fork after [P2MR](DIP-P2MR.md) · No activation date**

## What changes?

PMKB lets owners of pay-to-public-key-hash (P2PKH) coins approve a migration key before revealing their old public keys on the blockchain. The owners sign together using MuSig2. A publisher puts a short record of that approval on the chain. After a delay, the owners spend the coins in a transaction called a **sweep**.

**The owners choose the recipient and fee when they sign the sweep.** The record fixes the migration key, the first coin and the set of old public keys. The owners must save the exact joint signature and obtain a proof that a block contains the record.

Once PMKB activates, every P2PKH spend must follow these rules. The network rejects new P2PKH outputs. Existing coins have no migration deadline. PMKB requires the [witness reservation](DIP-P2MR.md#p2pkh-witness-reservation) in P2MR.

## Example

Alice wants to spend two coins worth 60 and 40 DOGE. She names the 60 DOGE coin first and saves the joint signature. A publisher includes her record at height 100,000. With the proposed mainnet delay, the first eligible block is 101,440 if PMKB is active.

Alice can then pay Bob 99.90 DOGE and leave 0.10 DOGE as the sweep fee. Publication may cost extra. To change the recipient or fee, Alice can use the same eligible record and sign a new sweep with both old keys and the migration key. Either signed payment can still confirm.

## Activation and delay

Let `H_P` be the first P2MR block and `H_D` the first PMKB block. Neither height is set. Require `H_D > H_P` and an active prerequisite on the candidate parent's chain.

- **Before enforcement**, allow at least one delay period for preparation. P2PKH payments still work. Wallets may publish records. Move receiving, change and mining payouts to new addresses. Review refunds and pre-signed transactions.
- **From enforcement**, reject every new exact P2PKH output, even zero-value outputs, change and Dogecoin coinbase rewards. Match only `76 a9 14 <20 bytes> 88 ac`. This rule also applies to transactions without P2PKH inputs. It excludes the AuxPoW parent coinbase and historical transactions in proofs.
- **For every candidate block**, check activation, input coins and proofs on its own branch. Mempools and miners use the rules for the next block on the selected branch.

The proposed delay is **1,440 blocks on mainnet, 144 on testnet and 10 on regtest**. A record in block `h` first qualifies at `max(H_D, h + DELAY)`. Records never expire. A reorganization can change the record height or remove the record entirely.

## How to publish

Back up the exact joint signature `S` and check that you can restore it. A seed alone may produce a different signature. Give the publisher only `"PMKB" || C`. Leave the first coin unspent. Publish the 36-byte payload in an OP_RETURN output. Use zero value where possible.

A publisher can add the record to a new or existing transaction before signing it. A miner can add a separate output to the Dogecoin coinbase at transaction position zero. A record in the AuxPoW parent coinbase does not qualify. Keep the witness commitment separate. The sweep never spends the publication output, so coinbase maturity adds no delay.

Owners with only P2PKH coins may need a publisher after activation. The sweep cannot pay for an earlier publication.

## Sweep format

If any spent output matches the exact P2PKH script, **all inputs must spend that script type**. Detect this from the spent outputs even if the witness is missing. Each scriptSig has exactly two pushes. The ECDSA signature must end in `01` (SIGHASH_ALL).

```text
vin[0..n)    P2PKH    scriptSig = <ECDSA_ALL> <pk>
vin[0]       witness = [ "PMKB" || PQKey || proof || S || SHRINCS_signature ]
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
M = T("DogePQ/PMKB/Authorization", genesis_wire || R || A || birth:u32 || list(K))
S = 64-byte MuSig2 signature on M
C = T("DogePQ/PMKB/Record", M || S)
scriptPubKey = 6a 24 50 4d 4b 42 || C
proof = h:u32 || position:u32 || vout:u32 || V(Tx_C) || block_branch
```

Use ASCII tags, little-endian integers, canonical CompactSize and raw hash bytes. `genesis_wire` is the network genesis hash in Core serialization order. R is the 32-byte [single-leaf policy B root](DIP-P2MR.md#single-leaf-commitment) computed from PQKey. The migration key can differ from the key that controls the destination. Tx_C is the complete stripped carrier transaction, including scriptSigs, any coinbase scriptSig and all outputs. The branch is one byte of depth (0–32) followed by that many 32-byte siblings, bottom up. S follows the last sibling immediately. No signer list, key count, aggregate key or key membership path travels in the witness.

### Canonical key list and joint authorization

Consensus accepts valid secp256k1 points in compressed (33 bytes, `02/03`), uncompressed (65 bytes, `04`) and hybrid (65 bytes, `06/07`) encodings. A hybrid prefix must match Y parity, `06` for even and `07` for odd. Relay policy may be stricter. Keep the original bytes for each P2PKH check and for the commitment. Only the MuSig2 signer list uses compressed points throughout.

1. Read the public key bytes from every scriptSig. Sort in unsigned byte order and remove exact duplicates. This gives `K`. Keep the transaction inputs in their original order.
2. Compute `M` using the full list. The first coin must be the one named by `A`. Read its creation height `birth` from the unspent coin. Require `0 < birth < h`. Reject missing or unknown heights, including zero.
3. For the signer list, parse each key under legacy secp256k1 rules. Compress each point to 33 bytes, sort again and remove duplicates. Apply untweaked [BIP 327 KeyAgg](https://bips.dev/327/) even for one key. Reject invalid keys or aggregation failure.
4. Verify the 64-byte `S` over the raw 32 bytes of `M` with the aggregate x-only key using [BIP 340](https://bips.dev/340/). Every signer should check the network, root, keys, first coin and height. Always use fresh MuSig2 nonces, including after a failed session.

If two encodings represent the same point, keep both in `K` and count one signer. Repeated inputs still count separately toward the verification budget.

### Single-use commitment

The record commits to both `M` and `S`. A signature created later cannot complete an unsigned record. Every opening spends the same first coin. Normal unspent output checks prevent a second confirmed sweep on the same chain. Copying the record does not restore the coin. A reorganization can undo the spend.

This rule needs no new permanent index. It cannot prevent a wallet from reusing a signing position offline.

## Proof and signing order

1. Check the proof, key list, saved signature `S` and on-chain record before signing.
2. Sign the payment digest below with SHRINCS. Use transaction order for both lists. Each amount is a signed 64-bit integer in the smallest DOGE unit. Use the previous output's script for each input.
3. Put the signature in the witness. Sign each legacy input with ECDSA using `SIGHASH_ALL`.

```text
prefix  = "PMKB" || PQKey || proof || S
input   = outpoint || amount:i64 || V(previous_scriptPubKey) || sequence:u32
output  = amount:i64 || V(scriptPubKey)
message = genesis_wire || version:i32 || locktime:u32
          || CompactSize(n) || input[0] || ... || input[n-1]
          || CompactSize(m) || output[0] || ... || output[m-1] || V(prefix)
digest  = T("DogePQ/PMKB2/Authorize", message)
```

Each outpoint uses the same encoding as `A`. The payment digest excludes the scriptSigs and the SHRINCS signature. The payment tag contains the literal ASCII `PMKB2`. The authorization and record tags retain `PMKB`, as does the four-byte witness prefix.

For SHRINCS signing and verification, use the same [profile and signature lengths](DIP-P2MR.md#shrincs-context-and-signer-encoding) as P2MR. The context is the 23 ASCII bytes `dogecoin/segwit-p2mr/v1`. Use the payment digest as M in the SHRINCS context encoding `00 17 || context || other_root || M`, with `sf_root` for stateless signatures and `sl_root` for stateful signatures. No context bytes appear in the witness.

## Node checks

1. Run the [block-wide budget precheck](#block-wide-budget-precheck) before signature checks.
2. Parse the complete stripped carrier `Tx_C`. Require more than 64 bytes and the exact record at output `vout`. Require `position < 2^depth` and position zero for coinbase.
3. Start with SHA256d of `Tx_C`. Combine with each sibling using SHA256d. Read position bits from low to high. A zero bit puts the running hash on the left. Match the ancestor's transaction Merkle root at height `h`. Check the delay.
4. Rebuild the policy B root, first coin binding, key list and message. Check `C` against the record before key aggregation. Verify `S`, the SHRINCS payment signature and every legacy signature. Apply normal input spending and undo rules.

### Why a later soft fork works

The [first deployment](DIP-P2MR.md#p2pkh-witness-reservation) must accept this witness format as opaque data. PMKB then adds restrictions. Every valid PMKB block must still pass the earlier rules for the same parent. A P2MR-only peer may decline to relay the transaction. Validators must include witness and branch context in cache decisions.

## Verification budget

Use the [shared P2MR limits](DIP-P2MR.md#shared-verification-budget). One joint signature has a fixed size, but the node must process the keys. Each old ECDSA signature also requires hashing the legacy transaction again.

Let `n` count **all inputs**, including repeated keys. Let `O` be the byte length of the serialized output vector, including its count, amounts, script lengths and scripts. `L` is the length of one legacy signing message.

```text
L = 8 + CompactSizeLength(n) + 41 × n + O + 25 + 4
Q = 200 for stateful SHRINCS or 750 for stateless SHRINCS
J(n) = 50 + 24 × n
PMKB_cost = Q + J(n) + n × ((L + 511) div 512)
```

Charge the same 24 units per input for all key formats. Two inputs from one signer still count as two inputs. Use checked 64-bit arithmetic. Integer division rounds down. The 8 bytes cover version and locktime. Each input contributes 41 bytes with an empty script. Add 25 bytes for the current P2PKH script and 4 for the hash type. Exclude scriptSigs and witness data.

### Block-wide budget precheck

From `H_D`, include each sweep in the [same pass as P2MR](DIP-P2MR.md#block-wide-budget-precheck). Before then, the reserved payload stays opaque.

1. Check the witness frame and proof lengths. Skip exactly 64 bytes after the branch for `S`. Check the SHRINCS indicator and signature length.
2. Charge `Q` to input zero against 16,000 units. Add the joint and legacy hashing costs at transaction level. Reject a total above 40,000.
3. Add the sweep total once to the block. Reject malformed data, overflow or totals above 400,000 before starting or queuing any signature check.

With one P2MR output (`O = 44`), 560 inputs cost exactly 40,000 units in stateless mode. Adding one input raises the cost to 40,070. Check weight, fees and relay policy separately.

## Security and wallet recovery

- **No record has priority under consensus.** The delay gives owners time to confirm a sweep. It cannot guarantee confirmation or restore the secrecy of a public key revealed earlier. A miner can include any valid competing sweep.
- **Keep the first coin unspent.** Spending it elsewhere invalidates the record. Other coins can change only if the sweep still uses the full committed set of key encodings. Avoid overlapping batches. If several batches share a key, wait for all of them to mature before broadcasting any of them.
- **Back up the exact approval.** Save the first outpoint and height, key list, migration key and state, signature `S`, record and inclusion proof. Check that a stateless signature fits the witness limit before publication. The proof can use at most 2,299 bytes with a 5,777-byte signature.
- **Sign safely.** Use a fresh migration key for each batch. Follow the [P2MR wallet rules](DIP-P2MR.md#wallet-safety). Resend identical bytes to retry a broadcast. Never reuse a stateful signing position.
- **Recheck the chain before release.** After a reorganization, verify the first coin, proof, inputs and delay again. A new proof changes the payment digest. A changed first coin height requires a new approval.

### Relay policy

A node may prefer a pending sweep with an earlier record if both sweeps spend a common coin. Compare only verified records for the next block. For the same record or equal heights, use normal replacement rules. Recheck the mempool when the chain tip changes. This preference has no effect on block validity.

## Before activation

Agree on deployment, signature profiles and verification costs. Check compatibility with P2MR-only nodes, pruned nodes and older peers. Test activation changes, reorganizations, recovery from backups and the exact budget boundaries.

## Cross-DIP test vector

Use mainnet genesis, PQKey bytes 00 through 2f from the policy B serialization example, one key, output index 0 and birth height 100. All values below use raw byte order. The synthetic PQKey tests serialization only. Verify the given S without requiring a fresh signing session to reproduce its bytes.

```text
R           = 4dd23efbec5bcbb8bc9edcb7b2d92a0459ccc55ad998284470980dc7216eeeca
list(K)     = 01210279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798
A           = 9420811b10571bd4d42e5935ab6c275bf438572764ff9a3bf6ecb2fb251bd10d00000000
birth       = 64000000
M           = 800dda901295ce8e7c558188e11953488f4b33db42349645e0ede891ae6e21b3
xonly       = f9d42fa32f8a46f1b0f07f3e5b3bbe83f9eec0aff5aa8c60b93486b1ac313572
S           = cca54c9d09c4f4e90451a18722dc30a60f8df010442d148e8ce152ac55d263ffd5c73e8e99c61942a5db1fb824d5de569eef8ac91c789158640ca8eb38db28af
C           = fa04aecbbcf5e92dc1548f6d50b25e39e4d23e3c0fe038af1d770ef399cc7980
scriptPubKey = 6a24504d4b42fa04aecbbcf5e92dc1548f6d50b25e39e4d23e3c0fe038af1d770ef399cc7980
```

## Related work

[DropKick](https://conduition.io/bitcoin/dropkick/) describes header-anchored commitments, batching and delayed disclosure. [BIP 327](https://bips.dev/327/) specifies MuSig2 signing and key aggregation. [BIP 340](https://bips.dev/340/) specifies signature verification. PMKB applies the delayed disclosure design to Dogecoin’s reserved witness field and policy B commitment.

[Proposal #14](https://github.com/dogecoin/dips/blob/ec8cfebb1795dff8b4c302368f343e75dff9a594/dip-xanimo-pqrescue.mediawiki) describes a separate claim-based approach. [PSTB](DIP-PSTB.md) uses a spendable commitment as an alternative to the inclusion proof.
