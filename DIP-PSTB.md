# PSTB — Pre-Signed Transaction Binding for P2PKH Migration

| DIP field | Value |
|---|---|
| Number | Unassigned |
| Short name | PSTB |
| Type | Standards Track |
| Layer | Consensus, proposed soft fork |
| Status | Draft for discussion |
| Requires | [SegWit and P2MR](DIP-P2MR.md) |
| Deployment | Separate decision after P2MR, as an alternative to [PMKB](DIP-PMKB.md) |

## Summary

PSTB lets a holder of old Dogecoin P2PKH coins commit to **one exact signed payment** before revealing the old public keys on chain. The holder signs the payment with ordinary ECDSA, publishes a 36-byte record, waits, then adds a proof and a SHRINCS signature in the witness. The final transaction is called a *sweep*.

The destination, fee and inputs are fixed before publication. In exchange, the wallet needs no MuSig2 session. The same ECDSA signatures that spend the old coins also approve the migration key.

This draft defines a candidate format. No activation height has been chosen. The measurements below are local experiments. They do not establish consensus compatibility, security equivalence to PMKB or production readiness.

## Motivation

Consider a holder whose public key has never been disclosed. A normal P2PKH payment reveals it before confirmation. Suppose a future adversary can recover the old private key during that interval. The holder wants time to move the money to a new policy before a competing payment can qualify.

PSTB asks the holder to prepare privately while the old keys are still secure. A later disclosure does not let a rival change the destination under the existing record. A rival with the old keys can publish a separate record, subject to its own delay. **The delay gives a head start. It gives no permanent priority.**

This trade is most useful for a planned transfer to a known address. A wallet that expects to change recipients or raise the fee during the wait may prefer PMKB.

## Alice pays Bob

Alice owns three coins worth 100, 200 and 300 DOGE. Bob supplies a new policy D P2MR address. Alice creates a separate policy B SHRINCS migration key. She checks Bob's address, signs all three inputs and stores the exact signed bytes privately.

```mermaid
flowchart TD
    A["Alice's 100 + 200 + 300 DOGE"] --> B["Sign the sweep with ECDSA"]
    R["Alice's migration key"] --> M["Authorization digest M"]
    M --> B
    B --> C["Block 100 · Publish only the PSTB record"]
    C --> D["Block 1540 · Add proof and SHRINCS signature"]
    D --> E["599.90 DOGE to Bob's P2MR address"]
    D --> F["0.10 DOGE sweep fee"]
    style C fill:#fff1cf,color:#603b00,stroke:#a86c00
    style E fill:#dcfce7,color:#14532d,stroke:#15803d
```

The heights are illustrative. Assume enforcement by block 1,540 and the proposed mainnet delay of 1,440 blocks. A separate publisher funds the record. Its fee is outside the 600 DOGE example. Bob signs nothing to receive the payment. He needs the keys required by policy D when he later spends it.

If Alice changes Bob's address, even before broadcasting, she needs new ECDSA signatures, a new record and another wait. The first record remains on chain. A previously released valid payment may still confirm.

## Why the order works

Legacy `SIGHASH_ALL` covers every output. Alice puts a 32-byte authorization digest `M` in the final output. It commits to her migration root, network, first coin and legacy key list. Each old key therefore signs the migration authorization and the payment together.

The ordinary transaction ID includes the completed input scripts. It excludes witness bytes. Once the input scripts are final, Alice can calculate the transaction ID and publish a commitment to it. Adding the later proof and SHRINCS signature changes the witness transaction ID without changing the committed transaction ID.

| Data | When fixed | Where it appears |
|---|---|---|
| Authorization digest `M` | Before ECDSA signing | Zero-value output of the sweep |
| Signed transaction ID `X` | After every ECDSA signature | Recomputed from the sweep |
| Record digest `C` | Before publication | Output of an independent carrier transaction |
| Inclusion proof and SHRINCS signature | After publication | Witness of sweep input zero |

Putting `C` inside the sweep would create a circular dependency. Putting only the migration root alongside `X` in the external record would leave the old signatures without an explicit approval of that root.

## Consensus specification

### Activation and scope

Let `H_P` be the first P2MR block and `H_S` the first PSTB block. Require `H_S > H_P` and the prerequisite active on the candidate parent's chain. Use the existing [P2PKH witness reservation](DIP-P2MR.md#p2pkh-witness-reservation). **Choose either PSTB or PMKB for this reservation.** A node enforcing PMKB's joint signature rule would reject a PSTB sweep. This proposal cannot simply be enabled on top of that rule.

