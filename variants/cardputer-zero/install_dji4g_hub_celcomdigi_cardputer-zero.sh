#!/usr/bin/env bash
# =============================================================================
#  DJI 4G CLI Menu for Cardputer Zero
#  A lightweight, text-based interface for the dji4g toolbox.
#  Includes First-Time Setup for ECM Mode.
# =============================================================================

set -euo pipefail

# --- APN configuration (asked on first run, then remembered) ---
DEFAULT_APN="diginet"
APN="${DEFAULT_APN}"
APN_FILE="${XDG_CONFIG_HOME:-${HOME}/.config}/dji4g-hub/apn"

# --- Helper functions ---
pause() {
    echo
    read -rp "Press ENTER to return to the menu..."
}

run_cmd() {
    echo "--- Executing: sudo dji4g $* ---"
    sudo dji4g "$@" || true
    echo "---------------------------------"
}

valid_apn() {
    [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9.-]{0,62}$ ]]
}

save_apn() {
    if mkdir -p "$(dirname "${APN_FILE}")" 2>/dev/null \
        && printf '%s\n' "$1" > "${APN_FILE}" 2>/dev/null; then
        return 0
    fi
    echo "  (Could not save APN to ${APN_FILE}; it applies for this session only.)"
    return 0
}

load_saved_apn() {
    [[ -s "${APN_FILE}" ]] || return 1
    local saved
    saved="$(head -n1 "${APN_FILE}")"
    valid_apn "${saved}" || return 1
    APN="${saved}"
    return 0
}

print_apn_examples() {
    echo "  Examples: CelcomDigi=diginet  Celcom=celcom3g  Maxis=internet"
    echo "            U Mobile=my3g  Yes=yesnet  Unifi=Unifi  Tune Talk=tunetalk"
}

