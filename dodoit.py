import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox
import threading, json, os, sys, time, webbrowser, random, math, ctypes, winsound, uuid
from ctypes import wintypes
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
APP_VERSION = "5.2"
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

SAVE_FILE = os.path.join(os.environ['APPDATA'], 'dodoit_v3_final.json')   # notas (cópia local)
CONFIG_FILE = os.path.join(os.environ['APPDATA'], 'dodoit_config.json')   # preferências deste PC
SYNC_FILENAME = "dodoit_sync.json"   # arquivo compartilhado na pasta sincronizada
_UNSET = object()

def write_text_atomic(path, text):
    # Grava num temporário e troca: o arquivo nunca fica pela metade (importante na nuvem)
    tmp = os.path.join(os.path.dirname(path),
                       f".{os.path.basename(path)}.{os.getpid()}.{threading.get_ident()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)

def find_google_drive():
    # O Google Drive para computador monta "Meu Drive"/"My Drive" numa letra de unidade
    for letter in "GHIJKLMNOPQRSTUVWXYZDEF":
        for name in ("Meu Drive", "My Drive"):
            path = f"{letter}:\\{name}"
            try:
                if os.path.isdir(path):
                    return path
            except OSError:
                pass
    return None

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetAncestor.restype = wintypes.HWND
_user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.MonitorFromWindow.restype = wintypes.HMONITOR

class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

_user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]

def set_capture_excluded(tk_window, excluded):
    # WDA_EXCLUDEFROMCAPTURE: a janela continua visível pra você, mas some de
    # compartilhamentos de tela, gravações e prints (Meet, Zoom, Teams, Discord, OBS)
    try:
        if not tk_window.winfo_ismapped():
            return False
        hwnd = _user32.GetAncestor(tk_window.winfo_id(), 2)  # GA_ROOT
        return bool(_user32.SetWindowDisplayAffinity(hwnd, 0x11 if excluded else 0))
    except Exception:
        return False

