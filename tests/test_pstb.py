"""PSTB v2 byte vectors for synthetic inputs. No funds, RPC or node needed.
Run: python -B tests/test_pstb.py -v  (Python 3.10+, cryptography >= 45).
Optional: add skardas/dogecoin qa/rpc-tests to PYTHONPATH to check SHRINCS.
"""
import hashlib
import os
import unittest
from dataclasses import dataclass, replace
from struct import pack

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils

G = bytes.fromhex("01" + "00" * 31)
P = bytes.fromhex("e24f8c464b7d6a97eedfa285dcaf391dd56f4fe4296dff0b"
                  "ca8bdeab70b3e1d6971070a60caa6779de3c26ee8acadb7a")
CONTEXT = b"dogecoin/segwit-p2mr/v1"
N, B = 1440, 100_000_000
ACP = 0x81
SIGN = ec.ECDSA(utils.Prehashed(hashes.SHA256()), deterministic_signing=True)


def u32(x):
    return pack("<I", x)


def cs(x):
    if x < 253:
        return bytes([x])
    if x <= 65535:
        return b"\xfd" + pack("<H", x)
    raise ValueError("fixture only supports short vectors")


def v(data):
    return cs(len(data)) + data


def sha(data):
    return hashlib.sha256(data).digest()


def double(data):
    return sha(sha(data))


def tag(name, data):
    return sha(sha(name.encode("ascii")) * 2 + data)


def coin(amount, script):
    return pack("<q", amount) + v(script)


def leaf(version, body):
    return tag("TapLeaf", bytes([version]) + v(body))


@dataclass(frozen=True)
class Input:
    outpoint: bytes
    amount: int
    height: int
    script: bytes
    key: bytes = b""
    sig: bytes = b""
    sequence: int = 0xffffffff

    def spent(self):
        return coin(self.amount, self.script)

    def wire(self, script):
        return self.outpoint + v(script) + u32(self.sequence)


def legacy(key, i):
    pk = key.public_key().public_bytes(serialization.Encoding.X962,
                                        serialization.PublicFormat.CompressedPoint)
    pkh = hashlib.new("ripemd160", sha(pk)).digest()
    return Input(bytes([i]) * 32 + u32(i), 50 * B, i + 2,
                 b"\x76\xa9\x14" + pkh + b"\x88\xac", pk)


def manifest(rows, amount=B, network=G):
    root = leaf(0xd2, bytes.fromhex("0001040101") + tag("DogePQ/SegWitKey/v1", b"\x04" + v(P)))
    encoded = b"".join(i.outpoint + u32(i.height) + i.spent() + v(i.key) for i in rows)
    return tag("DogePQ/PSTB/v2/Authorization",
               network + root + pack("<qI", amount, N) + cs(len(rows)) + encoded)


def tx(wires, outputs, lock=0):
    return u32(2) + cs(len(wires)) + b"".join(wires) + cs(len(outputs)) + b"".join(outputs) + u32(lock)


def sighash(i, outputs, lock=0):
    return double(tx([i.wire(i.script)], outputs, lock) + u32(ACP))


def stripped(rows, outputs, anchor=None, lock=0):
    wires = [i.wire(v(i.sig) + v(i.key)) for i in rows]
    if anchor is not None:
        wires.append(anchor.wire(b""))
    return tx(wires, outputs, lock)


def commitment(m, template):
    c = tag("DogePQ/PSTB/v2/Record", m + double(template))
    return b"PSTB" + u32(N) + c


def release(rows, outputs, anchor, network=G, lock=0):
    y = double(stripped(rows, outputs, anchor, lock))
    spent = b"".join(i.spent() for i in (*rows, anchor))
    return tag("DogePQ/PSTB/v2/Release", network + y + cs(len(rows)+1) + spent + anchor.script[2:])


def sign_legacy(key, digest):
    # Match the low-S form used by the Go wallet.
    order = ec.SECP256K1().group_order
    r, s = utils.decode_dss_signature(key.sign(digest, SIGN))
    return utils.encode_dss_signature(r, min(s, order - s)) + bytes([ACP])


