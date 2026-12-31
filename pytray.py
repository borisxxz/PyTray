# -*- coding: utf-8 -*-
"""
PyTray — RBTray 的 Python 精简版（带设置界面）
==============================================
热键把当前前台窗口收进系统托盘（右下角），点托盘图标恢复。
Inspired by RBTray (https://github.com/benbuck/rbtray).

- 打开即有设置界面，可随时改热键（自动保存到 pytray.json）
- 界面支持中文 / English 切换
- 界面里可查看已收进托盘的窗口，一键恢复或关闭
- 本程序窗口最小化 / 点关闭 → 收进托盘，托盘图标常驻
- 退出时自动恢复所有被收起的窗口

用法:
    双击 PyTray.exe（打包版）或 PyTray.lnk（源码运行）
    python    pytray.py --exit       # 请求同一用户、同一会话的实例恢复窗口并退出
    pythonw.exe pytray.py [热键]     # 无控制台窗口运行
    python    pytray.py [热键]       # 带控制台运行(便于看报错)

    热键参数可选，一次性覆盖保存的设置(不写入配置)；优先级:
    命令行参数 > pytray.json > 默认 alt+shift+f9

依赖: pip install pystray pillow keyboard customtkinter (setup.bat 已封装)
"""
import json
import os
import sys
import queue
import threading
import time
import ctypes
from ctypes import wintypes
from dataclasses import dataclass

import exit_request


def _handle_exit(args: list[str]) -> None:
    if "--exit" in args:
        raise SystemExit(exit_request.request_exit() if args == ["--exit"] else 2)


# Avoid loading the GUI, keyboard hook libraries or settings in a command client.
if __name__ == "__main__":
    _handle_exit(sys.argv[1:])

import customtkinter as ctk
from tkinter import Frame, Misc, font as tkfont

import keyboard
import pystray
from PIL import Image, ImageDraw

from hotkey_probe import normalize_hotkey, parse_hotkey, probe_hotkey

# PyInstaller onefile 下 __file__ 指向临时解包目录，须换 exe 所在目录
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(APP_DIR, "PyTray.ico")
CONFIG_PATH = os.path.join(APP_DIR, "pytray.json")
DEFAULT_HOTKEY = "alt+shift+f9"
ERROR_ALREADY_EXISTS = 183
_ICON_TIMEOUT = 3.0
_QUIT_TIMEOUT = 3.0

# ---- 设计令牌（深色 / Win11 风格；蓝灰底与青绿色操作区）
BG          = "#101920"  # 窗口背景
CARD        = "#1B2932"  # 卡片
ROW_HOVER   = "#243B47"  # 列表行悬停
CTRL_BG     = "#334B57"  # 次按钮填充
CTRL_HOVER  = "#42616E"
KEYCAP      = "#293F4D"  # 键帽底
ACCENT      = "#126D66"  # 品牌填充(按钮用，不做文字色)
ACCENT_H    = "#107970"
ACCENT_TXT  = "#72E8D4"  # 品牌文字色(对比度达标)
DANGER      = "#FF9E98"
DANGER_H    = "#3D2426"
DANGER_EDGE = "#5C3234"
GHOST_EDGE  = "#73909E"
GHOST_HOVER = "#293F4D"
TEXT_1      = "#FFFFFF"
TEXT_2      = "#D1E3EB"
TEXT_3      = "#ACBFCA"

ctk.set_appearance_mode("dark")

# 字体在 root 创建后于 _init_fonts() 初始化
FONT_H1 = FONT_CARD = FONT_BODY = FONT_CAP = FONT_NUM = FONT_FOOT = None

# ---- 双语文案
_LANGS = {
    "zh": {
        "subtitle": "把窗口收进系统托盘的小工具",
        "hotkey": "收窗口热键",
        "change": "修改热键",
        "recording": "录制中…",
        "press_combo": "请按下组合键…",
        "hint_press": "直接按下新组合键，单独按 Esc 取消",
        "canceled": "已取消，保持原热键",
        "unchanged": "组合未变化",
        "switched": "热键已切换为 {}",
        "invalid": "该组合不适用：{}",
        "conflict": "“{}” {}，请换一个组合",
        "bind_error": "无法启用热键 {}，请尝试其他组合",
        "occupied": "热键 {} {}，未生效——请点\"修改热键\"换一个",
        "list_title": "托盘窗口",
        "filter": "查找  Ctrl+F",
        "reset": "清空",
        "edit": "标记",
        "no_match": "没有匹配的窗口",
        "search_help": "按标题或临时名称查找，Esc 清空",
        "single": "按 Enter 恢复此窗口",
        "empty_1": "暂无收起的窗口",
        "empty_2": "在前台窗口按 {} 即可收进托盘",
        "restore": "恢复",
        "restore_failed": "仍有窗口隐藏，请在列表中重试恢复或再次退出。",
        "tray_failed": "无法启动托盘图标，未启用隐藏窗口热键。请稍后重试。",
        "close": "关闭",
        "footer": "最小化或点 × 收进托盘 · 退出时恢复全部窗口",
        "quit": "退出",
        "no_title": "(无标题窗口)",
        "tray_open": "打开主界面",
        "tray_quit": "退出 PyTray",
        "tray_title": "PyTray — {} 收起当前窗口",
        "already_running": "PyTray 已在运行（单击右下角托盘图标可打开主界面）。\n本次启动将退出。",
        "instance_error": "无法创建本会话的 PyTray 控制通道。请检查权限，或稍后重试。",
        "bad_hotkey": "热键写法不合法:\n{}\n\n{}",
        "mark": "重命名 / 标记",
        "mark_title": "标记窗口",
        "mark_name": "临时名称",
        "mark_color": "色标",
        "mark_custom_label": "自定义颜色",
        "mark_custom": "例如：#1E78D7 或 30,120,215",
        "mark_invalid": "颜色写法不合法",
        "mark_save": "保存",
        "mark_clear": "清除标记",
        "mark_cancel": "取消",
        "mark_saved": "标记已保存",
        "mark_cleared": "标记已清除",
        "mark_not_in_tray": "窗口已不在托盘，标记未保存",
    },
    "en": {
        "subtitle": "Window manager",
        "hotkey": "TRAY HOTKEY",
        "change": "Change Hotkey",
        "recording": "Recording…",
        "press_combo": "Press a combo…",
        "hint_press": "Press the new combo directly; Esc alone cancels",
        "canceled": "Canceled, hotkey unchanged",
        "unchanged": "Combo unchanged",
        "switched": "Hotkey set to {}",
        "invalid": "Not a valid combo: {}",
        "conflict": "\"{}\" {} — try another combo",
        "bind_error": "Could not activate {}. Try another combination.",
        "occupied": "Hotkey {} {} is not active — click \"Change Hotkey\"",
        "list_title": "Windows in tray",
        "filter": "Find  Ctrl+F",
        "reset": "Clear",
        "edit": "Mark",
        "no_match": "No matching windows",
        "search_help": "Find by title or alias. Esc clears the search.",
        "single": "Press Enter to restore this window",
        "empty_1": "No windows in tray",
        "empty_2": "Press {} on any window to minimize it to the tray",
        "restore": "Restore",
        "restore_failed": "Some windows are still hidden. Retry Restore or Quit.",
        "tray_failed": "Tray startup failed. The hide hotkey is disabled. Please try again later.",
        "close": "Close",
        "footer": "Minimize / × hides to tray · Quit restores all windows",
        "quit": "Quit",
        "no_title": "(Untitled)",
        "tray_open": "Open Main Window",
        "tray_quit": "Quit PyTray",
        "tray_title": "PyTray — {} to tray",
        "already_running": "PyTray is already running (click the tray icon).\nThis instance will exit.",
        "instance_error": "Cannot create the PyTray control channel for this session. Check permissions or try again.",
        "bad_hotkey": "Invalid hotkey:\n{}\n\n{}",
        "mark": "Rename / Mark",
        "mark_title": "Mark Window",
        "mark_name": "Temporary name",
        "mark_color": "Color tag",
        "mark_custom_label": "Custom color",
        "mark_custom": "e.g. #1E78D7 or 30,120,215",
        "mark_invalid": "Invalid color format",
        "mark_save": "Save",
        "mark_clear": "Clear Mark",
        "mark_cancel": "Cancel",
        "mark_saved": "Mark saved",
        "mark_cleared": "Mark cleared",
        "mark_not_in_tray": "Window is no longer in tray; mark not saved",
    },
}
lang = "zh"


