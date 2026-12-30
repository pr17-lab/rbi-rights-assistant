"""Checks on the peak memory reading, on made-up status files."""

from app.memory import peak_mb

STATUS = "Name:\tpython\nVmPeak:\t  900000 kB\nVmHWM:\t  307456 kB\nVmRSS:\t  204800 kB\nThreads:\t4\n"


def test_the_peak_is_vmhwm_in_mb(tmp_path):
    status_file = tmp_path / "status"
    status_file.write_text(STATUS)
    # 307456 kB / 1024 = 300.25
    assert peak_mb(status_file) == 300.2


def test_no_status_file_gives_none(tmp_path):
    assert peak_mb(tmp_path / "missing") is None