def refund_plan(m, root):
    return tag("DogePQ/PSTB/v2/RefundPlan", m + root) if root else m


def refund_digest(a, body, root, fee, height, network=G):
    if (len(body) != 72 or body[:8] != b"PSTB" + u32(N) or body[40:] != root
            or a.script != bytes.fromhex("5220") + leaf(0xd6, body)
            or a.sequence != 30 * N or a.height < 50 or height < a.height + 30 * N
            or not 0 <= fee < a.amount):
        raise ValueError("invalid refund")
    raw = tx([a.wire(b"")], [coin(a.amount - fee, bytes.fromhex("5220") + root)])
    return tag("DogePQ/PSTB/v2/Refund", network + double(raw) + a.spent())


def fixture(refund=b"", *, birth=None, lock=0):
    # Public test keys only. Never use these for funds.
    keys = [ec.derive_private_key(i, ec.SECP256K1()) for i in (1, 2)]
    rows = [legacy(key, i) for i, key in enumerate(keys, 1)]
    if lock:
        rows = [replace(row, sequence=0xfffffffe) for row in rows]
    if birth is not None:
        rows[-1] = replace(rows[-1], height=birth)
    m = refund_plan(manifest(rows), refund)
    outputs = [coin(100 * B + 90_000_000, b"\x52\x20" + sha(b"example recipient")),
               coin(0, b"\x6a\x20" + m)]
    rows = [replace(i, sig=sign_legacy(k, sighash(i, outputs, lock)))
            for k, i in zip(keys, rows)]
    body = commitment(m, stripped(rows, outputs, lock=lock)) + refund
    anchor = Input(sha(b"test funding transaction") + u32(0), B, 100,
                   b"\x52\x20" + leaf(0xd6, body), sequence=N)
    return rows, outputs, anchor


def check_plan(rows, outputs, anchor, height=1540, activation=50, network=G, refund=b"",
               *, mandatory=50, lock=0):
    """Check the fixture shape, legacy signatures and commitments up to the release digest."""
    def require(condition):
        if not condition:
            raise ValueError("invalid plan")

    require(rows and len(outputs) >= 2 and len({i.outpoint for i in (*rows, anchor)}) == len(rows)+1)
    require(activation <= anchor.height and height >= max(mandatory, anchor.height + N))
    require(0 < mandatory <= 500_000_000)
    require(lock == mandatory - 1 if lock else anchor.height >= mandatory)
    sequence = 0xfffffffe if lock else 0xffffffff
    require(anchor.sequence == N and anchor.amount > 0 and not anchor.sig and not anchor.key)
    require(all(0 < i.height < anchor.height and i.sequence == sequence for i in rows))
    m = refund_plan(manifest(rows, anchor.amount, network), refund)
    require(outputs[-1] == coin(0, b"\x6a\x20" + m))
    for i in rows:
        require(i.sig[-1:] == b"\x81")
        # Strict DER is a sweep rule even before ordinary BIP 66 activation.
        r, s = utils.decode_dss_signature(i.sig[:-1])
        require(utils.encode_dss_signature(r, s) == i.sig[:-1])
        pk = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256K1(), i.key)
        require(i.script == b"\x76\xa9\x14" + hashlib.new("ripemd160", sha(i.key)).digest() + b"\x88\xac")
        pk.verify(i.sig[:-1], sighash(i, outputs, lock), SIGN)
    body = commitment(m, stripped(rows, outputs, lock=lock)) + refund
    require(anchor.script == b"\x52\x20" + leaf(0xd6, body))
    return release(rows, outputs, anchor, network, lock)


