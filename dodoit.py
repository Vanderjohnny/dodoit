import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox
import threading, json, os, sys, time, webbrowser, random, math, ctypes, winsound, uuid, datetime
import hashlib, re, subprocess, tempfile, urllib.request
from ctypes import wintypes
import customtkinter as ctk
from pystray import Icon, Menu, MenuItem
from PIL import Image, ImageDraw, ImageFont, ImageTk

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
APP_VERSION = "5.6"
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

def point_on_screen(x, y):
    # Falso quando o ponto caiu fora de todos os monitores (ex.: segundo monitor desligado)
    try:
        return bool(_user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 0))
    except Exception:
        return True

_user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
_user32.MonitorFromPoint.restype = wintypes.HMONITOR

def day_start(ts=None):
    # Meia-noite local do dia de ts
    lt = time.localtime(ts)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))

# --- Atualização automática pelas Releases do GitHub ---
UPDATE_API = "https://api.github.com/repos/Vanderjohnny/dodoit/releases/latest"
UPDATE_DOWNLOAD_PREFIX = "https://github.com/Vanderjohnny/dodoit/releases/download/"
UPDATE_PAGE = "https://github.com/Vanderjohnny/dodoit/releases/latest"
UPDATE_ASSET = "DODOIT-Setup.exe"
UPDATE_MAX_BYTES = 300 * 1024 * 1024

def parse_version(tag):
    # "v5.3" -> (5, 3, 0); etiquetas fora desse padrão são ignoradas
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", (tag or "").strip())
    return tuple(int(g or 0) for g in m.groups()) if m else None

