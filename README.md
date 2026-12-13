# dj4ghub

A lightweight toolkit for managing the **DJI 4G Dongle (1st generation)** on Linux — designed for small single-board computers like the **Cardputer Zero**, **uConsole**, and **Raspberry Pi**.

Two front-ends, one backend — both wrap the powerful [`dji4g`](https://github.com/flxxyz/dji-4g-modem) toolbox:

- 📟 **Text-based CLI menu** — runs in any terminal, no GUI or desktop environment required (Cardputer Zero and other headless devices).
- 🖼️ **Tkinter GUI hub** — deployed by the one-click installer `install_dji4g_hub.sh`, with a desktop icon and pre-configured `sudo` permissions (Raspberry Pi / uConsole).

---

## ✨ Features

- 📶 **Connect / Disconnect** the 4G connection (with optional default-route setup) *(CLI & GUI)*
- 📊 **Status, Device Info & Signal Strength** in one place *(CLI & GUI)*
- ✉️ **Send SMS** directly from the dongle *(CLI only)*
- 🧪 **Built-in connectivity diagnostic** *(CLI only)*
- ⚙️ **First-time ECM setup** — switches the dongle out of DJI's private USB mode into standard ECM mode so Linux can use it as a network adapter *(CLI & GUI)*
- 🇲🇾 **CelcomDigi APN variant** — pre-configured for Malaysian CelcomDigi Gadget SIMs (`diginet`) *(CLI & GUI)*
- 📡 **SIM auto-detect** — reads the SIM's IMSI and pre-selects the matching APN for major Malaysian carriers, still overridable *(CLI & GUI)*
- 🔧 **Editable APN** — type or pick your carrier's APN: the GUI applies it in one click, and the CLI menu asks on first run and remembers it. Malaysian telco examples are shown in both *(CLI & GUI)*
- 🔁 **One-time mode check** — hints when the dongle may not be in ECM mode yet *(CLI only)*

---

## 🧩 Repository Layout

```
dj4ghub/
├── install_dji4g_hub.sh                                    # Generic installer (no APN pre-set)
└── variants/
    ├── raspberry-pi/
    │   └── install_dji4g_hub_celcomdigi.sh                 # GUI installer + desktop icon
    └── cardputer-zero/
        └── install_dji4g_hub_celcomdigi_cardputer-zero.sh  # CLI menu for Cardputer Zero
```

| File | Target Device | Description |
| :--- | :--- | :--- |
| `install_dji4g_hub.sh` | Any Linux SBC | Generic installer — Tkinter GUI hub, no APN pre-set |
| `variants/raspberry-pi/install_dji4g_hub_celcomdigi.sh` | Raspberry Pi / uConsole | GUI hub (Tkinter) + desktop icon, CelcomDigi APN (`diginet`) |
| `variants/cardputer-zero/install_dji4g_hub_celcomdigi_cardputer-zero.sh` | Cardputer Zero | Text-based CLI menu, CelcomDigi APN (`diginet`) |

---

## 🔧 Requirements

- **OS:** Raspberry Pi OS / Debian 12 (Bookworm) or 13 (Trixie), or a compatible Linux distro on ARM64 / ARMHF
- **Hardware:**
  - DJI 4G Dongle (1st generation) — internally a **Quectel EG25-G** module
  - A working **USB host port** (on the Cardputer Zero, use the **USB-A** port with the Host/Slave switch set to **Host**)
  - A **physical nano-SIM card** (eSIM is *not* supported on the 1st-gen dongle)
- **Backend tool:** [`dji4g`](https://github.com/flxxyz/dji-4g-modem) — install with the one-liner below

```bash
curl -fsSL https://dji-4g-modem.sao.sh/install.sh | sh
```

---

## 🚀 Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/cvwong/dj4ghub.git
cd dj4ghub

# 2. Make the script executable
chmod +x install_dji4g_hub.sh

# 3. Run it
./install_dji4g_hub.sh
```

> **APN:** the installer asks for your APN — press **Enter** to keep `diginet` (CelcomDigi), or type another value from the table below. Your choice pre-fills the GUI's APN box.

> **First time (ECM mode)?** Run **Option 0 — First-Time Setup** in the CLI menu, or click **First-Time ECM Setup** in the GUI hub. When prompted, **physically unplug and replug** the dongle so the system re-detects it.

---

## 🖥️ CLI Menu Overview

Shown by the Cardputer Zero CLI variant. The GUI hub offers the same core actions as buttons, plus an editable **APN** field and a one-click **First-Time ECM Setup**, alongside a live log pane.

```
=========================================
      DJI 4G DONGLE CONTROL PANEL
=========================================
 0) First-Time Setup (Switch to ECM Mode)
 1) Connect (Set as Default Route)
 2) Disconnect
 3) Check Status
 4) Device Info (IMEI, Model)
 5) Signal Strength
 6) Send SMS
 7) Run Diagnostic Test
 8) Set APN (diginet) & Reboot Module
 9) Exit
