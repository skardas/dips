# Security and recovery for P2PKH migration

[PSTB](DIP-PSTB.md) is the proposal for moving P2PKH coins. It assumes the owner still controls the old signing keys when preparing the migration. It depends on an earlier [P2MR deployment](DIP-P2MR.md). No activation date has been set.

## What the delay protects

A commitment must be old enough before a node accepts a sweep. This gives the owner time to move the coins before a later commitment becomes eligible. It gives no priority to the first commitment. If two valid payments spend the same coin, only one can confirm on the same chain.

The delay cannot make a previously revealed public key private again. It also cannot guarantee that miners will include the owner's payment. If several batches share a key, wait for every batch to qualify before revealing that key. Check the mempool and chain after broadcast.

## What can prevent recovery

**Preparation and sweep.** During preparation, ordinary P2PKH payments still work. Each legacy signature must cover the agreed height lock. If mandatory enforcement is postponed past that height, the lock expires too early. Keep the signed template private and back it up with the migration key and funding details. Every signed input must remain available. The old keys sign only a handover to the migration key, so the recipient and the final fee are chosen later with that key. A new sweep fee needs another commitment and delay. After the sweep, the migration key owns the coins. If any input becomes unavailable, the migration key can refund the commitment to its own address after a longer delay. A refund never moves the old coins.

**Refunds.** Only the migration key can sign a PSTB refund, and the refund always pays to that key's own address. A sponsor who funds a commitment does not get the value back. Verify the funding amount before paying. The sweep remains valid until the commitment is spent. Cancelling an automatic submission cannot recall a transaction that has already left the wallet.

## What nodes and wallets must recheck

- **Chain changes.** A reorganization can move or remove the commitment. Check activation, input availability and the delay on the new branch. The sweep needs the matching unspent commitment output on that branch. A new funding outpoint needs a new release signature from the migration key.
- **Fees and size.** A payment can fit the consensus verification budget and still exceed a relay limit or pay too little for miners. Check the signed size, fee and recovery path before publication. Reserve enough for a spendable refund after fees.
- **Backups.** Test restoration before funding. Back up signing state separately when needed. Never reuse a stateful signing position. Keep signed payments private until release. Verify scheduled payments after changes to wallet files or a restart.
- **Deployment.** Older nodes check only the rules they implement. Before activating a migration, check that P2MR-only nodes accept valid upgraded blocks and that upgraded nodes enforce the new restrictions. Review what happens if a reorganization crosses activation.

## Open decisions

The community still needs to assess the length of the PSTB preparation window, how to coordinate both fixed heights, and the cost of unused commitments. The proposal needs independent implementation checks, wallet recovery exercises and a deployment plan for exchanges, miners and users.
