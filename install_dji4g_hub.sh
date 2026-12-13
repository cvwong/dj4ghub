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

# Current username and home directory (ensure correct detection under sudo)
REAL_USER="${SUDO_USER:-${USER}}"
REAL_HOME="$(getent passwd "${REAL_USER}" | cut -d: -f6)"

# ---------------------------- Helper Functions -------------------------------
log_info()  { echo -e "\e[32m[INFO]\e[0m  $*"; }
log_warn()  { echo -e "\e[33m[WARN]\e[0m  $*"; }
log_error() { echo -e "\e[31m[ERROR]\e[0m $*"; }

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
from tkinter import ttk, scrolledtext
import subprocess
import threading
import sys
import os

# Ensure dji4g is in PATH
os.environ['PATH'] = '/usr/local/bin:/usr/bin:/bin:' + os.environ.get('PATH', '')

class DJI4GHub:
    def __init__(self, root):
        self.root = root
        self.root.title("DJI 4G Management Hub")
        self.root.geometry("620x480")
        self.root.minsize(520, 400)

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

    def _execute(self, args):
        try:
            proc = subprocess.run(
                ['sudo', 'dji4g'] + args,
                capture_output=True, text=True, timeout=60
            )
            out = (proc.stdout or '') + (proc.stderr or '')
            if not out.strip():
                out = "(Command executed, no output)"
        except subprocess.TimeoutExpired:
            out = "Error: Command timed out (60s)."
        except FileNotFoundError:
            out = "Error: 'dji4g' command not found. Please verify installation."
        except Exception as e:
            out = f"Unexpected error: {e}"

        self.root.after(0, self._append_log, out)

    def _append_log(self, text):
        self.log_area.insert(tk.END, text + "\n")
        self.log_area.see(tk.END)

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