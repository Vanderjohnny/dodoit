# 🟡 Dodoit

**Floating reminders for people with the attention span of a goldfish.** Rent, meetings, calling your mom, stretching, drinking water: if you tend to forget it, Dodoit bounces it around your screen until you do it.

**[⬇ Download for Windows](https://github.com/Vanderjohnny/dodoit/releases/latest/download/DODOIT-Setup.exe)** · Free · Português and English · Updates itself

[![Colorful reminder balls bouncing around the desktop](assets/reminders.gif)](https://github.com/Vanderjohnny/dodoit/releases/download/v5.5/dodoit-en.mp4)

🔊 **Watch the full video with sound:** [English](https://github.com/Vanderjohnny/dodoit/releases/download/v5.5/dodoit-en.mp4) · [Português](https://github.com/Vanderjohnny/dodoit/releases/download/v5.5/dodoit-pt.mp4)

## Reminders you can't ignore

A sticky note becomes wallpaper in two days. A ball bouncing around your screen doesn't.

- **Any reminder:** type it, pick a color and size, launch it.
- **Recurring:** every X minutes, daily or weekly. Guilt, on a schedule.
- **Urgent mode:** the ball pulses with a red ring, because some deadlines *are* bombs.
- **✓ done, 💤 snooze for 5 minutes, ✕ dismiss**, with a satisfying explosion.
- **Categories and filters**, to feel organized while doing nothing.
- **Stretch and water reminders** that get faster the longer you ignore them.
- **Sync between computers** through a Google Drive, OneDrive or Dropbox folder. No account needed.
- **Hides itself** from screen sharing (optional) and during fullscreen games and videos.
- **History and stats**, so you can prove you did something today.

## And for water, meet Spike

[![Spike the cactus withers, dies and comes back to life as you drink water](assets/spike.gif)](https://github.com/Vanderjohnny/dodoit/releases/download/v5.5/dodoit-en.mp4)

Spike lives on your desktop and only drinks when you do. How hard can it be to keep him alive?

![Cactus states: dead, brown, sad, healthy and strong](assets/cactus-states.png)

| Spike is | Because you |
|---|---|
| 💪 **Green and strong** | reached your goal, like a functional adult |
| 🙂 **Green** | are on pace |
| 🙁 **Sad, red pot** | are more than one cup behind |
| 🟤 **Brown** | are behind and drank 30% of your goal or less |
| 💀 **Gray and dead** | are half a day's goal behind. He asked for one glass. |

Click **+** to log a cup. One cup starts the resurrection.

### The Water tab, a.k.a. the receipts

<img src="assets/water-tab.png" alt="Water tab with today's total, last 7 days, average and missed liters" width="360">

- **Your goal:** enter weight and height to get your BMI and a daily goal (35 ml per kilo; a general estimate, not medical advice), or pick your own.
- **Your shame:** last 7 days, daily average and every liter you *didn't* drink in 7 and 30 days.
- **Alerts with sound:** within the hours you choose, at most every 2 hours when you are behind, plus once a day if your 7-day average is low.

## Install

1. Download **[DODOIT-Setup.exe](https://github.com/Vanderjohnny/dodoit/releases/latest/download/DODOIT-Setup.exe)** and run it. No admin rights needed.
2. The installer isn't digitally signed, so Windows may show an "unknown publisher" warning.
3. That's it. It starts with Windows and updates itself when it opens (you can turn that off in Settings).

Requires Windows 10 (version 2004) or newer.

<details>
<summary><b>For developers</b></summary>

```bash
pip install -r requirements.txt
pythonw dodoit.py
```

Build (Python 3.10+, PyInstaller and Inno Setup 6):

```bash
python -m PyInstaller --noconfirm --onefile --windowed --name DODOIT --icon icone.ico --add-data "icone.ico;." --collect-all customtkinter dodoit.py
ISCC.exe instalador.iss
```

Publishing an update:

1. Bump the version in `APP_VERSION` (`dodoit.py`) and `MyAppVersion` (`instalador.iss`).
2. Create a release tagged `vX.Y`, marked as latest, not as a draft or pre-release.
3. Attach the installer named exactly `DODOIT-Setup.exe`.

Installed copies from 5.3 on pick it up the next time they open.

</details>

---

Created by **Ale Guerra**, [Studio Guerra](https://guerra3d.com) · [Instagram](https://www.instagram.com/alexandreguerrra)

*If Dodoit made you pay a bill on time, leave a ⭐. Spike would, but he has no hands.*
