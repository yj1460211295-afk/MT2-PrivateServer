import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import codec


class VarintTest(unittest.TestCase):
    def test_roundtrip(self):
        for v in (0, 1, 127, 128, 300, 16384, 2 ** 31 - 1, 2 ** 40):
            buf = bytearray()
            codec.put_uvarint(buf, v)
            got, pos = codec.get_uvarint(bytes(buf))
            self.assertEqual(got, v)
            self.assertEqual(pos, len(buf))

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            codec.put_uvarint(bytearray(), -1)

    def test_truncated(self):
        with self.assertRaises(ValueError):
            codec.get_uvarint(bytes([0x80, 0x80]))


class FastBufTest(unittest.TestCase):
    def test_roundtrip(self):
        w = codec.FastBufWriter()
        w.u8(7).bool(True).i32(-1234).u32(4000000000).i64(-5)
        w.varint(300).string('hello').bytes(b'\x01\x02')
        r = codec.FastBufReader(w.getvalue())
        self.assertEqual(r.u8(), 7)
        self.assertTrue(r.bool())
        self.assertEqual(r.i32(), -1234)
        self.assertEqual(r.u32(), 4000000000)
        self.assertEqual(r.i64(), -5)
        self.assertEqual(r.varint(), 300)
        self.assertEqual(r.string(), 'hello')
        self.assertEqual(r.bytes(), b'\x01\x02')

    def test_out_of_range(self):
        with self.assertRaises(ValueError):
            codec.FastBufWriter().u8(256)


class FrameTest(unittest.TestCase):
    def test_roundtrip(self):
        for opcode in (0, 1, 1001, 0xFFFF):
            f = codec.Frame(opcode=opcode, payload=b'\x01\x02\x03', version=1)
            raw = f.pack()
            self.assertEqual(len(raw), 8 + 3)
            g = codec.parse_frame(raw)
            self.assertEqual(g.opcode, opcode)
            self.assertEqual(g.version, 1)
            self.assertEqual(g.payload, b'\x01\x02\x03')

    def test_short_frame(self):
        with self.assertRaises(ValueError):
            codec.parse_frame(b'\x01\x02')

    def test_split_stream(self):
        blob = codec.Frame(1, b'aa').pack() + codec.Frame(2, b'bbbb').pack()
        frames = codec.split_stream(blob)
        self.assertEqual([f.opcode for f in frames], [1, 2])
        self.assertEqual(frames[1].payload, b'bbbb')


if __name__ == '__main__':
    unittest.main(verbosity=2)
