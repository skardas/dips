Dogecoin Standards Documents
============================

## Migration proposals for review

The first draft introduces the shared foundation. The other two propose alternative migration rules for a later activation.

1. [Post-AI and post-quantum migration for Dogecoin](DIP-P2MR.md) introduces SegWit, four P2MR policies and the optional PMKB Witness for P2PKH inputs.
2. [P2PKH Migration Key Binding](DIP-PMKB.md) uses that reservation for a later P2PKH migration rule.
3. [Pre-Signed Transaction Binding](DIP-PSTB.md) uses the same reservation to bind an exact ECDSA-signed payment without a MuSig2 session.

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