def find_update():
    # Devolve {"version", "url", "sha256"} se houver versão mais nova, senão None
    req = urllib.request.Request(UPDATE_API, headers={"User-Agent": "Dodoit",
                                                      "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        rel = json.loads(r.read(2 * 1024 * 1024).decode("utf-8"))
    version = parse_version(rel.get("tag_name"))
    if not version or version <= parse_version(APP_VERSION):
        return None
    for a in rel.get("assets", []):
        url, digest = a.get("browser_download_url") or "", a.get("digest") or ""
        if a.get("name") == UPDATE_ASSET and url.startswith(UPDATE_DOWNLOAD_PREFIX) \
                and re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
            return {"version": rel["tag_name"].lstrip("v"), "url": url, "sha256": digest[7:].lower()}
    return None                 # versão publicada ainda sem instalador conferível

def download_update(info):
    # Baixa para uma pasta temporária nova e só aceita se o SHA-256 bater com o do GitHub
    path = os.path.join(tempfile.mkdtemp(prefix="dodoit_update_"), UPDATE_ASSET)
    sha, total = hashlib.sha256(), 0
    try:
        req = urllib.request.Request(info["url"], headers={"User-Agent": "Dodoit"})
        with urllib.request.urlopen(req, timeout=30) as r, open(path, "wb") as f:
            while True:
                block = r.read(256 * 1024)
                if not block:
                    break
                total += len(block)
                if total > UPDATE_MAX_BYTES:
                    raise ValueError("instalador grande demais")
                sha.update(block)
                f.write(block)
        if sha.hexdigest() != info["sha256"]:
            raise ValueError("arquivo corrompido")
    except Exception:
        remove_update_file(path)
        raise
    return path

def remove_update_file(path):
    try:
        os.remove(path)
        os.rmdir(os.path.dirname(path))
    except OSError:
        pass

def clean_old_updates():
    # Instaladores de atualizações anteriores (o que ainda estiver em uso fica para depois)
    base = tempfile.gettempdir()
    for name in os.listdir(base):
        if name.startswith("dodoit_update_"):
            remove_update_file(os.path.join(base, name, UPDATE_ASSET))

def is_installed():
    # Só a cópia instalada (com desinstalador ao lado) se atualiza sozinha
    return getattr(sys, "frozen", False) and \
        os.path.exists(os.path.join(os.path.dirname(sys.executable), "unins000.exe"))

def run_installer(path):
    # O instalador espera este processo fechar, troca o .exe e reabre o app (/RELAUNCH).
    # Sem as variáveis do PyInstaller, senão o app reaberto procuraria a pasta temporária desta cópia.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("_PYI") and k.upper() != "_MEIPASS2"}
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    subprocess.Popen([path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                      f"/RELAUNCH={sys.executable}"], env=env, close_fds=True)

# Aparência global (CustomTkinter)
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
WATER_COLOR = "#0ea5e9"
WATER_HOVER = "#0284c7"
STRETCH_COLOR = "#22c55e"
STRETCH_HOVER = "#16a34a"

# Superfícies do painel (claro, escuro)
BG = ("#eef2f7", "#0f141d")
CARD = ("#ffffff", "#1a212e")
FIELD = ("#f1f5f9", "#111722")
LINE = ("#d5dde8", "#2c3647")
MUTED = ("#5b6676", "#94a1b5")
TEXT = ("#111827", "#eef2f7")
SOFT_HOVER = ("#e2e8f0", "#263041")
PALETTE = ["#ffe066", "#fb923c", "#f87171", "#f472b6", "#a78bfa", "#60a5fa", "#4ade80"]

CUP_CHOICES = [100, 150, 200, 250, 300, 350, 400, 500, 600, 750, 1000]     # ml
GOAL_CHOICES = [1000, 1500, 2000, 2500, 3000, 3500, 4000, 5000]            # ml
WATER_KEEP_DAYS = 30
WATER_SYNC_DAYS = 7           # comparado na sincronização (a 5.3 só guarda 7 dias)
LATE_COLOR = "#ef4444"
ML_PER_KG = 35
ALERT_GAP = 2 * 3600          # intervalo mínimo entre avisos de ritmo atrasado
AVG_MIN_DAYS = 3              # dias com registro para a média valer um aviso
START_HOURS = list(range(4, 13))
END_HOURS = list(range(16, 25))

def body_goal(weight, height):
    # (IMC, meta em ml). 35 ml por kg; do IMC 30 para cima só 1/4 do peso excedente conta.
    m2 = (height / 100) ** 2
    limit = 30 * m2
    used = weight if weight <= limit else limit + (weight - limit) / 4
    return weight / m2, int(min(5000, max(1000, round(used * ML_PER_KG / 50) * 50)))

def parse_number(text):
    try: return float(str(text).strip().replace(",", "."))
    except ValueError: return 0.0

# Cor-chave da transparência (mesmo valor exato na janela, no canvas e na imagem PIL)
KEY_COLOR = "#7e7f7e"
KEY_RGB = (126, 127, 126)

# Som ao concluir uma tarefa (✓)
DONE_SOUND = r"C:\Windows\Media\Windows Print complete.wav"

LANGUAGES = {
    "pt-BR": {
        "tab_notes": "Notas", "tab_water": "Água", "tab_health": "Saúde",
        "week_title": "Últimos 7 dias", "today": "Hoje", "weekdays": ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"),
        "left_today": "Faltam {} L para a meta de hoje", "left_none": "Meta de hoje concluída",
        "pace_late": "Atrasado: {} L abaixo do ritmo", "pace_ok": "No ritmo do dia",
        "cactus_dead": "Seu cacto morreu de sede. Beba água para ele reviver!",
        "avg_day": "Média por dia", "missed7": "Faltou em 7 dias", "missed30": "Faltou em 30 dias",
        "week_hint": "Considera a meta atual. Dias sem registro e o dia de hoje não entram na conta.",
        "body_title": "Minha meta", "weight_label": "Peso (kg)", "height_label": "Altura (cm)",
        "calc_btn": "Calcular", "body_bad": "Digite um peso de 30 a 300 kg e uma altura de 120 a 230 cm.",
        "body_none": "Informe peso e altura para calcular quanto beber por dia.",
        "body_auto": "Seu IMC é {}. Meta calculada em uso: {} L por dia.",
        "body_manual": "Seu IMC é {}. O cálculo sugere {} L; você está usando uma meta manual.",
        "body_hint": "Estimativa geral de 35 ml por quilo. Não substitui orientação médica.",
        "alerts_title": "Avisos de atraso", "opt_alerts": "Avisar quando eu estiver atrasado na água",
        "opt_alert_sound": "Tocar som nos avisos de atraso",
        "alerts_hint": "Durante este horário, avisa a cada 2 horas se você estiver mais de um copo atrás "
                       "do ritmo, e uma vez por dia se a média de 7 dias estiver baixa.",
        "from_label": "Das", "to_label": "Até",
        "alert_pace": "Você está {} L atrás do ritmo de hoje. Que tal um copo de água? 💧",
        "alert_avg": "Sua média está em {} L por dia, abaixo da meta de {} L. 💧", "tab_done": "Concluídas",
        "more_opts": "Mais opções  ▾", "less_opts": "Menos opções  ▴",
        "water_today": "Água hoje", "cup_label": "Copo", "goal_label": "Meta diária",
        "show_bar": "Mostrar cacto flutuante", "goal_done": "Meta de água atingida! 💧",
        "reminders": "Lembretes", "rem_water": "💧  Beber água", "rem_stretch": "🧘  Alongar",
        "rem_start": "Ativar", "rem_restart": "Reiniciar", "every": "a cada",
        "active_title": "Notas ativas", "hide_bar": "Esconder cacto",
        "tip_plus": "Somar um copo", "tip_minus": "Tirar um copo",
        "tip_bar": "Arraste para mover. Duplo clique abre o painel.",
        "sec_general": "Geral", "opt_sound": "🔊  Sons", "opt_notif": "🔔  Notificações do Windows",
        "sec_update": "Atualizações", "opt_update": "Atualizar automaticamente ao abrir",
        "opt_update_hint": "Baixa a versão nova do GitHub, instala e reabre o app sozinho.",
        "upd_check": "Procurar atualização agora", "upd_idle": "Versão instalada:",
        "upd_checking": "Procurando atualização…", "upd_latest": "Você já tem a versão mais recente:",
        "upd_downloading": "Baixando a versão", "upd_installing": "Instalando a versão",
        "upd_error": "Não foi possível atualizar agora. Verifique a internet e tente de novo.",
        "upd_manual": "Há uma versão nova. Baixe o instalador na página que abriu:",
        "title": "Nova Nota", "color_btn": "Escolher cor", "text_label": "Texto:",
        "repeat_label": "Duração (minutos):",
        "launch_btn": "＋  Lançar Nota", 
        "manage_label": "Ativas / Agendadas", "delete_btn": "Deletar",
        "water_text": "BEBER ÁGUA! 💧", "lang_label": "Idioma:",
        "stretch_text": "ALONGAR! 🧘",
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
        "tip_tutorial": "Como usar o Dodoit",
        "tip_done": "Marcar como concluída",
        "tip_snooze": "Esconder por 5 minutos",
        "tip_edit": "Editar texto, cor, urgência e categoria",
        "tip_del": "Apagar esta nota",
        "tip_clear": "Apaga todo o histórico de concluídas",
        "tip_settings": "Configurações: idioma, sons, exibição, sincronização e atualizações",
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
        "tutorial_title": "Como usar o Dodoit",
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
            "Na aba Saúde, digite o intervalo em minutos e ative cada lembrete. "
            "Se você demorar a fechá-los, eles ficam cada vez mais rápidos!\n\n"
            "▸ QUANTO VOCÊ JÁ BEBEU\n"
            "O ✓ da bolinha de água soma um copo; o ✕ dispensa sem somar. O cacto flutuante "
            "fica verde e forte conforme você bebe. Atrasado, ele fica triste; com até 30% da meta, marrom; "
            "sem água, cinza, e morre; "
            "beba para ele reviver. O vaso fica vermelho quando você está mais de um copo atrás do "
            "ritmo do dia. Use + e − para corrigir e arraste para mudar de lugar. "
            "O total zera à meia-noite.\n\n"
            "▸ META E ATRASO\n"
            "Na aba Água, informe peso e altura para calcular a meta. Ali você também vê a média "
            "por dia e quanto deixou de tomar. Os avisos de atraso ficam na aba Saúde.\n\n"
            "▸ PAINEL\n"
            "A aba Notas mostra as ativas (com filtro e ⏸ para pausar o movimento de todas). "
            "A aba Concluídas mostra o histórico e suas estatísticas (hoje / 7 dias / total).\n\n"
            "▸ SONS E NOTIFICAÇÕES 🔊🔔\n"
            "Ative ou desative em Configurações, onde também fica o idioma.\n\n"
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
        "tab_notes": "Notes", "tab_water": "Water", "tab_health": "Health",
        "week_title": "Last 7 days", "today": "Today", "weekdays": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
        "left_today": "{} L left to reach today's goal", "left_none": "Today's goal reached",
        "pace_late": "Behind: {} L below pace", "pace_ok": "On pace",
        "cactus_dead": "Your cactus died of thirst. Drink water to revive it!",
        "avg_day": "Daily average", "missed7": "Missed in 7 days", "missed30": "Missed in 30 days",
        "week_hint": "Based on your current goal. Today and days with no entries are not counted.",
        "body_title": "My goal", "weight_label": "Weight (kg)", "height_label": "Height (cm)",
        "calc_btn": "Calculate", "body_bad": "Enter a weight of 30 to 300 kg and a height of 120 to 230 cm.",
        "body_none": "Enter your weight and height to calculate how much to drink per day.",
        "body_auto": "Your BMI is {}. Calculated goal in use: {} L per day.",
        "body_manual": "Your BMI is {}. The suggestion is {} L; you are using a manual goal.",
        "body_hint": "General estimate of 35 ml per kilo. Not a substitute for medical advice.",
        "alerts_title": "Behind-pace alerts", "opt_alerts": "Alert me when I'm behind on water",
        "opt_alert_sound": "Play a sound with these alerts",
        "alerts_hint": "Within these hours, alerts every 2 hours if you are more than one cup behind pace, "
                       "and once a day if your 7-day average is low.",
        "from_label": "From", "to_label": "To",
        "alert_pace": "You are {} L behind today's pace. How about a glass of water? 💧",
        "alert_avg": "Your average is {} L per day, below your goal of {} L. 💧", "tab_done": "Done",
        "more_opts": "More options  ▾", "less_opts": "Fewer options  ▴",
        "water_today": "Water today", "cup_label": "Cup", "goal_label": "Daily goal",
        "show_bar": "Show floating cactus", "goal_done": "Water goal reached! 💧",
        "reminders": "Reminders", "rem_water": "💧  Drink water", "rem_stretch": "🧘  Stretch",
        "rem_start": "Start", "rem_restart": "Restart", "every": "every",
        "active_title": "Active notes", "hide_bar": "Hide cactus",
        "tip_plus": "Add one cup", "tip_minus": "Remove one cup",
        "tip_bar": "Drag to move. Double-click opens the panel.",
        "sec_general": "General", "opt_sound": "🔊  Sounds", "opt_notif": "🔔  Windows notifications",
        "sec_update": "Updates", "opt_update": "Update automatically on launch",
        "opt_update_hint": "Downloads the new version from GitHub, installs it and reopens the app.",
        "upd_check": "Check for updates now", "upd_idle": "Installed version:",
        "upd_checking": "Checking for updates…", "upd_latest": "You already have the latest version:",
        "upd_downloading": "Downloading version", "upd_installing": "Installing version",
        "upd_error": "Couldn't update right now. Check your connection and try again.",
        "upd_manual": "A new version is out. Get the installer from the page that opened:",
        "title": "New Note", "color_btn": "Pick color", "text_label": "Text:",
        "repeat_label": "Duration (min):",
        "launch_btn": "＋  Launch Note", 
        "manage_label": "Active / Scheduled", "delete_btn": "Delete",
        "water_text": "DRINK WATER! 💧", "lang_label": "Language:",
        "stretch_text": "STRETCH! 🧘",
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
        "tip_tutorial": "How to use Dodoit",
        "tip_done": "Mark as completed",
        "tip_snooze": "Hide for 5 minutes",
        "tip_edit": "Edit text, color, urgency and category",
        "tip_del": "Delete this note",
        "tip_clear": "Erases the whole completed history",
        "tip_settings": "Settings: language, sounds, display, sync and updates",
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
        "tutorial_title": "How to use Dodoit",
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
            "In the Health tab, type the interval in minutes and start each reminder. "
            "The longer you take to close them, the faster they get!\n\n"
            "▸ HOW MUCH YOU DRANK\n"
            "✓ on the water ball adds one cup; ✕ dismisses it without adding. The floating cactus "
            "grows green and strong as you drink. Behind pace it gets sad; at 30% of the goal or less, brown; "
            "with no water it turns gray and dies; drink to "
            "revive it. The pot turns red when you are more than one cup behind the day's pace. "
            "Use + and − to adjust the total and drag it anywhere. "
            "It resets at midnight.\n\n"
            "▸ GOAL AND SHORTFALL\n"
            "In the Water tab, enter your weight and height to calculate the goal. It also shows your "
            "daily average and how much you missed. Behind-pace alerts are in the Health tab.\n\n"
            "▸ PANEL\n"
            "The Notes tab shows active notes (with a filter and ⏸ to pause all movement). "
            "The Done tab shows completed notes and your stats (today / 7 days / total).\n\n"
            "▸ SOUNDS AND NOTIFICATIONS 🔊🔔\n"
            "Toggle them in Settings, where you also pick the language.\n\n"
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
        self.hold_until = 0.0     # segue parada até aqui, mesmo sem o mouse em cima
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

        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))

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

    HOVER_HOLD = 2.0   # segundos parada depois que o mouse sai

    def _hover(self, inside):
        # Dá tempo de clicar nos botões mesmo se o mouse escapar da bolinha
        self.paused = inside
        self.hold_until = time.monotonic() + self.HOVER_HOLD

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

            if not hidden and not self.is_sleeping and not self.paused \
                    and time.monotonic() >= self.hold_until and not self.manager.all_paused:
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
        if self.is_exploding:
            return
        if self.is_water and self.color.lower() == WATER_COLOR:
            self.manager.drink(1)              # um copo a mais no total do dia
        self.manager.log_done(self)
        self.start_explosion(self._explode_dest())

    def handle_close(self):
        # Fechar também explode; recorrentes dormem até o próximo ciclo
        self.start_explosion(self._explode_dest())

    def destroy_and_remove(self):
        self.manager.remove_note(self)
        self.destroy()


# --- Barrinha flutuante com a água do dia ---
class WaterBar(tk.Toplevel):
    # Cacto em 100% de escala do Windows: enche de baixo para cima; − e + ficam ao lado do tronco
    W, H = 132, 178
    MINUS, PLUS, BTN_R = (17, 116), (115, 116), 13

    def __init__(self, manager):
        super().__init__(manager.root)
        self.manager = manager
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-transparentcolor", KEY_COLOR)
        try: k = ctk.ScalingTracker.get_window_dpi_scaling(manager.root)
        except Exception: k = 1.0
        self.k = k
        self.w, self.h = int(self.W * k), int(self.H * k)
        self.canvas = tk.Canvas(self, width=self.w, height=self.h, bg=KEY_COLOR,
                                highlightthickness=0, cursor="hand2")
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self.zone = None      # "minus", "plus" ou None (corpo da barra)
        self._drag = None
        self._pos = None      # última posição durante o arraste

        x, y = manager.cfg.get("bar_x"), manager.cfg.get("bar_y")
        if manager.cfg.get("bar_shape") != "cactus":
            # A barra da 5.3 era deitada (246 x 42): o cacto nasce com a base no mesmo lugar
            if isinstance(x, int) and isinstance(y, int):
                x, y = x + int(246 * k) - self.w, y + int(42 * k) - self.h
                manager.cfg["bar_x"], manager.cfg["bar_y"] = x, y
            manager.cfg["bar_shape"] = "cactus"
            manager.save_config()
        if not isinstance(x, int) or not isinstance(y, int) \
                or not point_on_screen(x + self.w // 2, y + self.h // 2):
            x = self.winfo_screenwidth() - self.w - 24
            y = self.winfo_screenheight() - self.h - int(72 * k)
        self.geometry(f"{self.w}x{self.h}+{x}+{y}")

        c = self.canvas
        c.bind("<Motion>", self._on_motion)
        c.bind("<Leave>", lambda e: self._set_zone(None))
        c.bind("<ButtonPress-1>", self._on_press)
        c.bind("<B1-Motion>", self._on_drag)
        c.bind("<ButtonRelease-1>", self._on_release)
        c.bind("<Double-Button-1>", self._on_double)
        c.bind("<Button-3>", self._on_menu)
        Tooltip(c, self._tip)
        self.redraw()
        self.sync_visibility()

    def _text(self, key):
        return LANGUAGES[self.manager.lang_var.get()][key]

    def _tip(self):
        if self._drag: return ""
        if self.zone: return self._text("tip_" + self.zone)
        m = self.manager
        pace = self._text("pace_late").format(m._litres(m.water_behind())) + "\n" if m.water_late() else ""
        if m.cactus_life() <= 0: pace = self._text("cactus_dead") + "\n" + pace
        return pace + self._text("tip_bar")

    def _zone_at(self, x, y):
        for zone, (cx, cy) in (("minus", self.MINUS), ("plus", self.PLUS)):
            if math.hypot(x / self.k - cx, y / self.k - cy) <= self.BTN_R + 2:
                return zone
        return None

    def _set_zone(self, zone):
        if zone != self.zone:
            self.zone = zone
            self.redraw()

    def _on_motion(self, e):
        self._set_zone(self._zone_at(e.x, e.y))

    def _on_press(self, e):
        zone = self._zone_at(e.x, e.y)
        if zone:
            self.manager.drink(1 if zone == "plus" else -1)
        else:
            self._drag = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())

    def _on_drag(self, e):
        if self._drag:
            self._pos = (e.x_root - self._drag[0], e.y_root - self._drag[1])
            self.geometry("+%d+%d" % self._pos)

    def _on_release(self, e):
        if self._drag:
            self._drag = None
            if self._pos:
                self.manager.cfg["bar_x"], self.manager.cfg["bar_y"] = self._pos
                self._pos = None
                self.manager.save_config()

    def _on_double(self, e):
        if self._zone_at(e.x, e.y):
            self._on_press(e)          # cliques rápidos no + ou no − contam todos
        else:
            self._drag = None
            self.manager.open_panel("water")

    def _on_menu(self, e):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label=self._text("tray_open"), command=lambda: self.manager.open_panel("water"))
        m.add_command(label=self._text("hide_bar"), command=lambda: self.manager.set_show_bar(False))
        try: m.tk_popup(e.x_root, e.y_root)
        finally: m.grab_release()

    def sync_visibility(self):
        if self.manager.cfg["show_bar"] and not self.manager.balls_hidden:
            self.deiconify()
            self.after(60, self.apply_prefs)
        else:
            self.withdraw()

    def apply_prefs(self):
        try:
            self.attributes("-topmost", bool(self.manager.topmost))
            set_capture_excluded(self, self.manager.hide_in_capture)
        except Exception:
            pass

    def keep_on_top(self):
        if self.manager.topmost and self.winfo_viewable():
            self.lift()

    def redraw(self):
        m = self.manager
        img, mask = self.render(self.k, m.water_total() / m.water_goal, m.cactus_life(), m.water_late(),
                                m.water_text(), self.zone)
        self.w, self.h = img.size
        out = Image.new("RGB", img.size, KEY_RGB)
        out.paste(img, (0, 0), mask.point(lambda a: 255 if a >= 128 else 0))
        self._photo = ImageTk.PhotoImage(out, master=self)
        self.canvas.itemconfig(self.item, image=self._photo)

    @classmethod
    def render(cls, scale, drunk, life, late, text, zone=None):
        # drunk: fração da meta já bebida; life: 1 = saudável, 0 = morto de sede.
        # Desenha em 3x e reduz: bordas e textos lisos. Devolve (imagem, máscara).
        k = 3 * scale
        out = (int(cls.W * scale), int(cls.H * scale))
        size = (out[0] * 3, out[1] * 3)
        p = lambda *v: [int(n * k) for n in v]
        mix = lambda a, b, t: a + (b - a) * t
        dry = late and drunk <= 0.3         # atrasado e com até 30% da meta: marrom, cinza só no fim
        def color(dead, alive, brown=None):
            pair = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (dead, brown if dry and brown else alive)]
            return tuple(int(mix(x, y, min(1.0, life / 0.3) if dry else life)) for x, y in zip(*pair))
        strong = min(1.0, drunk) * life
        dead = life <= 0

        # Esqueleto: o tronco tomba e os braços caem conforme a vida acaba; a água engrossa tudo
        sag = (1 - life) ** 1.5
        base, bend = (66, 140), (66, mix(80, 62, life))
        top = (66 + 26 * sag, mix(62, 34, life))
        def trunk(t):
            return tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c for a, b, c in zip(base, bend, top))
        thick = mix(15, 18, life) + 6 * strong
        arm = mix(6.5, 8.5, life) + 2.5 * strong
        blobs = [(*trunk(i / 40), thick) for i in range(41)]
        for side, up in ((-1, 0), (1, -8)):
            path = [(66, mix(84, 88, life) + up), (66 + side * 40, mix(76, 88, life) + up),
                    (66 + side * mix(46, 42, life), mix(94, 50, life) + up * life)]
            for (x0, y0), (x1, y1) in zip(path, path[1:]):
                blobs += [(mix(x0, x1, i / 16), mix(y0, y1, i / 16), arm) for i in range(17)]
            if strong > 0.6:                    # muque
                blobs.append((66 + side * 37, 80 + up, arm + 9 * (strong - 0.6)))

        def silhouette(shrink):
            im = Image.new("L", size, 0)
            sd = ImageDraw.Draw(im)
            for x, y, r in blobs:
                r -= shrink
                sd.ellipse(p(x - r, y - r, x + r, y + r), fill=255)
            sd.rectangle(p(0, 140, cls.W, cls.H), fill=0)
            return im

        line = "#f87171" if late else color("#c3c7ce", "#86efac")
        body = Image.new("RGB", size, line)
        flesh = Image.new("RGB", size, color("#62666e", "#1f6b3a", "#6b4423"))
        d = ImageDraw.Draw(flesh)
        d.rectangle(p(0, 134 - 124 * min(1.0, drunk), cls.W, cls.H), fill=color("#8b9099", "#22c55e", "#a8703a"))
        rib = color("#4b4f56", "#15803d", "#472b14")
        for off in (-0.5, 0, 0.5):
            for t0, t1 in ((0.08, 0.42), (0.84, 1.0)):
                pts = [trunk(mix(t0, t1, i / 8)) for i in range(9)]
                d.line([v for x, y in pts for v in p(x + off * thick, y)], fill=rib, width=int(1.6 * k))
        body.paste(flesh, (0, 0), silhouette(1.6))

        # rosto: também mostra o estado para quem não distingue as cores
        d = ImageDraw.Draw(body)
        fx, fy = trunk(0.68)
        w = max(1, int(2 * k))
        for x in (fx - 7, fx + 7):
            if dead:
                d.line(p(x - 3, fy - 4, x + 3, fy + 2), fill="#ffffff", width=w)
                d.line(p(x - 3, fy + 2, x + 3, fy - 4), fill="#ffffff", width=w)
            else:
                d.ellipse(p(x - 2.6, fy - 4, x + 2.6, fy + 2), fill="#ffffff")
        if dead:
            d.line(p(fx - 5, fy + 9, fx + 5, fy + 9), fill="#ffffff", width=w)
        elif late:
            d.arc(p(fx - 6, fy + 7, fx + 6, fy + 17), 200, 340, fill="#ffffff", width=w)
        else:
            d.arc(p(fx - 6, fy + 1, fx + 6, fy + 12), 20, 160, fill="#ffffff", width=w)

        # vaso com o total do dia: vermelho no atraso
        shape = silhouette(0)
        sd = ImageDraw.Draw(shape)
        pot = ((12, 140, 120, 176, 9), (6, 132, 126, 145, 5))
        fills = ("#7f1d1d", "#b91c1c") if late else ("#122033", "#1e3350")
        for x0, y0, x1, y1, r in pot:
            sd.rounded_rectangle(p(x0, y0, x1, y1), radius=int(r * k), fill=255)
            d.rounded_rectangle(p(x0, y0, x1, y1), radius=int(r * k), fill=line)
        for (x0, y0, x1, y1, r), fill in zip(pot, fills):
            d.rounded_rectangle(p(x0 + 1.5, y0 + 1.5, x1 - 1.5, y1 - 1.5), radius=int((r - 1) * k), fill=fill)
        fs = int(16 * k)
        while fs > 8 and d.textlength(text, font=cls._font(fs)) > 98 * k:
            fs -= 1
        d.text(p(66, 159), text, font=cls._font(fs), fill="#ffffff", anchor="mm")

        # botões − e +
        for name, (x, y) in (("minus", cls.MINUS), ("plus", cls.PLUS)):
            r = cls.BTN_R
            for draw, fill in ((sd, 255), (d, line)):
                draw.ellipse(p(x - r, y - r, x + r, y + r), fill=fill)
            d.ellipse(p(x - r + 1.5, y - r + 1.5, x + r - 1.5, y + r - 1.5),
                      fill="#0ea5e9" if zone == name else "#1e3350")
            d.rectangle(p(x - 6, y - 1.2, x + 6, y + 1.2), fill="#ffffff")
            if name == "plus":
                d.rectangle(p(x - 1.2, y - 6, x + 1.2, y + 6), fill="#ffffff")
        return body.resize(out, Image.LANCZOS), shape.resize(out, Image.LANCZOS)

    @staticmethod
    def _font(size):
        try: return ImageFont.truetype("segoeuib.ttf", size)
        except OSError: return ImageFont.load_default(size)


