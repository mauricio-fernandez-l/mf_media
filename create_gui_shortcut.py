from pathlib import Path
import subprocess


PROJECT_ROOT = Path(__file__).resolve().parent
DESKTOP = Path.home() / "Desktop"
SHORTCUT_PATH = DESKTOP / "MF Media.lnk"
TARGET = PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe"
WORKDIR = PROJECT_ROOT
ARGUMENTS = str(PROJECT_ROOT / "run_gui.py")
ICON_PATH = PROJECT_ROOT / "mf_media" / "assets" / "icon.ico"


def create_shortcut() -> None:
    icon_line = ""
    if ICON_PATH.exists():
        icon_line = f"$shortcut.IconLocation = '{ICON_PATH},0'\n"
    else:
        print(
            "Warning: icon.ico not found in mf_media/assets — run generate_icon_asset.py first."
        )
    command = rf"""
$shell = New-Object -COM WScript.Shell
$shortcut = $shell.CreateShortcut('{SHORTCUT_PATH}')
$shortcut.TargetPath = '{TARGET}'
$shortcut.WorkingDirectory = '{WORKDIR}'
$shortcut.Arguments = '{ARGUMENTS}'
{icon_line}$shortcut.Save()
"""
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            command,
        ],
        check=True,
    )


def main() -> None:
    create_shortcut()


if __name__ == "__main__":
    main()