# --- Best-effort SIM detection: prints "Telco|APN", or nothing if unknown ---
detect_sim_apn() {
    command -v dji4g &>/dev/null || return 1
    local out imsi
    if ! out="$(timeout 10 sudo -n dji4g at 'AT+CIMI' 2>/dev/null)"; then
        out=""
        if [[ -t 0 ]]; then
            echo "  (Reading the SIM to suggest an APN — sudo may ask for your password)" >&2
            out="$(timeout 20 sudo dji4g at 'AT+CIMI' 2>/dev/null || true)"
        fi
    fi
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

# Prompt for an APN (default: $1), validate it, and remember the result.
ask_apn() {
    local default="$1" input
    print_apn_examples
    read -rp "APN [${default}]: " input || true
    input="${input:-}"
    if [[ -z "${input}" ]]; then
        APN="${default}"
    elif valid_apn "${input}"; then
        APN="${input}"
    else
        echo "  Invalid APN '${input}' — using ${default}."
        APN="${default}"
    fi
    save_apn "${APN}"
}

apply_apn() {
    echo ""
    echo "Setting APN to '${APN}' and rebooting module..."
    sudo dji4g at "AT+QICSGP=1,1,\"${APN}\",\"\",\"\",0" || true
    echo "Rebooting module (AT+CFUN=1,1)..."
    sudo dji4g at 'AT+CFUN=1,1' || true
    sleep 5
    echo "APN configuration sent. The module should now be restarting."
}

# Load the saved APN, or ask for it on first run.
init_apn() {
    if load_saved_apn; then
        return 0
    fi
    if [[ -t 0 ]]; then
        local detected suggestion="${DEFAULT_APN}"
        clear
        echo "========================================="
        echo "      DJI 4G DONGLE - APN SETUP          "
        echo "========================================="
        detected="$(detect_sim_apn 2>/dev/null || true)"
        if [[ -n "${detected}" ]]; then
            suggestion="${detected#*|}"
            echo "Detected ${detected%%|*} SIM — suggesting APN: ${suggestion}"
            echo ""
        fi
        echo "Choose the APN for your SIM (press Enter for the default)."
        echo ""
        ask_apn "${suggestion}"
        echo ""
        echo "  Saved APN: ${APN}  (change it later with Option 8)"
        sleep 2
    fi
}

# --- First-Time Setup Function ---
first_time_setup() {
    clear
    echo "========================================="
    echo "      DJI 4G DONGLE - FIRST-TIME SETUP   "
    echo "========================================="
    echo "This will switch the dongle from its private DJI mode"
    echo "into standard ECM mode so Linux can use it as a network card."
    echo ""
    echo "Ensure the dongle is plugged into the Cardputer Zero's"
    echo "USB-A (Host) port and the Host/Slave switch is set to Host."
    echo ""
    read -rp "Press ENTER to continue or Ctrl+C to cancel..."

    echo ""
    echo "[1/3] Setting USB mode to ECM (AT+QCFG=\"usbnet\",1)..."
    if ! sudo dji4g at 'AT+QCFG="usbnet",1'; then
        echo "ERROR: Could not set ECM mode. Is the dongle connected and recognized?"
        echo "Check 'dji4g status' or 'lsusb' for the device."
        pause
        return 1
    fi

    echo ""
    echo "[2/3] Setting USB ID to Quectel EC25 (2C7C:0125) for driver compatibility..."
    # 11388 = 0x2C7C, 293 = 0x0125 (decimal values for AT+QCFG="usbid")
    if ! sudo dji4g at 'AT+QCFG="usbid",11388,293'; then
        echo "WARNING: Could not set USB ID. You may need to do this manually later."
    fi

    echo ""
    echo "[3/3] Rebooting the module to apply changes (AT+CFUN=1,1)..."
    sudo dji4g at 'AT+CFUN=1,1' || true
    echo ""
    echo "Setup commands sent."
    echo "---------------------------------------------------"
    echo "IMPORTANT: Please physically UNPLUG and REPLUG the DJI dongle"
    echo "now so the Cardputer Zero can re-detect it in the new ECM mode."
    echo "---------------------------------------------------"
    pause
}

# --- Check if dji4g is installed ---
if ! command -v dji4g &>/dev/null; then
    echo "Error: dji4g is not installed."
    echo "Install it first with:"
    echo "  curl -fsSL https://dji-4g-modem.sao.sh/install.sh | sh"
    exit 1
fi

# --- Load the saved APN, or ask for it on first run ---
init_apn

# --- Optional: Quick check to see if the dongle might need first-time setup ---
# We attempt to query the USB mode. If it fails or returns a non-ECM value,
# we gently suggest running the setup. (This check is best-effort.)
check_usb_mode() {
    # Try to query the USB mode. If the command fails or output doesn't contain
    # the expected ECM value, we assume setup might be needed.
    local mode_output
    mode_output=$(sudo dji4g at 'AT+QCFG="usbnet"' 2>/dev/null || true)
    if [[ -z "$mode_output" ]] || ! grep -qE 'usbnet.*1|usbnet.*"1"' <<< "$mode_output"; then
        return 1
    fi
    return 0
}

# --- Main Loop ---
while true; do
    clear
    echo "========================================="
    echo "      DJI 4G DONGLE CONTROL PANEL        "
    echo "========================================="
    echo " 0) First-Time Setup (Switch to ECM Mode)"
    echo " 1) Connect (Set as Default Route)"
    echo " 2) Disconnect"
    echo " 3) Check Status"
    echo " 4) Device Info (IMEI, Model)"
    echo " 5) Signal Strength"
    echo " 6) Send SMS"
    echo " 7) Run Diagnostic Test"
    echo " 8) Set APN (${APN}) & Reboot Module"
    echo " 9) Exit"
    echo "========================================="
    
    # Show a hint if the dongle may not be in ECM mode yet
    if ! check_usb_mode; then
        echo " ⚠  Hint: The dongle may not be in ECM mode."
        echo "    If commands fail, run Option 0 (First-Time Setup)."
    fi
    
    read -rp "Select an option [0-9]: " choice

    case "$choice" in
        0) first_time_setup ;;
        1) run_cmd connect --route; pause ;;
        2) run_cmd disconnect; pause ;;
        3) run_cmd status; pause ;;
        4) run_cmd info; pause ;;
        5) run_cmd signal; pause ;;
        6)
            read -rp "Enter recipient phone number (e.g., +60123456789): " number
            read -rp "Enter message text: " message
            run_cmd sms send "$number" "$message"
            pause
            ;;
        7) run_cmd debug connectivity; pause ;;
        8)
            echo ""
            echo "Current APN: ${APN}"
            detected="$(detect_sim_apn 2>/dev/null || true)"
            suggestion="${APN}"
            if [[ -n "${detected}" ]]; then
                suggestion="${detected#*|}"
                echo "Detected ${detected%%|*} SIM."
            fi
            echo ""
            ask_apn "${suggestion}"
            apply_apn
            pause
            ;;
        9)
            echo "Exiting. Goodbye!"
            exit 0
            ;;
        *)
            echo "Invalid option. Please try again."
            sleep 1
            ;;
    esac
done