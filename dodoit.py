import tkinter as tk
from tkinter import colorchooser
import threading, json, os, sys, time, webbrowser, random, math, ctypes, winsound
import customtkinter as ctk
from pystray import Icon, Menu, MenuItem
from PIL import Image, ImageDraw, ImageTk

def get_virtual_desktop_size():
    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(78), user32.GetSystemMetrics(79), user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)

def detect_windows_lang():
    # Idioma padrão do Windows -> "pt-BR" se português, senão "EN"
    try:
        buf = ctypes.create_unicode_buffer(85)
        ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85)
        name = (buf.value or "").lower()
    except Exception:
        name = ""
    return "pt-BR" if name.startswith("pt") else "EN"

APP_ID = "StudioGuerra.Dodoit"
APP_VERSION = "5.1"
WINDOW_TITLE = f"Dodoit  •  v{APP_VERSION}"

def resource_path(name):
    # Caminho de recursos: funciona no .py e dentro do .exe (PyInstaller)
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)

def ensure_autostart():
    # Registra o app pra abrir junto com o Windows (só quando rodando como .exe)
    if not getattr(sys, 'frozen', False):
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
            winreg.SetValueEx(k, "Dodoit", 0, winreg.REG_SZ, f'"{sys.executable}"')
    except Exception:
        pass

def register_app_identity():
    # Faz o Windows exibir "DODOIT" (e o ícone) nas notificações, em vez de "python launcher"
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r"Software\Classes\AppUserModelId\%s" % APP_ID) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "DODOIT")
            # No .exe instalado, usa o ícone que fica ao lado do executável (caminho estável)
            if getattr(sys, 'frozen', False):
                ico = os.path.join(os.path.dirname(sys.executable), "icone.ico")
            else:
                ico = resource_path("icone.ico")
            if os.path.exists(ico):
                winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, ico)
    except Exception:
        pass

SAVE_FILE = os.path.join(os.environ['APPDATA'], 'dodoit_v3_final.json')

# Aparência global (CustomTkinter)
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
WATER_COLOR = "#0ea5e9"
WATER_HOVER = "#0284c7"
STRETCH_COLOR = "#22c55e"
STRETCH_HOVER = "#16a34a"

# Cor-chave da transparência (mesmo valor exato na janela, no canvas e na imagem PIL)
KEY_COLOR = "#7e7f7e"
KEY_RGB = (126, 127, 126)

# Som ao concluir uma tarefa (✓)
DONE_SOUND = r"C:\Windows\Media\Windows Print complete.wav"