def _(key: str, *args) -> str:
    return _LANGS[lang][key].format(*args)

# ---------------------------------------------------------------- Win32 声明
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CHILD = 0x40000000
WS_MINIMIZEBOX = 0x00020000
WS_EX_MDICHILD = 0x00000040
GA_ROOT = 2
SW_HIDE, SW_SHOW, SW_MINIMIZE, SW_RESTORE = 0, 5, 6, 9
WM_CLOSE = 0x0010
WM_GETICON = 0x007F
ICON_SMALL, ICON_BIG = 0, 1
GCLP_HICON, GCLP_HICONSM = -14, -34
SMTO_ABORTIFHUNG = 0x0002
DIB_RGB_COLORS = 0


class _ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class _BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG),
        ("bmHeight", wintypes.LONG), ("bmWidthBytes", wintypes.LONG),
        ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
        ("bmBits", wintypes.LPVOID),
    ]


class _BMIH(ctypes.Structure):  # BITMAPINFOHEADER，biHeight 取负 = 自上而下
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]

    def __init__(self, width: int, height: int):
        super().__init__(40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)


user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindowAsync.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(_ICONINFO)]
user32.GetIconInfo.restype = wintypes.BOOL
user32.GetClassLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetClassLongPtrW.restype = ctypes.c_void_p
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_size_t
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID]
gdi32.GetObjectW.restype = ctypes.c_int
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.LPVOID, wintypes.UINT]
gdi32.GetDIBits.restype = ctypes.c_int
gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
gdi32.DeleteObject.restype = wintypes.BOOL
kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def _alert(msg: str) -> None:
    """pythonw 下看不见 print，错误一律用弹窗。"""
    user32.MessageBoxW(None, msg, "PyTray", 0x30)  # MB_ICONWARNING


# ---------------------------------------------------------------- 全局状态
# hwnd(int) -> pystray.Icon，记录当前藏在托盘里的窗口
_window_icons: dict[int, "pystray.Icon"] = {}
# hwnd -> {"name": 临时名称|None, "color": 色标|None}。粘性：恢复后再收起仍保留，
# 窗口销毁或手动清除才消失；仅会话内有效（进程退出即失效）。
_window_marks: dict[int, dict] = {}
_dot_imgs: dict = {}           # 色点 CTkImage 缓存（按颜色）
_mark_dlg = None               # 当前打开的标记对话框（同时只开一个）
_TEST_HWND = 0                 # 测试旁路目标窗口，0 = 正常走前台窗口
_lock = threading.Lock()
_exit_handle = None
_quitting = False
_quit_deadline = 0.0
_quit_attempted: set[int] = set()
_hiding: set[int] = set()  # Workers between starting a hide and registering its icon.
_restoring: set[int] = set()  # A pending close must not interrupt restoration.
_ui_queue: queue.Queue = queue.Queue()

current_hotkey = DEFAULT_HOTKEY
hotkey_handler = None          # keyboard.add_hotkey 的返回值，None = 未注册
app_icon: "pystray.Icon | None" = None
_SELF_HWND = 0                 # 主窗口的顶层句柄，热键按下时识别"自己"

root: "ctk.CTk"
subtitle_lbl: "ctk.CTkLabel"
hotkey_name_lbl: "ctk.CTkLabel"
hint_lbl: "ctk.CTkLabel"
capture_btn: "ctk.CTkButton"
list_title_lbl: "ctk.CTkLabel"
badge_lbl: "ctk.CTkLabel"
footer_lbl: "ctk.CTkLabel"
quit_btn: "ctk.CTkButton"
list_frame: "ctk.CTkScrollableFrame"
hotkey_caps_box: "ctk.CTkFrame"
_img_keep: list = []           # 防止行内图标被 GC
_hint_after = None             # 提示行自动清除的 after 句柄

# keyboard.read_hotkey 返回的键名归一到 parse_hotkey 认识的写法
_KEY_ALIAS = {
    "left windows": "win", "right windows": "win",
    "left ctrl": "ctrl", "right ctrl": "ctrl",
    "left alt": "alt", "right alt": "alt",
    "left shift": "shift", "right shift": "shift",
    "alt gr": "alt",  # 部分布局下右 Alt 的键名是 alt gr
}
_CAP_NAMES = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
_LANG_BY_LABEL = {"中文": "zh", "English": "en"}
_LABEL_BY_LANG = {v: k for k, v in _LANG_BY_LABEL.items()}


def _ui(fn) -> None:
    """跨线程投递 UI 操作，由主线程轮询执行(tkinter 非线程安全)。"""
    _ui_queue.put(fn)


def _poll_ui() -> None:
    try:
        if not _quitting and _exit_handle and exit_request.requested(_exit_handle):
            quit_app()
            return
        while not _quitting:
            try:
                callback = _ui_queue.get_nowait()
            except queue.Empty:
                break
            callback()
    finally:
        # A deferred quit can fail and resume the UI. Keep one timer alive.
        root.after(50, _poll_ui)


def _sleep(sec: float) -> None:
    threading.Event().wait(sec)


# ---------------------------------------------------------------- 窗口工具
def _read_window_title(hwnd: int) -> str | None:
    """Distinguish an empty caption from a failed read of a closing window."""
    buf = ctypes.create_unicode_buffer(512)
    ctypes.set_last_error(0)
    if not user32.GetWindowTextW(hwnd, buf, len(buf)) and ctypes.get_last_error():
        return None
    # The fixed WCHAR buffer may end between the halves of a surrogate pair.
    # Keep the caption valid for both the tray and Tk's UTF-8 bridge.
    return buf.value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")


def _window_title(hwnd: int) -> str:
    return _read_window_title(hwnd) or _("no_title")


def _tray_tooltip(text: str) -> str:
    # NOTIFYICONDATAW.szTip holds 128 WCHARs including the terminator.
    # A code point outside the BMP occupies two slots.
    return text.encode("utf-16-le", "replace")[:254].decode("utf-16-le", "ignore")


# 12 个预设色标（Win11 系统色盘取色，深浅底均可见）
_PRESET_COLORS = ("#e81123", "#f7630c", "#ffb900", "#8cbd18", "#107c10", "#00b294",
                  "#0099bc", "#0078d4", "#4f6bed", "#9a5cd0", "#ea005e", "#9b9b9b")


def _parse_color(text: str) -> "str | None":
    """'#1E78D7' / '1e7' / '30,120,215' -> '#rrggbb'；写法非法返回 None。"""
    t = str(text).strip().lower().lstrip("#")
    if not t:
        return None
    rgb = [p.strip() for p in t.split(",")]
    if len(rgb) == 3:
        try:
            r, g, b = (int(p) for p in rgb)
        except ValueError:
            return None
        return f"#{r:02x}{g:02x}{b:02x}" if all(0 <= v <= 255 for v in (r, g, b)) else None
    if len(t) in (3, 6) and all(c in "0123456789abcdef" for c in t):
        return "#" + ("".join(c * 2 for c in t) if len(t) == 3 else t)
    return None


def _get_mark(hwnd: int) -> dict:
    with _lock:
        return dict(_window_marks.get(hwnd) or {})


def _display_name(hwnd: int) -> str:
    """临时名优先，无标记回退窗口原标题。"""
    return _get_mark(hwnd).get("name") or _window_title(hwnd)


