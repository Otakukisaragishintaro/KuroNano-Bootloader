#!/usr/bin/env python3
"""Chinese-language Windows GUI for the KuroNano combined UF2 packager."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from build_combined_uf2 import UF2Error, build_combined

APP_TITLE = "KuroNano UF2 联合打包器"
APP_FILTERS = [("UF2 固件", "*.uf2"), ("所有文件", "*.*")]
POLL_MS = 120


class PackagerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("720x430")
        self.root.minsize(640, 390)
        self.app_path = tk.StringVar()
        self.boot_path = tk.StringVar()
        self.output_path = tk.StringVar(value=str(Path.cwd() / "KuroNano_FULL.uf2"))
        self.status = tk.StringVar(value="请选择 APP UF2 和 Bootloader UF2 文件。")
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.busy = False
        self._build_ui()
        self.root.after(POLL_MS, self._poll_events)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="KuroNano UF2 联合打包器",
                  font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="将 APP-only UF2 与 Bootloader-only UF2 合并为一个可刷写的 FULL UF2。",
        ).pack(anchor="w", pady=(4, 16))

        self._file_row(outer, "APP 固件（APP-only）", self.app_path, self._browse_app)
        self._file_row(outer, "Bootloader 固件（BL-only）", self.boot_path, self._browse_boot)
        self._file_row(outer, "输出文件（FULL UF2）", self.output_path, self._browse_output)

        ttk.Separator(outer).pack(fill="x", pady=14)
        actions = ttk.Frame(outer)
        actions.pack(fill="x")
        self.pack_button = ttk.Button(actions, text="开始打包", command=self._start)
        self.pack_button.pack(side="left")
        ttk.Button(actions, text="打开输出目录", command=self._open_output_dir).pack(
            side="left", padx=(8, 0)
        )
        ttk.Label(outer, textvariable=self.status, wraplength=670).pack(
            anchor="w", pady=(14, 4)
        )
        ttk.Label(
            outer,
            text="安全校验：Family ID、UF2 完整性、地址范围、Bootloader UICR 与 staging 冲突。"
                 "本工具只生成文件，不会连接或刷写设备。",
            foreground="#555555", wraplength=670,
        ).pack(anchor="w", pady=(8, 0))

    def _file_row(self, parent: ttk.Frame, label: str, variable: tk.StringVar, command) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=5)
        ttk.Label(row, text=label, width=24).pack(side="left")
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(row, text="浏览…", command=command, width=9).pack(side="right")

    def _choose_file(self, title: str) -> str:
        return filedialog.askopenfilename(
            parent=self.root, title=title, filetypes=APP_FILTERS
        )

    def _browse_app(self) -> None:
        value = self._choose_file("选择 APP-only UF2")
        if value:
            self.app_path.set(value)
            if self.output_path.get().strip() == str(Path.cwd() / "KuroNano_FULL.uf2"):
                self.output_path.set(str(Path(value).resolve().parent / "KuroNano_FULL.uf2"))

    def _browse_boot(self) -> None:
        value = self._choose_file("选择 Bootloader-only UF2")
        if value:
            self.boot_path.set(value)

    def _browse_output(self) -> None:
        value = filedialog.asksaveasfilename(
            parent=self.root, title="保存联合 UF2", defaultextension=".uf2",
            initialfile="KuroNano_FULL.uf2", filetypes=APP_FILTERS,
        )
        if value:
            self.output_path.set(value)

    def _start(self) -> None:
        if self.busy:
            return
        app = Path(self.app_path.get().strip())
        boot = Path(self.boot_path.get().strip())
        output = Path(self.output_path.get().strip())
        if not app.is_file() or not boot.is_file():
            messagebox.showerror("文件未选择", "请先选择有效的 APP UF2 和 Bootloader UF2。", parent=self.root)
            return
        if output.suffix.lower() != ".uf2":
            messagebox.showerror("输出格式错误", "输出文件扩展名必须为 .uf2。", parent=self.root)
            return
        try:
            resolved_output = output.resolve()
            if resolved_output in (app.resolve(), boot.resolve()):
                messagebox.showerror("输出路径冲突", "输出文件不能覆盖输入固件。", parent=self.root)
                return
        except OSError as exc:
            messagebox.showerror("路径错误", str(exc), parent=self.root)
            return

        self.busy = True
        self.pack_button.configure(state="disabled")
        self.status.set("正在校验并合并 UF2，请稍候…")
        threading.Thread(
            target=self._pack_worker, args=(app, boot, output), daemon=True
        ).start()

    def _pack_worker(self, app: Path, boot: Path, output: Path) -> None:
        try:
            count = build_combined(app, boot, output)
            self.events.put(("success", (output, count, output.stat().st_size)))
        except (OSError, UF2Error, ValueError) as exc:
            self.events.put(("error", str(exc)))
        except Exception as exc:
            self.events.put(("error", f"未预期的错误：{exc}"))

    def _poll_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                self.busy = False
                self.pack_button.configure(state="normal")
                if kind == "success":
                    output, count, size = payload
                    self.status.set(f"打包成功：{output}（{count} 个 UF2 数据块，{size:,} 字节）")
                    messagebox.showinfo(
                        "打包完成",
                        f"联合 UF2 已生成：\n{output}\n\n数据块：{count}\n文件大小：{size:,} 字节",
                        parent=self.root,
                    )
                else:
                    self.status.set("打包失败，请检查输入文件和错误信息。")
                    messagebox.showerror("打包失败", str(payload), parent=self.root)
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._poll_events)

    def _open_output_dir(self) -> None:
        path = Path(self.output_path.get().strip()).expanduser()
        folder = path if path.is_dir() else path.parent
        if folder.exists():
            import os
            os.startfile(str(folder))  # Windows packaged target
        else:
            messagebox.showwarning("目录不存在", "输出目录尚不存在。", parent=self.root)


def main() -> None:
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("vista")
    except tk.TclError:
        pass
    PackagerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
