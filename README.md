# dj4ghub

A lightweight, text-based CLI menu for managing the **DJI 4G Dongle (1st generation)** on Linux — designed for small single-board computers like the **Cardputer Zero**, **uConsole**, and **Raspberry Pi**.

No GUI, no desktop environment required — just a simple terminal menu that wraps the powerful [`dji4g`](https://github.com/flxxyz/dji-4g-modem) toolbox.

---

## ✨ Features

- 📶 **Connect / Disconnect** the 4G connection (with optional default-route setup)
- 📊 **Status, Device Info & Signal Strength** in one place
- ✉️ **Send SMS** directly from the dongle
- 🧪 **Built-in connectivity diagnostic**
- ⚙️ **First-time ECM setup** — switches the dongle out of DJI's private USB mode into standard ECM mode so Linux can use it as a network adapter
- 🇲🇾 **CelcomDigi APN variant** — pre-configured for Malaysian CelcomDigi Gadget SIMs (`diginet`)
- 🔁 **One-time mode check** — hints when the dongle may not be in ECM mode yet

---

## 🧩 Repository Layout
## 🧩 Repository Layout

```
dj4ghub/
├── dji4g-menu.sh                                        # Generic CLI menu
└── variants/
    ├── dji4g-menu-celcomdigi.sh                         # CelcomDigi CLI menu
    ├── raspberry-pi/
    │   └── install_dji4g_hub_celcomdigi.sh              # GUI installer + desktop icon
    └── cardputer-zero/
        └── install_dji4g_hub_celcomdigi_cardputer-zero.sh
```

| File | Target Device | Description |
| :--- | :--- | :--- |
| `dji4g-menu.sh` | Any Linux SBC | Generic CLI menu, no APN pre-set |
| `variants/dji4g-menu-celcomdigi.sh` | Any Linux SBC | CLI menu with CelcomDigi APN (`diginet`) |
| `variants/raspberry-pi/install_dji4g_hub_celcomdigi.sh` | Raspberry Pi / uConsole | GUI hub (Tkinter) + desktop icon |
| `variants/cardputer-zero/install_dji4g_hub_celcomdigi_cardputer-zero.sh` | Cardputer Zero | GUI hub tailored for Cardputer Zero's USB-A host port |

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
chmod +x dji4g-menu.sh

# 3. Run it
./dji4g-menu.sh
```

> **First time?** Run **Option 0 — First-Time Setup** from the menu. This switches the dongle into ECM mode. When prompted, **physically unplug and replug** the dongle so the system re-detects it.

---

## 🖥️ Menu Overview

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

The DJI 4G Dongle ships locked in a **DJI private USB mode** (`usbnet=0`). In this mode, Linux cannot see it as a network device. The first-time setup in the script performs three AT commands:

| Step | AT Command | Purpose |
| :--- | :--- | :--- |
| 1 | `AT+QCFG="usbnet",1` | Switch to **ECM mode** (best support on Linux) |
| 2 | `AT+QCFG="usbid",11388,293` | Set VID:PID to **`2C7C:0125`** (Quectel EC25) — lets `cdc_ether` and the `option` driver bind automatically |
| 3 | `AT+CFUN=1,1` | Reboot the module to apply changes |

These settings are **saved to the module's NVRAM** — you only need to do this once.

> ⚠️ **Do not use RNDIS mode** (`usbnet=1` or `usbnet=2` are ECM/other; RNDIS is poorly supported on Linux). The ECM + Quectel VID/PID combination is the community-verified working setup.

---

## 🇲🇾 CelcomDigi Variant

If you're using a **CelcomDigi Gadget SIM** in Malaysia, use the pre-configured variant:

```bash
chmod +x variants/dji4g-menu-celcomdigi.sh
./variants/dji4g-menu-celcomdigi.sh
```

### APN Settings

CelcomDigi operates on the merged Celcom and Digi networks. The correct APN depends on how your SIM is provisioned:

| Network | APN |
| :--- | :--- |
| **Digi** (most Gadget/data SIMs) | `diginet` ← **default in the script** |
| **Celcom** (legacy subscribers) | `celcom3g` |

If `diginet` doesn't connect, switch to `celcom3g` using the menu's **Option 8** (edit the `APN=` variable at the top of the script, or use `sudo dji4g at` directly).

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
