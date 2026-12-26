# DroidDesk (MVP)

## Install on Linux
Get `git` first (Arch: `sudo pacman -S git`, Ubuntu/Debian/Mint: `sudo apt install git`,
Fedora: `sudo dnf install git`). Then:

    git clone https://github.com/nopsihub-rgb/Android-emulator-lunix.git
    cd Android-emulator-lunix
    bash install.sh

Open DroidDesk from the app menu.
To remove it: `bash install.sh uninstall`

On Ubuntu, Debian, Mint or Fedora the packaged `scrcpy` may be missing or older than 2.0.
If so, the installer stops; follow https://github.com/Genymobile/scrcpy and run it again.

## Set up the phone
1. Settings > About phone: tap "Build number" 7 times.
2. Developer options: turn on "USB debugging".
3. Plug in with a data cable and tap "Allow" on the phone.

## Wi-Fi (Android 11 or newer)
Put the phone and PC on the same Wi-Fi. On the phone, turn on Developer options > Wireless
debugging. In DroidDesk press Connect by Wi-Fi, pair once, enter the address, then press Connect.

## Use
Press Connect. The phone screen opens in its own window.
Left click taps, right click goes back, and typing goes to the phone.
Alt+F toggles fullscreen, Alt+R rotates, Alt+V pastes the PC clipboard.
Settings take effect the next time you connect.

Screenshots, recordings and the log are saved in `~/DroidDesk`.

Some phones (Xiaomi, for example) also need "USB debugging (Security settings)"
enabled before mouse and keyboard work.

## Gaming mode
Allow access to the keyboard and mouse once, then log out and in:

    sudo usermod -aG input $USER

This lets any program running as you read your keystrokes. Undo it with
`sudo gpasswd -d $USER input`.

1. Open the game, press Gaming mode, then New screenshot.
2. Place the WASD stick on the game's joystick, the aim area on empty space on the right,
   and buttons (click a spot, then press a key or mouse button). Up to 8 buttons.
3. Save, Start, Connect, then press F12. F12 again gives the PC its keyboard and mouse back.

Aiming needs a real mouse, not the touchpad. Profiles are JSON files in `~/DroidDesk/profiles`.

## Not built yet
An on-screen overlay over the live game,
an embedded preview, FPS monitoring, SQLite settings.
