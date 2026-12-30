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
import exit_request  # noqa: E402
import pytray  # noqa: E402
from pytray import _parse_color  # noqa: E402


def window_api(*visible):
    """Simulate visibility changes, including ShowWindow returning zero on show."""
    shown = set(visible)
    api = Mock()
    api.IsWindow.return_value = True
    api.IsWindowVisible.side_effect = shown.__contains__

    def show(hwnd, command):
        previous = hwnd in shown
        if command == pytray.SW_HIDE:
            shown.discard(hwnd)
        elif command == pytray.SW_SHOW:
            shown.add(hwnd)
        return previous

    api.ShowWindow.side_effect = show
    return api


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
        api = window_api(2)
        api.IsWindow.side_effect = lambda hwnd: hwnd != 3
        tray = Mock()
        with patch.multiple(pytray, _window_icons=windows, user32=api, app_icon=tray, _quitting=False), \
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

    def test_tray_startup_failure_does_not_enable_hiding(self):
        self.probe.return_value = (True, "")
        with patch.multiple(pytray, create=True, _build_gui=Mock(), root=Mock(),
                            _build_tray=Mock(side_effect=OSError("tray unavailable")),
                            _load_config=lambda: {}, _acquire_single_instance=lambda: True,
                            user32=Mock(), lang="zh", _SELF_HWND=0, _TEST_HWND=0), \
                patch.object(sys, "argv", ["pytray"]), patch.object(pytray, "threading"), \
                patch.dict(os.environ, {"PYTRAY_TEST_HWND": ""}):
            pytray.user32.GetAncestor.return_value = 1
            with self.assertRaises(OSError):
                pytray.main()
        self.keys.add_hotkey.assert_not_called()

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


class TestWindowFilter(unittest.TestCase):
    def setUp(self):
        state = patch.multiple(pytray, _rows={
            1: (Mock(), "Weekly Report", "周报"), 2: (Mock(), "Weekly plan", "Straße"),
        }, capture_btn=Mock(), find_var=Mock(), badge_lbl=Mock(), search_help=Mock(),
            clear_btn=Mock(), empty_label=Mock(), create=True)
        state.start()
        self.addCleanup(state.stop)
        pytray.capture_btn.cget.return_value = "normal"

    def test_search_title_alias_and_unicode(self):
        self.assertEqual(pytray._matches("  WEEKLY "), [1, 2])
        self.assertEqual(pytray._matches("周报"), [1])
        self.assertEqual(pytray._matches("strasse"), [2])
        self.assertEqual(pytray._matches(""), [1, 2])

    def test_counts_and_empty_state(self):
        pytray.find_var.get.return_value = "missing"
        pytray._filter_rows("name", "", "write")
        pytray.badge_lbl.configure.assert_called_with(text="0 / 2")
        pytray.empty_label.pack.assert_called_once()
        pytray.find_var.get.return_value = ""
        pytray._filter_rows()
        pytray.badge_lbl.configure.assert_called_with(text="2")
        pytray.clear_btn.configure.assert_called_with(state="disabled")

    @patch.object(pytray, "restore_window")
    def test_restore_only_for_single_explicit_match_outside_capture(self, restore):
        for query in (" ", "weekly", "missing"):
            pytray.find_var.get.return_value = query
            pytray._restore_match(None)
        pytray.find_var.get.return_value = "report"
        pytray.capture_btn.cget.return_value = "disabled"
        pytray._restore_match(None)
        restore.assert_not_called()
        pytray.capture_btn.cget.return_value = "normal"
        pytray._restore_match(None)
        restore.assert_called_once_with(1)
        pytray.find_var.set.assert_called_once_with("")

    def test_stale_action_does_not_touch_window(self):
        with patch.multiple(pytray, user32=Mock(), _window_icons={}), patch.object(pytray.threading, "Thread") as thread:
            pytray.restore_window(42)
            pytray.close_hidden_window(42)
            thread.assert_not_called()
            self.assertEqual(pytray.user32.mock_calls, [])

    def test_close_checks_identity_after_dispatch(self):
        with patch.multiple(pytray, user32=Mock(), _window_icons={42: Mock()}), patch.object(pytray.threading, "Thread") as thread:
            pytray.close_hidden_window(42)
            pytray._window_icons[42] = Mock()
            thread.call_args.kwargs["target"]()
            pytray.user32.PostMessageW.assert_not_called()

    def test_title_fit_has_logarithmic_measurements(self):
        font = Mock()
        font.measure.side_effect = len
        self.assertEqual(pytray._ellipsize("a" * 500, font, 15), "a" * 14 + "…")
        self.assertLessEqual(font.measure.call_count, 11)
        self.assertEqual(pytray._ellipsize("abc", font, 3), "abc")


ORIGINAL_NAME = exit_request._name


