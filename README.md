# Yeelight Color 1S (`YLDP13YL` / `yeelink.light.color4`) → ESPHome

**English** | **[Türkçe](README.tr.md)**

A complete, step-by-step **zero-soldering** guide and production-ready **ESPHome** firmware for migrating the **Yeelight LED Bulb 1S (Color)** (`YLDP13YL` / `yeelink.light.color4`) — and similar ESP32-based Xiaomi / Yeelight smart bulbs — completely off Xiaomi Cloud and onto **100% local Home Assistant** control.

---

## Why Migrate to This ESPHome Firmware?

- **Zero Soldering / Zero Teardown:** Converted entirely over your local Wi-Fi network using Xiaomi's own `miIO.ota` relay (leaving the bulb's sealed plastic diffuser untouched).
- **Zero-Flicker Moonlight Dimming Down to 0.4% (`1/255`):** Stock Yeelight firmware notoriously flickers and shifts color at low brightness. By dimming through the hardware analog-filtered master current pin (`GPIO2`), this firmware holds accurate, rock-solid color all the way down to `0.4%`.
- **Hardware `hpoint` Time-Division Phase-Shifted PWM (`HSTimer0`):** Standard ESPHome `ledc` PWM overlaps `R`, `G`, `B`, `W` on the same constant-current bus, causing both dead-time shimmer and LED forward-voltage (`Vf`) current hogging (Red/White starving Green). Locking `CH0..CH3` to a shared `HSTimer0` with back-to-back `hpoint` slices eliminates flicker **and** restores true linear color mixing.
- **CIE 1931 Planckian Calibration (`1700 K – 6500 K`):** Empirically calibrated with a CCT meter around the bulb's true **4500 K (`Duv = 0.000`)** native white LED (`K_warm = 12.0`, `K_cool = 5.10`), hitting `Duv ≈ ±0.001–0.002` across the full range.
- **App-Like Home Assistant Controls (Zero Hardcoded Defaults):**
  - Clean 2-tab Home Assistant UI (`color_interlock: true`): **Kelvin (`1700K–6500K`)** + **RGB Wheel**
  - **`Boot Mode`** selector persisted to flash: `Default State` / `Restore Last State` / `Start Off`
  - **`Save Current State as Default`** 1-click button (just like the Yeelight app!) + **`Saved Default`** diagnostic sensor
  - Instant power-on (`<0.2 s`, before Wi-Fi even connects) when toggling a physical wall switch
- **Encrypted ESPHome OTA (`ota: encryption:`):** Uses Noise encryption via your API key (no legacy plaintext OTA password warning) + automatic `GPIO4` LED driver shutdown 5s after turning off.
- **Single-File YAML:** Zero external components or custom C++ repos needed — paste directly into ESPHome Device Builder.

---

## Verified Hardware

| Field | Value |
|---|---|
| **Product** | Yeelight LED Bulb 1S (Color) — E27, 8.5 W, 800 lm |
| **Model / SKU** | `yeelink.light.color4` / `YLDP13YL` |
| **Stock Firmware Tested** | `2.1.7_0039` (`miio_ver 0.0.9`) |
| **Chip** | **ESP32-SOLO** (`ESP32 rev1.0`, **1 core**, 4 MB flash) |
| **OTA Slots** | Stock dual-OTA (`miio_fw1` / `miio_fw2`, 1920 KB each, no MD5) |
| **ESPHome Tested** | `2026.11.1` (ESP-IDF `5.5.6`) |

### Verified Pinout

| Pin | Polarity | Role |
|---|---|---|
| `GPIO4` | Normal (`HIGH` = ON) | LED driver power enable (`power_supply: led_power`, cuts off 5s after off) |
| `GPIO2` | Normal (`1000 Hz`) | Master constant-current dimming PWM (`CH4`) |
| `GPIO13` | Inverted (`1000 Hz`) | Red LED string (`CH0`, `HSTimer0`) |
| `GPIO14` | Inverted (`1000 Hz`) | Green LED string (`CH1`, `HSTimer0`) |
| `GPIO5` | Inverted (`1000 Hz`) | Blue LED string (`CH2`, `HSTimer0`) |
| `GPIO15` | Inverted (`1000 Hz`) | Native **4500 K** White LED string (`CH3`, `HSTimer0`) |

> Have a **different** Xiaomi / Yeelight ESP32 bulb? Read **[docs/adapting-other-xiaomi-bulbs.md](docs/adapting-other-xiaomi-bulbs.md)** before flashing!

---

## Repository Structure

