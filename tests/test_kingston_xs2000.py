"""Validate the portable rule with fixtures, without interacting with storage."""
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'services/optional/kingston-xs2000'


class KingstonRule(unittest.TestCase):
    def setUp(self):
        mod = runpy.run_path(str(ROOT/'render.py'))
        self.render = mod['render']
        self.template = (ROOT/(mod['NAME']+'.in')).read_text()
        self.props = dict(ID_USB_VENDOR_ID='0951', ID_USB_MODEL_ID='176b',
                          ID_USB_MODEL='XS2000', ID_USB_SERIAL_SHORT='EXAMPLE00')

    def test_matching_device_only(self):
        rule = self.render(self.props, self.template)
        self.assertIn('ENV{ID_USB_SERIAL_SHORT}=="EXAMPLE00"', rule)
        self.assertIn('ATTR{queue/scheduler}="mq-deadline"', rule)
        self.assertIn('ATTR{queue/rotational}="0"', rule)
        self.assertIn('ATTR{queue/discard_max_bytes}="0"', rule)
        self.assertNotIn('@SERIAL@', rule)
        if shutil.which('udevadm') and 'verify' in subprocess.check_output(['udevadm', '--help'], text=True):
            with tempfile.TemporaryDirectory() as d:
                p = Path(d)/'99-test.rules'
                p.write_text(rule)
                subprocess.run(['udevadm', 'verify', p], check=True)

    def test_rejects_mismatches_and_wildcards(self):
        for key in self.props:
            with self.assertRaises(SystemExit):
                self.render({k: v for k, v in self.props.items() if k != key}, self.template)
        for value in ('*', 'ABC123*', 'ABC123?', 'AA"BB', 'ABCD[1]'):
            with self.assertRaises(SystemExit):
                self.render({**self.props, 'ID_USB_SERIAL_SHORT': value}, self.template)
        with self.assertRaises(SystemExit):
            self.render({**self.props, 'ID_USB_MODEL': 'Other'}, self.template)
