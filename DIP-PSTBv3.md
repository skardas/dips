# PSTB v3 — Pre-Signed Transaction Binding with a handover to the migration key

**Draft for discussion · Work in progress · Proposed soft fork after [P2MR](DIP-P2MR.md) · No activation date**

This draft changes [PSTB v2](DIP-PSTB.md) in one way: **the legacy keys do not pick a recipient. They hand the coins to a new post-quantum migration key.** The sweep has exactly one output, and it pays to that key's own address. After the sweep, the owner pays anyone, at any time and with any fee, with an ordinary P2MR spend.

The commitment still proves possession of every legacy key, as in v2. It still needs no Merkle proof. A v3 sweep has no authorization output, so it is 43 bytes smaller than a v2 sweep.

Only the differences from v2 are fully written here. Where this draft says "as in v2", apply the v2 rule with the v3 tags below.

## What changes?

In v2, each legacy key signs the whole payment, and one extra data output names the plan. The recipient and the fee are fixed before the wait.

[PMKB](DIP-PMKB.md) lets the owner choose the recipient later. But a node must check a proof that a block contains the record.

In v3:

1. **Sign.** Make a new migration key P. Each legacy key signs a template with one output: all the coins go to P's own address.
2. **Commit.** The commitment holds the hash of the signed template. So only someone who holds every legacy private key can make it. The owner or a sponsor funds it.
3. **Wait, then sweep.** After the delay, add the commitment input. The migration key signs the complete sweep. The coins are now post-quantum coins of P.
4. **Pay, when you like.** P spends the coins with a normal P2MR transaction. The recipient and the fee are free.

| Question | PSTB v2 | PSTB v3 |
|---|---|---|
| What does each legacy key sign? | The full payment and the M output (0x81). | One output to the migration key (0x81). |
| What does the signature say? | "Pay these recipients." | "The migration key now owns this coin." |
| When do the legacy keys sign? | Before the commitment. | Before the commitment. |
| Proof of possession in the commitment? | Yes. | Yes. |
| Outputs of the sweep | Payments, then one 43-byte M output. | Exactly one: the migration key's address. |
| When is the final recipient chosen? | Before the wait. | After the sweep, by the migration key. |
| Sweep fee | Fixed at signing. | The commitment value, chosen at funding. |
| Plan hashes | M (optionally with refund) and C. | C only. |
| Commitment value | Fixed in the plan. | Any positive value. |
| Commitment body | 40 or 72 bytes. | Always 72 bytes. |
| Delayed refund | Optional, with a separate refund key. | Always possible. The migration key signs it. |
| Merkle proof? | No. | No. |

## Example

Alice has 100 DOGE in old coins. In the preparation phase her wallet makes a migration key and signs the template: 100 DOGE to the migration key's address. A sponsor funds a 0.5 DOGE commitment.

After the wait, Alice sends the sweep. Its fee is the 0.5 DOGE commitment. Her 100 DOGE now sit at the migration key's P2MR address. Later she pays a shop 20 DOGE from there, like any other P2MR payment.

## Consensus rules

### Deployment and scope