```text
.
├── README.md                              # Complete step-by-step guide (English)
├── README.tr.md                           # Complete step-by-step guide (Turkish)
├── configs/
│   ├── yeelight-color4.yaml               # Final calibrated firmware (English HA UI)
│   ├── yeelight-color4-tr.yaml            # Final calibrated firmware (Turkish HA UI)
│   ├── yeelight-color4-probe.yaml         # Safe 5-channel initial transition / pin-probe firmware
│   └── secrets.yaml.example               # Template for Wi-Fi & encryption keys
├── docs/
│   ├── hardware-and-pwm-architecture.md   # Deep dive: ESP32-SOLO, hpoint TDM PWM, CIE 1931 data
│   └── adapting-other-xiaomi-bulbs.md     # How to port this workflow to other Xiaomi/Yeelight bulbs
└── tools/
    └── calibrate_cct.py                   # Smartphone CCT meter → K_warm / K_cool calculator
```

---

## Step-by-Step Zero-Soldering Migration Guide

> **Read the safety note first:** Network flashing overwrites only the inactive application OTA slot (`miio_fw1` or `miio_fw2`). The stock bootloader and partition table stay untouched. If an incompatible binary is flashed and fails to boot, recovery requires opening the bulb for UART flashing. Follow the **5 mandatory rules** below carefully — we verified every single one on a live `YLDP13YL`.

### Prerequisites
- Your Yeelight bulb connected to your 2.4 GHz Wi-Fi and linked to your Xiaomi / Mi Home account (needed once to trigger `miIO.ota` via Xiaomi Cloud relay — the firmware binary itself **never leaves your LAN**).
- A Linux/macOS/WSL machine on the same LAN as the bulb, with **Python 3** and **ESPHome** (or Docker: `ghcr.io/esphome/esphome:latest`).
- Clone [`syssi/esphome-yeelight-ceiling-light`](https://github.com/syssi/esphome-yeelight-ceiling-light) for its tested `miIO.ota` network flashing utilities (`cloud_fw_info.py`, `append_crc.py`, `ota_server.py`, `cloud_ota.py`):
  ```bash
  git clone https://github.com/syssi/esphome-yeelight-ceiling-light.git syssi-yeelight
  cd syssi-yeelight
  python3 -m venv venv && source venv/bin/activate
  pip install requests pycryptodome
  ```

---

### Step 1 — Back Up Stock Firmware & Confirm Device Info
Fetch your model's genuine stock firmware from Xiaomi Cloud (also confirms your device's exact model ID and gives you an offline recovery image):

```bash
python3 tools/cloud_fw_info.py --model yeelink.light.color4 --download
```

Verify the stock binary's 4-byte Xiaomi CRC trailer (proves the CRC algorithm matches your model):
```bash
python3 tools/append_crc.py --verify firmware/yeelink.light.color4-stock-2.1.7_0039.bin
# Expected output: VERIFIED
```

---

### Step 2 — Understand the 5 Mandatory Build & Transfer Requirements
Skipping any of these can cause either a rejected transfer or a silent boot loop:

1. **`CONFIG_FREERTOS_UNICORE: y`** — `YLDP13YL` contains a single-core **ESP32-SOLO** (`ESP32 rev1.0, 1 core`). A dual-core build will crash before Wi-Fi starts!
2. **`CONFIG_PARTITION_TABLE_MD5: n`** — Stock Xiaomi partition tables may omit the MD5 record; disabling this check prevents a fatal `load_partitions` assert on boot.
3. **`ignore_efuse_mac_crc: true` & `ignore_efuse_custom_mac: true`** — Tolerates Xiaomi's custom factory eFuse layout.
4. **4-Byte Xiaomi CRC-32 Trailer (`append_crc.py`)** — Plain ESPHome `.bin` files are rejected by `arch_ota_check_crc` (harmlessly retries 3× and stays on stock).
5. **HTTP/1.1 Server on Port 80 (`ota_server.py`)** — Xiaomi's `MIoT` downloader resets HTTP/1.0 connections (like Python's default `http.server`), and older `miio_ver` generations fail DNS if a `:port` is included in the URL.

All ESPHome YAML configs in `configs/` already include requirements 1–3.

---

### Step 3 — Build the Initial ESPHome Image
Copy [`configs/yeelight-color4.yaml`](configs/yeelight-color4.yaml) (or [`configs/yeelight-color4-probe.yaml`](configs/yeelight-color4-probe.yaml) if you want to inspect the chip/slots or probe a different model first) and `configs/secrets.yaml.example` → `secrets.yaml` with your real Wi-Fi & API key.

> **Important:** Make sure `wifi:` has your real `ssid:` and `password:` filled in (or keep the fallback AP enabled) before your first flash!

Compile using ESPHome (local or Docker):
```bash
docker run --rm -v "$(pwd):/config" ghcr.io/esphome/esphome:latest compile yeelight-color4.yaml
```

