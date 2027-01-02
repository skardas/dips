# Dogecoin Standards Documents

## P2MR Plus

[**P2MR Plus**](DIP-P2MR-PLUS.md) is a standalone proposal for Dogecoin payments. Receivers choose which signatures a payment requires, such as P-521 for everyday spending, post-quantum signatures or a combination. secp256k1 is available as an additional signature, never alone. They can also set a payment timelock and give separate backup keys a delayed recovery path.

## Migration options

These proposals are open for discussion. None has an activation date.

[**P2MR**](DIP-P2MR.md) introduces Segregated Witness (SegWit) and a new address type. The receiver chooses which signatures a payment will require. P2MR can activate on its own. Existing pay-to-public-key-hash (P2PKH) addresses would keep working.

A later soft fork could adopt [**PSTB**](DIP-PSTB.md) to move existing P2PKH coins. It uses a public commitment, a waiting period and a final payment called a **sweep**.

- **What the owner approves:** a handover. Each old key signs one output that pays all the coins to a new migration key.
- **What goes on the chain:** a funded P2MR commitment output. The sweep spends it.
- **How a node checks the delay:** it reads the height of the unspent commitment output. No Merkle proof is needed.
- **After the sweep:** the migration key owns the coins. It can pay anyone, at any time, with any fee.
- **When owners can start:** they can fund commitments during [phase 1](DIP-PSTB.md#deployment-and-scope), while ordinary P2PKH payments still work.
- **If the owner stops:** after a longer wait, the migration key can sign a [refund](DIP-PSTB.md#5-delayed-refund) of the commitment to its own address, minus fees.
- **No deadline:** new P2PKH outputs stop when migration becomes mandatory, including change and Dogecoin mining rewards. **There is no deadline to move existing coins.**
- **Wait (N):** 1,440 blocks on mainnet, 144 on testnet and 10 on regtest.
- **No priority:** a commitment cannot reserve a coin. Miners can include any valid competing payment.

Read the [security and recovery notes](MIGRATION-REVIEW.md) before evaluating the proposal.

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
