"""The browser tests read free memory first. The read must work on Windows, Linux and macOS."""
from tests.e2e import conftest as browser_conftest


def test_meminfo_text_gives_the_available_memory_in_gigabytes():
    text = "MemTotal:       16384000 kB\nMemFree:          100000 kB\nMemAvailable:    8388608 kB\n"
    assert browser_conftest.meminfo_gb(text) == 8.0


def test_vm_stat_text_gives_free_memory_in_gigabytes():
    text = ("Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages free:                               65536.\n"
            "Pages inactive:                           65536.\n"
            "Pages speculative:                            0.\n")
    assert browser_conftest.vm_stat_gb(text) == 2.0


def test_free_gb_answers_with_a_number_on_this_machine():
    value = browser_conftest.free_gb()
    assert isinstance(value, float) and value > 0


def test_an_unreadable_memory_does_not_stop_the_browser_tests(monkeypatch):
    monkeypatch.setattr(browser_conftest.sys, "platform", "plan9")
    monkeypatch.setattr(browser_conftest.Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))
    assert browser_conftest.free_gb() == float("inf")
