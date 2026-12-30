# PSTB v2 — Pre-Signed Transaction Binding

**Draft for discussion · Proposed soft fork after [P2MR](DIP-P2MR.md) · No activation date**

## What changes?

PSTB lets owners move pay-to-public-key-hash (P2PKH) coins by signing a payment in advance. The final payment is called a **sweep**.

1. **Sign privately.** Choose the old coins, recipient, fee and an optional refund key. Sign the payment template and keep it private.
2. **Fund the commitment.** The owner or a sponsor creates a separate output that commits to the signed template. This output holds real DOGE.
3. **Wait and spend.** After the delay, the owner signs the complete sweep with the migration key. The sweep spends the old coins and the commitment together.

Nodes check the commitment in the set of unspent transaction outputs (UTXOs). Its creation height proves its age. The wallet needs no historical transaction or Merkle proof. Each unused commitment stays in the UTXO set until a sweep or an [optional refund](#5-optional-delayed-refund) spends it.

**Owners can prepare while ordinary P2PKH payments still work.** At the mandatory migration height, the network stops accepting new P2PKH outputs. Owners with mature commitments can spend in that very block. Other owners still wait for their own commitments. Existing coins have no migration deadline.

## Example

Alice has 100 DOGE in old coins. A sponsor funds a 1 DOGE commitment. The sweep pays Bob 100.90 DOGE and leaves 0.10 DOGE as the miner fee. The sponsor pays the funding transaction fee separately.

Suppose preparation starts at block 1,000,000 and migration becomes mandatory at 1,020,160. This gives owners about two weeks at the target block rate. Alice funds her commitment at 1,010,000. It completes the 1,440-block wait at 1,011,440 and can be spent in block 1,020,160. A commitment funded at 1,020,000 must wait until 1,021,440. These are examples, not scheduled heights.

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

**Before H_C.** P2MR treats d6 as a reserved leaf. Do not fund it. Outputs confirmed before H_C never qualify as PSTB commitments. Determine deployment state from the candidate parent. Require active P2MR and [BIP 68](https://bips.dev/68/) rules. This deployment assigns d6 with control byte d7. It is incompatible with simultaneous PMKB enforcement.

Both phases inherit [P2MR's legacy script and sequence rules](DIP-P2MR.md#legacy-script-and-sequence-rules), including NULLDUMMY. BIP 68 must already apply to all eligible transactions by H_C. Checking only the age of a d6 output is insufficient. A regtest deployment uses the P2MR activation boundary for BIP 68, including when ordinary CSV signaling has not completed.

**Phase 1, H_C through H_S − 1.** Activate both d6 formats together. A d6 spend must be a valid [delayed refund](#5-optional-delayed-refund). Reject sweeps even if the commitment has aged N blocks. Apply the shared verification budget to refunds. Ordinary P2PKH inputs, payments, change and mining rewards remain valid. No general opcode changes.

**Phase 2, from H_S.** Apply all of the following rules.

1. Reject new exact P2PKH outputs (`76 a9 14 <20 bytes> 88 ac`), including change, zero-value outputs and Dogecoin coinbase payouts. This does not apply to the AuxPoW parent coinbase.
2. For each non-coinbase transaction, inspect the actual spent outputs and revealed native P2MR leaves. **Any exact P2PKH input requires the full sweep below.** Every d6 spend must be either the final input of a valid sweep or the sole input of a valid delayed refund under section 5. Reject any other combination, including the PMKB reserved witness. Other transactions retain their existing rules.
3. For both paths require `h >= H_C`. For a sweep require `candidate_height >= max(H_S, h + N)`. Recheck the selected branch after a reorganization. Mempools and miners apply the rules for the next block.

A first-DIP node already accepts the mixed transaction with empty legacy witnesses and a native reserved leaf satisfying the root check. PSTB tightens that leaf's semantics and P2PKH spends. It does not use or widen the [PMKB witness reservation](DIP-P2MR.md#p2pkh-witness-reservation). Earlier relay policy may still reject it. Compatibility must be tested with actual binaries.

### Encoding and sweep transaction shape

Use canonical CompactSize `CS`, `V(x) = CS(len(x)) || x`, and the [P2MR tagged hash T](DIP-P2MR.md#single-leaf-commitment). Concatenate in wire order. Integer widths are little-endian. Hashes are raw bytes. Hex constants are bytes. Use standard Dogecoin money ranges, checked sums and minimal pushes. Reject unexpected fields, lengths, trailing bytes and noncanonical encodings.

| Field | Required value |
|---|---|
| Version, locktime | 2, H_S − 1 for a protected template. See the compatibility rule below. |
| Inputs 0 through n−1 | n ≥ 1 distinct exact P2PKH prevouts in the signed order. Sequence 0xfffffffe on every protected input. Empty witness. |
| Each legacy scriptSig | Exactly two minimal pushes, a valid DER ECDSA signature ending in 0x81 and the corresponding serialized public key. Preserve legacy-valid key encodings. |
| Last input n | Exactly one native P2MR d6 commitment, empty scriptSig, sequence exactly N, witness below |
| Outputs | At least one payment followed by exactly one authorization output, last, value zero and script `6a 20 <M>`. No other OP_RETURN outputs. Ordinary output checks and the P2PKH ban apply. |
| Commitment witness | Exactly four items `[P, signature, body, d7]`. No annex or siblings. Apply first-DIP framing and item limits. |

### Legacy signature protection

For every sweep, independently enforce the [BIP 66](https://bips.dev/66/) strict DER encoding rules on each legacy signature, including the length checks with its trailing hash-type byte. Require that byte to be exactly `0x81`. Apply this rule even below the network's usual BIP 66 height and to both locktime forms. Keep ordinary ECDSA verification. This does not change signature policy for unrelated legacy transactions.

Use `nLockTime = H_S − 1` and `nSequence = 0xfffffffe` on **every** legacy input. Each signer must verify these values against the agreed network schedule before signing. The legacy 0x81 signature covers the transaction locktime and its own sequence. The sequence keeps the absolute lock active even before the funding input exists. It disables relative locks on that legacy input. The funding input has its own separate relative lock.

Ordinary transaction finality prevents inclusion before H_S. Starting at H_S, the full sweep rules apply to every P2PKH spend. The template alone cannot qualify. Keep all signed bytes private until release. A height lock cannot hide a disclosed public key or stop the owner from signing another transaction.

**Compatibility.** Only commitments confirmed at or after H_S may also use the original v2 form with locktime zero and sequence `0xffffffff` on every legacy input. Reject mixed forms and all other locktimes. New wallets must use the protected form in both phases. Use a fresh deployment for this draft. Earlier v2 builds cannot validate the new form.

### 1. Sign the payment template offline

Use a fresh 48-byte SHRINCS migration key P. Derive R as its [policy B root](DIP-P2MR.md#single-leaf-commitment). G is the genesis hash. Pick the exact positive commitment value B in base units. For each legacy input use its outpoint, UTXO creation height, amount, script and exact public key bytes. Include every row, even for repeated keys.

```text
prev(i) = prev_txid_wire || vout:u32
coin(i) = amount:i64 || V(previous_scriptPubKey)
row(i)  = prev(i) || birth(i):u32 || coin(i) || V(pk(i))
M0      = T("DogePQ/PSTB/v2/Authorization",
            G || R || B:i64 || N:u32 || CS(n) || row(0) || ... || row(n-1))
M       = M0                                      # original plan
M       = T("DogePQ/PSTB/v2/RefundPlan", M0 || F)  # refundable plan
```

For a refundable plan, choose a policy B refund key P_f and verify its 32-byte root F before signing. Prefer a fresh key separate from the migration key. Every legacy signer must check the refund owner, the fixed delay and the correct M variant. The actual body length selects the variant at validation. A publisher cannot substitute its own key on a valid sweep.

Build all outputs including M. Each legacy key signs with **SIGHASH_ALL | SIGHASH_ANYONECANPAY (0x81)**. Use the ordinary legacy signature algorithm. This commits each signer to its own input and every output, including M. Every signer must independently verify the ordered manifest behind M, the destination, B and the total fee. The flag alone does not authenticate the other inputs. Consensus reconstructs M and verifies it against the signed output.

```text
T0 = stripped serialization with exactly the n signed legacy inputs and all outputs
X  = SHA256d(T0)
C  = T("DogePQ/PSTB/v2/Record", M || X)
```

T0 omits the last input entirely and encodes the count n. There is no placeholder input, witness marker, flag or stack. Preserve every scriptSig byte. T0 is a private signing template, never a broadcast transaction. Adding the last input preserves the legacy signatures. Adding, removing or reordering a legacy input breaks the manifest check. Changing any signed input encoding also changes X.

### 2. Create the spendable commitment

```text
base = 50 53 54 42 || N:u32 || C
body = base                                       # original, 40 bytes
body = base || F                                  # refundable, 72 bytes
root = T("TapLeaf", d6 || V(body))
scriptPubKey = 52 20 || root                      # 34 bytes
```

The publisher needs only this script and B. A dedicated payment, an unrelated transaction or a Dogecoin coinbase can create the output. The funding transaction must independently satisfy the active rules. The wallet checks the actual outpoint and value before relying on them. Require B > 0 and exact equality to the committed value. Dust, relay and sponsorship terms are separate wallet considerations. No independent publisher signature is required for a sweep. A sponsor expecting a refund must verify the exact funding script against C, N and its own F before paying. The outer address alone does not prove the refund terms.

### 3. Check age and authorize release

Append the commitment as the last input. It must be unspent on the candidate branch. Require `0 < birth(i) < h` for every legacy input. Reject unknown heights.

The d6 rule fixes the commitment input's sequence to exactly N. Both the disable flag and the time flag must be clear. Enforce [BIP 68](https://bips.dev/68/) block-based relative locks. The age check fails at `h + N − 1` and passes at `h + N`. The sweep must also wait for H_S. Check coinbase maturity separately. Mempools evaluate the next block.

The leaf enforces the delay directly. It uses the relative lock semantics of [BIP 112](https://bips.dev/112/) and requires an exact sequence. It does not run a general script interpreter.

```text
Y = SHA256d(stripped serialization of the complete sweep including the last input)
D = T("DogePQ/PSTB/v2/Release",
      G || Y || CS(n+1) || coin(0) || ... || coin(n) || root)
```

Use D as the signer digest under the [P2MR SHRINCS profile](DIP-P2MR.md#shrincs-context-and-signer-encoding), with the same context, indicator and exact signature lengths. This authenticates the selected commitment outpoint and all actual spent amounts and scripts. The witness itself is excluded from Y. A different outpoint with the same root and value requires a new release signature and its own maturity check.

### 4. Validate the sweep

1. Apply the shared block precheck below. Enforce the transaction shape, all normal input and output rules, sequence locks, maturity and the selected branch's activation state. Never infer eligibility from a transaction-supplied height.
2. Reconstruct R and M using the actual UTXOs, signed keys, network and delay. Check the last output. Remove only the final input and reserialize to obtain X. Rebuild C, the complete body and the root. Require equality to the revealed body and to the native commitment program. Apply the common P2MR root and control checks.
3. Check each ordinary ECDSA signature against the complete transaction with exactly 0x81. Verify the SHRINCS signature against P and D. Reject any failure. Include the value of the last input when computing the fee.
4. Spend all inputs using ordinary UTXO and undo rules. Recheck after disconnects and on each candidate branch. Cache entries must respect spent data, witness, activation and branch context. No historical transaction lookup, separate commitment index, new block header field or extra coinbase commitment is needed.

### 5. Optional delayed refund

Alice may designate herself or a sponsor **before signing**. The designated party backs up the funding outpoint, C, the network, the refund address and the policy B signing backup. They can recover an unspent commitment without the signed template, migration secret or legacy public keys, even after the legacy coins have moved. The original 40-byte body has no such path. Funding a transaction confers no refund authority by itself.

| Network | First sweep | First refund for a 72-byte body |
|---|---:|---:|
| Mainnet | max(H_S, h + 1,440) | h + 43,200 (about 30 days) |
| Testnet | max(H_S, h + 144) | h + 4,320 |
| Regtest | max(H_S, h + 10) | h + 300 |

A refund can mature during preparation if the window is long enough. It does not depend on H_S. Apply ordinary coinbase maturity in addition to both delays. A refund requires **all** of these checks.

1. Spend exactly one confirmed native P2MR output created at or after H_C. Require transaction version 2, locktime 0, empty scriptSig, sequence exactly **30 × N** and candidate height at least h + 30 × N. Enforce block-based relative locks. Reject any extra or disabled sequence bits. Neither the sender nor the publisher can shorten the delay.
2. Require exactly four witness elements `[P_f, signature, body, d7]` with no annex or siblings. Require the exact 72-byte body, tag, network N and d6 leaf hash matching the spent program. Parse C as opaque bytes. Derive F from the supplied 48-byte SHRINCS public key P_f using the policy B root function and require equality to the final 32 bytes of body.
3. Require exactly one output with script `52 20 || F` and value strictly positive and at most the spent amount. The difference is the fee. A refund cannot redirect the money or add legacy inputs, change, data or additional funding inputs.
4. Verify the ordinary P2MR SHRINCS profile over the following domain-separated digest. The input outpoint and return amount are covered by Y_f. The actual previous amount and script are covered by coin(0).

```text
Y_f = SHA256d(stripped serialization of the refund transaction)
D_f = T("DogePQ/PSTB/v2/Refund", G || Y_f || coin(0))
```

5. Apply normal UTXO consumption, undo and branch checks. Re-evaluate age and unspent status for the next block after a reorganization. A refund and a sweep spending the same commitment conflict even if included in the same candidate block.

The first confirmed spend consumes the commitment. A pending refund cannot cancel a broadcast sweep. If a sponsor controls the refund key, the sponsor may recover the commitment once the delay passes. Each publication of the same plan has its own outpoint and age.

### Verification budget

Keep the [shared precheck](DIP-P2MR.md#block-wide-budget-precheck), weight, stripped-size and legacy sigop limits. For this draft retain a conservative legacy hashing allowance for all inputs even though each 0x81 preimage contains only one legacy input. O is the serialized output vector length including count and M. Q is 200 for stateful and 750 for stateless SHRINCS.

```text
L_bound = 8 + byte_length(CS(n+1)) + 41*(n+1) + O + 25 + 4
cost    = Q + n * ceil(L_bound / 512)
```

Charge Q only for a refund. For a sweep, charge Q to the commitment input and the remaining work to the transaction. Count d6 once. Use checked 64-bit arithmetic. Enforce the [P2MR limits](DIP-P2MR.md#shared-verification-budget) before starting or queuing any signature checks.

## Wallet operation and security

- **Before signing**, verify that H_C has been enforced and that both heights are fixed on the intended network. Verify the legacy locktime and every sequence. Do not postpone H_S after collecting signatures. Old signatures retain their original locktime even if the network changes its schedule.
- **Before funding**, verify the inputs, outputs, amount B and fee. The address alone does not identify the recipient's spending rule. Check both verification costs and relay limits. Keep T0, the migration key and its signing state private. Back up the funding outpoint.
- **Before release**, check all inputs and the active chain again. Wait for every batch that shares a key. A commitment gives no exclusive right to the coins. Previous key exposure, censorship or a competing payment can remove the benefit of the delay.
- **After a reorganization**, recheck maturity. A change in a legacy coin's creation height changes M. A different funding outpoint needs a new release signature. If the tip falls below H_S, stop releasing sweeps and recheck any pending transactions. Below H_C, d6 is reserved again. Stop funding and check every affected outpoint before resuming.
- **To retry**, rebroadcast identical bytes. Follow the [P2MR signing rules](DIP-P2MR.md#wallet-safety). A new recipient or fee requires a new template, commitment and delay. A new plan cannot cancel a released payment.
- **To recover unused funding**, cancel automatic submission and check the outpoint before signing a refund. The refund returns the commitment value minus fees. Nothing happens automatically. Without a refund path, a lost template or an unavailable input can leave the commitment locked indefinitely.

### Optional CPFP

A recipient can spend an unconfirmed sweep output and pay a higher fee in that child transaction. This is called child pays for parent (CPFP). It leaves the original sweep unchanged. The sender can do this only if the sweep includes an output the sender controls. Check that peers accept the package. Miners decide whether to include it.

## Before activation

Check both spending paths against independent implementations and P2MR-only nodes. Test the block before and the block at each activation height. Review fees, rollback across both boundaries, and the signed height lock. Test reorganization handling, maturity, competing spends and resource limits. [Executable vectors](tests/test_pstb.py) cover the payment and refund encodings.

Compare identical AuxPoW candidates on the same parent across implementations. Include a valid sweep below the usual regtest BIP 66 height, a malformed DER signature with the correct hash type, and a wrong hash type. Confirm that rejected blocks leave both tips unchanged. Check DER framing separately from the record and release signatures.

## References

- [Dogecoin legacy signature serialization](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/script/interpreter.cpp)
- [Transaction locktime](https://bips.dev/65/#motivation), [BIP 68](https://bips.dev/68/), [BIP 112](https://bips.dev/112/) and [BIP 141](https://bips.dev/141/)
- [PMKB alternative](DIP-PMKB.md) and [common P2MR rules](DIP-P2MR.md)