class TestWindowRecovery(unittest.TestCase):
    def setUp(self):
        self.api = window_api()
        self.icons = {1: Mock(), 2: Mock()}
        self.first = self.icons[1]
        self.second = self.icons[2]
        state = patch.multiple(pytray, create=True, user32=self.api, root=Mock(),
                               _window_icons=self.icons, _hiding=set(), _quitting=False,
                               _restoring=set(), pystray=Mock(), _window_icon_image=Mock(),
                               _exit_handle=42, _ui_queue=pytray.queue.Queue(),
                               _refresh_windows_list=Mock(), _set_hint=Mock(),
                               app_icon=Mock(), _unregister_hotkey=Mock(), os=Mock())
        state.start()
        self.addCleanup(state.stop)

    def test_missing_test_window_never_falls_back_to_foreground(self):
        self.api.IsWindow.return_value = False
        self.api.GetForegroundWindow.return_value = 0
        with patch.object(pytray, "_TEST_HWND", 17):
            pytray.minimize_foreground()
        self.api.GetForegroundWindow.assert_not_called()

    def test_invalid_test_target_stops_before_startup(self):
        for target in ("0", "-1", "invalid"):
            with self.subTest(target=target), patch.multiple(
                    pytray, _load_config=lambda: {},
                    _acquire_single_instance=Mock(side_effect=AssertionError("unexpected startup")),
                    _TEST_HWND=0, lang="zh", os=os), \
                    patch.dict(os.environ, {"PYTRAY_TEST_HWND": target}):
                with self.assertRaises(SystemExit) as result:
                    pytray.main()
                self.assertEqual(result.exception.code, 2)
                pytray._acquire_single_instance.assert_not_called()

    def test_denied_hide_does_not_create_a_phantom_entry(self):
        self.api.IsWindowVisible.side_effect = None
        self.api.IsWindowVisible.return_value = True
        pytray._tray_window(3)
        pytray.pystray.Icon.return_value.run_detached.assert_not_called()
        self.assertNotIn(3, self.icons)
        self.api.ShowWindow.assert_called_with(3, pytray.SW_RESTORE)

    def test_successful_hide_registers_one_icon_and_restore_removes_it(self):
        self.api.ShowWindow(3, pytray.SW_SHOW)
        pytray._tray_window(3)
        pytray._tray_window(3)
        self.assertFalse(self.api.IsWindowVisible(3))
        icon = pytray.pystray.Icon.return_value
        icon.run_detached.assert_called_once_with()
        self.assertIs(self.icons[3], icon)
        pytray.restore_window(3)
        self.assertTrue(self.api.IsWindowVisible(3))
        self.assertNotIn(3, self.icons)
        icon.stop.assert_called_once_with()

    def test_failed_icon_start_and_rollback_leave_a_retry_in_the_list(self):
        self.api.ShowWindow(3, pytray.SW_SHOW)
        icon = pytray.pystray.Icon.return_value
        icon.run_detached.side_effect = OSError("tray unavailable")
        show = self.api.ShowWindow.side_effect

        def refuse_show(hwnd, command):
            if command in (pytray.SW_SHOW, pytray.SW_RESTORE):
                return False
            return show(hwnd, command)

        with patch.object(self.api, "ShowWindow", side_effect=refuse_show):
            with self.assertRaises(OSError):
                pytray._tray_window(3)
        self.assertFalse(self.api.IsWindowVisible(3))
        self.assertIn(3, self.icons)
        self.assertFalse(pytray._hiding)
        pytray.restore_window(3)
        self.assertTrue(self.api.IsWindowVisible(3))
        self.assertNotIn(3, self.icons)

    def test_failed_icon_start_rolls_back_visibility(self):
        self.api.ShowWindow(3, pytray.SW_SHOW)
        icon = pytray.pystray.Icon.return_value
        icon.run_detached.side_effect = OSError("tray unavailable")
        with self.assertRaises(OSError):
            pytray._tray_window(3)
        self.assertTrue(self.api.IsWindowVisible(3))
        self.assertNotIn(3, self.icons)
        self.assertFalse(pytray._hiding)
        icon.stop.assert_called_once_with()

    def test_pending_close_does_not_interrupt_restore(self):
        with patch.object(pytray.threading, "Thread") as thread:
            pytray.close_hidden_window(1)
            worker = thread.call_args.kwargs["target"]
        show = self.api.ShowWindow.side_effect

        def run_pending_close(hwnd, command):
            if command == pytray.SW_RESTORE:
                worker()
            return show(hwnd, command)

        with patch.object(self.api, "ShowWindow", side_effect=run_pending_close), \
                patch.object(pytray, "_sleep"):
            pytray.restore_window(1)
        self.api.PostMessageW.assert_not_called()
        self.assertFalse(pytray._restoring)

    def test_failed_restore_keeps_icon_until_retry(self):
        with patch.object(self.api, "ShowWindow", return_value=False):
            pytray.restore_window(1)
        self.assertIs(self.icons.get(1), self.first)
        self.first.stop.assert_not_called()
        self.api.SetForegroundWindow.assert_not_called()
        pytray.restore_window(1)
        self.assertNotIn(1, self.icons)
        self.first.stop.assert_called_once_with()
        self.api.SetForegroundWindow.assert_called_once_with(1)

    def test_failed_exit_restores_others_and_polls_for_retry(self):
        show = self.api.ShowWindow.side_effect

        def fail_first(hwnd, command):
            if hwnd == 1:
                raise OSError("cannot restore")
            return show(hwnd, command)

        with patch.object(exit_request, "requested", return_value=True):
            with patch.object(self.api, "ShowWindow", side_effect=fail_first):
                pytray._poll_ui()
            self.assertEqual(self.icons, {1: self.first})
            self.first.stop.assert_not_called()
            self.second.stop.assert_called_once_with()
            self.assertTrue(self.api.IsWindowVisible(2))
            self.assertFalse(pytray._quitting)
            pytray._unregister_hotkey.assert_not_called()
            pytray.app_icon.stop.assert_not_called()
            pytray.os._exit.assert_not_called()
            pytray.root.after.assert_called_once_with(50, pytray._poll_ui)
            pytray.root.after.call_args.args[1]()
        self.assertEqual(self.icons, {})
        self.first.stop.assert_called_once_with()
        self.second.stop.assert_called_once_with()
        pytray.os._exit.assert_called_once_with(0)

    def test_deferred_exit_failure_resumes_pending_callbacks(self):
        pytray._hiding.add(1)
        callback = Mock()
        pytray._ui(callback)
        pytray.quit_app()
        finish = pytray.root.after.call_args.args[1]
        with patch.object(exit_request, "requested", return_value=False):
            pytray._poll_ui()
            callback.assert_not_called()
            poll = pytray.root.after.call_args.args[1]
            pytray._hiding.clear()
            with patch.object(self.api, "ShowWindow", return_value=False):
                finish()
            self.assertFalse(pytray._quitting)
            pytray.os._exit.assert_not_called()
            poll()
        callback.assert_called_once_with()
        pytray._refresh_windows_list.assert_called_once_with()


