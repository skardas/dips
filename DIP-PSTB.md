# PSTB — Pre-Signed Transaction Binding

**Draft for discussion · Proposed soft fork after [P2MR](DIP-P2MR.md) · No activation date**

## What changes?

PSTB lets owners move pay-to-public-key-hash (P2PKH) coins to a new post-quantum key. The old keys sign in advance. The final transaction is called a **sweep**. **The old keys do not pick a recipient. They hand the coins to a new migration key.** The sweep has exactly one output, and it pays to that key's own P2MR address. After the sweep, the owner pays anyone, at any time and with any fee, with an ordinary P2MR spend.

1. **Sign.** Make a new migration key P. Each legacy key signs a template with one output: all the coins go to P's own address. Keep the signed template private.
2. **Commit.** The commitment holds the hash of the signed template. So only someone who holds every legacy private key can make it. The owner or a sponsor funds it. This output holds real DOGE.
3. **Wait, then sweep.** After the delay, add the commitment as the last input. The migration key signs the complete sweep. The coins are now post-quantum coins of P.
4. **Pay, when you like.** P spends the coins with a normal P2MR transaction. The owner chooses the recipient and fee for that payment.

Nodes check the commitment in the set of unspent transaction outputs (UTXOs). Its creation height proves its age. The wallet needs no historical transaction or Merkle proof. Each unused commitment stays in the UTXO set until a sweep or a [delayed refund](#5-delayed-refund) spends it.

**Owners can prepare while ordinary P2PKH payments still work.** At the mandatory migration height, the network stops accepting new P2PKH outputs. Owners with mature commitments can spend in that very block. Other owners still wait for their own commitments. Existing coins have no migration deadline.

## Example

Alice has 100 DOGE in old coins. In the preparation phase her wallet makes a migration key and signs the template: 100 DOGE to the migration key's address. A sponsor funds a 0.5 DOGE commitment. The sponsor pays the funding transaction fee separately.

After the wait, Alice sends the sweep. Its fee is the 0.5 DOGE commitment. Her 100 DOGE now sit at the migration key's P2MR address. Later she pays a shop 20 DOGE from there, like any other P2MR payment.

The wait counts from the block h in which the commitment is confirmed. The sweep can be spent from block max(H_S, h + N). On mainnet N is 1,440 blocks, about one day. So a commitment funded early in the preparation phase can be spent right at H_S, and one funded less than N blocks before H_S waits until h + N.

## Consensus rules

### Deployment and scope

Set two heights in one deployment. Let `H_P` be the P2MR activation height, `H_C` the first protected commitment block and `H_S` the first mandatory migration block. Let `h` be the commitment's confirmation height on the candidate branch. The proposed delay `N` is 1,440 blocks on mainnet, 144 on testnet and 10 on regtest.

```text
H_P < H_C < H_S
H_S - H_C >= N
H_S - 1 < 500,000,000
first sweep block = max(H_S, h + N)
```

Both heights must be fixed before signing begins. Choose a window longer than N to allow time to fund, confirm and recover from reorganizations. The formula assumes all other rules, including coinbase maturity, pass.

**Before H_C.** P2MR treats d6 as a reserved leaf. Do not fund it. Outputs confirmed before H_C never qualify as PSTB commitments. Determine deployment state from the candidate parent. Require active P2MR and [BIP 68](https://bips.dev/68/) rules. This deployment assigns d6 with control byte d7.

Both phases inherit [P2MR's legacy script and sequence rules](DIP-P2MR.md#legacy-script-and-sequence-rules), including NULLDUMMY. BIP 68 must already apply to all eligible transactions by H_C. Checking only the age of a d6 output is not enough. A regtest deployment uses the P2MR activation boundary for BIP 68, even when ordinary CSV signaling has not completed.

**Phase 1, H_C through H_S − 1.** Activate the d6 rules. A d6 spend must be a valid [delayed refund](#5-delayed-refund). Reject sweeps, even if the commitment has aged N blocks. Apply the shared verification budget to refunds. Ordinary P2PKH inputs, payments, change and mining rewards remain valid. No general opcode changes.

**Phase 2, from H_S.** Apply all of the following rules.

1. Reject new exact P2PKH outputs (`76 a9 14 <20 bytes> 88 ac`), including change, zero-value outputs and Dogecoin coinbase payouts. This does not apply to the AuxPoW parent coinbase.
2. For each non-coinbase transaction, inspect the actual spent outputs and revealed native P2MR leaves. **Any exact P2PKH input requires the full sweep below.** Every d6 spend must be either the last input of a valid sweep or the only input of a valid delayed refund under section 5. Reject any other combination. Other transactions keep their existing rules.
3. For both paths require `h >= H_C`. For a sweep require `candidate_height >= max(H_S, h + N)`. Recheck the selected branch after a reorganization. Mempools and miners apply the rules for the next block.

A first-DIP node already accepts the mixed transaction with empty legacy witnesses and a native reserved leaf that satisfies the root check. PSTB tightens that leaf's rules and P2PKH spends. Earlier relay policy may still reject it. Compatibility must be tested with actual binaries.

### Encoding and sweep transaction shape

Use canonical CompactSize `CS`, `V(x) = CS(len(x)) || x`, and the [P2MR tagged hash T](DIP-P2MR.md#single-leaf-commitment). Concatenate in wire order. Integer widths are little-endian. Hashes are raw bytes. Hex constants are bytes. Use standard Dogecoin money ranges, checked sums and minimal pushes. Reject unexpected fields, lengths, trailing bytes and noncanonical encodings. All tags in this document start with `DogePQ/PSTB/`.

P is the 48-byte SHRINCS migration key. R is its [policy B root](DIP-P2MR.md#single-leaf-commitment). G is the genesis hash.

| Field | Required value |
|---|---|
| Version, locktime | 2, exactly H_S − 1. |
| Inputs 0 to n−1 | n ≥ 1 distinct exact P2PKH prevouts in the signed order. Sequence 0xfffffffe on every legacy input. Empty witness. |
| Each legacy scriptSig | Exactly two minimal pushes: a strict DER ECDSA signature ending in **0x81** and the corresponding serialized public key. Keep legacy-valid key encodings. |
| Last input n | Exactly one native P2MR d6 commitment. Empty scriptSig, sequence exactly N, witness below. |
| Outputs | **Exactly one.** Its script is exactly `52 20 || R`. Its value is positive. Ordinary output checks apply. |
| Commitment witness | Exactly three items `[signature, body, d7]`. No annex or siblings. Apply first-DIP framing and item limits. |

### Legacy signature protection

Each legacy key signs with **SIGHASH_ALL | SIGHASH_ANYONECANPAY (0x81)**. Use the ordinary legacy signature algorithm. For legacy input i, the signature covers:

- the version and the locktime H_S − 1,
- its own outpoint, script and sequence 0xfffffffe,
- **the one output: its value and its script `52 20 || R`**.

It does not cover the other inputs. So the commitment input can be added later.

For every sweep, enforce the [BIP 66](https://bips.dev/66/) strict DER rules on each legacy signature, including the length checks with its trailing hash type byte. Require that byte to be exactly `0x81`. Apply this rule even below the network's usual BIP 66 height. Keep ordinary ECDSA verification. This does not change the rules for unrelated legacy transactions.

**How this hands the coin over.** A legacy P2PKH signature cannot sign a free message. It can only cover fields of the transaction. The output script holds R, the hash of the migration key. So a signature that covers this output says: this coin goes to P and to nobody else. A copied signature is valid only in a transaction that pays the same value to the same R.

**The height lock.** Use `nLockTime = H_S − 1` and `nSequence = 0xfffffffe` on **every** legacy input. Each signer must check these values against the agreed network schedule before signing. The 0x81 signature covers the transaction locktime and its own sequence. The sequence keeps the absolute lock active even before the commitment input exists. It turns off relative locks on that legacy input. The commitment input has its own separate relative lock.

Ordinary transaction finality prevents inclusion before H_S. From H_S, the full sweep rules apply to every P2PKH spend. The template alone cannot qualify. Keep all signed bytes private until release. A height lock cannot hide a public key that was already shown. It cannot stop the owner from signing another transaction.

### 1. Sign the template offline

Choose a migration key P and derive R. Prefer a fresh key for privacy. Build the template T0: the sweep without its last input.

```text
T0 = version 2, locktime H_S − 1,
     inputs  : the n legacy inputs, each with sequence 0xfffffffe
     outputs : one output, value V, script 52 20 || R
```

Each legacy key signs its input with 0x81. Let L be the sum of the legacy input values and F the value of the commitment spent by the sweep.

```text
sweep fee = L + F − V
```

Consensus requires V > 0 and a nonnegative sweep fee. Wallets should set V = L so that the sweep fee equals F. A smaller V adds the difference to the fee. If V exceeds L, part of F goes to the output. The funding transaction pays its own fee separately.

Every signer must check R, V and the other inputs on its own. The 0x81 flag alone does not prove who owns the other inputs.

```text
X = SHA256d(stripped serialization of T0, with all scriptSigs)
C = T("DogePQ/PSTB/Record", G || X)
```

X is the transaction id of T0. T0 leaves out the last input completely and encodes the count n. There is no placeholder input, witness marker, flag or stack. Keep every scriptSig byte. T0 is a private signing template, never a broadcast transaction. Adding the last input keeps the legacy signatures valid. Adding, removing or reordering a legacy input changes X.

C is the only plan hash. T0 already holds the outpoints, the public keys, the signatures and R, so no other hash is needed.

**What the commitment proves.** X covers the signatures. A commitment that will pass needs a valid signature from every legacy key. A public key alone is not enough. Someone who gets a signed template can also build such a commitment without the private keys. But that sweep still pays only to R, and it still needs a release signature from P.

### 2. Create the spendable commitment

```text
body = C || P                                     # always 80 bytes
root = T("TapLeaf", d6 || V(body))
scriptPubKey = 52 20 || root                      # 34 bytes
```

The publisher needs only this script and a value. A dedicated payment, an unrelated transaction or a Dogecoin coinbase can create the output. The funding transaction must satisfy the active rules on its own. The value may be any positive amount. A sweep counts it as an input. A refund returns it to the migration key minus the refund fee. Dust, relay and sponsorship terms are separate wallet matters. The wallet checks the actual outpoint and value before relying on them. No separate publisher signature is needed.

The body holds the 48-byte migration key P. For every d6 spend, sweep or refund, the signing key is P from the body, and R is the policy B root of that P. There is no tag and no N in the body. The d6 leaf and the exact length of 80 bytes identify it, and the input's sequence carries N.

#### Why require a positive value?

- **UTXO spam.** Each unused commitment occupies space in the UTXO set. Requiring a positive value ties up some DOGE for each usable commitment. Even one koinu meets this rule, so it offers limited protection against spam. Dust and relay policies remain separate.
- **Refunds.** A refund spends only the commitment and must return a positive amount to the migration address. A zero-value commitment could never do that. Wallets should allow enough for the refund fee and a remaining output that peers will relay.
- **Consensus compatibility.** PSTB checks the positive value when the commitment is spent. It uses the existing transaction format and ordinary UTXO accounting. This proposed soft fork adds no general ban on zero-value outputs.
- **Historical proofs.** The UTXO entry records the confirmation height used to check the delay. This works independently of the amount. No historical transaction lookup or Merkle inclusion proof is needed.

### 3. Check age and authorize release

Append the commitment as the last input. It must be unspent on the candidate branch. Require `0 < birth(i) < h` for every legacy input, where birth(i) is the height at which that legacy coin was created. Reject unknown heights.

The d6 rule fixes the commitment input's sequence to exactly N. Both the disable flag and the time flag must be clear. Enforce [BIP 68](https://bips.dev/68/) block-based relative locks. The age check fails at `h + N − 1` and passes at `h + N`. The sweep must also wait for H_S, so require `candidate_height >= max(H_S, h + N)`. Check coinbase maturity separately. Mempools check the next block.

The leaf enforces the delay directly. It uses the relative lock rules of [BIP 112](https://bips.dev/112/) and requires an exact sequence. It does not run a general script interpreter.

At release the owner adds the commitment input to T0. Then the migration key signs:

```text
coin(i) = amount:i64 || V(previous_scriptPubKey)
Y = SHA256d(stripped serialization of the complete sweep including the last input)
D = T("DogePQ/PSTB/Release",
      G || Y || CS(n+1) || coin(0) || ... || coin(n))
```

Use D as the signer digest under the [P2MR SHRINCS profile](DIP-P2MR.md#shrincs-context-and-signer-encoding), with the same context, indicator and exact signature lengths. This covers the chosen commitment outpoint and all actual spent amounts and scripts. coin(n) is the commitment output, so it already holds `52 20 || root`. D needs no separate root. The witness itself is not part of Y. A different outpoint with the same root needs a new release signature and its own age check.

**Why the migration key must sign.** The output is already fixed by C, but this signature is still needed. Each 0x81 signature covers only its own input and the one output. Suppose the owner hands over two coins in two plans, to the same R and with the same value V. Without this signature, anyone could put both inputs into one transaction with one output of V. The second coin would go to fees. D covers the complete sweep, so only the exact sweep that P accepted is valid. The signature also shows that the new key works before the coins move to it.

### 4. Validate the sweep

1. Apply the shared block precheck below. Check the shape above, all normal input and output rules, sequence locks, maturity and the activation state of the candidate branch. Never take eligibility from a height that the transaction supplies.
2. Take P from the body. Require that the one output pays `52 20 || R`, where R is the policy B root of P.
3. Remove only the last input and reserialize to get T0. Compute X and C. Require that C equals the first 32 bytes of the body, and that the root of the body equals the commitment program. Apply the common P2MR root and control checks.
4. Check each legacy ECDSA signature against the complete sweep with exactly 0x81. Verify the SHRINCS signature against P and D. Reject any failure. Include the last input's value in the input total when calculating the fee.
5. Spend all inputs with the ordinary UTXO and undo rules. Recheck after disconnects and on each candidate branch. Cache entries must respect spent data, witness, activation and branch context. No historical transaction lookup, Merkle proof, separate commitment index, new block header field or extra coinbase commitment is needed.

### 5. Delayed refund

Every commitment can be refunded. A refund has no legacy input, so a node cannot rebuild C there. The body holds C and P in clear, so the node can still check the root and the key. The refund always pays to the migration key's own address. It never moves the old coins. Funding a commitment gives no refund right by itself.

| Network | First sweep | First refund |
|---|---:|---:|
| Mainnet | max(H_S, h + 1,440) | h + 43,200 (about 30 days) |
| Testnet | max(H_S, h + 144) | h + 4,320 |
| Regtest | max(H_S, h + 10) | h + 300 |

A refund can mature during preparation if the window is long enough. It does not depend on H_S. Apply ordinary coinbase maturity in addition to both delays. A refund requires **all** of these checks.

1. Spend exactly one confirmed native P2MR d6 output created at or after H_C. Require transaction version 2, an empty scriptSig, sequence exactly **30 × N** and candidate height at least h + 30 × N. Enforce block-based relative locks. Reject any extra or disabled sequence bits. Nobody can shorten the delay.
2. Any locktime is allowed, because P signs it. Ordinary finality rules still apply.
3. Require exactly three witness items `[signature, body, d7]` with no annex or siblings. Require the exact 80-byte body and a d6 leaf hash that matches the spent program. Treat C as opaque bytes. Take P from the last 48 bytes of the body and derive R as its policy B root.
4. Require exactly one output with script `52 20 || R` and a positive value. The ordinary value rule keeps it at most the spent amount. The difference is the fee. A refund cannot send the money elsewhere or add legacy inputs, change, data or more funding inputs.
5. Verify the ordinary P2MR SHRINCS profile with key P over the digest below. Y_f covers the input outpoint, the locktime and the returned amount. coin(0) covers the actual previous amount and script.

```text
Y_f = SHA256d(stripped serialization of the refund transaction)
D_f = T("DogePQ/PSTB/Refund", G || Y_f || coin(0))
```

6. Apply the normal UTXO, undo and branch checks. After a reorganization, check the age and the unspent status again for the next block. A refund and a sweep that spend the same commitment conflict, even in the same candidate block.

The first confirmed spend uses up the commitment. A pending refund cannot cancel a broadcast sweep. Each funding of the same plan has its own outpoint and age.

### Verification budget

Keep the [shared precheck](DIP-P2MR.md#block-wide-budget-precheck), weight, stripped-size and legacy sigop limits. Each 0x81 preimage holds one legacy input and the one 43-byte output:

```text
L_bound = 4 + 1 + 41 + 25 + 1 + 43 + 4 + 4 = 123
cost    = Q + n * ceil(L_bound / 512) = Q + n
```

Q is 200 for stateful and 750 for stateless SHRINCS. Read the mode from the signature indicator. A refund costs Q. For a sweep, charge Q to the commitment input and n to the transaction. Count d6 once. Use checked 64-bit arithmetic. Enforce the [P2MR limits](DIP-P2MR.md#shared-verification-budget) before starting or queuing any signature check.

The cost grows only in a straight line with n. A stateless sweep fits 39,250 legacy inputs by cost, so the block size limit binds first. A regtest block held one sweep with 6,700 legacy inputs.

## Wallet operation and security

- **Before signing**, check that H_C is enforced and that both heights are fixed on the intended network. Check the legacy locktime, every sequence, R and V. Do not postpone H_S after collecting signatures. Old signatures keep their original locktime even if the network changes its schedule.
- **The migration key owns the coins after the sweep.** Back up P before you fund the commitment. For a key that will hold coins for a long time, prefer a stateless key. A stateful key has few signatures, and each release, refund and later payment uses one. Never restore an old backup of a stateful key and sign again: using one position twice can show the key.
- **Before funding**, check the template and the commitment value. Calculate the sweep fee from L, F and V. Check the verification cost and relay limits. Keep T0 and the signing state of P private. Back up the funding outpoint.
- **For a given template and funding outpoint, the sweep fee is fixed.** The Core wallet defaults to V = L and limits V to at most L. This limit is wallet policy.
- **Do not let a sweep wait.** Sending the sweep shows the public keys. If it stays unconfirmed for more than N blocks, an attacker who can break a key has time to make a commitment and compete. If the fee is too low, check whether [CPFP](#optional-cpfp) is available. Another option is to fund the same template with a larger commitment. The new outpoint requires its own wait and release signature.
- **Reorganizations near H_S.** If a reorganization goes back below H_S, coins whose keys a sweep has shown can be spent by ordinary P2PKH rules again. Wait some blocks after H_S before the first sweep. If the tip falls below H_S, stop releasing sweeps and recheck any pending transactions. Below H_C, d6 is reserved again. Stop funding and check every affected outpoint before you continue.
- **After any reorganization**, check the age again. Check that every legacy coin is still older than the commitment. A different funding outpoint needs a new release signature.
- **Fund from post-quantum coins.** A funding transaction that spends a P2PKH coin shows that address's public key. If a coin of the plan sits at the same address, it loses its protection. Fund the commitment from P2MR coins or through a sponsor. A sponsor does not get the commitment value back.
- **Keep the signed template private.** Its signatures do not expire. Anyone who gets it can only make a sweep that pays the same value to P, and still needs a release signature from P.
- **Reusing a migration key.** The same migration key P may be used for multiple commitments, even when different templates have the same output value. Each distinct sweep requires a separate SHRINCS release signature covering the complete transaction. Wallets must enforce stateful signing limits and must never reuse a stateful signature index.
- **The signed template is needed for the sweep.** Keep it with the wallet backup. If it is lost, the legacy keys can sign again, but that needs a new commitment and a new wait.
- **Before release**, check all inputs and the active chain again. Wait for every batch that shares a key. A commitment does not reserve the coins. Earlier key exposure, censorship or a competing payment can still win.
- **To retry**, rebroadcast identical bytes. Follow the [P2MR signing rules](DIP-P2MR.md#wallet-safety). A new plan cannot cancel a released sweep.
- **To recover unused funding**, stop automatic submission and check the outpoint. Then sign the refund with the migration key after 30 × N blocks. It pays to that key's own P2MR address, minus fees. Nothing happens automatically.

### Optional CPFP

The owner can use the migration key to spend the unconfirmed sweep output in a child transaction. A child with a higher fee rate raises the combined fee rate without changing the sweep, its signatures or its original fee.

```text
package fee rate = (sweep fee + child fee) / (sweep vsize + child vsize)
```

- If a node already has the sweep in its mempool, send the child on its own.
- If the sweep falls below the node's fee floor, a node with PSTB package support can accept the sweep and child together. A peer without this support may reject the sweep and never relay the pair.

In the experimental Core wallet, `createpstbcpfp` signs the child without broadcasting it. The child returns V minus the child fee to the same migration address. To submit both transactions, pass the sweep first and the child second to `submitpackage`.

For package admission, the sweep must spend confirmed inputs and pass all checks other than the fee floor. The child's only input must spend output 0 of the sweep. The child must meet its own fee floor. For the combined virtual size, the total fee must meet the higher of these two thresholds:

1. The minimum relay fee plus applicable dust fees for both transactions.
2. The current mempool minimum fee.

These are optional mempool and relay policies. Local acceptance does not guarantee relay or mining. CPFP cannot shorten the commitment delay.

## Open questions

- Should the template be allowed to hold a second output, for change or for a direct payment signed by the legacy keys?
- Several owners who share one sweep must share one migration key. Should there also be a form where the legacy keys sign a fixed final recipient?

## Before activation

Check both spending paths against independent implementations and P2MR-only nodes. Test the block before and the block at each activation height. Review fees, rollback across both boundaries, and the signed height lock. Test reorganization handling, maturity, competing spends and resource limits.

Compare identical AuxPoW candidates on the same parent across implementations. Include a valid sweep below the usual regtest BIP 66 height, a malformed DER signature with the correct hash type, and a wrong hash type. Check that rejected blocks leave both tips unchanged. Check DER framing separately from the record and release signatures.

Also test:

- copied legacy signatures with another commitment and with another migration key (the sweep must fail, or pay the owner's key only),
- a commitment made from public keys alone, without valid signatures (it must not sweep),
- a subset of the inputs, an added input and another order (all must fail the record check),
- two templates for the same key and value, merged into one sweep (it must fail the release signature),
- two outputs, a data output, an output to another root, a P2PKH output and a zero value (all must fail),
- hash types 0x02, 0x82, 0x83 and 0x01, a changed signature encoding and locktime 0 (all must fail),
- the template alone, without the commitment, before and after H_S (it must fail),
- a witness with four items, a body that is not 80 bytes, a body whose key did not sign, a refund signed by another key and a refund that pays to another script (all must fail),
- a refund with a nonzero locktime that P signed (must pass),
- a commitment funded with a small and with a large value (both sweeps and both refunds must work).

## Appendix: rejected signature types

Other legacy signature types were studied and rejected.

- *0x83 (SINGLE | ANYONECANPAY) with one `6a 20 <hash>` output per legacy input.* The recipient is free inside the sweep, but it costs 43 bytes per input.
- *0x02 (NONE), signed after funding.* No extra bytes and a free recipient, but no proof of possession: the commitment can be made with the public keys alone.
- *0x82 (NONE | ANYONECANPAY).* Not safe. The signature names no key. Once a sweep is broadcast, anyone can copy a signature, fund their own commitment and sweep that coin after N blocks.

## References

- [Common P2MR rules](DIP-P2MR.md)
- [Dogecoin legacy signature serialization](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/script/interpreter.cpp)
- [Transaction locktime](https://bips.dev/65/#motivation), [BIP 66](https://bips.dev/66/), [BIP 68](https://bips.dev/68/), [BIP 112](https://bips.dev/112/) and [BIP 141](https://bips.dev/141/)
