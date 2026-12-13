#!/usr/bin/env bash
# =============================================================================
#  DJI 4G CLI Menu for Cardputer Zero
#  A lightweight, text-based interface for the dji4g toolbox.
#  Includes First-Time Setup for ECM Mode.
# =============================================================================

set -euo pipefail

# --- CelcomDigi APN (Change to "celcom3g" if your SIM requires it) ---
APN="diginet"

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
            echo "Setting APN to '${APN}' and rebooting module..."
            sudo dji4g at "AT+QICSGP=1,1,\"${APN}\",\"\",\"\",0" || true
            echo "Rebooting module (AT+CFUN=1,1)..."
            sudo dji4g at 'AT+CFUN=1,1' || true
            sleep 5
            echo "APN configuration sent. The module should now be restarting."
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