class TestExitRequest(unittest.TestCase):
    def setUp(self):
        # Exercise real kernel events exclusively under a throwaway name.
        import uuid
        self.name = "Local\\PyTray.Test." + uuid.uuid4().hex
        state = patch.object(exit_request, "_name", lambda sid: self.name)
        state.start()
        self.addCleanup(state.stop)

    def test_isolated_client_process(self):
        import subprocess
        # -S makes a GUI or keyboard dependency in the client fail the test.
        script = ("import sys, runpy, exit_request; "
                  "name = sys.argv.pop(1); exit_request._name = lambda sid: name; "
                  "runpy.run_path('pytray.py', run_name='__main__')")

        def invoke(*args):
            return subprocess.run([sys.executable, "-BS", "-c", script, self.name, *args],
                                  cwd=pytray.APP_DIR, check=False, timeout=15).returncode

        self.assertEqual(invoke("--exit"), 1)
        handle = exit_request.listen()
        try:
            self.assertEqual(invoke("--exit", "ctrl+t"), 2)
            self.assertEqual(invoke("ctrl+t", "--exit"), 2)
            self.assertFalse(exit_request.requested(handle))
            self.assertEqual(invoke("--exit"), 0)
            self.assertTrue(exit_request.requested(handle))
            self.assertFalse(exit_request.requested(handle))
        finally:
            exit_request._close(handle)
        self.assertEqual(invoke("--exit"), 1)

    def test_duplicate_event_fails_closed_and_releases_handle(self):
        handle = exit_request.listen()
        try:
            with self.assertRaises(OSError):
                exit_request.listen()
            self.assertFalse(exit_request.requested(handle))
        finally:
            exit_request._close(handle)
        self.assertEqual(exit_request.request_exit(), 1)

    def test_session_local_name_separates_users(self):
        with patch.object(exit_request, "_name", ORIGINAL_NAME):
            name = exit_request._name("S-1-5-21-1")
            self.assertTrue(name.startswith("Local\\"))
            self.assertNotEqual(name, exit_request._name("S-1-5-21-2"))

    def test_open_denied_does_not_signal_or_start(self):
        def denied(*args):
            pytray.ctypes.set_last_error(5)
            return None
        with patch.multiple(exit_request, _open=denied, _signal=Mock(), _create=Mock()):
            self.assertEqual(exit_request.request_exit(), 3)
            exit_request._signal.assert_not_called()
            exit_request._create.assert_not_called()

    def test_signal_error_closes_client_handle(self):
        with patch.multiple(exit_request, _user_sid=lambda: "synthetic", _open=Mock(return_value=42),
                            _signal=Mock(return_value=False), _close=Mock()):
            self.assertEqual(exit_request.request_exit(), 3)
            exit_request._close.assert_called_once_with(42)

    def test_dispatch_before_pending_callbacks(self):
        handle = exit_request.listen()
        try:
            with patch.multiple(pytray, create=True, root=Mock(), _exit_handle=handle,
                                quit_app=Mock(), _ui_queue=Mock()):
                self.assertEqual(exit_request.request_exit(), 0)
                pytray._poll_ui()
                pytray.quit_app.assert_called_once_with()
                pytray._ui_queue.get_nowait.assert_not_called()
        finally:
            exit_request._close(handle)

    def test_second_launcher_or_failed_mutex_never_creates_listener(self):
        with patch.multiple(pytray, kernel32=Mock()), patch.object(exit_request, "listen") as listen:
            pytray.kernel32.CreateMutexW.return_value = None
            with self.assertRaises(OSError):
                pytray._acquire_single_instance()
            def duplicate(*args):
                pytray.ctypes.set_last_error(183)
                return 1
            pytray.kernel32.CreateMutexW.side_effect = duplicate
            self.assertFalse(pytray._acquire_single_instance())
            listen.assert_not_called()
            pytray.kernel32.CloseHandle.assert_called_once_with(1)

    def test_listener_failure_releases_singleton_before_prompt(self):
        with patch.multiple(pytray, kernel32=Mock(), _exit_handle=None), \
                patch.object(exit_request, "listen", side_effect=OSError("unavailable")):
            pytray.kernel32.CreateMutexW.return_value = 42
            with self.assertRaises(OSError):
                pytray._acquire_single_instance()
            pytray.kernel32.CloseHandle.assert_called_once_with(42)
            self.assertIsNone(pytray._exit_handle)

    def test_callback_error_does_not_disable_exit_polling(self):
        tasks = pytray.queue.Queue()
        tasks.put(Mock(side_effect=RuntimeError("callback failed")))
        with patch.multiple(pytray, root=Mock(), _exit_handle=None, _ui_queue=tasks, create=True):
            with self.assertRaises(RuntimeError):
                pytray._poll_ui()
            pytray.root.after.assert_called_once_with(50, pytray._poll_ui)

    def test_simultaneous_hide_and_quit(self):
        import threading
        ready = threading.Event()
        resume = threading.Event()
        def fake_hide(hwnd):
            ready.set()
            resume.wait(5)
            with pytray._lock:
                pytray._window_icons[hwnd] = Mock()
        with patch.multiple(pytray, create=True, root=Mock(), user32=window_api(), _window_icons={},
                            _quitting=False, _hiding=set(), app_icon=None, hotkey_handler=None,
                            _hide_and_register=fake_hide), patch.object(pytray, "os") as fake_os:
            worker = threading.Thread(target=pytray._tray_window, args=(17,))
            worker.start()
            try:
                self.assertTrue(ready.wait(5))
                pytray.quit_app()
                fake_os._exit.assert_not_called()
            finally:
                resume.set()
                worker.join(5)
            self.assertFalse(worker.is_alive())
            pytray.root.after.call_args.args[1]()
            pytray.user32.SetForegroundWindow.assert_called_once_with(17)
            fake_os._exit.assert_called_once_with(0)

    def test_quit_waits_for_inflight_hide_and_restores_once(self):
        api = window_api()
        icon = Mock()
        icon.stop.side_effect = OSError("tray unavailable")
        with patch.multiple(pytray, create=True, root=Mock(), user32=api, _window_icons={},
                            _quitting=False, _hiding={42}, app_icon=None, hotkey_handler=None,
                            _hide_and_register=Mock()), patch.object(pytray, "os") as fake_os:
            pytray.quit_app()
            pytray.quit_app()
            pytray.root.after.assert_called_once_with(50, pytray._finish_quit)
            fake_os._exit.assert_not_called()
            pytray._tray_window(45)
            pytray._hide_and_register.assert_not_called()
            pytray._window_icons[42] = icon
            pytray._hiding.clear()
            pytray._finish_quit()
            api.SetForegroundWindow.assert_called_once_with(42)
            fake_os._exit.assert_called_once_with(0)

    def test_icon_preparation_failure_never_hides_window(self):
        with patch.multiple(pytray, _window_icons={}, _hiding=set(), user32=Mock(),
                            _window_icon_image=Mock(side_effect=OSError("icon failed"))):
            with self.assertRaises(OSError):
                pytray._tray_window(42)
            pytray.user32.ShowWindow.assert_not_called()
            self.assertFalse(pytray._hiding)
            self.assertFalse(pytray._window_icons)


if __name__ == "__main__":
    unittest.main(verbosity=2)