LANGUAGES = {
    "pt-BR": {
        "title": "Nova Nota", "color_btn": "Escolher cor", "text_label": "Texto:",
        "size_label": "Tamanho", "repeat_label": "Duração (minutos):",
        "launch_btn": "＋  Lançar Nota", "water_btn": "💧  ÁGUA",
        "manage_label": "Ativas / Agendadas", "delete_btn": "Deletar",
        "water_text": "BEBER ÁGUA! 💧", "lang_label": "Idioma:",
        "stretch_btn": "🧘  ALONGAR", "stretch_text": "ALONGAR! 🧘",
        "appearance_label": "Tema:", "empty_list": "Nenhuma nota ativa ainda.",
        "size_p": "Pequena", "size_m": "Média", "size_g": "Grande",
        "text_placeholder": "O que você não pode esquecer?",
        "edit_title": "Editar Nota", "save_btn": "Salvar",
        "urgent_label": "‼ Urgente", "category_label": "Categoria (opcional):",
        "filter_all": "Todas",
        "rec_none": "Não repete", "rec_daily": "Diária", "rec_weekly": "Semanal",
        "expired_prefix": "⏰ Tempo esgotado: ",
        "stats_today": "Hoje", "stats_week": "7 dias", "stats_total": "Total",
        "clear_hist": "🧹 Limpar histórico", "empty_done": "Nada concluído ainda.",
        "rec_interval": "A cada X min",
        "tray_open": "Abrir", "tray_pause": "Pausar bolinhas", "tray_quit": "Sair",
        "tip_color": "Escolha a cor da bolinha",
        "tip_size": "Tamanho da bolinha na tela",
        "tip_dur": "Quanto tempo a nota fica na tela (0 = até você fechar)",
        "tip_rec": "Quando a nota deve voltar sozinha",
        "tip_rec_e": "Intervalo em minutos para a nota reaparecer",
        "tip_cat": "Agrupe notas por assunto (ex.: trabalho, casa)",
        "tip_urgent": "Faz a bolinha pulsar com anel vermelho",
        "tip_launch": "Cria a bolinha na tela",
        "tip_water": "Lembrete de beber água no intervalo ao lado",
        "tip_stretch": "Lembrete de alongar no intervalo ao lado",
        "tip_interval_e": "Intervalo em minutos entre os lembretes",
        "tip_pause": "Congela o movimento de todas as bolinhas",
        "tip_filter": "Mostra só as notas desta categoria",
        "tip_sound": "Liga/desliga os sons",
        "tip_notif": "Liga/desliga as notificações do Windows",
        "tip_tutorial": "Como usar o Dodoit",
        "tip_done": "Marcar como concluída",
        "tip_snooze": "Esconder por 5 minutos",
        "tip_edit": "Editar texto, cor, urgência e categoria",
        "tip_del": "Apagar esta nota",
        "tip_clear": "Apaga todo o histórico de concluídas",
        "tutorial_btn": "❓ Tutorial", "tutorial_title": "Como usar o Dodoit",
        "tutorial_text": (
            "Bem-vindo ao Dodoit! 🟡\n\n"
            "▸ CRIAR UMA NOTA\n"
            "Digite o texto, escolha a cor, o tamanho da bolinha e (opcional) uma duração "
            "em minutos. Clique em “Lançar Nota” e ela vira uma bolinha flutuante na sua tela.\n\n"
            "▸ BOTÕES DA BOLINHA\n"
            "✓  Concluir — marca como feita, toca um som e guarda no histórico.\n"
            "💤  Soneca — esconde por 5 minutos e volta sozinha.\n"
            "✕  Fechar — dispensa a nota.\n\n"
            "▸ URGENTE E CATEGORIA\n"
            "Ligue “‼ Urgente” para a bolinha pulsar com anel vermelho. Use categorias "
            "(ex.: trabalho, casa) para organizar e filtrar na lista.\n\n"
            "▸ RECORRÊNCIA\n"
            "“A cada X min” faz a nota voltar sozinha no intervalo que você digitar — "
            "ideal para lembretes repetidos. Diária ou Semanal trazem a nota de volta "
            "no mesmo horário.\n\n"
            "▸ ÁGUA E ALONGAR 💧🧘\n"
            "Botões de lembrete prontos. Digite o intervalo em minutos ao lado de cada um. "
            "Se você demorar a fechá-los, eles ficam cada vez mais rápidos!\n\n"
            "▸ PAINEL\n"
            "Aba 📋 mostra as ativas (com filtro e ⏸ para pausar o movimento de todas). "
            "Aba ✅ mostra as concluídas e suas estatísticas (hoje / 7 dias / total).\n\n"
            "▸ SONS E NOTIFICAÇÕES 🔊🔔\n"
            "Ative ou desative pelos botões ao lado do idioma.\n\n"
            "▸ BANDEJA (relógio do Windows)\n"
            "Fechar a janela minimiza para a bandeja — o app continua rodando. Clique duas "
            "vezes no ícone para reabrir, ou clique com o botão direito para pausar todas "
            "as bolinhas sem abrir o painel.\n\n"
            "▸ DICA\n"
            "Passe o mouse sobre qualquer botão para ver o que ele faz."
        )
    },
    "EN": {
        "title": "New Note", "color_btn": "Pick color", "text_label": "Text:",
        "size_label": "Size", "repeat_label": "Duration (min):",
        "launch_btn": "＋  Launch Note", "water_btn": "💧  WATER",
        "manage_label": "Active / Scheduled", "delete_btn": "Delete",
        "water_text": "DRINK WATER! 💧", "lang_label": "Language:",
        "stretch_btn": "🧘  STRETCH", "stretch_text": "STRETCH! 🧘",
        "appearance_label": "Theme:", "empty_list": "No active notes yet.",
        "size_p": "Small", "size_m": "Medium", "size_g": "Large",
        "text_placeholder": "What can't you forget?",
        "edit_title": "Edit Note", "save_btn": "Save",
        "urgent_label": "‼ Urgent", "category_label": "Category (optional):",
        "filter_all": "All",
        "rec_none": "Once", "rec_daily": "Daily", "rec_weekly": "Weekly",
        "expired_prefix": "⏰ Time's up: ",
        "stats_today": "Today", "stats_week": "7 days", "stats_total": "Total",
        "clear_hist": "🧹 Clear history", "empty_done": "Nothing done yet.",
        "rec_interval": "Every X min",
        "tray_open": "Open", "tray_pause": "Pause balls", "tray_quit": "Quit",
        "tip_color": "Pick the ball color",
        "tip_size": "Ball size on screen",
        "tip_dur": "How long the note stays on screen (0 = until you close it)",
        "tip_rec": "When the note should come back on its own",
        "tip_rec_e": "Interval in minutes for the note to reappear",
        "tip_cat": "Group notes by subject (e.g. work, home)",
        "tip_urgent": "Makes the ball pulse with a red ring",
        "tip_launch": "Creates the ball on screen",
        "tip_water": "Drink water reminder at the interval beside it",
        "tip_stretch": "Stretch reminder at the interval beside it",
        "tip_interval_e": "Interval in minutes between reminders",
        "tip_pause": "Freezes the movement of every ball",
        "tip_filter": "Show only notes from this category",
        "tip_sound": "Turn sounds on/off",
        "tip_notif": "Turn Windows notifications on/off",
        "tip_tutorial": "How to use Dodoit",
        "tip_done": "Mark as completed",
        "tip_snooze": "Hide for 5 minutes",
        "tip_edit": "Edit text, color, urgency and category",
        "tip_del": "Delete this note",
        "tip_clear": "Erases the whole completed history",
        "tutorial_btn": "❓ Tutorial", "tutorial_title": "How to use Dodoit",
        "tutorial_text": (
            "Welcome to Dodoit! 🟡\n\n"
            "▸ CREATE A NOTE\n"
            "Type the text, pick a color, the ball size and (optional) a duration in "
            "minutes. Click “Launch Note” and it becomes a floating ball on your screen.\n\n"
            "▸ BALL BUTTONS\n"
            "✓  Complete — marks it done, plays a sound and saves it to history.\n"
            "💤  Snooze — hides it for 5 minutes, then it comes back.\n"
            "✕  Close — dismisses the note.\n\n"
            "▸ URGENT AND CATEGORY\n"
            "Turn on “‼ Urgent” to make the ball pulse with a red ring. Use categories "
            "(e.g. work, home) to organize and filter the list.\n\n"
            "▸ RECURRENCE\n"
            "“Every X min” brings the note back at the interval you type — perfect for "
            "repeating reminders. Daily or Weekly bring it back at the same time.\n\n"
            "▸ WATER AND STRETCH 💧🧘\n"
            "Ready-made reminders. Type the interval in minutes next to each one. "
            "The longer you take to close them, the faster they get!\n\n"
            "▸ PANEL\n"
            "The 📋 tab shows active notes (with a filter and ⏸ to pause all movement). "
            "The ✅ tab shows completed notes and your stats (today / 7 days / total).\n\n"
            "▸ SOUNDS AND NOTIFICATIONS 🔊🔔\n"
            "Toggle them with the buttons next to the language selector.\n\n"
            "▸ TRAY (Windows clock area)\n"
            "Closing the window minimizes it to the tray — the app keeps running. Double-click "
            "the icon to reopen, or right-click it to pause every ball without opening the panel.\n\n"
            "▸ TIP\n"
            "Hover over any button to see what it does."
        )
    }
}

# --- Dica flutuante ao passar o mouse ---
class Tooltip:
    DELAY = 450  # ms

    def __init__(self, widget, text_fn):
        self.widget = widget
        self.text_fn = text_fn if callable(text_fn) else (lambda: text_fn)
        self.tip = None
        self.job = None
        self._bind_all(widget)

    def _bind_all(self, w):
        # CustomTkinter desenha em filhos internos: precisa ouvir o widget e seus filhos.
        # Alguns widgets do CTk não aceitam bind — nesses, os filhos resolvem.
        try:
            w.bind("<Enter>", self._schedule, add="+")
            w.bind("<Leave>", self._hide, add="+")
            w.bind("<ButtonPress>", self._hide, add="+")
        except Exception:
            pass
        try:
            children = w.winfo_children()
        except Exception:
            return
        for child in children:
            self._bind_all(child)

    def _schedule(self, _=None):
        self._cancel()
        self.job = self.widget.after(self.DELAY, self._show)

    def _cancel(self):
        if self.job:
            try: self.widget.after_cancel(self.job)
            except: pass
            self.job = None

    def _show(self):
        if self.tip or not self.widget.winfo_exists():
            return
        text = self.text_fn()
        if not text:
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
        self.tip = tk.Toplevel(self.widget)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        frame = tk.Frame(self.tip, bg="#111827", padx=1, pady=1)
        frame.pack()
        tk.Label(frame, text=text, bg="#1f2937", fg="#f9fafb", justify="left",
                 font=("Segoe UI", 9), padx=8, pady=4, wraplength=260).pack()
        self.tip.update_idletasks()
        w = self.tip.winfo_width()
        sw = self.tip.winfo_screenwidth()
        self.tip.geometry(f"+{max(4, min(x - w // 2, sw - w - 4))}+{y}")

    def _hide(self, _=None):
        self._cancel()
        if self.tip:
            try: self.tip.destroy()
            except: pass
            self.tip = None