def _apply_color_ring(img: "Image.Image", color: str) -> "Image.Image":
    """图标外圈叠色环：黑环衬底 + 色环 + 外圈白色发丝线，深浅底都可见。"""
    w, h = img.size
    d = ImageDraw.Draw(img)
    inset = max(3, w // 16)
    thick = max(3, w // 10)
    box = [inset - 1, inset - 1, w - inset, h - inset]
    d.ellipse(box, outline="#000000", width=thick + 2)
    d.ellipse(box, outline=color, width=thick)
    d.ellipse([inset - 2, inset - 2, w - inset + 1, h - inset + 1],
              outline="#ffffff", width=1)
    return img


def _color_dot(color: str) -> "ctk.CTkImage":
    """列表行用的 10px 色点（按颜色缓存）。"""
    img = _dot_imgs.get(color)
    if img is None:
        pil = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        d = ImageDraw.Draw(pil)
        d.ellipse([2, 2, 17, 17], outline="#000000", width=2)
        d.ellipse([3, 3, 16, 16], fill=color)
        img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(10, 10))
        _dot_imgs[color] = img
    return img


def _make_icon_image() -> "Image.Image":
    """兜底托盘图标：圆角底 + 底部横杠(最小化符号)。"""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, 60, 60], radius=14, fill=(30, 120, 215, 255))
    d.rectangle([18, 42, 46, 48], fill=(255, 255, 255, 255))
    return img


def _get_hicon(hwnd: int):
    """按 RBTray 的顺序找窗口图标：WM_GETICON 小/大 → 类图标。"""
    for msg, wp in ((WM_GETICON, ICON_SMALL), (WM_GETICON, ICON_BIG)):
        res = ctypes.c_size_t()
        ok = user32.SendMessageTimeoutW(hwnd, msg, wp, 0, SMTO_ABORTIFHUNG, 150, ctypes.byref(res))
        if ok and res.value:
            return res.value
    for idx in (GCLP_HICONSM, GCLP_HICON):
        h = user32.GetClassLongPtrW(hwnd, idx)
        if h:
            return h
    return None


def _hicon_to_image(hicon: int) -> "Image.Image":
    info = _ICONINFO()
    if not user32.GetIconInfo(hicon, ctypes.byref(info)) or not info.hbmColor:
        raise OSError("GetIconInfo failed")
    try:
        bmp = _BITMAP()
        if not gdi32.GetObjectW(info.hbmColor, ctypes.sizeof(_BITMAP), ctypes.byref(bmp)):
            raise OSError("GetObjectW failed")
        w, h = bmp.bmWidth, bmp.bmHeight
        if w <= 0 or h <= 0:
            raise ValueError("bad bitmap size")
        hdc = user32.GetDC(None)
        try:
            bmi = _BMIH(w, h)
            buf = ctypes.create_string_buffer(w * h * 4)
            if gdi32.GetDIBits(hdc, info.hbmColor, 0, h, buf, ctypes.byref(bmi), DIB_RGB_COLORS) != h:
                raise OSError("GetDIBits failed")
        finally:
            user32.ReleaseDC(None, hdc)
        img = Image.frombytes("RGBA", (w, h), buf.raw)   # 字节实际是 B,G,R,A
        r, g, b, a = img.split()
        img = Image.merge("RGBA", (b, g, r, a))
        if img.getextrema()[3][1] == 0:                  # 部分图标 alpha 全 0，按不透明处理
            img.putalpha(255)
        img.thumbnail((48, 48))
        return img
    finally:
        gdi32.DeleteObject(info.hbmColor)
        gdi32.DeleteObject(info.hbmMask)


def _window_icon_image(hwnd: int) -> "Image.Image":
    """尽量用窗口自己的图标（与 RBTray 一致），失败回退默认图标。"""
    try:
        hicon = _get_hicon(hwnd)
        return _hicon_to_image(hicon) if hicon else _make_icon_image()
    except Exception:
        return _make_icon_image()


# ---------------------------------------------------------------- 核心动作
def minimize_foreground() -> None:
    """热键回调：把前台窗口收进托盘。

    在 keyboard 的事件处理线程里同步执行，只做微秒级筛选；对目标窗口的
    同步消息(ShowWindow、图标查询单键最多 150ms)全部交给 _tray_window
    工作线程，避免繁忙窗口拖慢全局按键事件队列。

    测试旁路：启动时 PYTRAY_TEST_HWND 合法则收起该窗口而非前台窗口，
    避开自动化里 SetForegroundWindow 被系统拒绝、回调读到别的窗口的竞态。
    """
    if _TEST_HWND:
        if not user32.IsWindow(_TEST_HWND):
            return
        hwnd = _TEST_HWND
    else:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return
        hwnd = int(hwnd)
    if _SELF_HWND and hwnd == _SELF_HWND:
        _ui(hide_main_window)  # 自己的窗口走"最小化到托盘"
        return
    if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_MDICHILD:
        return  # MDI 子窗口不处理，与 RBTray 行为一致
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    if style & WS_CHILD:  # 子窗口(如 ribbon 工具窗)换它的顶层窗口
        top = user32.GetAncestor(hwnd, GA_ROOT)
        if not top:
            return
        hwnd = int(top)
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    if not (style & WS_MINIMIZEBOX):
        return  # 没有最小化框的窗口(工具窗/浮层)不处理

    with _lock:
        if hwnd in _window_icons:
            return  # 已在托盘中
    threading.Thread(target=_tray_window, args=(hwnd,), daemon=True).start()


def _tray_window(hwnd: int) -> None:
    """收起窗口的慢速部分，minimize_foreground 的工作线程目标。"""
    with _lock:
        if _quitting or hwnd in _hiding or hwnd in _restoring or hwnd in _window_icons:
            return
        _hiding.add(hwnd)
    try:
        _hide_and_register(hwnd)
    finally:
        with _lock:
            _hiding.discard(hwnd)


def _start_icon(icon) -> None:
    """run_detached returns before the Win32 backend has installed its icon."""
    done = threading.Event()
    cancelled = threading.Event()
    visible = False

    def setup(tray):
        nonlocal visible
        try:
            if not cancelled.is_set():
                tray.visible = True
                visible = tray.visible
        except Exception:
            # Report the setup failure to the caller on the initiating thread.
            visible = False
        finally:
            done.set()
            if cancelled.is_set():
                _stop_icon(tray)

    try:
        icon.run_detached(setup=setup)
    except Exception as exc:
        cancelled.set()
        raise OSError("tray startup failed") from exc
    if not done.wait(_ICON_TIMEOUT) or not visible:
        cancelled.set()
        raise OSError("tray icon unavailable")


