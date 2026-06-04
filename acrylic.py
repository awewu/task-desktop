"""Windows 亚克力毛玻璃效果。

通过 user32.dll 的未公开 API SetWindowCompositionAttribute 开启 Acrylic
Blur-Behind。仅在 Windows 上生效；其他平台直接返回（窗口会保持普通半透明）。

用法：传入窗口的 winId() 整数句柄，以及想要的底色 (含透明度)。
"""

from __future__ import annotations

import sys
import ctypes
from ctypes import wintypes


def _argb_to_abgr_int(a: int, r: int, g: int, b: int) -> int:
    """Acrylic 的 GradientColor 是 0xAABBGGRR（小端 ABGR）。"""
    return (a << 24) | (b << 16) | (g << 8) | r


def enable_acrylic(hwnd: int, a: int = 80, r: int = 24, g: int = 24, b: int = 30) -> bool:
    """对句柄 hwnd 开启亚克力毛玻璃。返回是否成功。

    a/r/g/b 是叠在模糊层上的底色与透明度（a 越大越不透、越能压住背景）。
    深色底 (24,24,30) + a=120 让背景更透，同时文字仍可辨认。
    """
    if not sys.platform.startswith("win"):
        return False

    class ACCENT_POLICY(ctypes.Structure):
        _fields_ = [
            ("AccentState", ctypes.c_int),
            ("AccentFlags", ctypes.c_int),
            ("GradientColor", ctypes.c_uint),
            ("AnimationId", ctypes.c_int),
        ]

    class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
        _fields_ = [
            ("Attribute", ctypes.c_int),
            ("Data", ctypes.POINTER(ACCENT_POLICY)),
            ("SizeOfData", ctypes.c_size_t),
        ]

    ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
    ACCENT_ENABLE_BLURBEHIND = 3
    WCA_ACCENT_POLICY = 19

    try:
        user32 = ctypes.windll.user32
        set_attr = user32.SetWindowCompositionAttribute
        set_attr.argtypes = [wintypes.HWND, ctypes.POINTER(WINDOWCOMPOSITIONATTRIBDATA)]
        set_attr.restype = ctypes.c_int
    except (AttributeError, OSError):
        return False

    def _apply(state: int) -> bool:
        accent = ACCENT_POLICY()
        accent.AccentState = state
        accent.AccentFlags = 2  # 在四边都画边界，模糊更均匀
        accent.GradientColor = _argb_to_abgr_int(a, r, g, b)
        accent.AnimationId = 0
        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = WCA_ACCENT_POLICY
        data.Data = ctypes.pointer(accent)
        data.SizeOfData = ctypes.sizeof(accent)
        return set_attr(wintypes.HWND(hwnd), ctypes.byref(data)) != 0

    # 优先亚克力（Win10 1803+），失败回退到普通模糊
    if _apply(ACCENT_ENABLE_ACRYLICBLURBEHIND):
        return True
    return _apply(ACCENT_ENABLE_BLURBEHIND)