# --- Bolinha flutuante (mantém a lógica original que já funciona) ---
class PostItBall(tk.Toplevel):
    def __init__(self, parent, text, color, manager, start_time=None, duration_min=0, size=100, is_water=False,
                 priority=False, category="", recurrence="none", interval_min=30):
        super().__init__(parent)
        self.manager = manager
        self.text = text
        self.color = color
        self.start_time = start_time or time.time()
        self.duration_min = duration_min
        self.size = size
        self.is_water = is_water
        self.priority = priority
        self.category = category
        self.recurrence = recurrence
        self.interval_min = max(1, int(interval_min or 30))
        self.paused = False
        self.is_exploding = False
        self.is_sleeping = False

        self.expiry_time = self.start_time + (duration_min * 60) if duration_min > 0 else None
        self.vw, self.vh, self.vl, self.vt = get_virtual_desktop_size()

        self.overrideredirect(True)
        self.attributes("-topmost", True, "-alpha", 0.92, "-transparentcolor", KEY_COLOR)

        self.x = random.randint(self.vl, self.vl + self.vw - self.size)
        self.y = random.randint(self.vt, self.vt + self.vh - self.size)
        self.geometry(f"{self.size}x{self.size}+{int(self.x)}+{int(self.y)}")

        self.canvas = tk.Canvas(self, width=self.size, height=self.size, bg=KEY_COLOR, highlightthickness=0)
        self.canvas.pack()
        # bolinha renderizada com PIL (urgente = vários frames pulsando)
        self._build_images()
        self.circle = self.canvas.create_image(0, 0, image=self._frames[0], anchor="nw")

        f_sz = 9 if self.size <= 100 else (13 if self.size <= 150 else 17)
        self.label = tk.Label(self.canvas, text=text, bg=color, fg=self._text_color(color),
                              wraplength=self.size-24, font=("Segoe UI", f_sz, "bold"))
        self.label.place(relx=0.5, rely=0.4, anchor="center")

        fg = self._text_color(color)
        b_sz = max(7, f_sz - 4)   # botões discretos, bem menores que o texto
        b_opts = dict(bg=color, fg=fg, relief="flat", bd=0, padx=0, pady=0,
                      highlightthickness=0, activebackground=self._lighten(color),
                      activeforeground=fg, cursor="hand2", font=("Segoe UI", b_sz, "bold"))

        self.btn_ok = tk.Button(self.canvas, text="✓", command=self.complete, **b_opts)
        self.btn_ok.place(relx=0.32, rely=0.75, anchor="center")

        self.btn_z = tk.Button(self.canvas, text="💤", command=lambda: self.snooze(5), **b_opts)
        self.btn_z.place(relx=0.50, rely=0.75, anchor="center")

        self.btn_x = tk.Button(self.canvas, text="✕", command=self.handle_close, **b_opts)
        self.btn_x.place(relx=0.68, rely=0.75, anchor="center")

        L = lambda k: (lambda: LANGUAGES[self.manager.lang_var.get()][k])
        Tooltip(self.btn_ok, L("tip_done"))
        Tooltip(self.btn_z, L("tip_snooze"))
        Tooltip(self.btn_x, L("tip_del"))

        self.bind("<Enter>", lambda e: setattr(self, 'paused', True))
        self.bind("<Leave>", lambda e: setattr(self, 'paused', False))

        self.dx, self.dy = random.choice([4, -4]), random.choice([4, -4])
        self.particles = []
        self.visible_since = self.start_time  # p/ acelerar água/alongar não fechados
        self.animate()

    PULSE_FRAMES = 10

    def _build_images(self):
        # Urgente: sequência de frames "respirando"; normal: frame único
        if self.priority:
            self._frames = [self._render_ball_image(p) for p in range(self.PULSE_FRAMES)]
        else:
            self._frames = [self._render_ball_image()]
        self._pulse_i = 0
        self._pulse_tick = 0

    def _render_ball_image(self, phase=None):
        # Renderiza em 4x e reduz com LANCZOS: bordas lisas, sem serrilhado
        scale = 4
        s = self.size * scale
        inset = 4 * scale
        if phase is not None:
            # bolinha respira: cresce e encolhe suavemente
            inset += int((1 + math.sin(phase / self.PULSE_FRAMES * 2 * math.pi)) * 1.6 * scale)

        outline = "#ff2d2d" if self.priority else self._lighten(self.color)
        width = (3 if self.priority else 2) * scale

        layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.ellipse([inset, inset, s - inset, s - inset], fill=self.color, outline=outline, width=width)

        # Borda funde com a cor da própria borda (sem franja cinza da cor-chave)
        small = layer.resize((self.size, self.size), Image.LANCZOS)
        under = Image.new("RGB", (self.size, self.size), outline)
        under.paste(small, (0, 0), small)
        mask = small.getchannel("A").point(lambda a: 255 if a >= 96 else 0)
        img = Image.new("RGB", (self.size, self.size), KEY_RGB)
        img.paste(under, (0, 0), mask)
        return ImageTk.PhotoImage(img)

    def _lighten(self, hexcolor):
        try:
            hexcolor = hexcolor.lstrip('#')
            r, g, b = (int(hexcolor[i:i+2], 16) for i in (0, 2, 4))
            r, g, b = (min(255, int(c + (255 - c) * 0.35)) for c in (r, g, b))
            return f"#{r:02x}{g:02x}{b:02x}"
        except: return "#ffffff"

    def _text_color(self, hexcolor):
        try:
            hexcolor = hexcolor.lstrip('#')
            r, g, b = (int(hexcolor[i:i+2], 16) for i in (0, 2, 4))
            lum = (0.299 * r + 0.587 * g + 0.114 * b)
            return "#111111" if lum > 150 else "#ffffff"
        except: return "#111111"

    def animate(self):
        try:
            if self.is_exploding:
                # a explosão tem seu próprio loop; este é retomado depois
                return

            now = time.time()
            self.lift()
            self.attributes("-topmost", True)

            if self.expiry_time and now >= self.expiry_time:
                if self.is_water:
                    self.is_sleeping = True
                    self.withdraw()
                    self.start_time = now + (self.duration_min * 60)
                    self.expiry_time = self.start_time + (self.duration_min * 60)
                elif self.recurrence == "interval":
                    self._sleep_interval(now)
                elif self.recurrence in ("daily", "weekly"):
                    self._sleep_until_next(now)
                else:
                    self.manager.alert(LANGUAGES[self.manager.lang_var.get()]["expired_prefix"] + self.text)
                    self.start_explosion()
                    return

            if self.is_sleeping and now >= self.start_time:
                self.is_sleeping = False
                self.deiconify()
                self.visible_since = now      # reinicia a aceleração ao reaparecer
                self.manager.alert(self.text)

            if not self.is_sleeping and not self.paused and not self.manager.all_paused:
                step_dx, step_dy = self.dx, self.dy
                # Água/alongar ficam mais agitadas quanto mais tempo sem serem fechadas
                if self.is_water:
                    mult = min(4.0, 1.0 + (now - self.visible_since) / 60.0)
                    step_dx *= mult
                    step_dy *= mult
                self.x += step_dx
                self.y += step_dy
                if self.x + self.size >= self.vl + self.vw or self.x <= self.vl: self.dx *= -1
                if self.y + self.size >= self.vt + self.vh or self.y <= self.vt: self.dy *= -1
                # mantém dentro da tela mesmo em alta velocidade
                self.x = max(self.vl, min(self.x, self.vl + self.vw - self.size))
                self.y = max(self.vt, min(self.y, self.vt + self.vh - self.size))
                self.geometry(f"+{int(self.x)}+{int(self.y)}")

                # pulso da nota urgente
                if len(self._frames) > 1:
                    self._pulse_tick += 1
                    if self._pulse_tick % 3 == 0:
                        self._pulse_i = (self._pulse_i + 1) % len(self._frames)
                        self.canvas.itemconfig(self.circle, image=self._frames[self._pulse_i])

            self.after(20, self.animate)
        except: pass

    def start_explosion(self, after="destroy"):
        if self.is_exploding:
            return
        self.is_exploding = True
        self._after_explode = after
        self.canvas.itemconfig(self.circle, state='hidden')
        self.label.place_forget()
        self.btn_x.place_forget()
        self.btn_z.place_forget()
        self.btn_ok.place_forget()
        c = self.size / 2
        light = self._lighten(self.color)
        for _ in range(26):
            r = random.uniform(5, 13)
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(1.5, 6.0)
            col = random.choice([self.color, self.color, light])
            p = {'x': c, 'y': c, 'r': r,
                 'vx': math.cos(angle) * speed, 'vy': math.sin(angle) * speed, 'col': col}
            p['id'] = self.canvas.create_oval(p['x'] - r, p['y'] - r, p['x'] + r, p['y'] + r,
                                              fill=col, outline="")
            self.particles.append(p)
        self.animate_explosion()

    def animate_explosion(self):
        active = False
        for p in self.particles:
            if p['r'] > 0.5:
                active = True
                p['vx'] *= 0.985                     # atrito leve
                p['vy'] = p['vy'] * 0.985 + 0.15     # gravidade suave
                p['x'] += p['vx']; p['y'] += p['vy']
                p['r'] *= 0.955                      # encolhe devagar até sumir
                self.canvas.coords(p['id'], p['x'] - p['r'], p['y'] - p['r'],
                                   p['x'] + p['r'], p['y'] + p['r'])
        if active:
            self.after(28, self.animate_explosion)
        else:
            self._finish_explosion()

    def _finish_explosion(self):
        for p in self.particles:
            self.canvas.delete(p['id'])
        self.particles = []
        if self._after_explode == "destroy":
            self.destroy_and_remove()
            return
        # Recorrentes: restaura o visual e dorme até o próximo ciclo
        self.canvas.itemconfig(self.circle, state='normal')
        self.label.place(relx=0.5, rely=0.4, anchor="center")
        self.btn_ok.place(relx=0.28, rely=0.76, anchor="center")
        self.btn_z.place(relx=0.50, rely=0.76, anchor="center")
        self.btn_x.place(relx=0.72, rely=0.76, anchor="center")
        self.is_exploding = False
        now = time.time()
        if self._after_explode == "sleep_water":
            self.is_sleeping = True
            self.start_time = now + self.duration_min * 60
            self.expiry_time = self.start_time + self.duration_min * 60
            self.withdraw()
        elif self._after_explode == "sleep_interval":
            self._sleep_interval(now)
        else:  # sleep_next (diária/semanal)
            self._sleep_until_next(now)
        self.animate()

    def snooze(self, minutes=5):
        # Esconde a bolinha por N minutos; empurra a expiração junto
        now = time.time()
        self.is_sleeping = True
        self.start_time = now + minutes * 60
        if self.expiry_time:
            self.expiry_time += minutes * 60
        self.withdraw()

    def apply_edit(self, text, color, priority=None, category=None):
        self.text = text
        self.color = color
        if priority is not None: self.priority = priority
        if category is not None: self.category = category
        self._build_images()
        self.canvas.itemconfig(self.circle, image=self._frames[0])
        fg = self._text_color(color)
        self.label.configure(text=text, bg=color, fg=fg)
        for b in (self.btn_x, self.btn_z, self.btn_ok):
            b.configure(bg=color, fg=fg, activebackground=self._lighten(color))

    def _sleep_interval(self, now=None):
        # Dorme N minutos e reaparece (nota-lembrete recorrente por intervalo)
        now = now or time.time()
        self.start_time = now + self.interval_min * 60
        self.expiry_time = self.start_time + self.duration_min * 60 if self.duration_min > 0 else None
        self.is_sleeping = True
        self.withdraw()

    def _sleep_until_next(self, now=None):
        # Dorme até a próxima ocorrência (mesmo horário, +1 dia ou +7 dias)
        now = now or time.time()
        period = 86400 if self.recurrence == "daily" else 604800
        while self.start_time <= now:
            self.start_time += period
        self.expiry_time = self.start_time + self.duration_min * 60 if self.duration_min > 0 else None
        self.is_sleeping = True
        self.withdraw()

    def _explode_dest(self):
        # Destino pós-explosão conforme o tipo da nota
        if self.is_water: return "sleep_water"
        if self.recurrence == "interval": return "sleep_interval"
        if self.recurrence in ("daily", "weekly"): return "sleep_next"
        return "destroy"

    def complete(self):
        # Marca como concluída: vai pro histórico e explode; recorrentes voltam depois
        self.manager.log_done(self)
        self.start_explosion(self._explode_dest())

    def handle_close(self):
        # Fechar também explode; recorrentes dormem até o próximo ciclo
        self.start_explosion(self._explode_dest())

    def destroy_and_remove(self):
        self.manager.remove_note(self)
        self.destroy()


