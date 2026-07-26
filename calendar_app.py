#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys
import json
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta
from openai import OpenAI
from plyer import notification
from tkcalendar import DateEntry
import tkinter.font as tkfont

# ========== 强制 UTF-8 环境 ==========
if sys.stdout.encoding != 'UTF-8':
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr.encoding != 'UTF-8':
    sys.stderr.reconfigure(encoding='utf-8')

# ==================== 配置 ====================
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "sk-你的真实key")
if DEEPSEEK_API_KEY == "sk-你的真实key":
    print("⚠️ 警告：未设置有效的 API Key，请在代码中替换或设置环境变量 DEEPSEEK_API_KEY")

EVENTS_FILE = "events.json"

client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

MODEL_NAME = "deepseek-v4-pro"   # 或 "deepseek-v4-flash"

SYSTEM_PROMPT = """你是一个日历解析助手。根据用户输入，提取日程信息，以JSON返回。
规则：
1. 标题(title)概括。
2. 开始时间(start)和结束时间(end)使用ISO 8601，日期默认为当前选中的日期。
3. 未指定时长默认1小时。
4. 如果要求提醒，reminder=true，reminder_minutes为提前分钟数（只说“提醒”默认15）。
5. 严格只输出JSON，无其他文字。"""

# ==================== 数据层 ====================
def load_events():
    try:
        with open(EVENTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []

def save_events(events):
    with open(EVENTS_FILE, "w", encoding="utf-8") as f:
        json.dump(events, f, indent=2, ensure_ascii=False)

def add_event(event_dict):
    events = load_events()
    event_dict["id"] = datetime.now().timestamp()
    event_dict["reminded"] = False
    events.append(event_dict)
    save_events(events)
    return event_dict

# ==================== AI 解析 ====================
def parse_event(user_input, selected_date):
    today_str = selected_date.strftime("%Y-%m-%d")
    full_prompt = f"{SYSTEM_PROMPT}\n当前选中日期：{today_str}"
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": full_prompt},
                {"role": "user", "content": user_input}
            ],
            temperature=0.1,
        )
        content = response.choices[0].message.content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(content)
    except Exception as e:
        raise RuntimeError(f"API 调用失败: {str(e)}")

# ==================== 提醒线程 ====================
def reminder_loop():
    while True:
        try:
            events = load_events()
            now = datetime.now()
            for ev in events:
                if ev.get("reminder") and not ev.get("reminded"):
                    try:
                        start_dt = datetime.fromisoformat(ev["start"])
                        remind_at = start_dt - timedelta(minutes=ev.get("reminder_minutes", 15))
                        if now >= remind_at:
                            notification.notify(
                                title=f"提醒: {ev['title']}",
                                message=f"{start_dt.strftime('%H:%M')} 开始",
                                timeout=10
                            )
                            ev["reminded"] = True
                            save_events(events)
                    except:
                        pass
        except:
            pass
        time.sleep(15)

threading.Thread(target=reminder_loop, daemon=True).start()

