# -*- coding: utf-8 -*-
"""纯逻辑单元测试（不启动 GUI / 托盘 / 热键钩子）。

用法: venv\\Scripts\\python.exe tests\\test_units.py
"""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hotkey_probe import parse_hotkey  # noqa: E402
import pytray  # noqa: E402
from pytray import _parse_color  # noqa: E402


class TestParseColor(unittest.TestCase):
    def test_hex6(self):
        self.assertEqual(_parse_color("#1E78D7"), "#1e78d7")
        self.assertEqual(_parse_color("1E78D7"), "#1e78d7")
        self.assertEqual(_parse_color("#abcdef"), "#abcdef")

    def test_hex3_expands(self):
        self.assertEqual(_parse_color("#1e7"), "#11ee77")
        self.assertEqual(_parse_color("abc"), "#aabbcc")

    def test_rgb_triplet(self):
        self.assertEqual(_parse_color("30,120,215"), "#1e78d7")
        self.assertEqual(_parse_color("0, 0, 0"), "#000000")
        self.assertEqual(_parse_color("255,255,255"), "#ffffff")

    def test_invalid(self):
        self.assertIsNone(_parse_color(""))
        self.assertIsNone(_parse_color("#"))
        self.assertIsNone(_parse_color("#12"))
        self.assertIsNone(_parse_color("#12345"))
        self.assertIsNone(_parse_color("#12345g"))
        self.assertIsNone(_parse_color("30,120"))
        self.assertIsNone(_parse_color("30,120,215,1"))
        self.assertIsNone(_parse_color("-1,0,0"))
        self.assertIsNone(_parse_color("256,0,0"))
        self.assertIsNone(_parse_color("a,b,c"))
        self.assertIsNone(_parse_color("rgb(1,2,3)"))


