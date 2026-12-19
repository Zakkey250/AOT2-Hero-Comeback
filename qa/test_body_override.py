"""Tests for the optional [BodyOverride] sliders and their log report."""

import configparser
import unittest

from runtime_session import BODY_SLIDERS, _body_overrides, _body_report


class BodyOverrideTests(unittest.TestCase):
    def _options(self, values):
        options = configparser.ConfigParser(interpolation=None)
        options.read_string("[BodyOverride]\n" + "\n".join(f"{k}={v}" for k, v in values.items()))
        return options

    def test_no_section_and_all_blank_mean_use_the_aot2_save(self):
        self.assertEqual(_body_overrides(configparser.ConfigParser(interpolation=None)), {})
        self.assertEqual(_body_overrides(self._options({name: "" for name in BODY_SLIDERS})), {})

    def test_height_override_is_read(self):
        self.assertEqual(_body_overrides(self._options({"height": "0.9"})), {"height": 0.9})
        self.assertEqual(_body_overrides(self._options({"height": "1.0"})), {"height": 1.0})

    def test_all_five_reported_sliders_are_read(self):
        values = {"width": "1.095", "chest": "1", "arm": "1.080", "height": "1", "leg": "1.080"}
        self.assertEqual(_body_overrides(self._options(values)),
                         {"width": 1.095, "chest": 1.0, "arm": 1.08, "height": 1.0, "leg": 1.08})
        self.assertEqual(list(_body_overrides(self._options(values))), list(BODY_SLIDERS))

    def test_unknown_names_are_ignored(self):
        self.assertEqual(_body_overrides(self._options({"unrelated": "1.0"})), {})

    def test_non_number_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be a number"):
            _body_overrides(self._options({"arm": "short"}))

    def test_height_is_limited_to_the_aot2_maximum(self):
        self.assertEqual(_body_overrides(self._options({"height": "1.2"})), {"height": 1.2})
        for value in ("1.21", "1.7", "0.4", "nan", "inf"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "between 0.5 and 1.2"):
                    _body_overrides(self._options({"height": value}))

    def test_other_body_sliders_accept_the_wider_reported_range(self):
        self.assertEqual(_body_overrides(self._options({"width": "2.0", "leg": "0.5"})),
                         {"width": 2.0, "leg": 0.5})
        for value in ("2.01", "0.4", "nan", "inf"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "between 0.5 and 2"):
                    _body_overrides(self._options({"chest": value}))

    def test_report_matches_the_reported_log_format(self):
        sliders = {"0x9c": 1.095, "0xa0": 1.0, "0xa8": 1.08, "0xac": 1.0, "0xb0": 1.08}
        report = _body_report({"sliders": sliders}, {"chest": 1.0, "height": 1.0})
        self.assertEqual(report, "; body width=1.095, chest=1.000, arm=1.080, height=1.000, leg=1.080"
                                  " (override: chest=1, height=1)")
        self.assertNotIn("override:", _body_report({"sliders": sliders}, {}))


if __name__ == "__main__":
    unittest.main()
