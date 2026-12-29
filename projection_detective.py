"""
PROJECTION DETECTIVE
A first-angle orthographic projection game (CAEG Experiential Learning, EL-18)

How it works
------------
1. A random 3D solid is built from unit cubes (a "height map").
2. The program projects it automatically into Front View (FV), Top View (TV)
   and Left Side View (LSV) using first-angle projection (BIS / SP 46).
3. The player sees FV + TV and must pick the correct LSV from 4 options.
4. Wrong options are generated from the same solid (mirror image = the
   classic "right side view" mistake) or from slightly modified solids.

Run:  python projection_detective.py        (Python 3.8+, no extra libraries)
"""

import json
import os
import random
import time
import tkinter as tk

# ----------------------------------------------------------------- settings
LEVELS = {
    1: dict(name="Easy",   W=3, D=2, H=2, empty=0.0),
    2: dict(name="Medium", W=3, D=3, H=3, empty=0.10),
    3: dict(name="Hard",   W=4, D=3, H=3, empty=0.25),
}
QUESTIONS_PER_LEVEL = 5
TIME_LIMIT = 30          # seconds per question
START_LIVES = 3
HINT_PENALTY = 3
LEADERBOARD_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "leaderboard.json")

# colours
BG, PANEL, TEXT = "#0f172a", "#1e293b", "#e2e8f0"
ACCENT, GOOD, BAD = "#38bdf8", "#22c55e", "#ef4444"
PAPER, INK, FILL = "#fdfdf8", "#111827", "#e0ecff"
ISO_TOP, ISO_FRONT, ISO_RIGHT = "#bae6fd", "#7dd3fc", "#38bdf8"

SHEET_W, SHEET_H, SHEET_S = 640, 330, 34
OPT_W, OPT_H = 150, 120

HINTS = [
    "Height of the LSV is the same as the height of the FV.",
    "Width of the LSV equals the depth (vertical size) of the TV.",
    "The bottom edge of the TV (front of the object) becomes the "
    "RIGHT edge of the LSV in first-angle projection.",
]

# ------------------------------------------------------- projection engine


def random_heightmap(cfg):
    """hm[x][y] = number of cubes stacked in that column."""
    W, D, H = cfg["W"], cfg["D"], cfg["H"]
    while True:
        hm = [[0 if random.random() < cfg["empty"] else random.randint(1, H)
               for _ in range(D)] for _ in range(W)]
        flat = [v for row in hm for v in row if v > 0]
        if len(flat) >= 3 and max(flat) == H and len(set(flat)) >= 2:
            return hm


def to_voxels(hm):
    return {(x, y, z)
            for x, row in enumerate(hm)
            for y, h in enumerate(row)
            for z in range(h)}


def project(vox, view, D):
    """
    Axes: x = left->right, y = front->back (depth), z = up.
    Returns {(u, v): depth}; v = 0 is the bottom row.
    Smaller depth = nearer to the viewer (used to decide visible edges).
    """
    cells = {}
    for (x, y, z) in vox:
        if view == "front":      # viewer in front, looking along +y
            key, depth = (x, z), y
        elif view == "top":      # viewer above; back of solid is at top of view
            key, depth = (x, y), -z
        else:                    # "left": viewer on the left, looking along +x
            key, depth = (D - 1 - y, z), x   # front of solid appears on RIGHT
        if key not in cells or depth < cells[key]:
            cells[key] = depth
    return cells


def edges_of(cells):
    """Visible outline + lines where the depth changes (as a set of segments)."""
    segs = set()
    for (u, v), d in cells.items():
        sides = [
            ((u - 1, v), ((u, v), (u, v + 1))),
            ((u + 1, v), ((u + 1, v), (u + 1, v + 1))),
            ((u, v + 1), ((u, v + 1), (u + 1, v + 1))),
            ((u, v - 1), ((u, v), (u + 1, v))),
        ]
        for nb, seg in sides:
            if nb not in cells or cells[nb] != d:
                segs.add(seg)
    return segs


def signature(cells):
    return (frozenset(cells), frozenset(edges_of(cells)))


