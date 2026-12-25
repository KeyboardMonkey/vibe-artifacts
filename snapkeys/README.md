# SnapKeys: macOS screenshot keys for Windows

**Download:** [SnapKeys.exe](https://github.com/KeyboardMonkey/vibe-artifacts/raw/main/snapkeys/SnapKeys.exe) (22 KB, Windows 10 and 11, nothing else to install)

A small tray app with two global hotkeys. Every screenshot is saved straight to `Pictures\Screenshots`, named by date and time.

| Keys | Action |
| --- | --- |
| <kbd>Left Alt</kbd> + <kbd>Left Shift</kbd> + <kbd>3</kbd> | Capture the full screen |
| <kbd>Left Alt</kbd> + <kbd>Left Shift</kbd> + <kbd>4</kbd> | Drag to capture a selection |

While selecting, hold <kbd>Space</kbd> to move the selection. Press <kbd>Esc</kbd> or right-click to cancel.

Files are PNGs named like `2026-12-25 14-30-05.png`. Windows does not allow colons in filenames, so the time uses dashes.

## Install

1. Put `SnapKeys.exe` in a permanent folder and run it.
2. The app is not code-signed, so SmartScreen may warn you. Choose **More info**, then **Run anyway**, or [build it yourself](#build-it-yourself).
3. Right-click the camera icon in the system tray and tick **Start with Windows**.

## Options

Right-click the tray icon to change these:

- **Full screen with several monitors:** one file per monitor (default), all monitors in one image, or only the monitor with the pointer.
- **Also copy to clipboard:** off by default.
- **Start with Windows:** off by default.

## Good to know

- Left Alt + Left Shift is also a Windows shortcut for switching the input language. If your keyboard layout changes when you take a screenshot, set that shortcut to **Not Assigned** in Settings > Time & language > Typing > Advanced keyboard settings > Input language hot keys.
- Windows may block the hotkeys while an app running as administrator is in front. Running SnapKeys as administrator too is the usual fix.
- Monitors set to different scaling levels are supported in the code but have not been tested yet.
- SnapKeys makes no network connections. It writes only the screenshots, its settings and, if you turn it on, its startup entry.

## Build it yourself

Run `build.cmd`. It uses the C# compiler that ships with Windows, so no SDK is needed. The whole app is one file: [`src/SnapKeys.cs`](./src/SnapKeys.cs).

## Uninstall

Turn off **Start with Windows**, choose **Exit**, then remove the folder. Settings are stored in `HKEY_CURRENT_USER\Software\SnapKeys`.