class TestParseHotkey(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(parse_hotkey("alt+shift+f9"), (0x1 | 0x4, 0x70 + 8))
        self.assertEqual(parse_hotkey("ctrl+alt+t"), (0x2 | 0x1, ord("T")))
        self.assertEqual(parse_hotkey("ctrl+alt+down"), (0x2 | 0x1, 0x28))

    def test_modifier_aliases(self):
        self.assertEqual(parse_hotkey("control+alt+x")[0], 0x2 | 0x1)
        self.assertEqual(parse_hotkey("win+shift+a")[0], 0x8 | 0x4)

    def test_spaced_keys_match_legacy_names(self):
        for old, key in (("pgup", "page up"), ("pgdn", "page down"),
                         ("capslock", "caps lock"), ("scrolllock", "scroll lock"),
                         ("numlock", "num lock"), ("printscreen", "print screen")):
            with self.subTest(key=key):
                self.assertEqual(parse_hotkey("ctrl+" + old), parse_hotkey("ctrl+" + key))

    def test_malformed_and_non_vk_characters(self):
        for key in ("ctrl++a", "ctrl+a+", "+ctrl+a", "ctrl+\xdf", "ctrl+\u4e2d", "ctrl+\u212a"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                parse_hotkey(key)

    def test_requires_modifier(self):
        with self.assertRaises(ValueError):
            parse_hotkey("f9")
        with self.assertRaises(ValueError):
            parse_hotkey("ctrl")

    def test_unknown_key(self):
        with self.assertRaises(ValueError):
            parse_hotkey("ctrl+alt+notakey")
        with self.assertRaises(ValueError):
            parse_hotkey("ctrl+shift+ctrl")  # 主键不能是修饰键


class TestCapture(unittest.TestCase):
    def setUp(self):
        self.keys = Mock()
        self.probe = Mock(return_value=(False, "busy"))
        state = patch.multiple(
            pytray, create=True, keyboard=self.keys, probe_hotkey=self.probe,
            current_hotkey="alt+shift+f9", hotkey_handler=None,
            capture_btn=Mock(), _set_hint=Mock(), _render_hotkey=Mock(),
            _save_config=Mock(), _ui=lambda fn: fn(),
        )
        state.start()
        self.addCleanup(state.stop)

    def test_quit_releases_binding_and_restores_only_hidden_windows(self):
        pytray.hotkey_handler = old = object()
        icons = [Mock(), Mock(), Mock()]
        windows = dict(enumerate(icons, start=1))
        api = Mock()
        api.IsWindow.side_effect = lambda hwnd: hwnd != 3
        api.IsWindowVisible.side_effect = lambda hwnd: hwnd == 2
        tray = Mock()
        with patch.multiple(pytray, _window_icons=windows, user32=api, app_icon=tray), \
                patch.object(pytray, "os") as fake_os:
            pytray.quit_app()
            fake_os._exit.assert_called_once_with(0)
        self.assertEqual(windows, {})
        for icon in icons:
            icon.stop.assert_called_once_with()
        tray.stop.assert_called_once_with()
        api.SetForegroundWindow.assert_called_once_with(1)
        self.keys.remove_hotkey.assert_called_once_with(old)
        self.assertIsNone(pytray.hotkey_handler)

    def test_startup_alias_and_bind_failure(self):
        self.probe.return_value = (True, "")
        self.keys.add_hotkey.side_effect = ValueError("unknown key")
        root = Mock()
        with patch.multiple(pytray, create=True, _build_gui=Mock(), _build_tray=Mock(),
                            _load_config=lambda: {"hotkey": "Super + PgDn"},
                            _acquire_single_instance=lambda: True, root=root, user32=Mock(),
                            lang="zh", _SELF_HWND=0, _TEST_HWND=0), \
                patch.object(sys, "argv", ["pytray"]), patch.object(pytray, "threading"), \
                patch.dict(os.environ, {"PYTRAY_TEST_HWND": ""}), patch("builtins.print"):
            pytray.user32.GetAncestor.return_value = 1
            pytray.main()
        self.probe.assert_called_once_with(0x8, 0x22)
        self.keys.add_hotkey.assert_called_once_with("win+page down", pytray.minimize_foreground)
        self.assertIsNone(pytray.hotkey_handler)
        pytray._save_config.assert_not_called()
        root.mainloop.assert_called_once_with()

    def test_record_page_down(self):
        self.probe.return_value = (True, "")
        with patch.multiple(pytray, app_icon=None, _refresh_windows_list=Mock()):
            pytray._capture_done("left ctrl+page down")
        self.keys.add_hotkey.assert_called_once_with("ctrl+page down", pytray.minimize_foreground)
        self.assertEqual(pytray.current_hotkey, "ctrl+page down")
        pytray._save_config.assert_called_once_with()

    def test_binding_failure_rechecks_old_combo(self):
        self.probe.return_value = (True, "")
        old = object()
        self.keys.add_hotkey.side_effect = [ValueError("unknown key"), old]
        pytray._capture_done("ctrl+t")
        self.assertIs(pytray.hotkey_handler, old)
        self.assertEqual(pytray.current_hotkey, "alt+shift+f9")
        self.keys.add_hotkey.assert_called_with("alt+shift+f9", pytray.minimize_foreground)
        pytray._save_config.assert_not_called()
        self.assertEqual(pytray._set_hint.call_args.kwargs["color"], pytray.DANGER)

    def test_failed_restore_keeps_recording_available(self):
        self.probe.return_value = (True, "")
        self.keys.add_hotkey.side_effect = OSError("unavailable")
        pytray._capture_done("esc")
        self.assertIsNone(pytray.hotkey_handler)
        self.assertEqual(pytray.capture_btn.configure.call_args.kwargs["state"], "normal")
        self.assertEqual(pytray._set_hint.call_args.kwargs["color"], pytray.DANGER)
        pytray._save_config.assert_not_called()

    def test_occupied_old_combo_stays_disabled(self):
        for combo in ("esc", "alt+shift+f9", "f9", "ctrl+alt+t"):
            with self.subTest(combo=combo):
                pytray._capture_done(combo)
                self.keys.add_hotkey.assert_not_called()
                self.assertIsNone(pytray.hotkey_handler)
                pytray._save_config.assert_not_called()

    def test_recheck_after_capture_conflict(self):
        self.probe.side_effect = [(False, "busy"), (True, "")]
        pytray._capture_done("ctrl+alt+t")
        self.keys.add_hotkey.assert_called_once_with("alt+shift+f9", pytray.minimize_foreground)
        pytray._save_config.assert_not_called()

    def test_stash_failure_recovers_button_and_binding(self):
        pytray.hotkey_handler = old = object()
        self.probe.return_value = (True, "")
        self.keys.stash_state.side_effect = OSError("unavailable")
        pytray._capture_worker()
        self.keys.remove_hotkey.assert_called_once_with(old)
        self.keys.read_hotkey.assert_not_called()
        self.keys.add_hotkey.assert_called_once_with("alt+shift+f9", pytray.minimize_foreground)
        self.assertEqual(pytray.capture_btn.configure.call_args.kwargs["state"], "normal")
        pytray._unregister_hotkey()
        pytray._unregister_hotkey()
        self.assertEqual(self.keys.remove_hotkey.call_count, 2)
        self.keys.remove_hotkey.assert_called_with(self.keys.add_hotkey.return_value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