def make_question(level):
    cfg = LEVELS[level]
    W, D, H = cfg["W"], cfg["D"], cfg["H"]
    while True:
        hm = random_heightmap(cfg)
        vox = to_voxels(hm)
        answer = project(vox, "left", D)
        seen = {signature(answer)}
        distractors = []

        # Distractor 1: mirror image (= RIGHT side view, the classic mistake)
        mirror = {(D - 1 - u, v): d for (u, v), d in answer.items()}
        if signature(mirror) not in seen:
            seen.add(signature(mirror))
            distractors.append(("mirror", mirror))

        # Other distractors: change one column of the solid
        tries = 0
        while len(distractors) < 3 and tries < 200:
            tries += 1
            hm2 = [row[:] for row in hm]
            x, y = random.randrange(W), random.randrange(D)
            low = 0 if cfg["empty"] > 0 else 1
            new = random.randint(low, H)
            if new == hm2[x][y]:
                continue
            hm2[x][y] = new
            if not any(v for row in hm2 for v in row):
                continue
            v2 = project(to_voxels(hm2), "left", D)
            if random.random() < 0.3:      # sometimes mirror it too
                v2 = {(D - 1 - u, v): d for (u, v), d in v2.items()}
            sig = signature(v2)
            if sig not in seen:
                seen.add(sig)
                distractors.append(("wrong", v2))

        if len(distractors) == 3:
            break

    options = [("correct", answer)] + distractors
    random.shuffle(options)
    return dict(
        cfg=cfg, hm=hm, vox=vox,
        front=project(vox, "front", D),
        top=project(vox, "top", D),
        answer=answer,
        options=options,
        correct_idx=[k for k, _ in options].index("correct"),
    )


# ---------------------------------------------------------------- drawing

def draw_view(cv, cells, ox, oy, rows, s, width=2.5):
    for (u, v) in cells:
        x0, y0 = ox + u * s, oy + (rows - 1 - v) * s
        cv.create_rectangle(x0, y0, x0 + s, y0 + s, fill=FILL, outline="")
    for a, b in edges_of(cells):
        cv.create_line(ox + a[0] * s, oy + (rows - a[1]) * s,
                       ox + b[0] * s, oy + (rows - b[1]) * s,
                       width=width, fill=INK, capstyle="round")


def draw_iso(cv, vox, box):
    """Simple isometric drawing (painter's algorithm) of the unit cubes."""
    x0, y0, x1, y1 = box

    def P(x, y, z):
        return 0.866 * (x + y), -(z + 0.5 * (y - x))

    pts = [P(x + dx, y + dy, z + dz)
           for (x, y, z) in vox for dx in (0, 1) for dy in (0, 1)
           for dz in (0, 1)]
    minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
    miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
    scale = min((x1 - x0) / (maxx - minx), (y1 - y0) / (maxy - miny), 40)
    offx = x0 + ((x1 - x0) - (maxx - minx) * scale) / 2 - minx * scale
    offy = y0 + ((y1 - y0) - (maxy - miny) * scale) / 2 - miny * scale

    def T(x, y, z):
        px, py = P(x, y, z)
        return offx + px * scale, offy + py * scale

    for (x, y, z) in sorted(vox, key=lambda c: c[0] - c[1] + c[2]):
        faces = [
            ([(x, y, z + 1), (x + 1, y, z + 1),
              (x + 1, y + 1, z + 1), (x, y + 1, z + 1)], ISO_TOP),
            ([(x, y, z), (x + 1, y, z),
              (x + 1, y, z + 1), (x, y, z + 1)], ISO_FRONT),
            ([(x + 1, y, z), (x + 1, y + 1, z),
              (x + 1, y + 1, z + 1), (x + 1, y, z + 1)], ISO_RIGHT),
        ]
        for poly, col in faces:
            flat = [c for p in poly for c in T(*p)]
            cv.create_polygon(flat, fill=col, outline="#334155")


# ------------------------------------------------------------ leaderboard