Use the v2 heights, delay and phases: `H_P < H_C < H_S`, `H_S − H_C ≥ N`, and N is 1,440 blocks on mainnet, 144 on testnet and 10 on regtest. Use the reserved d6 leaf with control byte d7. Require active P2MR rules, NULLDUMMY and [BIP 68](https://bips.dev/68/) as in v2.

v3 is a **separate deployment**. It cannot be active at the same time as v2 or PMKB. All tags use `v3`, so a v2 sweep never validates under v3.

**Phase 1 (H_C to H_S − 1)** and **phase 2 (from H_S)** follow v2. In phase 2, any exact P2PKH input requires the full v3 sweep below. Every d6 spend must be the last input of a valid sweep or the only input of a valid refund.

### Encoding and sweep transaction shape

Use the v2 encoding rules: canonical CompactSize `CS`, `V(x) = CS(len(x)) || x`, the [P2MR tagged hash T](DIP-P2MR.md#single-leaf-commitment), little-endian integers and raw hash bytes.

P is the 48-byte SHRINCS migration key. R is its [policy B root](DIP-P2MR.md#single-leaf-commitment). G is the genesis hash.

| Field | Required value |
|---|---|
| Version, locktime | 2, H_S − 1. There is no locktime-zero form. |
| Inputs 0 to n−1 | n ≥ 1 distinct exact P2PKH prevouts in the signed order. Sequence 0xfffffffe. Empty witness. |
| Each legacy scriptSig | Exactly two minimal pushes: a strict DER ECDSA signature ending in **0x81** and the serialized public key. |
| Last input n | Exactly one native P2MR d6 commitment. Empty scriptSig, sequence exactly N, witness below. |
| Outputs | **Exactly one.** Its script is exactly `52 20 || R`. Its value is positive. |
| Commitment witness | Exactly four items `[P, signature, body, d7]`. No annex or siblings. |

### Legacy signature protection

Each legacy key signs with **SIGHASH_ALL | SIGHASH_ANYONECANPAY (0x81)**, as in v2. Use the ordinary legacy signature algorithm. For legacy input i, the signature covers:

- the version and the locktime H_S − 1,
- its own outpoint, script and sequence 0xfffffffe,
- **the one output: its value and its script `52 20 || R`**.

It does not cover the other inputs. So the commitment input can be added later.

Enforce [BIP 66](https://bips.dev/66/) strict DER on every legacy signature, as in v2, and require the hash type byte to be exactly 0x81. This does not change the rules for unrelated legacy transactions.

**How this hands the coin over.** A legacy P2PKH signature cannot sign a free message. It can only cover fields of the transaction. The output script holds R, the hash of the migration key. So a signature that covers this output says: this coin goes to P and to nobody else. A copied signature is valid only in a transaction that pays the same value to the same R.

The locktime works as in v2. The sweep cannot confirm before H_S, and from H_S every P2PKH spend must be a full sweep.

### 1. Sign the template

Choose a fresh migration key P. Build the template T0: the sweep without its last input.

```text
T0 = version 2, locktime H_S − 1,
     inputs  : the n legacy inputs, each with sequence 0xfffffffe
     outputs : one output, value V, script 52 20 || R
```

Each legacy key signs its input with 0x81. Wallets should set V to the sum of the legacy coins; then the fee of the sweep is the commitment value. Consensus only requires that V is positive and that the sweep pays a fee of zero or more.

```text
X = SHA256d(stripped serialization of T0, with all scriptSigs)
C = T("DogePQ/PSTB/v3/Record", G || X)
```

C is the only plan hash. T0 already holds the outpoints, the public keys, the signatures and R, so no other hash is needed.

**What the commitment proves.** X covers the signatures. A commitment that will pass needs a valid signature from every legacy key. A public key alone is not enough. Someone who gets a signed template can also build such a commitment without the private keys, but that sweep still pays only to R and still needs a release signature from P.

### 2. Create the spendable commitment

```text
body = 50 53 54 42 || N:u32 || C || R             # always 72 bytes
root = T("TapLeaf", d6 || V(body))
scriptPubKey = 52 20 || root                      # 34 bytes
```

Funding rules are the same as in v2, with one change: the value may be any positive amount. The sweep adds it to the fee, and a refund returns it.

For every d6 spend, sweep or refund, require that the last 32 bytes of the body equal the policy B root of the witness key P.

### 3. Check age and authorize release

Age rules are the same as in v2. The commitment input's sequence is exactly N, and `candidate_height ≥ max(H_S, h + N)`. Require `0 < birth(i) < h` for every legacy input.

At release the owner adds the commitment input to T0. Then the migration key signs:

```text
Y = SHA256d(stripped serialization of the complete sweep including the last input)
D = T("DogePQ/PSTB/v3/Release",
      G || Y || CS(n+1) || coin(0) || ... || coin(n) || root)
coin(i) = amount:i64 || V(previous_scriptPubKey)
```

Use D under the [P2MR SHRINCS profile](DIP-P2MR.md#shrincs-context-and-signer-encoding).

**Why the migration key must sign.** The output is already fixed by C, but this signature is still needed. Each 0x81 signature covers only its own input and the one output. Suppose the owner hands over two coins in two plans, to the same R and with the same value V. Without this signature, anyone could put both inputs into one transaction with one output of V; the second coin would go to fees. D covers the complete sweep, so only the exact sweep that P accepted is valid. The signature also shows that the new key works before the coins move to it.

### 4. Validate the sweep

1. Apply the shared block precheck. Check the shape above, all normal input and output rules, sequence locks, maturity and the activation state of the candidate branch.
2. Require that the body ends with the root of P, and that the one output pays `52 20 ||` that same root.
3. Remove the last input to get T0. Compute X and C. Require that C equals the 32 bytes after N in the body, that the body's N is the network delay, and that the root of the body is the commitment program.
4. Check each legacy ECDSA signature against the complete sweep with exactly 0x81. Verify the SHRINCS signature against P and D. Include the last input's value in the fee.
5. Spend all inputs with the ordinary UTXO and undo rules. No historical transaction lookup, Merkle proof or extra index is needed.

### 5. Delayed refund

Every commitment can be refunded. A refund has no legacy input, so a node cannot rebuild C there. This is why the body also holds R in clear.

The refund follows [v2 section 5](DIP-PSTB.md#5-optional-delayed-refund) with R in place of F: one input, sequence exactly 30 × N, locktime 0 and exactly one output `52 20 || R`. So it pays only to the migration key's own address. P signs this digest:

```text
Y_f = SHA256d(stripped serialization of the refund transaction)
D_f = T("DogePQ/PSTB/v3/Refund", G || Y_f || coin(0))
```

### Verification budget

Each 0x81 preimage holds one input and the one 43-byte output:

```text
L_bound = 4 + 1 + 41 + 25 + 1 + 43 + 4 + 4 = 123
cost    = Q + n * ceil(L_bound / 512) = Q + n
```

Q is 200 for stateful and 750 for stateless SHRINCS. Enforce the [P2MR limits](DIP-P2MR.md#shared-verification-budget) before any signature check, as in v2. The cost grows only in a straight line with n, so the budget is no longer the limit: a stateless sweep fits 39,250 legacy inputs by cost. The block size binds first. A regtest block held one sweep with 6,700 legacy inputs.

## Wallet operation and security

- **The migration key owns the coins after the sweep.** Back up P before you fund the commitment. For a key that will hold coins for a long time, prefer a stateless key: a stateful key has few signatures, and each release, refund and later payment uses one. Never restore an old backup of a stateful key and sign again: using one position twice can show the key.
- **The fee of the sweep is fixed at funding.** It is the commitment value plus any part of the coins that T0 leaves out. Choose a commitment that covers a good fee. A child transaction from the migration key's output can raise the fee, but only if nodes accept the sweep into their mempool first.
- **Do not let a sweep wait.** Sending the sweep shows the public keys. If it stays unconfirmed for more than N blocks, an attacker who can break a key has time to make a commitment and compete. If the fee is too low, fund a new commitment for the same template with a higher value; this needs a new wait.
- **Reorganizations near H_S.** If a reorganization goes back below H_S, coins whose keys a sweep has shown can be spent by ordinary P2PKH rules again. Wait some blocks after H_S before the first sweep, as in v2.
- **Fund from post-quantum coins.** A funding transaction that spends a P2PKH coin shows that address's public key. If a coin of the plan sits at the same address, it loses its protection. Fund the commitment from P2MR coins or through a sponsor. A sponsor does not get the commitment value back.
- **Keep the signed template private.** Its signatures do not expire. Anyone who gets it can only make a sweep that pays the same value to P, and still needs a release signature from P. But do not sign two templates with the same key P and the same output value.
- **The signed template is needed for the sweep.** Keep it with the wallet backup. If it is lost, the legacy keys can sign again, but that needs a new commitment and a new wait.
- **To recover unused funding**, sign the refund with the migration key after 30 × N blocks. It pays to that key's own P2MR address.
- **Before release**, check all inputs and the active chain again. A commitment does not reserve the coins. A competing payment or earlier key exposure can still win.

## Open questions

- Should the template be allowed to hold a second output for change or for a direct payment, signed by the legacy keys as in v2?
- Should the multi-owner case keep the v2 form, with a fixed recipient?

## Before activation

Run the v2 checks for both paths. Also test:

- copied legacy signatures with another commitment and with another migration key (the sweep must fail, or pay the owner's key only),
- a commitment made from public keys alone, without valid signatures (it must not sweep),
- a subset of the inputs, an added input and another order (all must fail the record check),
- two templates for the same key and value, merged into one sweep (it must fail the release signature),
- two outputs, a data output, an output to another root, a P2PKH output and a zero value (all must fail),
- hash types 0x02, 0x82, 0x83 and 0x01, a changed signature encoding and locktime 0 (all must fail),
- the template alone, without the commitment, before and after H_S (it must fail),
- a 40-byte body, a refund signed by another key and a refund that pays to another script (all must fail),
- a commitment funded with a small and with a large value (both sweeps and both refunds must work).

## Appendix: rejected alternatives

Earlier drafts of v3 tried other signature types.

- *0x83 with one `6a 20 <M>` output per legacy input.* The recipient is free inside the sweep, but it costs 43 bytes per input.
- *0x02 (NONE), signed after funding.* No extra bytes and a free recipient, but no proof of possession: the commitment can be made with the public keys alone.
- *0x82 (NONE | ANYONECANPAY).* Not safe. The signature names no key. Once a sweep is broadcast, anyone can copy a signature, fund their own commitment and sweep that coin after N blocks.

## References

- [PSTB v2](DIP-PSTB.md), [PMKB](DIP-PMKB.md) and [common P2MR rules](DIP-P2MR.md)
- [Dogecoin legacy signature serialization](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/script/interpreter.cpp)
- [BIP 66](https://bips.dev/66/), [BIP 68](https://bips.dev/68/) and [BIP 112](https://bips.dev/112/)