def _hide_and_register(hwnd: int) -> None:
    # Prepare the icon before changing visibility, so setup errors are harmless.
    def on_restore(_icon=None, _item=None):
        _ui(lambda: restore_window(hwnd))

    def on_close(_icon=None, _item=None):
        close_hidden_window(hwnd)

    mark = _get_mark(hwnd)
    img = _window_icon_image(hwnd)
    if mark.get("color"):
        img = _apply_color_ring(img, mark["color"])
    menu = pystray.Menu(
        pystray.MenuItem(_("restore"), on_restore, default=True),  # 左键单击即触发
        pystray.MenuItem(_("mark"), lambda *_: _ui(lambda: _open_mark_dialog(hwnd))),
        pystray.MenuItem(_("close"), on_close),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(_("tray_quit"), lambda *_: _ui(quit_app)),
    )
    icon = pystray.Icon(
        name=f"pytray-{hwnd}",
        icon=img,
        title=_tray_tooltip(_display_name(hwnd)),
        menu=menu,
    )
    if _quitting or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
        return
    try:
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        with _lock:
            if hwnd not in _hiding:
                return  # Tk ended while SW_MINIMIZE was blocked. Leave the taskbar entry.
        user32.ShowWindow(hwnd, SW_HIDE)
        with _lock:
            abandoned = hwnd not in _hiding
        if abandoned:
            # Tk shut down during a blocking ShowWindow call. Its recovery
            # snapshot may have seen the target before SW_HIDE completed.
            _post_restore(hwnd)
            return
        if not user32.IsWindow(hwnd):
            return
        if user32.IsWindowVisible(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
            return
        _start_icon(icon)
    except Exception:
        # Even if both the tray backend and rollback fail, the manager must
        # retain a row from which the user can retry restoring the window.
        with _lock:
            _window_icons[hwnd] = icon
        _ui(_refresh_windows_list)
        restore_window(hwnd)
        raise
    with _lock:
        _window_icons[hwnd] = icon
    _ui(_refresh_windows_list)


def _restore_tracked(hwnd: int, icon, exiting: bool) -> bool:
    """Keep the restore action available until the window is visible or gone."""
    with _lock:
        if _window_icons.get(hwnd) is not icon:
            return True
    try:
        if user32.IsWindow(hwnd) and (not exiting or not user32.IsWindowVisible(hwnd)):
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.ShowWindow(hwnd, SW_SHOW)
            # ShowWindow reports previous visibility. Check the resulting state.
            if user32.IsWindowVisible(hwnd):
                user32.SetForegroundWindow(hwnd)
            elif user32.IsWindow(hwnd):
                return False
        with _lock:
            if _window_icons.get(hwnd) is not icon:
                return True
            del _window_icons[hwnd]
    except OSError:
        return False
    _stop_icon(icon)
    return True


def _start_restore_thread(worker) -> None:
    threading.Thread(target=worker, daemon=True).start()


def restore_window(hwnd: int, *, exiting: bool = False) -> None:
    """Reserve the handle before dispatch. Never wait for another app on Tk."""
    with _lock:
        icon = _window_icons.get(hwnd)
        if icon is None or hwnd in _restoring:
            return
        _restoring.add(hwnd)

    def worker():
        try:
            ok = _restore_tracked(hwnd, icon, exiting)
        finally:
            with _lock:
                _restoring.discard(hwnd)
        if not _quitting:
            _ui(_refresh_windows_list)
            if not ok:
                _ui(lambda: _set_hint(_("restore_failed"), color=DANGER))

    try:
        _start_restore_thread(worker)
    except RuntimeError:
        with _lock:
            _restoring.discard(hwnd)
        _ui(_refresh_windows_list)
        _ui(lambda: _set_hint(_("restore_failed"), color=DANGER))


def close_hidden_window(hwnd: int) -> None:
    """向藏在托盘的窗口发 WM_CLOSE；窗口退出后清掉图标。
    若 2 秒后窗口仍存活(如弹了"是否保存"对话框)，保留图标让用户能恢复——
    与 RBTray 行为一致。"""

    with _lock:
        target = _window_icons.get(hwnd)
    if target is None:
        return

    def worker() -> None:
        with _lock:
            if _quitting or hwnd in _restoring or _window_icons.get(hwnd) is not target:
                return
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        for _ in range(20):
            if not user32.IsWindow(hwnd):
                break
            _sleep(0.1)
        if user32.IsWindow(hwnd):
            return
        with _lock:
            if _window_icons.get(hwnd) is not target:
                return
            icon = _window_icons.pop(hwnd, None)
            _window_marks.pop(hwnd, None)
        if icon:
            _stop_icon(icon)
            _ui(_refresh_windows_list)

    threading.Thread(target=worker, daemon=True).start()


def _sweep_ghost_keys() -> None:
    """清掉 keyboard 全局按下状态表里的幽灵按键。

    锁屏/全屏游戏/RDP 断开/睡眠唤醒等场景会吞掉 KEY_UP 事件，对应键便
    永远留在 keyboard._pressed_events 里；而 add_hotkey 要求当前按下的键
    与注册组合精确匹配，一个幽灵键就足以让热键整体失效。按住超过 10
    分钟的键必然是幽灵(没人真按那么久)，参照 stash_state 的做法：先清
    表、再注入一次抬起(注入孤儿 KEY_UP 对系统无害)。
    """
    events = getattr(keyboard, "_pressed_events", None)
    lock = getattr(keyboard, "_pressed_events_lock", None)
    if events is None or lock is None:
        return
    now = time.time()
    with lock:
        stale = [sc for sc, ev in events.items() if now - ev.time > 600]
        for sc in stale:
            del events[sc]
    os_keyboard = getattr(keyboard, "_os_keyboard", None)
    if os_keyboard is not None:
        for sc in stale:
            try:
                os_keyboard.release(sc)
            except Exception:
                pass  # 注入失败也无妨，状态表已清


def _title_target(hwnd: int, icon) -> bool:
    """Called with _lock held before reading a caption and again before display."""
    return (_window_icons.get(hwnd) is icon and hwnd not in _restoring
            and hwnd not in _hiding and not _quitting)


def _check_tray_windows() -> None:
    """Keep the existing cleanup cadence. Read captions outside the state lock."""
    with _lock:
        if _quitting:
            return
        stale = [hwnd for hwnd in _window_icons if hwnd not in _restoring
                 and (not user32.IsWindow(hwnd) or user32.IsWindowVisible(hwnd))]
        icons = [_window_icons.pop(hwnd) for hwnd in stale]
        for h in stale:
            if not user32.IsWindow(h):
                _window_marks.pop(h, None)
        hidden = list(_window_icons.items())
    for icon in icons:
        _stop_icon(icon)
    if icons:
        _ui(_refresh_windows_list)

    updates = []
    for hwnd, icon in hidden:
        with _lock:
            if not _title_target(hwnd, icon):
                continue
        try:
            title = _read_window_title(hwnd)
        except (OSError, ValueError):
            continue
        if title is not None:
            updates.append((hwnd, icon, title))
    if updates:
        _ui(lambda: _apply_tray_titles(updates))


def _janitor() -> None:
    """清理失效图标、同步仍收起的窗口标题，顺带清扫幽灵按键。"""
    while True:
        _sleep(15)
        _sweep_ghost_keys()
        _check_tray_windows()


def quit_app(icon=None, _item=None) -> None:
    """退出并恢复所有被收起的窗口（RBTray 同款行为）。"""
    global _quitting, _quit_deadline
    with _lock:
        if _quitting:
            return
        _quitting = True
        _quit_attempted.clear()
        _quit_deadline = time.monotonic() + _QUIT_TIMEOUT
    _finish_quit()


def _stop_icon(icon) -> None:
    try:
        icon.stop()
    except Exception:
        # A broken tray backend must not strand this or subsequent windows.
        pass


def _finish_quit() -> None:
    global _quitting
    # Start independent restores immediately. Pick up late registrations once,
    # without repeatedly sending requests to an unresponsive application.
    with _lock:
        windows = [h for h in _window_icons if h not in _quit_attempted and h not in _hiding]
        _quit_attempted.update(windows)
    for hwnd in windows:
        restore_window(hwnd, exiting=True)
    with _lock:
        busy = _hiding or _restoring or _window_icons.keys() - _quit_attempted
        waiting = bool(busy) and time.monotonic() < _quit_deadline
        pending = bool(_window_icons or _hiding)
        if pending and not waiting:
            _quitting = False
    if waiting:
        root.after(50, _finish_quit)
        return
    if pending:
        _ui(_refresh_windows_list)
        _set_hint(_("restore_failed"), color=DANGER)
        return
    try:
        _unregister_hotkey()
    finally:
        if app_icon:
            _stop_icon(app_icon)
        os._exit(0)  # 各线程各有消息循环，直接退最可靠


def _acquire_single_instance() -> bool:
    """互斥锁防多开：热键被注册两遍会导致一次按键触发两次。"""
    global _exit_handle
    ctypes.set_last_error(0)
    mutex = kernel32.CreateMutexW(None, False, "PyTray_Singleton")
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(mutex)
        return False
    # A failed launcher must release its handle before showing an error dialog.
    try:
        _exit_handle = exit_request.listen()
    except OSError:
        kernel32.CloseHandle(mutex)
        raise
    return True


# ---------------------------------------------------------------- 热键管理
def _register_hotkey(text: str) -> bool:
    global hotkey_handler
    if hotkey_handler is not None:
        return text == current_hotkey
    try:
        hotkey_handler = keyboard.add_hotkey(text, minimize_foreground)
    except (ValueError, OSError):
        # 系统占用探测通过后，当前布局仍可能没有对应的扫描码。
        _set_hint(_("bind_error", text), color=DANGER)
        return False
    return True


def _unregister_hotkey() -> None:
    global hotkey_handler
    if hotkey_handler is not None:
        keyboard.remove_hotkey(hotkey_handler)
        hotkey_handler = None


def _set_hotkey(text: str) -> bool:
    """切换并持久化热键(当前须已注销旧热键)。"""
    global current_hotkey
    if not _register_hotkey(text):
        return False
    current_hotkey = text
    _render_hotkey(text)
    if app_icon:
        app_icon.title = _("tray_title", text)
    _save_config()
    _refresh_windows_list()  # 空状态提示里的热键文案跟着更新
    return True


def _start_capture() -> None:
    capture_btn.configure(state="disabled", text=_("recording"))
    for w in hotkey_caps_box.winfo_children():
        w.destroy()
    ctk.CTkLabel(hotkey_caps_box, text=_("press_combo"), font=FONT_CARD,
                 text_color=ACCENT_TXT).pack(side="left")
    _set_hint(_("hint_press"))
    threading.Thread(target=_capture_worker, daemon=True).start()


def _capture_worker() -> None:
    _unregister_hotkey()  # 录制期间旧热键不生效，避免误收前台窗口
    # read_hotkey 的返回值 = 全局按下状态表 + 刚放开的键；先清掉幽灵按键，
    # 否则录制结果会拼进残留键、报"未知修饰键"。
    try:
        keyboard.stash_state()
        combo = keyboard.read_hotkey(suppress=False)
    except Exception:
        combo = ""
    _ui(lambda: _capture_done(combo or ""))


def _restore_hotkey() -> None:
    """录制前可能因冲突未启用旧组合，录制期间也可能被占用。"""
    free, why = probe_hotkey(*parse_hotkey(current_hotkey))
    if free:
        _register_hotkey(current_hotkey)
    else:
        _set_hint(_("occupied", current_hotkey, why), color=DANGER)


def _capture_done(combo: str) -> None:
    combo = "+".join(_KEY_ALIAS.get(p, p) for p in combo.split("+"))
    capture_btn.configure(state="normal", text=_("change"))
    if combo in ("", "esc", "escape"):
        _render_hotkey(current_hotkey)
        _set_hint(_("canceled"), auto_clear=True)
        _restore_hotkey()
        return
    if combo == current_hotkey:
        _render_hotkey(current_hotkey)
        _set_hint(_("unchanged"), auto_clear=True)
        _restore_hotkey()
        return
    try:
        combo = normalize_hotkey(combo)
        mods, vk = parse_hotkey(combo)
    except ValueError as err:
        _render_hotkey(current_hotkey)
        _set_hint(_("invalid", err), color=DANGER)
    else:
        free, why = probe_hotkey(mods, vk)
        if free and _set_hotkey(combo):
            _set_hint(_("switched", combo), color=ACCENT_TXT, auto_clear=True)
            return
        _render_hotkey(current_hotkey)
        if not free:
            _set_hint(_("conflict", combo, why), color=DANGER)
    _restore_hotkey()


# ---------------------------------------------------------------- 配置
def _load_config() -> dict:
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_config() -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"hotkey": current_hotkey, "lang": lang}, f,
                      ensure_ascii=False, indent=2)
    except OSError:
        pass


