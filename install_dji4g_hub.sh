#!/usr/bin/env bash
# =============================================================================
#  DJI 4G Management Hub - One-Click Install & Deploy Script
#  Supported OS: Raspberry Pi OS (arm64 / armhf)
#  Features: Install dji4g backend, create Tkinter GUI, configure desktop
#            icon and sudo permissions
# =============================================================================

set -euo pipefail

# ---------------------------- Configuration Variables ------------------------
APP_NAME="dji4g-hub"
APP_DIR="/opt/${APP_NAME}"
BIN_DIR="/usr/local/bin"
PYTHON_SCRIPT="${APP_DIR}/dji_4g_hub.py"
DESKTOP_FILE="${HOME}/Desktop/${APP_NAME}.desktop"
SUDOERS_FILE="/etc/sudoers.d/${APP_NAME}"
ICON_DIR="${APP_DIR}"
ICON_FILE="${ICON_DIR}/icon.svg"

# --- APN (asked interactively below; Enter keeps the default) ---
DEFAULT_APN="diginet"
APN="${DEFAULT_APN}"

# Current username and home directory (ensure correct detection under sudo)
REAL_USER="${SUDO_USER:-${USER}}"
REAL_HOME="$(getent passwd "${REAL_USER}" | cut -d: -f6)"

# ---------------------------- Helper Functions -------------------------------
log_info()  { echo -e "\e[32m[INFO]\e[0m  $*"; }
log_warn()  { echo -e "\e[33m[WARN]\e[0m  $*"; }
log_error() { echo -e "\e[31m[ERROR]\e[0m $*"; }

# --- Best-effort SIM detection: prints "Telco|APN", or nothing if unknown ---
detect_sim_apn() {
    command -v dji4g &>/dev/null || return 1
    local out imsi
    out="$(timeout 10 dji4g at 'AT+CIMI' 2>/dev/null || true)"
    imsi="$(printf '%s' "${out}" | tr -cd '0-9')"
    [[ "${imsi}" =~ ^502[0-9]{4,} ]] || return 1
    case "${imsi}" in
        502150*) printf '%s' "Tune Talk|tunetalk" ;;
        502152*) printf '%s' "Yes|yesnet" ;;
        502153*) printf '%s' "unifi|Unifi" ;;
        50210*|50216*) printf '%s' "Digi|diginet" ;;
        50212*|50217*) printf '%s' "Maxis|internet" ;;
        50213*|50219*) printf '%s' "Celcom|celcom3g" ;;
        50218*) printf '%s' "U Mobile|my3g" ;;
        *) return 1 ;;
    esac
}

# ---------------------------- 0. Check root privileges -----------------------
if [[ "${EUID}" -ne 0 ]]; then
    log_error "Please run this script with sudo: sudo bash $0"
    exit 1
fi

log_info "Starting deployment of DJI 4G Management Hub ..."
log_info "Target user: ${REAL_USER} (${REAL_HOME})"

# ---------------------------- 1. Install system dependencies -----------------
log_info "Step 1/7: Installing system dependencies ..."
apt-get update -qq
apt-get install -y -qq \
    python3-tk \
    curl \
    socat \
    network-manager \
    usbutils

# Optional: ensure ModemManager is installed (required by dji4g)
if ! dpkg -s modemmanager &>/dev/null; then
    apt-get install -y -qq modemmanager
fi

# ---------------------------- 2. Install dji4g backend -----------------------
log_info "Step 2/7: Installing dji4g command-line tool ..."
if command -v dji4g &>/dev/null; then
    log_info "dji4g already installed, skipping."
else
    # Use the official one-liner installer
    curl -fsSL https://dji-4g-modem.sao.sh/install.sh | sh
    if ! command -v dji4g &>/dev/null; then
        log_error "dji4g installation failed, please check network or install log."
        exit 1
    fi
fi

