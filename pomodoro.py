import tkinter as tk
from tkinter import simpledialog, messagebox
import math
import threading
import time

try:
    import winsound
    HAS_SOUND = True
except ImportError:
    HAS_SOUND = False


# ── 主题色（浅色UI配色方案）────────────────────────────────
BG        = "#F7F2EC"   # 背景
PANEL     = "#EAE3DB"   # 辅助
CARD      = "#F1E8E0"   # 浅辅助
TXT       = "#6F655E"   # 文本
TXT_DIM   = "#A89E96"   # 弱化（介于文本与D9D2CC之间）
DIVIDER   = "#E5E0DA"   # 分割线/轮廓
PRIM      = "#C65A4A"   # 主色（专注）
WARM_MID  = "#9A8A80"   # 中性暖棕（短休息）
WARM_DEEP = "#6F655E"   # 深暖棕（长休息，同文本色）
BTN_HOVER = "#EAE3DB"

MODES = {
    "pomodoro":    {"label": "专注",   "minutes": 25, "color": PRIM},
    "short_break": {"label": "短休息", "minutes": 5,  "color": WARM_MID},
    "long_break":  {"label": "长休息", "minutes": 15, "color": WARM_DEEP},
}

CANVAS_SIZE = 300
CX = CY = CANVAS_SIZE // 2
RADIUS = 128
ARC_WIDTH = 14


def beep():
    if not HAS_SOUND:
        return
    def _play():
        for freq, dur in [(880, 150), (0, 80), (880, 150), (0, 80), (1046, 300)]:
            if freq:
                winsound.Beep(freq, dur)
            else:
                time.sleep(dur / 1000)
    threading.Thread(target=_play, daemon=True).start()


class PomodoroApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.geometry("440x640")
        self.root.resizable(False, False)
        self.root.configure(bg=BG)
        self._center_window()

        # ── 状态 ──────────────────────────────────────────
        self.mode = "pomodoro"
        self.total   = MODES["pomodoro"]["minutes"] * 60
        self.remain  = self.total
        self.running = False
        self.after_id = None
        self.pomo_count = 0          # 今日完成番茄数
        self.auto_advance = tk.BooleanVar(value=True)

        self._build_ui()
        self._refresh()

    # ── 窗口居中 ─────────────────────────────────────────
    def _center_window(self):
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w, h = 440, 640
        self.root.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    # ── 构建 UI ───────────────────────────────────────────
    def _build_ui(self):
        root = self.root

        # 标题行
        title_row = tk.Frame(root, bg=BG)
        title_row.pack(fill="x", padx=24, pady=(22, 0))
        tk.Label(title_row, text="🍅 番茄钟", font=("Microsoft YaHei", 17, "bold"),
                 bg=BG, fg=TXT).pack(side="left")
        tk.Button(title_row, text="⚙", font=("Arial", 14), bg=BG, fg=TXT_DIM,
                  relief="flat", cursor="hand2", activebackground=BTN_HOVER,
                  activeforeground=TXT, command=self._open_settings).pack(side="right")

        # 模式切换
        mode_row = tk.Frame(root, bg=PANEL, bd=0)
        mode_row.pack(fill="x", padx=24, pady=14)
        self._mode_btns = {}
        for key, data in MODES.items():
            b = tk.Button(mode_row, text=data["label"],
                          font=("Microsoft YaHei", 10),
                          bg=PANEL, fg=TXT_DIM,
                          relief="flat", padx=18, pady=9,
                          cursor="hand2",
                          activebackground=CARD, activeforeground=TXT,
                          command=lambda k=key: self._switch_mode(k))
            b.pack(side="left", expand=True, fill="x")
            self._mode_btns[key] = b

        # 圆形计时器
        self.canvas = tk.Canvas(root, width=CANVAS_SIZE, height=CANVAS_SIZE,
                                bg=BG, highlightthickness=0)
        self.canvas.pack(pady=6)

        # 轨道
        self.canvas.create_oval(CX-RADIUS, CY-RADIUS, CX+RADIUS, CY+RADIUS,
                                outline=DIVIDER, width=ARC_WIDTH, fill="")
        # 进度弧
        self._arc = self.canvas.create_arc(
            CX-RADIUS, CY-RADIUS, CX+RADIUS, CY+RADIUS,
            start=90, extent=360,
            outline=PRIM, width=ARC_WIDTH, style="arc")
        # 中央时间文字
        self._time_txt = self.canvas.create_text(
            CX, CY-18, text="25:00",
            font=("Consolas", 46, "bold"), fill=TXT)
        # 模式提示
        self._sub_txt = self.canvas.create_text(
            CX, CY+30, text="专注时间",
            font=("Microsoft YaHei", 12), fill=TXT_DIM)

        # 控制按钮行
        ctrl = tk.Frame(root, bg=BG)
        ctrl.pack(pady=10)

        self._reset_btn = self._icon_btn(ctrl, "↺", self._reset)
        self._reset_btn.pack(side="left", padx=8)

        self._start_btn = tk.Button(ctrl, text="开始",
                                    font=("Microsoft YaHei", 14, "bold"),
                                    bg=PRIM, fg="white", relief="flat",
                                    padx=36, pady=12, cursor="hand2",
                                    activebackground=self._darken(PRIM), activeforeground="white",
                                    command=self._toggle)
        self._start_btn.pack(side="left", padx=8)

        self._skip_btn = self._icon_btn(ctrl, "⏭", self._skip)
        self._skip_btn.pack(side="left", padx=8)

        # 番茄进度点（每组4个）
        dot_frame = tk.Frame(root, bg=BG)
        dot_frame.pack(pady=4)
        tk.Label(dot_frame, text="今日完成", font=("Microsoft YaHei", 9),
                 bg=BG, fg=TXT_DIM).pack()
        self._dot_row = tk.Frame(dot_frame, bg=BG)
        self._dot_row.pack(pady=4)
        self._dots = []
        for _ in range(4):
            lbl = tk.Label(self._dot_row, text="○", font=("Arial", 18),
                           bg=BG, fg=TXT_DIM)
            lbl.pack(side="left", padx=4)
            self._dots.append(lbl)

        # 计数标签
        self._count_lbl = tk.Label(root,
                                   text=f"共完成 {self.pomo_count} 个番茄",
                                   font=("Microsoft YaHei", 9),
                                   bg=BG, fg=TXT_DIM)
        self._count_lbl.pack()

        # 自动切换勾选
        chk = tk.Checkbutton(root, text="完成后自动切换下一阶段",
                              variable=self.auto_advance,
                              font=("Microsoft YaHei", 9),
                              bg=BG, fg=TXT_DIM,
                              selectcolor=CARD, activebackground=BG,
                              activeforeground=TXT_DIM)
        chk.pack(pady=(8, 0))

    def _icon_btn(self, parent, text, cmd):
        return tk.Button(parent, text=text, font=("Arial", 16),
                         bg=PANEL, fg=TXT_DIM, relief="flat",
                         width=3, cursor="hand2",
                         activebackground=CARD, activeforeground=TXT,
                         command=cmd)

    # ── 刷新显示 ─────────────────────────────────────────
    def _refresh(self):
        m, s = divmod(self.remain, 60)
        self.canvas.itemconfig(self._time_txt, text=f"{m:02d}:{s:02d}")

        progress = self.remain / self.total if self.total else 0
        self.canvas.itemconfig(self._arc, extent=360 * progress)

        color = MODES[self.mode]["color"]
        self.canvas.itemconfig(self._arc, outline=color)

        sub = {"pomodoro": "专注时间", "short_break": "短暂休息", "long_break": "长时间休息"}
        self.canvas.itemconfig(self._sub_txt, text=sub[self.mode])

        # 更新模式按钮高亮
        for key, btn in self._mode_btns.items():
            if key == self.mode:
                btn.configure(bg=color, fg="white" if color != WARM_MID else TXT)
            else:
                btn.configure(bg=PANEL, fg=TXT_DIM)

        self._start_btn.configure(bg=color, activebackground=self._darken(color))

        # 更新圆点（当前组 mod 4）
        lit = self.pomo_count % 4
        for i, dot in enumerate(self._dots):
            if i < lit:
                dot.configure(text="●", fg=PRIM)
            else:
                dot.configure(text="○", fg=TXT_DIM)

        self._count_lbl.configure(text=f"共完成 {self.pomo_count} 个番茄")

    @staticmethod
    def _darken(hex_color):
        r = max(0, int(hex_color[1:3], 16) - 30)
        g = max(0, int(hex_color[3:5], 16) - 30)
        b = max(0, int(hex_color[5:7], 16) - 30)
        return f"#{r:02x}{g:02x}{b:02x}"

    # ── 计时逻辑 ─────────────────────────────────────────
    def _tick(self):
        if not self.running:
            return
        if self.remain > 0:
            self.remain -= 1
            self._refresh()
            self.after_id = self.root.after(1000, self._tick)
        else:
            self._on_done()

    def _on_done(self):
        self.running = False
        self._start_btn.configure(text="开始")
        beep()

        if self.mode == "pomodoro":
            self.pomo_count += 1
            if self.auto_advance.get():
                next_mode = "long_break" if self.pomo_count % 4 == 0 else "short_break"
                self._switch_mode(next_mode)
            else:
                self._refresh()
                messagebox.showinfo("番茄钟", "专注结束！好好休息一下吧 🎉")
        else:
            if self.auto_advance.get():
                self._switch_mode("pomodoro")
            else:
                self._refresh()
                messagebox.showinfo("番茄钟", "休息结束，继续加油！💪")

    # ── 控件回调 ─────────────────────────────────────────
    def _toggle(self):
        if self.running:
            self.running = False
            if self.after_id:
                self.root.after_cancel(self.after_id)
            self._start_btn.configure(text="继续")
        else:
            self.running = True
            self._start_btn.configure(text="暂停")
            self._tick()

    def _reset(self):
        self.running = False
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.total  = MODES[self.mode]["minutes"] * 60
        self.remain = self.total
        self._start_btn.configure(text="开始")
        self._refresh()

    def _skip(self):
        self.running = False
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.remain = 0
        self._on_done()

    def _switch_mode(self, mode):
        self.running = False
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.mode   = mode
        self.total  = MODES[mode]["minutes"] * 60
        self.remain = self.total
        self._start_btn.configure(text="开始")
        self._refresh()

    # ── 设置面板 ─────────────────────────────────────────
    def _open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("设置")
        win.geometry("300x260")
        win.resizable(False, False)
        win.configure(bg=BG)
        win.grab_set()

        # 居中
        win.update_idletasks()
        px = self.root.winfo_x() + (self.root.winfo_width() - 300) // 2
        py = self.root.winfo_y() + (self.root.winfo_height() - 260) // 2
        win.geometry(f"300x260+{px}+{py}")

        entries = {}
        fields = [
            ("pomodoro",    "专注时长（分钟）"),
            ("short_break", "短休息时长（分钟）"),
            ("long_break",  "长休息时长（分钟）"),
        ]

        tk.Label(win, text="时间设置", font=("Microsoft YaHei", 13, "bold"),
                 bg=BG, fg=TXT).pack(pady=(16, 10))

        for key, label in fields:
            row = tk.Frame(win, bg=BG)
            row.pack(fill="x", padx=24, pady=4)
            tk.Label(row, text=label, font=("Microsoft YaHei", 10),
                     bg=BG, fg=TXT, width=16, anchor="w").pack(side="left")
            var = tk.StringVar(value=str(MODES[key]["minutes"]))
            e = tk.Entry(row, textvariable=var, width=6,
                         font=("Consolas", 11), bg=DIVIDER, fg=TXT,
                         insertbackground=TXT, relief="flat")
            e.pack(side="left", padx=6)
            entries[key] = var

        def save():
            for key, var in entries.items():
                try:
                    mins = int(var.get())
                    if mins < 1:
                        raise ValueError
                    MODES[key]["minutes"] = mins
                except ValueError:
                    messagebox.showerror("错误", "请输入大于 0 的整数", parent=win)
                    return
            self._reset()
            win.destroy()

        tk.Button(win, text="保存", font=("Microsoft YaHei", 11, "bold"),
                  bg=PRIM, fg="white", relief="flat",
                  padx=24, pady=8, cursor="hand2",
                  activebackground=self._darken(PRIM), activeforeground="white",
                  command=save).pack(pady=18)

    # ── 启动 ─────────────────────────────────────────────
    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    PomodoroApp().run()
