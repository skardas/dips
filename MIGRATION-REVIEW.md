# Security and recovery for P2PKH migration

[PMKB](DIP-PMKB.md) and [PSTB](DIP-PSTB.md) are alternative drafts. Both assume the owner still controls the old signing keys when preparing the migration. Both depend on an earlier [P2MR deployment](DIP-P2MR.md). No activation date has been set.

## What the delay protects

A commitment must be old enough before a node accepts a sweep. This gives the owner time to move the coins before a later commitment becomes eligible. It gives no priority to the first commitment. If two valid payments spend the same coin, only one can confirm on the same chain.

The delay cannot make a previously revealed public key private again. It also cannot guarantee that miners will include the owner's payment. If several batches share a key, wait for every batch to qualify before revealing that key. Check the mempool and chain after broadcast.

## What can prevent recovery

**PMKB.** The first coin must remain unspent. The sweep must still cover every committed public key encoding. Keep the exact joint approval and the migration key. A seed may produce a different approval. Keep the publication transaction and its inclusion proof, or arrange a way to obtain them. Check that the proof fits the witness with a stateless signature before relying on the record.

**PSTB.** During preparation, ordinary P2PKH payments still work. Each legacy signature must cover the agreed height lock. If mandatory enforcement is postponed past that height, the lock expires too early. Keep the signed template private and back it up with the migration key and funding details. Every signed input must remain available. A changed payment needs another commitment and delay. If any input becomes unavailable, a separate refund can recover the funding only if the owner chose that option before signing. A refund never moves the old coins.

**Refund authority.** Verify the refund key and funding amount before paying. A sponsor who holds the refund key can reclaim the commitment after the refund delay. The sweep remains valid until the commitment is spent. Cancelling an automatic submission cannot recall a transaction that has already left the wallet.

## What nodes and wallets must recheck

- **Chain changes.** A reorganization can move or remove the publication. Check activation, input availability and the delay on the new branch. PMKB needs a proof for that branch. PSTB needs the matching unspent output. A new funding outpoint needs a new signature.
- **Fees and size.** A payment can fit the consensus verification budget and still exceed a relay limit or pay too little for miners. Check the signed size, fee and recovery path before publication. Reserve enough for a spendable refund after fees.
- **Backups.** Test restoration before funding. Back up signing state separately when needed. Never reuse a stateful signing position. Keep signed payments private until release. Verify scheduled payments after changes to wallet files or a restart.
- **Deployment.** Older nodes check only the rules they implement. Before activating a migration, check that P2MR-only nodes accept valid upgraded blocks and that upgraded nodes enforce the new restrictions. Review what happens if a reorganization crosses activation.

## Open decisions

The community still needs to assess the length of the PSTB preparation window and how to coordinate both fixed heights, access to publishers and historical proofs under PMKB, and the cost of unused commitments. Both proposals need independent implementation checks, wallet recovery exercises and a deployment plan for exchanges, miners and users.
