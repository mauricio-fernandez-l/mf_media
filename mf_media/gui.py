import io
import os
import queue
import sys
import threading
import time
import tkinter as tk
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
from pathlib import Path
from tkinter import TclError, filedialog, messagebox
from typing import Optional
import traceback
import logging
from importlib import resources

import customtkinter as ctk
from PIL import Image, ImageTk


from .compressor import Compressor
from .routines import reorganize
from .utils import open_in_file_browser
from . import setup_logging, __version__

# Set up logger for this module
logger = logging.getLogger("mf_media.gui")

ICON_RESOURCE_PACKAGE = "mf_media.assets"
ICON_PNG_RESOURCE = "icon.png"
ICON_ICO_RESOURCE = "icon.ico"


def _resource_context(resource_name: str):
    try:
        resource_root = resources.files(ICON_RESOURCE_PACKAGE)
        resource = resource_root / resource_name
        if not resource.is_file():
            raise FileNotFoundError(resource_name)
        return resources.as_file(resource)
    except AttributeError:  # Python < 3.9
        return resources.path(ICON_RESOURCE_PACKAGE, resource_name)


TIME_OPTIONS = [
    ("0 - Embedded metadata / file creation time", 0),
    ("1 - Date parsed from file name", 1),
    ("2 - OS creation time", 2),
    ("3 - OS modification time", 3),
]


ctk.set_appearance_mode("system")
ctk.set_default_color_theme("blue")


class QueueTextStream(io.TextIOBase):
    """Text stream that forwards writes to the GUI output queue."""

    def __init__(self, enqueue):
        super().__init__()
        self._enqueue = enqueue
        self._buffer = ""

    def writable(self) -> bool:
        return True

    def write(self, s: str) -> int:
        if not s:
            return 0
        self._buffer += s.replace("\r\n", "\n").replace("\r", "\n")
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            self._enqueue(("output", line + "\n"))
        return len(s)

    def flush(self) -> None:
        if self._buffer:
            self._enqueue(("output", self._buffer))
            self._buffer = ""


class QueueLoggingHandler(logging.Handler):
    """Logging handler that forwards records to the GUI output queue."""

    def __init__(self, enqueue):
        super().__init__(level=logging.INFO)
        self._enqueue = enqueue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
        except Exception:
            self.handleError(record)
            return
        self._enqueue(("output", message + "\n"))


