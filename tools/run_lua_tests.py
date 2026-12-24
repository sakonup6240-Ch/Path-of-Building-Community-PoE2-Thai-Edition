#!/usr/bin/env python3
"""Runs real LuaJIT 2.1 (via PoB2's bundled runtime/lua51.dll) to syntax-check
all modified PoB2 Lua files and execute tools/test_thai_lua.lua."""

import ctypes
import sys
from pathlib import Path

POB_DIR = Path(__file__).resolve().parent.parent
ROOT = POB_DIR
LUA_DLL = POB_DIR / "runtime" / "lua51.dll"

lua = ctypes.CDLL(str(LUA_DLL))
lua.luaL_newstate.restype = ctypes.c_void_p
lua.luaL_openlibs.argtypes = [ctypes.c_void_p]
lua.luaL_loadfile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
lua.luaL_loadfile.restype = ctypes.c_int
lua.lua_pcall.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
lua.lua_pcall.restype = ctypes.c_int
lua.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_size_t)]
lua.lua_tolstring.restype = ctypes.c_char_p
lua.lua_settop.argtypes = [ctypes.c_void_p, ctypes.c_int]
lua.lua_close.argtypes = [ctypes.c_void_p]


def get_err(L: int) -> str:
    sz = ctypes.c_size_t(0)
    raw = lua.lua_tolstring(L, -1, ctypes.byref(sz))
    return raw.decode("utf-8", errors="replace") if raw else "unknown lua error"


def main() -> int:
    L = lua.luaL_newstate()
    if not L:
        print("[FAIL] Could not initialize LuaJIT state")
        return 1
    lua.luaL_openlibs(L)

    # 1. Syntax-check every new and modified Lua file in PathOfBuilding-PoE2
    files_to_check = [
        POB_DIR / "src" / "Launch.lua",
        POB_DIR / "src" / "Modules" / "Common.lua",
        POB_DIR / "src" / "Modules" / "I18n.lua",
        POB_DIR / "src" / "Modules" / "ThaiItemParser.lua",
        POB_DIR / "src" / "Modules" / "Main.lua",
        POB_DIR / "src" / "Classes" / "EditControl.lua",
        POB_DIR / "src" / "Classes" / "Tooltip.lua",
        POB_DIR / "src" / "Classes" / "ButtonControl.lua",
        POB_DIR / "src" / "Classes" / "LabelControl.lua",
        POB_DIR / "src" / "Classes" / "CheckBoxControl.lua",
        POB_DIR / "src" / "Classes" / "DropDownControl.lua",
        POB_DIR / "src" / "Classes" / "SectionControl.lua",
        POB_DIR / "src" / "Classes" / "CalcSectionControl.lua",
        POB_DIR / "src" / "Classes" / "ListControl.lua",
        POB_DIR / "src" / "Classes" / "PopupDialog.lua",
        POB_DIR / "src" / "Classes" / "TextListControl.lua",
        POB_DIR / "src" / "Classes" / "PassiveTreeView.lua",
        POB_DIR / "src" / "Classes" / "GemSelectControl.lua",
        POB_DIR / "src" / "Classes" / "Item.lua",
        POB_DIR / "src" / "Classes" / "ItemsTab.lua",
        POB_DIR / "src" / "Modules" / "Build.lua",
        POB_DIR / "src" / "Data" / "Thai" / "UI.lua",
        POB_DIR / "src" / "Data" / "Thai" / "GameStrings.lua",
        POB_DIR / "src" / "Data" / "Thai" / "ReverseNames.lua",
        POB_DIR / "src" / "Data" / "Thai" / "StatTemplates.lua",
    ]

    for f in files_to_check:
        rc = lua.luaL_loadfile(L, str(f).encode("utf-8"))
        if rc != 0:
            print(f"[FAIL] Lua syntax error in {f}: {get_err(L)}")
            lua.lua_close(L)
            return 1
        lua.lua_settop(L, 0)
    print(f"[PASS] LuaJIT syntax check passed for all {len(files_to_check)} Lua files.")

    # 2. Execute end-to-end Lua behavioral tests
    test_script = ROOT / "tools" / "test_thai_lua.lua"
    rc = lua.luaL_loadfile(L, str(test_script).encode("utf-8"))
    if rc != 0:
        print(f"[FAIL] Failed to load {test_script}: {get_err(L)}")
        lua.lua_close(L)
        return 1
    rc = lua.lua_pcall(L, 0, 0, 0)
    if rc != 0:
        print(f"[FAIL] Test runtime error:\n{get_err(L)}")
        lua.lua_close(L)
        return 1

    lua.lua_close(L)
    return 0


if __name__ == "__main__":
    sys.exit(main())
