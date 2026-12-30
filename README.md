Dogecoin Standards Documents
============================

## Migration options

[**DIP-P2MR**](DIP-P2MR.md) introduces SegWit, four native P2MR policies, reserved leaf versions and a narrow P2PKH witness reservation. It can stand alone. A second soft fork could select **one** of the two drafts below. Neither migration is scheduled. The two rules cannot be enforced together.

| Decision | [PMKB · P2PKH Migration Key Binding](DIP-PMKB.md) | [PSTB v2 · Pre-Signed Transaction Binding](DIP-PSTB.md) |
|---|---|---|
| What the owner approves before publication | A migration key, first outpoint and birth height, and a key list. The owners give a MuSig2 approval. | An exact payment template, including ordered legacy inputs, outputs, funding amount and fee. Each owner signs independently. |
| What a publisher creates | A tagged OP_RETURN record. The extra output takes 47 bytes. | A positive-value native P2MR commitment. The output takes 43 bytes. Its single d6 leaf includes a fixed block delay. |
| Evidence presented at spend time | The stripped publication transaction and a Merkle branch to the transaction root of an eligible ancestor. No permanent record index required. | Spend the confirmed commitment as the last input. Read its value, script and height from the branch UTXO view. No publication transaction, branch or historical lookup. |
| Which inputs can move | All inputs must be P2PKH. The first coin and approved keys constrain the batch. | Exactly the signed P2PKH inputs followed by one matching P2MR commitment. No other inputs. |
| Legacy signatures | SIGHASH_ALL on the final payment. | ALL plus ANYONECANPAY on the template. A signed 43-byte OP_RETURN output binds the full legacy input manifest. This avoids a circular dependency on the funding txid. |
| Witness and final authorization | One PMKB item on input zero, at most 8,192 bytes. Includes the MuSig2 approval, proof and SHRINCS authorization. | Empty legacy witnesses. The final native witness carries the migration key, SHRINCS signature, body and control byte d7. The signature binds the actual funding outpoint. |
| Earliest eligible block for a publication at h | max(H_D, h + N). Owners can publish before enforcement. | h + N, with h at or after H_S. The exact block sequence and relative age are enforced by the leaf. This creates an initial pause of at least N blocks. |
| Sponsorship and coinbase | A third party can publish the data. A coinbase record does not spend the reward. | The owner or a sponsor funds B. The sweep spends it and counts it in the fee calculation. Coinbase maturity also applies if the commitment is a coinbase output. |
| Change destination or fee | Re-sign a qualifying payment using the same mature approval. | Changing the payment requires a new commitment and wait. [CPFP](DIP-PSTB.md#optional-cpfp) can raise the package fee without changing the sweep. |
| Reorganization | Recheck ancestry and proof. A different inclusion may require a new proof. | Normal UTXO undo restores or removes the commitment. Recheck age. A replacement outpoint requires a new release signature. |
| Persistent cost | No spendable record output. Wallets must retain or obtain the inclusion proof. | One UTXO per unspent commitment until a sweep or refund consumes it. No automatic cleanup. |
| Abandoned payment | No funded record to recover. Publication fees are spent. | [Opt-in refund](DIP-PSTB.md#5-optional-delayed-refund) returns B minus fees to a preselected policy B key. Original 40-byte commitments remain sweep-only. |
| Refund authority and privacy | No refund key required. | The owner or sponsor signs a separate one-input refund. No legacy key, signed template or migration signature is disclosed. The refund reveals the commitment body and refund key. |
| Refund timing and conflicts | No independent funding spend. | Refund after 43,200 / 4,320 / 300 blocks on mainnet / testnet / regtest. Both paths remain open. Whoever confirms first consumes that outpoint. |
| Backup and costs | Keep the proof and joint approval. | Save C, the funding outpoint, refund address and signing backup. Budget for a separate fee and a spendable return. Key loss or uneconomic dust can still strand B. |
| Block structure | Existing P2MR witness commitment and shared budget. Verification reads an ancestor's existing transaction root. | Same block header, coinbase commitment and shared budget. No additional historical root or block field. |

**Example weight.** With the [PMKB example](DIP-PMKB.md) of a 539-byte proof and a 5,777-byte stateless signature, the first input's serialized witness takes 6,436 bytes. PSTB's last witness takes 5,873 bytes and the first legacy input adds one empty-stack byte. That saves 562 witness bytes. The extra 41-byte input and 43-byte manifest output add 336 weight units. The net saving is **226 weight units for this sweep** at equal legacy signature lengths, payment scripts and count-prefix widths. The refundable body adds 32 witness bytes, reducing the saving to **194 weight units** in the same example. This excludes publication, funding, change and any separate refund. Smaller proofs change the comparison.

**Shared limits.** Both drafts retire new exact P2PKH outputs, including change and Dogecoin coinbase payouts. Existing coins have no migration deadline. Proposed delays are 1,440 blocks on mainnet, 144 on testnet and 10 on regtest. Neither design gives consensus priority to the first record. Earlier key disclosure, censorship, competing valid plans and deep reorganizations remain risks. Both require deployment review and independent testing.

### Batch limits

The table counts **legacy inputs** for a sweep to one native P2MR destination. PSTB also spends one commitment and adds the manifest. The wallet should size a batch for stateless recovery and check the actual signed transaction against relay and mining policy.

| Legacy inputs | PMKB stateless units | PSTB stateless units | Refundable PSTB sweep weight (WU) |
|---:|---:|---:|---:|
| 560 | 40,000 | 26,510 | 338,543 |
| 561 | 40,070 | 26,556 | 339,136 |
| 663 | 52,514 | 36,552 | 399,622 |
| 664 | 52,592 | 36,606 | 400,215 |
| 695 | 56,400 | 39,670 | 418,598 |
| 696 | 56,480 | 40,422 | 419,191 |

At 40,000 units, the stateless limits are **560 PMKB** and **695 PSTB**. The stateful limits are 567 and 698. The weight column assumes exactly 148 bytes per legacy input and a 5,777-byte signature. Under DogeGo's default standardness check (weight strictly below 400,000 WU), only 663 PSTB inputs fit this example. Signature lengths, key encodings and additional outputs change that result. The 695-input regtest allows nonstandard transactions and larger package limits to isolate the verification budget. Fees must also cover the miner's template floor for standalone inclusion.

Reproduce the arithmetic with [the size and budget tests](tests/test_migration_costs.py). See the [implementation review](MIGRATION-REVIEW.md) for the corrections, tested revisions and remaining limits.

## Upstream document conventions

This repository contains three types of files:

* BIPs: Bitcoin Improvement Proposals
* DIPs: Dogecoin-specific variations to existing BIPs
* Standards documents: Draft standards for submission as RFCs (Request For Comments)

BIP documents are copied to this repository in order to provide a static reference point from
which DIPs are derived. DIPs are only to be used where minor modifications are required to a
BIP to make it suitable for Dogecoin.

For any innovative work or significant divergence from a Bitcoin standard, documents should
be prepared for submission as standards track RFCs.