Before `H_S`, ordinary P2PKH spending remains possible. Allow a preparation period of at least one delay once activation is predictable. Records may predate enforcement. Wallets must keep signed transactions private throughout preparation.

From `H_S` onward:

1. Reject every new exact P2PKH output, including zero-value outputs, change and Dogecoin coinbase payouts. Match exactly `76 a9 14 <20 bytes> 88 ac`. Historical proof bytes and AuxPoW parent-chain outputs are outside this check.
2. If any input spends an exact P2PKH output, every input must spend one and the transaction must pass the PSTB rules below. Ordinary checks on scripts, unspent inputs, maturity, amounts, fees, finality, weight and signature operations still apply.
3. Other input types retain their existing spending rules. PSTB adds no recovery path for P2SH or bare public keys. No deadline applies to existing P2PKH coins.

| Network | Delay in blocks |
|---|---:|
| Mainnet | 1,440 |
| Testnet | 144 |
| Regtest | 10 |

A record at height `h` qualifies for a block at height `H` exactly when `H >= max(H_S, h + delay)` and its proof matches that branch. Use checked arithmetic. A record has no expiry. Publishing it neither spends nor reserves a coin.

### Encoding

All tags are literal ASCII without a terminator. Integers use little-endian encoding. Use raw hash bytes in wire order, including transaction IDs and the network genesis hash `G`. Amounts use the smallest DOGE unit. Use the shortest CompactSize encoding. Reject truncation, excessive lengths and trailing bytes. Hexadecimal constants below denote bytes.

```text
CS(n)     = CompactSize(n)
V(x)      = CS(byte_length(x)) || x
T(tag, x) = SHA256(SHA256(tag) || SHA256(tag) || x)
SHA256d(x) = SHA256(SHA256(x))
```

### Step 1. Prepare the sweep

