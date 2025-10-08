import os
import subprocess
import sys
from pathlib import Path
from typing import Optional


def open_in_file_browser(path: Optional[str]) -> bool:
    """Open the given path in the user's file browser.

    Returns True on best-effort success, False otherwise.
    """

    if not path:
        return False

    target = Path(path).resolve()
    if not target.exists():
        return False

    try:
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", str(target)], check=False)
        else:
            subprocess.run(["xdg-open", str(target)], check=False)
    except Exception:
        return False

    return True


__all__ = ["open_in_file_browser"]
