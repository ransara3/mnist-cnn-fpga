"""Exercise board selection without invoking a real programmer."""
import contextlib
import io
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import program_fpga
from build_de2_115 import BOARD_PINS, check_board_pins


class BoardProgrammingTests(unittest.TestCase):
    def run_main(self, args, detected, idcode=None):
        if idcode is None:
            idcode = {"EP4CE115": "020F70DD", "EP4CE22": "020F30DD"}.get(detected, "00000000")
        output = f"1) USB-Blaster [test]\n  {idcode}   {detected}\n"
        with patch("sys.argv", ["program_fpga.py", *args]), \
             patch.object(program_fpga, "configure_quartus", return_value=(Path('/fake'), Path('/fake/bin'), None)), \
             patch.object(program_fpga, "executable", side_effect=lambda root, name: root / name), \
             patch.object(program_fpga, "checked_bitstream", return_value=Path('/fake/cnn.sof')) as checked, \
             patch.object(program_fpga.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, output, '')) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            program_fpga.main()
            return checked, run

    def test_default_selects_de2_build(self):
        checked, run = self.run_main([], "EP4CE115")
        checked.assert_called_once_with("de2-115")
        self.assertEqual(run.call_count, 2)
        self.assertIn("p;/fake/cnn.sof@1", run.call_args.args[0])

    def test_rejects_wrong_fpga_before_programming(self):
        with self.assertRaisesRegex(RuntimeError, "Expected one EP4CE115"):
            self.run_main([], "EP4CE22")

    def test_rejects_similar_device_number(self):
        with self.assertRaisesRegex(RuntimeError, "Expected one EP4CE115"):
            self.run_main([], "EP4CE1150")

    def test_accepts_quartus_24_shared_id_label(self):
        checked, _ = self.run_main([], "10CL120(Y|Z)/EP3C120/..", "020F70DD")
        checked.assert_called_once_with("de2-115")

    def test_rejects_wrong_id_even_with_matching_label(self):
        with self.assertRaisesRegex(RuntimeError, "Expected one EP4CE115"):
            self.run_main([], "EP4CE115", "020F30DD")

    def test_legacy_board_is_explicit(self):
        checked, _ = self.run_main(["--board", "de0-nano"], "EP4CE22")
        checked.assert_called_once_with("de0-nano")

    def test_list_never_programs(self):
        checked, run = self.run_main(["--list"], "EP4CE115")
        checked.assert_not_called()
        self.assertEqual(run.call_count, 1)

    def test_original_sof_still_matches_manifest(self):
        self.assertTrue(program_fpga.checked_bitstream("de0-nano").is_file())

    def test_fitted_pins_and_voltages(self):
        lines = [f"{signal} : {pin} : {'input' if signal == 'CLOCK_50' or signal.startswith('KEY[') else 'output'} : "
                 f"{'3.3-V LVTTL' if signal == 'CLOCK_50' else '2.5 V'} :"
                 for signal, pin in BOARD_PINS.items()]
        check_board_pins("\n".join(lines))
        with self.assertRaisesRegex(RuntimeError, "LEDG"):
            check_board_pins("\n".join(lines).replace("E21", "A12"))
        with self.assertRaisesRegex(RuntimeError, "LEDG"):
            check_board_pins("\n".join(lines).replace("2.5 V", "3.3-V LVTTL"))
        with self.assertRaisesRegex(RuntimeError, "CLOCK_50"):
            check_board_pins("")


if __name__ == "__main__":
    unittest.main()