class Vectors(unittest.TestCase):
    def setUp(self):
        self.rows, self.outputs, self.a = fixture()

    def test_refund_branch(self):
        f = leaf(0xd2, bytes.fromhex("0001040101") + tag("DogePQ/SegWitKey/v1", bytes([4]) + v(P)))
        rows, outputs, a = fixture(f)
        m = refund_plan(manifest(rows), f)
        body = commitment(m, stripped(rows, outputs)) + f
        first = a.height + 30 * N
        check_plan(rows, outputs, a, height=first+1, refund=f)
        with self.assertRaises(ValueError):
            check_plan(rows, outputs, a, refund=sha(b"wrong key"))
        a = replace(a, sequence=30*N)
        def digest(anchor=a, data=body, root=f, fee=1_000_000, height=first):
            return refund_digest(anchor, data, root, fee, height)
        self.assertEqual(digest().hex(), "3e80ccdf885e2f9b74a80ce3a0da512209fe88b187dc12d3c6b372a89ab4e561")
        self.assertNotEqual(digest(), digest(fee=1_000_001))
        self.assertNotEqual(digest(), digest(anchor=replace(a, outpoint=bytes(36))))
        for kwargs in [dict(height=first-1), dict(anchor=replace(a, height=101)),
                       dict(anchor=replace(a, sequence=N)), dict(fee=B),
                       dict(root=bytes(32)), dict(data=body[:40])]:
            with self.assertRaises(ValueError):
                digest(**kwargs)

    def test_pinned_wire_hashes(self):
        m = manifest(self.rows)
        t0 = stripped(self.rows, self.outputs)
        y = stripped(self.rows, self.outputs, self.a)
        self.assertEqual(m.hex(), "638ef7371a639520f35f0f7c579f8d94ed14d449351d22ab733d11cc1b8fc709")
        self.assertEqual(double(t0).hex(), "0240da9c42d86423785edea14704382716ce1e5d1659b655b8e5a02e8f06766d")
        self.assertEqual(self.a.script[2:].hex(), "462e1ca1672014025c9dfb67f9de37063efb7939a0a93f1604c11df9a9784dd2")
        self.assertEqual(double(y).hex(), "aafe272c7ee05edea4dd192d9d91931d8ad819ad464415a85f31d7c40602be0b")
        self.assertEqual(check_plan(self.rows, self.outputs, self.a).hex(), "6405221c1ec3841fd6e8d28309cabc3c44a4a3dec8f23eaeddd30a4e77d90b30")

    def test_delay_and_reorg(self):
        for h, ok in [(1539, False), (1540, True), (1541, True)]:
            with self.subTest(height=h):
                if ok:
                    check_plan(self.rows, self.outputs, self.a, h)
                else:
                    with self.assertRaises(ValueError):
                        check_plan(self.rows, self.outputs, self.a, h)
        moved = replace(self.a, height=101)
        with self.assertRaises(ValueError):
            check_plan(self.rows, self.outputs, moved, 1540)
        check_plan(self.rows, self.outputs, moved, 1541)
        with self.assertRaises(ValueError):
            check_plan(self.rows, self.outputs, self.a, activation=101)

    def test_preparation_window(self):
        # Funding at 100 matures at 1540. The mandatory height is later.
        rows, outputs, a = fixture(lock=1999)
        opts = dict(mandatory=2000, lock=1999)
        check_plan(rows, outputs, a, 2000, **opts)
        with self.assertRaises(ValueError):
            check_plan(rows, outputs, a, 1999, **opts)
        with self.assertRaises(ValueError):
            check_plan(*fixture(), height=2000, mandatory=2000)
        with self.assertRaises(ValueError):
            check_plan(*fixture(lock=1998), height=2000, mandatory=2000, lock=1998)
        with self.assertRaises(ValueError):
            check_plan([rows[0], replace(rows[1], sequence=0xffffffff)], outputs, a, 2000, **opts)
        with self.assertRaises(ValueError):
            check_plan(rows, outputs, replace(a, height=561), 2000, **opts)
        check_plan(rows, outputs, replace(a, height=561), 2001, **opts)

    def test_legacy_creation_height(self):
        # Sign the chosen heights so a mismatched manifest cannot hide a missing check.
        for birth in (0, 100, 101):
            rows, outputs, anchor = fixture(birth=birth)
            with self.subTest(birth=birth), self.assertRaises(ValueError):
                check_plan(rows, outputs, anchor)
        for birth in (1, 99):
            check_plan(*fixture(birth=birth))

    def test_anchor_constraints(self):
        for seq in [0, N-1, N+1, N | (1 << 22), N | (1 << 31)]:
            with self.subTest(sequence=seq), self.assertRaises(ValueError):
                check_plan(self.rows, self.outputs, replace(self.a, sequence=seq))
        for a in [replace(self.a, amount=B+1), replace(self.a, script=self.a.script[:-1]+b"x"),
                  replace(self.a, outpoint=self.rows[0].outpoint), replace(self.a, sig=b"x")]:
            with self.assertRaises(ValueError):
                check_plan(self.rows, self.outputs, a)
        with self.assertRaises(ValueError):
            check_plan(self.rows, self.outputs, self.a, network=bytes(32))

    def test_manifest_and_payment(self):
        a, b = self.rows
        for rows in [[], [a], [b, a], [a, b, b], [a, replace(b, amount=b.amount+1)],
                     [replace(a, height=100), b], [replace(a, height=a.height+1), b],
                     [replace(a, sig=a.sig[:-1]+b"\x01"), b], [a, self.a]]:
            with self.assertRaises(ValueError):
                check_plan(rows, self.outputs, self.a)
        payment, auth = self.outputs
        for outputs in [[payment], [auth, payment], [payment, auth[:-1]+b"x"],
                        [b"\x01"+payment[1:], auth], [payment[:-1]+b"x", auth]]:
            with self.assertRaises((ValueError, InvalidSignature)):
                check_plan(self.rows, outputs, self.a)

    def test_strict_der_before_record_check(self):
        first, second = self.rows
        for sig in (first.sig[:-1] + b"\x00\x81", first.sig[:1] + b"\x00" + first.sig[2:]):
            with self.assertRaises(ValueError):
                check_plan([replace(first, sig=sig), second], self.outputs, self.a)

    def test_late_bound_outpoint(self):
        other = replace(self.a, outpoint=sha(b"other funding") + u32(1))
        self.assertNotEqual(check_plan(self.rows, self.outputs, self.a),
                            check_plan(self.rows, self.outputs, other))

    @unittest.skipUnless(os.environ.get("PSTB_SHRINCS"), "set PSTB_SHRINCS=1 with the reference on PYTHONPATH")
    def test_shrincs_release(self):
        from test_framework.shrincs_reference import shrincs_keygen, shrincs_sign, shrincs_verify
        seed = hashlib.sha384(b"PSTB v2 reference test only").digest()
        sk, pk = shrincs_keygen(seed, bytes([1, 3]))
        self.assertEqual(pk, P)
        digest = check_plan(self.rows, self.outputs, self.a)
        other = replace(self.a, outpoint=sha(b"other funding") + u32(1))
        for mode in [0, None]:
            sig = shrincs_sign(digest, CONTEXT, sk, mode, bytes(16) if mode is None else None)
            self.assertIsInstance(sig, bytes)
            self.assertTrue(shrincs_verify(digest, sig, CONTEXT, pk))
            self.assertFalse(shrincs_verify(release(self.rows, self.outputs, other), sig, CONTEXT, pk))

    @unittest.skipUnless(os.environ.get("PSTB_SHRINCS"), "requires SHRINCS reference")
    def test_refund_signature_domains(self):
        from test_framework.shrincs_reference import shrincs_keygen, shrincs_sign, shrincs_verify
        sk, pk = shrincs_keygen(hashlib.sha384(b"PSTB v2 reference test only").digest(), bytes([1, 3]))
        f = leaf(0xd2, bytes.fromhex("0001040101") + tag("DogePQ/SegWitKey/v1", bytes([4]) + v(pk)))
        rows, outputs, anchor = fixture(f)
        body = commitment(refund_plan(manifest(rows), f), stripped(rows, outputs)) + f
        d = refund_digest(replace(anchor, sequence=30*N), body, f, 1_000_000, 43300)
        for mode in [1, None]:
            sig = shrincs_sign(d, CONTEXT, sk, mode, bytes(16) if mode is None else None)
            self.assertTrue(shrincs_verify(d, sig, CONTEXT, pk))
            self.assertFalse(shrincs_verify(release(rows, outputs, anchor), sig, CONTEXT, pk))


if __name__ == "__main__":
    unittest.main()