# ---------------------------- Ask for the APN --------------------------------
DETECTED="$(detect_sim_apn 2>/dev/null || true)"
if [[ -n "${DETECTED}" ]]; then
    DEFAULT_APN="${DETECTED#*|}"
    APN="${DEFAULT_APN}"
    log_info "Detected ${DETECTED%%|*} SIM — default APN: ${DEFAULT_APN}"
else
    log_info "No SIM detected — default APN: ${DEFAULT_APN}"
fi
echo ""
log_info "APN for your SIM — this pre-fills the GUI's APN box."
echo "  Examples: CelcomDigi=diginet  Celcom=celcom3g  Maxis=internet"
echo "            U Mobile=my3g  Yes=yesnet  Unifi=Unifi  Tune Talk=tunetalk"
if [[ -t 0 ]]; then
    read -rp "APN [${DEFAULT_APN}]: " APN_INPUT || true
    if [[ -n "${APN_INPUT:-}" ]]; then
        APN="${APN_INPUT}"
    fi
fi
if [[ ! "${APN}" =~ ^[A-Za-z0-9][A-Za-z0-9.-]{0,62}$ ]]; then
    log_warn "Invalid APN '${APN}' — using ${DEFAULT_APN} instead."
    APN="${DEFAULT_APN}"
fi
log_info "APN: ${APN}"

# ---------------------------- 3. Create app directory and Python GUI ---------
log_info "Step 3/7: Creating Tkinter GUI application ..."
mkdir -p "${APP_DIR}"

cat > "${PYTHON_SCRIPT}" <<'PYEOF'
#!/usr/bin/env python3
"""
DJI 4G Management Hub - Tkinter GUI
Frontend interface that calls the system-installed dji4g command.
"""
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import subprocess
import threading
import sys
import os
import re

# Ensure dji4g is in PATH
os.environ['PATH'] = '/usr/local/bin:/usr/bin:/bin:' + os.environ.get('PATH', '')