def load_lb():
    try:
        with open(LEADERBOARD_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_lb(name, score):
    lb = load_lb()
    lb.append({"name": name, "score": score,
               "date": time.strftime("%d-%b-%Y")})
    lb.sort(key=lambda r: -r["score"])
    lb = lb[:10]
    try:
        with open(LEADERBOARD_FILE, "w", encoding="utf-8") as f:
            json.dump(lb, f, indent=2)
    except Exception:
        pass
    return lb


def lb_text(lb, n=5):
    if not lb:
        return "No scores yet - be the first detective!"
    return "\n".join(f"{i + 1}. {r['name']:<14} {r['score']:>4}   {r['date']}"
                     for i, r in enumerate(lb[:n]))


# -------------------------------------------------------------------- app

class ProjectionDetective(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Projection Detective - First Angle Projection Game")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.name_var = tk.StringVar(value="Detective")
        self.timer_job = None
        self.in_game = False
        self.bind("<Key>", self.on_key)
        self.show_start()

    # ---------- helpers
    def clear(self):
        if self.timer_job:
            self.after_cancel(self.timer_job)
            self.timer_job = None
        self.in_game = False
        for w in self.winfo_children():
            w.destroy()

    def label(self, parent, text, size=11, bold=False, fg=TEXT, **kw):
        return tk.Label(parent, text=text, bg=kw.pop("bg", BG), fg=fg,
                        font=("Segoe UI", size, "bold" if bold else "normal"),
                        **kw)

    def button(self, parent, text, cmd, color=ACCENT, **kw):
        return tk.Button(parent, text=text, command=cmd, bg=color, fg="#0f172a",
                         font=("Segoe UI", 11, "bold"), relief="flat",
                         padx=14, pady=6, cursor="hand2", **kw)

    # ---------- screens
    def show_start(self):
        self.clear()
        f = tk.Frame(self, bg=BG, padx=40, pady=24)
        f.pack()
        self.label(f, "PROJECTION DETECTIVE", 26, True, ACCENT).pack()
        self.label(f, "Solve the case: find the missing LEFT SIDE VIEW",
                   12).pack(pady=(0, 12))
        rules = (
            "HOW TO PLAY\n"
            "- You get the Front View (FV) and Top View (TV) of a solid.\n"
            "- Pick the correct Left Side View (LSV) from 4 options.\n"
            "- First-angle projection (BIS standard) is used.\n"
            "- 3 levels x 5 cases. 3 lives. 30 seconds per case.\n"
            "- Faster answers and streaks earn bonus points.\n"
            "- Hints cost 3 points. Wrong answers teach you the rule!")
        tk.Label(f, text=rules, bg=PANEL, fg=TEXT, justify="left",
                 font=("Segoe UI", 11), padx=16, pady=12).pack(pady=8)
        self.label(f, "Detective name:").pack()
        tk.Entry(f, textvariable=self.name_var, font=("Segoe UI", 12),
                 justify="center", width=20).pack(pady=6)
        self.button(f, "START INVESTIGATION", self.start_game).pack(pady=10)
        self.label(f, "TOP DETECTIVES", 11, True, ACCENT).pack()
        tk.Label(f, text=lb_text(load_lb()), bg=BG, fg=TEXT, justify="left",
                 font=("Consolas", 10)).pack()

    def start_game(self):
        self.player = (self.name_var.get().strip() or "Detective")[:14]
        self.level, self.q_in_level = 1, 0
        self.score, self.lives, self.streak = 0, START_LIVES, 0
        self.build_game()
        self.next_question()

    def build_game(self):
        self.clear()
        self.in_game = True
        top = tk.Frame(self, bg=PANEL)
        top.pack(fill="x")
        self.lbl_level = self.label(top, "", 11, True, ACCENT, bg=PANEL)
        self.lbl_score = self.label(top, "", 11, True, bg=PANEL)
        self.lbl_lives = self.label(top, "", 11, True, BAD, bg=PANEL)
        self.lbl_time = self.label(top, "", 11, True, bg=PANEL)
        for w in (self.lbl_level, self.lbl_score, self.lbl_lives,
                  self.lbl_time):
            w.pack(side="left", expand=True, pady=6)

        self.sheet = tk.Canvas(self, width=SHEET_W, height=SHEET_H, bg=PAPER,
                               highlightthickness=0)
        self.sheet.pack(pady=(8, 4))
        self.label(self, "Which one is the LEFT SIDE VIEW?  "
                         "(click an option or press 1-4)", 11).pack()

        opts = tk.Frame(self, bg=BG)
        opts.pack(pady=4)
        self.opt_cv = []
        for i in range(4):
            cv = tk.Canvas(opts, width=OPT_W, height=OPT_H, bg=PAPER,
                           highlightthickness=4, highlightbackground="#64748b",
                           cursor="hand2")
            cv.grid(row=0, column=i, padx=6)
            cv.bind("<Button-1>", lambda e, k=i: self.on_option(k))
            self.opt_cv.append(cv)

        self.lbl_msg = tk.Label(self, text="", bg=BG, fg=TEXT, wraplength=620,
                                justify="left", font=("Segoe UI", 11),
                                height=3)
        self.lbl_msg.pack(pady=2)
        btns = tk.Frame(self, bg=BG)
        btns.pack(pady=(0, 8))
        self.btn_hint = self.button(btns, f"Hint (-{HINT_PENALTY})", self.hint,
                                    "#fbbf24")
        self.btn_hint.pack(side="left", padx=8)
        self.btn_next = self.button(btns, "Next", self.next_question)
        self.btn_next.pack(side="left", padx=8)

    # ---------- game flow
    def update_status(self):
        self.lbl_level.config(
            text=f"Level {self.level}: {LEVELS[self.level]['name']}  "
                 f"(Case {self.q_in_level}/{QUESTIONS_PER_LEVEL})")
        self.lbl_score.config(text=f"Score: {self.score}")
        self.lbl_lives.config(text="Lives: " + "\u2665 " * self.lives)

    def next_question(self):
        if self.lives <= 0:
            self.end_game(False)
            return
        if self.q_in_level >= QUESTIONS_PER_LEVEL:
            self.level += 1
            self.q_in_level = 0
            if self.level > len(LEVELS):
                self.end_game(True)
                return
        self.q_in_level += 1
        self.q = make_question(self.level)
        self.answered = False
        self.hint_used = False
        self.hint_no = 0
        self.time_left = TIME_LIMIT
        self.update_status()
        self.draw_sheet(reveal=False)
        cfg = self.q["cfg"]
        for cv, (_, cells) in zip(self.opt_cv, self.q["options"]):
            cv.delete("all")
            cv.config(highlightbackground="#64748b")
            rows, cols = cfg["H"], cfg["D"]
            s = min((OPT_W - 28) // cols, (OPT_H - 28) // rows)
            ox, oy = (OPT_W - cols * s) / 2, (OPT_H - rows * s) / 2
            draw_view(cv, cells, ox, oy, rows, s)
        for i, cv in enumerate(self.opt_cv):
            cv.create_text(10, 10, text=str(i + 1), anchor="nw", fill="#64748b",
                           font=("Segoe UI", 10, "bold"))
        self.lbl_msg.config(text="", fg=TEXT)
        self.btn_next.config(state="disabled", text="Next")
        self.btn_hint.config(state="normal")
        self.tick()

    def tick(self):
        if self.answered:
            return
        self.lbl_time.config(text=f"Time: {self.time_left}s",
                             fg=BAD if self.time_left <= 10 else TEXT)
        if self.time_left <= 0:
            self.finish_answer(None)
            return
        self.timer_job = self.after(1000, self._dec)

    def _dec(self):
        self.time_left -= 1
        self.tick()

    def hint(self):
        if self.answered:
            return
        self.hint_used = True
        self.lbl_msg.config(text="HINT: " + HINTS[self.hint_no % len(HINTS)],
                            fg="#fbbf24")
        self.hint_no += 1

    def on_key(self, event):
        if self.in_game and not self.answered and event.char in "1234" \
                and event.char:
            self.on_option(int(event.char) - 1)

    def on_option(self, i):
        if not self.answered:
            self.finish_answer(i)

    def finish_answer(self, choice):
        self.answered = True
        if self.timer_job:
            self.after_cancel(self.timer_job)
            self.timer_job = None
        q = self.q
        for i, cv in enumerate(self.opt_cv):
            if i == q["correct_idx"]:
                cv.config(highlightbackground=GOOD)
            elif i == choice:
                cv.config(highlightbackground=BAD)

        if choice == q["correct_idx"]:
            self.streak += 1
            pts = (10 * self.level + self.time_left // 3
                   + min(self.streak - 1, 5) * 2
                   - (HINT_PENALTY if self.hint_used else 0))
            pts = max(pts, 1)
            self.score += pts
            msg = (f"Correct! +{pts} points (streak x{self.streak}). "
                   "The LSV is seen from the left, so the front of the "
                   "solid appears on the right-hand side of the view.")
            colour = GOOD
        else:
            self.streak = 0
            self.lives -= 1
            kind = (q["options"][choice][0] if choice is not None else "time")
            if kind == "time":
                msg = "Time's up! "
            elif kind == "mirror":
                msg = ("That is the RIGHT side view (mirror image). "
                       "For the LSV you look from the LEFT, so the front "
                       "of the solid appears on the RIGHT of the view. ")
            else:
                msg = ("Not quite. Check heights against the FV and widths "
                       "against the depth in the TV, column by column. ")
            msg += f"The correct option is {q['correct_idx'] + 1}."
            colour = BAD
        self.lbl_msg.config(text=msg, fg=colour)
        self.update_status()
        self.draw_sheet(reveal=True)

        self.btn_hint.config(state="disabled")
        if self.lives <= 0:
            label = "See result"
        elif self.level == len(LEVELS) and self.q_in_level == QUESTIONS_PER_LEVEL:
            label = "Finish"
        else:
            label = "Next"
        self.btn_next.config(state="normal", text=label)

    # ---------- drawing sheet (FV above TV, LSV to the right of FV)
    def draw_sheet(self, reveal):
        cv = self.sheet
        cv.delete("all")
        cfg = self.q["cfg"]
        W, D, H = cfg["W"], cfg["D"], cfg["H"]
        s = SHEET_S
        ox, oy = 30, 34
        bold = ("Segoe UI", 9, "bold")

        cv.create_text(ox, 16, text="FRONT VIEW (FV)", anchor="w",
                       font=bold, fill=INK)
        draw_view(cv, self.q["front"], ox, oy, H, s)

        y_xy = oy + H * s + 16                       # XY reference line
        cv.create_line(10, y_xy, 350, y_xy, dash=(6, 3), fill="#64748b")
        cv.create_text(16, y_xy - 8, text="X", font=bold, fill="#64748b")
        cv.create_text(16, y_xy + 8, text="Y", font=bold, fill="#64748b")

        ty = y_xy + 16
        draw_view(cv, self.q["top"], ox, ty, D, s)
        cv.create_text(ox, ty + D * s + 12, text="TOP VIEW (TV)", anchor="w",
                       font=bold, fill=INK)

        sx = ox + W * s + 50
        cv.create_text(sx, 16, text="LEFT SIDE VIEW (LSV)", anchor="w",
                       font=bold, fill=INK)
        if reveal:
            draw_view(cv, self.q["answer"], sx, oy, H, s)
            cv.create_text(370, 16, text="THE SOLID (isometric)", anchor="w",
                           font=bold, fill=INK)
            draw_iso(cv, self.q["vox"], (370, 34, 620, 300))
        else:
            cv.create_rectangle(sx, oy, sx + D * s, oy + H * s, dash=(4, 3),
                                outline="#64748b")
            cv.create_text(sx + D * s / 2, oy + H * s / 2, text="?",
                           font=("Segoe UI", 26, "bold"), fill="#64748b")

    # ---------- end screen
    def end_game(self, won):
        lb = save_lb(self.player, self.score)
        self.clear()
        f = tk.Frame(self, bg=BG, padx=60, pady=40)
        f.pack()
        title = "CASE CLOSED - YOU WIN!" if won else "GAME OVER"
        self.label(f, title, 24, True, GOOD if won else BAD).pack()
        self.label(f, f"{self.player}, your final score: {self.score}",
                   15, True).pack(pady=10)
        self.label(f, "TOP DETECTIVES", 12, True, ACCENT).pack(pady=(10, 0))
        tk.Label(f, text=lb_text(lb), bg=BG, fg=TEXT, justify="left",
                 font=("Consolas", 11)).pack(pady=6)
        row = tk.Frame(f, bg=BG)
        row.pack(pady=14)
        self.button(row, "Play again", self.start_game).pack(side="left", padx=8)
        self.button(row, "Main menu", self.show_start, "#fbbf24").pack(
            side="left", padx=8)
        self.button(row, "Quit", self.destroy, "#94a3b8").pack(side="left",
                                                                padx=8)


if __name__ == "__main__":
    ProjectionDetective().mainloop()
