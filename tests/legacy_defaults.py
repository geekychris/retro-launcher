# SPDX-License-Identifier: MIT
"""The built-in machines exactly as retro_launcher/config.py hard-coded them
before descriptors (RETROKIT-35), kept to prove the descriptors that replaced
them change nothing. Do not edit: it is the reference."""
import os
import shutil
import sys

MAC = sys.platform == "darwin"
WINDOWS = sys.platform.startswith("win")
PROJECTS = os.environ.get("RETRO_PROJECTS", "~/code/claude_world")


def _which(name, *candidates):
    for c in candidates:
        if c and os.path.exists(os.path.expanduser(c)):
            return os.path.expanduser(c)
    return shutil.which(name) or name


def legacy_defaults():
    if MAC:
        qemu_display = "cocoa,full-screen=on,zoom-to-fit=on,show-cursor=on"
        hatari = "{hatari_root}/build/src/Hatari.app/Contents/MacOS/Hatari"
    elif WINDOWS:
        qemu_display = "sdl,full-screen=on"
        hatari = "{hatari_root}/build/src/hatari.exe"
    else:
        qemu_display = "gtk,full-screen=on,zoom-to-fit=on"
        hatari = "{hatari_root}/build/src/hatari"
    amikit = "/Applications/AmiKit.app/Contents/SharedSupport/prefix/drive_c/AmiKit"
    return {
        "general": {
            "fullscreen": True,
            "boot_to_selector": True,
            "while_playing": "background",
            "stop_others_on_launch": False,
            "autostart": "",
            "projects": PROJECTS,
            "engineer_mode": False,
        },
        "platforms": {
            "amiga68k": {
                "enabled": True,
                "title": "Classic Amiga",
                "subtitle": "68k  ·  AmigaOS 3.x  ·  FS-UAE",
                "accent": "#ff8a3d",
                "selector_label": "Game Launcher (DH2:Dev)",
                "plain_label": "Workbench desktop",
                "emulator_fullscreen": False,
                "boot_to_selector": "default",
                "cwd": "",
                "paths": {
                    "fsuae": _which("fs-uae", "~/.amiga-devbench/fs-uae",  # amiga_mcp's patched build
                                    "/opt/homebrew/bin/fs-uae", "/usr/local/bin/fs-uae"),
                    "fsuae_config": "~/Documents/FS-UAE/Configurations/AmiKit-Debug.fs-uae",
                    "dev_dir": amikit + "/Dropbox/Dev",
                    "amiga_mcp": "{projects}/amiga_mcp",
                },
                "selector_command": "{fsuae} {fsuae_config} ?fullscreen:--fullscreen=1",
                "plain_command": "{fsuae} {fsuae_config} ?fullscreen:--fullscreen=1",
                "prepare_selector": ["{helper} flag off {dev_dir}/launcher.skip"],
                "prepare_plain": ["{helper} flag on {dev_dir}/launcher.skip"],
                "env": {},
                "env_fullscreen": {},
                "process_match": "{fsuae}",
                "workbench": {
                    "url": "http://localhost:3001/",
                    "start": "{amiga_mcp}/scripts/start.sh 68k",
                    "links": [
                        "DevBench web UI|open|http://localhost:3001/",
                        "MCP endpoint for Claude|copy|http://localhost:3001/mcp",
                        "FS-UAE debugger (patched build)|open|http://localhost:8765/",
                    ],
                },
            },
            "amigaos4": {
                "enabled": True,
                "title": "AmigaOS 4.1",
                "subtitle": "PowerPC  ·  Sam460ex  ·  QEMU",
                "accent": "#4fa8ff",
                "selector_label": "Game Launcher (DH1:launcher.list)",
                "plain_label": "Workbench desktop",
                "emulator_fullscreen": False,
                "boot_to_selector": "default",
                "cwd": "",
                "paths": {
                    "amiga_mcp": "{projects}/amiga_mcp",
                    "start_script": "{amiga_mcp}/scripts/start-qemu-os4.sh",
                    "os4_dir": "~/AmigaOS4",
                    "dev_hdf": "{os4_dir}/amigaos4-dev.hdf",
                    "xdftool": _which("xdftool"),
                },
                "selector_command": "{start_script}",
                "plain_command": "{start_script}",
                "prepare_selector": ["{helper} hdf-flag off {dev_hdf} launcher.skip --xdftool {xdftool}"],
                "prepare_plain": ["{helper} hdf-flag on {dev_hdf} launcher.skip --xdftool {xdftool}"],
                "env": {"OS4_DIR": "{os4_dir}"},
                "env_fullscreen": {"DISPLAY_ARG": qemu_display},
                "process_match": "qemu-system-ppc",
                "workbench": {
                    "url": "http://localhost:3000/",
                    "start": "{amiga_mcp}/scripts/start.sh os4",
                    "links": [
                        "DevBench web UI|open|http://localhost:3000/",
                        "MCP endpoint for Claude|copy|http://localhost:3000/mcp",
                        "QEMU monitor (HMP)|copy|nc 127.0.0.1 2348",
                    ],
                },
            },
            "atari": {
                "enabled": True,
                "title": "Atari ST · Falcon",
                "subtitle": "68000 / 68030 / 68060  ·  EmuTOS  ·  Hatari",
                "accent": "#ff4f6d",
                "selector_label": "ST Launcher (switches ST / Falcon)",
                "plain_label": "GEM desktop (C: = games drive)",
                "emulator_fullscreen": False,
                "boot_to_selector": "default",
                "cwd": "",
                "paths": {
                    "atari_root": "{projects}/atari_st_games",
                    "hatari_root": "{projects}/hatari_augmented",
                    "hatari": hatari,
                    "tos": "{hatari_root}/roms/emutos/emutos-1024k-1.4/etos1024k.img",
                    "drive": "{atari_root}/st_launcher/build/drive",
                    "machine": "ste",
                    "gui_python": "{python}",
                },
                "selector_command": "{python} {atari_root}/st_launcher/make_drive.py --no-build --run "
                                    "--machine {machine} ?fullscreen:--hatari-arg=--fullscreen",
                "plain_command": "{hatari} --agent-port 7777 --agent-rom-dir {hatari_root}/roms "
                                 "--tos {tos} --confirm-quit off --machine ste --memsize 4 "
                                 "--monitor rgb --dsp none --ttram 0 --natfeats on "
                                 "--harddrive {drive} ?fullscreen:--fullscreen",
                "prepare_selector": [],
                "prepare_plain": [],
                "env": {"HATARI": "{hatari}"},
                "env_fullscreen": {},
                "process_match": "{hatari}",
                "workbench": {
                    "url": "http://localhost:7777/",
                    "start": "",
                    "links": [
                        "Hatari debugger GUI|run|{gui_python} {hatari_root}/tools/agent/hatari_gui.py",
                        "Agent API (JSON)|open|http://localhost:7777/",
                    ],
                },
            },
            "3do": {
                "enabled": True,
                "title": "3DO",
                "subtitle": "ARM60  ·  Opera core  ·  tdo",
                "accent": "#ffd23f",
                "selector_label": "Arcade disc (every game)",
                "plain_label": "Single disc: {game}",
                "emulator_fullscreen": False,
                "boot_to_selector": "default",
                "cwd": "{root}",
                "paths": {
                    "root": "{projects}/3do_dev",
                    "tdo": "{root}/.venv/bin/tdo" if not WINDOWS else "{root}/.venv/Scripts/tdo.exe",
                    "bios": "panafz10.bin",
                    "scale": "3",
                    "arcade": "{root}/projects/arcade/build/arcade.iso",
                    "game": "{root}/projects/planet_chomp/build/planet_chomp.iso",
                },
                "selector_command": "{tdo} --bios {bios} run --scale {scale} ?fullscreen:--fullscreen {arcade}",
                "plain_command": "{tdo} --bios {bios} run --scale {scale} ?fullscreen:--fullscreen {game}",
                "prepare_selector": [],
                "prepare_plain": [],
                "env": {},
                "env_fullscreen": {},
                "process_match": "{tdo} --bios",
                "workbench": {
                    "url": "http://localhost:3330/",
                    "start": "{tdo} devbench --port 3330",
                    "links": [
                        "3DO DevBench web UI|open|http://localhost:3330/",
                        "MCP server for Claude (stdio)|copy|{tdo} mcp",
                    ],
                },
            },
        },
    }


LEGACY_ORDER = ["amiga68k", "amigaos4", "atari", "3do"]
