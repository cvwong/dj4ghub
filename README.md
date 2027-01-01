# dj4ghub

A lightweight toolkit for managing the **DJI 4G Dongle (1st generation)** on Linux — designed for small single-board computers like the **Cardputer Zero**, **uConsole**, and **Raspberry Pi**.

One Python file, two front-ends, one backend. Everything wraps the powerful [`dji4g`](https://github.com/flxxyz/dji-4g-modem) toolbox:

- 📟 **Text-based CLI menu** — runs in any terminal, no GUI or desktop environment required (Cardputer Zero and other headless devices).
- 🖼️ **Tkinter GUI hub** — with a desktop icon and pre-configured `sudo` permissions (Raspberry Pi / uConsole).

```
dji4ghub.py
├── install   deploy the hub (/opt/dji4g-hub): dependencies, dji4g, icon, desktop entry, sudo rule
├── gui       run the graphical hub
├── menu      run the text menu
├── compact   single-key menu for the Cardputer Zero launcher (53x14 console)
├── apn       show / set / detect the APN
├── hotspot   share the 4G connection over Wi-Fi (NetworkManager shared mode)
├── sms       list / read / delete received SMS
└── ecm       switch the dongle into ECM mode (first-time setup)
```

**Standard library only** — no `pip install`, no virtualenv on the device. `python3` is the sole runtime dependency (plus `python3-tk` for the GUI, which the installer adds).

---

## ✨ Features

- 📶 **Connect / Disconnect** the 4G connection (with optional default-route setup) *(CLI & GUI)*
- 📊 **System menu** — Check Status, Device Info, Signal Strength and First-Time Setup grouped together *(CLI, compact & GUI)*
- ✉️ **SMS menu** — **SMS Inbox** (read/list/delete received messages; 8-per-page pager in the menus, scrollable list/body and Delete in the GUI) and **Send SMS**; the CLI also has `dji4ghub sms list` / `sms read` / `sms delete`
- 🧪 **Built-in connectivity diagnostic** *(CLI only)*
- ⚙️ **First-time ECM setup** — switches the dongle out of DJI's private USB mode into standard ECM mode so Linux can use it as a network adapter *(CLI & GUI)*
- 🇲🇾 **CelcomDigi APN** — defaults to Malaysian CelcomDigi Gadget SIMs (`diginet`), overridable *(CLI & GUI)*
- 📡 **SIM auto-detect** — reads the SIM's IMSI and pre-selects the matching APN for major Malaysian carriers, still overridable *(CLI & GUI)*
- 🔧 **Editable APN** — the GUI has an APN box; the CLI menu asks on first run. Both read and write the same saved value
- 🔁 **One-time mode check** — hints when the dongle may not be in ECM mode yet *(CLI only)*
- 🟢 **Connection indicator** — the GUI and menu show whether the dongle is detected and whether its `usb0` interface has an IP; the GUI logs state changes
- 📶 **Hotspot menu** — share the 4G connection over Wi-Fi (WPA2), with **Hotspot (start/stop)** and **Hotspot (SSID/password)** in the GUI, text and compact menus; the CLI also has `dji4ghub hotspot ...`

---

## 🧩 Repository Layout

```
dj4ghub/
├── dji4ghub.py              # the whole toolkit: installer, GUI, CLI menu
├── tests/
│   └── test_dji4ghub.py     # unit tests for the pure logic (dev only)
└── README.md
```

Front-ends are selected by subcommand or by target, not by separate copies of the script:

| Command | Target Device | Description |
| :--- | :--- | :--- |
| `install` | Raspberry Pi / uConsole | GUI hub + desktop icon + APN (`diginet`) |
| `install --target cardputer-zero` | Cardputer Zero | Text CLI menu only |
| `install --no-gui` | Any headless Linux | CLI menu only, no desktop integration |
| `gui` / `menu` | — | Run a front-end directly |

---

## 🔧 Requirements

- **OS:** Raspberry Pi OS / Debian 12 (Bookworm) or 13 (Trixie), or a compatible Linux distro on ARM64 / ARMHF
- **Runtime:** `python3` (3.8+; the distro package is fine)
- **Hardware:**
  - DJI 4G Dongle (1st generation) — internally a **Quectel EG25-G** module
  - A working **USB host port** (on the Cardputer Zero, use the **USB-A** port with the Host/Slave switch set to **Host**)
  - A **physical nano-SIM card** (eSIM is *not* supported on the 1st-gen dongle)
- **Networking:** NetworkManager (the installer adds it); for the hotspot, an AP-capable Wi-Fi adapter plus `dnsmasq-base` and `nftables` (also added by the installer)
- **Backend tool:** [`dji4g`](https://github.com/flxxyz/dji-4g-modem) — the installer adds it, or install it yourself:

```bash
curl -fsSL https://dji-4g-modem.sao.sh/install.sh | sh
```

---

## 🚀 Quick Start

```bash
# 1. Download the toolkit
curl -fsSL https://raw.githubusercontent.com/cvwong/dj4ghub/main/dji4ghub.py -o install.py

# 2. Run the installer (it will ask for your APN)
sudo python3 install.py install
```

> **Why download first?** `curl … | python3 -` feeds the script through stdin, and the installer needs stdin for the APN prompt. Downloading first keeps the interactive setup working. Use `--apn diginet --yes` to run fully unattended.

For the Cardputer Zero (no desktop), install the text menu instead:

```bash
sudo python3 install.py install --target cardputer-zero
```

> **APN:** the installer asks for it — press **Enter** to keep `diginet` (CelcomDigi), or type another value from the table below. If the dongle is plugged in, the SIM is read after dji4g and its AT ports are installed, and the matching APN is suggested. An APN you saved earlier is reused; `--apn` overrides both.

> **Commands:** the installer puts `dji4ghub`, `dji4g-gui` and `dji4g-menu` in `/usr/local/bin`, so the commands in this README work from any directory.

> **First time (ECM mode)?** Run `sudo dji4ghub ecm` (or **System → First-Time Setup (ECM)** in the text/compact menus or the GUI). When prompted, **physically unplug and replug** the dongle so the system re-detects it.

---

## 🖥️ CLI Menu Overview

Shown by `dji4ghub menu`. The GUI hub has **Connect**, **Disconnect**, **Clear Log**, an editable **APN** field, and grouped **SMS**, **Hotspot** and **System** menus (each opens a small dialog), alongside a live log pane.

**Cardputer Zero launcher:** with `--target cardputer-zero` the installer adds a **`d` key** to the Cardputer's main launcher (`cz-menu-theme`) that opens `dji4ghub compact` — a 53×14, single-key menu with grouped submenus. Main keys, column-major: 1 Connect / 5 System, 2 Disconnect / 6 Diagnostic, 3 SMS / 7 Set APN, 4 Hotspot / 0 Back. Back is 0 everywhere in the toolkit; 8 and 9 still leave as aliases. Inside SMS: 1 SMS Inbox, 2 Send SMS; inside Hotspot: 1 Hotspot (start/stop), 2 Hotspot (SSID/password); inside System: 1 Check Status, 2 Device Info, 3 Signal Strength, 4 First-Time Setup (ECM). If the launcher was already running during install, log out and back in (press `0` in the launcher) to reload it.

Option 1 (and the GUI's Connect) runs `dji4g connect --route --no-reconnect`, because `dji4g` v2 blocks on a foreground reconnect watchdog by default. For a persistent watchdog, run `sudo dji4g connect --route` in its own terminal.

```
=========================================
      DJI 4G DONGLE CONTROL PANEL
=========================================
 1) Connect (Set as Default Route)
 2) Disconnect
 3) SMS
 4) Hotspot
 5) System
 6) Run Diagnostic Test
 7) Set APN (diginet) & Reboot Module
 0) Back / Exit
=========================================
```

Submenus:

```
 SMS      1) SMS Inbox          2) Send SMS           0) Back

**SMS composer:** both the number and the message are edited as redrawing fields
that echo every key and show their own key line. Number: **ENTER** advances,
Esc cancels. Message: **ENTER** sends, **F2** starts a new line, Esc cancels. F2 is
recognised as ESC [ [ B (Linux console), ESC O Q (xterm) and ESC [ 1 2 ~
(rxvt), so Fn+2 works on the panel rather than cancelling.
ENTER is accepted as either CR or LF, because the panel driver, an SSH pty and a
raw-mode console do not agree on which byte Enter is.
The body is edited as a wrapped field that redraws on every key, so Backspace
visibly climbs back through the lines. Ctrl+Enter cannot be used for send because
a console delivers it as a plain ENTER.
 Hotspot  1) Hotspot (start/stop)   2) Hotspot (SSID/password)   0) Back
 System   1) Check Status       2) Device Info        3) Signal Strength
          4) First-Time Setup (ECM)   0) Back
```

---

## ⚙️ First-Time Setup (ECM Mode)

The DJI 4G Dongle ships locked in a **DJI private USB mode** (`usbnet=0`). In this mode, Linux cannot see it as a network device. The first-time setup (**`dji4ghub ecm`**, **System → First-Time Setup (ECM)** in the text/compact menus or the GUI) performs two AT commands:

| Step | AT Command | Purpose |
| :--- | :--- | :--- |
| 1 | `AT+QCFG="usbnet",1` | Switch to **ECM mode** (best support on Linux) |
| 2 | `AT+CFUN=1,1` | Reboot the module to apply changes |

These settings are **saved to the module's NVRAM** — you only need to do this once. The module normally re-enumerates on its own; if `usb0` does not appear, unplug and replug the dongle.

The installer also adds `/etc/udev/rules.d/99-dji4g-hub.rules`, which loads the `option` driver and registers `2ca3:4006` at plug/boot. Without it, dji4g only registers the ID the first time `dji4g connect` runs, so the AT ports do not exist on a fresh boot and APN detection, status and ECM setup have nothing to talk to.

> ℹ️ **The USB ID is left at `2ca3:4006`.** `dji4g` v2 only recognises that ID, so rewriting it to the Quectel EC25 ID (`2C7C:0125`) would make `dji4g` stop finding the dongle. If you are not on `dji4g` v2 and need the old community setup, pass `--usbid` (`sudo dji4ghub ecm --usbid`, or `AT+QCFG="usbid",11388,293`).

> ⚠️ **Do not use RNDIS mode** (RNDIS is poorly supported on Linux). `usbnet=1` (ECM) is the working mode.

---

### APN Settings

The installer asks for the APN during setup — press **Enter** to keep `diginet`, or type your carrier's value. With the dongle connected it first reads the IMSI and proposes the matching APN for Malaysian carriers — Digi `diginet`, Celcom `celcom3g`, Maxis `internet`, U Mobile `my3g`, Yes `yesnet`, unifi `Unifi`, Tune Talk `tunetalk`. Detection is best-effort: it needs the dongle present, and MVNOs that share a host network's MNC are detected as the host (e.g. an XOX SIM on Celcom suggests `celcom3g`), so override manually if needed.

The choice is saved once, to `~/.config/dji4g-hub/apn` (`$XDG_CONFIG_HOME` honoured), and **both front-ends read that same file**. It is applied to the module with `AT+QICSGP` (menu Option 8 or `dji4ghub apn --apply`); note that `dji4g connect --apn` is ignored by `dji4g` v2, so use the AT path. Change it at any time:

```bash
dji4ghub apn --show                 # current value
dji4ghub apn --detect               # what the SIM suggests
dji4ghub apn --set celcom3g         # save a new one
sudo dji4ghub apn --set celcom3g --apply   # save, push to modem, reboot it
```

In the GUI, edit the **APN** field and click **Set APN**. In the menu, use **Option 7**, which re-checks the SIM, applies the new APN and reboots the module.

The correct APN depends on your carrier and plan:

| Telco | APN |
| :--- | :--- |
| **CelcomDigi** (Digi data SIMs) | `diginet` ← **default** |
| **Celcom** (legacy subscribers) | `celcom3g` |
| **Maxis** | `internet` (some plans: `unet`) |
| **U Mobile** | `my3g` (older plans: `3gnet`) |
| **Yes** | `yesnet` |
| **Unifi Mobile** | `Unifi` |
| **Tune Talk** | `tunetalk` |

> ⚠️ APNs vary by plan and carriers change them — if a value above doesn't connect, check your carrier's current settings. This project targets CelcomDigi first; the other rows are convenience examples.

### Wi-Fi Hotspot

dj4ghub can share the 4G connection over Wi-Fi using NetworkManager's **shared mode** (DHCP + NAT). It picks a free, AP-capable Wi-Fi interface so it does not take down the link you are managing the device over; if every AP-capable interface is busy it refuses to switch unless you pass `--force`.

```bash
dji4ghub hotspot set --ssid DJI4G --password 'secret123'   # save settings without starting
dji4ghub hotspot set                                       # prompt for SSID/password
sudo dji4ghub hotspot start                # auto-pick a free AP-capable Wi-Fi interface
sudo dji4ghub hotspot start --iface wlan0 --ssid DJI4G --password 'secret123'
dji4ghub hotspot status
sudo dji4ghub hotspot stop
```

- The SSID defaults to `DJI4G-<hostname>`; the WPA2 password is generated and saved to `~/.config/dji4g-hub/hotspot.json` (shown by `hotspot start`/`hotspot status`), and reused on the next start. Set your own with `dji4ghub hotspot set --ssid ... --password ...`, the interactive `dji4ghub hotspot set`, or **Hotspot → Hotspot (SSID/password)** in the text, compact and GUI menus.
- Clients get addresses from `10.42.0.0/24` (gateway `10.42.0.1`) and are NATed out through the current default route — normally `usb0` (4G). The command warns if the default route is not the dongle.
- Also available from the grouped **Hotspot** menu (**4** in the text/compact menu, or the GUI **Hotspot** button), with separate **Hotspot (start/stop)** and **Hotspot (SSID/password)** actions.
- Requires NetworkManager with `dnsmasq-base` and `nftables` (the installer installs them) and an AP-capable Wi-Fi adapter; check with `nmcli -f WIFI-PROPERTIES.AP device show wlan0`.
- **Single Wi-Fi adapter:** if the only AP-capable interface is also your current network link, starting the hotspot switches it to AP mode and drops that connection. Use a second interface, manage over the hotspot itself, or pass `--iface <name> --force`. The GUI offers a confirmation dialog for taking over the busy interface; CLI and menus need `--force`.
- `wlan0` on the Cardputer Zero is 2.4 GHz only; 5 GHz needs the USB adapter (`wlan1`). Use `--band bg|a` and `--channel N` to force a band/channel.
- The GUI's **Hotspot (start/stop)** action runs the scoped sudo-allowed `dji4ghub hotspot start/stop` helper installed by the installer (the same sudoers file also allows `dji4g`). From a terminal over SSH, if NetworkManager refuses deactivation, run the command with `sudo`.

### SMS

Sending uses **SMS → Send SMS** in the text, compact and GUI menus, which calls `dji4g sms send`. Reading received messages uses the dongle's AT port directly in text mode (`AT+CMGL` / `AT+CMGR`); no root is needed if your user is in the `dialout` group:

```bash
dji4ghub sms list             # list all stored messages
dji4ghub sms list --unread    # only unread ones
dji4ghub sms read 1           # read message at index 1
dji4ghub sms delete 1         # delete message at index 1 (asks for confirmation)
dji4ghub sms delete 1 --yes   # scripted delete without a prompt
```

- Text menu: **3) SMS → 1) SMS Inbox**; compact menu: **3 → 1**; GUI: **SMS → SMS Inbox** (message list, body view, Refresh, Delete). **Send SMS** is the second action in the same menu.
- The text/compact inbox pages 8 messages at a time: `n` next page, `p` previous page, a message number to read it, `d` to delete one (with confirmation), and Enter to go back. The GUI's message list and body both have scrollbars, and the inbox has a Delete button for the selected message.
- The CLI/menu `sms read INDEX` loads a message with `AT+CMGR` (which marks it read). Delete old messages with `dji4ghub sms delete INDEX` or the inbox's delete action; this frees SMS storage.
- The reader uses the module's receive storage (the third `AT+CPMS` memory, typically `ME`) and restores the previous selection afterwards. This matters when the default read store (e.g. the SIM `SR` store) is full or unreadable and returns `+CMS ERROR: 350`: messages in `ME` can still be listed and read.
- Bodies returned as UCS-2 hex (common for Chinese carrier messages) are decoded automatically into text.
- The reader collects the response until the line goes quiet instead of stopping at the first `OK`, so message bodies containing `OK` or `ERROR` don't truncate the output.
- If SMS storage is full, new incoming messages may be rejected until old messages are deleted. On the test dongle both the SIM store (20/20) and `ME` (23/23) were full; the existing messages were readable but there was no free slot for a new one.
- If it reports it can't open the AT port, add your user to `dialout` (and log in again).

### Supported LTE Bands

The Quectel EG25-G supports all bands used by CelcomDigi, Maxis, and U Mobile in Malaysia, including **B1, B3, B7, B8, B28**. The hardware is fully compatible — only the APN needs to be set.

---

## 🖲️ Hardware Notes for Cardputer Zero

- Use the **USB-A (Host) port** — the USB-C port is not guaranteed to be a host.
- Set the physical **Host/Slave switch** to **Host**.
- If your dongle is USB-C, use a **USB-C → USB-A adapter**.
- Ensure your Cardputer Zero is running a Raspberry Pi OS image that supports USB host mode for the dongle's USB ID.
- Install with `--target cardputer-zero` (or `--no-gui`) — the GUI needs a desktop session the Cardputer doesn't have.
- The Cardputer boots into its own console launcher. After installing, press **`d`** on the main screen to open the DJI 4G menu directly; `9` returns to the launcher.

---

## 🐛 Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `dji4g: command not found` | Backend not installed | `curl -fsSL https://dji-4g-modem.sao.sh/install.sh \| sh` |
| `AT commands return nothing` | ModemManager is holding the AT port | The installer stops and disables ModemManager; re-run it or `sudo systemctl disable --now ModemManager` |
| `dji4g status` shows "not found" | Dongle not in ECM mode | Run `sudo dji4ghub ecm`, then unplug/replug |
| `usb0` never appears | Wrong USB mode | Confirm with `sudo dji4ghub apn --show` / `sudo dji4g at --port /dev/ttyUSB2 'AT+QCFG="usbnet"'` — should return `usbnet=1` |
| Connects but no internet | Wrong APN | `dji4ghub apn --set <apn> --apply` (also try `dji4ghub apn --detect`) |
| Menu "Connect" hangs or times out | `dji4g connect` runs a foreground reconnect watchdog | The UI uses `--no-reconnect`; for a persistent watchdog run `sudo dji4g connect --route` in its own terminal |
| `dji4g at`/`status` hangs intermittently | dji4g v2 auto AT-port discovery bug with several ttyUSB nodes | `dji4ghub` passes `--port` explicitly; for manual use: `sudo dji4g at --port /dev/ttyUSB2 'ATI'` |
| Status/Info/Signal slow or inconsistent in the GUI | dji4g's AT helper loses responses / scans slow ports first | Re-run the installer; it patches dji4g (`find_at_port` order + single-fd helper). Check with `grep DJI4GHUB_AT /usr/local/bin/dji4g` |
| SMS says "failed" but the message does arrive | dji4g opened/closed the port around `AT+CMGS`, losing the reply | Re-run the installer to apply the SMS helper patch; check `grep DJI4GHUB_SMS /usr/local/bin/dji4g` |
| No `/dev/ttyUSB*` after boot, so APN detection/ECM fail | dji4g only registers `2ca3:4006` with the option driver during `connect` | Re-run the installer (it installs the udev rule) or `sudo dji4g connect` once; the rule is `/etc/udev/rules.d/99-dji4g-hub.rules` |
| Hotspot: "No free Wi-Fi interface" | Every AP-capable Wi-Fi interface is connected | Pass `--iface <name> --force` (drops that connection) or free one; the installer's text menu/GUI use the auto choice |
| Hotspot: not authorised | NetworkManager needs privilege | Run the command with `sudo`, or use a local desktop session (the GUI uses polkit) |
| Hotspot has no internet | Default route is not the 4G dongle, or the dongle is offline | `dji4ghub hotspot status` shows the default route and dongle state; run `dji4ghub connect --route` |
| GUI: "Cannot open a display" | No graphical session | Use the text menu: `dji4ghub menu` |
| GUI buttons do nothing | No NOPASSWD rule, so `sudo -n` fails | Re-run `sudo dji4ghub install` (it installs the rule), or run the menu, which prompts for a password |
| `sudo` asks for a password each time | No NOPASSWD rule (the installer adds one for the GUI; the menu prompts) | Configure `sudoers` or run the menu with `sudo` once |
| `install` aborts on "permission denied" | Not run as root | `sudo dji4ghub install` |

---

## 🧪 Development

The pure logic — APN validation, IMSI parsing and carrier lookup, the generated sudoers/desktop/wrapper files — is covered by unit tests that need no dongle:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install pytest
python3 -m pytest tests/ -q
```

`pytest` is a development-only dependency; the shipped script imports nothing outside the standard library.

> **Timeouts:** `run_dji4g` uses a 20 s ceiling for quick commands (status/info/signal normally take 0.3–1.3 s). Connect and Diagnostic get 180 s and 240 s (`CONNECT_TIMEOUT` / `DIAGNOSTIC_TIMEOUT`), Disconnect 30 s, SMS send 60 s, and AT helpers 20 s (45 s for APN/reboot); the ceiling only matters if a command hangs. Connect and Diagnostic also print a one-line hint under the `--- Executing ---` banner, because neither menu can show progress while the child runs and a silent multi-minute wait reads as a freeze.

> **Known dji4g v2 quirks** the wrapper works around: `dji4g at` without `--port` can hang on multi-ttyUSB systems (we discover the AT port from the highest-numbered node down and pass `--port`); opening some non-AT ttyUSB nodes blocks for seconds; the AT ports are absent at boot until the option driver registers `2ca3:4006` (we ship a udev rule and load it in the installer); dji4g's internal AT helper opens/writes/closes/reopens the port, which loses the response on fast modems and can leak readers — we patch it to a single-fd helper that returns as soon as OK/ERROR arrives; the SMS path opened the port three times around `AT+CMGS`, losing the `+CMGS:/OK` reply (the message arrived but dji4g reported failure) — we patch that to a single-fd SMS helper too; `dji4g connect` blocks on a reconnect watchdog unless `--no-reconnect` is passed; `dji4g connect --apn` is ignored (APN is set with `AT+QICSGP`); and ModemManager must not hold the AT ports (the installer disables it).

To rehearse a deployment without touching the system:

```bash
python3 dji4ghub.py install --dry-run --apn diginet --yes
```

---

## 📚 Background & Credits

This project is a thin front-end around several fantastic community projects. None of the hard work is mine — I've simply stitched together a menu for small Linux devices:

- **[`flxxyz/dji-4g-modem`](https://github.com/flxxyz/dji-4g-modem)** — the `dji4g` toolbox that does the heavy lifting (connect, SMS, AT commands, diagnostics)
- **[`CdricZhang/dji-cellular-as-modem`](https://github.com/CdricZhang/dji-cellular-as-modem)** — reference Python scripts and udev rules for switching the dongle into modem mode
- **[`ppqing/dji-4g-notes`](https://github.com/ppqing/dji-4g-notes)** — the community-verified ECM + Quectel VID/PID combination used in this script
- **[`aresbit/dji-4g-skill`](https://github.com/aresbit/dji-4g-skill)** — notes on DTR/RTS handling and ModemManager conflicts

---

## ⚠️ Disclaimer

This project is **not affiliated with DJI**. Using the dongle outside DJI's ecosystem may violate DJI's terms of service. Proceed at your own risk. The authors are not responsible for any damage, data loss, or warranty issues.

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.
