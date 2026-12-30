"""Recompute draft wire sizes and budget boundaries without a running node."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATELESS = 5777
PROOF = 12 + 1 + 141 + 1 + 12 * 32


def cs(n):
    return 1 if n < 253 else 3 if n <= 65535 else 5 if n <= 0xffffffff else 9


def stack(*lengths):
    return cs(len(lengths)) + sum(cs(n) + n for n in lengths)


def vbytes(weight):
    return (weight + 3) // 4


def pm_witness(sig):
    return stack(4 + 48 + PROOF + 64 + sig)


def ps_witness(refund, sig=STATELESS):
    return stack(48, sig, 72 if refund else 40, 1)


def units(n, pstb, stateless=True):
    inputs = n + int(pstb)
    outputs = 1 + 43 * (1 + int(pstb))
    size = 8 + cs(inputs) + 41 * inputs + outputs + 25 + 4
    joint = 0 if pstb else 50 + 24 * n
    return (750 if stateless else 200) + joint + n * ((size + 511) // 512)


def sweep_weight(n, pstb, refund=False, sig=STATELESS):
    base = 8 + cs(n + int(pstb)) + 148 * n + 44
    if pstb:
        return 4 * (base + 41 + 43) + 2 + n + ps_witness(refund, sig)
    return 4 * base + 2 + n - 1 + pm_witness(sig)


def document(name):
    return (ROOT / name).read_text(encoding="utf-8")


class MigrationCosts(unittest.TestCase):
    def test_native_calibration(self):
        # Empty first item, one item per signer, body, control byte.
        a, c = 1 + 67 + 132, 1 + 1793 + 1280
        b = [1 + 48 + sig for sig in (548, 4619, STATELESS)]
        sizes = [(a,)] + [(s,) for s in b] + [(c,)] + [(s, c) for s in b]
        weights = [4 * 94 + 2 + stack(0, *items, 2 + 35 * len(items), 1)
                   for items in sizes]
        rows = [line.split("|") for line in document("DIP-P2MR.md").split("## Calibration")[1]
                .split("###")[0].splitlines() if line.startswith(("| A |", "| B |", "| C |", "| D |"))]
        self.assertEqual(weights, [int(row[4].replace(",", "")) for row in rows])

    def test_publication_and_sweeps(self):
        self.assertEqual(PROOF, 539)
        self.assertEqual(8192 - (4 + 48 + 64 + STATELESS), 2299)
        self.assertEqual(2299 - 12 - 3 - 385, 1899)
        self.assertEqual(pm_witness(STATELESS), 6436)
        self.assertEqual([ps_witness(b) for b in (False, True)], [5873, 5905])
        for n in (1, 16, 252, 253, 560):
            for refund in (False, True):
                delta = sweep_weight(n, False) - sweep_weight(n, True, refund)
                self.assertEqual(delta, 226 - 32 * refund - (8 if n == 252 else 0))
        self.assertEqual([vbytes(sweep_weight(16, False, sig=s)) for s in (548, STATELESS)],
                         [2727, 4035])
        self.assertEqual([vbytes(1020 + 4 * extra) for extra in (47, 92, 16 * 92)],
                         [302, 347, 1727])

    def test_limits(self):
        for pstb, stateless, n in ((False, True, 560), (False, False, 567),
                                   (True, True, 695), (True, False, 698)):
            self.assertLessEqual(units(n, pstb, stateless), 40000)
            self.assertGreater(units(n + 1, pstb, stateless), 40000)
        draft = document("DIP-PMKB.md")
        for n in (512, 560, 561, 567, 568, 663):
            self.assertIn(f"| {n} | {units(n, False, False):,} | {units(n, False):,} |", draft)
        table = document("README.md")
        for n in (560, 561, 663, 664, 695, 696):
            row = (n, units(n, False), units(n, True), sweep_weight(n, True, True))
            self.assertIn("| " + " | ".join(f"{v:,}" for v in row) + " |", table)
        self.assertLess(sweep_weight(663, True, True), 400000)
        self.assertGreaterEqual(sweep_weight(664, True, True), 400000)

    def test_refund(self):
        weight = 4 * (8 + 1 + 41 + 1 + 43) + 2 + ps_witness(True)
        self.assertEqual((weight, vbytes(weight)), (6283, 1571))
        self.assertEqual(1000000 + vbytes(weight) * 1000, 2571000)


if __name__ == "__main__":
    unittest.main()