Double-check that both critical `sdkconfig` flags actually took effect before flashing:
```bash
grep -E "CONFIG_FREERTOS_UNICORE|CONFIG_PARTITION_TABLE_MD5" .esphome/build/yeelight-color4/sdkconfig.yeelight-color4
# Expected:
# CONFIG_FREERTOS_UNICORE=y
# # CONFIG_PARTITION_TABLE_MD5 is not set
```

Append Xiaomi's 4-byte CRC trailer to the compiled application binary (`yeelight-color4.bin`, **not** `.factory.bin`!):
```bash
python3 tools/append_crc.py \
  .esphome/build/yeelight-color4/.pioenvs/yeelight-color4/firmware.bin \
  firmware/yeelight-color4_crc.bin
```
*(In newer ESP-IDF ESPHome builds, the app image path is `.esphome/build/yeelight-color4/build/yeelight-color4.bin` — always verify it starts with `0xE9` and is ~850 KB – 1.2 MB, well under the 1920 KB slot limit!)*

---

### Step 4 — Serve Over HTTP/1.1 & Trigger `miIO.ota` Over LAN

1. Start the HTTP/1.1 server on port 80 (in terminal 1):
   ```bash
   sudo python3 tools/ota_server.py --port 80 --file firmware/yeelight-color4_crc.bin
   ```
   *(Make sure your firewall allows inbound TCP port 80 from the bulb's LAN IP!)*

2. Trigger the OTA via Xiaomi Cloud RPC relay (in terminal 2):
   ```bash
   python3 tools/cloud_ota.py \
     --did <YOUR_DEVICE_ID> \
     --url "http://<YOUR_LAN_IP>/yeelight-color4_crc.bin"
   ```
   *(Run `python3 tools/cloud_ota.py --list` first if you need to find your bulb's `did` and region.)*

3. Watch terminal 1 (`ota_server.py`):
   - **Success:** You will see **one** full `200 OK` GET from the bulb's IP, `miIO.get_ota_state` moves `idle → downloading → installed`, and ~10 seconds later the bulb reboots directly into **ESPHome**!
   - **Safe rejection:** Three full GETs followed by `idle` means the CRC trailer was missing/wrong — the bulb remains safely on stock firmware.

---

### Step 5 — Adopt Into Home Assistant & ESPHome Device Builder

1. Open `http://<bulb-ip>:8080` (or `http://yeelight-color4.local:8080`) to verify the ESPHome web UI is live.
2. In **Home Assistant** → **Settings → Devices & Services**, `Yeelight Color 1S` is auto-discovered via mDNS. Enter your `yeelight_api_key` from `secrets.yaml`.
3. Paste `configs/yeelight-color4.yaml` (or `configs/yeelight-color4-tr.yaml`) into your **ESPHome Device Builder** dashboard — all future updates happen wirelessly over encrypted ESPHome OTA in ~25 seconds!
4. Under the device's **Configuration** controls in Home Assistant:
   - Set **`Boot Mode`** (`Default State` / `Restore Last State` / `Start Off`).
   - Adjust the bulb to your favorite white temperature, RGB color, and brightness, then click **`Save Current State as Default`** — it persists immediately to ESP32 NVS flash and appears in **`Saved Default`**.

---

### Step 6 (Optional) — Calibrate Your Own Bulb's Kelvin Curve

LED batches vary slightly from bulb to bulb. If you want studio-level white balance on your specific unit:
1. Close curtains / turn off other lights in the room.
2. Install a smartphone CCT meter app (e.g. *White Balance Kelvin Meter CCT* on iOS).
3. **Do not point the camera directly at the bulb** — aim closely at a matte white A4 paper illuminated only by the bulb.
4. Measure your native white LED (`4500 K`), one warm mix, and one cool mix, then run:
   ```bash
   python3 tools/calibrate_cct.py --help
   ```
5. Update `X_W`, `K_warm`, and `K_cool` in `update_yeelight_hw` and OTA-flash!

See **[docs/hardware-and-pwm-architecture.md](docs/hardware-and-pwm-architecture.md)** for the complete technical breakdown and our measured CIE 1931 dataset.

---

## Credits & Acknowledgments

- **Network OTA Toolchain & Research:** Huge thanks to [`syssi/esphome-yeelight-ceiling-light`](https://github.com/syssi/esphome-yeelight-ceiling-light) (Apache 2.0) for discovering and documenting the `miIO.ota` LAN relay, Xiaomi's non-standard CRC-32 trailer, `CONFIG_PARTITION_TABLE_MD5: n`, and `ESP32-SOLO` unicore requirements.
- **Color Science:** Planckian locus polynomial approximation from Kang et al. (2002).

## License

This repository (guides, ESPHome configurations, and `tools/calibrate_cct.py`) is released under the **[MIT License](LICENSE)**.