# ---------------------------------------------------------------- 主界面
def _init_fonts() -> None:
    global FONT_H1, FONT_CARD, FONT_BODY, FONT_CAP, FONT_NUM, FONT_FOOT
    fam = "Segoe UI Variable Text" if "Segoe UI Variable Text" in tkfont.families() else "Segoe UI"
    FONT_H1 = ctk.CTkFont(family=fam, size=22, weight="bold")   # 品牌名
    FONT_CARD = ctk.CTkFont(family=fam, size=15, weight="bold") # 卡片标题、键帽
    FONT_BODY = ctk.CTkFont(family=fam, size=15)                # 行标题、按钮
    FONT_CAP = ctk.CTkFont(family=fam, size=14)                 # 状态行、副标题
    FONT_NUM = ctk.CTkFont(family=fam, size=12, weight="bold")  # 徽章
    FONT_FOOT = ctk.CTkFont(family=fam, size=12)                # 页脚


def _render_hotkey(combo: str) -> None:
    """热键键帽组：[Alt] + [Shift] + [F9]。"""
    for w in hotkey_caps_box.winfo_children():
        w.destroy()
    parts = combo.split("+")
    if len(parts) >= 4 or len(combo) > 18:
        # Reserve room for Change Hotkey even at the minimum window width.
        text = " + ".join(_CAP_NAMES.get(part, part.upper()) for part in parts)
        ctk.CTkLabel(hotkey_caps_box, text=text, font=FONT_CARD, text_color=TEXT_1,
                     wraplength=224, justify="left", anchor="w").pack(anchor="w")
        return
    for i, part in enumerate(parts):
        if i:
            ctk.CTkLabel(hotkey_caps_box, text="+", width=14,
                         text_color=TEXT_3, font=FONT_CAP).pack(side="left")
        cap = ctk.CTkFrame(hotkey_caps_box, fg_color=KEYCAP, corner_radius=6)
        ctk.CTkLabel(cap, text=_CAP_NAMES.get(part, part.upper()),
                     font=FONT_CARD, text_color=TEXT_1).pack(padx=11, pady=(5, 7))
        cap.pack(side="left")


def _set_hint(text: str, color: str = TEXT_2, auto_clear: bool = False) -> None:
    """卡片内状态行：成功蓝色/冲突红色，成功 4 秒后自动回落。"""
    global _hint_after
    if _hint_after is not None:
        root.after_cancel(_hint_after)
        _hint_after = None
    hint_lbl.configure(text=text, text_color=color)
    if auto_clear:
        _hint_after = root.after(4000, lambda: _set_hint(""))


def _ellipsize(text: str, font, max_px: int) -> str:
    if font.measure(text) <= max_px:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if font.measure(text[:mid] + "…") <= max_px:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + "…"


def _fit_title(label, name, pixels):
    scale = ctk.ScalingTracker.get_widget_scaling(label)
    font = tkfont.Font(font=FONT_BODY.create_scaled_tuple(scale))
    label.configure(text=_ellipsize(name, font, max(1, pixels - 4)))


def _tab_button(button):
    # CTkButton routes bind() to the inner label/canvas. Focus belongs to the frame.
    original = button.cget("border_width"), button.cget("border_color")
    Frame.configure(button, takefocus=True)
    Misc.bind(button, "<FocusIn>", lambda event: button.configure(border_width=2, border_color=ACCENT_TXT), add=True)
    Misc.bind(button, "<FocusOut>", lambda event: button.configure(border_width=original[0], border_color=original[1]), add=True)
    Misc.bind(button, "<Return>", lambda event: button.invoke(), add=True)
    Misc.bind(button, "<space>", lambda event: button.invoke(), add=True)


def _set_window_mark(hwnd: int, name: "str | None", color: "str | None") -> bool:
    """写入临时标记并同步托盘图标与列表（仅主线程调用）。返回是否生效。

    标记为粘性：恢复后再收起仍保留；窗口销毁或手动清除才消失。
    不在托盘中时拒绝「保存」（避免对话框开着时窗口已恢复留下孤儿标记），
    但不清掉已有粘性标记；「清除」则始终生效。
    """
    if not user32.IsWindow(hwnd):
        with _lock:
            _window_marks.pop(hwnd, None)
        return False
    with _lock:
        icon = _window_icons.get(hwnd)
        if icon is None and (name or color):
            return False  # 拒绝新建/修改，保留已有粘性标记
        if name or color:
            _window_marks[hwnd] = {"name": name, "color": color}
        else:
            _window_marks.pop(hwnd, None)
    if icon is not None:
        icon.title = _tray_tooltip(_display_name(hwnd))
        img = _window_icon_image(hwnd)
        if color:
            img = _apply_color_ring(img, color)
        icon.icon = img
    _refresh_windows_list()
    return True


