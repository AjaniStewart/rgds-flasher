from rgds_flasher.privileged import build_run_script, terminal_applescript


def test_run_script_records_the_exit_code():
    script = build_run_script("/py -m rgds_flasher --helper /w/job.json --progress /w/p.json", "/w/exit-1")
    assert script.startswith("#!/bin/bash")
    assert "sudo -p 'Mac password for %u: ' /py -m rgds_flasher --helper" in script
    assert "echo $code > /w/exit-1" in script


def test_applescript_for_iterm_and_terminal():
    iterm = terminal_applescript("/Users/me/Library/Caches/RGDSFlasher/work/run-1.sh", True)
    assert 'tell application "iTerm"' in iterm and "create window with default profile command" in iterm
    term = terminal_applescript("/tmp/run 1.sh", False)
    assert 'tell application "Terminal"' in term and "do script \"/bin/bash '/tmp/run 1.sh'\"" in term