class DJI4GHub:
    def __init__(self, root):
        self.root = root
        self.root.title("DJI 4G Management Hub")
        self.root.geometry("620x640")
        self.root.minsize(520, 560)

        style = ttk.Style()
        style.theme_use('clam')

        # Title
        title = ttk.Label(
            root,
            text="DJI 4G Dongle Control Panel",
            font=('Arial', 15, 'bold')
        )
        title.pack(pady=(12, 6))

        # Button area
        btn_frame = ttk.Frame(root)
        btn_frame.pack(pady=6)

        buttons = [
            ("Connect",      self.on_connect,      0, 0),
            ("Disconnect",   self.on_disconnect,   0, 1),
            ("Status",       self.on_status,       0, 2),
            ("Device Info",  self.on_info,         1, 0),
            ("Signal",       self.on_signal,       1, 1),
            ("Clear Log",    self.clear_log,       1, 2),
        ]

        for text, cmd, row, col in buttons:
            b = ttk.Button(btn_frame, text=text, command=cmd, width=14)
            b.grid(row=row, column=col, padx=4, pady=4)

        # Editable APN — type the APN for your Malaysian carrier
        apn_frame = ttk.Frame(root)
        apn_frame.pack(pady=(8, 0))

        ttk.Label(apn_frame, text="APN:").grid(row=0, column=0, padx=(0, 4))
        self.apn_var = tk.StringVar(value="__DEFAULT_APN__")
        ttk.Entry(apn_frame, textvariable=self.apn_var, width=20).grid(row=0, column=1, padx=4)
        ttk.Button(apn_frame, text="Set APN", command=self.on_set_apn, width=12).grid(
            row=0, column=2, padx=4
        )

        tk.Label(
            root,
            text="Examples — CelcomDigi: diginet · Celcom legacy: celcom3g · "
                 "Maxis: internet / unet · U Mobile: my3g · Yes: yesnet · "
                 "unifi: Unifi · Tune Talk: tunetalk",
            font=('Arial', 8),
            fg='#555555',
            wraplength=560,
            justify='left',
        ).pack(pady=(2, 0))

        # One-time ECM setup (mirrors Option 0 in the CLI menu)
        ecm_btn = ttk.Button(
            root, text="First-Time ECM Setup",
            command=self.on_ecm_setup, width=30
        )
        ecm_btn.pack(pady=(8, 4))

        # Log output area
        self.log_area = scrolledtext.ScrolledText(
            root, wrap=tk.WORD, width=72, height=16,
            font=('Courier', 9), state='normal'
        )
        self.log_area.pack(pady=(8, 10), padx=12, fill=tk.BOTH, expand=True)

        self._append_log("DJI 4G Hub ready. Click buttons above to perform operations.\n")

    # ---------------- Command execution wrappers ----------------
    def _run_async(self, args):
        """Run command in background thread to avoid blocking GUI."""
        self._append_log(f"\n--- Executing: sudo dji4g {' '.join(args)} ---\n")
        threading.Thread(
            target=self._execute, args=(args,), daemon=True
        ).start()

    def _run_command(self, args, timeout=60):
        # Run `sudo dji4g ...`; return (returncode, combined output).
        try:
            proc = subprocess.run(
                ['sudo', 'dji4g'] + args,
                capture_output=True, text=True, timeout=timeout
            )
            out = (proc.stdout or '') + (proc.stderr or '')
            if not out.strip():
                out = "(Command executed, no output)"
            return proc.returncode, out
        except subprocess.TimeoutExpired:
            return 124, f"Error: Command timed out ({timeout}s)."
        except FileNotFoundError:
            return 127, "Error: 'dji4g' command not found. Please verify installation."
        except Exception as e:
            return 1, f"Unexpected error: {e}"

    def _execute(self, args):
        rc, out = self._run_command(args)
        self.root.after(0, self._append_log, out)

    def _append_log(self, text):
        self.log_area.insert(tk.END, text + "\n")
        self.log_area.see(tk.END)

    # ---------------- APN configuration ----------------
    def on_set_apn(self):
        apn = self.apn_var.get().strip()
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,62})", apn):
            messagebox.showerror(
                "Set APN",
                "Enter a valid APN — letters, digits, dots or hyphens only.\n"
                "Example: diginet",
                parent=self.root,
            )
            return

        if not messagebox.askyesno(
            "Set APN",
            f'Set the APN to "{apn}" and reboot the module?',
            parent=self.root,
        ):
            return

        threading.Thread(
            target=self._run_apn_sequence, args=(apn,), daemon=True
        ).start()

    def _run_apn_sequence(self, apn):
        self.root.after(0, self._append_log, f"\n--- Set APN: {apn} ---")
        self.root.after(0, self._append_log, f'[1/2] Setting APN to "{apn}" ...')
        rc, out = self._run_command(["at", f'AT+QICSGP=1,1,"{apn}","","",0'], timeout=45)
        self.root.after(0, self._append_log, out.strip() or "(no output)")

        if rc != 0:
            self.root.after(0, self._append_log, "\nERROR: Could not set the APN.")
            self.root.after(0, lambda: messagebox.showerror(
                "Set APN",
                "Could not set the APN.\n\n"
                "Check that the dongle is connected and try again:\n"
                "  sudo dji4g status",
                parent=self.root,
            ))
            return

        self.root.after(0, self._append_log, "[2/2] Rebooting module to apply ...")
        rc, out = self._run_command(["at", "AT+CFUN=1,1"], timeout=45)
        self.root.after(0, self._append_log, out.strip() or "(no output)")
        self.root.after(0, self._append_log,
                        "\nAPN set. The module is rebooting — wait about 10 seconds, "
                        "then click Connect.")
        self.root.after(0, lambda: messagebox.showinfo(
            "Set APN",
            f'APN set to "{apn}".\n\n'
            "The module is rebooting — wait about 10 seconds, then click Connect.",
            parent=self.root,
        ))

    # ---------------- First-time ECM setup ----------------
    def on_ecm_setup(self):
        if not messagebox.askyesno(
            "First-Time ECM Setup",
            "Switch the dongle into ECM mode?\n\n"
            "This sends three AT commands:\n"
            '  AT+QCFG="usbnet",1          (ECM mode)\n'
            '  AT+QCFG="usbid",11388,293   (Quectel EC25 USB ID)\n'
            "  AT+CFUN=1,1                 (reboot module)\n\n"
            "Run this only once per dongle.\n"
            "You must unplug and replug the dongle afterwards.",
            icon="warning",
            parent=self.root,
        ):
            return

        threading.Thread(target=self._run_ecm_sequence, daemon=True).start()

    def _run_ecm_sequence(self):
        steps = [
            (["at", 'AT+QCFG="usbnet",1'], "Set USB mode to ECM"),
            (["at", 'AT+QCFG="usbid",11388,293'], "Set USB ID to Quectel EC25 (2C7C:0125)"),
            (["at", "AT+CFUN=1,1"], "Reboot module"),
        ]

        self.root.after(0, self._append_log, "\n--- First-Time ECM Setup ---")
        for i, (args, label) in enumerate(steps, 1):
            self.root.after(0, self._append_log, f"[{i}/3] {label} ...")
            rc, out = self._run_command(args, timeout=45)
            self.root.after(0, self._append_log, out.strip() or "(no output)")

            if rc != 0 and i == 1:
                self.root.after(0, self._append_log,
                                "\nERROR: Could not switch to ECM mode. "
                                "Is the dongle connected and recognized?")
                self.root.after(0, lambda: messagebox.showerror(
                    "ECM Setup",
                    "Could not switch the dongle to ECM mode.\n\n"
                    "Check the connection and try again:\n"
                    "  sudo dji4g status\n  lsusb",
                    parent=self.root,
                ))
                return

            if rc != 0 and i == 2:
                self.root.after(0, self._append_log,
                                "WARNING: Could not set the USB ID; "
                                "you may need to do this manually later.")

        self.root.after(0, self._append_log,
                        "\nSetup commands sent.\n"
                        "IMPORTANT: Physically UNPLUG and REPLUG the dongle now "
                        "so the system re-detects it in ECM mode.")
        self.root.after(0, lambda: messagebox.showinfo(
            "ECM Setup",
            "Setup commands sent.\n\n"
            "IMPORTANT: Physically unplug and replug the DJI dongle now "
            "so the system re-detects it in ECM mode.",
            parent=self.root,
        ))

    # ---------------- Button callbacks ----------------
    def on_connect(self):
        self._run_async(["connect", "--route"])   # Bring up and set default route

    def on_disconnect(self):
        self._run_async(["disconnect"])

    def on_status(self):
        self._run_async(["status"])

    def on_info(self):
        self._run_async(["info"])

    def on_signal(self):
        self._run_async(["signal"])

    def clear_log(self):
        self.log_area.delete(1.0, tk.END)


