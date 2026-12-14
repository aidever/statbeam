"""Unprivileged Linux host metrics. Use one Sampler per sampling loop."""

import os
import platform
import time
from pathlib import Path


def _read(path):
    return Path(path).read_text(encoding="utf-8")


def _root_drive():
    device = os.stat("/").st_dev
    node = Path(f"/sys/dev/block/{os.major(device)}:{os.minor(device)}").resolve(strict=True)
    return node.parent.name if (node / "partition").exists() else node.name


def _uplink():
    routes = (line.split() for line in _read("/proc/net/route").splitlines()[1:])
    defaults = (
        (int(row[6]), row[0]) for row in routes
        if row[1] == row[7] == "00000000" and int(row[3], 16) & 1
    )
    route = min(defaults, default=None)
    if route is None:
        raise OSError("No default IPv4 route. Set STATBEAM_INTERFACE to a network interface.")
    return route[1]


def _cpu_ticks():
    ticks = {}
    for line in _read("/proc/stat").splitlines():
        if not line.startswith("cpu"):
            break
        name, *values = line.split()
        # Fields 9 and 10 (guest, guest_nice) are already in user and nice.
        ticks[name] = tuple(map(int, values[:8]))
    return ticks


def _usage(before, after):
    if before is None:
        return None
    # Linux documents that iowait can decrease on multicore systems.
    delta = [max(0, b - a) for a, b in zip(before, after)]
    total = sum(delta)
    busy = total - delta[3] - delta[4]
    return round(100 * busy / total, 2) if total else 0.0


def _counters(drive, interface):
    disk = _read(f"/sys/class/block/{drive}/stat").split()
    for line in _read("/proc/net/dev").splitlines():
        name, _, data = line.partition(":")
        if name.strip() == interface:
            net = data.split()
            # Kernel diskstats sectors are always 512 bytes, even on 4K drives.
            return (int(disk[2]) * 512, int(disk[6]) * 512, int(net[0]), int(net[8]))
    raise OSError(f"Network interface {interface} unavailable")


class Sampler:
    def __init__(self, *, drive=None, interface=None):
        try:
            self.drive = drive or _root_drive()
        except FileNotFoundError as exc:
            raise OSError("Cannot identify the root device. Set STATBEAM_DRIVE to a block device name.") from exc
        self.interface = interface or _uplink()
        self._ticks = {}
        self._previous = None

    def info(self):
        model = next(
            (line.partition(":")[2].strip() for line in _read("/proc/cpuinfo").splitlines()
             if line.startswith("model name")),
            platform.machine(),
        )
        return {
            "hostname": platform.node(),
            "os": platform.freedesktop_os_release()["PRETTY_NAME"],
            "kernel": platform.release(),
            "model": model,
            "drive": self.drive,
            "interface": self.interface,
        }

    def sample(self):
        ticks = _cpu_ticks()
        counters = _counters(self.drive, self.interface)
        now = time.monotonic()
        rates = [None] * 4
        if self._previous is not None:
            last, previous = self._previous
            elapsed = now - last
            if elapsed > 0:
                rates = [round(max(0, b - a) / elapsed, 2) for a, b in zip(previous, counters)]

        mem = {}
        for line in _read("/proc/meminfo").splitlines():
            key, value = line.split(":")
            if key in {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
                mem[key] = int(value.split()[0]) * 1024
        fs = os.statvfs("/")
        load1, load5, load15 = os.getloadavg()
        sample = {
            "ts": int(time.time()),
            "cpu": _usage(self._ticks.get("cpu"), ticks["cpu"]),
            "cores": [_usage(self._ticks.get(k), v) for k, v in ticks.items() if k != "cpu"]
                     if self._ticks else None,
            "load1": load1, "load5": load5, "load15": load15,
            "mem_total": mem["MemTotal"],
            "mem_available": mem["MemAvailable"],
            "swap_total": mem["SwapTotal"],
            "swap_used": mem["SwapTotal"] - mem["SwapFree"],
            "disk_total": fs.f_blocks * fs.f_frsize,
            "disk_used": (fs.f_blocks - fs.f_bfree) * fs.f_frsize,
            "disk_free": fs.f_bavail * fs.f_frsize,
            "read_bps": rates[0], "write_bps": rates[1],
            "rx_bps": rates[2], "tx_bps": rates[3],
            "rx_bytes": counters[2], "tx_bytes": counters[3],
            "uptime": int(float(_read("/proc/uptime").split()[0])),
        }
        self._ticks = ticks
        self._previous = now, counters
        return sample