def _open_mark_dialog(hwnd: int) -> None:
    """"重命名 + 色标"对话框：临时名与色标都只存内存（会话级，粘性）。"""
    global _mark_dlg
    if not user32.IsWindow(hwnd):
        return
    if _mark_dlg is not None and _mark_dlg.winfo_exists():
        if getattr(_mark_dlg, "target_hwnd", None) == hwnd:
            _mark_dlg.lift()  # 同一窗口：抬升，不丢未保存的编辑
            return
        _mark_dlg.destroy()  # 换目标窗口：关旧开新
    mark = _get_mark(hwnd)
    state = {"color": mark.get("color"), "invalid": False}

    win = ctk.CTkToplevel(root, fg_color=CARD)
    _mark_dlg = win
    win.target_hwnd = hwnd
    win.title(f"{_('mark_title')} — {_display_name(hwnd)}")
    win.resizable(False, False)
    win.transient(root)

    ctk.CTkLabel(win, text=f"{_('mark_title')} · {_ellipsize(_display_name(hwnd), FONT_CARD, 220)}",
                 font=FONT_CARD, text_color=TEXT_1, anchor="w").pack(fill="x", padx=22, pady=(18, 6))

    # ---- 临时名称
    ctk.CTkLabel(win, text=_("mark_name"), font=FONT_CAP,
                 text_color=TEXT_3, anchor="w").pack(fill="x", padx=22)
    name_var = ctk.StringVar(value=mark.get("name") or "")
    name_entry = ctk.CTkEntry(win, textvariable=name_var, font=FONT_BODY, height=36,
                              width=250, placeholder_text=_window_title(hwnd))
    name_entry.pack(fill="x", padx=22, pady=(3, 12))

    # ---- 色板：12 预设色 + ✕ 清除（回调依赖的预览/错误行先建好，避免前向引用）
    ctk.CTkLabel(win, text=_("mark_color"), font=FONT_CAP,
                 text_color=TEXT_3, anchor="w").pack(fill="x", padx=22)
    palette = ctk.CTkFrame(win, fg_color="transparent")
    palette.pack(fill="x", padx=22, pady=(3, 0))
    ctk.CTkLabel(win, text=_("mark_custom_label"), font=FONT_CAP,
                 text_color=TEXT_3, anchor="w").pack(fill="x", padx=22)
    custom_row = ctk.CTkFrame(win, fg_color="transparent")
    custom_row.pack(fill="x", padx=22, pady=(3, 0))
    preview = ctk.CTkLabel(custom_row, text="●", font=FONT_H1, text_color=TEXT_3)
    preview.pack(side="left")
    custom_var = ctk.StringVar()
    custom_entry = ctk.CTkEntry(custom_row, textvariable=custom_var, font=FONT_BODY,
                                height=36, width=200,
                                placeholder_text=_("mark_custom"))
    custom_entry.pack(side="left", padx=(10, 0), fill="x", expand=True)
    err_lbl = ctk.CTkLabel(win, text="", font=FONT_CAP, text_color=DANGER,
                           anchor="w", height=22)
    err_lbl.pack(fill="x", padx=22)

    swatches: list[tuple["ctk.CTkButton", "str | None"]] = []

    def repaint_selection() -> None:
        for btn, c in swatches:
            btn.configure(border_width=2 if c == state["color"] else 0)

    def pick(color: "str | None") -> None:
        state["color"] = color
        state["invalid"] = False
        custom_var.set("")
        err_lbl.configure(text="")
        preview.configure(text_color=color or TEXT_3)
        repaint_selection()

    def on_custom(*unused):
        if not custom_var.get().strip():
            state["invalid"] = False
            err_lbl.configure(text="")
            return
        c = _parse_color(custom_var.get())
        if c:
            state["color"] = c
            state["invalid"] = False
            err_lbl.configure(text="")
            preview.configure(text_color=c)
            repaint_selection()
        else:
            state["invalid"] = True
            err_lbl.configure(text=_("mark_invalid"))

    custom_var.trace_add("write", on_custom)

    for i, c in enumerate(_PRESET_COLORS):
        btn = ctk.CTkButton(palette, text="", width=30, height=30, corner_radius=15,
                            fg_color=c, hover_color=c, border_color=TEXT_1,
                            command=lambda cc=c: pick(cc))
        btn.grid(row=i // 6, column=i % 6, padx=3, pady=3)
        swatches.append((btn, c))
    clear_btn = ctk.CTkButton(palette, text="✕", width=30, height=30, corner_radius=15,
                              font=FONT_CAP, fg_color=CTRL_BG, hover_color=CTRL_HOVER,
                              text_color=TEXT_3, border_width=1, border_color=GHOST_EDGE,
                              command=lambda: pick(None))
    clear_btn.grid(row=0, column=6, padx=3, pady=3)
    swatches.append((clear_btn, None))

    # ---- 保存 / 清除 / 取消
    def do_save(*unused):
        if state["invalid"] and custom_var.get().strip():
            err_lbl.configure(text=_("mark_invalid"))
            return
        if _set_window_mark(hwnd, name_var.get().strip() or None, state["color"]):
            _set_hint(_("mark_saved"), color=ACCENT_TXT, auto_clear=True)
            win.destroy()
        else:
            err_lbl.configure(text=_("mark_not_in_tray"))

    def do_clear():
        _set_window_mark(hwnd, None, None)
        _set_hint(_("mark_cleared"), auto_clear=True)
        win.destroy()

    btn_row = ctk.CTkFrame(win, fg_color="transparent")
    btn_row.pack(fill="x", padx=22, pady=(14, 18))
    ctk.CTkButton(btn_row, text=_("mark_save"), width=110, height=36, corner_radius=6,
                  font=FONT_BODY, fg_color=ACCENT, hover_color=ACCENT_H,
                  command=do_save).pack(side="right")
    ctk.CTkButton(btn_row, text=_("mark_clear"), width=110, height=36, corner_radius=6,
                  font=FONT_BODY, fg_color="transparent", border_width=1,
                  border_color=GHOST_EDGE, hover_color=GHOST_HOVER, text_color=TEXT_2,
                  command=do_clear).pack(side="right", padx=(0, 8))
    ctk.CTkButton(btn_row, text=_("mark_cancel"), width=90, height=36, corner_radius=6,
                  font=FONT_BODY, fg_color="transparent", border_width=1,
                  border_color=GHOST_EDGE, hover_color=GHOST_HOVER, text_color=TEXT_2,
                  command=win.destroy).pack(side="right", padx=(0, 8))

    for control in btn_row.winfo_children():
        if isinstance(control, ctk.CTkButton):
            _tab_button(control)
    win.bind("<Escape>", lambda _e: win.destroy())
    name_entry.bind("<Return>", do_save)
    custom_entry.bind("<Return>", do_save)
    preview.configure(text_color=state["color"] or TEXT_3)
    repaint_selection()
    win.update_idletasks()
    x = root.winfo_x() + (root.winfo_width() - win.winfo_width()) // 2
    y = root.winfo_y() + (root.winfo_height() - win.winfo_height()) // 2
    win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    name_entry.focus_set()
    win.after(80, win.grab_set)  # 延迟抓焦点，规避 Toplevel 刚创建时 grab 失败


@dataclass
class _WindowRow:
    row: "ctk.CTkFrame"
    label: "ctk.CTkLabel"
    title: str
    alias: str

    @property
    def name(self) -> str:
        return (self.alias or self.title).replace("\n", " ").replace("\r", " ")

    def matches(self, needle: str) -> bool:
        return needle in self.title.casefold() or needle in self.alias.casefold()


_rows: dict[int, _WindowRow] = {}


def _apply_tray_titles(updates) -> None:
    """Apply one snapshot on Tk's thread, keeping marks and focused controls."""
    if _quitting:
        return
    needle = find_var.get().strip().casefold()
    refilter = False
    for hwnd, icon, caption in updates:
        with _lock:
            if not _title_target(hwnd, icon):
                continue
            alias = _window_marks.get(hwnd, {}).get("name") or ""
        if not user32.IsWindow(hwnd) or user32.IsWindowVisible(hwnd):
            continue
        title = caption or _("no_title")
        tip = _tray_tooltip(alias or title)
        try:
            if icon.title != tip:
                icon.title = tip
        except (OSError, ValueError):
            pass  # A tray backend failure must not prevent updating the list.
        entry = _rows.get(hwnd)
        if entry is None or (entry.title, entry.alias) == (title, alias):
            continue
        previous = entry.name
        matched = entry.matches(needle)
        entry.title, entry.alias = title, alias
        refilter |= matched != entry.matches(needle)
        if entry.name != previous:
            _fit_title(entry.label, entry.name, entry.label.winfo_width())
    if refilter:
        _filter_rows()


def _matches(query: str) -> list[int]:
    needle = query.strip().casefold()
    return [hwnd for hwnd, entry in _rows.items() if entry.matches(needle)]


def _focus_search(event) -> str:
    if capture_btn.cget("state") == "normal":
        find_entry.focus_set()
        find_entry.select_range(0, "end")
    return "break"


def _restore_match(event) -> str:
    query = find_var.get()
    matches = _matches(query)
    if query.strip() and len(matches) == 1 and capture_btn.cget("state") == "normal":
        restore_window(matches[0])
        find_var.set("")
    return "break"


def _filter_rows(*unused) -> None:
    query = find_var.get()
    matches = set(_matches(query))
    total = len(_rows)
    badge_lbl.configure(text=f"{len(matches)} / {total}" if query.strip() else str(total))
    unique = query.strip() and len(matches) == 1
    search_help.configure(text=_("single" if unique else "search_help"))
    clear_btn.configure(state="normal" if query else "disabled")
    empty_label.pack_forget()
    for hwnd, entry in _rows.items():
        entry.row.pack_forget()
        if hwnd in matches:
            entry.row.pack(fill="x", padx=4, pady=1)
    if total and not matches:
        empty_label.pack(pady=16)


def _refresh_windows_list() -> None:
    """重建"已收进托盘的窗口"列表（仅在主线程调用）。"""
    global empty_label
    with _lock:
        entries = sorted(_window_icons.items())
    _rows.clear()
    for w in list_frame.winfo_children():
        w.destroy()
    _img_keep.clear()
    empty_label = ctk.CTkLabel(list_frame, text=_("no_match"), font=FONT_BODY, text_color=TEXT_2)
    if not entries:
        _filter_rows()
        wrap = ctk.CTkFrame(list_frame, fg_color="transparent")
        wrap.pack(expand=True, fill="both")
        ctk.CTkLabel(wrap, text=_("empty_1"), font=FONT_BODY,
                     text_color=TEXT_2).pack(pady=(40, 4))
        ctk.CTkLabel(wrap, text=_("empty_2", current_hotkey), font=FONT_CAP,
                     text_color=TEXT_3, wraplength=344).pack(pady=(0, 40))
        return
    for hwnd, tray in entries:
        mark = _get_mark(hwnd)
        title = _window_title(hwnd)
        alias = mark.get("name") or ""
        row = ctk.CTkFrame(list_frame, fg_color="transparent", corner_radius=6)
        # The hide worker already acquired the image. Avoid synchronous
        # WM_GETICON requests from Tk while an application is unresponsive.
        pil = getattr(tray, "icon", None)
        if not isinstance(pil, Image.Image):
            pil = _make_icon_image()
        img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(24, 24))
        _img_keep.append(img)
        icon_lbl = ctk.CTkLabel(row, image=img, text="", width=24)
        icon_lbl.pack(side="left", padx=(8, 0), pady=9)
        clickable = [row, icon_lbl]
        if mark.get("color"):
            dot_lbl = ctk.CTkLabel(row, image=_color_dot(mark["color"]), text="", width=14)
            dot_lbl.pack(side="left", padx=(6, 0), pady=9)
            clickable.append(dot_lbl)
        # Reserve action widths before allocating space for long titles.
        actions = []
        for key, action, width, bg, hover, text in (
            ("restore", restore_window, 76, ACCENT, ACCENT_H, TEXT_1),
            ("edit", _open_mark_dialog, 60, CTRL_BG, CTRL_HOVER, TEXT_1),
            ("close", close_hidden_window, 60, "transparent", DANGER_H, DANGER),
        ):
            button = ctk.CTkButton(row, text=_(key), width=width, height=36,
                                   font=FONT_CAP, fg_color=bg, hover_color=hover,
                                   text_color=text, command=lambda h=hwnd, fn=action: fn(h))
            _tab_button(button)
            actions.append(button)
        for button in reversed(actions):
            button.pack(side="right", padx=(0, 6), pady=8)
        title_lbl = ctk.CTkLabel(row, text="", width=1, anchor="w", font=FONT_BODY, text_color=TEXT_1)
        entry = _rows[hwnd] = _WindowRow(row, title_lbl, title, alias)
        title_lbl.configure(text=entry.name)
        title_lbl.pack(side="left", padx=8, fill="x", expand=True)
        Misc.bind(title_lbl, "<Configure>", lambda e, item=entry:
                  _fit_title(item.label, item.name, e.width), add=True)
        clickable.append(title_lbl)
        for w in row.winfo_children() + [row]:  # CTkFrame 无 hover，用事件模拟
            w.bind("<Enter>", lambda e, r=row: r.configure(fg_color=ROW_HOVER))
            w.bind("<Leave>", lambda e, r=row: r.configure(fg_color="transparent"))
        for w in clickable:
            w.bind("<Button-1>", lambda e, h=hwnd: restore_window(h))

    _filter_rows()


