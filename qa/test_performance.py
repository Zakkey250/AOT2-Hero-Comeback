"""Unit tests for the texture guards and cache added after the Daybreak review."""

import unittest
from unittest import mock

import appearance_textures as textures


def texture_header(width, height, mips):
    """Build the minimal G1T header read by _levels()."""
    header = bytearray(20)
    header[0] = mips << 4
    header[1] = 0x59
    header[2] = (width.bit_length() - 1) | ((height.bit_length() - 1) << 4)
    header[19] = 1
    return bytes(header)


class TextureLimitTests(unittest.TestCase):
    def test_normal_2048_texture_is_still_allowed(self):
        levels = textures._levels(texture_header(2048, 2048, 12))
        self.assertEqual(len(levels), 12)

    def test_oversized_side_is_rejected_before_decode(self):
        with self.assertRaisesRegex(ValueError, "dimensions"):
            textures._levels(texture_header(8192, 8192, 14))

    def test_oversized_decoded_texture_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "memory limit"):
            textures._levels(texture_header(4096, 4096, 13))


class TextureCacheTests(unittest.TestCase):
    def _info(self):
        return {"offset": 4, "size": 8, "width": 4, "height": 4, "mips": 1,
                "type": 0x59, "slot": 0}

    def test_duplicate_payload_is_not_converted_twice(self):
        header = texture_header(4, 4, 1)
        with (mock.patch.object(textures, "_source", return_value=(header, memoryview(b"xxxxxxxx"), [])) as source,
              mock.patch.object(textures, "_pack_texture", side_effect=[b"first", b"second"]) as pack):
            cache = {}
            first = textures.convert_texture(None, b"0123abcdefgh", self._info(), cache=cache)
            second = textures.convert_texture(None, b"0123abcdefgh", self._info(), cache=cache)
            different = textures.convert_texture(None, b"0123abcdefgi", self._info(), cache=cache)
        self.assertIs(first, second)
        self.assertEqual((first, different), (b"first", b"second"))
        self.assertEqual(source.call_count, 2)
        self.assertEqual(pack.call_count, 2)

    def test_no_cache_keeps_previous_behaviour(self):
        header = texture_header(4, 4, 1)
        with (mock.patch.object(textures, "_source", return_value=(header, memoryview(b"xxxxxxxx"), [])),
              mock.patch.object(textures, "_pack_texture", return_value=b"result") as pack):
            textures.convert_texture(None, b"0123abcdefgh", self._info())
            textures.convert_texture(None, b"0123abcdefgh", self._info())
        self.assertEqual(pack.call_count, 2)


if __name__ == "__main__":
    unittest.main()