class MfPicsGui(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"MF Media – Version {__version__}")
        self.geometry("720x520")
        self.minsize(640, 480)
        self._set_window_icon()

        # Set up logging for GUI
        setup_logging()

        default_folder = self._default_folder()
        self.folder_var = ctk.StringVar(value=default_folder)
        self.action_var = ctk.StringVar(value="reorganize")
        self.time_choice_var = ctk.IntVar(value=0)
        self.time_choice_display = ctk.StringVar(value=TIME_OPTIONS[0][0])
        self.copy_files_var = ctk.BooleanVar(value=False)
        self.merge_into_default_var = ctk.BooleanVar(value=False)
        self.status_var = ctk.StringVar(value="Idle")

        self._queue: queue.Queue = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        self._progress_total = 0
        self._progress_value = 0
        self._progress_start_time = None
        self._progress_label_var = ctk.StringVar(value="Progress: 0 / 0")
        self._start_label_var = ctk.StringVar(value="Start: --")
        self._eta_label_var = ctk.StringVar(value="ETA: --:--:--")

        self._build_ui()
        self._maximize_window()
        self._schedule_queue_poll()

        self.time_choice_var.trace_add("write", self._on_time_choice_changed)

    def _default_folder(self) -> str:
        pictures = os.path.join(os.path.expanduser("~"), "Pictures")
        if os.path.isdir(pictures):
            return pictures
        return os.getcwd()

    def _build_ui(self) -> None:
        # Folder selection
        folder_frame = ctk.CTkFrame(self, fg_color="transparent")
        folder_frame.pack(fill="x", padx=12, pady=(12, 8))

        ctk.CTkLabel(folder_frame, text="Folder:").pack(side="left", padx=(0, 8))

        entry = ctk.CTkEntry(folder_frame, textvariable=self.folder_var)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(folder_frame, text="Browse…", command=self._browse_folder).pack(
            side="left"
        )

        # Action and time selection container
        options_frame = ctk.CTkFrame(self, fg_color="transparent")
        options_frame.pack(fill="x", padx=12, pady=4)

        # Action selection
        action_frame = ctk.CTkFrame(options_frame)
        action_frame.pack(side="left", fill="both", padx=(0, 12))

        ctk.CTkLabel(
            action_frame,
            text="Action",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(12, 4))

        ctk.CTkRadioButton(
            action_frame,
            text="Reorganize media",
            value="reorganize",
            variable=self.action_var,
            command=self._update_time_choice_state,
        ).pack(anchor="w", padx=12, pady=4)

        ctk.CTkRadioButton(
            action_frame,
            text="Compress media",
            value="compress",
            variable=self.action_var,
            command=self._update_time_choice_state,
        ).pack(anchor="w", padx=12, pady=4)

        # Time choice
        time_frame = ctk.CTkFrame(options_frame)
        time_frame.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            time_frame,
            text="Reorganize time source",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(12, 4))

        option_texts = [text for text, _ in TIME_OPTIONS]
        self.time_choice_menu = ctk.CTkOptionMenu(
            time_frame,
            values=option_texts,
            variable=self.time_choice_display,
            command=self._on_time_choice_selected,
        )
        self.time_choice_menu.pack(fill="x", padx=12, pady=(0, 8))
        self.time_choice_menu.set(self.time_choice_display.get())

        self._copy_checkbox = ctk.CTkCheckBox(
            time_frame,
            text="Copy files instead of moving (keep originals)",
            variable=self.copy_files_var,
        )
        self._copy_checkbox.pack(anchor="w", padx=12, pady=(0, 4))

        self._merge_checkbox = ctk.CTkCheckBox(
            time_frame,
            text="Merge results into default folder (time choice ≠ 0)",
            variable=self.merge_into_default_var,
        )
        self._merge_checkbox.pack(anchor="w", padx=12, pady=(0, 8))

        # Controls
        controls_frame = ctk.CTkFrame(self, fg_color="transparent")
        controls_frame.pack(fill="x", padx=12, pady=8)

        self.run_button = ctk.CTkButton(
            controls_frame, text="Run", command=self._on_run_clicked
        )
        self.run_button.pack(side="left")

        ctk.CTkLabel(controls_frame, textvariable=self.status_var).pack(
            side="right", padx=(0, 8)
        )

        ctk.CTkButton(controls_frame, text="Quit", command=self.destroy).pack(
            side="right"
        )

        # Output area
        output_frame = ctk.CTkFrame(self)
        output_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        ctk.CTkLabel(
            output_frame,
            text="Output",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(12, 4))

        self.progress_bar = ctk.CTkProgressBar(output_frame)
        self.progress_bar.pack(fill="x", padx=12, pady=(0, 8))
        self.progress_bar.set(0)

        progress_meta_frame = ctk.CTkFrame(output_frame, fg_color="transparent")
        progress_meta_frame.pack(fill="x", padx=12, pady=(0, 8))
        progress_meta_frame.grid_columnconfigure((0, 1, 2), weight=1, uniform="meta")

        ctk.CTkLabel(
            progress_meta_frame,
            textvariable=self._progress_label_var,
            anchor="w",
        ).grid(row=0, column=0, padx=(0, 12), sticky="w")

        ctk.CTkLabel(
            progress_meta_frame,
            textvariable=self._start_label_var,
            anchor="center",
        ).grid(row=0, column=1, padx=12, sticky="ew")

        ctk.CTkLabel(
            progress_meta_frame,
            textvariable=self._eta_label_var,
            anchor="e",
        ).grid(row=0, column=2, padx=(12, 0), sticky="e")

        self.output = ctk.CTkTextbox(
            output_frame, wrap="word", activate_scrollbars=True
        )
        self.output.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.output.configure(state="disabled")

        self._reset_progress_display()
        self._update_time_choice_state()

    def _on_time_choice_selected(self, choice: Optional[str] = None) -> None:
        selected_text = choice or self.time_choice_display.get()
        self.time_choice_display.set(selected_text)
        for text, value in TIME_OPTIONS:
            if text == selected_text:
                self.time_choice_var.set(value)
                break

    def _set_window_icon(self) -> None:
        ico_path: Optional[Path] = None
        icon_image: Optional[tk.PhotoImage] = None
        try:
            with _resource_context(ICON_ICO_RESOURCE) as icon_path:
                ico_path = Path(icon_path)
                if sys.platform.startswith("win"):
                    try:
                        self.iconbitmap(default=str(ico_path))
                    except TclError:
                        pass
                try:
                    icon_image = tk.PhotoImage(file=str(ico_path))
                except TclError:
                    icon_image = None
        except (ModuleNotFoundError, FileNotFoundError):
            icon_image = None

        if icon_image is None:
            try:
                with _resource_context(ICON_PNG_RESOURCE) as png_path:
                    with Image.open(png_path) as img:
                        icon_image = ImageTk.PhotoImage(img.convert("RGBA"))
            except (ModuleNotFoundError, FileNotFoundError, OSError, TclError):
                return

        self.iconphoto(True, icon_image)
        self._icon_image = icon_image

    def _maximize_window(self) -> None:
        """Attempt to maximize the window across platforms."""
        try:
            self.state("zoomed")
        except tk.TclError:
            try:
                self.attributes("-zoomed", True)
            except tk.TclError:
                self.update_idletasks()
                width = self.winfo_screenwidth()
                height = self.winfo_screenheight()
                self.geometry(f"{width}x{height}+0+0")

    def _browse_folder(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.folder_var.get())
        if selected:
            self.folder_var.set(selected)

    def _update_time_choice_state(self) -> None:
        enabled = self.action_var.get() == "reorganize"
        self.time_choice_menu.configure(state="normal" if enabled else "disabled")
        checkbox_state = "normal" if enabled else "disabled"
        self._copy_checkbox.configure(state=checkbox_state)
        self._merge_checkbox.configure(state=checkbox_state)

    def _on_time_choice_changed(self, *_args) -> None:
        current_value = self.time_choice_var.get()
        for text, value in TIME_OPTIONS:
            if value == current_value:
                if self.time_choice_display.get() != text:
                    self.time_choice_display.set(text)
                if self.time_choice_menu.get() != text:
                    self.time_choice_menu.set(text)
                break
        if self.time_choice_var.get() == 0:
            self.merge_into_default_var.set(False)

    def _reset_progress_display(self) -> None:
        self._progress_total = 0
        self._progress_value = 0
        self.progress_bar.set(0)
        self._progress_label_var.set("Progress: 0 / 0")
        self._progress_start_time = None
        self._start_label_var.set("Start: --")
        self._eta_label_var.set("ETA: --:--:--")

    def _progress_factory(self, total: int):
        class _GuiProgress:
            def __init__(self, enqueue, total_count):
                self._enqueue = enqueue
                self._closed = False
                self._enqueue(
                    (
                        "progress-init",
                        {
                            "total": total_count,
                            "started_at": time.time(),
                        },
                    )
                )

            def update(self, increment=1):
                self._enqueue(
                    (
                        "progress-step",
                        {
                            "increment": increment if increment else 1,
                            "timestamp": time.time(),
                        },
                    )
                )

            def close(self):
                if not self._closed:
                    self._enqueue(("progress-finish", {"timestamp": time.time()}))
                    self._closed = True

        return _GuiProgress(self._queue.put, total)

    def _on_run_clicked(self) -> None:
        if self._worker and self._worker.is_alive():
            messagebox.showinfo("Busy", "Please wait for the current task to finish.")
            return

        folder = self.folder_var.get().strip()
        if not folder:
            messagebox.showerror("Missing folder", "Please select a folder to process.")
            return
        if not os.path.isdir(folder):
            messagebox.showerror(
                "Invalid folder", f"The folder '{folder}' could not be found."
            )
            return

        action = self.action_var.get()
        if action not in {"reorganize", "compress"}:
            messagebox.showerror("No action", "Please choose an action to perform.")
            return

        self._reset_progress_display()
        self._append_output(f"\n=== Starting {action} for '{folder}' ===\n")
        self.status_var.set("Running…")
        self.run_button.configure(state="disabled")

        def task() -> None:
            stream = QueueTextStream(self._queue.put)
            try:
                with redirect_stdout(stream), redirect_stderr(stream):
                    self._run_action(action, folder)
            except Exception:
                stream.write("\nAn unexpected error occurred.\n")
                traceback.print_exc(file=stream)
            finally:
                stream.flush()
                self._queue.put(("done", None))

        self._worker = threading.Thread(target=task, daemon=True)
        self._worker.start()

    def _run_action(self, action: str, folder: str) -> None:
        handler = QueueLoggingHandler(self._queue.put)
        handler.setFormatter(logging.Formatter("%(message)s"))

        logger_names = [
            "mf_media",
            "mf_media.gui",
            "mf_media.routines",
            "mf_media.compressor",
        ]

        original_states = {}
        for name in logger_names:
            log = logging.getLogger(name)
            original_states[name] = {
                "handlers": log.handlers[:],
                "level": log.level,
                "propagate": log.propagate,
            }
            log.handlers = []
            log.addHandler(handler)
            if log.level == logging.NOTSET or log.level > logging.INFO:
                log.setLevel(logging.INFO)
            log.propagate = False

        try:
            if action == "reorganize":
                choice = self.time_choice_var.get()
                reorganized_path = reorganize(
                    folder,
                    choice,
                    merge_into_default=self.merge_into_default_var.get(),
                    copy_files=self.copy_files_var.get(),
                    progress_factory=self._progress_factory,
                )
                if reorganized_path:
                    logger.info(f"Opening: {reorganized_path}")
                    if not open_in_file_browser(reorganized_path):
                        logger.warning(
                            "Unable to open the reorganized folder automatically."
                        )
                else:
                    logger.warning("No reorganized folder to open.")
            else:
                compressor = Compressor()
                compressor.compress_folder(folder)
        finally:
            for name, state in original_states.items():
                log = logging.getLogger(name)
                log.handlers = state["handlers"]
                log.setLevel(state["level"])
                log.propagate = state["propagate"]
            handler.close()

    def _schedule_queue_poll(self) -> None:
        self.after(200, self._process_queue)

    def _process_queue(self) -> None:
        while not self._queue.empty():
            message_type, payload = self._queue.get()
            if message_type == "output" and payload:
                self._append_output(payload)
            elif message_type == "progress-init":
                if isinstance(payload, dict):
                    total = int(payload.get("total", 0))
                    started_at = payload.get("started_at")
                else:
                    total = int(payload) if payload else 0
                    started_at = time.time()
                self._progress_total = total
                self._progress_value = 0
                self.progress_bar.set(0)
                self._progress_label_var.set(f"Progress: 0 / {total}")
                self._progress_start_time = started_at
                if started_at:
                    start_str = datetime.fromtimestamp(started_at).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                    self._start_label_var.set(f"Start: {start_str}")
                else:
                    self._start_label_var.set("Start: --")
                self._eta_label_var.set("ETA: --:--:--")
            elif message_type == "progress-step":
                if isinstance(payload, dict):
                    increment = int(payload.get("increment", 1))
                    timestamp = payload.get("timestamp", time.time())
                else:
                    increment = int(payload) if payload else 1
                    timestamp = time.time()
                self._progress_value += increment
                maximum = max(self._progress_total, 1)
                clamped_value = min(self._progress_value, maximum)
                ratio = clamped_value / maximum if maximum else 0
                self.progress_bar.set(min(max(ratio, 0.0), 1.0))
                if self._progress_total == 0:
                    self._progress_label_var.set("Progress: 0 / 0")
                else:
                    display_value = min(self._progress_value, self._progress_total)
                    self._progress_label_var.set(
                        f"Progress: {display_value} / {self._progress_total}"
                    )
                if (
                    self._progress_start_time
                    and self._progress_total > 0
                    and self._progress_value > 0
                ):
                    elapsed = timestamp - self._progress_start_time
                    remaining = (
                        elapsed
                        * (self._progress_total - self._progress_value)
                        / max(self._progress_value, 1)
                    )
                    if remaining < 0:
                        remaining = 0
                    hours, rem = divmod(int(remaining), 3600)
                    minutes, seconds = divmod(rem, 60)
                    self._eta_label_var.set(
                        f"ETA: {hours:02d}:{minutes:02d}:{seconds:02d}"
                    )
                else:
                    self._eta_label_var.set("ETA: --:--:--")
            elif message_type == "progress-finish":
                maximum = max(self._progress_total, 1)
                self.progress_bar.set(1.0 if self._progress_total > 0 else 0.0)
                if self._progress_total == 0:
                    self._progress_label_var.set("Progress: 0 / 0")
                else:
                    self._progress_label_var.set(
                        f"Progress: {self._progress_total} / {self._progress_total}"
                    )
                self._eta_label_var.set("ETA: 00:00:00")
            elif message_type == "done":
                self.status_var.set("Idle")
                self.run_button.configure(state="normal")
        self._schedule_queue_poll()

    def _append_output(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.insert("end", text)
        self.output.see("end")
        self.output.configure(state="disabled")


def main() -> None:
    app = MfPicsGui()
    app.mainloop()


__all__ = ["MfPicsGui", "main"]
