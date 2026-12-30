# Dogecoin Standards Documents

## Migration options

These proposals are open for discussion. None has an activation date.

[**P2MR**](DIP-P2MR.md) introduces Segregated Witness (SegWit) and a new address type. The receiver chooses which signatures a payment will require. P2MR can activate on its own. Existing pay-to-public-key-hash (P2PKH) addresses would keep working.

A later soft fork could adopt **one** of two proposals for moving existing P2PKH coins. Both use a public commitment, a waiting period and a final payment called a **sweep**. They differ in what the owner approves before the wait.

| Question | [PMKB](DIP-PMKB.md) | [PSTB v2](DIP-PSTB.md) |
|---|---|---|
| What does the owner approve? | A migration key, the first coin and the set of old keys. | A specific payment, including the recipient, fee and optional refund key. |
| What goes on the chain? | A short OP_RETURN record. | A funded P2MR output that the sweep spends. |
| How does a node check the delay? | It checks a proof that a previous block contains the record. | It reads the height of the unspent commitment output. |
| Can the owner change the payment? | Yes. Sign a new sweep using the same eligible record. | A change requires a new commitment and another wait. |
| When can owners start? | They may publish records before activation. | They must fund commitments after the rules take effect, so spending pauses for at least one delay period. |
| What if the owner stops? | Publication fees are spent. No deposit is required. | Only plans with a [refund key](DIP-PSTB.md#5-optional-delayed-refund) allow a separate return of the funding, minus fees. |

Both drafts stop new P2PKH outputs at activation, including change and Dogecoin mining rewards. **There is no deadline to move existing coins.** The proposed wait is 1,440 blocks on mainnet, 144 on testnet and 10 on regtest.

A commitment cannot reserve a coin. Miners can include any valid competing payment. Read the [security and recovery notes](MIGRATION-REVIEW.md) before evaluating either proposal.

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