=========================================
```

---

## ⚙️ First-Time Setup (ECM Mode)

The DJI 4G Dongle ships locked in a **DJI private USB mode** (`usbnet=0`). In this mode, Linux cannot see it as a network device. The first-time setup (**CLI menu, Option 0**, or the GUI's **First-Time ECM Setup** button) performs three AT commands:

| Step | AT Command | Purpose |
| :--- | :--- | :--- |
| 1 | `AT+QCFG="usbnet",1` | Switch to **ECM mode** (best support on Linux) |
| 2 | `AT+QCFG="usbid",11388,293` | Set VID:PID to **`2C7C:0125`** (Quectel EC25) — lets `cdc_ether` and the `option` driver bind automatically |
| 3 | `AT+CFUN=1,1` | Reboot the module to apply changes |

These settings are **saved to the module's NVRAM** — you only need to do this once.

> ⚠️ **Do not use RNDIS mode** (`usbnet=1` or `usbnet=2` are ECM/other; RNDIS is poorly supported on Linux). The ECM + Quectel VID/PID combination is the community-verified working setup.

---

### APN Settings

Both installers ask for the APN during setup — press **Enter** to keep `diginet`, or type your carrier's value. The CelcomDigi variant applies it immediately and both pre-fill the GUI's **APN** box.

The scripts also try to detect the SIM: with the dongle connected, they read the IMSI and propose the matching APN for Malaysian carriers — Digi `diginet`, Celcom `celcom3g`, Maxis `internet`, U Mobile `my3g`, Yes `yesnet`, unifi `Unifi`, Tune Talk `tunetalk`. Detection is best-effort: it needs the dongle present, and MVNOs that share a host network's MNC are detected as the host (e.g. an XOX SIM on Celcom suggests `celcom3g`), so override manually if needed.

The CLI menu asks for the APN on its first run and saves it to `~/.config/dji4g-hub/apn`. **Option 8** changes it at any time — it re-checks the SIM, applies the new APN and reboots the module. In the GUI, edit the **APN** field and click **Set APN**.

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

### Supported LTE Bands

The Quectel EG25-G supports all bands used by CelcomDigi, Maxis, and U Mobile in Malaysia, including **B1, B3, B7, B8, B28**. The hardware is fully compatible — only the APN needs to be set.

---

## 🖲️ Hardware Notes for Cardputer Zero

- Use the **USB-A (Host) port** — the USB-C port is not guaranteed to be a host.
- Set the physical **Host/Slave switch** to **Host**.
- If your dongle is USB-C, use a **USB-C → USB-A adapter**.
- Ensure your Cardputer Zero is running a Raspberry Pi OS image that supports USB host mode for the dongle's USB ID.

---

## 🐛 Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `dji4g: command not found` | Backend not installed | Run the `curl` install one-liner above |
| AT commands return nothing | ModemManager is holding the AT port | `sudo systemctl stop ModemManager` temporarily, or check `sudo mmcli -L` |
| `dji4g status` shows "not found" | Dongle not in ECM mode | Run **Option 0** (First-Time Setup), then unplug/replug |
| `usb0` never appears | Wrong USB mode | Confirm with `sudo dji4g at 'AT+QCFG="usbnet"'` — should return `usbnet=1` |
| Connects but no internet | Wrong APN | Set the correct APN (see CelcomDigi table above) |
| `sudo` asks for a password each time | No NOPASSWD rule (this project's GUI script adds one; the CLI menu doesn't) | Configure `sudoers` or run the menu with `sudo` once |

---

## 📚 Background & Credits

This project is a thin CLI wrapper around several fantastic community projects. None of the hard work is mine — I've simply stitched together a menu for small Linux devices:

- **[`flxxyz/dji-4g-modem`](https://github.com/flxxyz/dji-4g-modem)** — the `dji4g` toolbox that does the heavy lifting (connect, SMS, AT commands, diagnostics)
- **[`CdricZhang/dji-cellular-as-modem`](https://github.com/CdricZhang/dji-cellular-as-modem)** — reference Python scripts and udev rules for switching the dongle into modem mode
- **[`ppqing/dji-4g-notes`](https://github.com/ppqing/dji-4g-notes)** — the community-verified ECM + Quectel VID/PID combination used in this script
- **[`aresbit/dji-4g-skill`](https://github.com/aresbit/dji-4g-skill)** — notes on DTR/RTS handling and ModemManager conflicts

---

## ⚠️ Disclaimer

This project is **not affiliated with DJI**. Using the dongle outside DJI's ecosystem may violate DJI's terms of service. Proceed at your own risk. The authors are not responsible for any damage, data loss, or warranty issues.

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details. (If you haven't added one yet, you can create it at https://choosealicense.com/licenses/mit/.)