# --- Painel de controle (novo visual em CustomTkinter) ---
class AppManager:
    def __init__(self):
        register_app_identity()
        ensure_autostart()
        self.root = ctk.CTk()
        self.root.title(WINDOW_TITLE)
        self.root.geometry("400x880")
        self.root.minsize(380, 720)
        try:
            self.root.iconbitmap(resource_path("icone.ico"))
        except: pass

        self.notes = []
        self.history = []
        self.all_paused = False
        self.selected_color = "#ffe066"
        self.size_var = tk.IntVar(value=100)
        self.lang_var = tk.StringVar(value=detect_windows_lang())
        self.root.protocol('WM_DELETE_WINDOW', self.root.withdraw)

        self._build_ui()
        self._build_tooltips()
        self.load_data()
        self.update_ui()
        threading.Thread(target=self.create_tray, daemon=True).start()
        self.root.mainloop()

    def _build_ui(self):
        # Cabeçalho
        header = ctk.CTkFrame(self.root, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(18, 6))
        ctk.CTkLabel(header, text="🟡  Dodoit", font=ctk.CTkFont(size=26, weight="bold")).pack(side="left")

        top_right = ctk.CTkFrame(header, fg_color="transparent")
        top_right.pack(side="right")
        self.tut_btn = ctk.CTkButton(top_right, text="", width=90, height=28, corner_radius=8,
                                     font=ctk.CTkFont(size=12),
                                     fg_color="transparent", border_width=1,
                                     text_color=("gray10", "gray90"), command=self.show_tutorial)
        self.tut_btn.pack(side="left", padx=(0, 10))
        self.appear_lbl = ctk.CTkLabel(top_right, text="", font=ctk.CTkFont(size=11))
        self.appear_lbl.pack(side="left", padx=(0, 6))
        self.appear_menu = ctk.CTkOptionMenu(top_right, values=["Dark", "Light", "System"], width=90,
                                             command=self._change_appearance)
        self.appear_menu.set("Dark")
        self.appear_menu.pack(side="left")

        # Card do formulário
        card = ctk.CTkFrame(self.root, corner_radius=16)
        card.pack(fill="x", padx=20, pady=10)

        self.t_l = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=15, weight="bold"))
        self.t_l.pack(anchor="w", padx=18, pady=(12, 6))

        # Texto
        self.entry = ctk.CTkEntry(card, height=40, corner_radius=10)
        self.entry.pack(fill="x", padx=18, pady=(0, 8))

        # Cor
        color_row = ctk.CTkFrame(card, fg_color="transparent")
        color_row.pack(fill="x", padx=18, pady=(0, 8))
        self.color_swatch = ctk.CTkFrame(color_row, width=40, height=40, corner_radius=10,
                                         fg_color=self.selected_color)
        self.color_swatch.pack(side="left")
        self.color_swatch.pack_propagate(False)
        self.c_btn = ctk.CTkButton(color_row, text="", corner_radius=10, height=40,
                                   command=self.pick_color, fg_color="transparent",
                                   border_width=1, text_color=("gray10", "gray90"))
        self.c_btn.pack(side="left", fill="x", expand=True, padx=(10, 0))

        # Tamanho (segmented)
        self.sz_l = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=12), anchor="w")
        self.sz_l.pack(anchor="w", padx=18)
        self.size_seg = ctk.CTkSegmentedButton(card, values=["P", "M", "G"], command=self._on_size)
        self.size_seg.set("P")
        self.size_seg.pack(fill="x", padx=18, pady=(4, 8))

        # Duração
        self.d_l = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=12), anchor="w")
        self.d_l.pack(anchor="w", padx=18)
        d_row = ctk.CTkFrame(card, fg_color="transparent")
        d_row.pack(fill="x", padx=18, pady=(4, 10))
        self.d_e = ctk.CTkEntry(d_row, width=90, height=36, corner_radius=10, justify="center")
        self.d_e.insert(0, "0")
        self.d_e.pack(side="left")
        self._rec_idx = 0
        self.rec_menu = ctk.CTkOptionMenu(d_row, values=["—"], height=36,
                                          font=ctk.CTkFont(size=12), command=self._on_rec)
        self.rec_menu.pack(side="left", fill="x", expand=True, padx=(10, 0))
        # aparece só quando a recorrência é "a cada X min"
        self.rec_e = ctk.CTkEntry(d_row, width=58, height=36, corner_radius=10, justify="center")
        self.rec_e.insert(0, "30")

        # Urgente + categoria
        self.cat_l = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=12), anchor="w")
        self.cat_l.pack(anchor="w", padx=18)
        pc_row = ctk.CTkFrame(card, fg_color="transparent")
        pc_row.pack(fill="x", padx=18, pady=(4, 10))
        self.cat_cb = ctk.CTkComboBox(pc_row, values=[""], height=36, corner_radius=10)
        self.cat_cb.set("")
        self.cat_cb.pack(side="left", fill="x", expand=True)
        self.urgent_sw = ctk.CTkSwitch(pc_row, text="", progress_color="#ef4444")
        self.urgent_sw.pack(side="left", padx=(12, 0))

        # Botões
        self.ln_b = ctk.CTkButton(card, text="", height=44, corner_radius=12,
                                  font=ctk.CTkFont(size=14, weight="bold"),
                                  fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.add_note)
        self.ln_b.pack(fill="x", padx=18, pady=(0, 8))

        wt_row = ctk.CTkFrame(card, fg_color="transparent")
        wt_row.pack(fill="x", padx=18, pady=(0, 8))
        self.wt_b = ctk.CTkButton(wt_row, text="", height=40, corner_radius=12,
                                  font=ctk.CTkFont(size=13, weight="bold"),
                                  fg_color=WATER_COLOR, hover_color=WATER_HOVER, command=self.add_water)
        self.wt_b.pack(side="left", fill="x", expand=True)
        self.wt_e = ctk.CTkEntry(wt_row, width=56, height=40, corner_radius=10, justify="center")
        self.wt_e.insert(0, "30")
        self.wt_e.pack(side="left", padx=(8, 4))
        ctk.CTkLabel(wt_row, text="min", font=ctk.CTkFont(size=12)).pack(side="left")

        # Alongar (intervalo definido pelo usuário)
        st_row = ctk.CTkFrame(card, fg_color="transparent")
        st_row.pack(fill="x", padx=18, pady=(0, 16))
        self.st_b = ctk.CTkButton(st_row, text="", height=40, corner_radius=12,
                                  font=ctk.CTkFont(size=13, weight="bold"),
                                  fg_color=STRETCH_COLOR, hover_color=STRETCH_HOVER, command=self.add_stretch)
        self.st_b.pack(side="left", fill="x", expand=True)
        self.st_e = ctk.CTkEntry(st_row, width=56, height=40, corner_radius=10, justify="center")
        self.st_e.insert(0, "60")
        self.st_e.pack(side="left", padx=(8, 4))
        ctk.CTkLabel(st_row, text="min", font=ctk.CTkFont(size=12)).pack(side="left")
        st_row.pack_configure(pady=(0, 12))

        # Idioma + som + notificações
        lang_row = ctk.CTkFrame(self.root, fg_color="transparent")
        lang_row.pack(fill="x", padx=20)
        self.l_l = ctk.CTkLabel(lang_row, text="", font=ctk.CTkFont(size=12))
        self.l_l.pack(side="left")
        self.l_m = ctk.CTkOptionMenu(lang_row, values=list(LANGUAGES.keys()), width=110,
                                     variable=self.lang_var, command=self.update_ui)
        self.l_m.pack(side="left", padx=8)
        self.notif_sw = ctk.CTkSwitch(lang_row, text="🔔", width=64, command=self.save_data)
        self.notif_sw.select()
        self.notif_sw.pack(side="right")
        self.sound_sw = ctk.CTkSwitch(lang_row, text="🔊", width=64, command=self.save_data)
        self.sound_sw.select()
        self.sound_sw.pack(side="right", padx=(0, 4))

        # Rodapé (link pro site do estúdio)
        footer = ctk.CTkLabel(self.root, text="By Studio Guerra",
                              font=ctk.CTkFont(size=11, underline=True),
                              text_color=("gray40", "gray60"), cursor="hand2")
        footer.pack(side="bottom", pady=(2, 10))
        footer.bind("<Button-1>", lambda e: webbrowser.open("https://guerra3d.com"))

        # Abas: 📋 ativas / ✅ concluídas
        self.tabs = ctk.CTkTabview(self.root, corner_radius=14)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=(8, 4))
        tab_a = self.tabs.add("📋")
        tab_d = self.tabs.add("✅")

        m_row = ctk.CTkFrame(tab_a, fg_color="transparent")
        m_row.pack(fill="x", pady=(2, 4))
        self.pause_btn = ctk.CTkButton(m_row, text="⏸", width=40, height=28, corner_radius=8,
                                       font=ctk.CTkFont(size=13),
                                       fg_color="transparent", border_width=1,
                                       text_color=("gray10", "gray90"), command=self.toggle_pause)
        self.pause_btn.pack(side="right")
        self.filter_menu = ctk.CTkOptionMenu(m_row, values=["—"], width=130, height=28,
                                             font=ctk.CTkFont(size=11),
                                             command=lambda v: self.update_list())
        self.filter_menu.pack(side="left")
        self.list_frame = ctk.CTkScrollableFrame(tab_a, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True)

        # Concluídas: estatísticas + histórico
        stats_row = ctk.CTkFrame(tab_d, fg_color="transparent")
        stats_row.pack(fill="x", pady=(2, 6))
        self.stat_vals, self.stat_caps = [], []
        for i in range(3):
            box = ctk.CTkFrame(stats_row, corner_radius=10)
            box.pack(side="left", fill="x", expand=True, padx=(0 if i == 0 else 6, 0))
            v = ctk.CTkLabel(box, text="0", font=ctk.CTkFont(size=18, weight="bold"))
            v.pack(pady=(6, 0))
            cp = ctk.CTkLabel(box, text="", font=ctk.CTkFont(size=10), text_color="gray")
            cp.pack(pady=(0, 6))
            self.stat_vals.append(v)
            self.stat_caps.append(cp)
        self.hist_frame = ctk.CTkScrollableFrame(tab_d, fg_color="transparent")
        self.hist_frame.pack(fill="both", expand=True)
        self.clear_btn = ctk.CTkButton(tab_d, text="", height=30, corner_radius=8,
                                       font=ctk.CTkFont(size=11),
                                       fg_color="transparent", border_width=1,
                                       text_color=("gray10", "gray90"), command=self.clear_history)
        self.clear_btn.pack(fill="x", pady=(6, 2))

    # --- ações de UI ---
    def _change_appearance(self, mode):
        ctk.set_appearance_mode(mode.lower())

    def _on_size(self, value):
        self.size_var.set({"P": 100, "M": 150, "G": 200}[value])

    def update_ui(self, *args):
        l = LANGUAGES[self.lang_var.get()]
        self.l_l.configure(text=l["lang_label"])
        self.appear_lbl.configure(text=l["appearance_label"])
        self.tut_btn.configure(text=l["tutorial_btn"])
        self.t_l.configure(text=l["title"])
        self.c_btn.configure(text=l["color_btn"])
        self.sz_l.configure(text=l["size_label"])
        self.d_l.configure(text=l["repeat_label"])
        self.ln_b.configure(text=l["launch_btn"])
        self.wt_b.configure(text=l["water_btn"])
        self.st_b.configure(text=l["stretch_btn"])
        self.entry.configure(placeholder_text=l["text_placeholder"])
        self.urgent_sw.configure(text=l["urgent_label"])
        self.cat_l.configure(text=l["category_label"])
        self._lang = self.lang_var.get()          # cópia segura p/ a thread da bandeja
        rec_labels = [l["rec_none"], l["rec_interval"], l["rec_daily"], l["rec_weekly"]]
        self.rec_menu.configure(values=rec_labels)
        self.rec_menu.set(rec_labels[self._rec_idx])
        if getattr(self, 'tray', None):
            try: self.tray.update_menu()
            except: pass
        self.clear_btn.configure(text=l["clear_hist"])
        for cp, key in zip(self.stat_caps, ("stats_today", "stats_week", "stats_total")):
            cp.configure(text=l[key])
        self.update_list()
        self.update_history()

    def pick_color(self):
        c = colorchooser.askcolor(color=self.selected_color)[1]
        if c:
            self.selected_color = c
            self.color_swatch.configure(fg_color=c)

    def _build_tooltips(self):
        # Dica em cada controle, sempre no idioma atual
        L = lambda k: (lambda: LANGUAGES[self.lang_var.get()][k])
        for widget, key in ((self.tut_btn, "tip_tutorial"), (self.c_btn, "tip_color"),
                            (self.size_seg, "tip_size"), (self.d_e, "tip_dur"),
                            (self.rec_menu, "tip_rec"), (self.rec_e, "tip_rec_e"),
                            (self.cat_cb, "tip_cat"), (self.urgent_sw, "tip_urgent"),
                            (self.ln_b, "tip_launch"), (self.wt_b, "tip_water"),
                            (self.wt_e, "tip_interval_e"), (self.st_b, "tip_stretch"),
                            (self.st_e, "tip_interval_e"), (self.sound_sw, "tip_sound"),
                            (self.notif_sw, "tip_notif"), (self.pause_btn, "tip_pause"),
                            (self.filter_menu, "tip_filter"), (self.clear_btn, "tip_clear")):
            Tooltip(widget, L(key))

    def _on_rec(self, value):
        try: self._rec_idx = list(self.rec_menu.cget("values")).index(value)
        except: self._rec_idx = 0
        # o campo de minutos só faz sentido na recorrência por intervalo
        if self.REC_CODES[self._rec_idx] == "interval":
            self.rec_e.pack(side="left", padx=(8, 0))
        else:
            self.rec_e.pack_forget()

    def alert(self, text):
        # Som + notificação nativa (via ícone da bandeja)
        if self.sound_sw.get() == 1:
            try: winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
            except: pass
        if self.notif_sw.get() == 1 and getattr(self, 'tray', None):
            try: self.tray.notify(text, "Dodoit")
            except: pass

    def show_tutorial(self):
        l = LANGUAGES[self.lang_var.get()]
        dlg = ctk.CTkToplevel(self.root)
        dlg.title(l["tutorial_title"])
        dlg.geometry("440x560")
        dlg.attributes("-topmost", True)
        try:
            dlg.iconbitmap(resource_path("icone.ico"))
        except: pass

        ctk.CTkLabel(dlg, text=l["tutorial_title"],
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(16, 8), padx=20, anchor="w")
        box = ctk.CTkScrollableFrame(dlg, corner_radius=12)
        box.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        ctk.CTkLabel(box, text=l["tutorial_text"], justify="left", anchor="w",
                     wraplength=380, font=ctk.CTkFont(size=13)).pack(fill="x", padx=8, pady=6)
        ctk.CTkButton(dlg, text="OK", height=38, corner_radius=12,
                      font=ctk.CTkFont(size=13, weight="bold"),
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=dlg.destroy).pack(fill="x", padx=16, pady=(0, 16))
        dlg.after(200, dlg.grab_set)

    def toggle_pause(self):
        self.all_paused = not self.all_paused
        self.pause_btn.configure(text="▶" if self.all_paused else "⏸")
        if getattr(self, 'tray', None):
            try: self.tray.update_menu()
            except: pass

    def log_done(self, n):
        self.history.append({"text": n.text, "cat": n.category, "color": n.color, "done": time.time()})
        self.history = self.history[-500:]
        if self.sound_sw.get() == 1:
            try:
                if os.path.exists(DONE_SOUND):
                    winsound.PlaySound(DONE_SOUND, winsound.SND_FILENAME | winsound.SND_ASYNC)
                else:
                    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
            except: pass
        self.save_data()
        self.update_history()

    def clear_history(self):
        self.history = []
        self.save_data()
        self.update_history()

    def update_history(self):
        l = LANGUAGES[self.lang_var.get()]
        now = time.time()
        lt = time.localtime(now)
        midnight = now - lt.tm_hour * 3600 - lt.tm_min * 60 - lt.tm_sec
        vals = [sum(1 for h in self.history if h["done"] >= midnight),
                sum(1 for h in self.history if h["done"] >= now - 7 * 86400),
                len(self.history)]
        for v_lbl, v in zip(self.stat_vals, vals):
            v_lbl.configure(text=str(v))

        for w in self.hist_frame.winfo_children(): w.destroy()
        if not self.history:
            ctk.CTkLabel(self.hist_frame, text=l["empty_done"], text_color="gray",
                         font=ctk.CTkFont(size=12)).pack(pady=20)
            return
        for h in reversed(self.history[-50:]):
            row = ctk.CTkFrame(self.hist_frame, corner_radius=10)
            row.pack(fill="x", pady=3, padx=2)
            dot = ctk.CTkFrame(row, width=12, height=12, corner_radius=6,
                               fg_color=h.get("color", "#888888"))
            dot.pack(side="left", padx=(10, 8), pady=8)
            dot.pack_propagate(False)
            txt = h["text"] if len(h["text"]) <= 22 else h["text"][:22] + "…"
            ctk.CTkLabel(row, text=txt, anchor="w", font=ctk.CTkFont(size=12)).pack(
                side="left", fill="x", expand=True)
            ctk.CTkLabel(row, text=time.strftime("%d/%m %H:%M", time.localtime(h["done"])),
                         font=ctk.CTkFont(size=10), text_color="gray").pack(side="right", padx=10)

    def edit_note(self, n):
        l = LANGUAGES[self.lang_var.get()]
        dlg = ctk.CTkToplevel(self.root)
        dlg.title(l["edit_title"])
        dlg.geometry("320x270")
        dlg.attributes("-topmost", True)
        dlg.grab_set()

        entry = ctk.CTkEntry(dlg, height=40, corner_radius=10)
        entry.pack(fill="x", padx=16, pady=(18, 10))
        entry.insert(0, n.text)

        tmp = {"color": n.color}
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 12))
        swatch = ctk.CTkFrame(row, width=36, height=36, corner_radius=10, fg_color=n.color)
        swatch.pack(side="left")
        swatch.pack_propagate(False)

        def pick():
            c = colorchooser.askcolor(color=tmp["color"], parent=dlg)[1]
            if c:
                tmp["color"] = c
                swatch.configure(fg_color=c)

        ctk.CTkButton(row, text=l["color_btn"], height=36, corner_radius=10,
                      fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90"), command=pick).pack(
            side="left", fill="x", expand=True, padx=(10, 0))

        # urgente + categoria
        pc = ctk.CTkFrame(dlg, fg_color="transparent")
        pc.pack(fill="x", padx=16, pady=(0, 12))
        cats = sorted({x.category for x in self.notes if x.category})
        cat_cb = ctk.CTkComboBox(pc, values=[""] + cats, height=36, corner_radius=10)
        cat_cb.set(n.category)
        cat_cb.pack(side="left", fill="x", expand=True)
        sw = ctk.CTkSwitch(pc, text=l["urgent_label"], progress_color="#ef4444")
        if n.priority: sw.select()
        sw.pack(side="left", padx=(12, 0))

        def do_save():
            n.apply_edit(entry.get() or n.text, tmp["color"], sw.get() == 1, cat_cb.get().strip())
            self.save_data()
            self.update_list()
            dlg.destroy()

        ctk.CTkButton(dlg, text=l["save_btn"], height=40, corner_radius=12,
                      font=ctk.CTkFont(size=13, weight="bold"),
                      fg_color=ACCENT, hover_color=ACCENT_HOVER, command=do_save).pack(
            fill="x", padx=16, pady=(0, 16))

    def add_water(self):
        l = LANGUAGES[self.lang_var.get()]
        try: interval = max(1, int(self.wt_e.get()))
        except: interval = 30
        self.add_note(text=l["water_text"], color=WATER_COLOR, dur=interval, sz=250, is_w=True,
                      prio=False, cat="", rec="none")

    def add_stretch(self):
        l = LANGUAGES[self.lang_var.get()]
        try: interval = max(1, int(self.st_e.get()))
        except: interval = 60
        self.add_note(text=l["stretch_text"], color=STRETCH_COLOR, dur=interval, sz=250, is_w=True,
                      prio=False, cat="", rec="none")

    REC_CODES = ["none", "interval", "daily", "weekly"]

    def add_note(self, text=None, color=None, start=None, dur=None, sz=None, is_w=False, save=True,
                 prio=None, cat=None, rec=None, iv=None):
        if text is None: text = self.entry.get() or "Nota"
        if dur is None:
            try: dur = int(self.d_e.get())
            except: dur = 0
        if prio is None: prio = self.urgent_sw.get() == 1
        if cat is None: cat = self.cat_cb.get().strip()
        if rec is None: rec = self.REC_CODES[self._rec_idx]
        if iv is None:
            try: iv = max(1, int(self.rec_e.get()))
            except: iv = 30

        # Água/Alongar são únicas (identificadas pela cor): nunca duplica —
        # nem em cliques repetidos, nem ao carregar um save com duplicatas
        if is_w:
            for ex in self.notes:
                if ex.is_water and ex.color == color:
                    if save:  # clique do usuário: reinicia o ciclo e traz de volta agora
                        ex.duration_min = dur or ex.duration_min
                        ex.start_time = time.time()
                        ex.expiry_time = ex.start_time + ex.duration_min * 60
                        ex.visible_since = ex.start_time
                        ex.apply_edit(text, ex.color)  # atualiza o texto pro idioma atual
                        if ex.is_sleeping:
                            ex.is_sleeping = False
                            ex.deiconify()
                    return

        n = PostItBall(self.root, text, color or self.selected_color, self, start, dur,
                       sz or self.size_var.get(), is_w, prio, cat, rec, iv)
        self.notes.append(n)
        if save:
            self.save_data()
            self.entry.delete(0, "end")
            self.urgent_sw.deselect()
        self.update_list()

    def save_data(self):
        data = {"lang": self.lang_var.get(),
                "sound": self.sound_sw.get() == 1, "notif": self.notif_sw.get() == 1,
                "history": self.history,
                "notes": [{"text": n.text, "color": n.color, "start": n.start_time,
                           "dur": n.duration_min, "sz": n.size, "w": n.is_water,
                           "prio": n.priority, "cat": n.category, "rec": n.recurrence,
                           "iv": n.interval_min} for n in self.notes]}
        with open(SAVE_FILE, 'w', encoding='utf-8') as f: json.dump(data, f)

    def load_data(self):
        if os.path.exists(SAVE_FILE):
            try:
                with open(SAVE_FILE, 'r', encoding='utf-8') as f:
                    c = json.load(f)
                    self.lang_var.set(c.get("lang", detect_windows_lang()))
                    if not c.get("sound", True): self.sound_sw.deselect()
                    if not c.get("notif", True): self.notif_sw.deselect()
                    self.history = c.get("history", [])
                    for i in c.get("notes", []):
                        self.add_note(i['text'], i['color'], i['start'], i['dur'], i['sz'], i['w'],
                                      save=False, prio=i.get('prio', False), cat=i.get('cat', ''),
                                      rec=i.get('rec', 'none'), iv=i.get('iv', 30))
            except: pass

    def remove_note(self, obj):
        if obj in self.notes:
            self.notes.remove(obj); self.save_data(); self.update_list()

    def update_list(self):
        l = LANGUAGES[self.lang_var.get()]

        # atualiza opções de filtro e sugestões de categoria
        cats = sorted({n.category for n in self.notes if n.category})
        vals = [l["filter_all"]] + cats
        self.filter_menu.configure(values=vals)
        if self.filter_menu.get() not in vals:
            self.filter_menu.set(l["filter_all"])
        self.cat_cb.configure(values=[""] + cats)
        sel = self.filter_menu.get()

        for w in self.list_frame.winfo_children(): w.destroy()

        if not self.notes:
            ctk.CTkLabel(self.list_frame, text=l["empty_list"], text_color="gray",
                         font=ctk.CTkFont(size=12)).pack(pady=20)
            return

        for n in self.notes:
            if sel != l["filter_all"] and n.category != sel:
                continue
            row = ctk.CTkFrame(self.list_frame, corner_radius=10)
            row.pack(fill="x", pady=4, padx=2)
            dot = ctk.CTkFrame(row, width=14, height=14, corner_radius=7, fg_color=n.color)
            dot.pack(side="left", padx=(10, 8), pady=10)
            dot.pack_propagate(False)
            label = n.text if len(n.text) <= 20 else n.text[:20] + "…"
            if n.priority:
                label = "‼ " + label
            ctk.CTkLabel(row, text=label, anchor="w", font=ctk.CTkFont(size=12),
                         text_color="#ef4444" if n.priority else None).pack(
                side="left", fill="x", expand=True)
            L = lambda k: (lambda: LANGUAGES[self.lang_var.get()][k])
            b_del = ctk.CTkButton(row, text="🗑", width=32, height=30, corner_radius=8,
                                  fg_color="transparent", hover_color="#7f1d1d",
                                  command=lambda x=n: x.destroy_and_remove())
            b_del.pack(side="right", padx=(0, 8))
            b_edit = ctk.CTkButton(row, text="✏", width=32, height=30, corner_radius=8,
                                   fg_color="transparent", hover_color="#1e3a8a",
                                   command=lambda x=n: self.edit_note(x))
            b_edit.pack(side="right")
            b_zzz = ctk.CTkButton(row, text="💤", width=32, height=30, corner_radius=8,
                                  fg_color="transparent", hover_color="#3f3f46",
                                  command=lambda x=n: x.snooze(5))
            b_zzz.pack(side="right")
            b_ok = ctk.CTkButton(row, text="✓", width=32, height=30, corner_radius=8,
                                 fg_color="transparent", hover_color="#14532d",
                                 command=lambda x=n: x.complete())
            b_ok.pack(side="right")
            for b, k in ((b_del, "tip_del"), (b_edit, "tip_edit"),
                         (b_zzz, "tip_snooze"), (b_ok, "tip_done")):
                Tooltip(b, L(k))
            if n.category:
                ctk.CTkLabel(row, text=f" {n.category} ", font=ctk.CTkFont(size=10),
                             corner_radius=6,
                             fg_color=("gray75", "gray28")).pack(side="right", padx=(0, 4))

    def _tray_open(self, icon=None, item=None):
        # Callbacks do tray rodam em outra thread — agenda pro loop principal do Tk
        self.root.after(0, self.root.deiconify)

    def _tray_toggle_pause(self, icon=None, item=None):
        self.root.after(0, self.toggle_pause)

    def _tray_quit(self, icon=None, item=None):
        try: self.tray.stop()
        except: pass
        self.root.after(0, self.root.quit)

    def _tray_text(self, key):
        return LANGUAGES.get(getattr(self, '_lang', 'pt-BR'), LANGUAGES['pt-BR'])[key]

    def create_tray(self):
        try:
            img = Image.open(resource_path("icone.ico"))
        except:
            img = Image.new('RGB', (64, 64), 'yellow')
        self.tray = Icon("Dodoit", img, "Dodoit",
                         Menu(MenuItem(lambda i: self._tray_text("tray_open"),
                                       self._tray_open, default=True),
                              MenuItem(lambda i: self._tray_text("tray_pause"),
                                       self._tray_toggle_pause,
                                       checked=lambda i: self.all_paused),
                              Menu.SEPARATOR,
                              MenuItem(lambda i: self._tray_text("tray_quit"), self._tray_quit)))
        self.tray.run()


_MUTEX_HANDLE = None

def already_running():
    # Instância única: se o Dodoit já está aberto, mostra a janela dele e encerra esta cópia
    global _MUTEX_HANDLE
    kernel32 = ctypes.windll.kernel32
    _MUTEX_HANDLE = kernel32.CreateMutexW(None, False, "DodoitSingleInstanceMutex")
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, WINDOW_TITLE)
        if hwnd:
            user32.ShowWindow(hwnd, 9)   # SW_RESTORE (traz de volta mesmo minimizada/na bandeja)
            user32.SetForegroundWindow(hwnd)
        return True
    return False


if __name__ == "__main__":
    if already_running():
        sys.exit(0)
    AppManager()
