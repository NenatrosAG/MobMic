"""
install_vbcable.py - 1-Click Installer Helper for VB-Audio Virtual Cable
Downloads and extracts VB-Audio Cable for using mobile mic in Discord/Zoom/Games.
"""

import os
import sys
import urllib.request
import zipfile
import ctypes

URL = "https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip"
TOOLS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "vbcable")
ZIP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "vbcable.zip")


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def download_and_extract():
    os.makedirs(os.path.dirname(ZIP_PATH), exist_ok=True)
    os.makedirs(TOOLS_DIR, exist_ok=True)

    installer_exe = os.path.join(TOOLS_DIR, "VBCABLE_Setup_x64.exe")

    if not os.path.exists(installer_exe):
        print(f"[INFO] Downloading VB-Audio Cable driver from:\n       {URL}")
        headers = {"User-Agent": "Mozilla/5.0"}
        req = urllib.request.Request(URL, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp, open(ZIP_PATH, "wb") as out_file:
            out_file.write(resp.read())
        print(f"[INFO] Download completed. Extracting to {TOOLS_DIR}...")
        with zipfile.ZipFile(ZIP_PATH, "r") as zip_ref:
            zip_ref.extractall(TOOLS_DIR)
        print("[INFO] Extraction complete.")
    else:
        print("[INFO] Installer files already extracted.")

    if not os.path.exists(installer_exe):
        installer_exe = os.path.join(TOOLS_DIR, "VBCABLE_Setup.exe")

    print(f"[INFO] Launching installer: {installer_exe}")
    print("[INFO] Click 'Install Driver' when prompted, then restart audio apps if needed.")

    # Run as administrator
    try:
        ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            installer_exe,
            None,
            TOOLS_DIR,
            1,  # SW_SHOWNORMAL
        )
    except Exception as e:
        print(f"[WARN] Could not auto-elevate: {e}")
        os.system(f'explorer "{TOOLS_DIR}"')


if __name__ == "__main__":
    download_and_extract()
