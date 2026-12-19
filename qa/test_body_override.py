"""Tests for the optional [BodyOverride] Height setting."""

import configparser
import unittest

from runtime_session import _body_height_override


class BodyHeightOverrideTests(unittest.TestCase):
    def _options(self, value):
        options = configparser.ConfigParser(interpolation=None)
        options.read_string("[BodyOverride]\nHeight=" + value + "\n")
        return options

    def test_blank_means_use_the_aot2_save(self):
        self.assertIsNone(_body_height_override(self._options("")))

    def test_number_is_returned(self):
        self.assertEqual(_body_height_override(self._options("0.9")), 0.9)
        self.assertEqual(_body_height_override(self._options("1.0")), 1.0)

    def test_non_number_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "use a number"):
            _body_height_override(self._options("short"))

    def test_out_of_range_and_non_finite_values_are_rejected(self):
        for value in ("0.4", "1.6", "nan", "inf"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "0.5 to 1.5"):
                    _body_height_override(self._options(value))


if __name__ == "__main__":
    unittest.main()