Choose the full ordered input list and all payments. Use a fresh 48-byte SHRINCS public key `P`. Compute `R` using the [single-leaf policy B encoding](DIP-P2MR.md#single-leaf-commitment). The key need not control any funded output.

```text
key_hash = T("DogePQ/SegWitKey/v1", 04 || V(P))
body     = 00 01 04 01 01 || key_hash
R        = T("TapLeaf", d2 || V(body))
A        = vin[0].prev_txid || vin[0].prev_index:u32
K        = sorted unique legacy public key byte strings
list(K)  = CS(count(K)) || V(K[0]) || ... || V(K[last])
M        = T("DogePQ/PSTB/v1/Authorization", G || R || A || birth:u32 || list(K))
```

Read `birth` from the creation height of input zero's unspent coin. Require `0 <= birth < h`. Derive `K` from all input scripts. Sort in unsigned lexicographic byte order and remove exact duplicates. Preserve valid legacy encodings, including compressed, uncompressed and legacy-valid hybrid encodings. Do not reorder the transaction inputs.

Require at least one payment output followed by a final output of value zero with the exact script `6a 20 || M`. Earlier outputs follow ordinary output rules and the P2PKH ban. A wallet should use verified P2MR destinations. Consensus does not inspect the recipient's private policy behind a root.

Each scriptSig must consist of exactly two minimal data pushes, a valid DER ECDSA signature ending in the single hash-type byte `01` and the corresponding legacy public key. Require legacy `SIGHASH_ALL` without additional flags. Verify each signature against its actual previous output. Wallets should use low-S signatures and preserve the final script bytes exactly.

### Step 2. Publish a record

```text
TX_base = standard non-witness serialization of the fully ECDSA-signed sweep
X       = SHA256d(TX_base)
C       = T("DogePQ/PSTB/v1/Record", M || X)
payload = "PSTB" || C
script  = 6a 24 50 53 54 42 || C
```

Use the complete signed input scripts in `TX_base`. Omit the witness marker, flag and every witness stack. Never substitute an unsigned transaction hash or wtxid. The **36-byte payload** produces a 38-byte script and a 47-byte output when the output count prefix stays the same. The sweep's separate `M` output costs 43 bytes under the same condition.

An independent transaction or a Dogecoin coinbase may carry the exact record script. Wallets should use zero value. Any value assigned to it is unspendable. The publisher only needs the payload. Keep the sweep inputs unspent and avoid revealing their keys when paying for publication. After enforcement a holder with only old coins and no mature record may need a sponsor or a cooperating miner. Keep the Dogecoin coinbase witness commitment separate.

### Step 3. Prove publication

```text
proof  = h:u32 || position:u32 || vout:u32 || V(carrier) || depth:u8 || siblings
prefix = "PMKB" || P || proof
```

The witness prefix is **PMKB** (`50 4d 4b 42`) to satisfy the existing P2MR reservation. The carrier tag is **PSTB**. PSTB uses its own hash domains and carries no MuSig2 signature.

1. Parse `carrier` as exactly one stripped Dogecoin transaction longer than 64 bytes. Require a valid output index and the exact record script there. Position zero is required if and only if the carrier is a coinbase.
2. Require `depth <= 32`, exactly `depth` consecutive 32-byte siblings, and `position < 2^depth`. Start with `SHA256d(carrier)`. At level `i`, starting at zero, hash the running value followed by sibling `i` with SHA256d if position bit `i` is zero. Reverse the pair if the bit is one.
3. Match the result to the ordinary transaction Merkle root of the selected Dogecoin ancestor at height `h`. Check the delay and birth height. A proof from the AuxPoW parent or a discarded branch does not qualify.

### Step 4. Authorize and verify the final payment

```text
spent[i] = amount:i64 || V(previous_scriptPubKey)
D = T("DogePQ/PSTB/v1/Payment",
      G || X || CS(input_count) || concat(spent[i]) || V(prefix))

vin[0].witness = [ prefix || SHRINCS_signature_on_D ]
vin[1..].witness = []
```

Use the actual spent outputs in input order. `X` already commits to the version, input order, outpoints, scripts, sequences, outputs and locktime. The payment signature also binds the spent amounts, scripts and exact proof. Use the [P2MR SHRINCS context, indicator and length rules](DIP-P2MR.md#shrincs-context-and-signer-encoding) with `D` as the signer digest. No signature length field appears inside the item.

Require exactly one item on input zero and no other witness items. Limit the complete item to 8,192 bytes. With a 5,777-byte stateless signature the proof can occupy at most `8192 - 4 - 48 - 5777 = 2363` bytes. Check this before choosing a publisher.

Validators must recompute `R`, `M`, `X`, `C` and `D`. Check the final output, carrier record, inclusion, delay and every signature. Reject on any failure. Apply normal chain updates and undo. No permanent reservation index is required.

## Verification budget

Apply the [shared P2MR budget](DIP-P2MR.md#shared-verification-budget) in a block-wide precheck before starting signature verification. Count every input, even when many share a key. Let `O` include the output count, amounts, script lengths and scripts, including the final authorization output. For `n` exact P2PKH inputs the proposed accounting is:

```text
L = 8 + byte_length(CS(n)) + 41*n + O + 25 + 4
Q = 200 (stateful) or 750 (stateless)
PSTB_cost = Q + n * ceil(L / 512)
```

`L` counts one legacy signing message. Each input contributes an outpoint, empty script length and sequence. One previous script adds 25 bytes. The final four bytes encode the hash type. The outputs are hashed again for every legacy signature. A fixed authorization output can therefore add a whole hash chunk per input at a rounding boundary.

Read the SHRINCS indicator immediately after the proof. Check framing and lengths with bounded arithmetic before allocating or hashing. Charge `Q` to input zero. Reject more than 16,000 units per input, 40,000 per transaction or 400,000 per block across both P2MR and PSTB. Count each transaction once. Keep all existing resource limits.

This formula omits PMKB's joint verification charge. It is **provisional**. Measure output parsing, key sorting, hashing, proof validation and ECDSA verification at adversarial block sizes before selecting final coefficients. A lower budget figure is not a measured CPU speedup.

## Costs and trade-offs

The following local serialization experiment uses one independent publisher with one compressed P2PKH input and P2PKH change **before enforcement**, a synthetic depth-12 proof, one distinct compressed key per sweep input, one P2MR payment and stateless SHRINCS. Each row is one publication plus one sweep. The fee column uses an illustrative rate of 0.01 DOGE per 1,000 virtual bytes, applied separately to each transaction. It excludes any sponsor charge. Actual fees are set by transaction values.

| UTXOs | Carrier vB | Sweep vB | Total vB | Total raw bytes | Example DOGE | Sweep units |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 239 | 1,862 | 2,101 | 6,955 | 0.02101 | 751 |
| 2 | 239 | 2,009 | 2,248 | 7,102 | 0.02248 | 752 |
| 4 | 238 | 2,306 | 2,544 | 7,399 | 0.02544 | 754 |
| 8 | 238 | 2,897 | 3,135 | 7,993 | 0.03135 | 758 |
| 16 | 239 | 4,076 | 4,315 | 9,180 | 0.04315 | 782 |
| 32 | 238 | 6,445 | 6,683 | 11,559 | 0.06683 | 846 |
| 64 | 238 | 11,171 | 11,409 | 16,309 | 0.11409 | 1,134 |

For one P2MR payment, `O = 1 + 43 + 43 = 87`. At 64 inputs, `L = 2749` and the sweep costs `750 + 64 * 6 = 1134` units. PMKB's corresponding estimate is 2,720. The carrier follows its own ordinary validation rules.

| Question | [PMKB](DIP-PMKB.md) | PSTB |
|---|---|---|
| What does the record bind? | A joint approval of a migration key, anchor and key list | The authorization and exact ECDSA-signed transaction |
| Who signs before publication? | Distinct signers in a MuSig2 session | Every input owner signs the common payment using ECDSA |
| When can Alice choose Bob? | At sweep time | Before publication |
| Can the wallet change the fee under the same record? | Yes, with new payment signatures | No |
| Can a different coin represent the same key? | Sometimes, if the anchor and key list survive | No |
| What must be backed up? | Exact joint signature and recovery data | Exact signed base transaction and recovery data |
| Record payload | 36 bytes | 36 bytes |
| Extra sweep data | 64 witness bytes for the joint signature | 43 base bytes for the authorization output |
| Permanent priority | None | None |

**Advantages.** Each owner can sign the same reviewed transaction independently. The wallet avoids MuSig2 aggregation, coordination and session nonces. The record fixes every outpoint and payment. Compared with PMKB, the sweep typically saves 21 raw bytes.

**Disadvantages.** Base bytes have four times the weight of witness bytes. The structural change adds `4 * 43 - 64 = 108` weight units, about 27 vB. DER signature lengths, count prefixes and proof sizes can change the actual result. Every signing device must understand the authorization output. A single unavailable coin invalidates the entire plan. The wallet must choose a fee in advance and store more sensitive data.

## Wallet operation and recovery

### Before publication

1. Verify the recipient, amount, total fee, change and exact input set on every signing device. Recompute `M` from trusted data. Do not approve an unexplained OP_RETURN digest.
2. Group coins by exposed key and avoid overlapping batches. Use a fresh migration key for each batch. Check transaction weight, proof size and the budget using stateless recovery.
3. Back up the exact signed `TX_base`, migration key material, network, input metadata and any stateful signing state. Test restoration by recomputing `X` and `C`. A seed alone does not guarantee identical signature bytes. Keep the signed transaction confidential. A copy reveals the old public keys.
4. Give the publisher only the record payload. Save the confirmed carrier, output index, height and branch. Verify the proof locally.

**Activation risk.** Before enforcement the signed base transaction might be spendable without the new witness. When a fixed activation height is known, a wallet can set height-based `nLockTime = H_S - 1` and at least one non-final sequence before signing. This only enforces a height. It cannot guarantee that a delayed or cancelled deployment will enforce PSTB. If activation is uncertain, wait for enforcement before signing. Never rely on the new witness to protect leaked bytes under old rules.

### Automatic sweep scheduling

An online wallet should check the selected tip before every submission. For batches sharing a legacy key, wait until all qualify for the next block. Verify the inputs, proofs, payment, fee policy and signatures before revealing any key. Submit the signed transactions and monitor each confirmation separately. A group is not atomic.

```mermaid
flowchart TD
    A["Block 100 · Alice publishes C1"] --> B["After block 1539 · Wallet broadcasts"]
    B --> C["Block 1540 · Alice's sweep confirms"]
    B --> D["Block 1540 · Rival publishes C2"]
    D --> E["Block 2980 · C2 matures"]
    C --> F["The input is already spent"]
    E --> F
```

This example assumes the rival first obtains the old keys at broadcast. If Alice's sweep remains unconfirmed through block 2,979, both records may qualify for block 2,980. A miner can choose either valid payment. Earlier exposure reduces or eliminates Alice's lead. The existing PMKB wallet scheduler would need PSTB support before it could perform these checks.

### Failures and remedies

| Event | Wallet action |
|---|---|
| A peer disconnects | Rebroadcast the same valid bytes. No new signature is needed. |
| The fee is too low | A recipient controlling a spendable output may try a fee-paying child if package relay and mining policy allow it. Changing the parent requires a new record. |
| Alice changes the recipient | Prepare a new signed transaction and record. A new record cannot cancel an old payment. |
| A reorg moves the carrier | Recheck the selected branch and maturity. A changed proof needs a new SHRINCS signature. If the base transaction and authorization still match, the same record payload can be republished. |
| A reorg changes the first coin's birth height | Recompute the authorization. If it changes, rebuild the transaction and publish a new record. |
| A stateful signing position is uncertain | Never reuse it. Use the P2MR recovery rules and stateless signing only if key safety is established. |
| The signed base transaction or migration secret is lost | Restore an exact backup. Without one, a fresh record may be possible while the legacy keys and inputs remain available. Reassess disclosure risk first. |

**Overlapping example.** Alice publishes records for `(A,B,C)` and `(D,E,C)`. The first sweep spends C. The second record can no longer open, even when all five coins use the same key. D and E remain unspent. Alice needs an independent valid record for them or a new signed payment and delay. Plan disjoint batches from the start.

### 2-of-3 Quorum Anchors (proposed extension)

**This would require a separate consensus change.** Under the current rules, spending any input elsewhere invalidates the signed payment, even if all inputs share one key.

Suppose Alice has three coins, A, B and C. She wants to keep the original waiting period if any one coin is spent elsewhere. Her wallet prepares four choices before publishing one record.

```mermaid
flowchart TD
    R["Block 100 · One record for ABC, AB, AC and BC"] --> S["Block 500 · A is spent elsewhere"]
    S --> X["ABC, AB and AC can no longer be used"]
    S --> Y["B and C are still unspent"]
    Y --> Z["Block 1,540 · Sweep B and C"]
```

Alice prepares and backs up four complete ECDSA-signed base transactions before publication. Each fixes its own inputs, destination, amount and fee. The B+C payment spends only B and C, so it remains usable even if A has a different key.

**One 36-byte payload.** The payload contains a four-byte tag and a 32-byte hash. The hash binds three distinct anchor outpoints and their creation heights to a Merkle root covering the authorization messages and exact signed transaction IDs for all four choices. A two-coin sweep carries the missing anchor hash and the Merkle path for its choice in the witness. Nodes must verify the same committed anchor set, check that the sweep spends at least two distinct members and bind the choice and proof to the SHRINCS payment signature.

**If A is spent**, Alice selects B+C. She uses the saved B+C transaction exactly as signed. Removing A from the A+B+C transaction would invalidate its signatures. Assuming activation and the proposed 1,440-block mainnet delay, the original record qualifies at block 1,540. Alice does not restart the clock at block 500.

**Why only one sweep can confirm.** Every pair shares a coin with every other pair. Once B+C confirms, both A+B and A+C require a spent coin. If two anchors were already spent elsewhere, the remaining coin would need another valid record.

## Security considerations

- **Disclosure before the record.** PSTB relies on the old keys being secure when signing. Previously disclosed keys, shared wallet data and address reuse can defeat the timing assumption. No protocol rule identifies the rightful owner of a compromised key.
- **Disclosure after the record.** The old keys alone cannot authorize a different transaction under the same digest, assuming the hash commitments hold. A rival can prepare another record. An observer can also relay the original signed payment unchanged.
- **Loss of one key family.** Under enforcement, a migration key alone cannot replace the old signatures. Old keys alone cannot supply the SHRINCS signature for the committed root. An already completed sweep can be broadcast by anyone.
- **Why keep SHRINCS?** The signed base transaction already fixes the destination. SHRINCS adds a separate release decision after publication and binds the actual proof and spent outputs. Removing it would change who can release a leaked base transaction once a proof exists. The value of this extra control should be weighed against witness size and key recovery costs.
- **Exact bytes matter.** A different valid signature encoding or script serialization changes `X`. Reconstructing the same economic payment is insufficient. Signers must agree on the exact transaction before publication.
- **No cancellation or freeze.** A record creates no exclusive claim. Competing payments spending the same coin cannot both confirm on one active chain. A reorganization can undo confirmation. A node must revalidate proofs and activation state on the selected branch and avoid reusing stale validation results.

## Implementation and testing

The local experiment used DogeGo's legacy ECDSA, tagged hashes, transaction serialization and stateless SHRINCS routines. Across the seven input counts above, adding witness data preserved the base transaction ID and legacy signatures. Changing a payment amount, recipient script or input invalidated the original payment signatures. Changing the authorization output invalidated the legacy approval. The experiment used synthetic coins and proof branches. It did not exercise an enforcing PSTB node.

### Reproducible serialization vector

This fixture checks byte order, hashing and framing only. All hex values below use wire order. `G` is byte `01` followed by 31 zero bytes. The only input spends 100,000,000 base units at birth height 5. Its previous script is the standard P2PKH script for the compressed public key in `K`. Here `K` denotes the complete encoded `list(K)`. `TX` is the signed base transaction and `CAR` the stripped carrier.

Use `h = 100`, position 1, output index 0 and depth 12. Sibling `i` is SHA256 of the single byte `i`, for 0 through 11. `MR` is the resulting synthetic Merkle root. `D` is the digest before SHRINCS signing. The artificial destination and ancestor do not describe a live payment.

```text
P=090909090909090909090909090909090ddc07e7ea91fd3ff3165afac3551400269820b100cf3734a150db6dfd2d55e8
R=292a330f6260fd34b2439553dbed6d217ac412cc99f4b6ff8539c6a18a930610
K=012102d0eb739c7f63100cf4dfee071350f8a950828033a68d9d8126fc8f5f63614f62
M=45da5c19be803284d2eb18b9a830dbfc17c3a7a0c9ff4127ad7267b5be14dd51
TX=02000000010100000000000000000000000000000000000000000000000000000000000000000000006b4830450221008bc3c603a2471304e1158183e51d4d7a2fb192e3cd0d8a649fbdc8824b389ff4022070fd2a9a2b0e076ea29fbbc13ffd481920a9abd8db1e540c2ce0185c64718167012102d0eb739c7f63100cf4dfee071350f8a950828033a68d9d8126fc8f5f63614f62fdffffff02c09ee6050000000022522006000000000000000000000000000000000000000000000000000000000000000000000000000000226a2045da5c19be803284d2eb18b9a830dbfc17c3a7a0c9ff4127ad7267b5be14dd5131000000
X=ebaf2de3f109e71f3043860d010fadbf8800c1f3447e6c97f6143de4cecf4a8c
C=090aaa5f3ea08472bd551cf5a601d2f4e7c0fb0830ed465d021c548b0fb33ac7
CAR=01000000014d00000000000000000000000000000000000000000000000000000000000000000000006b483045022100f78388a3e1ea3918af4a79db64efbdba9d2e1602738cec21c85150de31f9325b022026605dcb1d8f6b79b63f5b5582c8dd9b9cb52aa5ca58e5fe9a191ebbb44cc0e901210388e30ca5c6425d391faae7395014a99bd55b767439fba0d459c0c985089703c2ffffffff020000000000000000266a2450535442090aaa5f3ea08472bd551cf5a601d2f4e7c0fb0830ed465d021c548b0fb33ac7c09ee605000000001976a914fa0de4b49c911d41163f0fee76732e66406b4f9f88ac00000000
MR=2028046fe9e2e01807ce4ad0adf8b1c8d490478561f552929859e81b3ba6e004
D=51acf3792a7d4c05f5333743058e5f84f35662b4370b72ab880e39163ce60824
```

### Before activation

- Publish independent end-to-end vectors for both SHRINCS modes, including valid and invalid blocks. Check legacy ECDSA digests against Dogecoin Core and cross-check the byte vector with a second implementation.
- Test the activation boundary, old-node acceptance, reorgs across activation, mixed inputs, P2PKH payouts, early disclosure and pre-signed transactions under old rules.
- Test malformed and oversized proofs, wrong networks, missing keys, changed scripts, repeated keys, overlapping batches, conflicting spends and competing records before and after maturity.
- Measure worst-case block validation, relay and mining cost. Review the shared budget, standardness, fee recovery, proof availability for pruned wallets and scheduling across restarts.
- Obtain independent review of signature binding, the threat model, backup procedures and the choice between PSTB and PMKB. Set deployment parameters only after that review.

## References

- [DIP-P2MR — prerequisite witness and policy rules](DIP-P2MR.md)
- [DIP-PMKB — alternative joint approval design](DIP-PMKB.md)
- [Dogecoin Core legacy signature serialization](https://github.com/dogecoin/dogecoin/blob/master/src/script/interpreter.cpp)
- [BIP 141 — transaction IDs, witness and weight](https://bips.dev/141/)
- [BIP 327 — MuSig2](https://bips.dev/327/)