def fullscreen_app_active():
    # 1) Estado oficial do Windows: jogo em tela cheia, apresentação ou app em tela cheia
    try:
        state = ctypes.c_int()
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 \
                and state.value in (2, 3, 4):
            return True
    except Exception:
        pass
    # 2) Janela ativa sem barra de título cobrindo o monitor inteiro
    #    (jogo em "janela sem bordas", vídeo em tela cheia no navegador)
    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False
        cls = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(hwnd, cls, 64)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False
        WS_CAPTION = 0x00C00000
        if _user32.GetWindowLongW(hwnd, -16) & WS_CAPTION == WS_CAPTION:
            return False
        rect = wintypes.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(rect))
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        _user32.GetMonitorInfoW(_user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
        m = info.rcMonitor
        return (rect.left <= m.left and rect.top <= m.top
                and rect.right >= m.right and rect.bottom >= m.bottom)
    except Exception:
        return False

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
        "tip_settings": "Configurações: sincronização e exibição",
        "tray_topmost": "Sempre na frente", "tray_settings": "Configurações",
        "settings_title": "Configurações", "close_btn": "Fechar",
        "sec_display": "Exibição",
        "opt_topmost": "📌  Sempre na frente dos outros apps",
        "opt_topmost_hint": "Desligado, as bolinhas ficam atrás da janela em que você estiver trabalhando.",
        "opt_capture": "🙈  Esconder ao compartilhar ou gravar a tela",
        "opt_capture_hint": "Você continua vendo as bolinhas, mas elas não aparecem para quem assiste "
                            "(Meet, Zoom, Teams, Discord, OBS) nem em prints.",
        "opt_fullscreen": "🎮  Esconder em jogos e vídeos em tela cheia",
        "opt_fullscreen_hint": "Elas voltam sozinhas quando você sai da tela cheia.",
        "sec_sync": "Sincronização entre computadores",
        "sync_off": "○  Desativada — as notas ficam só neste computador.",
        "sync_on": "●  Sincronizando com:",
        "sync_last": "Última sincronização:",
        "sync_waiting": "◌  Pasta indisponível agora — sincroniza assim que ela voltar:",
        "sync_gdrive": "☁   Usar o Google Drive",
        "sync_pick": "📁   Escolher outra pasta…",
        "sync_disable": "Desativar sincronização",
        "sync_hint": "Faça o mesmo nos outros computadores, escolhendo a mesma pasta. "
                     "Funciona com Google Drive, OneDrive e Dropbox.",
        "sync_no_gdrive": "Não encontrei o Google Drive neste computador.\n\n"
                          "Instale o “Google Drive para computador” ou use “Escolher outra pasta…”.",
        "sync_merge_q": "Esta pasta já tem notas de outro computador.\n\n"
                        "Sim — juntar com as notas deste computador\n"
                        "Não — usar só as notas que estão na nuvem",
        "sync_error": "Não consegui usar esta pasta:",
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
            "▸ CONFIGURAÇÕES ⚙\n"
            "Sincronize as bolinhas entre seus computadores pelo Google Drive (ou OneDrive e "
            "Dropbox). Ali você também decide se elas ficam sempre na frente, se somem de "
            "compartilhamentos de tela e se se escondem em jogos e vídeos em tela cheia.\n\n"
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
        "tip_settings": "Settings: sync and display",
        "tray_topmost": "Always on top", "tray_settings": "Settings",
        "settings_title": "Settings", "close_btn": "Close",
        "sec_display": "Display",
        "opt_topmost": "📌  Always on top of other apps",
        "opt_topmost_hint": "When off, the balls stay behind the window you are working in.",
        "opt_capture": "🙈  Hide when sharing or recording the screen",
        "opt_capture_hint": "You still see the balls, but viewers don't "
                            "(Meet, Zoom, Teams, Discord, OBS), and they stay out of screenshots.",
        "opt_fullscreen": "🎮  Hide during fullscreen games and videos",
        "opt_fullscreen_hint": "They come back on their own when you leave fullscreen.",
        "sec_sync": "Sync between computers",
        "sync_off": "○  Off — notes stay on this computer only.",
        "sync_on": "●  Syncing with:",
        "sync_last": "Last sync:",
        "sync_waiting": "◌  Folder unavailable right now — syncs as soon as it's back:",
        "sync_gdrive": "☁   Use Google Drive",
        "sync_pick": "📁   Choose another folder…",
        "sync_disable": "Turn off sync",
        "sync_hint": "Do the same on your other computers, picking the same folder. "
                     "Works with Google Drive, OneDrive and Dropbox.",
        "sync_no_gdrive": "Google Drive wasn't found on this computer.\n\n"
                          "Install “Google Drive for desktop” or use “Choose another folder…”.",
        "sync_merge_q": "This folder already has notes from another computer.\n\n"
                        "Yes — merge them with this computer's notes\n"
                        "No — use only the notes in the cloud",
        "sync_error": "Couldn't use this folder:",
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
            "▸ SETTINGS ⚙\n"
            "Sync your balls across computers with Google Drive (or OneDrive and Dropbox). "
            "You also choose whether they stay on top, disappear from screen sharing and "
            "hide during fullscreen games and videos.\n\n"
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
                 priority=False, category="", recurrence="none", interval_min=30,
                 note_id=None, updated=None, expiry=_UNSET):
        super().__init__(parent)
        self.manager = manager
        self.id = note_id or uuid.uuid4().hex     # identidade estável para sincronizar
        self.updated = updated or time.time()     # última alteração feita pelo usuário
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

        if expiry is _UNSET:
            self.expiry_time = self.start_time + (duration_min * 60) if duration_min > 0 else None
        else:
            self.expiry_time = expiry
        self.vw, self.vh, self.vl, self.vt = get_virtual_desktop_size()

        self.overrideredirect(True)
        self.attributes("-topmost", bool(manager.topmost), "-alpha", 0.92, "-transparentcolor", KEY_COLOR)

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
        self.btn_z = tk.Button(self.canvas, text="💤", command=lambda: self.snooze(5), **b_opts)
        self.btn_x = tk.Button(self.canvas, text="✕", command=self.handle_close, **b_opts)
        self._place_buttons()

        L = lambda k: (lambda: LANGUAGES[self.manager.lang_var.get()][k])
        Tooltip(self.btn_ok, L("tip_done"))
        Tooltip(self.btn_z, L("tip_snooze"))
        Tooltip(self.btn_x, L("tip_del"))

        self.bind("<Enter>", lambda e: setattr(self, 'paused', True))
        self.bind("<Leave>", lambda e: setattr(self, 'paused', False))

        self.dx, self.dy = random.choice([4, -4]), random.choice([4, -4])
        self.particles = []
        self.visible_since = self.start_time  # p/ acelerar água/alongar não fechados

        # Nota agendada pro futuro (ex.: veio dormindo de outro PC) já nasce escondida
        if self.start_time > time.time() + 1:
            self.is_sleeping = True
            self.withdraw()
        elif manager.balls_hidden:
            self.withdraw()
        self.after(120, self._apply_window_prefs)
        self.animate()

    BTN_POS = ((0.32, 0.75), (0.50, 0.75), (0.68, 0.75))

    def _place_buttons(self):
        for btn, (rx, ry) in zip((self.btn_ok, self.btn_z, self.btn_x), self.BTN_POS):
            btn.place(relx=rx, rely=ry, anchor="center")

    def _apply_window_prefs(self):
        # "Sempre na frente" e "invisível em capturas", conforme as configurações
        try:
            if not self.winfo_exists():
                return
            self.attributes("-topmost", bool(self.manager.topmost))
            set_capture_excluded(self, self.manager.hide_in_capture)
        except Exception:
            pass

    def show_ball(self):
        # Reaparece respeitando o que estiver escondendo a bolinha
        if self.manager.balls_hidden or self.is_sleeping or self.is_exploding:
            return
        self.deiconify()
        self.after(60, self._apply_window_prefs)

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
            hidden = self.manager.balls_hidden
            if self.manager.topmost and not hidden and not self.is_sleeping:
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
                self.visible_since = now      # reinicia a aceleração ao reaparecer
                self.show_ball()
                self.manager.alert(self.text)

            if not hidden and not self.is_sleeping and not self.paused and not self.manager.all_paused:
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

            self.after(250 if hidden else 20, self.animate)   # escondida: só confere os horários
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
        if not self.winfo_exists():   # removida no meio da explosão (ex.: apagada em outro PC)
            return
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
        if not self.winfo_exists():
            return
        for p in self.particles:
            self.canvas.delete(p['id'])
        self.particles = []
        if self._after_explode == "destroy":
            self.destroy_and_remove()
            return
        # Recorrentes: restaura o visual e dorme até o próximo ciclo
        self.canvas.itemconfig(self.circle, state='normal')
        self.label.place(relx=0.5, rely=0.4, anchor="center")
        self._place_buttons()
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
        self.manager.note_changed(self)   # os outros computadores também escondem
        self.animate()

    def snooze(self, minutes=5):
        # Esconde a bolinha por N minutos; empurra a expiração junto
        now = time.time()
        self.is_sleeping = True
        self.start_time = now + minutes * 60
        if self.expiry_time:
            self.expiry_time += minutes * 60
        self.withdraw()
        self.manager.note_changed(self)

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

    def to_dict(self):
        return {"id": self.id, "updated": self.updated, "text": self.text, "color": self.color,
                "start": self.start_time, "exp": self.expiry_time, "dur": self.duration_min,
                "sz": self.size, "w": self.is_water, "prio": self.priority, "cat": self.category,
                "rec": self.recurrence, "iv": self.interval_min}

    def apply_remote(self, d):
        # Aplica uma versão mais nova desta nota vinda de outro computador
        now = time.time()
        text, color = d.get("text", self.text), d.get("color", self.color)
        prio, cat = bool(d.get("prio", False)), d.get("cat", "")
        if (text, color, prio, cat) != (self.text, self.color, self.priority, self.category):
            self.apply_edit(text, color, prio, cat)
        self.duration_min = d.get("dur", 0)
        self.recurrence = d.get("rec", "none")
        self.interval_min = max(1, int(d.get("iv", 30) or 30))
        self.start_time = d.get("start", now)
        if "exp" in d:
            self.expiry_time = d["exp"]
        else:
            self.expiry_time = self.start_time + self.duration_min * 60 if self.duration_min > 0 else None
        self.updated = d.get("updated", now)
        if self.is_exploding:
            return
        if self.start_time > now:
            if not self.is_sleeping:
                self.is_sleeping = True
                self.withdraw()
        elif self.is_sleeping:
            self.is_sleeping = False
            self.visible_since = now
            self.show_ball()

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
        self.deleted = {}          # id -> quando foi apagada (propaga exclusões na sincronização)
        self.hist_cleared = 0      # histórico limpo até este instante
        self.all_paused = False
        self.balls_hidden = False  # escondidas automaticamente (tela cheia)
        self._applying = False     # aplicando dados de fora: não registra exclusão nem salva
        self.selected_color = "#ffe066"
        self.size_var = tk.IntVar(value=100)

        self.cfg = self._load_config()
        self.topmost = self.cfg["topmost"]
        self.hide_in_capture = self.cfg["hide_capture"]
        self.hide_fullscreen = self.cfg["hide_fullscreen"]
        ctk.set_appearance_mode(str(self.cfg["theme"]).lower())
        self.lang_var = tk.StringVar(value=self.cfg["lang"])
        self.root.protocol('WM_DELETE_WINDOW', self.root.withdraw)

        # Sincronização: uma thread faz toda a leitura/gravação na pasta da nuvem,
        # assim uma nuvem lenta nunca trava as bolinhas
        self._sync_lock = threading.Lock()
        self._pending_remote = None
        self._sync_reset = True
        self._sync_available = None
        self._last_sync = None

        self._build_ui()
        self._build_tooltips()
        self.load_data()
        self.update_ui()
        threading.Thread(target=self.create_tray, daemon=True).start()
        threading.Thread(target=self._sync_worker, daemon=True).start()
        self.root.after(1500, self._fullscreen_tick)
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
        self.tut_btn.pack(side="left", padx=(0, 8))
        # Tema, exibição e sincronização ficam juntos nas configurações
        self.set_btn = ctk.CTkButton(top_right, text="⚙", width=36, height=28, corner_radius=8,
                                     font=ctk.CTkFont(size=15),
                                     fg_color="transparent", border_width=1,
                                     text_color=("gray10", "gray90"), command=self.show_settings)
        self.set_btn.pack(side="left")

        # Card do formulário
        card = ctk.CTkFrame(self.root, corner_radius=16)
        card.pack(fill="x", padx=20, pady=10)

        self.t_l = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=15, weight="bold"))
        self.t_l.pack(anchor="w", padx=18, pady=(12, 6))

        # Texto
        self.entry = ctk.CTkEntry(card, height=36, corner_radius=10)
        self.entry.pack(fill="x", padx=18, pady=(0, 8))

        # Cor
        color_row = ctk.CTkFrame(card, fg_color="transparent")
        color_row.pack(fill="x", padx=18, pady=(0, 8))
        self.color_swatch = ctk.CTkFrame(color_row, width=36, height=36, corner_radius=10,
                                         fg_color=self.selected_color)
        self.color_swatch.pack(side="left")
        self.color_swatch.pack_propagate(False)
        self.c_btn = ctk.CTkButton(color_row, text="", corner_radius=10, height=36,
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
        self.d_e = ctk.CTkEntry(d_row, width=90, height=34, corner_radius=10, justify="center")
        self.d_e.insert(0, "0")
        self.d_e.pack(side="left")
        self._rec_idx = 0
        self.rec_menu = ctk.CTkOptionMenu(d_row, values=["—"], height=34,
                                          font=ctk.CTkFont(size=12), command=self._on_rec)
        self.rec_menu.pack(side="left", fill="x", expand=True, padx=(10, 0))
        # aparece só quando a recorrência é "a cada X min"
        self.rec_e = ctk.CTkEntry(d_row, width=58, height=34, corner_radius=10, justify="center")
        self.rec_e.insert(0, "30")

        # Urgente + categoria
        self.cat_l = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=12), anchor="w")
        self.cat_l.pack(anchor="w", padx=18)
        pc_row = ctk.CTkFrame(card, fg_color="transparent")
        pc_row.pack(fill="x", padx=18, pady=(4, 10))
        self.cat_cb = ctk.CTkComboBox(pc_row, values=[""], height=34, corner_radius=10)
        self.cat_cb.set("")
        self.cat_cb.pack(side="left", fill="x", expand=True)
        self.urgent_sw = ctk.CTkSwitch(pc_row, text="", progress_color="#ef4444")
        self.urgent_sw.pack(side="left", padx=(12, 0))

        # Botões
        self.ln_b = ctk.CTkButton(card, text="", height=38, corner_radius=12,
                                  font=ctk.CTkFont(size=13, weight="bold"),
                                  fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.add_note)
        self.ln_b.pack(fill="x", padx=18, pady=(0, 8))

        wt_row = ctk.CTkFrame(card, fg_color="transparent")
        wt_row.pack(fill="x", padx=18, pady=(0, 8))
        self.wt_b = ctk.CTkButton(wt_row, text="", height=36, corner_radius=12,
                                  font=ctk.CTkFont(size=12, weight="bold"),
                                  fg_color=WATER_COLOR, hover_color=WATER_HOVER, command=self.add_water)
        self.wt_b.pack(side="left", fill="x", expand=True)
        self.wt_e = ctk.CTkEntry(wt_row, width=56, height=36, corner_radius=10, justify="center")
        self.wt_e.insert(0, "30")
        self.wt_e.pack(side="left", padx=(8, 4))
        ctk.CTkLabel(wt_row, text="min", font=ctk.CTkFont(size=12)).pack(side="left")

        # Alongar (intervalo definido pelo usuário)
        st_row = ctk.CTkFrame(card, fg_color="transparent")
        st_row.pack(fill="x", padx=18, pady=(0, 16))
        self.st_b = ctk.CTkButton(st_row, text="", height=36, corner_radius=12,
                                  font=ctk.CTkFont(size=12, weight="bold"),
                                  fg_color=STRETCH_COLOR, hover_color=STRETCH_HOVER, command=self.add_stretch)
        self.st_b.pack(side="left", fill="x", expand=True)
        self.st_e = ctk.CTkEntry(st_row, width=56, height=36, corner_radius=10, justify="center")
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
                                     variable=self.lang_var, command=self._on_lang)
        self.l_m.pack(side="left", padx=8)
        self.notif_sw = ctk.CTkSwitch(lang_row, text="🔔", width=64, command=self.save_config)
        if self.cfg["notif"]: self.notif_sw.select()
        self.notif_sw.pack(side="right")
        self.sound_sw = ctk.CTkSwitch(lang_row, text="🔊", width=64, command=self.save_config)
        if self.cfg["sound"]: self.sound_sw.select()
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
        self.cfg["theme"] = mode
        self.save_config()

    def _on_lang(self, value=None):
        self.update_ui()
        self.save_config()

    def _on_size(self, value):
        self.size_var.set({"P": 100, "M": 150, "G": 200}[value])

    def update_ui(self, *args):
        l = LANGUAGES[self.lang_var.get()]
        self.l_l.configure(text=l["lang_label"])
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
                            (self.filter_menu, "tip_filter"), (self.clear_btn, "tip_clear"),
                            (self.set_btn, "tip_settings")):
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

    # --- exibição ---
    def set_topmost(self, value):
        self.topmost = bool(value)
        for n in list(self.notes):
            n._apply_window_prefs()
        self.save_config()
        self._refresh_tray()

    def set_hide_in_capture(self, value):
        self.hide_in_capture = bool(value)
        for n in list(self.notes):
            n._apply_window_prefs()
        self.save_config()

    def set_hide_fullscreen(self, value):
        self.hide_fullscreen = bool(value)
        if not self.hide_fullscreen and self.balls_hidden:
            self._set_balls_hidden(False)
        self.save_config()

    def _set_balls_hidden(self, hidden):
        self.balls_hidden = hidden
        now = time.time()
        for n in list(self.notes):
            try:
                if hidden:
                    n.withdraw()
                else:
                    n.visible_since = now      # não volta da partida já "acelerada"
                    n.show_ball()
            except Exception:
                pass

    def _fullscreen_tick(self):
        try:
            hide = self.hide_fullscreen and fullscreen_app_active()
            if hide != self.balls_hidden:
                self._set_balls_hidden(hide)
        except Exception:
            pass
        self.root.after(1500, self._fullscreen_tick)

    def _refresh_tray(self):
        if getattr(self, 'tray', None):
            try: self.tray.update_menu()
            except Exception: pass

    def _set_icon(self, win):
        try: win.iconbitmap(resource_path("icone.ico"))
        except Exception: pass

    def show_settings(self):
        l = LANGUAGES[self.lang_var.get()]
        old = getattr(self, "_settings_dlg", None)
        if old is not None and old.winfo_exists():
            old.deiconify(); old.lift(); old.focus_force()
            return
        dlg = ctk.CTkToplevel(self.root)
        self._settings_dlg = dlg
        dlg.title(l["settings_title"])
        dlg.geometry("420x660")
        dlg.minsize(380, 460)
        dlg.attributes("-topmost", True)
        dlg.after(250, lambda: self._set_icon(dlg))   # o CTkToplevel troca o ícone ao abrir

        ctk.CTkButton(dlg, text=l["close_btn"], height=38, corner_radius=12,
                      font=ctk.CTkFont(size=13, weight="bold"), fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, command=dlg.destroy).pack(side="bottom", fill="x",
                                                                          padx=16, pady=12)
        body = ctk.CTkScrollableFrame(dlg, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        wrap = 320

        def section(title):
            ctk.CTkLabel(body, text=title, anchor="w",
                         font=ctk.CTkFont(size=15, weight="bold")).pack(fill="x", padx=8, pady=(8, 6))
            box = ctk.CTkFrame(body, corner_radius=12)
            box.pack(fill="x", padx=4, pady=(0, 10))
            return box

        def option(box, text, hint, value, command):
            sw = ctk.CTkSwitch(box, text=text, font=ctk.CTkFont(size=13))
            sw.configure(command=lambda: command(sw.get() == 1))
            if value: sw.select()
            sw.pack(anchor="w", padx=14, pady=(12, 0))
            # a dica fica recuada sob o texto do switch, então quebra mais cedo
            ctk.CTkLabel(box, text=hint, justify="left", anchor="w", wraplength=wrap - 45,
                         text_color="gray", font=ctk.CTkFont(size=11)).pack(fill="x", padx=(60, 14),
                                                                            pady=(0, 2))

        disp = section(l["sec_display"])
        option(disp, l["opt_topmost"], l["opt_topmost_hint"], self.topmost, self.set_topmost)
        option(disp, l["opt_capture"], l["opt_capture_hint"], self.hide_in_capture, self.set_hide_in_capture)
        option(disp, l["opt_fullscreen"], l["opt_fullscreen_hint"], self.hide_fullscreen,
               self.set_hide_fullscreen)
        theme_row = ctk.CTkFrame(disp, fg_color="transparent")
        theme_row.pack(fill="x", padx=14, pady=(10, 14))
        ctk.CTkLabel(theme_row, text=l["appearance_label"], font=ctk.CTkFont(size=13)).pack(side="left")
        theme = ctk.CTkOptionMenu(theme_row, values=["Dark", "Light", "System"], width=110,
                                  command=self._change_appearance)
        theme.set(self.cfg.get("theme", "Dark"))
        theme.pack(side="left", padx=10)

        sync = section(l["sec_sync"])
        status = ctk.CTkLabel(sync, text="", justify="left", anchor="w", wraplength=wrap,
                              font=ctk.CTkFont(size=12))
        status.pack(fill="x", padx=14, pady=(12, 10))
        btn = dict(height=36, corner_radius=10, font=ctk.CTkFont(size=13))
        ctk.CTkButton(sync, text=l["sync_gdrive"], fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=lambda: self._sync_use_gdrive(dlg), **btn).pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkButton(sync, text=l["sync_pick"], fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90"),
                      command=lambda: self._sync_pick_folder(dlg), **btn).pack(fill="x", padx=14, pady=(0, 6))
        off_btn = ctk.CTkButton(sync, text=l["sync_disable"], fg_color="transparent",
                                text_color=("#b91c1c", "#f87171"), hover_color=("gray85", "gray25"),
                                command=self._sync_disable, **btn)
        off_btn.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkLabel(sync, text=l["sync_hint"], justify="left", anchor="w", wraplength=wrap,
                     text_color="gray", font=ctk.CTkFont(size=11)).pack(fill="x", padx=14, pady=(2, 14))

        def refresh():
            if not dlg.winfo_exists():
                return
            l2 = LANGUAGES[self.lang_var.get()]
            folder = self.cfg.get("sync_dir")
            if not folder:
                txt, color = l2["sync_off"], ("gray30", "gray70")
                off_btn.configure(state="disabled")
            else:
                off_btn.configure(state="normal")
                if self._sync_available is False:
                    txt, color = f'{l2["sync_waiting"]}\n{folder}', ("#b45309", "#fbbf24")
                else:
                    txt, color = f'{l2["sync_on"]}\n{folder}', ("#15803d", "#4ade80")
                    if self._last_sync:
                        txt += f'\n{l2["sync_last"]} ' \
                               f'{time.strftime("%H:%M:%S", time.localtime(self._last_sync))}'
            status.configure(text=txt, text_color=color)
            dlg.after(1000, refresh)

        refresh()

    def _sync_use_gdrive(self, parent):
        l = LANGUAGES[self.lang_var.get()]
        base = find_google_drive()
        if not base:
            messagebox.showinfo("Dodoit", l["sync_no_gdrive"], parent=parent)
            return
        self._enable_sync(os.path.join(base, "Dodoit"), parent)

    def _sync_pick_folder(self, parent):
        folder = filedialog.askdirectory(parent=parent,
                                         initialdir=find_google_drive() or os.path.expanduser("~"))
        if folder:
            self._enable_sync(os.path.normpath(folder), parent)

    def _enable_sync(self, folder, parent):
        l = LANGUAGES[self.lang_var.get()]
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            messagebox.showerror("Dodoit", f'{l["sync_error"]}\n{folder}\n\n{e}', parent=parent)
            return
        path = os.path.join(folder, SYNC_FILENAME)
        remote = None
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    remote = json.load(f)
            except (OSError, ValueError):
                remote = None          # ilegível: será regravado com as notas deste PC
        if remote and (remote.get("notes") or remote.get("history")) \
                and folder != self.cfg.get("sync_dir"):
            if not messagebox.askyesno("Dodoit", l["sync_merge_q"], parent=parent):
                for n in list(self.notes):          # "usar só a nuvem"
                    self._drop_ball(n)
                self.history, self.deleted, self.hist_cleared = [], {}, 0
        self.cfg["sync_dir"] = folder
        self.save_config()
        with self._sync_lock:
            self._sync_reset = True
            self._pending_remote = None
        if remote:
            self._merge_remote(remote)
        self.save_data()
        self._last_sync = time.time()

    def _sync_disable(self):
        self.cfg["sync_dir"] = None
        self.save_config()
        with self._sync_lock:
            self._sync_reset = True
            self._pending_remote = None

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
        self.hist_cleared = time.time()   # vale também para os outros computadores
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
            self.note_changed(n)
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
                            ex.show_ball()
                        self.note_changed(ex)
                    return

        n = PostItBall(self.root, text, color or self.selected_color, self, start, dur,
                       sz or self.size_var.get(), is_w, prio, cat, rec, iv)
        self.notes.append(n)
        if save:
            self.save_data()
            self.entry.delete(0, "end")
            self.urgent_sw.deselect()
        self.update_list()

    # --- persistência e sincronização ---
    def _load_config(self):
        cfg = {"lang": detect_windows_lang(), "sound": True, "notif": True, "theme": "Dark",
               "topmost": True, "hide_capture": False, "hide_fullscreen": True, "sync_dir": None}
        try:
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    cfg.update(json.load(f))
            elif os.path.exists(SAVE_FILE):
                # migração: as versões anteriores guardavam as preferências junto das notas
                with open(SAVE_FILE, "r", encoding="utf-8") as f:
                    old = json.load(f)
                for key in ("lang", "sound", "notif"):
                    if key in old:
                        cfg[key] = old[key]
        except Exception:
            pass
        if cfg.get("lang") not in LANGUAGES:
            cfg["lang"] = detect_windows_lang()
        if cfg.get("theme") not in ("Dark", "Light", "System"):
            cfg["theme"] = "Dark"
        return cfg

    def save_config(self):
        # Preferências são deste computador: não vão para a pasta sincronizada
        self.cfg.update({"lang": self.lang_var.get(),
                         "sound": self.sound_sw.get() == 1, "notif": self.notif_sw.get() == 1,
                         "topmost": self.topmost, "hide_capture": self.hide_in_capture,
                         "hide_fullscreen": self.hide_fullscreen})
        try:
            write_text_atomic(CONFIG_FILE, json.dumps(self.cfg, ensure_ascii=False, indent=1))
        except Exception:
            pass

    def _serialize(self):
        return {"version": 2, "notes": [n.to_dict() for n in self.notes],
                "deleted": self.deleted, "history": self.history, "hist_cleared": self.hist_cleared}

    @staticmethod
    def _signature(data):
        # O que define se duas cópias divergem: quais notas (e em que versão), o que foi
        # apagado e o histórico. Posição e ciclos automáticos não contam — senão os
        # computadores ficariam regravando o arquivo um do outro sem parar.
        return (tuple(sorted((d.get("id"), d.get("updated", 0)) for d in data.get("notes", []))),
                tuple(sorted((data.get("deleted") or {}).items())),
                tuple(sorted((h.get("done", 0), h.get("text", "")) for h in data.get("history", []))),
                data.get("hist_cleared", 0))

    def save_data(self):
        text = json.dumps(self._serialize(), ensure_ascii=False)
        try:
            write_text_atomic(SAVE_FILE, text)     # cópia local: funciona mesmo sem internet
        except Exception:
            pass
        if self.cfg.get("sync_dir"):
            with self._sync_lock:
                self._pending_remote = text        # a thread de sincronização envia

    def note_changed(self, n):
        n.updated = time.time()
        self.save_data()
        self.update_list()

    def load_data(self):
        data = {}
        try:
            if os.path.exists(SAVE_FILE):
                with open(SAVE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
        except Exception:
            data = {}
        self.history = data.get("history", [])
        self.deleted = dict(data.get("deleted") or {})
        self.hist_cleared = data.get("hist_cleared", 0)
        migrated = False
        for d in data.get("notes", []):
            if not d.get("id"):                    # notas de versões antigas ganham identidade
                d["id"] = uuid.uuid4().hex
                d["updated"] = time.time()
                migrated = True
            self._ball_from_dict(d)
        if self._dedupe_water() or migrated:
            self.save_data()

    def _ball_from_dict(self, d):
        try:
            n = PostItBall(self.root, d["text"], d["color"], self, d.get("start"), d.get("dur", 0),
                           d.get("sz", 100), d.get("w", False), d.get("prio", False), d.get("cat", ""),
                           d.get("rec", "none"), d.get("iv", 30), note_id=d.get("id"),
                           updated=d.get("updated"), expiry=d["exp"] if "exp" in d else _UNSET)
        except Exception:
            return None
        self.notes.append(n)
        return n

    def _dedupe_water(self):
        # Água e Alongar existem uma vez só por cor. Se dois computadores criaram cada um
        # a sua, os dois ficam com a de menor id (escolha igual nos dois, sem disputa).
        groups = {}
        for n in self.notes:
            if n.is_water:
                groups.setdefault(n.color.lower(), []).append(n)
        changed = False
        for group in groups.values():
            group.sort(key=lambda x: x.id)
            for loser in group[1:]:
                self.deleted[loser.id] = max(time.time(), loser.updated)
                self._drop_ball(loser)
                changed = True
        return changed

    def _drop_ball(self, n):
        # Tira a bolinha sem registrar exclusão (quem chamou já cuidou disso)
        was, self._applying = self._applying, True
        try:
            n.destroy_and_remove()
        except Exception:
            pass
        finally:
            self._applying = was

    def _merge_remote(self, remote):
        now = time.time()
        for k, v in (remote.get("deleted") or {}).items():
            if v > self.deleted.get(k, 0):
                self.deleted[k] = v
        local = {n.id: n for n in self.notes}

        for nid, ts in list(self.deleted.items()):        # 1) exclusões
            n = local.get(nid)
            if n and n.updated <= ts:
                self._drop_ball(n)
                local.pop(nid)

        for d in remote.get("notes", []):                   # 2) notas novas e alteradas
            nid = d.get("id")
            if not nid or self.deleted.get(nid, 0) >= d.get("updated", 0):
                continue
            n = local.get(nid)
            if n is None:
                n = self._ball_from_dict(d)
                if n:
                    local[nid] = n
            elif d.get("updated", 0) > n.updated:
                n.apply_remote(d)

        self._dedupe_water()                                 # 3) uma água/alongar por cor

        self.hist_cleared = max(self.hist_cleared, remote.get("hist_cleared", 0))   # 4) histórico
        seen = {(h.get("done"), h.get("text")) for h in self.history}
        for h in remote.get("history", []):
            key = (h.get("done"), h.get("text"))
            if key not in seen:
                self.history.append(h)
                seen.add(key)
        self.history = sorted((h for h in self.history if h.get("done", 0) > self.hist_cleared),
                              key=lambda h: h.get("done", 0))[-500:]

        self.deleted = {k: v for k, v in self.deleted.items() if now - v < 30 * 86400}
        self.update_list()
        self.update_history()
        # Se este computador sabe de algo que a nuvem ainda não tem, devolve a versão juntada
        if self._signature(self._serialize()) != self._signature(remote):
            self.save_data()

    def _on_remote_data(self, data):
        try:
            self._merge_remote(data)
            self._last_sync = time.time()
        except Exception:
            pass

    def _sync_worker(self):
        known = None            # (mtime, tamanho) da última versão lida ou gravada
        asked_initial = False
        while True:
            try:
                with self._sync_lock:
                    folder = self.cfg.get("sync_dir")
                    pending, self._pending_remote = self._pending_remote, None
                    if self._sync_reset:
                        known, asked_initial, self._sync_reset = None, False, False
                if not folder:
                    self._sync_available = None
                else:
                    path = os.path.join(folder, SYNC_FILENAME)
                    self._sync_available = os.path.isdir(folder)
                    if self._sync_available:
                        sig = None
                        if os.path.exists(path):
                            st = os.stat(path)
                            sig = (st.st_mtime_ns, st.st_size)
                        if sig is not None and sig != known:
                            # Outro computador mudou algo: lê e deixa o painel juntar.
                            # O envio pendente é descartado porque a junção regrava tudo.
                            try:
                                with open(path, "r", encoding="utf-8") as f:
                                    data = json.load(f)
                                known = sig
                                self.root.after(0, lambda d=data: self._on_remote_data(d))
                            except (ValueError, OSError):
                                with self._sync_lock:     # arquivo ainda chegando: tenta de novo
                                    if self._pending_remote is None:
                                        self._pending_remote = pending
                        elif pending is not None:
                            try:
                                write_text_atomic(path, pending)
                                st = os.stat(path)
                                known = (st.st_mtime_ns, st.st_size)
                                self._last_sync = time.time()
                            except OSError:
                                with self._sync_lock:     # nuvem ocupada: tenta na próxima volta
                                    if self._pending_remote is None:
                                        self._pending_remote = pending
                        elif sig is None and not asked_initial:
                            asked_initial = True          # pasta nova: publica as notas deste PC
                            self.root.after(0, self.save_data)
                    elif pending is not None:
                        with self._sync_lock:             # sem acesso agora: guarda para depois
                            if self._pending_remote is None:
                                self._pending_remote = pending
            except Exception:
                pass
            time.sleep(2.5)

    def remove_note(self, obj):
        if obj in self.notes:
            self.notes.remove(obj)
            if not self._applying:
                self.deleted[obj.id] = time.time()
                self.save_data()
            self.update_list()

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

    def _tray_toggle_topmost(self, icon=None, item=None):
        self.root.after(0, lambda: self.set_topmost(not self.topmost))

    def _tray_settings(self, icon=None, item=None):
        self.root.after(0, lambda: (self.root.deiconify(), self.show_settings()))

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
                              MenuItem(lambda i: self._tray_text("tray_topmost"),
                                       self._tray_toggle_topmost,
                                       checked=lambda i: self.topmost),
                              MenuItem(lambda i: self._tray_text("tray_settings"),
                                       self._tray_settings),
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