if __name__ == "__main__":
    try:
        root = tk.Tk()
        app = DJI4GHub(root)
        root.mainloop()
    except KeyboardInterrupt:
        sys.exit(0)
PYEOF

# Pre-fill the GUI APN box with the APN chosen above
sed -i "s|__DEFAULT_APN__|${APN}|g" "${PYTHON_SCRIPT}"

chmod +x "${PYTHON_SCRIPT}"
chown -R "${REAL_USER}:${REAL_USER}" "${APP_DIR}"

# ---------------------------- 4. Configure passwordless sudo (security trade-off) ---
log_info "Step 4/7: Configuring sudo permissions (allow user to run dji4g without password) ..."

# Create a NOPASSWD rule that allows only dji4g
cat > "${SUDOERS_FILE}" <<EOF
# Allow ${REAL_USER} to run dji4g without a password so the GUI works smoothly
${REAL_USER} ALL=(ALL) NOPASSWD: /usr/local/bin/dji4g, /usr/bin/dji4g
EOF

chmod 0440 "${SUDOERS_FILE}"
visudo -cf "${SUDOERS_FILE}" >/dev/null 2>&1 || {
    log_warn "sudoers syntax check failed, removing file for safety."
    rm -f "${SUDOERS_FILE}"
}

# ---------------------------- 5. Create icon file ----------------------------
log_info "Step 5/7: Generating application icon ..."