def _apply_lang(label: str) -> None:
    """语言切换：更新全部界面与托盘文案并持久化。"""
    global lang
    lang = _LANG_BY_LABEL.get(label, "zh")
    _save_config()
    subtitle_lbl.configure(text=_("subtitle"))
    hotkey_name_lbl.configure(text=_("hotkey"))
    if capture_btn.cget("state") == "disabled":
        capture_btn.configure(text=_("recording"))
        _set_hint(_("hint_press"))
    else:
        capture_btn.configure(text=_("change"))
    list_title_lbl.configure(text=_("list_title"))
    find_label.configure(text=_("filter"))
    clear_btn.configure(text=_("reset"))
    footer_lbl.configure(text=_("footer"))
    quit_btn.configure(text=_("quit"))
    if app_icon:
        app_icon.menu = pystray.Menu(
            pystray.MenuItem(_("tray_open"), lambda *_: _ui(show_main_window), default=True),
            pystray.MenuItem(_("tray_quit"), lambda *_: _ui(quit_app)),
        )
        app_icon.title = _("tray_title", current_hotkey)
    _refresh_windows_list()


def hide_main_window() -> None:
    root.withdraw()


def show_main_window() -> None:
    root.deiconify()
    root.lift()
    root.focus_force()


def _on_unmap(event) -> None:
    if event.widget is root and root.state() == "iconic":
        root.after_idle(root.withdraw)  # 最小化 → 藏进托盘(托盘图标常驻)