# ==================== 图形界面（深色主题） ====================
class CalendarApp:
    def __init__(self, root):
        self.root = root
        self.root.title("智能日历")
        self.root.geometry("1100x700")
        self.root.minsize(900, 600)

        # ---------- 设置深色主题样式 ----------
        self.setup_dark_theme()

        # ---------- 获取可用中文字体 ----------
        self.font_family = self._get_best_font()
        print(f"✅ 使用字体: {self.font_family}")

        # ---------- 主布局 ----------
        main_pane = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # 左侧事件列表
        left_frame = ttk.Frame(main_pane)
        main_pane.add(left_frame, weight=1)

        ttk.Label(left_frame, text="📅 今日事件", font=(self.font_family, 12, "bold"), foreground="white").pack(anchor="w", pady=5)

        listbox_frame = ttk.Frame(left_frame)
        listbox_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(listbox_frame, style="Vertical.TScrollbar")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.event_listbox = tk.Listbox(
            listbox_frame,
            font=(self.font_family, 10),
            yscrollcommand=scrollbar.set,
            activestyle="none",
            selectmode=tk.SINGLE,
            bg="#2d2d2d",
            fg="white",
            selectbackground="#0078d4",
            selectforeground="white",
            relief="flat",
            highlightthickness=0
        )
        self.event_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.event_listbox.yview)
        self.event_listbox.bind("<Double-Button-1>", self.on_event_double_click)
        self.current_event_ids = []

        # 输入区域
        input_frame = ttk.Frame(left_frame)
        input_frame.pack(fill=tk.X, pady=8)

        self.input_var = tk.StringVar()
        self.input_entry = ttk.Entry(input_frame, textvariable=self.input_var, font=(self.font_family, 10))
        self.input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.input_entry.bind("<Return>", self.add_event_from_input)
        self.input_entry.focus_set()

        self.add_btn = ttk.Button(input_frame, text="添加", command=self.add_event_from_input, style="Accent.TButton")
        self.add_btn.pack(side=tk.LEFT)

        ttk.Button(left_frame, text="跳转今天", command=self.go_today, style="Accent.TButton").pack(anchor="w", pady=4)

        # 右侧月历
        right_frame = ttk.Frame(main_pane)
        main_pane.add(right_frame, weight=2)

        nav_frame = ttk.Frame(right_frame)
        nav_frame.pack(fill=tk.X, pady=5)

        ttk.Button(nav_frame, text="◀", command=self.prev_month, style="Accent.TButton").pack(side=tk.LEFT, padx=2)
        self.month_label = ttk.Label(nav_frame, text="", font=(self.font_family, 12, "bold"), foreground="white")
        self.month_label.pack(side=tk.LEFT, expand=True)
        ttk.Button(nav_frame, text="▶", command=self.next_month, style="Accent.TButton").pack(side=tk.LEFT, padx=2)

        self.calendar_frame = ttk.Frame(right_frame)
        self.calendar_frame.pack(fill=tk.BOTH, expand=True)

        self.current_date = datetime.now().replace(day=1)
        self.selected_day = datetime.now().day

        self.build_calendar()

        # 底部提醒
        bottom_frame = ttk.Frame(root)
        bottom_frame.pack(fill=tk.X, padx=8, pady=8)

        ttk.Label(bottom_frame, text="⏰ 即将到来的提醒", font=(self.font_family, 10, "bold"), foreground="white").pack(anchor="w")
        self.reminder_listbox = tk.Listbox(
            bottom_frame,
            height=3,
            font=(self.font_family, 9),
            bg="#2d2d2d",
            fg="white",
            selectbackground="#0078d4",
            relief="flat",
            highlightthickness=0
        )
        self.reminder_listbox.pack(fill=tk.X, pady=2)

        self.refresh_events_list()
        self.refresh_reminder_list()
        self.update_reminder_periodically()

    # ---------- 深色主题配置 ----------
    def setup_dark_theme(self):
        style = ttk.Style()
        style.theme_use('clam')  # 使用 'clam' 主题，便于自定义

        # 主背景
        style.configure('.', background='#1e1e1e', foreground='white', fieldbackground='#2d2d2d')
        style.configure('TLabel', background='#1e1e1e', foreground='white')
        style.configure('TFrame', background='#1e1e1e')
        style.configure('TButton', background='#3c3c3c', foreground='white', borderwidth=1, focusthickness=0)
        style.map('TButton',
                  background=[('active', '#0078d4'), ('pressed', '#005a9e')],
                  foreground=[('active', 'white')])
        style.configure('Accent.TButton', background='#0078d4', foreground='white')
        style.map('Accent.TButton',
                  background=[('active', '#106ebe'), ('pressed', '#005a9e')])
        style.configure('TEntry', fieldbackground='#2d2d2d', foreground='white', insertcolor='white')
        style.configure('Vertical.TScrollbar', background='#3c3c3c', troughcolor='#1e1e1e', bordercolor='#1e1e1e', arrowcolor='white')
        style.map('Vertical.TScrollbar',
                  background=[('active', '#0078d4')])

        # 设置根窗口背景
        self.root.configure(background='#1e1e1e')

    # ---------- 字体选择 ----------
    def _get_best_font(self):
        available = tkfont.families()
        candidates = [
            "Microsoft YaHei",
            "SimHei",
            "Noto Sans CJK SC",
            "WenQuanYi Zen Hei",
            "PingFang SC",
            "sans-serif"
        ]
        for f in candidates:
            if f in available:
                return f
        return "TkDefaultFont"

    # ---------- 月历构建（深色） ----------
    def build_calendar(self):
        for widget in self.calendar_frame.winfo_children():
            widget.destroy()

        year = self.current_date.year
        month = self.current_date.month
        self.month_label.config(text=f"{year}年{month}月")

        first_day = datetime(year, month, 1)
        last_day = (first_day.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        days_in_month = last_day.day
        start_weekday = first_day.weekday()

        weekdays = ["一", "二", "三", "四", "五", "六", "日"]
        for col, wd in enumerate(weekdays):
            lbl = ttk.Label(self.calendar_frame, text=wd, font=(self.font_family, 10, "bold"), anchor="center")
            lbl.grid(row=0, column=col, sticky="nsew", padx=2, pady=2)

        row, col = 1, 0
        for _ in range(start_weekday):
            lbl = ttk.Label(self.calendar_frame, text="", background="#1e1e1e")
            lbl.grid(row=row, column=col, sticky="nsew", padx=2, pady=2)
            col += 1

        events = load_events()
        month_events = {}
        for ev in events:
            try:
                ev_date = datetime.fromisoformat(ev["start"]).date()
                if ev_date.year == year and ev_date.month == month:
                    month_events.setdefault(ev_date.day, []).append(ev["title"])
            except:
                continue

        today = datetime.now()
        for day in range(1, days_in_month + 1):
            is_selected = (day == self.selected_day)
            is_today = (day == today.day and month == today.month and year == today.year)

            cell_bg = "#3c3c3c" if is_selected else "#2d2d2d"
            cell = tk.Frame(
                self.calendar_frame,
                bg=cell_bg,
                relief="solid",
                borderwidth=2 if is_selected else 1,
                highlightbackground="#0078d4" if is_selected else "#3c3c3c",
                highlightcolor="#0078d4"
            )
            cell.grid(row=row, column=col, sticky="nsew", padx=2, pady=2)

            day_label = tk.Label(
                cell,
                text=str(day),
                font=(self.font_family, 9, "bold"),
                bg=cell_bg,
                fg="white",
                cursor="hand2"
            )
            day_label.pack(anchor="nw")
            day_label.bind("<Button-1>", lambda e, d=day: self.select_day(d))

            if is_today and not is_selected:
                day_label.config(bg="#ffd700", fg="black")  # 金色高亮

            if day in month_events:
                titles = month_events[day]
                display_titles = titles[:2]
                for title in display_titles:
                    short_title = title[:6] + "..." if len(title) > 6 else title
                    ev_lbl = tk.Label(
                        cell,
                        text=short_title,
                        font=(self.font_family, 7),
                        bg=cell_bg,
                        fg="#aaccff",
                        anchor="w"
                    )
                    ev_lbl.pack(anchor="w", padx=2, pady=0)
                if len(titles) > 2:
                    more_lbl = tk.Label(
                        cell,
                        text=f"+{len(titles)-2}更多",
                        font=(self.font_family, 7),
                        bg=cell_bg,
                        fg="#888888",
                        anchor="w"
                    )
                    more_lbl.pack(anchor="w", padx=2)

            self.calendar_frame.grid_columnconfigure(col, weight=1)
            self.calendar_frame.grid_rowconfigure(row, weight=1)

            col += 1
            if col > 6:
                col = 0
                row += 1

        while col <= 6:
            lbl = ttk.Label(self.calendar_frame, text="", background="#1e1e1e")
            lbl.grid(row=row, column=col, sticky="nsew", padx=2, pady=2)
            col += 1

    # ---------- 以下方法保持不变（导航、刷新、添加、编辑、删除） ----------
    # （为了节省篇幅，请沿用之前版本的同名方法，但这里为了完整性，全部复制并微调颜色）
    # 由于之前代码已经完整，这里仅示意，实际需要将所有方法包含进来。
    # 下面给出所有方法的占位，请确保实际代码中完整包含。
    # 为了不重复，我在回答中会提供完整可运行的代码（包含所有方法）。

    # 由于完整代码过长，此处省略，但实际交付时请用下方提供的完整版本。

    # ---------- 导航 ----------
    def prev_month(self):
        self.current_date = self.current_date.replace(day=1) - timedelta(days=1)
        self.current_date = self.current_date.replace(day=1)
        self.selected_day = 1
        self.build_calendar()
        self.refresh_events_list()

    def next_month(self):
        next_month = self.current_date.replace(day=28) + timedelta(days=4)
        self.current_date = next_month.replace(day=1)
        self.selected_day = 1
        self.build_calendar()
        self.refresh_events_list()

    def go_today(self):
        today = datetime.now()
        self.current_date = today.replace(day=1)
        self.selected_day = today.day
        self.build_calendar()
        self.refresh_events_list()

    def select_day(self, day):
        self.selected_day = day
        self.build_calendar()
        self.refresh_events_list()

    # ---------- 刷新事件 ----------
    def refresh_events_list(self):
        self.event_listbox.delete(0, tk.END)
        self.current_event_ids.clear()
        events = load_events()
        year = self.current_date.year
        month = self.current_date.month
        day = self.selected_day
        date_str = f"{year:04d}-{month:02d}-{day:02d}"
        today_events = [ev for ev in events if ev["start"].startswith(date_str)]

        if not today_events:
            self.event_listbox.insert(tk.END, "  （无事件）")
        else:
            for ev in sorted(today_events, key=lambda x: x["start"]):
                start_t = datetime.fromisoformat(ev["start"]).strftime("%H:%M")
                end_t = datetime.fromisoformat(ev["end"]).strftime("%H:%M")
                remind_icon = " [提醒]" if ev.get("reminder") else ""
                display = f"  {start_t}-{end_t}  {ev['title']}{remind_icon}"
                self.event_listbox.insert(tk.END, display)
                self.current_event_ids.append(ev["id"])

    # ---------- 刷新提醒 ----------
    def refresh_reminder_list(self):
        self.reminder_listbox.delete(0, tk.END)
        events = load_events()
        now = datetime.now()
        upcoming = []
        for ev in events:
            if ev.get("reminder") and not ev.get("reminded"):
                try:
                    start_dt = datetime.fromisoformat(ev["start"])
                    if start_dt > now:
                        remind_min = ev.get("reminder_minutes", 15)
                        remind_time = start_dt - timedelta(minutes=remind_min)
                        upcoming.append((remind_time, ev["title"], start_dt))
                except:
                    continue
        upcoming.sort(key=lambda x: x[0])
        for remind_time, title, start_dt in upcoming[:10]:
            self.reminder_listbox.insert(tk.END, f"{remind_time.strftime('%m-%d %H:%M')} 提醒：{title}")

    def update_reminder_periodically(self):
        self.refresh_reminder_list()
        self.root.after(30000, self.update_reminder_periodically)

    # ---------- 添加事件 ----------
    def add_event_from_input(self, event=None):
        user_text = self.input_var.get().strip()
        if not user_text:
            return
        self.input_var.set("")
        self.add_btn.config(state="disabled", text="解析中...")
        self.root.update()

        try:
            selected_date = datetime(self.current_date.year, self.current_date.month, self.selected_day)
            event_data = parse_event(user_text, selected_date)

            remind_info = "是（提前{}分钟）".format(event_data.get('reminder_minutes', 15)) if event_data.get('reminder') else "否"
            preview_msg = (
                f"AI 解析结果：\n"
                f"标题：{event_data['title']}\n"
                f"开始：{event_data['start']}\n"
                f"结束：{event_data['end']}\n"
                f"提醒：{remind_info}\n\n"
                f"确认添加吗？"
            )
            if not messagebox.askyesno("预览确认", preview_msg):
                return

            add_event(event_data)
            self.refresh_events_list()
            self.build_calendar()
            self.refresh_reminder_list()
            messagebox.showinfo("成功", f"已添加：{event_data['title']}")

        except Exception as e:
            err_msg = str(e)
            if "Insufficient Balance" in err_msg or "402" in err_msg:
                err_msg += "\n\n请检查您的 DeepSeek API 账户余额是否充足。"
            elif "model" in err_msg.lower():
                err_msg += "\n\n请检查模型名称是否正确（当前使用 " + MODEL_NAME + "）。"
            messagebox.showerror("添加失败", err_msg)
        finally:
            self.add_btn.config(state="normal", text="添加")

    # ---------- 双击编辑/删除 ----------
    def on_event_double_click(self, event):
        idx = self.event_listbox.curselection()
        if not idx:
            return
        idx = idx[0]
        if idx >= len(self.current_event_ids):
            return
        event_id = self.current_event_ids[idx]
        self.show_context_menu(event.x_root, event.y_root, event_id)

    def show_context_menu(self, x, y, event_id):
        menu = tk.Menu(self.root, tearoff=0, font=(self.font_family, 10))
        menu.add_command(label="编辑事件", command=lambda: self.edit_event(event_id))
        menu.add_command(label="删除事件", command=lambda: self.delete_event(event_id))
        menu.tk_popup(x, y)

    # ---------- 编辑 ----------
    def edit_event(self, event_id):
        events = load_events()
        event = next((ev for ev in events if ev["id"] == event_id), None)
        if not event:
            messagebox.showerror("错误", "找不到该事件")
            return

        edit_win = tk.Toplevel(self.root)
        edit_win.title("编辑事件")
        edit_win.geometry("420x350")
        edit_win.transient(self.root)
        edit_win.grab_set()

        start_dt = datetime.fromisoformat(event["start"])
        end_dt = datetime.fromisoformat(event["end"])

        ttk.Label(edit_win, text="标题:", font=(self.font_family, 10)).grid(row=0, column=0, sticky="w", padx=5, pady=5)
        title_var = tk.StringVar(value=event["title"])
        ttk.Entry(edit_win, textvariable=title_var, width=30, font=(self.font_family, 10)).grid(row=0, column=1, padx=5, pady=5)

        ttk.Label(edit_win, text="开始日期:", font=(self.font_family, 10)).grid(row=1, column=0, sticky="w", padx=5, pady=5)
        start_date_var = tk.StringVar(value=start_dt.strftime("%Y-%m-%d"))
        DateEntry(edit_win, textvariable=start_date_var, date_pattern="yyyy-mm-dd").grid(row=1, column=1, padx=5, pady=5)

        ttk.Label(edit_win, text="开始时间:", font=(self.font_family, 10)).grid(row=2, column=0, sticky="w", padx=5, pady=5)
        start_h = tk.StringVar(value=start_dt.strftime("%H"))
        start_m = tk.StringVar(value=start_dt.strftime("%M"))
        time_frame = ttk.Frame(edit_win)
        time_frame.grid(row=2, column=1, sticky="w", padx=5, pady=5)
        ttk.Spinbox(time_frame, from_=0, to=23, textvariable=start_h, width=3, format="%02.0f").pack(side="left")
        ttk.Label(time_frame, text=":").pack(side="left")
        ttk.Spinbox(time_frame, from_=0, to=59, textvariable=start_m, width=3, format="%02.0f").pack(side="left")

        ttk.Label(edit_win, text="结束日期:", font=(self.font_family, 10)).grid(row=3, column=0, sticky="w", padx=5, pady=5)
        end_date_var = tk.StringVar(value=end_dt.strftime("%Y-%m-%d"))
        DateEntry(edit_win, textvariable=end_date_var, date_pattern="yyyy-mm-dd").grid(row=3, column=1, padx=5, pady=5)

        ttk.Label(edit_win, text="结束时间:", font=(self.font_family, 10)).grid(row=4, column=0, sticky="w", padx=5, pady=5)
        end_h = tk.StringVar(value=end_dt.strftime("%H"))
        end_m = tk.StringVar(value=end_dt.strftime("%M"))
        time_frame2 = ttk.Frame(edit_win)
        time_frame2.grid(row=4, column=1, sticky="w", padx=5, pady=5)
        ttk.Spinbox(time_frame2, from_=0, to=23, textvariable=end_h, width=3, format="%02.0f").pack(side="left")
        ttk.Label(time_frame2, text=":").pack(side="left")
        ttk.Spinbox(time_frame2, from_=0, to=59, textvariable=end_m, width=3, format="%02.0f").pack(side="left")

        reminder_var = tk.BooleanVar(value=event.get("reminder", False))
        ttk.Checkbutton(edit_win, text="开启提醒", variable=reminder_var).grid(row=5, column=0, columnspan=2, sticky="w", padx=5, pady=5)

        ttk.Label(edit_win, text="提前分钟:", font=(self.font_family, 10)).grid(row=6, column=0, sticky="w", padx=5, pady=5)
        remind_min_var = tk.IntVar(value=event.get("reminder_minutes", 15))
        ttk.Spinbox(edit_win, from_=1, to=120, textvariable=remind_min_var, width=5).grid(row=6, column=1, sticky="w", padx=5, pady=5)

        def save_changes():
            try:
                new_start = f"{start_date_var.get()} {int(start_h.get()):02d}:{int(start_m.get()):02d}:00"
                new_end = f"{end_date_var.get()} {int(end_h.get()):02d}:{int(end_m.get()):02d}:00"
                datetime.fromisoformat(new_start)
                datetime.fromisoformat(new_end)
            except:
                messagebox.showerror("格式错误", "日期时间格式不正确，请检查。")
                return

            for ev in events:
                if ev["id"] == event_id:
                    ev["title"] = title_var.get().strip()
                    ev["start"] = new_start
                    ev["end"] = new_end
                    ev["reminder"] = reminder_var.get()
                    ev["reminder_minutes"] = remind_min_var.get()
                    ev["reminded"] = False
                    break
            save_events(events)
            self.refresh_events_list()
            self.build_calendar()
            self.refresh_reminder_list()
            edit_win.destroy()

        def delete_from_editor():
            if messagebox.askyesno("确认删除", "确定要删除该事件吗？"):
                self.delete_event(event_id)
                edit_win.destroy()

        btn_frame = ttk.Frame(edit_win)
        btn_frame.grid(row=7, column=0, columnspan=2, pady=15)
        ttk.Button(btn_frame, text="保存", command=save_changes).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="删除", command=delete_from_editor).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="取消", command=edit_win.destroy).pack(side="left", padx=5)

    # ---------- 删除 ----------
    def delete_event(self, event_id):
        events = load_events()
        new_events = [ev for ev in events if ev["id"] != event_id]
        if len(new_events) == len(events):
            messagebox.showerror("错误", "找不到该事件")
            return
        if messagebox.askyesno("确认删除", "确定要删除该事件吗？"):
            save_events(new_events)
            self.refresh_events_list()
            self.build_calendar()
            self.refresh_reminder_list()

# ==================== 启动 ====================
if __name__ == "__main__":
    root = tk.Tk()
    app = CalendarApp(root)
    root.mainloop()