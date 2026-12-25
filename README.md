# 🟡 Dodoit - The "Stop Forgetting Stuff" Circles

**Dodoit** is a floating note manager for Windows designed specifically for people with the attention span of a goldfish. Inspired by the classic DVD bouncing logo, this app ensures your tasks are never forgotten—mostly because they won't stop hitting the corners of your monitor.

## 🌵 New in 5.4: Meet Spike

Spike is a cactus. He lives on your desktop and only drinks when you do. How hard can it be to keep him alive?

[![Spike the cactus withers, dies and comes back to life as you drink water](assets/spike.gif)](https://github.com/Vanderjohnny/dodoit/releases/download/v5.4/dodoit-5.4-en.mp4)

🔊 **Watch it with sound:** [English](https://github.com/Vanderjohnny/dodoit/releases/download/v5.4/dodoit-5.4-en.mp4) · [Português](https://github.com/Vanderjohnny/dodoit/releases/download/v5.4/dodoit-5.4-pt.mp4)

![Cactus states, from dead to strong](assets/cactus-states.png)

*From left to right: "I had coffee", "in a minute", "okay, okay", "functional adult", "Spike now lifts".*

**[⬇ Download the latest version](https://github.com/Vanderjohnny/dodoit/releases/latest)** · Already on 5.3? Just open the app, it updates itself.

## 🚀 Why do you need this? (Be honest)

Let's face it: traditional sticky notes are where productivity goes to die. You write "Pay Rent" on a yellow square, stick it to your desktop, and your brain immediately treats it as wallpaper. Two weeks later, you're homeless, but hey—the wallpaper looked nice.

**Dodoit** solves this by weaponizing your own eyes against you. If a task is moving, you can't ignore it. It's annoying. It's relentless. It's the only way you'll actually do it.

## 🛠️ Features for the Dysfunctional

- **Aggressive Movement:** Notes bounce around your screen like a toddler on espresso. If you don't do the task, at least you can play the "will it hit the corner perfectly?" game.
- **The Rage System:** Ignore the 💧 Water or 🧘 Stretch reminder and it gets **faster**. Up to 4× speed. It's not a bug—it's your hydration screaming at you. Both intervals are configurable, in case you're not *that* thirsty.
- **Spike, the Floating Cactus (New!):** A draggable cactus that drinks only when you do. Hit ✓ on the water ball (or **+** on the cactus) to log a cup; ✕ dismisses it without the lie. Keep drinking and he grows green and strong. Don't, and he turns gray, withers and **dies**. One cup starts the resurrection.
- **Water Tab (New!):** Enter your weight and height to get your BMI and a daily goal (35 ml per kilo, a general estimate, not medical advice). See the last 7 days, your daily average and exactly how many liters you *didn't* drink in 7 and 30 days.
- **Behind-Pace Alerts (New!):** Within the hours you choose, Dodoit tells you when you're late on water, at most every 2 hours, and once a day if your 7-day average is low.
- **Self-Updating (New!):** On launch, Dodoit checks GitHub Releases, verifies the installer's SHA-256, installs it silently and reopens itself. You can turn it off in Settings, but then the forgetting is on you.
- **‼ Urgent Mode:** Flip one switch and the ball pulses with a red ring like it's about to detonate. Because some deadlines *are* bombs.
- **Particle Explosions:** Finish (✓) or dismiss (✕) a note and it bursts into a satisfying shower of tiny balls. Procrastination has never felt this rewarding.
- **Snooze Button (💤):** The ball vanishes for 5 minutes and comes back. Just like your motivation.
- **Categories & Filters:** Tag your failures—"work", "home", "client that never pays"—and filter the list to feel organized while doing nothing.
- **Recurring Reminders:** Set any note to come back **every X minutes**, daily, or weekly. Some guilt deserves to be rescheduled automatically. Forever.
- **Tooltips Everywhere:** Hover any button and it explains itself. No manual required (there's a tutorial anyway).
- **Tray Quick-Pause:** Right-click the tray icon to freeze every ball without even opening the panel.
- **Sync Across Computers (New!):** Point Dodoit at a Google Drive, OneDrive or Dropbox folder and your guilt follows you from the office PC to the home PC. No login, no API keys—just a file the cloud already knows how to move. Deletions sync too, so finishing a task at home actually counts.
- **Stealth Mode (New!):** Turn on "hide when sharing the screen" and the balls vanish from Meet, Zoom, Teams, Discord and OBS—while *you* still see them. Your boss never needs to know about "PAY RENT".
- **Gamer Mode (New!):** Balls hide automatically during fullscreen games and videos, and come back the moment you alt-tab to reality. You can also switch off "always on top" entirely if you prefer your reminders polite.
- **✅ Stats & History:** Today / 7 days / total counters of completed tasks. Finally, a graph of you being functional.
- **Native Notifications & Sounds:** Windows toasts signed **DODOIT** (not "python launcher", we have standards) + a gentle *ding* when you complete something.
- **Hover to Pause:** Because we aren't monsters. If you actually decide to work, just hover your mouse over the ball and it will stop moving—much like your career progress.
- **⏸ Pause All:** Freeze every ball at once. For meetings, screen-sharing, or pretending your desktop is normal.
- **Auto-Persistence:** Even if you restart your PC to "update Windows" (we know you just wanted to close your 50 Chrome tabs), your tasks will be right there waiting for you. There is no escape. It even **starts with Windows** now.
- **Speaks Your Language:** Auto-detects your Windows locale—Português or English. The guilt is bilingual.
- **❓ Built-in Tutorial:** For when the circles are bouncing and you have questions.

## 📸 Sightings of Productivity

![Dodoit Demo](assets/dodoit.gif)

The Water tab, a.k.a. the receipts:

<img src="assets/water-tab.png" alt="Water tab with today's total, last 7 days, average and missed liters" width="360">

## 📦 Installation (For the Tech-Challenged)

1. Download **`DODOIT-Setup.exe`** from the [Releases](https://github.com/Vanderjohnny/dodoit/releases) tab.
2. Run it. No admin rights needed, no drama. You get a Start Menu shortcut, auto-start with Windows, and a proper uninstaller (that you will never use, because you'll love it).
3. If Windows screams about a "Virus" or "Unknown Publisher," just click **"More info"** and **"Run anyway"**. It's not a virus; it's just Windows SmartScreen being a helicopter parent.

## 🧪 Run from Source (For the Tech-Blessed)

```bash
pip install -r requirements.txt
pythonw dodoit.py
```

Python 3.10+ · `customtkinter` · `pystray` · `Pillow`. Use `pythonw` unless you enjoy a console window judging you.

### Build it yourself

```bash
# Executable (PyInstaller)
python -m PyInstaller --noconfirm --onefile --windowed --name DODOIT --icon icone.ico --add-data "icone.ico;." --collect-all customtkinter dodoit.py

# Installer (Inno Setup 6)
ISCC.exe instalador.iss
```

### Publishing an update

The auto-updater reads the **latest** GitHub Release. For installed copies to pick it up:

1. Bump the version in both `APP_VERSION` (`dodoit.py`) and `MyAppVersion` (`instalador.iss`).
2. Tag the release `vX.Y` (e.g. `v5.4`), not as a draft or pre-release.
3. Attach the installer named exactly `DODOIT-Setup.exe`.

Versions before 5.3 have no updater, so they need one last manual install.

## 👤 The Mastermind

Created by **Ale Guerra** of [Studio Guerra](https://guerra3d.com), a man who realized that if his tasks didn't move, he wouldn't either.
Witness more questionable life choices on Instagram:
[![Instagram](https://img.shields.io/badge/Instagram-%23E4405F.svg?style=for-the-badge&logo=Instagram&logoColor=white)](https://www.instagram.com/alexandreguerrra)

---
*Dodoit is open-source. Clone it, tweak it, or just stare at the circles until you feel productive. Don't forget to leave a ⭐ if this app actually made you pay your bills on time.*
