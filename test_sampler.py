import unittest
from types import SimpleNamespace
from unittest.mock import patch

import sampler


class SamplerTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            "/proc/net/route": (
                "Iface Destination Gateway Flags RefCnt Use Metric Mask\n"
                "bridge 00000000 0 0003 0 0 200 00000000\n"
                "down 00000000 0 0000 0 0 0 00000000\n"
                "eth0 00000000 0 0003 0 0 50 00000000\n"
                "enp2s0 00000000 0 0001 0 0 1 FFFFFFFF\n"
            ),
            "/proc/stat": (
                "cpu  200 0 100 345 42 0 2 0 8 0\n"
                "cpu0 100 0 50 150 20 0 1 0 4 0\n"
                "cpu1 100 0 50 195 22 0 1 0 4 0\nintr 0\n"
            ),
            "/sys/class/block/vda/stat": "40 30 2000 0 60 40 3000 0 0 0 0\n",
            "/proc/net/dev": (
                "Inter-|  Receive | Transmit\n"
                " lo: 100 0 0 0 0 0 0 0 100 0 0 0 0 0 0 0\n"
                " eth0: 1500 0 0 0 0 0 0 0 2000 0 0 0 0 0 0 0\n"
            ),
            "/proc/meminfo": (
                "MemTotal: 500 kB\nMemAvailable: 300 kB\nMemFree: 120 kB\n"
                "SwapTotal: 100 kB\nSwapFree: 98 kB\n"
            ),
            "/proc/uptime": "123.67 165.88\n",
        }
        self.enterContext(patch("sampler._read", side_effect=self.files.__getitem__))
        self.enterContext(patch("sampler.os.statvfs", return_value=SimpleNamespace(
            f_blocks=100, f_frsize=4096, f_bfree=53, f_bavail=48,
        )))
        self.sampler = sampler.Sampler(drive="vda")

    def test_no_default_route_and_explicit_interface(self):
        self.files['/proc/net/route'] = 'Iface Destination Gateway Flags RefCnt Use Metric Mask\n'
        with self.assertRaisesRegex(OSError, 'STATBEAM_INTERFACE'):
            sampler.Sampler(drive='vda')
        manual = sampler.Sampler(drive='vda', interface='eth0')
        self.assertEqual(manual.sample()['rx_bytes'], 1500)

    def test_first_sample(self):
        self.assertEqual(self.sampler.interface, "eth0")
        row = self.sampler.sample()
        for key in ("cpu", "cores", "rx_bps", "tx_bps", "read_bps", "write_bps"):
            self.assertIsNone(row[key])
        self.assertEqual(row["mem_total"], 500 * 1024)
        self.assertEqual(row["mem_available"], 300 * 1024)
        self.assertEqual(row["swap_total"], 100 * 1024)
        self.assertEqual(row["swap_used"], 2 * 1024)
        self.assertEqual(row["disk_total"], 100 * 4096)
        self.assertEqual(row["disk_used"], 47 * 4096)
        self.assertEqual(row["disk_free"], 48 * 4096)
        self.assertEqual(row["uptime"], 123)
        self.assertEqual((row["rx_bytes"], row["tx_bytes"]), (1500, 2000))

    @patch("sampler.time.monotonic", side_effect=[100, 102.5])
    def test_delta_sample(self, _clock):
        self.sampler.sample()
        self.files.update({
            "/proc/stat": (
                "cpu  240 1 120 445 72 2 5 4 18 1\n"
                "cpu0 140 1 70 180 20 2 4 4 14 1\n"
                "cpu1 100 0 50 265 52 0 1 0 4 0\n"
            ),
            "/sys/class/block/vda/stat": "41 33 2005 4 63 42 3010 0 0 0 0\n",
            "/proc/net/dev": "eth0: 2500 0 0 0 0 0 0 0 2250 0 0 0 0 0 0 0\n",
        })
        row = self.sampler.sample()
        self.assertEqual(row["cpu"], 35.0)
        self.assertEqual(row["cores"], [70.0, 0.0])
        self.assertEqual((row["read_bps"], row["write_bps"]), (1024, 2048))
        self.assertEqual((row["rx_bps"], row["tx_bps"]), (400, 100))

    def test_counter_reset_and_decreasing_iowait(self):
        self.sampler.sample()
        self.files["/proc/net/dev"] = "eth0: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0"
        self.files["/proc/stat"] = self.files["/proc/stat"].replace("200 0 100 345 42", "210 0 100 355 20")
        row = self.sampler.sample()
        self.assertEqual(row["cpu"], 50.0)
        self.assertEqual(row["cores"], [0.0, 0.0])
        self.assertEqual((row["rx_bps"], row["tx_bps"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
