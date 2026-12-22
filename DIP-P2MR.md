# Post-AI and post-quantum migration for Dogecoin

| DIP field | Value |
|---|---|
| Number | Unassigned |
| Short name | P2MR |
| Layer | Consensus (proposed soft fork) |
| Type | Standards Track |
| Status | Draft for discussion |
| Deployment | First Dogecoin SegWit activation, together with P2MR |
| Related proposal | [Doge Migration Bind](DIP-DMB.md), independently activated later |

## What changes?

Dogecoin would activate SegWit and Pay-to-Merkle-Root (P2MR) together. SegWit carries signatures in a separate part of a transaction called the **witness**. P2MR lets the receiver choose which signatures will be needed to spend the coins.

Existing P2PKH addresses keep working. [DMB](DIP-DMB.md) would change those rules only if activated separately. P2MR can work on its own.

**Draft status.** The original prototype and the patched test builds differ. The [release checklist](#before-activation) lists the remaining work. Do not send funds before activation.

## Example payment

Alice chooses policy D and backs up two independent keys. Her wallet puts both requirements in one leaf. Bob only needs the address to send 10 DOGE.

```mermaid
flowchart TD
    A["Alice · SHRINCS key"] --> C["One leaf requiring both signatures"]
    B["Alice · Falcon key"] --> C
    C --> D["Address commits to the 32-byte root"]
    D --> E["Bob sends 10 DOGE"]
    E --> F["Alice reveals the leaf and signs the spend twice"]
    F --> G{"Root matches and both signatures pass?"}
    G -->|Yes| H["Policy satisfied"]
    G -->|No| I["Reject"]
    style H fill:#dcfce7,color:#14532d,stroke:#15803d
    style I fill:#fee2e2,color:#7f1d1d,stroke:#b91c1c
```

## Choose one policy per address

| Policy | Required on every spend | Wallet consequence |
|---|---|---|
| A | ECDSA on P-521 | Small classical signature. No post-quantum protection. |
| B | SHRINCS | One hash-based signing key. This is the root format used by DMB. |
| C | Falcon-padded-1024 | One lattice-based signing key. |
| D | SHRINCS **and** Falcon-padded-1024 | Generate independent keys. Losing either key without a usable backup locks the funds. |

![Four independent single-leaf P2MR addresses. A uses P-521, B uses SHRINCS, C uses Falcon-1024 and D requires both SHRINCS and Falcon-1024.](p2mr-overview.png)

Each column shows a different address. To change policy, spend the coins to a new address. Policy A is classical. The term “post-AI” describes the motivation for the proposal and gives no security guarantee.

## Specification

### Deployment boundary

Let `H_P` be the first block enforcing this DIP. Determine deployment state from the candidate block’s parent. Before `H_P`, existing rules apply. From `H_P` onward, nodes enforce the witness container, all four initial policies, the [leaf version rules](#future-leaf-versions) and the P2PKH witness reservation together. Mainnet and testnet heights and the signaling mechanism remain unassigned.

| Candidate block | Native P2MR | Ordinary P2PKH spending | Reserved P2PKH witness |
|---|---|---|---|
| Before `H_P` | No P2MR protection | Existing rules | Unavailable |
| From `H_P` until any later DMB activation | Four policies enforced | Still valid | Optional and opaque |
| At and after a separately approved DMB activation | Same four policies | Subject to [DMB](DIP-DMB.md) | Mandatory for covered spends |

Wallets must wait for activation before sending funds to P2MR. Later leaf activations leave policies A through D unchanged.

### Witness container

Adopt the transaction serialization and stripped peer view of [BIP 144](https://bips.dev/144/) and the transaction identifiers, witness Merkle tree, coinbase commitment and weight accounting of [BIP 141](https://bips.dev/141/), with the Dogecoin-specific rules below.

- Keep the 1,000,000-byte stripped block limit, 4,000,000 weight-unit limit and existing legacy signature-operation limits. Weight equals three times stripped size plus total serialized size.
- When witness data is present, require the witness commitment in the **Dogecoin coinbase**, including for AuxPoW blocks. A parent-chain coinbase cannot substitute for it. Reject missing or inconsistent commitments.
- Witness version 0 spends fail. Versions 1 and 3 through 16 retain reserved upgrade semantics and are nonstandard for relay. Witness version 2 requires the native 32-byte program below. Reject P2SH-wrapped P2MR spends.
- Non-witness inputs require an empty witness except for the explicit P2PKH reservation below. The coinbase reserved value follows the witness commitment rules.

### Address and output

The wallet derives the public keys for the chosen policy, builds one leaf and encodes its 32-byte root as a native witness version 2 [Bech32m](https://bips.dev/350/) address. Proposed human-readable prefixes are `doge`, `tdge` and `dcrt` for mainnet, testnet and regtest. The sender needs only the address.

```text
scriptPubKey = OP_2 PUSH32 <R>     # 52 20 <32 bytes>
scriptSig    = empty
```

The output has the same shape for all policies. At spend time the node checks the revealed leaf against the root. The sender cannot infer from the root alone whether the recipient chose a recoverable policy.

### Single-leaf commitment

Policies A through D use leaf version `d2` and the encoding below. Hex constants denote bytes. `V(x)` means canonical CompactSize byte length followed by x. Tags are ASCII. Hashes use raw bytes.

```text
T(tag, x)     = SHA256(SHA256(tag) || SHA256(tag) || x)
K(s, pk)      = T("DogePQ/SegWitKey/v1", s || V(pk))
clause(s, pk) = s || 01 || 01 || K(s, pk)
body          = 00 || clause_count:u8 || clauses
R             = T("TapLeaf", d2 || V(body))
```

Flags must be zero. Each clause requires one signature from its sole committed key. Only the ordered suite lists A = [P-521], B = [SHRINCS], C = [Falcon] and D = [SHRINCS, Falcon] are valid. SHRINCS uses suite byte `04`. The P-521 and Falcon identifiers require allocation before interoperability testing. Reject unknown suites, extra clauses, alternate orders, key paths, time locks inside the leaf and nonzero Merkle depth.

**Policy B example.** For a 48-byte public key P, the 37-byte body is `00 01 04 01 01 || K(04,P)`. The root is `T("TapLeaf", d2 || 25 || body)`, with hexadecimal length `25`. This same function derives the DMB binding root without creating a funded output.

For a serialization-only test, let P be the 48 consecutive bytes from hex 00 through 2f. This fixture tests the commitment calculation only. It carries no claim of a spendable key.

```text
K = 37da5d10f981e8534e79960bd34ff16c60eac9d09c19ba7d52f06947b694acdb
R = 4dd23efbec5bcbb8bc9edcb7b2d92a0459ccc55ad998284470980dc7216eeeca
```

### Future Leaf Versions

A later soft fork can add a new signature algorithm or a rule that requires several signatures. The address format stays the same. Each address still commits to one leaf. The first deployment activates only `d2` and reserves the even versions from `d4` through `fe`. Reject all other versions.

**Example — 2-of-3 SHRINCS.** Suppose a later soft fork activates `d4` for this rule. Alice, Bob and Carol each have a different SHRINCS key. Their wallet creates one address that commits to all three keys and requires two signatures.

| Who signs the same payment? | Result after activation |
|---|---|
| Alice and Bob, Alice and Carol, or Bob and Carol | Accept if both signatures are valid |
| Alice alone, even if she signs twice | Reject |

The node checks two distinct key positions and both signatures. Two stateless signatures cost 1,500 units under the current budget. This example does not assign or activate `d4`.

**Do not use a reserved version before activation.** Anyone who knows the leaf body can satisfy the root check without a signature. Wallets must wait for activation before issuing an address for that version. A sender cannot tell the version from the address alone.

### Spend verification

Apply these checks to every P2MR input in both the budget pass and spend verification.

1. Require the native program, an empty scriptSig and witness items of at most 8,192 bytes each. If the stack has at least three items and the last starts with `50`, set it aside as the annex. An annex is nonstandard for relay.
2. Require at least two remaining items. The last two are the body and a one-byte control. No sibling hashes are allowed. Require an odd control byte and clear its low bit to get the leaf version. For example, `d3` selects `d2` and `d5` selects `d4`.
3. Check that `T("TapLeaf", version || V(body))` equals the output root. Changing the version changes the root.
4. Determine activation from the candidate block’s parent. For a reserved, inactive version, skip interpretation of the body and arguments. Charge zero signature units and treat the spend as nonstandard for relay. All common block and transaction rules still apply.
5. For an active version, enforce its own rules and shared budget. Reject any failure. This lets upgraded nodes add checks while earlier nodes still accept valid spends.

For `d2`, require the stack `[hash_type, signer_items…, body, control, optional_annex]` in serialization order.

1. Parse the body and require one of the four allowed clause lists.
2. Require one signer item per clause in order. Each contains key index `00`, the public key and signature. Enforce the suite lengths and match each key commitment. Reject trailing data.
3. For the initial draft use full-transaction signing with an empty hash-type item. Bind the genesis hash, transaction version, locktime, ordered input outpoints, amounts, previous scripts, sequences, outputs, input index, root, leaf and any annex. Use the prototype’s `DogePQ/SegWitSpend/v1` digest and `DogePQ/SegWitSign/v1` signer separation. Both D signatures must authorize the same spend digest.
4. Enforce the [shared verification budget](#shared-verification-budget) before signature verification, including both checks for policy D. Then verify every required signature.

| Suite | Public key | Signature | Encoding |
|---|---:|---:|---|
| P-521 | 67 B | 132 B | Compressed SEC1, fixed-width r and s, low-S, SHA-512 over the signer digest |
| SHRINCS | 48 B | 5,777 B stateless | Stateful length depends on the signature indicator |
| Falcon-padded-1024 | 1,793 B | 1,280 B | Padded encoding only |

### Shared verification budget

Nodes limit signature work as well as transaction size. These draft limits apply alongside weight, stripped size and legacy signature operation limits.

| Parameter | Units |
|---|---:|
| Maximum per input | 16,000 |
| Maximum per transaction | 40,000 |
| Maximum per block, shared across both deployments | 400,000 |
| One P-521 verification | 2,650 |
| One Falcon-padded-1024 verification | 350 |
| One stateful SHRINCS verification | 200 |
| One stateless SHRINCS verification | 750 |

For each active leaf, add the cost of every required signature. Read the SHRINCS mode from its indicator and check its length. Reject unknown suites.

**Example.** Policy D costs 200 + 350 = **550 units** with stateful SHRINCS or 750 + 350 = **1,100 units** with stateless SHRINCS. Two inputs using the second option cost 2,200 units. Creating the output costs no signature units.

Use checked 64-bit sums. Reject overflow and totals above a limit. Equality passes. Charge the same amount on cache hits. Apply input and transaction limits to mempool entries and all limits to block templates and blocks.

Let `H_D` be the first block enforcing DMB. From `H_P`, count native P2MR spends. Only after DMB activates do upgraded nodes also count the [DMB transaction cost](DIP-DMB.md#verification-budget). Both share **one block budget**.

From `H_D`, a DMB sweep can mix 33-byte compressed and 65-byte uncompressed P2PKH keys. Keep the original bytes for P2PKH and the commitment. Only the [MuSig2 signer list](DIP-DMB.md#canonical-key-list-and-joint-authorization) combines different encodings of the same point.

Charge **50 + 24 × n** units once per sweep for joint verification. Count all inputs in `n`, even when one key signs for several inputs. Add the SHRINCS and legacy hashing charges from the [DMB formula](DIP-DMB.md#verification-budget). Native P2MR spends pay no DMB charge.

### Block-wide budget precheck

Check the whole block before starting or queuing any signature checks, including legacy checks.

```mermaid
flowchart LR
    A["Read rules from parent"] --> B["Price every transaction"]
    B --> C{"All limits met?"}
    C -->|No| D["Reject before signatures"]
    C -->|Yes| E["Run all spend checks"]
    style D fill:#fee2e2,color:#7f1d1d,stroke:#b91c1c
```

1. Start at zero. Skip the coinbase input. Resolve previous outputs in transaction order using the parent UTXO view and temporary changes. Apply coinbase maturity. Reject missing inputs, forward references and double spends. Identify each policy from the spent output.
2. Check framing and lengths. Apply the [leaf version rules](#spend-verification) before pricing the signatures. Count both policy D checks. From `H_D`, include the [DMB sweep cost](DIP-DMB.md#block-wide-budget-precheck).
3. Check input and transaction limits. Add each transaction once. Reject totals above 400,000. On success, use the same parent and block for full validation. Discard temporary accounting on every exit.

**Mixed block example.** A stateful DMB sweep with 560 inputs and one P2MR output costs 39,450 units. Ten such sweeps cost 394,500. Ten stateful policy D spends add 5,500 and reach exactly 400,000. One more raises the total to 400,550. Reject that block before checking signatures. This example uses calculated costs.

### P2PKH witness reservation

This is the only exception for ordinary non-witness inputs. It is part of the first deployment even if the second DIP is never adopted.

A non-coinbase transaction may carry a nonempty legacy witness only if **every** spent output is exactly `76 a9 14 <20 bytes> 88 ac`. Input zero must contain exactly one item beginning with ASCII `DMS2` and measuring **4 through 8,192 bytes inclusive**, including that prefix. Every other witness must be empty. All ordinary script checks still apply. An entirely empty witness remains valid.

Check the reservation against the complete spent-output vector. For a matching transaction, pass an empty witness view to the legacy script checker for input zero only. Preserve the original transaction for wtxid, weight, coinbase commitment and later DMB validation. Keep every legacy check enabled. All other inputs follow their usual witness rules. A first-DIP node must continue to recognize the reservation even after other nodes upgrade.

Before DMB activates, the bytes after the prefix are opaque. Nodes enforce the framing, weight and block commitment only. Reserved items are nonstandard by default. Wallets must not broadcast migration proofs in this interval. A node implementing only this DIP must accept a later, otherwise valid DMB block without understanding the proof.

**Why reserve this space now?** Standard BIP 141 rejects a nonempty P2PKH witness. This exception lets DMB add checks later by narrowing what nodes already accept. Without the exception, the proposed later deployment would require changing the witness format or the upgrade plan.

## Wallet safety

Wait for activation. Restore the keys and check the address before accepting deposits. For D, test recovery of both keys. A normal P2PKH payment reveals the public key when broadcast.

Use stateless SHRINCS by default. Stateful signing uses numbered positions. Save each reservation before signing and prevent reuse across backups and devices. If the position is uncertain, use stateless signing with a verified key or stop. Review Falcon signing for side channels.

## Before activation

- The original prototype lacks the P2PKH witness reservation and the four-policy restriction. Ship both in the first release. Keep existing finality rules.
- Assign the P-521 and Falcon suite bytes. Specify the exact signing digest encoding, SHRINCS profile and signature lengths for each indicator. Publish test vectors and finalize costs and deployment rules.
- Test all four policies, wrong keys, changed payments, missing signatures, invalid leaves and extra siblings. Test reserved items of 3, 4, 8,192 and 8,193 bytes and items on the wrong input.
- Test a reserved leaf before and after activation and across a reorganization. Reject a changed version with the original root. Check that earlier nodes accept valid new spends and upgraded nodes reject missing or repeated signers.
- Test exact limits, overflow and one unit over each limit. Count queued jobs and verifier calls with warm and cold caches. An over-budget block must start neither. Test same-block spends, forward references and double spends.
- Test legacy peers with stripped blocks and upgraded peers with full blocks. Cover AuxPoW, compact blocks, pruning and reorganizations. Before DMB activation, show that a P2MR-only release accepts otherwise valid DMB blocks.

## Test results

The tests cover different builds and activation heights. Each result applies to its own setup. The [DMB comparison](DIP-DMB.md#outbound-peer-preference-tests) gives the full relay results.

<details>
<summary>Signature costs and future leaf tests</summary>

### Verification benchmarks

Earlier single-input tests used the SHRINCS prototype at `a932417e9` and Core `13ab626ec` for transaction sizes. Each transaction had one P2MR output and no annex. Times below cover signatures only. The last column shows the 95th percentile across samples.

| Policy | SHRINCS mode | Units | Weight (WU) | Median (µs) | 95th percentile (µs) |
|---|---|---:|---:|---:|---:|
| A | None | 2,650 | 621 | 474.9 | 504.5 |
| B | Stateful, depth 1 | 200 | 1,020 | 50.1 | 56.5 |
| B | Stateful, depth 255 | 200 | 5,091 | 99.8 | 109.8 |
| B | Stateless | 750 | 6,249 | 313.8 | 339.7 |
| C | None | 350 | 3,497 | 64.1 | 80.7 |
| D | Stateful, depth 1 | 550 | 4,132 | 110.5 | 123.2 |
| D | Stateful, depth 255 | 550 | 8,203 | 161.1 | 178.6 |
| D | Stateless | 1,100 | 9,361 | 356.2 | 377.6 |

Native calibration used 200 units for about 50 µs of depth-one SHRINCS work. Rounding Falcon's 95th percentile up at that rate gives 350 units in steps of 50. P-521 keeps its higher experimental floor of 2,650. These charges need tests on more hardware.

### DMB sweep benchmarks

A local build based on `a932417e9` ran full `ConnectBlock` checks with one sweep per block. Each case had five warm-ups and 61 measured runs. Mixed inputs alternated between compressed and uncompressed keys. The last column shows the higher MuSig2 95th percentile across the two SHRINCS modes. It is included in the full times.

**The 663-input rows show diagnostic runs with the transaction limit disabled.** Normal validation rejected these sweeps before signature checks.

| Inputs | Legacy keys | Stateful median (ms) | Stateless median (ms) | Joint p95 (ms) |
|---:|---|---:|---:|---:|
| 512 | Compressed | 98.543 | 94.672 | 23.069 |
| 512 | Uncompressed | 94.822 | 91.675 | 21.662 |
| 512 | Mixed | 94.460 | 94.841 | 23.921 |
| 663 | Compressed | 140.946 | 146.647 | 30.469 |
| 663 | Uncompressed | 139.633 | 140.492 | 27.064 |
| 663 | Mixed | 140.255 | 144.273 | 27.795 |

The timing runs used the previous price. A [separate replay](DIP-DMB.md#connectblock-tests) checked the new charge of `50 + 24 × n`. All three formats passed at 512 inputs with 34,042 stateful or 34,592 stateless units. At 663 inputs, both costs exceeded 40,000 units (51,964 and 52,514). These are local test results. They do not establish a worst-case validation time.

### ConnectBlock tests

Two local builds of the Dogecoin SegWit prototype (`a932417e9`) checked the same 25 candidate blocks. The earlier build treated `d4` as reserved. The upgraded build enforced [2-of-3 SHRINCS](#future-leaf-versions) from test height 2,200. This height and leaf assignment apply only to the experiment.

**Compatibility.** The earlier build accepted all 13 blocks that the upgraded build accepted, plus eight others. Both rejected four. After activation, all three signing pairs passed. The upgraded build rejected a missing, repeated or invalid signature. Both builds rejected a wrong root.

**Reorganization.** The test disconnected blocks 2,200 and 2,199 using the undo records on disk. It checked that the original coins returned, then connected another branch. The upgraded build accepted an unsigned opening at 2,199, rejected one at 2,200 and accepted a valid pair there. All 30 calls to `DisconnectBlock` restored the expected coin state.

**Verification budget.** Each stateful 2-of-3 input cost 400 units. Each stateful policy B input cost 200 units.

| Upgraded build | Units | Result |
|---|---:|---|
| One transaction with 100 threshold inputs | 40,000 | Pass |
| One transaction with 101 threshold inputs | 40,400 | Reject |
| One block with 999 threshold inputs and two policy B inputs | 400,000 | Pass |
| Same block with an invalid final signature | 400,000 | Reject |
| Same valid block plus one more policy B input | 400,200 | Reject |

At 400,200 units, the prototype checked 2,000 signatures before rejecting the block in 121.89 ms. The [block-wide precheck](#block-wide-budget-precheck) rejected it in 3.94 ms with zero signature checks. With parallel verification enabled, it also queued zero jobs.

The test ran 150 full `ConnectBlock` calls across both builds and three verification modes. Timings are single samples. The test used synthetic regtest history and switched branches manually. It did not test peer relay, automatic chain selection or activation voting.

</details>

<details>
<summary>Two-stage activation, reorganizations and mining</summary>

### Two-stage soft fork tests

A separate local regtest experiment activated P2MR at height 2,190 and DMB at 2,200. These heights were for testing only. Three builds checked the same 40 block hashes. The test chain did not signal for the old SegWit deployment.

| Build | Block data received | Candidates accepted |
|---|---|---:|
| Legacy Core `13ab626ec` | Witness data removed | 40 of 40 |
| P2MR-only, based on `a932417e9` | Full block | 36 of 40 |
| Same prototype with DMB checks | Full block | 30 of 40 |

Both earlier builds accepted every block the DMB build accepted. The patched P2MR-only build checked the reserved witness format. The DMB test used compressed keys and a coinbase proof with no Merkle siblings. Other legacy key encodings and publication routes were outside this experiment. Four checks failed before `ConnectBlock`, leaving 116 full calls.

The first test used manual mempool checks. All 72 block disconnects restored the expected coins, but some pending transactions stayed in the pool after the rules changed. The follow-up tests below added automatic checks.

#### One SegWit activation

Use `IsWitnessEnabled` for both block checks and the coinbase witness commitment. P2MR turns on SegWit. DMB uses it later. The prototype stopped creating witness commitments just because the old SegWit timeout was nonzero.

With continuous signalling for the old SegWit bit, legacy Core rejected the stripped block at 2,190 with `bad-witness-nonce-size`. Its [block check](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/validation.cpp#L3163) still read the old deployment state even when `IsWitnessEnabled` returned false.

Mainnet and testnet already set the old timeout to zero in this revision. For a fresh regtest chain, the legacy test build set it to zero **before** [copying the settings](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/chainparams.cpp#L408-L430). The runtime override missed the copies used from heights 10 and 20. Only the early change fixed the rejection in this test. Upgrading a new node cannot change the rules an old peer enforces.

#### Automatic mempool checks

Use the selected branch to check the next block’s rules. A temporary tip during a reorg can drop a valid sweep. Recheck maturity and inclusion even if DMB stays active. The [DMB reorg tests](DIP-DMB.md#automatic-mempool-checks) show which payments returned to the pool.

#### Mining payouts and templates

P2PKH rewards stop at DMB activation. Check the Dogecoin coinbase and request new work after a tip change. A previous job can still confirm an older payment. See the [mining tests](DIP-DMB.md#auxpow-and-rpc-template-cache-tests).

</details>

<details>
<summary>Peer compatibility and wallet relay</summary>

#### Three-node P2P tests

Four local regtest runs used three independent `dogecoind` processes. Each had its own chainstate and mempool. After a shared history through 2,098, only one node received each new block or transaction by RPC. The others used TCP. P2MR activated at 2,100 and DMB at 2,200 in the experimental builds.

**Legacy witness conflict.** With default regtest settings, legacy Core `13ab626ec` [advertised](https://github.com/dogecoin/dogecoin/blob/13ab626ec4d18fdf4e6c82eac8b84e8831cbc667/src/init.cpp#L1633-L1642) `NODE_WITNESS` (services `0x0d`). It received the full block at 2,100, rejected it with `unexpected-witness` and disconnected. This happened even though the old SegWit deployment had never activated.

With `-bip9params=segwit:0:0`, the same legacy binary advertised `0x05` and received stripped blocks. Setting the old timeout to zero before copying the regtest settings also worked. The runtime option fixed the service advertisement in this test. It still missed the later settings in the [continuous signalling test](#one-segwit-activation).

With stripped blocks, all three nodes agreed on valid block hashes. The P2MR-only node forwarded the block containing a sweep but declined the standalone sweep.

#### Automatic wallet rebroadcast

A DMB wallet can announce a pending sweep when a compatible outbound peer connects. It sends the same signed transaction and uses no new SHRINCS position. In [16 local trials](DIP-DMB.md#outbound-peer-preference-tests), 11 sweeps arrived automatically and five needed a known peer. The optional `NODE_DMB` hint affects peer selection only. It cannot guarantee delivery.

</details>

## References

The supplied *Dogecoin P2MR — One spending policy per address* community draft and diagram dated 20 December 2026 define the policy choices. [BIP 360](https://bips.dev/360/) motivates the root commitment. Signature references include [FIPS 186-5](https://csrc.nist.gov/pubs/fips/186-5/final), the [SHRINCS draft](https://github.com/SHRINCS/shrincs-bip/blob/aba7b302fbd97059a52f06c3feb2acde9d3f56e0/SHRINCS.md) and [Falcon parameter sets](https://openquantumsafe.org/liboqs/algorithms/sig/falcon.html).