# --- Painel de controle (novo visual em CustomTkinter) ---
class AppManager:
    def __init__(self):
        register_app_identity()
        ensure_autostart()
        self.root = ctk.CTk()
        self.root.title(WINDOW_TITLE)
        self.root.geometry("430x700")
        self.root.minsize(410, 560)
        self.root.configure(fg_color=BG)
        try:
            self.root.iconbitmap(resource_path("icone.ico"))
        except: pass

        self.notes = []
        self.history = []
        self.deleted = {}          # id -> quando foi apagada (propaga exclusões na sincronização)
        self.hist_cleared = 0      # histórico limpo até este instante
        # Água: cada copo é um registro próprio, então dois computadores somam sem conflito
        self.water = []            # [{"id", "t", "ml"}]; ml negativo = correção
        self.water_cup, self.water_goal, self.water_cfg_at = 250, 2000, 0
        self.body_weight, self.body_height = 0, 0       # kg, cm (0 = não informado)
        self.goal_auto = False                          # meta calculada pelo peso e altura
        self.pace_start, self.pace_end = 8, 22          # horas em que a meta é distribuída
        self._started_at = time.time()
        self._water_minute = None
        self.water_bar = None
        self._water_day = day_start()
        self._upd = ("idle", "")   # estado mostrado nas configurações
        self._upd_busy = False
        self.all_paused = False
        self.balls_hidden = False  # escondidas automaticamente (tela cheia)
        self._applying = False     # aplicando dados de fora: não registra exclusão nem salva
        self.selected_color = "#ffe066"
        self.size_var = tk.IntVar(value=100)

        self.cfg = self._load_config()
        self.topmost = self.cfg["topmost"]
        self.hide_in_capture = self.cfg["hide_capture"]
        self.hide_fullscreen = self.cfg["hide_fullscreen"]
        self.sound_on = bool(self.cfg["sound"])
        self.notif_on = bool(self.cfg["notif"])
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
        self.water_bar = WaterBar(self)
        self.update_ui()
        threading.Thread(target=self.create_tray, daemon=True).start()
        threading.Thread(target=self._sync_worker, daemon=True).start()
        self.root.after(1500, self._fullscreen_tick)
        if self.cfg["auto_update"] and is_installed():
            self.root.after(4000, lambda: self.check_update(manual=False))
        self.root.mainloop()

    def _card(self, parent, **pack):
        card = ctk.CTkFrame(parent, corner_radius=16, fg_color=CARD, border_width=1, border_color=LINE)
        card.pack(**{"fill": "x", "pady": (0, 12), **pack})
        return card

    def _build_ui(self):
        font = lambda size, bold=False: ctk.CTkFont(size=size, weight="bold" if bold else "normal")
        ghost = dict(fg_color="transparent", border_width=1, border_color=LINE,
                     text_color=TEXT, hover_color=SOFT_HOVER)
        field = dict(fg_color=FIELD, border_color=LINE, border_width=1, corner_radius=10)
        menu = dict(fg_color=FIELD, button_color=FIELD, button_hover_color=SOFT_HOVER, text_color=TEXT)
        caption = dict(font=font(12), text_color=MUTED, anchor="w")

        # Cabeçalho
        header = ctk.CTkFrame(self.root, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 10))
        try:
            ico = Image.open(resource_path("icone.ico")).convert("RGBA").resize((120, 120), Image.LANCZOS)
            mask = Image.new("L", ico.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, 119, 119], radius=30, fill=255)
            ico.putalpha(mask)
            self._logo = ctk.CTkImage(ico, size=(30, 30))
            ctk.CTkLabel(header, text="", image=self._logo).pack(side="left", padx=(0, 10))
        except Exception:
            pass
        ctk.CTkLabel(header, text="Dodoit", font=font(24, True), text_color=TEXT).pack(side="left")
        self.set_btn = ctk.CTkButton(header, text="⚙", width=36, height=34, corner_radius=10,
                                     font=font(16), command=self.show_settings, **ghost)
        self.set_btn.pack(side="right")
        self.tut_btn = ctk.CTkButton(header, text="?", width=36, height=34, corner_radius=10,
                                     font=font(15, True), command=self.show_tutorial, **ghost)
        self.tut_btn.pack(side="right", padx=(0, 8))

        # Navegação: Notas / Água / Saúde / Concluídas
        self.nav = ctk.CTkSegmentedButton(self.root, values=["1", "2", "3", "4"], height=38, corner_radius=12,
                                          font=font(13, True), fg_color=CARD, unselected_color=CARD,
                                          unselected_hover_color=SOFT_HOVER, selected_color=ACCENT,
                                          selected_hover_color=ACCENT_HOVER, text_color=TEXT,
                                          command=self._on_nav)
        self.nav.pack(fill="x", padx=20, pady=(0, 12))

        # Rodapé (link pro site do estúdio)
        footer = ctk.CTkLabel(self.root, text="By Studio Guerra", font=ctk.CTkFont(size=11, underline=True),
                              text_color=MUTED, cursor="hand2")
        footer.pack(side="bottom", pady=(0, 8))
        footer.bind("<Button-1>", lambda e: webbrowser.open("https://guerra3d.com"))

        self.pages = {k: ctk.CTkFrame(self.root, fg_color="transparent") for k in self.PAGES}
        self.page = "notes"
        self._build_notes_page(self.pages["notes"], font, ghost, field, menu, caption)
        self._build_water_page(self.pages["water"], font, ghost, field, menu, caption)
        self._build_health_page(self.pages["health"], font, field, menu, caption)
        self._build_done_page(self.pages["done"], font, ghost)
        self.show_page("notes")

    PAGES = ("notes", "water", "health", "done")

    def _build_notes_page(self, page, font, ghost, field, menu, caption):
        card = self._card(page)
        self.t_l = ctk.CTkLabel(card, text="", font=font(15, True), text_color=TEXT)
        self.t_l.pack(anchor="w", padx=16, pady=(12, 6))
        self.entry = ctk.CTkEntry(card, height=40, font=font(13), **field)
        self.entry.pack(fill="x", padx=16, pady=(0, 10))
        self.entry.bind("<Return>", lambda e: self.add_note())

        # Cores prontas + cor livre
        color_row = ctk.CTkFrame(card, fg_color="transparent")
        color_row.pack(fill="x", padx=16, pady=(0, 10))
        self.swatches = {}
        for c in PALETTE:
            b = ctk.CTkButton(color_row, text="", width=28, height=28, corner_radius=14, fg_color=c,
                              hover_color=c, border_color=TEXT, border_width=0,
                              command=lambda c=c: self._set_color(c))
            b.pack(side="left", padx=(0, 7))
            self.swatches[c] = b
        self.c_btn = ctk.CTkButton(color_row, text="", height=28, width=60, corner_radius=14, font=font(12),
                                   command=self.pick_color, **ghost)
        self.c_btn.pack(side="left", fill="x", expand=True)

        self._size_idx = 0
        self.size_seg = ctk.CTkSegmentedButton(card, values=["P", "M", "G"], height=32, corner_radius=10,
                                               fg_color=FIELD, unselected_color=FIELD, text_color=TEXT,
                                               unselected_hover_color=SOFT_HOVER, selected_color=ACCENT,
                                               selected_hover_color=ACCENT_HOVER, command=self._on_size)
        self.size_seg.pack(fill="x", padx=16, pady=(0, 6))

        # Opções avançadas, recolhidas por padrão
        self.more_btn = ctk.CTkButton(card, text="", height=28, corner_radius=8, font=font(12),
                                      fg_color="transparent", hover_color=SOFT_HOVER, text_color=MUTED,
                                      command=self._toggle_more)
        self.more_btn.pack(fill="x", padx=16, pady=(0, 6))
        self.more = ctk.CTkFrame(card, fg_color="transparent")
        self.d_l = ctk.CTkLabel(self.more, text="", **caption)
        self.d_l.pack(anchor="w")
        d_row = ctk.CTkFrame(self.more, fg_color="transparent")
        d_row.pack(fill="x", pady=(2, 8))
        self.d_e = ctk.CTkEntry(d_row, width=72, height=34, justify="center", **field)
        self.d_e.insert(0, "0")
        self.d_e.pack(side="left")
        self._rec_idx = 0
        self.rec_menu = ctk.CTkOptionMenu(d_row, values=["—"], height=34, corner_radius=10, font=font(12),
                                          command=self._on_rec, **menu)
        self.rec_menu.pack(side="left", fill="x", expand=True, padx=(10, 0))
        # aparece só quando a recorrência é "a cada X min"
        self.rec_e = ctk.CTkEntry(d_row, width=58, height=34, justify="center", **field)
        self.rec_e.insert(0, "30")
        self.cat_l = ctk.CTkLabel(self.more, text="", **caption)
        self.cat_l.pack(anchor="w")
        pc_row = ctk.CTkFrame(self.more, fg_color="transparent")
        pc_row.pack(fill="x", pady=(2, 10))
        self.cat_cb = ctk.CTkComboBox(pc_row, values=[""], height=34, button_color=LINE, **field)
        self.cat_cb.set("")
        self.cat_cb.pack(side="left", fill="x", expand=True)
        self.urgent_sw = ctk.CTkSwitch(pc_row, text="", progress_color="#ef4444", text_color=TEXT)
        self.urgent_sw.pack(side="left", padx=(12, 0))

        self.ln_b = ctk.CTkButton(card, text="", height=42, corner_radius=12, font=font(14, True),
                                  fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.add_note)
        self.ln_b.pack(fill="x", padx=16, pady=(0, 14))

        # Lista de ativas
        m_row = ctk.CTkFrame(page, fg_color="transparent")
        m_row.pack(fill="x", pady=(0, 4))
        self.act_l = ctk.CTkLabel(m_row, text="", font=font(14, True), text_color=TEXT)
        self.act_l.pack(side="left", padx=(4, 0))
        self.pause_btn = ctk.CTkButton(m_row, text="⏸", width=36, height=30, corner_radius=8,
                                       font=font(13), command=self.toggle_pause, **ghost)
        self.pause_btn.pack(side="right")
        self.filter_menu = ctk.CTkOptionMenu(m_row, values=["—"], width=120, height=30, corner_radius=8,
                                             font=font(12), command=lambda v: self.update_list(),
                                             **{**menu, "fg_color": CARD, "button_color": CARD})
        self.filter_menu.pack(side="right", padx=(0, 8))
        self.list_frame = ctk.CTkScrollableFrame(page, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True)

    def _build_water_page(self, page, font, ghost, field, menu, caption):
        page = ctk.CTkScrollableFrame(page, fg_color="transparent")
        page.pack(fill="both", expand=True)
        # Água do dia
        card = self._card(page)
        self.wd_l = ctk.CTkLabel(card, text="", font=font(15, True), text_color=TEXT)
        self.wd_l.pack(anchor="w", padx=16, pady=(12, 0))
        big = ctk.CTkFrame(card, fg_color="transparent")
        big.pack(fill="x", padx=16, pady=(2, 6))
        self.wd_total = ctk.CTkLabel(big, text="", font=font(30, True), text_color=("#0369a1", "#38bdf8"))
        self.wd_total.pack(side="left")
        self.wd_pct = ctk.CTkLabel(big, text="", font=font(16, True), text_color=MUTED)
        self.wd_pct.pack(side="right")
        self.wd_prog = ctk.CTkProgressBar(card, height=12, corner_radius=6, fg_color=FIELD,
                                          progress_color=WATER_COLOR)
        self.wd_prog.pack(fill="x", padx=16, pady=(0, 6))
        self.wd_left = ctk.CTkLabel(card, text="", font=font(13), text_color=TEXT, height=20)
        self.wd_left.pack(anchor="w", padx=16)
        self.wd_pace = ctk.CTkLabel(card, text="", font=font(13, True), height=20)
        self.wd_pace.pack(anchor="w", padx=16, pady=(0, 10))
        b_row = ctk.CTkFrame(card, fg_color="transparent")
        b_row.pack(fill="x", padx=16, pady=(0, 12))
        self.minus_btn = ctk.CTkButton(b_row, text="−", width=52, height=42, corner_radius=12,
                                       font=font(18, True), command=lambda: self.drink(-1), **ghost)
        self.minus_btn.pack(side="left", padx=(0, 8))
        self.plus_btn = ctk.CTkButton(b_row, text="", height=42, corner_radius=12, font=font(14, True),
                                      fg_color=WATER_HOVER, hover_color="#0369a1",
                                      command=lambda: self.drink(1))
        self.plus_btn.pack(side="left", fill="x", expand=True)

        # Semana: um dia por coluna, mais o que deixou de tomar
        card = self._card(page)
        self.week_l = ctk.CTkLabel(card, text="", font=font(15, True), text_color=TEXT)
        self.week_l.pack(anchor="w", padx=16, pady=(12, 4))
        chart = ctk.CTkFrame(card, fg_color="transparent")
        chart.pack(fill="x", padx=10)
        self.day_cols = []
        for i in range(8):
            chart.grid_columnconfigure(i, weight=1, uniform="d")
            val = ctk.CTkLabel(chart, text="", font=font(11), text_color=TEXT, height=18)
            val.grid(row=0, column=i)
            bar = ctk.CTkProgressBar(chart, orientation="vertical", width=20, height=84, corner_radius=10,
                                     fg_color=FIELD)
            bar.grid(row=1, column=i)
            day = ctk.CTkLabel(chart, text="", font=font(11, i == 7), text_color=TEXT if i == 7 else MUTED,
                               height=20)
            day.grid(row=2, column=i)
            self.day_cols.append((val, bar, day))
        stats = ctk.CTkFrame(card, fg_color="transparent")
        stats.pack(fill="x", padx=12, pady=(10, 0))
        self.ws_vals, self.ws_caps = [], []
        for i in range(3):
            stats.grid_columnconfigure(i, weight=1, uniform="s")
            v = ctk.CTkLabel(stats, text="", font=font(18, True), text_color=TEXT)
            v.grid(row=0, column=i)
            cp = ctk.CTkLabel(stats, text="", font=font(11), text_color=MUTED, height=16)
            cp.grid(row=1, column=i)
            self.ws_vals.append(v)
            self.ws_caps.append(cp)
        self.week_hint = ctk.CTkLabel(card, text="", justify="left", wraplength=310, **{**caption, "font": font(11)})
        self.week_hint.pack(anchor="w", padx=16, pady=(8, 12))

        # Meta pelo corpo, copo e meta manual
        card = self._card(page)
        self.body_l = ctk.CTkLabel(card, text="", font=font(15, True), text_color=TEXT)
        self.body_l.pack(anchor="w", padx=16, pady=(12, 4))
        opt = ctk.CTkFrame(card, fg_color="transparent")
        opt.pack(fill="x", padx=16)
        opt.grid_columnconfigure((0, 1, 2), weight=1, uniform="w")
        self.weight_l = ctk.CTkLabel(opt, text="", **caption)
        self.weight_l.grid(row=0, column=0, sticky="w")
        self.height_l = ctk.CTkLabel(opt, text="", **caption)
        self.height_l.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.weight_e = ctk.CTkEntry(opt, height=34, width=60, justify="center", **field)
        self.weight_e.grid(row=1, column=0, sticky="ew")
        self.height_e = ctk.CTkEntry(opt, height=34, width=60, justify="center", **field)
        self.height_e.grid(row=1, column=1, sticky="ew", padx=(8, 0))
        self.calc_btn = ctk.CTkButton(opt, text="", height=34, width=60, corner_radius=10, font=font(12, True),
                                      fg_color=WATER_HOVER, hover_color="#0369a1", command=self.calc_goal)
        self.calc_btn.grid(row=1, column=2, sticky="ew", padx=(8, 0))
        for e in (self.weight_e, self.height_e):
            e.bind("<Return>", lambda _: self.calc_goal())
        self.body_info = ctk.CTkLabel(card, text="", font=font(13), text_color=TEXT, justify="left",
                                      anchor="w", wraplength=310)
        self.body_info.pack(anchor="w", padx=16, pady=(8, 0))
        self.body_hint = ctk.CTkLabel(card, text="", justify="left", wraplength=310, **{**caption, "font": font(11)})
        self.body_hint.pack(anchor="w", padx=16, pady=(0, 6))
        opt = ctk.CTkFrame(card, fg_color="transparent")
        opt.pack(fill="x", padx=16, pady=(0, 10))
        opt.grid_columnconfigure((0, 1), weight=1, uniform="w")
        self.cup_l = ctk.CTkLabel(opt, text="", **caption)
        self.cup_l.grid(row=0, column=0, sticky="w")
        self.goal_l = ctk.CTkLabel(opt, text="", **caption)
        self.goal_l.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.cup_menu = ctk.CTkOptionMenu(opt, values=["—"], height=34, corner_radius=10,
                                          command=self._on_cup, **menu)
        self.cup_menu.grid(row=1, column=0, sticky="ew")
        self.goal_menu = ctk.CTkOptionMenu(opt, values=["—"], height=34, corner_radius=10,
                                           command=self._on_goal, **menu)
        self.goal_menu.grid(row=1, column=1, sticky="ew", padx=(10, 0))
        self.bar_sw = ctk.CTkSwitch(card, text="", font=font(13), text_color=TEXT,
                                    command=lambda: self.set_show_bar(self.bar_sw.get() == 1))
        if self.cfg["show_bar"]: self.bar_sw.select()
        self.bar_sw.pack(anchor="w", padx=16, pady=(4, 14))

    def _build_health_page(self, page, font, field, menu, caption):
        # Lembretes
        card = self._card(page)
        self.rem_l = ctk.CTkLabel(card, text="", font=font(15, True), text_color=TEXT)
        self.rem_l.pack(anchor="w", padx=16, pady=(12, 4))
        self.every_ls = []

        def reminder(minutes, color, hover, command, bottom):
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=(4, bottom))
            name = ctk.CTkLabel(row, text="", font=font(13), text_color=TEXT, anchor="w")
            name.pack(side="left", fill="x", expand=True)
            btn = ctk.CTkButton(row, text="", width=84, height=34, corner_radius=10, font=font(12, True),
                                fg_color=color, hover_color=hover, command=command)
            btn.pack(side="right")
            ctk.CTkLabel(row, text="min", font=font(12), text_color=MUTED).pack(side="right", padx=(4, 10))
            e = ctk.CTkEntry(row, width=50, height=34, justify="center", **field)
            e.insert(0, minutes)
            e.pack(side="right")
            every = ctk.CTkLabel(row, text="", font=font(12), text_color=MUTED)
            every.pack(side="right", padx=(0, 6))
            self.every_ls.append(every)
            return name, btn, e

        self.wt_n, self.wt_b, self.wt_e = reminder("30", WATER_HOVER, "#0369a1", self.add_water, 4)
        self.st_n, self.st_b, self.st_e = reminder("60", "#15803d", "#166534", self.add_stretch, 14)

        # Avisos de atraso na água
        card = self._card(page)
        self.al_l = ctk.CTkLabel(card, text="", font=font(15, True), text_color=TEXT)
        self.al_l.pack(anchor="w", padx=16, pady=(12, 6))
        self.al_sw = ctk.CTkSwitch(card, text="", font=font(13), text_color=TEXT, command=self._on_alerts)
        if self.cfg["water_alerts"]: self.al_sw.select()
        self.al_sw.pack(anchor="w", padx=16)
        self.als_sw = ctk.CTkSwitch(card, text="", font=font(13), text_color=TEXT, command=self._on_alert_sound)
        if self.cfg["alert_sound"]: self.als_sw.select()
        self.als_sw.pack(anchor="w", padx=16, pady=(8, 0))
        self.al_hint = ctk.CTkLabel(card, text="", justify="left", wraplength=340, **caption)
        self.al_hint.pack(anchor="w", padx=16, pady=(6, 6))
        opt = ctk.CTkFrame(card, fg_color="transparent")
        opt.pack(fill="x", padx=16, pady=(0, 14))
        opt.grid_columnconfigure((0, 1), weight=1, uniform="w")
        self.from_l = ctk.CTkLabel(opt, text="", **caption)
        self.from_l.grid(row=0, column=0, sticky="w")
        self.to_l = ctk.CTkLabel(opt, text="", **caption)
        self.to_l.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.from_menu = ctk.CTkOptionMenu(opt, values=[f"{h}h" for h in START_HOURS], height=34,
                                           corner_radius=10, command=self._on_hours, **menu)
        self.from_menu.grid(row=1, column=0, sticky="ew")
        self.to_menu = ctk.CTkOptionMenu(opt, values=[f"{h}h" for h in END_HOURS], height=34,
                                         corner_radius=10, command=self._on_hours, **menu)
        self.to_menu.grid(row=1, column=1, sticky="ew", padx=(10, 0))

    def _build_done_page(self, page, font, ghost):
        stats_row = ctk.CTkFrame(page, fg_color="transparent")
        stats_row.pack(fill="x", pady=(0, 10))
        self.stat_vals, self.stat_caps = [], []
        for i in range(3):
            box = ctk.CTkFrame(stats_row, corner_radius=14, fg_color=CARD, border_width=1, border_color=LINE)
            box.pack(side="left", fill="x", expand=True, padx=(0 if i == 0 else 8, 0))
            v = ctk.CTkLabel(box, text="0", font=font(22, True), text_color=TEXT)
            v.pack(pady=(10, 0))
            cp = ctk.CTkLabel(box, text="", font=font(11), text_color=MUTED)
            cp.pack(pady=(0, 8))
            self.stat_vals.append(v)
            self.stat_caps.append(cp)
        self.clear_btn = ctk.CTkButton(page, text="", height=34, corner_radius=10, font=font(12),
                                       command=self.clear_history, **ghost)
        self.clear_btn.pack(side="bottom", fill="x", pady=(8, 8))
        self.hist_frame = ctk.CTkScrollableFrame(page, fg_color="transparent")
        self.hist_frame.pack(fill="both", expand=True)

    def show_page(self, key):
        self.page = key
        for k, frame in self.pages.items():
            if k != key: frame.pack_forget()
        self.pages[key].pack(fill="both", expand=True, padx=20)
        self.nav.set(self.nav.cget("values")[self.PAGES.index(key)])

    def _on_nav(self, value):
        self.show_page(self.PAGES[list(self.nav.cget("values")).index(value)])

    def open_panel(self, page=None):
        if page: self.show_page(page)
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _toggle_more(self):
        if self.more.winfo_manager():
            self.more.pack_forget()
        else:
            self.more.pack(fill="x", padx=16, before=self.ln_b)
        self._more_label()

    def _more_label(self):
        l = LANGUAGES[self.lang_var.get()]
        self.more_btn.configure(text=l["less_opts" if self.more.winfo_manager() else "more_opts"])

    def _set_color(self, c):
        self.selected_color = c
        for k, b in self.swatches.items():
            b.configure(border_width=3 if k == c else 0)
        custom = c not in self.swatches
        self.c_btn.configure(border_color=c if custom else LINE, border_width=3 if custom else 1)

    # --- água do dia ---
    def water_total(self):
        start = day_start()
        return max(0, sum(w["ml"] for w in self.water if w["t"] >= start))

    def _litres(self, ml):
        txt = f"{ml / 1000:.2f}"
        if txt.endswith("0"): txt = txt[:-1]
        return txt.replace(".", ",") if self.lang_var.get() == "pt-BR" else txt

    def water_text(self):
        return f"{self._litres(self.water_total())} / {self._litres(self.water_goal)} L"

    def drink(self, cups):
        # Soma (+1) ou desfaz (−1) um copo; nunca deixa o total do dia negativo
        before = self.water_total()
        ml = max(-before, cups * self.water_cup)
        if not ml:
            return
        self.water.append({"id": uuid.uuid4().hex, "t": time.time(), "ml": ml})
        self._prune_water()
        self.save_data()
        self.update_water()
        if before < self.water_goal <= before + ml:
            self.alert(LANGUAGES[self.lang_var.get()]["goal_done"])

    def water_days(self, n):
        # [(data, ml)] dos n dias anteriores a hoje, do mais antigo ao mais recente
        totals = {}
        for w in self.water:
            day = datetime.date.fromtimestamp(w["t"])
            totals[day] = totals.get(day, 0) + w["ml"]
        today = datetime.date.today()
        days = [today - datetime.timedelta(days=i) for i in range(n, 0, -1)]
        return [(day, max(0, totals.get(day, 0))) for day in days]

    def water_stats(self, n):
        # (dias com registro, média por dia, total que faltou para a meta)
        used = [ml for _, ml in self.water_days(n) if ml > 0]
        avg = sum(used) / len(used) if used else 0
        return len(used), avg, sum(max(0, self.water_goal - ml) for ml in used)

    def water_behind(self, now=None):
        # Quanto falta para o ritmo: a meta é distribuída por igual entre o início e o fim do dia
        t = datetime.datetime.fromtimestamp(time.time() if now is None else now)
        hour = t.hour + t.minute / 60
        part = min(1.0, max(0.0, (hour - self.pace_start) / (self.pace_end - self.pace_start)))
        return max(0, int(self.water_goal * part - self.water_total()))

    def water_late(self, now=None):
        return self.water_behind(now) > self.water_cup

    def cactus_life(self):
        # 1 = em dia; chega a 0 (morto) quando o atraso alcança metade da meta. Beber revive.
        return max(0.0, 1 - self.water_behind() / (self.water_goal * 0.5))

    def _water_tick(self):
        minute = int(time.time() // 60)
        if minute == self._water_minute:
            return
        self._water_minute = minute
        self.update_water()
        self._check_water_alerts()

    def _check_water_alerts(self, now=None):
        # No máximo um aviso por vez; nada em tela cheia, fora do horário ou logo ao abrir
        now = time.time() if now is None else now
        t = datetime.datetime.fromtimestamp(now)
        if not self.cfg["water_alerts"] or self.balls_hidden or now - self._started_at < 60 \
                or not self.pace_start <= t.hour < self.pace_end:
            return
        l = LANGUAGES[self.lang_var.get()]
        last = self.cfg.get("water_alert_at") or 0
        today = t.date().isoformat()
        count, avg, _ = self.water_stats(7)
        if self.water_late(now) and not 0 <= now - last < ALERT_GAP:
            self.cfg["water_alert_at"] = now
            text = l["alert_pace"].format(self._litres(self.water_behind(now)))
        elif self.cfg.get("water_avg_day") != today and count >= AVG_MIN_DAYS \
                and avg < self.water_goal * 0.95 and not 0 <= now - last < 600:
            self.cfg["water_avg_day"] = today
            text = l["alert_avg"].format(self._litres(avg), self._litres(self.water_goal))
        else:
            return
        self.save_config()
        self.alert(text, sound=self.cfg["alert_sound"])

    def _prune_water(self):
        limit = day_start() - WATER_KEEP_DAYS * 86400
        self.water = [w for w in self.water if w["t"] >= limit]

    @staticmethod
    def _clean_water(items):
        # Ignora registros malformados vindos do disco ou da nuvem
        return [{"id": str(w["id"]), "t": w["t"], "ml": w["ml"]} for w in (items or [])
                if isinstance(w, dict) and w.get("id")
                and isinstance(w.get("t"), (int, float)) and isinstance(w.get("ml"), (int, float))]

    def _apply_water_cfg(self, c):
        # Copo, meta, corpo e horário: vale a alteração mais recente entre os computadores
        try:
            if not c or c["at"] <= self.water_cfg_at or c["cup"] <= 0 or c["goal"] <= 0:
                return
            cup, goal, at = int(c["cup"]), int(c["goal"]), c["at"]
            if "auto" in c:
                weight, height = float(c["weight"]), float(c["height"])
                start, end = int(c["start"]), int(c["end"])
                if start in START_HOURS and end in END_HOURS:
                    self.pace_start, self.pace_end = start, end
                valid = 30 <= weight <= 300 and 120 <= height <= 230
                self.body_weight, self.body_height = (weight, height) if valid else (0, 0)
                self.goal_auto = bool(c["auto"]) and valid
            elif goal != self.water_goal:
                self.goal_auto = False          # meta escolhida num computador ainda na 5.3
            self.water_cup, self.water_goal, self.water_cfg_at = cup, goal, at
            self._show_water_cfg()
            self._show_body_info()
        except (KeyError, TypeError, ValueError):
            pass

    def _show_water_cfg(self):
        for e, v in ((self.weight_e, self.body_weight), (self.height_e, self.body_height)):
            e.delete(0, "end")
            if v:
                e.insert(0, self._number(v))
        self.from_menu.set(f"{self.pace_start}h")
        self.to_menu.set(f"{self.pace_end}h")

    def _number(self, v):
        txt = f"{v:.1f}".removesuffix(".0")
        return txt.replace(".", ",") if self.lang_var.get() == "pt-BR" else txt

    def _water_cfg_changed(self):
        self.water_cfg_at = time.time()
        self.save_data()
        self.update_water()
        self._show_body_info()

    def _on_cup(self, value):
        self.water_cup = CUP_CHOICES[list(self.cup_menu.cget("values")).index(value)]
        self._water_cfg_changed()

    def _on_goal(self, value):
        self.water_goal = GOAL_CHOICES[list(self.goal_menu.cget("values")).index(value)]
        self.goal_auto = False
        self._water_cfg_changed()

    def calc_goal(self):
        weight, height = parse_number(self.weight_e.get()), parse_number(self.height_e.get())
        if 1.2 <= height <= 2.3:
            height *= 100                       # digitou em metros
        if not (30 <= weight <= 300 and 120 <= height <= 230):
            self.body_info.configure(text=LANGUAGES[self.lang_var.get()]["body_bad"], text_color=LATE_COLOR)
            return
        self.body_weight, self.body_height = round(weight, 1), round(height, 1)
        self.water_goal = body_goal(self.body_weight, self.body_height)[1]
        self.goal_auto = True
        self._show_water_cfg()
        self._water_cfg_changed()

    def _show_body_info(self):
        l = LANGUAGES[self.lang_var.get()]
        if self.body_weight and self.body_height:
            bmi, goal = body_goal(self.body_weight, self.body_height)
            text = l["body_auto" if self.goal_auto else "body_manual"].format(self._number(bmi), self._litres(goal))
        else:
            text = l["body_none"]
        self.body_info.configure(text=text, text_color=TEXT)

    def _on_hours(self, value=None):
        self.pace_start, self.pace_end = int(self.from_menu.get()[:-1]), int(self.to_menu.get()[:-1])
        self._water_cfg_changed()

    def _on_alerts(self):
        self.cfg["water_alerts"] = self.al_sw.get() == 1
        self.save_config()

    def _on_alert_sound(self):
        self.cfg["alert_sound"] = self.als_sw.get() == 1
        self.save_config()
        if self.cfg["alert_sound"]:
            self.play_alert()               # amostra do som

    def update_water(self):
        total = self.water_total()
        self.wd_total.configure(text=self.water_text())
        self.wd_pct.configure(text=f"{int(100 * total / self.water_goal)}%")
        self.wd_prog.set(min(1.0, total / self.water_goal))
        self.wd_prog.configure(progress_color=STRETCH_COLOR if total >= self.water_goal else WATER_COLOR)
        self.plus_btn.configure(text=f"+ {self.water_cup} ml")
        self.cup_menu.configure(values=[f"{c} ml" for c in CUP_CHOICES])
        self.cup_menu.set(f"{self.water_cup} ml")
        self.goal_menu.configure(values=[f"{self._litres(g)} L" for g in GOAL_CHOICES])
        self.goal_menu.set(f"{self._litres(self.water_goal)} L")
        l = LANGUAGES[self.lang_var.get()]
        done, late = total >= self.water_goal, self.water_late()
        self.wd_left.configure(text=l["left_none"] if done
                               else l["left_today"].format(self._litres(self.water_goal - total)))
        self.wd_pace.configure(text=l["pace_late"].format(self._litres(self.water_behind())) if late
                               else "" if done else l["pace_ok"],
                               text_color=("#dc2626", "#f87171") if late else ("#15803d", "#4ade80"))
        for (val, bar, day), (date, ml) in zip(self.day_cols,
                                               self.water_days(7) + [(datetime.date.today(), total)]):
            today = date == datetime.date.today()
            val.configure(text=self._litres(ml) if ml or today else "–")
            day.configure(text=l["today"] if today else l["weekdays"][date.weekday()])
            bar.configure(progress_color=FIELD if not ml else STRETCH_COLOR if ml >= self.water_goal
                          else LATE_COLOR if today and late else WATER_COLOR)
            bar.set(min(1.0, ml / self.water_goal))
        days, avg, missed = self.water_stats(7)
        days30, _, missed30 = self.water_stats(30)
        for v, ok, ml in zip(self.ws_vals, (days, days, days30), (avg, missed, missed30)):
            v.configure(text=f"{self._litres(ml)} L" if ok else "–")
        if self.water_bar:
            self.water_bar.redraw()

    def set_show_bar(self, value):
        self.cfg["show_bar"] = bool(value)
        (self.bar_sw.select if value else self.bar_sw.deselect)()
        self.water_bar.sync_visibility()
        self.save_config()

    # --- atualização automática ---
    def check_update(self, manual=True, attempt=0):
        if self._upd_busy:
            return
        self._upd_busy = True
        self._upd = ("upd_checking", "")

        def work():
            try:
                clean_old_updates()
                info = find_update()
                if not info:
                    result = ("upd_latest", APP_VERSION, None)
                elif not is_installed():
                    result = ("upd_manual", info["version"], None)
                elif not manual and self._tried_recently(info["version"]):
                    result = ("idle", "", None)
                else:
                    self._upd = ("upd_downloading", info["version"])
                    result = ("upd_installing", info["version"], download_update(info))
            except Exception:
                result = ("upd_error", "", None)
            self.root.after(0, lambda: self._update_result(result, manual, attempt))

        threading.Thread(target=work, daemon=True).start()

    def _tried_recently(self, version):
        # Se a instalação falhar, não fica tentando (e reabrindo o app) a cada abertura
        t = self.cfg.get("update_tried") or {}
        return t.get("version") == version and time.time() - t.get("at", 0) < 86400

    def _update_result(self, result, manual, attempt):
        state, version, path = result
        self._upd = (state, version)
        if path:
            self._install_when_idle(path, version)      # continua ocupado até fechar
            return
        self._upd_busy = False
        if state == "upd_manual" and manual:
            webbrowser.open(UPDATE_PAGE)
        elif state == "upd_error" and not manual and attempt < 3:
            # o Windows acabou de ligar e a rede ainda não subiu: tenta de novo
            self.root.after(60000, lambda: self.check_update(False, attempt + 1))

    def _install_when_idle(self, path, version):
        # Não interrompe quem está digitando uma nota, editando ou em tela cheia
        dialogs = [w for w in self.root.winfo_children()
                   if isinstance(w, ctk.CTkToplevel) and w is not getattr(self, "_settings_dlg", None)]
        if self.entry.get() or dialogs or self.balls_hidden:
            self.root.after(15000, lambda: self._install_when_idle(path, version))
            return
        self.cfg["update_tried"] = {"version": version, "at": time.time()}
        self.save_config()
        self.save_data()
        try:
            run_installer(path)
        except Exception:
            remove_update_file(path)
            self._upd, self._upd_busy = ("upd_error", ""), False
            return
        self._tray_quit()

    # --- ações de UI ---
    def _change_appearance(self, mode):
        ctk.set_appearance_mode(mode.lower())
        self.cfg["theme"] = mode
        self.save_config()

    def _on_lang(self, value=None):
        self.update_ui()
        self.save_config()
        dlg = getattr(self, "_settings_dlg", None)
        if dlg is not None and dlg.winfo_exists():
            dlg.destroy()                      # reabre já no idioma novo
            self.root.after(50, self.show_settings)

    def _on_size(self, value):
        self._size_idx = list(self.size_seg.cget("values")).index(value)
        self.size_var.set((100, 150, 200)[self._size_idx])

    def _set_sound(self, value):
        self.sound_on = bool(value)
        self.save_config()

    def _set_notif(self, value):
        self.notif_on = bool(value)
        self.save_config()

    def _set_auto_update(self, value):
        self.cfg["auto_update"] = bool(value)
        self.save_config()

    def update_ui(self, *args):
        l = LANGUAGES[self.lang_var.get()]
        self.nav.configure(values=[l["tab_notes"], l["tab_water"], l["tab_health"], l["tab_done"]])
        self.nav.set(self.nav.cget("values")[self.PAGES.index(self.page)])
        self.t_l.configure(text=l["title"])
        self.c_btn.configure(text=l["color_btn"])
        sizes = [l["size_p"], l["size_m"], l["size_g"]]
        self.size_seg.configure(values=sizes)
        self.size_seg.set(sizes[self._size_idx])
        self._set_color(self.selected_color)
        self._more_label()
        self.act_l.configure(text=l["active_title"])
        self.wd_l.configure(text=l["water_today"])
        self.cup_l.configure(text=l["cup_label"])
        self.goal_l.configure(text=l["goal_label"])
        self.bar_sw.configure(text=l["show_bar"])
        self.rem_l.configure(text=l["reminders"])
        for w, key in ((self.week_l, "week_title"), (self.week_hint, "week_hint"), (self.body_l, "body_title"),
                       (self.weight_l, "weight_label"), (self.height_l, "height_label"),
                       (self.calc_btn, "calc_btn"), (self.body_hint, "body_hint"), (self.al_l, "alerts_title"),
                       (self.al_sw, "opt_alerts"), (self.als_sw, "opt_alert_sound"), (self.al_hint, "alerts_hint"), (self.from_l, "from_label"),
                       (self.to_l, "to_label"), (self.ws_caps[0], "avg_day"), (self.ws_caps[1], "missed7"),
                       (self.ws_caps[2], "missed30")):
            w.configure(text=l[key])
        self._show_water_cfg()
        self._show_body_info()
        self.wt_n.configure(text=l["rem_water"])
        self.st_n.configure(text=l["rem_stretch"])
        for lbl in self.every_ls:
            lbl.configure(text=l["every"])
        self.d_l.configure(text=l["repeat_label"])
        self.ln_b.configure(text=l["launch_btn"])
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
        self.update_water()

    def pick_color(self):
        c = colorchooser.askcolor(color=self.selected_color)[1]
        if c:
            self._set_color(c)

    def _build_tooltips(self):
        # Dica em cada controle, sempre no idioma atual
        L = lambda k: (lambda: LANGUAGES[self.lang_var.get()][k])
        for widget, key in ((self.tut_btn, "tip_tutorial"), (self.c_btn, "tip_color"),
                            (self.size_seg, "tip_size"), (self.d_e, "tip_dur"),
                            (self.rec_menu, "tip_rec"), (self.rec_e, "tip_rec_e"),
                            (self.cat_cb, "tip_cat"), (self.urgent_sw, "tip_urgent"),
                            (self.ln_b, "tip_launch"), (self.wt_b, "tip_water"),
                            (self.wt_e, "tip_interval_e"), (self.st_b, "tip_stretch"),
                            (self.st_e, "tip_interval_e"), (self.plus_btn, "tip_plus"),
                            (self.minus_btn, "tip_minus"), (self.pause_btn, "tip_pause"),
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

    def play_alert(self):
        try: winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception: pass

    def alert(self, text, sound=None):
        # Som + notificação nativa (via ícone da bandeja). Os avisos de atraso têm o próprio
        # botão de som, que vale mesmo com os sons gerais desligados.
        if self.sound_on if sound is None else sound:
            self.play_alert()
        if self.notif_on and getattr(self, 'tray', None):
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
        self.water_bar.apply_prefs()
        self.save_config()
        self._refresh_tray()

    def set_hide_in_capture(self, value):
        self.hide_in_capture = bool(value)
        for n in list(self.notes):
            n._apply_window_prefs()
        self.water_bar.apply_prefs()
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
        self.water_bar.sync_visibility()

    def _fullscreen_tick(self):
        try:
            if day_start() != self._water_day:       # virou o dia: a contagem recomeça
                self._water_day = day_start()
                self.update_water()
            self._water_tick()
            self.water_bar.keep_on_top()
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
        dlg.geometry("430x680")
        dlg.minsize(400, 460)
        dlg.configure(fg_color=BG)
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
            box = ctk.CTkFrame(body, corner_radius=14, fg_color=CARD, border_width=1, border_color=LINE)
            box.pack(fill="x", padx=4, pady=(0, 10))
            return box

        def option(box, text, hint, value, command):
            sw = ctk.CTkSwitch(box, text=text, font=ctk.CTkFont(size=13))
            sw.configure(command=lambda: command(sw.get() == 1))
            if value: sw.select()
            sw.pack(anchor="w", padx=14, pady=(12, 0))
            if not hint:
                return
            # a dica fica recuada sob o texto do switch, então quebra mais cedo
            ctk.CTkLabel(box, text=hint, justify="left", anchor="w", wraplength=wrap - 45,
                         text_color="gray", font=ctk.CTkFont(size=11)).pack(fill="x", padx=(60, 14),
                                                                            pady=(0, 2))

        gen = section(l["sec_general"])
        lang_row = ctk.CTkFrame(gen, fg_color="transparent")
        lang_row.pack(fill="x", padx=14, pady=(12, 0))
        ctk.CTkLabel(lang_row, text=l["lang_label"], font=ctk.CTkFont(size=13)).pack(side="left")
        ctk.CTkOptionMenu(lang_row, values=list(LANGUAGES.keys()), width=110, variable=self.lang_var,
                          fg_color=FIELD, button_color=FIELD, button_hover_color=SOFT_HOVER,
                          text_color=TEXT, command=self._on_lang).pack(side="left", padx=10)
        option(gen, l["opt_sound"], "", self.sound_on, self._set_sound)
        option(gen, l["opt_notif"], "", self.notif_on, self._set_notif)
        ctk.CTkFrame(gen, height=12, fg_color="transparent").pack()

        disp = section(l["sec_display"])
        option(disp, l["opt_topmost"], l["opt_topmost_hint"], self.topmost, self.set_topmost)
        option(disp, l["opt_capture"], l["opt_capture_hint"], self.hide_in_capture, self.set_hide_in_capture)
        option(disp, l["opt_fullscreen"], l["opt_fullscreen_hint"], self.hide_fullscreen,
               self.set_hide_fullscreen)
        theme_row = ctk.CTkFrame(disp, fg_color="transparent")
        theme_row.pack(fill="x", padx=14, pady=(10, 14))
        ctk.CTkLabel(theme_row, text=l["appearance_label"], font=ctk.CTkFont(size=13)).pack(side="left")
        theme = ctk.CTkOptionMenu(theme_row, values=["Dark", "Light", "System"], width=110,
                                  fg_color=FIELD, button_color=FIELD,
                                  button_hover_color=SOFT_HOVER, text_color=TEXT,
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

        upd = section(l["sec_update"])
        option(upd, l["opt_update"], l["opt_update_hint"], self.cfg["auto_update"], self._set_auto_update)
        upd_status = ctk.CTkLabel(upd, text="", justify="left", anchor="w", wraplength=wrap,
                                  font=ctk.CTkFont(size=12))
        upd_status.pack(fill="x", padx=14, pady=(8, 8))
        upd_btn = ctk.CTkButton(upd, text=l["upd_check"], fg_color="transparent", border_width=1,
                                text_color=("gray10", "gray90"), command=self.check_update, **btn)
        upd_btn.pack(fill="x", padx=14, pady=(0, 14))

        def refresh():
            if not dlg.winfo_exists():
                return
            l2 = LANGUAGES[self.lang_var.get()]
            state, version = self._upd
            if state == "idle":
                state, version = "upd_idle", APP_VERSION
            upd_status.configure(text=f"{l2[state]} {version}".strip())
            upd_btn.configure(state="disabled" if self._upd_busy else "normal")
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
                self.water, self.water_cfg_at = [], 0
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
        if self.sound_on:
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
            row = ctk.CTkFrame(self.hist_frame, corner_radius=12, fg_color=CARD, border_width=1, border_color=LINE)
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
        if n.is_water:
            row.pack_forget()          # a cor é o que identifica os lembretes de água e alongar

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
               "topmost": True, "hide_capture": False, "hide_fullscreen": True, "sync_dir": None,
               "show_bar": True, "auto_update": True, "water_alerts": True, "alert_sound": True}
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
                         "sound": self.sound_on, "notif": self.notif_on,
                         "topmost": self.topmost, "hide_capture": self.hide_in_capture,
                         "hide_fullscreen": self.hide_fullscreen})
        try:
            write_text_atomic(CONFIG_FILE, json.dumps(self.cfg, ensure_ascii=False, indent=1))
        except Exception:
            pass

    def _serialize(self):
        return {"version": 2, "notes": [n.to_dict() for n in self.notes],
                "deleted": self.deleted, "history": self.history, "hist_cleared": self.hist_cleared,
                "water": self.water, "water_cfg": {"cup": self.water_cup, "goal": self.water_goal,
                                                   "at": self.water_cfg_at, "auto": self.goal_auto,
                                                   "weight": self.body_weight, "height": self.body_height,
                                                   "start": self.pace_start, "end": self.pace_end}}

    @staticmethod
    def _signature(data):
        # O que define se duas cópias divergem: quais notas (e em que versão), o que foi
        # apagado e o histórico. Posição e ciclos automáticos não contam — senão os
        # computadores ficariam regravando o arquivo um do outro sem parar.
        # Água com mais de 7 dias também não: a 5.3 descarta e a 5.4 devolveria, sem fim.
        since = day_start() - WATER_SYNC_DAYS * 86400
        return (tuple(sorted((d.get("id"), d.get("updated", 0)) for d in data.get("notes", []))),
                tuple(sorted((data.get("deleted") or {}).items())),
                tuple(sorted((h.get("done", 0), h.get("text", "")) for h in data.get("history", []))),
                data.get("hist_cleared", 0),
                tuple(sorted(str(w.get("id")) for w in data.get("water") or []
                             if isinstance(w, dict) and isinstance(w.get("t"), (int, float))
                             and w["t"] >= since)),
                (data.get("water_cfg") or {}).get("at", 0))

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
        self.water = self._clean_water(data.get("water"))
        self._prune_water()
        self._apply_water_cfg(data.get("water_cfg"))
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

        seen = {w["id"] for w in self.water}                 # 5) água: união dos registros
        self.water += [w for w in self._clean_water(remote.get("water")) if w["id"] not in seen]
        self._prune_water()
        self._apply_water_cfg(remote.get("water_cfg"))
        self.update_water()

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

        # o botão do lembrete mostra se ele já está ativo
        for btn, color in ((self.wt_b, WATER_COLOR), (self.st_b, STRETCH_COLOR)):
            on = any(n.is_water and n.color.lower() == color for n in self.notes)
            btn.configure(text=l["rem_restart" if on else "rem_start"])

        for w in self.list_frame.winfo_children(): w.destroy()

        if not self.notes:
            ctk.CTkLabel(self.list_frame, text=l["empty_list"], text_color="gray",
                         font=ctk.CTkFont(size=12)).pack(pady=20)
            return

        for n in self.notes:
            if sel != l["filter_all"] and n.category != sel:
                continue
            row = ctk.CTkFrame(self.list_frame, corner_radius=12, fg_color=CARD, border_width=1, border_color=LINE)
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
                                  fg_color="transparent", hover_color=("#fecaca", "#7f1d1d"), text_color=TEXT,
                                  command=lambda x=n: x.destroy_and_remove())
            b_del.pack(side="right", padx=(0, 8))
            b_edit = ctk.CTkButton(row, text="✏", width=32, height=30, corner_radius=8,
                                   fg_color="transparent", hover_color=("#bfdbfe", "#1e3a8a"), text_color=TEXT,
                                   command=lambda x=n: self.edit_note(x))
            b_edit.pack(side="right")
            b_zzz = ctk.CTkButton(row, text="💤", width=32, height=30, corner_radius=8,
                                  fg_color="transparent", hover_color=("#e4e4e7", "#3f3f46"), text_color=TEXT,
                                  command=lambda x=n: x.snooze(5))
            b_zzz.pack(side="right")
            b_ok = ctk.CTkButton(row, text="✓", width=32, height=30, corner_radius=8,
                                 fg_color="transparent", hover_color=("#bbf7d0", "#14532d"), text_color=TEXT,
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
        self.root.after(0, self.open_panel)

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
