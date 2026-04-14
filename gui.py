import os
import sys
import time
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import csv
import io

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

try:
    from generate_data import generate_csv as _gen_csv, RECORD_SIZE as BIN_RECORD_SIZE
    HAS_GENERATOR = True
except ImportError:
    HAS_GENERATOR = False
    BIN_RECORD_SIZE = 52

try:
    from external_sort import external_sort as _py_sort
    HAS_PY_SORT = True
except ImportError:
    HAS_PY_SORT = False

try:
    from external_sort_bin import external_sort_bin as _bin_sort, preview_bin, unpack
    HAS_BIN_SORT = True
except ImportError:
    HAS_BIN_SORT = False

CPP_BIN = os.path.join(SCRIPT_DIR, "external_sort_cpp")
HAS_CPP_SORT = os.path.isfile(CPP_BIN) and os.access(CPP_BIN, os.X_OK)

BG       = "#0f1117"
PANEL    = "#1a1d27"
ACCENT   = "#4f8ef7"
ACCENT2  = "#7c5cfc"
TEXT     = "#e8eaf0"
SUBTEXT  = "#8b8fa8"
SUCCESS  = "#34c77b"
WARNING  = "#f7a94f"
ERROR    = "#f75c5c"
BORDER   = "#2a2d3e"

FONT_MONO = ("Courier New", 10)
FONT_UI   = ("Segoe UI", 10)
FONT_HEAD = ("Segoe UI", 13, "bold")
FONT_SUB  = ("Segoe UI", 9)


class ExternalSortGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("External Sort — Control Panel")
        self.configure(bg=BG)
        self.resizable(True, True)
        self.minsize(900, 680)

        self._selected_file  = tk.StringVar(value="")
        self._output_file    = tk.StringVar(value=os.path.join(SCRIPT_DIR, "sorted.txt"))
        self._sort_key       = tk.StringVar(value="0")
        self._backend        = tk.StringVar(value="python")
        self._reverse        = tk.BooleanVar(value=False)
        self._gen_size       = tk.DoubleVar(value=1.1)
        self._preview_lines  = tk.IntVar(value=10)
        self._file_mode      = tk.StringVar(value='csv') 
        self._bin_file       = tk.StringVar(value="")
        self._headers        = []
        self._running        = False

        self._build_ui()
        self._log("External Sort GUI ready.", color=SUCCESS)
        if not HAS_GENERATOR: self._log("⚠  generate_data.py not found — generator disabled.", color=WARNING)
        if not HAS_PY_SORT:   self._log("⚠  external_sort.py not found — Python sort disabled.", color=WARNING)
        if not HAS_CPP_SORT:  self._log(f"⚠  C++ binary not found at {CPP_BIN} — C++ sort disabled.", color=WARNING)
        if not HAS_BIN_SORT:  self._log("⚠  external_sort_bin.py not found — binary sort disabled.", color=WARNING)

    def _build_ui(self):
        bar = tk.Frame(self, bg=ACCENT2, height=4)
        bar.pack(fill="x")

        hdr = tk.Frame(self, bg=BG, pady=14)
        hdr.pack(fill="x", padx=24)
        tk.Label(hdr, text="⟨ External Sort ⟩", font=("Consolas", 18, "bold"),
                 bg=BG, fg=ACCENT).pack(side="left")
        tk.Label(hdr, text="  1 GB+ CSV • Python & C++ backends",
                 font=FONT_SUB, bg=BG, fg=SUBTEXT).pack(side="left", pady=4)

        # Main layout
        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=2)
        main.rowconfigure(0, weight=1)

        left  = tk.Frame(main, bg=BG)
        right = tk.Frame(main, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=0, column=1, sticky="nsew")

        self._build_left(left)
        self._build_right(right)

    def _card(self, parent, title):
        frame = tk.LabelFrame(parent, text=f"  {title}  ",
                              font=("Segoe UI", 9, "bold"),
                              bg=PANEL, fg=SUBTEXT,
                              bd=1, relief="flat",
                              highlightbackground=BORDER,
                              highlightthickness=1,
                              padx=12, pady=10)
        frame.pack(fill="x", pady=6)
        return frame

    def _build_left(self, parent):
        g = self._card(parent, "① Generate Data")
        tk.Label(g, text="Target size (GB):", bg=PANEL, fg=TEXT, font=FONT_UI).grid(
            row=0, column=0, sticky="w", pady=2)
        ttk.Spinbox(g, from_=0.1, to=5.0, increment=0.1,
                    textvariable=self._gen_size, width=8,
                    font=FONT_UI).grid(row=0, column=1, sticky="w", padx=8)
        tk.Label(g, text="Generate:", bg=PANEL, fg=TEXT, font=FONT_UI).grid(row=1, column=0, sticky="w", pady=(6,0))
        tk.Radiobutton(g, text="CSV + BIN", variable=self._file_mode, value="both",
                       bg=PANEL, fg=TEXT, selectcolor=BG, activebackground=PANEL, font=FONT_UI).grid(row=1, column=1, padx=4, pady=(6,0))
        tk.Radiobutton(g, text="CSV only", variable=self._file_mode, value="csv",
                       bg=PANEL, fg=TEXT, selectcolor=BG, activebackground=PANEL, font=FONT_UI).grid(row=2, column=0, padx=4)
        tk.Radiobutton(g, text="BIN only", variable=self._file_mode, value="bin",
                       bg=PANEL, fg=TEXT, selectcolor=BG, activebackground=PANEL, font=FONT_UI).grid(row=2, column=1, padx=4)
        tk.Button(g, text="▶ Generate data",
                  command=self._on_generate,
                  bg=ACCENT2, fg="white", font=FONT_UI,
                  activebackground="#5a3fcc", relief="flat",
                  cursor="hand2", padx=10, pady=4).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        f = self._card(parent, "② Select Input File")
        tk.Label(f, text="file:", bg=PANEL, fg=TEXT, font=FONT_UI).pack(anchor="w")
        row = tk.Frame(f, bg=PANEL)
        row.pack(fill="x", pady=4)
        tk.Entry(row, textvariable=self._selected_file,
                 bg=BG, fg=TEXT, insertbackground=TEXT,
                 relief="flat", font=FONT_MONO, width=28).pack(side="left", fill="x", expand=True)
        tk.Button(row, text="…", command=self._browse_input,
                  bg=BORDER, fg=TEXT, font=FONT_UI,
                  relief="flat", cursor="hand2", padx=6).pack(side="left", padx=(4, 0))

        tk.Label(f, text="Output file:", bg=PANEL, fg=TEXT, font=FONT_UI).pack(anchor="w", pady=(6,0))
        row2 = tk.Frame(f, bg=PANEL)
        row2.pack(fill="x", pady=4)
        tk.Entry(row2, textvariable=self._output_file,
                 bg=BG, fg=TEXT, insertbackground=TEXT,
                 relief="flat", font=FONT_MONO, width=28).pack(side="left", fill="x", expand=True)
        tk.Button(row2, text="…", command=self._browse_output,
                  bg=BORDER, fg=TEXT, font=FONT_UI,
                  relief="flat", cursor="hand2", padx=6).pack(side="left", padx=(4, 0))

        s = self._card(parent, "③ Sort Options")
        tk.Label(s, text="Backend:", bg=PANEL, fg=TEXT, font=FONT_UI).grid(row=0, column=0, sticky="w")
        backends = []
        if HAS_PY_SORT: backends.append("python")
        if HAS_CPP_SORT: backends.append("c++")
        if not backends: backends = ["python"]
        for i, b in enumerate(backends):
            tk.Radiobutton(s, text=b.upper(), variable=self._backend, value=b,
                           bg=PANEL, fg=TEXT, selectcolor=BG,
                           activebackground=PANEL, font=FONT_UI).grid(
                row=0, column=i+1, padx=6)

        tk.Label(s, text="Sort key:", bg=PANEL, fg=TEXT, font=FONT_UI).grid(row=1, column=0, sticky="w", pady=4)
        self._key_combo = ttk.Combobox(s, textvariable=self._sort_key, width=14, font=FONT_UI)
        self._key_combo['values'] = ["0", "1", "2", "3", "4", "5"]
        self._key_combo.grid(row=1, column=1, columnspan=2, sticky="w", padx=6)

        tk.Checkbutton(s, text="Descending order", variable=self._reverse,
                       bg=PANEL, fg=TEXT, selectcolor=BG,
                       activebackground=PANEL, font=FONT_UI).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=4)

        tk.Button(s, text="▶  Run Sort",
                  command=self._on_sort,
                  bg=ACCENT, fg="white", font=("Segoe UI", 11, "bold"),
                  activebackground="#3a6fd8", relief="flat",
                  cursor="hand2", padx=10, pady=6).grid(
            row=3, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        v = self._card(parent, "④ Verify Output")
        tk.Label(v, text="Lines to preview:", bg=PANEL, fg=TEXT, font=FONT_UI).grid(row=0, column=0, sticky="w")
        ttk.Spinbox(v, from_=5, to=100, textvariable=self._preview_lines,
                    width=6, font=FONT_UI).grid(row=0, column=1, sticky="w", padx=6)
        tk.Button(v, text="▶ Show First Lines", command=lambda: self._on_preview("first"),
                  bg="#1e3a2a", fg=SUCCESS, font=FONT_UI,
                  relief="flat", cursor="hand2", padx=8, pady=3).grid(
            row=1, column=0, sticky="ew", pady=4)
        tk.Button(v, text="▶ Show Last Lines", command=lambda: self._on_preview("last"),
                  bg="#1e3a2a", fg=SUCCESS, font=FONT_UI,
                  relief="flat", cursor="hand2", padx=8, pady=3).grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=4)
        tk.Button(v, text="✓ Check Sort Order", command=self._on_verify,
                  bg="#3a2a1e", fg=WARNING, font=FONT_UI,
                  relief="flat", cursor="hand2", padx=8, pady=3).grid(
            row=2, column=0, columnspan=2, sticky="ew")

    def _build_right(self, parent):
        lf = tk.LabelFrame(parent, text="  Console Output  ",
                            font=("Segoe UI", 9, "bold"),
                            bg=PANEL, fg=SUBTEXT,
                            bd=1, relief="flat",
                            highlightbackground=BORDER,
                            highlightthickness=1,
                            padx=8, pady=8)
        lf.pack(fill="both", expand=True, pady=6)

        self._log_text = scrolledtext.ScrolledText(
            lf, bg=BG, fg=TEXT, font=FONT_MONO,
            relief="flat", bd=0,
            state="disabled", wrap="word")
        self._log_text.pack(fill="both", expand=True)

        self._log_text.tag_configure("green",  foreground=SUCCESS)
        self._log_text.tag_configure("yellow", foreground=WARNING)
        self._log_text.tag_configure("red",    foreground=ERROR)
        self._log_text.tag_configure("blue",   foreground=ACCENT)
        self._log_text.tag_configure("dim",    foreground=SUBTEXT)

        tk.Button(parent, text="Clear console", command=self._clear_log,
                  bg=BORDER, fg=SUBTEXT, font=FONT_SUB,
                  relief="flat", cursor="hand2").pack(anchor="e", pady=(0, 4))

    def _log(self, msg: str, color: str = None):
        self._log_text.configure(state="normal")
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {msg}\n"
        tag = None
        if color == SUCCESS: tag = "green"
        elif color == WARNING: tag = "yellow"
        elif color == ERROR: tag = "red"
        elif color == ACCENT: tag = "blue"
        else: tag = "dim" if msg.startswith("  ") else None

        if tag:
            self._log_text.insert("end", line, tag)
        else:
            self._log_text.insert("end", line)
        self._log_text.see("end")
        self._log_text.configure(state="disabled")

    def _clear_log(self):
        self._log_text.configure(state="normal")
        self._log_text.delete("1.0", "end")
        self._log_text.configure(state="disabled")

    def _browse_input(self):
        path = filedialog.askopenfilename(
            title="Select CSV file",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=SCRIPT_DIR)
        if path:
            self._selected_file.set(path)
            self._load_headers(path)
            bin_path = path.replace(".csv", ".bin")
            if os.path.exists(bin_path):
                self._bin_file.set(bin_path)
                self._log(f"Auto-detected BIN: {bin_path}", color=ACCENT)

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Output file",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=SCRIPT_DIR)
        if path:
            self._output_file.set(path)

    def _browse_bin(self):
        path = filedialog.askopenfilename(
            title="Select BIN file",
            filetypes=[("Binary files", "*.bin"), ("All files", "*.*")],
            initialdir=SCRIPT_DIR)
        if path:
            self._bin_file.set(path)
            self._log(f"BIN file selected: {path}", color=ACCENT)

    def _load_headers(self, path: str):
        try:
            with open(path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f)
                self._headers = next(reader)
            combo_vals = [f"{i}: {h}" for i, h in enumerate(self._headers)]
            self._key_combo['values'] = combo_vals + [str(i) for i in range(len(self._headers))]
            self._sort_key.set(combo_vals[0] if combo_vals else "0")
            self._log(f"Loaded headers: {self._headers}", color=ACCENT)
        except Exception as e:
            self._log(f"Could not read headers: {e}", color=WARNING)

    def _resolve_sort_key(self) -> str:
        """Convert '0: id' style to just '0'."""
        val = self._sort_key.get().strip()
        if ": " in val:
            return val.split(":")[0].strip()
        return val

    def _on_generate(self):
        if self._running:
            messagebox.showwarning("Busy", "Another operation is running."); return
        if not HAS_GENERATOR:
            messagebox.showerror("Missing", "generate_data.py not found."); return

        out = os.path.join(SCRIPT_DIR, "data.csv")
        size = self._gen_size.get()
        self._log(f"Starting generation: {out}  ({size} GB)...", color=ACCENT)
        self._run_in_thread(self._do_generate, out, size)

    def _do_generate(self, out, size):
        try:
            import generate_data
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                generate_data.generate_csv(out, size)
            for line in buf.getvalue().splitlines():
                self.after(0, self._log, line)
            bin_out = out.replace(".csv", ".bin")
            self.after(0, self._log, f"✓ Generated: {out}", SUCCESS)
            if os.path.exists(bin_out):
                self.after(0, self._log, f"✓ Binary   : {bin_out}", SUCCESS)
                self.after(0, self._bin_file.set, bin_out)
            self.after(0, self._selected_file.set, out)
            self.after(0, self._load_headers, out)
        except Exception as e:
            self.after(0, self._log, f"Generation error: {e}", ERROR)
        finally:
            self._running = False

    def _on_sort(self):
        if self._running:
            messagebox.showwarning("Busy", "Another operation is running."); return

        inp = self._selected_file.get().strip()
        if not inp or not os.path.exists(inp):
            messagebox.showerror("No file", "Please select a valid input CSV file."); return

        out  = self._output_file.get().strip() or os.path.join(SCRIPT_DIR, "sorted.txt")
        key  = self._resolve_sort_key()
        rev  = self._reverse.get()
        back = self._backend.get()

        self._log(f"Starting sort: backend={back}  key={key}  reverse={rev}", color=ACCENT)
        self._log(f"  Input : {inp}")
        self._log(f"  Output: {out}")
        self._run_in_thread(self._do_sort, inp, out, key, rev, back)

    def _do_sort(self, inp, out, key, rev, back):
        try:
            import io, contextlib
            buf = io.StringIO()

            if back == "c++":
                if not HAS_CPP_SORT:
                    self.after(0, self._log, "C++ binary not found.", ERROR)
                    return
                cmd = [CPP_BIN, inp, out, "-k", key]
                if rev: cmd.append("-r")
                self.after(0, self._log, f"Running: {' '.join(cmd)}")
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True)
                for line in proc.stdout:
                    self.after(0, self._log, line.rstrip())
                proc.wait()
                if proc.returncode == 0:
                    self.after(0, self._log, "✓ C++ sort complete.", SUCCESS)
                else:
                    self.after(0, self._log, f"C++ sort exited with code {proc.returncode}", ERROR)

            elif back == "binary":
                if not HAS_BIN_SORT:
                    self.after(0, self._log, "external_sort_bin.py not found.", ERROR)
                    return
                bin_inp = self._bin_file.get().strip()
                if not bin_inp or not os.path.exists(bin_inp):
                    self.after(0, self._log, "BIN file not found. Generate or select it first.", ERROR)
                    return
                bin_out = out.replace(".txt", ".bin").replace(".csv", ".bin")
                if not bin_out.endswith(".bin"):
                    bin_out += ".bin"
                self.after(0, self._log, f"BIN sort: {bin_inp} → {bin_out}")
                from external_sort_bin import external_sort_bin
                with contextlib.redirect_stdout(buf):
                    stats = external_sort_bin(bin_inp, bin_out, key, rev)
                for line in buf.getvalue().splitlines():
                    self.after(0, self._log, line)
                self.after(0, self._log,
                    f"✓ BIN sort done  Split:{stats['split_time_s']}s  "
                    f"Merge:{stats['merge_time_s']}s  Total:{stats['total_time_s']}s", SUCCESS)
                self.after(0, self._output_file.set, bin_out)

            else: 
                if not HAS_PY_SORT:
                    self.after(0, self._log, "external_sort.py not found.", ERROR)
                    return
                from external_sort import external_sort
                with contextlib.redirect_stdout(buf):
                    stats = external_sort(inp, out, key, rev)
                for line in buf.getvalue().splitlines():
                    self.after(0, self._log, line)
                self.after(0, self._log,
                    f"✓ Sort complete  Split:{stats['split_time_s']}s  "
                    f"Merge:{stats['merge_time_s']}s  Total:{stats['total_time_s']}s", SUCCESS)
        except Exception as e:
            self.after(0, self._log, f"Sort error: {e}", ERROR)
        finally:
            self._running = False

    def _on_preview(self, position: str):
        out = self._output_file.get().strip()
        if not out or not os.path.exists(out):
            messagebox.showerror("No file", f"Output file not found:\n{out}"); return
        n = self._preview_lines.get()
        self._log(f"Preview: {position} {n} lines of {os.path.basename(out)}", color=ACCENT)
        try:
            with open(out, 'r', encoding='utf-8') as f:
                all_lines = f.readlines()
            header = all_lines[0].rstrip() if all_lines else ""
            self._log(f"  HDR: {header}", color=ACCENT)
            if position == "first":
                lines = all_lines[1:n+1]
            else:
                lines = all_lines[max(1, len(all_lines)-n):]
            for l in lines:
                self._log(f"       {l.rstrip()}")
            self._log(f"  Total lines (incl. header): {len(all_lines):,}", color=SUCCESS)
        except Exception as e:
            self._log(f"Preview error: {e}", color=ERROR)

    def _on_verify(self):
        out = self._output_file.get().strip()
        if not out or not os.path.exists(out):
            messagebox.showerror("No file", f"Output file not found:\n{out}"); return
        key = self._resolve_sort_key()
        rev = self._reverse.get()
        self._log(f"Verifying sort order: col={key}  reverse={rev}", color=ACCENT)
        self._run_in_thread(self._do_verify, out, key, rev)

    def _do_verify(self, out, key_str, rev):
        try:
            sort_col = int(key_str) if key_str.isdigit() else 0
            issues = 0
            prev_key = None
            row_count = 0

            def parse_key(row):
                val = row[sort_col] if sort_col < len(row) else ''
                try: return (0, float(val))
                except: return (1, val.lower())

            with open(out, 'r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f)
                headers = next(reader)
                for row in reader:
                    cur = parse_key(row)
                    if prev_key is not None:
                        bad = (cur < prev_key) if not rev else (cur > prev_key)
                        if bad:
                            issues += 1
                            if issues <= 5:
                                self.after(0, self._log,
                                    f"  ⚠ Order violation at row {row_count}: "
                                    f"{prev_key} → {cur}", WARNING)
                    prev_key = cur
                    row_count += 1

            msg = (f"✓ Sort order verified: {row_count:,} data rows, {issues} violations"
                   if issues == 0 else
                   f"⚠ {issues} order violations found in {row_count:,} rows")
            color = SUCCESS if issues == 0 else ERROR
            self.after(0, self._log, msg, color)
        except Exception as e:
            self.after(0, self._log, f"Verify error: {e}", ERROR)
        finally:
            self._running = False

    def _run_in_thread(self, fn, *args):
        self._running = True
        t = threading.Thread(target=fn, args=args, daemon=True)
        t.start()


if __name__ == "__main__":
    app = ExternalSortGUI()
    app.mainloop()