def _build_gui() -> None:
    global root, subtitle_lbl, hotkey_name_lbl, hint_lbl, capture_btn
    global find_label, clear_btn, find_entry, find_var, search_help
    global list_title_lbl, badge_lbl, footer_lbl, quit_btn, list_frame, hotkey_caps_box
    root = ctk.CTk(fg_color=BG)
    root.title("PyTray")
    root.geometry("610x650")
    root.minsize(460, 530)
    root.protocol("WM_DELETE_WINDOW", hide_main_window)  # 点 × 也是收进托盘
    root.bind("<Unmap>", _on_unmap)
    try:
        if os.path.exists(ICON_PATH):
            root.iconbitmap(ICON_PATH)
        elif getattr(sys, "frozen", False):
            root.iconbitmap(sys.executable)  # 打包版直接用 exe 内嵌图标
    except Exception:
        pass
    _init_fonts()

    # ---- 头部：logo + 名称 + 语言切换
    header = ctk.CTkFrame(root, fg_color="transparent")
    header.pack(fill="x", padx=20, pady=(18, 10))
    logo = _make_icon_image()
    img = ctk.CTkImage(light_image=logo, dark_image=logo, size=(44, 44))
    _img_keep.append(img)
    ctk.CTkLabel(header, image=img, text="").pack(side="left")
    box = ctk.CTkFrame(header, fg_color="transparent")
    box.pack(side="left", padx=14)
    ctk.CTkLabel(box, text="PyTray", font=FONT_H1,
                 text_color=TEXT_1, anchor="w").pack(anchor="w")
    subtitle_lbl = ctk.CTkLabel(box, text=_("subtitle"), font=FONT_CAP,
                                text_color=TEXT_3, anchor="w")
    subtitle_lbl.pack(anchor="w")
    lang_seg = ctk.CTkSegmentedButton(
        header, values=["中文", "English"], font=FONT_CAP,
        selected_color=ACCENT, selected_hover_color=ACCENT_H,
        command=_apply_lang,
    )
    lang_seg.pack(side="right")
    lang_seg.set(_LABEL_BY_LANG[lang])

    # ---- 热键卡片
    card = ctk.CTkFrame(root, fg_color=CARD, corner_radius=8)
    card.pack(fill="x", padx=20, pady=(0, 10))
    inner = ctk.CTkFrame(card, fg_color="transparent")
    inner.pack(fill="x", padx=16, pady=(14, 0))
    left = ctk.CTkFrame(inner, fg_color="transparent")
    left.pack(side="left", expand=True, fill="x")
    hotkey_name_lbl = ctk.CTkLabel(left, text=_("hotkey"), font=FONT_CAP,
                                   text_color=TEXT_3, anchor="w")
    hotkey_name_lbl.pack(anchor="w")
    hotkey_caps_box = ctk.CTkFrame(left, fg_color="transparent")
    hotkey_caps_box.pack(anchor="w", pady=(4, 0))
    _render_hotkey(current_hotkey)
    capture_btn = ctk.CTkButton(inner, text=_("change"), width=124, height=38,
                                corner_radius=6, font=FONT_BODY,
                                fg_color=ACCENT, hover_color=ACCENT_H,
                                command=_start_capture)
    capture_btn.pack(side="right", pady=(12, 0), before=left)
    hint_lbl = ctk.CTkLabel(card, text="", font=FONT_CAP, text_color=TEXT_2,
                            anchor="w", height=20)  # 固定高度防卡片跳动
    hint_lbl.configure(wraplength=380, justify="left")
    hint_lbl.pack(fill="x", padx=16, pady=(8, 12))

    # ---- 已收窗口列表卡片
    list_card = ctk.CTkFrame(root, fg_color=CARD, corner_radius=8)
    list_card.pack(fill="both", expand=True, padx=20, pady=(0, 10))
    title_row = ctk.CTkFrame(list_card, fg_color="transparent")
    title_row.pack(fill="x", padx=16, pady=(12, 4))
    list_title_lbl = ctk.CTkLabel(title_row, text=_("list_title"),
                                  font=FONT_CARD, text_color=TEXT_1)
    list_title_lbl.pack(side="left")
    badge_lbl = ctk.CTkLabel(title_row, text="0", fg_color=CTRL_BG, corner_radius=10,
                             width=30, height=22, font=FONT_NUM, text_color=TEXT_2)
    badge_lbl.pack(side="left", padx=(8, 0))
    tools = ctk.CTkFrame(list_card, fg_color="transparent")
    tools.pack(fill="x", padx=16, pady=(6, 0))
    find_label = ctk.CTkLabel(tools, text=_("filter"), font=FONT_CAP, text_color=TEXT_2)
    find_label.pack(side="left", padx=(0, 10))
    find_var = ctk.StringVar(master=root)
    find_entry = ctk.CTkEntry(tools, height=36, textvariable=find_var, font=FONT_BODY,
                             border_color=GHOST_EDGE, fg_color=BG, text_color=TEXT_1)
    clear_btn = ctk.CTkButton(tools, text=_("reset"), width=70, height=36,
                              font=FONT_CAP, fg_color=CTRL_BG, hover_color=CTRL_HOVER,
                              command=lambda: find_var.set(""))
    clear_btn.pack(side="right", padx=(8, 0))
    find_entry.pack(side="left", fill="x", expand=True)
    search_help = ctk.CTkLabel(list_card, text="", font=FONT_FOOT, text_color=TEXT_3,
                               anchor="w", height=24)
    search_help.pack(fill="x", padx=16)
    find_var.trace_add("write", _filter_rows)
    root.bind("<Control-f>", _focus_search)
    find_entry.bind("<Escape>", lambda _: find_var.set(""))
    find_entry.bind("<Return>", _restore_match)
    find_entry.bind("<FocusIn>", lambda _: find_entry.configure(border_color=ACCENT_TXT))
    find_entry.bind("<FocusOut>", lambda _: find_entry.configure(border_color=GHOST_EDGE))
    list_frame = ctk.CTkScrollableFrame(list_card, fg_color="transparent")
    list_frame.pack(fill="both", expand=True, padx=8, pady=(2, 8))

    # ---- 底部
    footer = ctk.CTkFrame(root, fg_color="transparent")
    footer.pack(side="bottom", fill="x", padx=20, pady=(0, 14), before=list_card)
    footer_lbl = ctk.CTkLabel(footer, text=_("footer"), font=FONT_FOOT,
                              text_color=TEXT_3)
    footer_lbl.pack(side="left")
    quit_btn = ctk.CTkButton(footer, text=_("quit"), width=88, height=34,
                             corner_radius=6, font=FONT_BODY, fg_color="transparent",
                             border_width=1, border_color=GHOST_EDGE,
                             hover_color=GHOST_HOVER, text_color=TEXT_2,
                             command=quit_app)
    quit_btn.pack(side="right")

    for control in (capture_btn, clear_btn, quit_btn):
        _tab_button(control)
    root.after(50, _poll_ui)
    _refresh_windows_list()


def _build_tray() -> None:
    global app_icon
    app_icon = pystray.Icon(
        name="PyTray",
        icon=_make_icon_image(),
        title=_("tray_title", current_hotkey),
        menu=pystray.Menu(
            pystray.MenuItem(_("tray_open"), lambda *_: _ui(show_main_window), default=True),
            pystray.MenuItem(_("tray_quit"), lambda *_: _ui(quit_app)),
        ),
    )
    _start_icon(app_icon)


def _post_restore(hwnd: int) -> None:
    try:
        if user32.IsWindow(hwnd) and not user32.IsWindowVisible(hwnd):
            user32.ShowWindowAsync(hwnd, SW_RESTORE)
    except OSError:
        pass  # Best effort only. Other targets may still be recoverable.


def _recover_after_mainloop() -> None:
    """The normal quit path never returns. Tk is unavailable on this path."""
    global _quitting
    with _lock:
        _quitting = True
        windows = _window_icons.keys() | _hiding
        _hiding.clear()
    for hwnd in windows:
        _post_restore(hwnd)
    try:
        _unregister_hotkey()
    finally:
        if app_icon:
            _stop_icon(app_icon)


# ---------------------------------------------------------------- 主程序
def main() -> None:
    global current_hotkey, lang, _SELF_HWND, _TEST_HWND
    config = _load_config()
    lang = config.get("lang", "zh") if config.get("lang") in _LANGS else "zh"

    raw_test = os.environ.get("PYTRAY_TEST_HWND", "").strip()
    if raw_test:
        try:
            _TEST_HWND = int(raw_test, 0)
        except ValueError:
            sys.exit(2)
        if _TEST_HWND <= 0:
            sys.exit(2)

    arg = sys.argv[1].strip() if len(sys.argv) > 1 else None
    saved = config.get("hotkey")
    hotkey = arg or saved or DEFAULT_HOTKEY
    try:
        hotkey = normalize_hotkey(hotkey)
        mods, vk = parse_hotkey(hotkey)
    except ValueError as err:
        _alert(_("bad_hotkey", hotkey, err))
        sys.exit(2)
    try:
        acquired = _acquire_single_instance()
    except OSError:
        _alert(_("instance_error"))
        sys.exit(3)
    if not acquired:
        _alert(_("already_running"))
        sys.exit(1)
    current_hotkey = hotkey

    free, why = probe_hotkey(mods, vk)

    _build_gui()
    root.update_idletasks()
    _SELF_HWND = int(user32.GetAncestor(root.winfo_id(), GA_ROOT) or 0)

    try:
        _build_tray()
    except OSError:
        # A failed backend can leave a non-daemon setup thread waiting forever.
        # No hotkey has been registered and no target window has been hidden.
        _alert(_("tray_failed"))
        os._exit(3)
        return
    try:
        if free:
            free = _register_hotkey(current_hotkey)
        else:
            _set_hint(_("occupied", hotkey, why), color=DANGER)
        threading.Thread(target=_janitor, daemon=True).start()
        print(f"[PyTray] pid={os.getpid()} lang={lang} hotkey={hotkey}"
              f"{'' if free else ' (inactive)'}", flush=True)
        root.mainloop()
    finally:
        _recover_after_mainloop()


if __name__ == "__main__":
    main()
