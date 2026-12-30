# Migration implementation review

This review covers the P2MR rules shared by the two experimental DogeGo branches, the PMKB and PSTB migration paths, the PSTB delayed refund and the draft calculations. The starting revisions were `dips@b70a893`, `dip-pmkb@55d13d5` and `dip-pstb@a2dd3ae`. The reviewed DogeGo revisions with corrections are `dip-pmkb@fc33df8` and `dip-pstb@014ab2c`.

## Corrections

| Area | Finding and resolution |
|---|---|
| PMKB height | The helper and draft allowed height zero. The node and wallet already required a known positive height for the first coin. The helper, draft and regression tests now agree on `0 < birth < h`. |
| PSTB height | The Python fixture omitted the lower bound enforced by Go. New vectors sign the selected height before testing it, including a zero height on the second input. |
| Refund fee | The RPC checked the stateless frame even for a short external signature. Preparation now reports the stateless estimates. Finalization prices the submitted frame. Tests cover a fee that supports only the shorter signature and a fee too low for either. |
| Batch size | [The table](README.md#batch-limits) separates verification units from relay weight. The completed PSTB record now reports fallback weight, virtual size and the current template fee before funding. |
| Mining fixture | The large PSTB test paid 0.11 DOGE for more than 100,000 vB. It now pays 1.11 DOGE and checks the template floor against the actual transaction. The test still explicitly permits nonstandard weight. |
| Restart tests | A lookup of the old funding coin could succeed while the node was restoring chainstate. Both suites now wait for a populated UTXO set at the pre-restart tip. |
| Persistence | The PMKB test now evicts the canonical path and checks the reopened record. POSIX systems still check mode 0600. Windows ACLs require separate validation. |
| P2MR documentation | Policy A uses classical P-521. The implementation notes distinguish it from the post-quantum policies and describe the later PSTB assignment of d6. |

Both migration drafts retain the ban on new exact P2PKH outputs. The review makes no change to activation heights, signing domains, block layout, budget ceilings or refund delays.

## Reproduction

From the draft repository, use Python 3.10+ and cryptography 45 or later. Set `PYTHONPATH` to the Dogecoin reference checkout's `qa/rpc-tests` directory and `PSTB_SHRINCS=1` for the optional reference checks.

```sh
python -B -m unittest discover -s tests -v
```

All 13 Python tests passed with the reference checks enabled. [Cost tests](tests/test_migration_costs.py) reproduce the native weights, proof and sweep sizes, batch limits and refund arithmetic. [PSTB vectors](tests/test_pstb.py) cover the synthetic payments and refunds.

From `core` on each DogeGo branch, run the following in PowerShell with Docker Desktop using Linux containers.

```powershell
.\scripts\test-migration.ps1
.\scripts\test-migration.ps1 -Offline -Regtest
```

Both branches passed the six package suites selected by the script and the P2MR plus branch-specific functional tests on Linux with Go 1.26.3. The scheduled-group and budget tests also passed three consecutive runs per branch. Static checks passed with `go vet -tags regtest` for consensus packages, RPC, node, regtest and the respective migration record package.

## Limits

The native Windows run encountered application-control blocking and intermittent functional test failures, including relay and synchronization. The successful functional runs used Linux containers with external networking disabled. Native Windows behavior remains unverified. Earlier Core timing samples and peer-delivery experiments in the drafts were not repeated. These checks do not establish mainnet readiness or constitute an independent cryptographic audit.
