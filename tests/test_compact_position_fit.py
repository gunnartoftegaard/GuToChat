"""Compact position frames (PC/HC) are only used when they are not longer than the old frame (P/H).

Candidate 20b. Synthetic data only; no radio, no network. Usage: test_compact_position_fit.py APP_DIR
(APP_DIR holds BASE/ and FIELD/; both roles' protocol.py and position_store.py are tested).
"""
import importlib.util
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

APP = pathlib.Path(sys.argv.pop(1)).resolve()
REQ, NUM = "123456789abc", 7
ENCODERS = (("encode_position_sync", "PC", "P"), ("encode_position_history_sync", "HC", "H"))


def load(role, name):
    mod_name = f"fit_{role}_{name}"
    spec = importlib.util.spec_from_file_location(mod_name, APP / role / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    return module


def kind(frame):
    return frame.split("|")[1]


def size(frame):
    return len(frame.encode("utf-8"))


class CompactFit(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))

    def stored(self, store_module, packet_id, node):
        # one database per role and node: both roles store the same synthetic point
        store = store_module.PositionStore(self.tmp / f"{store_module.__name__}_{node[1:]}.sqlite")
        result = store.upsert_latest(
            "mesh868", node, {"latitude_i": 611234567, "longitude_i": 104567890, "time": 1700000000},
            received_epoch=1700000001, received_at="2023-11-14T22:13:21+00:00",
            source="meshtastic.receive.position", packet_id=packet_id)
        self.assertIn(result, ("created", "updated"))
        return store.get_latest("mesh868", node)

    def roles(self):
        for role in ("BASE", "FIELD"):
            yield role, load(role, "protocol"), load(role, "position_store")

    def test_normal_position_is_compact_and_smaller(self):
        for role, proto, store in self.roles():
            payload = self.stored(store, "2851234567", "!12345678")
            for name, ck, lk in ENCODERS:
                with self.subTest(role=role, encoder=name):
                    frame = getattr(proto, name)(REQ, "mesh-test", NUM, payload, compact=True)
                    old = getattr(proto, name)(REQ, "mesh-test", NUM, payload, compact=False)
                    self.assertEqual(kind(frame), ck)
                    self.assertEqual(kind(old), lk)
                    self.assertLess(size(frame), size(old))
                    self.assertEqual(proto.parse_control(frame)["payload"], proto.parse_control(old)["payload"])

    def test_long_field_falls_back_to_old_frame_that_fits(self):
        # Lossless is not always smaller: a long, compressible field makes the uncompressed compact body
        # larger than the zlib frame, even too large to send (more than 4 fragments of 190 bytes).
        for role, proto, store in self.roles():
            payload = self.stored(store, "1" * 600, "!12345679")
            for name, ck, lk in ENCODERS:
                with self.subTest(role=role, encoder=name):
                    self.assertIsNotNone(proto.encode_compact_position(payload))
                    frame = getattr(proto, name)(REQ, "mesh-test", NUM, payload, compact=True)
                    old = getattr(proto, name)(REQ, "mesh-test", NUM, payload, compact=False)
                    self.assertEqual(frame, old)
                    self.assertEqual(kind(frame), lk)
                    self.assertLessEqual(len(proto.fragment_frame(frame, max_bytes=190)), 4)

    def test_tie_and_one_byte_over_with_non_ascii_route(self):
        route = "rute-æøå"
        for role, proto, store in self.roles():
            payload = self.stored(store, "2851234567", "!1234567a")
            for name, ck, lk in ENCODERS:
                old = getattr(proto, name)(REQ, route, NUM, payload, compact=False)
                empty = size(proto._lc3(ck, REQ, proto._route_encode(route), NUM, ""))
                self.assertGreater(size(old), len(old))
                for extra, expected in ((0, ck), (1, lk)):
                    body = "x" * (size(old) - empty + extra)
                    with self.subTest(role=role, encoder=name, extra=extra), \
                            mock.patch.object(proto, "encode_compact_position", return_value=body):
                        frame = getattr(proto, name)(REQ, route, NUM, payload, compact=True)
                        self.assertEqual(kind(frame), expected)

    def test_size_counted_in_bytes(self):
        for role, proto, store in self.roles():
            payload = self.stored(store, "2851234567", "!1234567b")
            for name, ck, lk in ENCODERS:
                old = getattr(proto, name)(REQ, "mesh-test", NUM, payload, compact=False)
                empty = size(proto._lc3(ck, REQ, proto._route_encode("mesh-test"), NUM, ""))
                body = "æ" * ((size(old) - empty) // 2 + 1)
                self.assertLessEqual(len(body) + empty, size(old))
                with self.subTest(role=role, encoder=name), \
                        mock.patch.object(proto, "encode_compact_position", return_value=body):
                    self.assertEqual(kind(getattr(proto, name)(REQ, "mesh-test", NUM, payload, compact=True)), lk)

    def test_flag_off_never_compact(self):
        for role, proto, store in self.roles():
            payload = self.stored(store, "2851234567", "!1234567c")
            for name, ck, lk in ENCODERS:
                with self.subTest(role=role, encoder=name), \
                        mock.patch.object(proto, "encode_compact_position", side_effect=AssertionError("called")):
                    self.assertEqual(kind(getattr(proto, name)(REQ, "mesh-test", NUM, payload)), lk)


if __name__ == "__main__":
    unittest.main(verbosity=2)
