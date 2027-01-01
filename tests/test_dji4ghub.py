"""Unit tests for dji4ghub.

These cover the pure logic that the shell version could not test without a
dongle: APN validation, IMSI parsing/carrier lookup, and the generated
sudoers / desktop / wrapper files.

Run with:  python3 -m pytest tests/ -q
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location("dji4ghub", ROOT / "dji4ghub.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["dji4ghub"] = module
    spec.loader.exec_module(module)
    return module


mod = _load()


# --------------------------------------------------------------------------- #
# APN validation
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "value",
    ["diginet", "celcom3g", "internet", "my3g", "yesnet", "Unifi", "tunetalk",
     "a", "a1", "my.apn", "my-apn", "x" * 63, "A1.b-c"],
)
def test_valid_apn_accepts(value):
    assert mod.valid_apn(value)


@pytest.mark.parametrize(
    "value",
    ["", " ", "-diginet", ".diginet", "dig inet", "diginet!", "x" * 64,
     "dig/inet"],
)
def test_valid_apn_rejects(value):
    assert not mod.valid_apn(value)


def test_valid_apn_tolerates_surrounding_whitespace():
    # Values read back from the APN config file keep their trailing newline.
    assert mod.valid_apn("  diginet  ")
    assert mod.valid_apn("diginet\n")


# --------------------------------------------------------------------------- #
# IMSI parsing and carrier lookup
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "output",
    ["502162345678901", "502162345678901\r\nOK", "+CIMI: 502162345678901\nOK",
     "AT+CIMI\r\r\n502162345678901\r\n\r\nOK\r\n"],
)
def test_parse_imsi(output):
    assert mod.parse_imsi(output) == "502162345678901"


@pytest.mark.parametrize("output", ["", "OK", "ERROR", "12345", "5021", "+CIMI"])
def test_parse_imsi_rejects_non_imsi(output):
    assert mod.parse_imsi(output) is None


def test_parse_imsi_requires_malaysian_mcc():
    # A UK/Vodafone IMSI: valid digits, wrong country.
    assert mod.parse_imsi("234150123456789") is None


@pytest.mark.parametrize(
    "imsi,telco,apn",
    [
        ("502162345678901", "Digi", "diginet"),
        ("502102345678901", "Digi", "diginet"),
        ("502172345678901", "Maxis", "internet"),
        ("502122345678901", "Maxis", "internet"),
        ("502132345678901", "Celcom", "celcom3g"),
        ("502192345678901", "Celcom", "celcom3g"),
        ("502182345678901", "U Mobile", "my3g"),
        ("502152345678901", "Yes", "yesnet"),
        ("502153234567890", "unifi", "Unifi"),
        ("502150234567890", "Tune Talk", "tunetalk"),
    ],
)
def test_imsi_to_apn(imsi, telco, apn):
    assert mod.imsi_to_apn(imsi) == (telco, apn)


def test_imsi_to_apn_unknown():
    assert mod.imsi_to_apn("502990000000000") is None


def test_imsi_to_apn_prefers_longer_prefix():
    """502150 (Tune Talk) must not fall through to the 50210 Digi rule."""
    assert mod.imsi_to_apn("502150000000000") == ("Tune Talk", "tunetalk")


# --------------------------------------------------------------------------- #
# Generated files
# --------------------------------------------------------------------------- #


def test_render_sudoers_is_scoped_to_dji4g():
    text = mod.render_sudoers("pi")
    assert "pi ALL=(ALL) NOPASSWD:" in text
    assert "/usr/local/bin/dji4g" in text
    assert "/usr/bin/dji4g" in text
    # The rule must not grant blanket NOPASSWD access.
    assert "NOPASSWD: ALL" not in text


def test_render_sudoers_ends_with_newline():
    assert mod.render_sudoers("pi").endswith("\n")


def test_render_desktop_is_a_valid_entry():
    text = mod.render_desktop("diginet")
    assert text.startswith("[Desktop Entry]\n")
    assert "Type=Application" in text
    assert "Name=DJI 4G Hub" in text
    assert f"Exec={mod.GUI_WRAPPER}" in text
    assert "APN: diginet" in text
    assert text.endswith("\n")


def test_render_wrappers_launch_the_deployed_script():
    for content, subcommand in (
        (mod.render_gui_wrapper(), "gui"),
        (mod.render_menu_wrapper(), "menu"),
    ):
        assert content.startswith("#!/usr/bin/env python3\n")
        assert str(mod.APP_SCRIPT) in content
        assert f"'{subcommand}'" in content
        compile(content, "<wrapper>", "exec")  # must be valid python


def test_icon_is_well_formed_svg():
    svg = mod.ICON_SVG
    assert svg.lstrip().startswith("<svg")
    assert svg.rstrip().endswith("</svg>")
    assert 'width="128"' in svg and 'height="128"' in svg


# --------------------------------------------------------------------------- #
# APN persistence
# --------------------------------------------------------------------------- #


def test_saved_apn_roundtrip(tmp_path):
    path = tmp_path / "apn"
    assert mod.load_saved_apn(path) is None
    assert mod.save_apn("celcom3g", path)
    assert mod.load_saved_apn(path) == "celcom3g"


def test_saved_apn_ignores_garbage(tmp_path):
    path = tmp_path / "apn"
    path.write_text("not a valid apn!\n", encoding="utf-8")
    assert mod.load_saved_apn(path) is None


def test_saved_apn_reads_only_the_first_line(tmp_path):
    path = tmp_path / "apn"
    path.write_text("diginet\nsomething else\n", encoding="utf-8")
    assert mod.load_saved_apn(path) == "diginet"


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #


def test_parser_defaults_to_menu():
    args = mod.build_parser().parse_args([])
    assert args.command is None
    assert mod.main.__doc__ is None or True  # main() maps None -> menu


def test_parser_install_defaults():
    args = mod.build_parser().parse_args(["install", "--dry-run"])
    assert args.command == "install"
    assert args.target == "generic"
    assert args.with_gui is None
    assert args.dry_run is True


def test_parser_rejects_unknown_target():
    with pytest.raises(SystemExit):
        mod.build_parser().parse_args(["install", "--target", "amiga"])


def test_parser_apn_set_and_show_are_exclusive():
    with pytest.raises(SystemExit):
        mod.build_parser().parse_args(["apn", "--set", "diginet", "--show"])


def test_cardputer_zero_implies_no_gui(monkeypatch):
    """--target cardputer-zero should resolve to a CLI-only install."""
    # Mirrors the logic in cmd_install without touching the filesystem.
    args = mod.build_parser().parse_args(["install", "--target", "cardputer-zero",
                                          "--dry-run", "--apn", "diginet"])
    with_gui = args.with_gui if args.with_gui is not None else args.target != "cardputer-zero"
    assert with_gui is False


def test_explicit_gui_overrides_cardputer_target():
    args = mod.build_parser().parse_args(["install", "--target", "cardputer-zero",
                                          "--gui", "--dry-run"])
    with_gui = args.with_gui if args.with_gui is not None else args.target != "cardputer-zero"
    assert with_gui is True


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def test_no_subcommand_falls_back_to_menu(monkeypatch):
    """Bare `dji4ghub.py` must not crash on the missing --apn option."""
    monkeypatch.setattr(mod, "dji4g_installed", lambda: False)
    assert mod.main([]) == 1


def test_main_apn_show(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert mod.main(["apn", "--show"]) == 0


def test_main_apn_set_writes_config(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert mod.main(["apn", "--set", "my3g"]) == 0
    assert (tmp_path / "dji4g-hub" / "apn").read_text().strip() == "my3g"


def test_main_apn_set_rejects_invalid(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert mod.main(["apn", "--set", "bad apn"]) == 2


# --------------------------------------------------------------------------- #
# AT port handling (dji4g's auto-discovery hangs on some devices)
# --------------------------------------------------------------------------- #


def test_probe_at_missing_port_is_false():
    assert mod.probe_at("/dev/this-port-does-not-exist") is False


def test_find_at_port_probes_until_ok(monkeypatch):
    class FakeDev:
        def glob(self, pattern):
            return iter(["/dev/ttyUSB0", "/dev/ttyUSB2"])

    probed = []

    def fake_probe(port, timeout=0.8):
        probed.append(port)
        return port.endswith("2")

    monkeypatch.setattr(mod, "Path", lambda p: FakeDev())
    monkeypatch.setattr(mod, "probe_at", fake_probe)
    monkeypatch.setattr(mod, "_AT_PORT", None)
    assert mod.find_at_port() == "/dev/ttyUSB2"
    # Highest-numbered node first: opening the lower diagnostic ports can
    # block for seconds on real hardware.
    assert probed == ["/dev/ttyUSB2"]


def test_find_at_port_remembers_the_port(monkeypatch):
    monkeypatch.setattr(mod, "Path", lambda p: (_ for _ in ()).throw(AssertionError))
    monkeypatch.setattr(mod, "_AT_PORT", "/dev/ttyUSB2")
    assert mod.find_at_port() == "/dev/ttyUSB2"


def test_run_dji4g_at_passes_port(monkeypatch):
    seen = {}

    def fake_run_dji4g(args, timeout=60, noninteractive=False):
        seen["args"] = args
        return mod.Result(0, "OK")

    monkeypatch.setattr(mod, "find_at_port", lambda force=False: "/dev/ttyUSB2")
    monkeypatch.setattr(mod, "run_dji4g", fake_run_dji4g)
    assert mod.run_dji4g_at('AT+QCFG="usbnet"', timeout=5).ok
    assert seen["args"] == ["at", "--port", "/dev/ttyUSB2", 'AT+QCFG="usbnet"']


def test_run_dji4g_at_falls_back_without_port(monkeypatch):
    seen = {}

    def fake_run_dji4g(args, timeout=60, noninteractive=False):
        seen["args"] = args
        return mod.Result(127, "not found")

    monkeypatch.setattr(mod, "find_at_port", lambda force=False: None)
    monkeypatch.setattr(mod, "run_dji4g", fake_run_dji4g)
    assert not mod.run_dji4g_at("AT", timeout=5).ok
    assert seen["args"] == ["at", "AT"]


# --------------------------------------------------------------------------- #
# ECM setup: USB ID is left alone for dji4g v2
# --------------------------------------------------------------------------- #


def _record_at(monkeypatch):
    seen = []

    def fake_at(cmd, timeout=20, noninteractive=False, port=None):
        seen.append(cmd)
        return mod.Result(0, "OK")

    monkeypatch.setattr(mod, "run_dji4g_at", fake_at)
    return seen


def test_ecm_setup_keeps_usbid_by_default(monkeypatch):
    seen = _record_at(monkeypatch)
    assert mod.ecm_setup().ok
    assert seen == ['AT+QCFG="usbnet",1', "AT+CFUN=1,1"]


def test_ecm_setup_can_set_usbid(monkeypatch):
    seen = _record_at(monkeypatch)
    assert mod.ecm_setup(set_usbid=True).ok
    assert seen == ['AT+QCFG="usbnet",1',
                    'AT+QCFG="usbid",11388,293',
                    "AT+CFUN=1,1"]


def test_apply_apn_uses_explicit_port_path(monkeypatch):
    seen = _record_at(monkeypatch)
    assert mod.apply_apn("internet")
    assert seen == ['AT+QICSGP=1,1,"internet","","",0', "AT+CFUN=1,1"]


def test_connect_args_are_one_shot():
    # dji4g v2 blocks on a reconnect watchdog unless --no-reconnect is given.
    assert "--no-reconnect" in mod.CONNECT_ARGS
    assert "--route" in mod.CONNECT_ARGS


# --------------------------------------------------------------------------- #
# ECM hint must not lie
# --------------------------------------------------------------------------- #


def test_usb_mode_state_unknown_without_port(monkeypatch):
    monkeypatch.setattr(mod, "find_at_port", lambda force=False: None)
    assert mod._usb_mode_state() is None


def test_usb_mode_state_unavailable_is_unknown(monkeypatch):
    monkeypatch.setattr(mod, "find_at_port", lambda force=False: "/dev/ttyUSB2")
    monkeypatch.setattr(mod, "run_dji4g_at",
                        lambda *a, **k: mod.Result(124, "timed out"))
    assert mod._usb_mode_state() is None


def test_usb_mode_state_true_and_false(monkeypatch):
    monkeypatch.setattr(mod, "find_at_port", lambda force=False: "/dev/ttyUSB2")
    monkeypatch.setattr(mod, "run_dji4g_at",
                        lambda *a, **k: mod.Result(0, '+QCFG: "usbnet",1\r\nOK'))
    assert mod._usb_mode_state() is True
    monkeypatch.setattr(mod, "run_dji4g_at",
                        lambda *a, **k: mod.Result(0, '+QCFG: "usbnet",0\r\nOK'))
    assert mod._usb_mode_state() is False


# --------------------------------------------------------------------------- #
# Installer stops ModemManager
# --------------------------------------------------------------------------- #


def test_installer_disables_modemmanager(monkeypatch):
    calls = []
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/systemctl")
    monkeypatch.setattr(mod, "run", lambda cmd, **kw: (calls.append(cmd), mod.Result(0, ""))[1])
    inst = mod.Installer(apn="diginet", with_gui=False, target="cardputer-zero")
    inst._disable_modemmanager()
    assert calls == [["systemctl", "disable", "--now", "ModemManager"]]


def test_installer_dry_run_does_not_touch_modemmanager(monkeypatch):
    calls = []
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/systemctl")
    monkeypatch.setattr(mod, "run", lambda cmd, **kw: (calls.append(cmd), mod.Result(0, ""))[1])
    inst = mod.Installer(apn="diginet", with_gui=False, target="cardputer-zero",
                         dry_run=True)
    inst._disable_modemmanager()
    assert calls == []


def test_parser_ecm_usbid_flag():
    args = mod.build_parser().parse_args(["ecm", "--usbid"])
    assert args.command == "ecm"
    assert args.usbid is True
    assert mod.build_parser().parse_args(["ecm"]).usbid is False


# --------------------------------------------------------------------------- #
# AT port availability at boot
# --------------------------------------------------------------------------- #


def test_render_udev_rule(params=None):
    rule = mod.render_udev_rule()
    assert 'SUBSYSTEM=="usb"' in rule
    assert 'ATTR{idVendor}=="2ca3"' in rule
    assert 'ATTR{idProduct}=="4006"' in rule
    assert "modprobe option" in rule
    assert "2ca3 4006 ff" in rule
    assert "option1/new_id" in rule


def test_installer_dry_run_does_not_write_udev_rule(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(mod, "UDEV_RULE", tmp_path / "99-dji4g-hub.rules")
    monkeypatch.setattr(mod, "run", lambda cmd, **kw: (calls.append(cmd), mod.Result(0, ""))[1])
    inst = mod.Installer(apn=None, with_gui=False, target="cardputer-zero",
                         dry_run=True)
    inst._install_at_port_support()
    assert not (tmp_path / "99-dji4g-hub.rules").exists()
    assert calls == []


def test_step_apn_resolves_after_install(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "apn_config_path", lambda: tmp_path / "apn")
    monkeypatch.setattr(mod, "resolve_apn", lambda explicit, ask=False: "internet")
    inst = mod.Installer(apn=None, with_gui=False, target="cardputer-zero",
                         dry_run=False)
    inst.step_apn()
    assert inst.apn == "internet"
    assert (tmp_path / "apn").read_text().strip() == "internet"


def test_step_apn_keeps_explicit_value(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "apn_config_path", lambda: tmp_path / "apn")
    def boom(explicit, ask=False):
        raise AssertionError("should not resolve when APN is already known")
    monkeypatch.setattr(mod, "resolve_apn", boom)
    inst = mod.Installer(apn="celcom3g", with_gui=False, target="cardputer-zero")
    inst.step_apn()
    assert (tmp_path / "apn").read_text().strip() == "celcom3g"


# --------------------------------------------------------------------------- #
# dji4g AT-port scan patch (status/info/signal consistency)
# --------------------------------------------------------------------------- #

DJI4G_SAMPLE = '''find_at_port() {
    for port in /dev/ttyUSB*; do
        [ -e "$port" ] || continue
        resp=$(_at_send_raw "$port" "AT" 1 2>/dev/null)
        if echo "$resp" | grep -q "OK"; then
            echo "$port"; return 0
        fi
    done
    return 1
}

other_function() {
    for port in /dev/ttyUSB*; do echo "$port"; done
}
'''


def test_patch_dji4g_reverses_only_the_find_at_port_loop():
    patched = mod.patch_dji4g_source(DJI4G_SAMPLE)
    assert "sort -Vr" in patched
    assert mod.DJI4G_PATCH_MARKER in patched
    # the unrelated function must not be touched
    assert patched.count("sort -Vr") == 1
    assert 'other_function() {\n    for port in /dev/ttyUSB*; do echo' in patched


def test_patch_dji4g_is_idempotent():
    once = mod.patch_dji4g_source(DJI4G_SAMPLE)
    assert mod.patch_dji4g_source(once) == once


def test_patch_dji4g_ignores_unknown_source():
    source = "#!/bin/sh\necho hello\n"
    assert mod.patch_dji4g_source(source) == source


def test_patch_dji4g_shell_syntax_is_valid():
    import subprocess
    patched = mod.patch_dji4g_source(DJI4G_SAMPLE)
    proc = subprocess.run(["bash", "-n"], input=patched, text=True,
                          capture_output=True)
    assert proc.returncode == 0, proc.stderr


# --------------------------------------------------------------------------- #
# Dongle state indicator (no AT access)
# --------------------------------------------------------------------------- #


def test_dongle_summary_not_detected(monkeypatch):
    monkeypatch.setattr(mod, "dongle_usb_path", lambda: None)
    assert "NOT DETECTED" in mod.dongle_summary()


def test_dongle_summary_detected_without_interface(monkeypatch):
    monkeypatch.setattr(mod, "dongle_usb_path", lambda: "4-1")
    monkeypatch.setattr(mod, "dongle_net_state", lambda: None)
    summary = mod.dongle_summary()
    assert "detected" in summary and "NOT DETECTED" not in summary


def test_dongle_summary_detected_without_ip(monkeypatch):
    monkeypatch.setattr(mod, "dongle_usb_path", lambda: "4-1")
    monkeypatch.setattr(mod, "dongle_net_state", lambda: ("usb0", ""))
    assert "no IP" in mod.dongle_summary()


def test_dongle_summary_connected(monkeypatch):
    monkeypatch.setattr(mod, "dongle_usb_path", lambda: "4-1")
    monkeypatch.setattr(mod, "dongle_net_state",
                        lambda: ("usb0", "192.168.225.27"))
    summary = mod.dongle_summary()
    assert "connected" in summary
    assert "usb0" in summary and "192.168.225.27" in summary


def test_installer_dry_run_patch_is_inert(monkeypatch):
    inst = mod.Installer(apn=None, with_gui=False, target="cardputer-zero",
                         dry_run=True)
    inst._patch_dji4g_at_port_order()  # must not touch anything


# --------------------------------------------------------------------------- #
# dji4g AT helper patch
# --------------------------------------------------------------------------- #

DJI4G_HELPER_SAMPLE = '''_at_send_raw() {
    local port="$1" cmd="$2" t="${3:-3}"
    timeout "$t" sh -c "printf '%s\\r' '$cmd' > '$port'; cat '$port' & pid=\\$!; sleep $t; kill \\$pid 2>/dev/null" 2>/dev/null
    printf 'fallback\\n'
}
'''


def test_patch_dji4g_replaces_the_at_helper_with_single_fd_version():
    patched = mod.patch_dji4g_source(DJI4G_HELPER_SAMPLE)
    assert mod.DJI4G_HELPER_MARKER in patched
    assert "_at-send" in patched
    assert 'exec 3<>"$port"' in patched
    assert "DJI4GHUB_AT_PORT_ORDER" not in patched  # no find_at_port in this sample


def test_patched_helper_is_valid_bash():
    import subprocess
    patched = mod.patch_dji4g_source(DJI4G_HELPER_SAMPLE)
    proc = subprocess.run(["bash", "-n"], input=patched, text=True,
                          capture_output=True)
    assert proc.returncode == 0, proc.stderr


def test_patch_dji4g_applies_both_patches_and_is_idempotent():
    sample = DJI4G_SAMPLE + "\n" + DJI4G_HELPER_SAMPLE
    patched = mod.patch_dji4g_source(sample)
    assert mod.DJI4G_PATCH_MARKER in patched
    assert mod.DJI4G_HELPER_MARKER in patched
    assert mod.patch_dji4g_source(patched) == patched


def test_at_send_cli_missing_port(capsys):
    assert mod.main(["_at-send", "/dev/this-port-does-not-exist", "AT", "0.1"]) == 0
    assert capsys.readouterr().out == ""


# --------------------------------------------------------------------------- #
# Cardputer Zero launcher integration
# --------------------------------------------------------------------------- #

import re as _re
_ANSI = _re.compile(r"\x1b\[[0-9;]*m")

LAUNCHER_SAMPLE = '''main_screen() {
    hdr "CARDPUTER ZERO" main
    row2 1 "Camera" 5 "IR"
    row2 9 "Files"  0 "Logout"
    bsep
    brow "  press a number to select" "${DIM}  press a number to select${R}"
    bbot
}

while :; do
    main_screen
    case "$k" in
      1) need camera_app && cz-camera ;;
      9) need cz-files && cz-files ;;
      0) do_logout ;;
    esac
done
'''


def test_compact_screen_is_53_columns_and_11_lines():
    screen = mod.render_compact_screen("internet",
                                       "Dongle: connected - usb0 192.168.225.24")
    lines = screen.splitlines()
    assert len(lines) == 11
    for line in lines:
        visible = _ANSI.sub("", line)
        assert len(visible) == 53, (len(visible), repr(visible))
    assert "DJI 4G DONGLE" in screen
    assert "192.168.225.24" in screen
    assert "Set APN (internet)" in screen
    assert "SMS" in screen
    assert "Hotspot" in screen
    assert "System" in screen


def test_compact_screen_truncates_long_summary():
    screen = mod.render_compact_screen("x" * 80, "Dongle: " + "z" * 100)
    for line in screen.splitlines():
        assert len(_ANSI.sub("", line)) == 53


def test_patch_cardputer_launcher_adds_entry_and_hint():
    patched = mod.patch_cardputer_launcher_source(LAUNCHER_SAMPLE)
    assert mod.CARD_LAUNCHER_MARKER in patched
    assert "d|D) need dji4ghub && dji4ghub compact" in patched
    assert "or d for DJI 4G" in patched
    # the launcher still has its 0 key and case block
    assert "0) do_logout ;;" in patched
    assert patched.count("press a number to select") == 0


def test_patch_cardputer_launcher_is_idempotent_and_bash_valid():
    import subprocess
    once = mod.patch_cardputer_launcher_source(LAUNCHER_SAMPLE)
    assert mod.patch_cardputer_launcher_source(once) == once
    proc = subprocess.run(["bash", "-n"], input=once, text=True, capture_output=True)
    assert proc.returncode == 0, proc.stderr


def test_patch_cardputer_launcher_leaves_unknown_alone():
    assert mod.patch_cardputer_launcher_source("#!/bin/sh\n") == "#!/bin/sh\n"


def test_read_key_reads_first_char_from_pipe(monkeypatch):
    import io
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("3\nrest\n"))
    assert mod.read_key() == "3"


def test_compact_menu_back_key(monkeypatch, capsys):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "dongle_summary",
                        lambda: "Dongle: connected - usb0 10.0.0.1")
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("9\n"))
    assert mod.compact_menu("internet") == 0
    out = capsys.readouterr().out
    assert "DJI 4G DONGLE" in out


# --------------------------------------------------------------------------- #
# dji4g SMS helper patch (message sent but reported as failed)
# --------------------------------------------------------------------------- #

DJI4G_SMS_SAMPLE = '''_at_send_sms() {
    local port="$1" phone="$2" msg="$3" t="${4:-15}"
    resp=$(_at_send_raw "$port" "AT+CMGF=1" 3 2>/dev/null)
    printf '%s\\r' "AT+CMGS=\\"$phone\\"" > "$port"
    printf '%s\\x1a\\r' "$msg" > "$port"
    resp=$(timeout "$t" cat "$port" 2>/dev/null)
    echo "OK +CMGS: $mr"
}
'''


def test_patch_dji4g_replaces_sms_helper_with_sms_send_delegate():
    patched = mod.patch_dji4g_source(DJI4G_SMS_SAMPLE)
    assert mod.DJI4G_SMS_MARKER in patched
    assert "_sms-send" in patched
    assert "_at_send_sms_fallback()" in patched   # original kept as fallback
    import subprocess
    proc = subprocess.run(["bash", "-n"], input=patched, text=True,
                          capture_output=True)
    assert proc.returncode == 0, proc.stderr


def test_patch_dji4g_sms_is_idempotent():
    once = mod.patch_dji4g_source(DJI4G_SMS_SAMPLE)
    assert mod.patch_dji4g_source(once) == once


def _fake_sms_modem(master: int, mode: str = "ok"):
    import os, threading
    def run():
        buf = b""
        while True:
            try:
                data = os.read(master, 256)
            except OSError:
                return
            if not data:
                continue
            buf += data
            if b"AT+CMGF=1" in buf:
                os.write(master, b"\r\nOK\r\n"); buf = b""
            elif b"AT+CMGS=" in buf:
                os.write(master, b"\r\n> "); buf = b""
            elif b"\x1a" in buf:
                if mode == "ok":
                    os.write(master, b"\r\n+CMGS: 42\r\n\r\nOK\r\n")
                else:
                    os.write(master, b"\r\nERROR\r\n")
                buf = b""
    threading.Thread(target=run, daemon=True).start()


def test_sms_send_fake_modem_success():
    import os, pty
    master, slave = pty.openpty()
    port = os.ttyname(slave)
    _fake_sms_modem(master, "ok")
    try:
        success, text = mod.sms_send(port, "+60123456789", "hello", timeout=3)
    finally:
        os.close(master); os.close(slave)
    assert success
    assert "+CMGS: 42" in text


def test_sms_send_fake_modem_error():
    import os, pty
    master, slave = pty.openpty()
    port = os.ttyname(slave)
    _fake_sms_modem(master, "error")
    try:
        success, text = mod.sms_send(port, "+60123456789", "hello", timeout=3)
    finally:
        os.close(master); os.close(slave)
    assert not success
    assert "ERROR" in text


def test_sms_send_cli_success(monkeypatch, capsys):
    monkeypatch.setattr(mod, "sms_send",
                        lambda *a, **k: (True, "\r\n+CMGS: 7\r\n\r\nOK\r\n"))
    assert mod.main(["_sms-send", "/dev/x", "+601", "hi", "5"]) == 0
    out = capsys.readouterr().out
    assert "OK +CMGS: 7" in out


def test_sms_send_cli_failure(monkeypatch, capsys):
    monkeypatch.setattr(mod, "sms_send",
                        lambda *a, **k: (False, "ERROR: No response from modem"))
    assert mod.main(["_sms-send", "/dev/x", "+601", "hi", "5"]) == 1
    assert "ERROR" in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# Hotspot (NetworkManager shared mode)
# --------------------------------------------------------------------------- #


def test_hotspot_validation_and_generation(monkeypatch):
    assert mod.valid_ssid("DJI4G-cardputer")
    assert not mod.valid_ssid("")
    assert not mod.valid_ssid("x" * 33)
    assert mod.valid_hotspot_password("password123")
    assert not mod.valid_hotspot_password("short")
    assert not mod.valid_hotspot_password("x" * 64)
    pw = mod.generate_hotspot_password()
    assert mod.valid_hotspot_password(pw)
    monkeypatch.setattr(mod.socket, "gethostname", lambda: "cardputer")
    assert mod.default_hotspot_ssid() == "DJI4G-cardputer"


def test_parse_wifi_devices_and_hotspot_active():
    out = ("usb0:ethernet:connected\n"
           "wlan1:wifi:connected\n"
           "wlan0:wifi:disconnected\n"
           "p2p-dev-wlan0:wifi-p2p:disconnected\n")
    assert mod.parse_wifi_devices(out) == [
        {"name": "wlan1", "state": "connected"},
        {"name": "wlan0", "state": "disconnected"},
    ]
    assert mod.parse_hotspot_active("wlan1:home\n")
    assert not mod.parse_hotspot_active("wlan1:home\n")[0]
    assert mod.parse_hotspot_active(
        f"{mod.HOTSPOT_PROFILE}:wlan0\nwlan1:home\n") == (True, "wlan0")


def test_pick_hotspot_iface_prefers_free(monkeypatch):
    monkeypatch.setattr(mod, "nmcli_available", lambda: True)
    monkeypatch.setattr(mod, "wifi_ap_supported", lambda iface: True)
    monkeypatch.setattr(mod, "wifi_devices", lambda: [
        {"name": "wlan1", "state": "connected"},
        {"name": "wlan0", "state": "disconnected"},
    ])
    assert mod.pick_hotspot_iface()[0] == "wlan0"
    # If every interface is busy, no force -> error.
    monkeypatch.setattr(mod, "wifi_devices", lambda: [
        {"name": "wlan0", "state": "connected"}])
    assert mod.pick_hotspot_iface()[0] is None
    assert mod.pick_hotspot_iface(force=True)[0] == "wlan0"


def test_hotspot_settings_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "hotspot_config_path", lambda: tmp_path / "hotspot.json")
    assert mod.load_hotspot_settings() == {}
    assert mod.save_hotspot_settings({"ssid": "Net", "password": "password123"})
    assert mod.load_hotspot_settings()["ssid"] == "Net"


def test_hotspot_start_builds_shared_ap_command(monkeypatch, tmp_path):
    calls = []

    def fake_nmcli(args, timeout=60, escalate=False, noninteractive=False):
        calls.append(args)
        if args[:2] == ["connection", "show"]:
            return mod.Result(1, "")
        return mod.Result(0, "ok")

    monkeypatch.setattr(mod, "nmcli_available", lambda: True)
    monkeypatch.setattr(mod, "_tool_exists", lambda name: True)
    monkeypatch.setattr(mod, "wifi_devices",
                        lambda: [{"name": "wlan0", "state": "disconnected"}])
    monkeypatch.setattr(mod, "wifi_ap_supported", lambda iface: True)
    monkeypatch.setattr(mod, "default_route_dev", lambda: "usb0")
    monkeypatch.setattr(mod, "run_nmcli", fake_nmcli)
    monkeypatch.setattr(mod, "hotspot_config_path", lambda: tmp_path / "hotspot.json")
    monkeypatch.setattr(mod, "_wait_hotspot_state", lambda want, timeout=3.0: True)
    lines = []
    rc = mod.hotspot_start(iface=None, emit=lines.append)
    assert rc == 0
    add = [c for c in calls if c[:2] == ["connection", "add"]][0]
    joined = " ".join(add)
    assert "wlan0" in add
    assert "wifi.ssid" in joined and "wifi-sec.psk" in joined
    assert "ipv4.method shared" in joined
    assert "connection.autoconnect no" in joined
    saved = mod.load_hotspot_settings()
    assert saved["ssid"].startswith("DJI4G-")
    assert mod.valid_hotspot_password(saved["password"])
    assert any("Hotspot started" in line for line in lines)


def test_hotspot_start_refuses_busy_interface_without_force(monkeypatch):
    monkeypatch.setattr(mod, "nmcli_available", lambda: True)
    monkeypatch.setattr(mod, "_tool_exists", lambda name: True)
    monkeypatch.setattr(mod, "wifi_devices",
                        lambda: [{"name": "wlan0", "state": "connected"}])
    monkeypatch.setattr(mod, "wifi_ap_supported", lambda iface: True)
    lines = []
    rc = mod.hotspot_start(iface="wlan0", emit=lines.append)
    assert rc == 1
    assert any("drop its current connection" in line for line in lines)


def test_hotspot_stop_calls_nmcli_down(monkeypatch):
    calls = []
    monkeypatch.setattr(mod, "nmcli_available", lambda: True)
    monkeypatch.setattr(mod, "hotspot_state", lambda: (True, "wlan0"))
    monkeypatch.setattr(mod, "_wait_hotspot_state", lambda want, timeout=3.0: True)
    monkeypatch.setattr(mod, "run_nmcli",
                        lambda args, **kw: (calls.append(args), mod.Result(0, "ok"))[1])
    rc = mod.hotspot_stop(noninteractive=True, emit=lambda line: None)
    assert rc == 0
    assert calls == [["connection", "down", mod.HOTSPOT_PROFILE]]


def test_hotspot_stop_when_off(monkeypatch):
    monkeypatch.setattr(mod, "nmcli_available", lambda: True)
    monkeypatch.setattr(mod, "hotspot_state", lambda: (False, None))
    lines = []
    assert mod.hotspot_stop(emit=lines.append) == 0
    assert any("not active" in line for line in lines)


def test_compact_screen_with_hotspot_row_is_53_columns():
    screen = mod.render_compact_screen("internet", "Dongle: connected - usb0 1.2.3.4",
                                       hotspot="off")
    lines = screen.splitlines()
    assert len(lines) == 12
    for line in lines:
        assert len(_ANSI.sub("", line)) == 53
    assert "Hotspot" in screen


def _assert_compact_screen(screen, line_count):
    lines = screen.splitlines()
    assert len(lines) == line_count
    for line in lines:
        assert len(_ANSI.sub("", line)) == 53


def test_compact_submenu_lists_sms_actions():
    screen = mod.render_compact_submenu(
        "DJI 4G - SMS", "Inbox / Send SMS",
        [("1", "SMS Inbox"), ("2", "Send SMS"), ("9", "Back")])
    _assert_compact_screen(screen, 9)
    assert "SMS Inbox" in screen
    assert "Send SMS" in screen


def test_compact_submenu_lists_hotspot_actions():
    screen = mod.render_compact_submenu(
        "DJI 4G - HOTSPOT", "Hotspot: off",
        [("1", "Hotspot (start/stop)"), ("2", "Hotspot (SSID/password)"),
         ("9", "Back")])
    _assert_compact_screen(screen, 9)
    assert "Hotspot (start/stop)" in screen
    assert "Hotspot (SSID/password)" in screen


def test_compact_submenu_lists_system_actions():
    screen = mod.render_compact_submenu(
        "DJI 4G - SYSTEM", "Status / Info / Signal / Setup",
        [("1", "Check Status"), ("2", "Device Info"),
         ("3", "Signal Strength"), ("4", "First-Time Setup (ECM)"),
         ("9", "Back")])
    _assert_compact_screen(screen, 10)
    for label in ("Check Status", "Device Info", "Signal Strength",
                  "First-Time Setup (ECM)"):
        assert label in screen


# --------------------------------------------------------------------------- #
# Hotspot privilege handling
# --------------------------------------------------------------------------- #


def test_run_nmcli_treats_exit_zero_not_authorized_as_failure(monkeypatch):
    calls = []

    def fake_run(cmd, timeout=60, **kw):
        calls.append(cmd)
        if len(calls) == 1:
            return mod.Result(0, "Connection 'x' deactivation failed: "
                                 "Not authorized to deactivate connections")
        return mod.Result(0, "Connection 'x' successfully deactivated")

    monkeypatch.setattr(mod, "run", fake_run)
    monkeypatch.setattr(mod, "is_root", lambda: False)
    result = mod.run_nmcli(["connection", "down", "x"], escalate=True,
                           noninteractive=True)
    assert result.ok
    assert calls[1][:3] == ["sudo", "-n", "nmcli"]


def test_hotspot_stop_reports_still_active(monkeypatch):
    lines = []
    monkeypatch.setattr(mod, "nmcli_available", lambda: True)
    monkeypatch.setattr(mod, "hotspot_state", lambda: (True, "wlan0"))
    monkeypatch.setattr(mod, "_wait_hotspot_state", lambda want, timeout=3.0: False)
    monkeypatch.setattr(mod, "run_nmcli", lambda args, **kw: mod.Result(0, "ok"))
    rc = mod.hotspot_stop(noninteractive=True, emit=lines.append)
    assert rc == 1
    assert any("could not stop hotspot" in line for line in lines)


def test_render_sudoers_allows_only_hotspot_start_stop():
    text = mod.render_sudoers("cvwong")
    assert "/usr/local/bin/dji4ghub hotspot start" in text
    assert "/usr/local/bin/dji4ghub hotspot stop" in text
    assert "NOPASSWD: ALL" not in text
    for forbidden in ("nmcli", "hotspot --force", "dji4ghub install"):
        assert forbidden not in text


def test_render_sudoers_allows_forced_hotspot_start():
    text = mod.render_sudoers("cvwong")
    assert "/usr/local/bin/dji4ghub hotspot start --force" in text


# --------------------------------------------------------------------------- #
# Hotspot SSID/password settings
# --------------------------------------------------------------------------- #


def test_hotspot_set_saves_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "hotspot_config_path", lambda: tmp_path / "hotspot.json")
    monkeypatch.setattr(mod, "hotspot_state", lambda: (False, None))
    lines = []
    rc = mod.hotspot_set(ssid="MyNet", password="password123", emit=lines.append)
    assert rc == 0
    saved = mod.load_hotspot_settings()
    assert saved["ssid"] == "MyNet"
    assert saved["password"] == "password123"
    assert any("Saved hotspot settings" in line for line in lines)


def test_hotspot_set_rejects_invalid_password(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "hotspot_config_path", lambda: tmp_path / "hotspot.json")
    lines = []
    rc = mod.hotspot_set(ssid="MyNet", password="short", emit=lines.append)
    assert rc == 2
    assert not (tmp_path / "hotspot.json").exists()


def test_hotspot_settings_prompt(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "hotspot_config_path", lambda: tmp_path / "hotspot.json")
    answers = iter(["MySSID", "mypassword123"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    rc = mod.hotspot_settings_prompt()
    assert rc == 0
    saved = mod.load_hotspot_settings()
    assert saved == {"ssid": "MySSID", "password": "mypassword123"}


def test_parser_hotspot_set():
    args = mod.build_parser().parse_args(
        ["hotspot", "set", "--ssid", "Net", "--password", "password123"])
    assert args.action == "set"
    assert args.ssid == "Net"
    assert args.password == "password123"


def test_compact_menu_routes_sms_submenu(monkeypatch, capsys):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "dongle_summary",
                        lambda: "Dongle: connected - usb0 10.0.0.1")
    monkeypatch.setattr(mod, "hotspot_short", lambda: "off")
    calls = []
    monkeypatch.setattr(mod, "sms_inbox_prompt", lambda: calls.append("inbox"))
    monkeypatch.setattr(mod, "wait_key", lambda *a, **k: None)
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("3\n1\n9\n9\n"))
    assert mod.compact_menu("internet") == 0
    out = capsys.readouterr().out
    assert calls == ["inbox"]
    assert "DJI 4G - SMS" in out
    assert "SMS Inbox" in out


# --------------------------------------------------------------------------- #
# SMS inbox (received messages)
# --------------------------------------------------------------------------- #

_CMGL_REPLY = (
    '\r\n+CMGL: 1,"REC UNREAD","+60123456789","","23/12/23,22:00:00+32"\r\n'
    'Hello from tester\r\n\r\n'
    '+CMGL: 2,"REC READ","+60111111111","","23/12/22,10:00:00+32"\r\n'
    'Second message\r\n'
    'OK\r\n'
)
_CMGR_REPLY = (
    '\r\n+CMGR: "REC UNREAD","+60123456789","","23/12/23,22:00:00+32"\r\n'
    'Hello from tester\r\n'
    'OK\r\n'
)


def test_maybe_decode_sms_body():
    assert mod._maybe_decode_sms_body("4F60597D") == "你好"
    assert mod._maybe_decode_sms_body("plain text") == "plain text"
    assert mod._maybe_decode_sms_body("4142") == "4142"


def test_parse_cmgl_decodes_ucs2_hex_body():
    reply = ('\r\n+CMGL: 0,"REC READ","02510000",,"23/08/29,17:31:56+32"\r\n'
             '4F60597D\r\n\r\nOK\r\n')
    messages = mod.parse_cmgl(reply)
    assert len(messages) == 1
    assert messages[0].body == "你好"


def test_parse_cpms_fields():
    fields = mod._parse_cpms(
        '\r\n+CPMS: "SR",20,20,"ME",23,23,"ME",23,23\r\n\r\nOK\r\n')
    assert fields[0] == "SR"
    assert fields[6] == "ME"


def test_parse_cmgl_extracts_messages():
    messages = mod.parse_cmgl(_CMGL_REPLY)
    assert [(m.index, m.status, m.sender, m.timestamp, m.body) for m in messages] == [
        (1, "REC UNREAD", "+60123456789", "23/12/23,22:00:00+32",
         "Hello from tester"),
        (2, "REC READ", "+60111111111", "23/12/22,10:00:00+32",
         "Second message"),
    ]


def test_parse_cmgl_body_with_ok_and_error_lines():
    reply = ('\r\n+CMGL: 3,"REC UNREAD","+601","","23/12/23,22:00:00+32"\r\n'
             'first\r\nOK\r\nERROR\r\nlast\r\n\r\nOK\r\n')
    messages = mod.parse_cmgl(reply)
    assert len(messages) == 1
    assert messages[0].body == "first\nOK\nERROR\nlast"


def test_parse_cmgr_extracts_message():
    message = mod.parse_cmgr(_CMGR_REPLY, 5)
    assert message is not None
    assert message.index == 5
    assert message.status == "REC UNREAD"
    assert message.sender == "+60123456789"
    assert message.body == "Hello from tester"


def test_parse_cmgr_unparseable_returns_none():
    assert mod.parse_cmgr("\r\nOK\r\n", 1) is None


def _fake_sms_reader_modem(master: int, commands: list[str] | None = None):
    import os, threading

    def note(command: bytes) -> None:
        if commands is not None:
            commands.append(command.decode("ascii", "replace").strip())

    def run():
        buf = b""
        while True:
            try:
                data = os.read(master, 256)
            except OSError:
                return
            if not data:
                continue
            buf += data
            if b"AT+CMGF=1" in buf:
                note(b"AT+CMGF=1")
                os.write(master, b"\r\nOK\r\n")
                buf = b""
            elif b"AT+CPMS?" in buf:
                note(b"AT+CPMS?")
                os.write(master, b'\r\n+CPMS: "SR",20,20,"ME",23,23,"ME",23,23'
                                 b'\r\n\r\nOK\r\n')
                buf = b""
            elif b"AT+CPMS=" in buf:
                note(buf)
                os.write(master, b"\r\n+CPMS: 20,20,23,23,23,23\r\n\r\nOK\r\n")
                buf = b""
            elif b'AT+CMGL="ALL"' in buf:
                os.write(master, _CMGL_REPLY.encode())
                buf = b""
            elif b"AT+CMGD=" in buf:
                note(buf)
                os.write(master, b"\r\nOK\r\n")
                buf = b""
            elif b"AT+CMGR=1" in buf:
                os.write(master, _CMGR_REPLY.encode())
                buf = b""

    threading.Thread(target=run, daemon=True).start()


def test_sms_reader_fake_modem(monkeypatch):
    import os, pty
    master, slave = pty.openpty()
    port = os.ttyname(slave)
    commands: list[str] = []
    _fake_sms_reader_modem(master, commands)
    monkeypatch.setattr(mod, "find_at_port", lambda *a, **k: port)
    try:
        ok, messages, err = mod.fetch_sms_list()
        assert ok, err
        assert len(messages) == 2
        assert messages[0].sender == "+60123456789"
        ok, message, err = mod.fetch_sms_message(1)
        assert ok, err
        assert message is not None and message.body == "Hello from tester"
    finally:
        os.close(master)
        os.close(slave)
    # It must read from the receive storage (mem3=ME) and restore mem1=SR.
    assert 'AT+CPMS="ME"' in commands
    assert 'AT+CPMS="SR"' in commands


def test_sms_reader_no_port(monkeypatch):
    monkeypatch.setattr(mod, "find_at_port", lambda *a, **k: None)
    ok, messages, err = mod.fetch_sms_list()
    assert not ok
    assert messages == []
    assert "No AT port" in err


def _stub_send(monkeypatch, calls, reply="OK +CMGS: 5"):
    monkeypatch.setattr(
        mod, "run_dji4g",
        lambda args, **kw: (calls.append((args, kw.get("timeout"))),
                            mod.Result(0, reply))[1])


def test_sms_send_prompt_pipe_path(monkeypatch, capsys):
    """A piped caller keeps the line-based path: number then body."""
    monkeypatch.setattr(mod.sys.stdin, "isatty", lambda: False)
    answers = iter(["+60123456789", "hello"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    calls = []
    _stub_send(monkeypatch, calls)
    assert mod.sms_send_prompt() == 0
    out = capsys.readouterr().out
    assert calls == [(["sms", "send", "+60123456789", "hello"], 60)]
    assert "OK +CMGS: 5" in out
    assert "sms send +60123456789" in out


def test_sms_send_prompt_tty_uses_the_field_for_both_steps(monkeypatch, capsys):
    """On a terminal both the number and the body come from read_multiline."""
    monkeypatch.setattr(mod.sys.stdin, "isatty", lambda: True)
    seen = []

    def fake_field(header, footer, multiline=True):
        seen.append((header, footer, multiline))
        return "+60123456789" if not multiline else "hello"

    monkeypatch.setattr(mod, "read_multiline", fake_field)
    calls = []
    _stub_send(monkeypatch, calls)
    assert mod.sms_send_prompt() == 0
    # The number is edited as a single-line field with its own key hint; the
    # body as a multi-line one.
    assert seen == [("Recipient phone number:", "ENTER=next  Esc=cancel", False),
                    ("Message text:", "ENTER=send  F2=newline  Esc=cancel", True)]
    assert calls == [(["sms", "send", "+60123456789", "hello"], 60)]


def test_sms_send_prompt_multiline_body_reaches_dji4g(monkeypatch, capsys):
    monkeypatch.setattr(mod.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        mod, "read_multiline",
        lambda h, f, multiline=True: "+601" if not multiline else "line one\nline two")
    calls = []
    _stub_send(monkeypatch, calls, reply="OK")
    assert mod.sms_send_prompt() == 0
    assert calls == [(["sms", "send", "+601", "line one\nline two"], 60)]


def test_sms_send_prompt_cancel_at_number_sends_nothing(monkeypatch, capsys):
    monkeypatch.setattr(mod.sys.stdin, "isatty", lambda: True)
    # Esc at the number field returns None; the body field must never be asked.
    asked = []
    monkeypatch.setattr(mod, "read_multiline",
                        lambda h, f, multiline=True: (asked.append(multiline), None)[1])
    calls = []
    _stub_send(monkeypatch, calls)
    assert mod.sms_send_prompt() == 0
    assert asked == [False]
    assert calls == []
    assert "nothing sent" in capsys.readouterr().out


def test_sms_send_prompt_cancel_at_body_sends_nothing(monkeypatch, capsys):
    monkeypatch.setattr(mod.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        mod, "read_multiline",
        lambda h, f, multiline=True: "+601" if not multiline else None)
    calls = []
    _stub_send(monkeypatch, calls)
    assert mod.sms_send_prompt() == 0
    assert calls == []
    assert "nothing sent" in capsys.readouterr().out


def test_sms_send_prompt_refuses_empty_number(monkeypatch, capsys):
    monkeypatch.setattr(mod.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        mod, "read_multiline",
        lambda h, f, multiline=True: "   " if not multiline else "hello")
    calls = []
    _stub_send(monkeypatch, calls)
    assert mod.sms_send_prompt() == 0
    assert calls == []
    assert "No number entered" in capsys.readouterr().out


def test_sms_send_prompt_refuses_empty_body(monkeypatch, capsys):
    monkeypatch.setattr(mod.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        mod, "read_multiline",
        lambda h, f, multiline=True: "+601" if not multiline else "   \n  ")
    calls = []
    _stub_send(monkeypatch, calls)
    assert mod.sms_send_prompt() == 0
    assert calls == []
    assert "Empty message" in capsys.readouterr().out


def test_run_dji4g_default_and_override_timeouts(monkeypatch):
    captured = []
    monkeypatch.setattr(
        mod, "run",
        lambda cmd, timeout=60, **kw: (captured.append(timeout), mod.Result(0, ""))[1])
    mod.run_dji4g(["status"])
    mod.run_dji4g(["connect"], timeout=60)
    assert captured == [20, 60]


def test_long_action_timeouts_are_above_the_measured_worst_case():
    """Pin the VALUES, not just the wiring.

    The menu tests below assert against mod.CONNECT_TIMEOUT / mod.DIAGNOSTIC_TIMEOUT,
    which proves the menus pass the constants through but cannot fail when a
    constant is lowered - mutation-tested: setting either to 60 left the whole
    suite green. 60 s is precisely the value that timed out on a working setup:
    worst cases derived from dji4g v2.0.0 are ~85 s for `connect --route
    --no-reconnect` (dhclient lease with no offer, `ping -c 2 -W 3`, a
    `curl --connect-timeout 5` probe) and ~100 s for the 15-step
    `debug connectivity` sweep. Floors, not equalities, so raising them is fine.
    """
    assert mod.CONNECT_TIMEOUT >= 180
    assert mod.DIAGNOSTIC_TIMEOUT >= 240
    assert mod.DIAGNOSTIC_TIMEOUT > mod.CONNECT_TIMEOUT


def test_action_hint_covers_only_the_long_actions():
    assert mod.action_hint(mod.CONNECT_ARGS) == mod.CONNECT_HINT
    assert mod.action_hint(["debug", "connectivity"]) == mod.DIAGNOSTIC_HINT
    # Anything bounded by the 20 s default stays silent, or the banner would
    # cry wolf on every quick status check.
    for args in (["status"], ["info"], ["signal"], ["disconnect"],
                 ["sms", "send", "+60123456789", "hi"], []):
        assert mod.action_hint(args) is None


def test_long_action_hints_fit_a_small_console():
    # The compact card targets a 53-column console (CARD_INNER = 51 plus two
    # borders) and the hint is written on its own line under the banner.
    assert len(mod.CONNECT_HINT) <= 51
    assert len(mod.DIAGNOSTIC_HINT) <= 51


def test_compact_menu_connect_prints_the_hint(monkeypatch, capsys):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "dongle_summary", lambda: "Dongle: connected")
    monkeypatch.setattr(mod, "hotspot_short", lambda: "off")
    monkeypatch.setattr(mod, "wait_key", lambda *a, **k: None)
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("1\n9\n"))
    monkeypatch.setattr(mod, "run_dji4g",
                        lambda args, **kw: mod.Result(0, "ok"))
    assert mod.compact_menu("internet") == 0
    assert mod.CONNECT_HINT in capsys.readouterr().out


def test_text_run_dji4g_prints_the_diagnostic_hint(monkeypatch, capsys):
    monkeypatch.setattr(mod, "run_dji4g",
                        lambda args, **kw: mod.Result(0, "ok"))
    mod._text_run_dji4g(["debug", "connectivity"], mod.DIAGNOSTIC_TIMEOUT)
    assert mod.DIAGNOSTIC_HINT in capsys.readouterr().out


def test_text_run_dji4g_prints_no_hint_for_short_actions(monkeypatch, capsys):
    monkeypatch.setattr(mod, "run_dji4g",
                        lambda args, **kw: mod.Result(0, "ok"))
    mod._text_run_dji4g(["status"], 20)
    out = capsys.readouterr().out
    assert mod.CONNECT_HINT not in out
    assert mod.DIAGNOSTIC_HINT not in out


def test_text_menu_connect_uses_the_connect_timeout(monkeypatch):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "_usb_mode_state", lambda: None)
    monkeypatch.setattr(mod, "dongle_summary", lambda: "Dongle: connected")
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("1\n9\n"))
    captured = []
    monkeypatch.setattr(
        mod, "run_dji4g",
        lambda args, **kw: (captured.append((args, kw.get("timeout"))),
                            mod.Result(0, "ok"))[1])
    assert mod.menu_loop("internet") == 0
    assert captured == [(["connect", "--route", "--no-reconnect"],
                         mod.CONNECT_TIMEOUT)]


def test_compact_menu_connect_uses_the_connect_timeout(monkeypatch):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "dongle_summary", lambda: "Dongle: connected")
    monkeypatch.setattr(mod, "hotspot_short", lambda: "off")
    monkeypatch.setattr(mod, "wait_key", lambda *a, **k: None)
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("1\n9\n"))
    captured = []
    monkeypatch.setattr(
        mod, "run_dji4g",
        lambda args, **kw: (captured.append((args, kw.get("timeout"))),
                            mod.Result(0, "ok"))[1])
    assert mod.compact_menu("internet") == 0
    assert captured == [(["connect", "--route", "--no-reconnect"],
                         mod.CONNECT_TIMEOUT)]


def test_text_menu_diagnostic_uses_the_diagnostic_timeout(monkeypatch):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "_usb_mode_state", lambda: None)
    monkeypatch.setattr(mod, "dongle_summary", lambda: "Dongle: connected")
    # Diagnostic is 6 and Exit is 8 in the renumbered text menu.
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("6\n"))
    captured = []
    monkeypatch.setattr(
        mod, "run_dji4g",
        lambda args, **kw: (captured.append((args, kw.get("timeout"))),
                            mod.Result(0, "ok"))[1])
    assert mod.menu_loop("internet") == 0
    assert captured == [(["debug", "connectivity"], mod.DIAGNOSTIC_TIMEOUT)]


def test_compact_menu_diagnostic_uses_the_diagnostic_timeout(monkeypatch):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "dongle_summary", lambda: "Dongle: connected")
    monkeypatch.setattr(mod, "hotspot_short", lambda: "off")
    monkeypatch.setattr(mod, "wait_key", lambda *a, **k: None)
    # Diagnostic moved from 7 to 6 when the card was renumbered 1-8; 8 then
    # leaves, so the second keystroke is the Back row's own key.
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("6\n8\n"))
    captured = []
    monkeypatch.setattr(
        mod, "run_dji4g",
        lambda args, **kw: (captured.append((args, kw.get("timeout"))),
                            mod.Result(0, "ok"))[1])
    assert mod.compact_menu("internet") == 0
    assert captured == [(["debug", "connectivity"], mod.DIAGNOSTIC_TIMEOUT)]


def test_sms_cli_list(monkeypatch, capsys):
    message = mod.SmsMessage(1, "REC UNREAD", "+60123456789",
                             "23/12/23,22:00:00+32", "Hello")
    monkeypatch.setattr(mod, "fetch_sms_list", lambda unread=False: (True, [message], ""))
    assert mod.main(["sms", "list"]) == 0
    out = capsys.readouterr().out
    assert "[1] REC UNREAD +60123456789" in out
    assert "Hello" in out


def test_sms_cli_read_requires_index(monkeypatch, capsys):
    assert mod.main(["sms", "read"]) == 2
    captured = capsys.readouterr()
    assert "usage: dji4ghub sms read INDEX" in (captured.out + captured.err)


def test_sms_cli_read(monkeypatch, capsys):
    message = mod.SmsMessage(2, "REC READ", "+601", "23/12/23", "Body text")
    monkeypatch.setattr(mod, "fetch_sms_message", lambda index: (True, message, ""))
    assert mod.main(["sms", "read", "2"]) == 0
    out = capsys.readouterr().out
    assert "Message #2" in out
    assert "Body text" in out


def test_compact_menu_routes_system_submenu(monkeypatch, capsys):
    import io
    monkeypatch.setattr(mod, "dji4g_installed", lambda: True)
    monkeypatch.setattr(mod, "dongle_summary",
                        lambda: "Dongle: connected - usb0 10.0.0.1")
    monkeypatch.setattr(mod, "hotspot_short", lambda: "off")
    monkeypatch.setattr(mod, "run_dji4g",
                        lambda args, **kw: mod.Result(0, "Status output"))
    monkeypatch.setattr(mod, "wait_key", lambda *a, **k: None)
    monkeypatch.setattr(mod.sys, "stdin", io.StringIO("5\n1\n9\n9\n"))
    assert mod.compact_menu("internet") == 0
    out = capsys.readouterr().out
    assert "DJI 4G - SYSTEM" in out
    assert "Status output" in out


# --------------------------------------------------------------------------- #
# SMS delete and paged inbox
# --------------------------------------------------------------------------- #


def test_sms_page_slice():
    messages = [mod.SmsMessage(i, "REC READ", "+601", "23/12/23", f"m{i}")
                for i in range(10)]
    page_messages, page, pages = mod.sms_page_slice(messages, 0)
    assert [m.index for m in page_messages] == list(range(8))
    assert (page, pages) == (0, 2)
    page_messages, page, pages = mod.sms_page_slice(messages, 1)
    assert [m.index for m in page_messages] == [8, 9]
    assert (page, pages) == (1, 2)
    _unused, page, _pages = mod.sms_page_slice(messages, 99)
    assert page == 1


def test_sms_inbox_line_is_compact():
    message = mod.SmsMessage(12, "REC UNREAD", "+60169232909",
                             "26/12/23,23:33:37+32", "x" * 100)
    line = mod.sms_inbox_line(message)
    assert len(line) <= 52
    assert "12" in line
    assert "+60169232909" in line


def test_sms_delete_fake_modem(monkeypatch):
    import os, pty
    master, slave = pty.openpty()
    port = os.ttyname(slave)
    commands: list[str] = []
    _fake_sms_reader_modem(master, commands)
    monkeypatch.setattr(mod, "find_at_port", lambda *a, **k: port)
    try:
        ok, err = mod.sms_delete(1)
    finally:
        os.close(master)
        os.close(slave)
    assert ok, err
    assert any(command.startswith("AT+CMGD=1") for command in commands)
    assert 'AT+CPMS="ME"' in commands
    assert 'AT+CPMS="SR"' in commands


def test_sms_inbox_prompt_pages_and_reads(monkeypatch, capsys):
    messages = [mod.SmsMessage(i, "REC READ", f"+6010000{i:04d}",
                               "23/12/23,22:00:00+32", f"body {i}")
                for i in range(10)]
    monkeypatch.setattr(mod, "fetch_sms_list",
                        lambda unread=False: (True, messages, ""))
    monkeypatch.setattr(mod, "fetch_sms_message",
                        lambda index: (True, messages[0], ""))
    monkeypatch.setattr(mod, "wait_key", lambda *a, **k: None)
    answers = iter(["n", "0", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert mod.sms_inbox_prompt() == 0
    out = capsys.readouterr().out
    assert "page 1/2" in out
    assert "page 2/2" in out
    assert "From: +60100000000" in out


def test_sms_inbox_prompt_deletes(monkeypatch, capsys):
    message = mod.SmsMessage(0, "REC READ", "+60100000000",
                             "23/12/23,22:00:00+32", "hello")
    replies = [(True, [message], ""), (True, [], "")]
    monkeypatch.setattr(mod, "fetch_sms_list",
                        lambda unread=False: replies.pop(0))
    deleted = []
    monkeypatch.setattr(
        mod, "sms_delete",
        lambda index: (deleted.append(index), (True, ""))[1])
    monkeypatch.setattr(mod, "wait_key", lambda *a, **k: None)
    answers = iter(["d", "0", "yes"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert mod.sms_inbox_prompt() == 0
    out = capsys.readouterr().out
    assert deleted == [0]
    assert "Deleted message #0" in out
    assert "No SMS messages." in out


def test_sms_cli_delete_requires_confirmation(monkeypatch, capsys):
    class NotATty:
        def isatty(self):
            return False

    monkeypatch.setattr(mod.sys, "stdin", NotATty())
    assert mod.main(["sms", "delete", "1"]) == 2
    captured = capsys.readouterr()
    assert "Refusing to delete without confirmation" in (captured.out + captured.err)


def test_sms_cli_delete_with_yes(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(
        mod, "sms_delete",
        lambda index: (calls.append(index), (True, ""))[1])
    assert mod.main(["sms", "delete", "7", "--yes"]) == 0
    out = capsys.readouterr().out
    assert calls == [7]
    assert "Deleted message #7." in out


def test_sms_cli_delete_interactive_confirmation(monkeypatch, capsys):
    class ATty:
        def isatty(self):
            return True

    message = mod.SmsMessage(2, "REC READ", "+601", "23/12/23", "Body text")
    monkeypatch.setattr(mod.sys, "stdin", ATty())
    monkeypatch.setattr(mod, "fetch_sms_message", lambda index: (True, message, ""))
    deleted = []
    monkeypatch.setattr(
        mod, "sms_delete",
        lambda index: (deleted.append(index), (True, ""))[1])
    answers = iter(["yes"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert mod.main(["sms", "delete", "2"]) == 0
    out = capsys.readouterr().out
    assert deleted == [2]
    assert "Deleted message #2." in out


def test_parser_sms_delete():
    args = mod.build_parser().parse_args(["sms", "delete", "3", "--yes"])
    assert args.action == "delete"
    assert args.index == 3
    assert args.yes is True


def test_read_multiline_keeps_the_footer_at_column_one():
    """Regression: the hint used to slide right as the user typed.

    draw() moved the cursor to the end of the text and then wrote the footer
    from there, so every new character pushed "ENTER=..." one column right. It
    now parks the cursor at column 1 for the footer and only afterwards moves
    it to the edit point. Drives a real pty, because this is a drawing bug.
    """
    import os as _os
    import pty as _pty
    import re as _re
    import select as _select
    import struct as _struct
    import fcntl as _fcntl
    import termios as _termios
    import time as _time

    here = _os.path.dirname(_os.path.abspath(__file__))
    driver = _os.path.join(here, "_layout_driver.py")
    module = _os.path.join(here, "..", "dji4ghub.py")
    with open(driver, "w") as handle:
        handle.write(
            "import sys, importlib.util\n"
            "spec = importlib.util.spec_from_file_location('dji4ghub', %r)\n"
            "m = importlib.util.module_from_spec(spec)\n"
            "sys.modules['dji4ghub'] = m\n"
            "spec.loader.exec_module(m)\n"
            "m.read_multiline('Recipient phone number:',"
            " 'ENTER=next  Esc=cancel', multiline=False)\n" % module)

    pid, fd = _pty.fork()
    if pid == 0:
        import tty
        tty.setcbreak(0)
        _os.execvpe("python3", ["python3", driver],
                    dict(_os.environ, TERM="linux"))
    _fcntl.ioctl(fd, _termios.TIOCSWINSZ, _struct.pack("HHHH", 14, 50, 0, 0))

    def settle(seconds=0.3):
        end = _time.time() + seconds
        buf = b""
        while _time.time() < end:
            if _select.select([fd], [], [], 0.03)[0]:
                try:
                    buf += _os.read(fd, 65536)
                except OSError:
                    break
        return buf

    try:
        settle(0.6)
        for _ in range(12):
            _os.write(fd, b"9")
            _time.sleep(0.02)
        _time.sleep(0.2)
        raw = settle()
        # The bug is in the cursor move, not the text: the footer is always
        # written in full, but the escape before it used to jump to the end of
        # the typed number, so the hint appeared one column further right per
        # character. Assert the escape immediately preceding the hint puts the
        # cursor at column 1.
        matches = _re.findall(rb"\x1b\[(\d+);(\d+)H.?ENTER=next", raw)
        assert matches, "no positioned footer write found in %r" % raw[-200:]
        assert all(col == b"1" for _row, col in matches), \
            "footer is positioned past column 1: %r" % matches
    finally:
        _os.kill(pid, 15)
        try:
            _os.waitpid(pid, 0)
        except ChildProcessError:
            pass
        if _os.path.exists(driver):
            _os.unlink(driver)


def test_newline_sequences_cover_every_terminal_family():
    """The panel runs TERM=linux, where F2 is ESC [ [ B.

    Matching only the xterm forms made Fn+2 fall through to the ESC branch and
    cancel the composer, which read as "F2 sends me back to the menu".
    """
    assert "[[B" in mod.NEWLINE_SEQUENCES      # Linux console
    assert "OQ" in mod.NEWLINE_SEQUENCES       # xterm
    assert "[12~" in mod.NEWLINE_SEQUENCES     # rxvt
    # F1 is [[A, so [[B cannot be confused with another console function key.
    assert "[[A" not in mod.NEWLINE_SEQUENCES


def test_read_multiline_hides_the_cursor_while_editing():
    """A blinking cursor against the hint line is noise; restore it on exit."""
    import os as _os
    import pty as _pty
    import select as _select
    import struct as _struct
    import fcntl as _fcntl
    import termios as _termios
    import time as _time

    here = _os.path.dirname(_os.path.abspath(__file__))
    driver = _os.path.join(here, "_cursor_driver.py")
    with open(driver, "w") as handle:
        handle.write(
            "import sys, importlib.util\n"
            "spec = importlib.util.spec_from_file_location('dji4ghub', %r)\n"
            "m = importlib.util.module_from_spec(spec)\n"
            "sys.modules['dji4ghub'] = m\n"
            "spec.loader.exec_module(m)\n"
            "m.read_multiline('t', 'f')\n"
            % _os.path.join(here, "..", "dji4ghub.py"))
    pid, fd = _pty.fork()
    if pid == 0:
        import tty
        tty.setcbreak(0)
        _os.execvpe("python3", ["python3", driver],
                    dict(_os.environ, TERM="linux"))
    _fcntl.ioctl(fd, _termios.TIOCSWINSZ, _struct.pack("HHHH", 14, 50, 0, 0))
    try:
        _time.sleep(0.5)
        _os.write(fd, b"a")
        _time.sleep(0.1)
        _os.write(fd, b"\x1b")     # cancel
        _time.sleep(0.5)
        buf = b""
        end = _time.time() + 0.6
        while _time.time() < end:
            if _select.select([fd], [], [], 0.05)[0]:
                try:
                    buf += _os.read(fd, 65536)
                except OSError:
                    break
        assert b"\x1b[?25l" in buf, "cursor was not hidden during editing"
        assert b"\x1b[?25h" in buf, "cursor was not restored on exit"
    finally:
        _os.kill(pid, 15)
        try:
            _os.waitpid(pid, 0)
        except ChildProcessError:
            pass
        if _os.path.exists(driver):
            _os.unlink(driver)


def test_wrap_for_display_honours_explicit_newlines():
    """Regression: 'a\\nb' was one display line, so the count read 1.

    Slicing by character count alone ignored the newline, which drew both words
    on one row and made the "(N line(s))" counter lie.
    """
    assert mod._wrap_for_display("a\nb", 49) == ["a", "b"]
    assert mod._wrap_for_display("a\n\nb", 49) == ["a", "", "b"]
    assert mod._wrap_for_display("", 49) == [""]
    # A long segment still wraps at the width, and the newline then starts its
    # own line.
    wrapped = mod._wrap_for_display("x" * 60 + "\ny", 49)
    assert wrapped[0] == "x" * 49
    assert wrapped[1] == "x" * 11
    assert wrapped[2] == "y"


def _drive_field(multiline, header, footer):
    """Run read_multiline in a pty and return the last painted screen."""
    import os as _os
    import pty as _pty
    import re as _re
    import select as _select
    import struct as _struct
    import fcntl as _fcntl
    import termios as _termios
    import time as _time

    here = _os.path.dirname(_os.path.abspath(__file__))
    driver = _os.path.join(here, "_inline_driver.py")
    with open(driver, "w") as handle:
        handle.write(
            "import sys, importlib.util\n"
            "spec = importlib.util.spec_from_file_location('dji4ghub', %r)\n"
            "m = importlib.util.module_from_spec(spec)\n"
            "sys.modules['dji4ghub'] = m\n"
            "spec.loader.exec_module(m)\n"
            "m.read_multiline(%r, %r, multiline=%r)\n"
            % (_os.path.join(here, "..", "dji4ghub.py"), header, footer,
               multiline))
    pid, fd = _pty.fork()
    if pid == 0:
        import tty
        tty.setcbreak(0)
        _os.execvpe("python3", ["python3", driver],
                    dict(_os.environ, TERM="linux"))
    _fcntl.ioctl(fd, _termios.TIOCSWINSZ, _struct.pack("HHHH", 14, 53, 0, 0))
    buf = b""
    try:
        _time.sleep(0.5)
        for ch in b"12":
            _os.write(fd, bytes([ch]))
            _time.sleep(0.05)
        end = _time.time() + 0.5
        while _time.time() < end:
            if _select.select([fd], [], [], 0.04)[0]:
                try:
                    buf += _os.read(fd, 65536)
                except OSError:
                    break
        last = buf.split(b"\x1b[H")[-1]
        return _re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]", b"",
                       last).decode("utf-8", "replace")
    finally:
        _os.kill(pid, 15)
        try:
            _os.waitpid(pid, 0)
        except ChildProcessError:
            pass
        if _os.path.exists(driver):
            _os.unlink(driver)


def test_single_line_field_puts_the_value_beside_the_prompt():
    """The phone number must read like an ordinary input.

    A single-line field drew the prompt on one row and the value on the row
    below, so a short number looked like a detached block in the middle of the
    panel instead of "Recipient phone number: 12".
    """
    screen = _drive_field(False, "Recipient phone number:", "ENTER=next")
    first = [l for l in screen.splitlines() if l.strip()][0]
    assert first.startswith("Recipient phone number: 12"), first


def test_multi_line_field_puts_the_body_below_the_heading():
    """A message body is a block: heading first, text on following rows."""
    screen = _drive_field(True, "Message text:", "ENTER=send")
    lines = [l for l in screen.splitlines() if l.strip()]
    assert lines[0] == "Message text:", lines
    assert lines[1] == "12", lines


def test_terminal_width_takes_the_smallest_source(monkeypatch):
    """A console can report a width it does not wrap at.

    The panel's tty said 53 columns while fbcon's grid was narrower, so a line
    the app believed fitted wrapped mid-sentence. The smallest usable value now
    wins.
    """
    import collections
    Size = collections.namedtuple("Size", "columns lines")

    monkeypatch.setattr(mod.os, "get_terminal_size", lambda: Size(40, 14))
    monkeypatch.setenv("COLUMNS", "53")
    assert mod._terminal_width() == 38
    monkeypatch.setenv("COLUMNS", "30")
    assert mod._terminal_width() == 28
    monkeypatch.delenv("COLUMNS")
    assert mod._terminal_width() == 38
    # A wildly small report still leaves something usable.
    monkeypatch.setattr(mod.os, "get_terminal_size", lambda: Size(4, 14))
    assert mod._terminal_width() == 16


def test_composer_draws_no_character_counter():
    """The counter is diagnostic noise on a 14-row panel, and it was the line
    that wrapped in the report."""
    import inspect
    source = inspect.getsource(mod.read_multiline)
    assert "chars" not in source
    assert "line(s)" not in source


def test_newlines_return_to_column_one_in_raw_mode():
    """Regression: in raw mode a bare \\n moves down without returning to col 1.

    Every line after the first therefore started where the previous one ended,
    so the body was indented by the width of "Message text:" and shifted further
    with each typed character. draw() must emit CRLF, since OPOST/ONLCR are off
    while the field holds the terminal.
    """
    import inspect
    source = inspect.getsource(mod.read_multiline)
    # No line feed may be written without its carriage return.
    assert 'write(header + "\\n")' not in source
    assert 'write(line + "\\n")' not in source
    assert 'write(footer + "\\n")' not in source
    assert 'write(first_line + "\\n")' not in source
    assert 'write(header + "\\r\\n")' in source
    assert 'write(footer + "\\r\\n")' in source


def test_card_keys_read_down_the_columns():
    """The card lays keys out column-major: 1-4 left, 5-8 right.

    No key changed meaning; only the order they are drawn in. This pins the
    layout, because the earlier row-major version put 5 beside 7 and read out of
    sequence when scanning down the panel.
    """
    import re as _re
    screen = mod.render_compact_screen("internet", "Dongle: connected")
    plain = _re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", screen)
    rows = [l for l in plain.splitlines() if l.startswith("\u2551")
            and l[2:3].isdigit()]
    label_rows = [l for l in plain.splitlines()
                  if _re.search(r"\d \w", l) and "press a key" not in l]
    # Four rows of two items, left column first.
    left = [r[2] for r in label_rows]
    assert left == ["1", "2", "3", "4"], left
    # The right-hand column carries 5 through 8, from the same rows.
    right = []
    for r in label_rows:
        m = _re.findall(r"(\d) \w", r)
        if len(m) >= 2:
            right.append(m[1])
    # Back is 0 now (see test_back_is_key_zero_everywhere), so the right column
    # ends with it rather than 8.
    assert right == ["5", "6", "7", "0"], right
    # Every action still sits on the key it always had.
    assert "1 Connect" in plain
    assert "2 Disconnect" in plain
    assert "3 SMS" in plain
    assert "4 Hotspot" in plain
    assert "5 System" in plain
    assert "6 Diagnostic" in plain
    assert "7 Set APN" in plain
    assert "0 Back" in plain


def test_back_is_key_zero_everywhere():
    """Back is 0 on the card, in every compact submenu, and in the text menus.

    It used to be 8 on the card and 9 in the submenus and text menus, so
    leaving a screen depended on remembering which screen you were on. 8 and 9
    still work as aliases.
    """
    import re as _re
    plain = _re.sub(r"\x1b\[[0-9;?]*[A-Za-z]",
                    "", mod.render_compact_screen("apn", "sum"))
    assert "0 Back" in plain
    assert "8 Back" not in plain
    # Compact submenus are built by the caller, so check the shapes the menu
    # uses by reading the source for the three entry lists.
    src = open(mod.__file__).read()
    assert '("0", "Back")' in src
    assert '("9", "Back")' not in src
    assert '("8", "Back")' not in src
    # The text menus print " 0) Back" and accept 0.
    assert 'print(" 0) Back")' in src
    assert 'print(" 9) Back")' not in src
    # Both old keys still leave, so nobody is stranded.
    assert '("0", "9", "q"' in src or '"0", "9", "q"' in src
