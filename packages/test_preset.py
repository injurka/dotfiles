import contextlib
import io
import unittest
from unittest.mock import patch

import preset


class CatalogTests(unittest.TestCase):
    def test_inventory_and_profiles(self):
        saved = preset.baseline()
        groups, manual, profiles = preset.catalog(saved)
        full = preset.select(groups, profiles, ["full"])
        self.assertLessEqual(preset.select(groups, profiles, ["default"]), full)
        self.assertTrue(all(saved[name][2] == "native" for name in full))
        self.assertTrue(full.isdisjoint(set().union(*manual.values())))
        for invalid in ("boot", "foreign", "--overwrite", "../manual/hardware"):
            with self.assertRaises(ValueError):
                preset.select(groups, profiles, [invalid])

    def test_unclassified_explicit_package(self):
        saved = preset.baseline()
        saved["test-package"] = "1", "explicit", "native"
        with self.assertRaisesRegex(ValueError, "test-package"):
            preset.catalog(saved)

    def test_excluded_packages_are_only_in_inventory(self):
        groups, manual, profiles = preset.catalog(preset.baseline())
        excluded = set().union(*preset.lists("excluded").values())
        self.assertTrue({"dunst", "swaync", "waybar", "xfwm4"} <= excluded)
        self.assertTrue(excluded.isdisjoint(preset.select(groups, profiles, ["full"])))
        self.assertTrue(excluded.isdisjoint(set().union(*manual.values())))
        self.assertNotIn("xfce", groups)

    def test_default_skips_specialized_tools(self):
        groups, _, profiles = preset.catalog(preset.baseline())
        selected = preset.select(groups, profiles, ["default"])
        self.assertTrue(selected.isdisjoint(groups["build-extra"] + groups["preview"]))
        self.assertTrue({"kitty", "dolphin", "mpv-full", "qt6ct", "webkit2gtk-4.1"} <= selected)

    def test_diff_distinguishes_excluded_manual_and_profile_packages(self):
        saved = preset.baseline()
        groups, manual, profiles = preset.catalog(saved)
        default = preset.select(groups, profiles, ["default"])
        extra = preset.select(groups, profiles, ["full"]) - default
        chosen = [min(default), min(extra), min(set().union(*manual.values())), "waybar"]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            preset.diff(saved, {k: v for k, v in saved.items() if k not in chosen})
        rows = output.getvalue().splitlines()
        for row, name in zip(rows[:4], chosen, strict=True):
            self.assertTrue(row.endswith(f"(1) {name}"), row)
        self.assertIn("исключённых", rows[3])

    def test_diff_still_reports_new_inventory_before_classification(self):
        saved = {"unclassified": ("1", "explicit", "native")}
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            preset.diff(saved, {})
        self.assertIn("Отсутствуют явные (1) unclassified", out.getvalue())

    def test_foreign_package_in_group(self):
        saved = preset.baseline()
        saved["git"] = "1", "explicit", "foreign"
        with self.assertRaisesRegex(ValueError, "источник git"):
            preset.catalog(saved)


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(patch("preset.os.geteuid", return_value=1000))
        self.run_command = self.enterContext(patch("preset.subprocess.run"))
        self.query = self.enterContext(patch("preset.query"))
        self.query.side_effect = [["git"], ["git", "fish"], ["git", "fish"]]

    def test_plan_never_installs(self):
        preset.restore({"git", "fish"}, False, False)
        self.run_command.assert_not_called()

    def test_noop(self):
        preset.restore({"git"}, True, False)
        self.run_command.assert_not_called()
        self.query.assert_called_once_with("-Qq")

    def test_unavailable_stops_transaction(self):
        with self.assertRaisesRegex(ValueError, "available-only"):
            preset.restore({"git", "fish", "missing"}, True, False)
        self.run_command.assert_not_called()

    def test_only_missing_available_packages(self):
        preset.restore({"git", "fish", "missing"}, True, True)
        self.run_command.assert_called_once_with(
            ["sudo", "pacman", "-S", "--needed", "--", "fish"], check=True
        )

    def test_detects_incomplete_installation(self):
        self.query.side_effect = [["git"], ["fish"], ["git"]]
        with self.assertRaisesRegex(ValueError, "отсутствуют: fish"):
            preset.restore({"git", "fish"}, True, False)


if __name__ == "__main__":
    unittest.main()
