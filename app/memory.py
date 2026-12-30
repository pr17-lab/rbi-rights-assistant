"""The peak memory of this process. Linux only."""

from pathlib import Path

STATUS_FILE = Path("/proc/self/status")


def peak_mb(status_file=STATUS_FILE):
    """Highest RAM used so far, in MB of 1024 * 1024 bytes. None where the file does not exist."""
    if not status_file.exists():
        return None
    for line in status_file.read_text().splitlines():
        # VmHWM is in kB.
        if line.startswith("VmHWM"):
            return round(int(line.split()[1]) / 1024, 1)