# Create a simple SVG icon (4G + signal bars) without external resources
cat > "${ICON_FILE}" <<'SVGEOF'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <!-- Rounded rectangle background -->
  <rect x="4" y="4" width="120" height="120" rx="20" fill="#0a2a4a" stroke="#1e90ff" stroke-width="3"/>
  <!-- Text "4G" -->
  <text x="64" y="80" font-family="Arial, sans-serif" font-size="48" font-weight="bold"
        fill="#1e90ff" text-anchor="middle">4G</text>
  <!-- Signal bars -->
  <rect x="24" y="88" width="10" height="16" fill="#1e90ff" opacity="0.4"/>
  <rect x="40" y="80" width="10" height="24" fill="#1e90ff" opacity="0.6"/>
  <rect x="56" y="72" width="10" height="32" fill="#1e90ff" opacity="0.8"/>
  <rect x="72" y="64" width="10" height="40" fill="#1e90ff"/>
  <rect x="88" y="56" width="10" height="48" fill="#1e90ff"/>
</svg>
SVGEOF

chown "${REAL_USER}:${REAL_USER}" "${ICON_FILE}"

# ---------------------------- 6. Create desktop launcher ---------------------
log_info "Step 6/7: Creating desktop launcher icon ..."

# Create desktop shortcut (for the current logged-in user)
cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Type=Application
Name=DJI 4G Hub
Comment=Manage DJI 4G Dongle Connection
Exec=${PYTHON_SCRIPT}
Icon=${ICON_FILE}
Terminal=false
Categories=Network;Utility;
StartupNotify=true
EOF

chmod +x "${DESKTOP_FILE}"
chown "${REAL_USER}:${REAL_USER}" "${DESKTOP_FILE}"

# Also install into the system application menu (visible to all users)
SYSTEM_DESKTOP="/usr/share/applications/${APP_NAME}.desktop"
cp "${DESKTOP_FILE}" "${SYSTEM_DESKTOP}"
chmod 0644 "${SYSTEM_DESKTOP}"

# ---------------------------- 7. Create command-line alias -------------------
log_info "Step 7/7: Creating convenient command-line launcher ..."

# Create a short wrapper script in /usr/local/bin
cat > "${BIN_DIR}/dji4g-gui" <<EOF
#!/usr/bin/env bash
# Launch the DJI 4G Management Hub graphical interface
exec "${PYTHON_SCRIPT}" "\$@"
EOF

chmod +x "${BIN_DIR}/dji4g-gui"

# =============================================================================
log_info "✅ Deployment complete!"
echo ""
echo "  Usage:"
echo "    • Double-click the desktop icon 'DJI 4G Hub'"
echo "    • Or run in terminal: dji4g-gui"
echo "    • Or search 'DJI 4G Hub' in the application menu"
echo ""
echo "  APN pre-filled in the GUI: ${APN}"
echo ""
echo "  GUI command mapping:"
echo "    Connect     → sudo dji4g connect --route"
echo "    Disconnect  → sudo dji4g disconnect"
echo "    Status      → sudo dji4g status"
echo "    Device Info → sudo dji4g info"
echo "    Signal      → sudo dji4g signal"
echo ""
echo "  ⚠️ Note: The passwordless sudo rule applies ONLY to the dji4g command,"
echo "      it does not expand privileges for any other command."
echo ""
log_info "Installation finished."