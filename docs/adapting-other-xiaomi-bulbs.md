# Adapting This Guide to Other Xiaomi / Yeelight ESP32 Bulbs

If you own a **similar Xiaomi or Yeelight bulb** (another `yeelink.light.color*`, `ct*`, `mono*`, `bslamp*`, or `ceiling*` model), you can follow the exact same zero-soldering workflow. Do **not** blindly flash `yeelight-color4.yaml` onto a different model — follow this 4-step adaptation checklist first.

---

## Step 1: Confirm Your Model Is ESP32-Based

The `miIO.ota` network flashing route works on **ESP32-based** Xiaomi/Yeelight devices running stock miIO firmware (typically `miio_ver 0.0.6` – `0.0.9`). It does **not** apply to:
- Older **ESP8266** bulbs (e.g. `yeelink.light.color1` / YLDP02YL) — those require UART or different tooling.
- Newer **Wi-Fi+BLE Mesh / Realtek / MediaTek / Bluetrum / ESP32-C3** revisions with signed/encrypted bootloaders.

### How to check safely before flashing anything
1. Use the tools in [`syssi/esphome-yeelight-ceiling-light`](https://github.com/syssi/esphome-yeelight-ceiling-light) (`tools/cloud_fw_info.py` or `docs/stock-firmware-catalogue.md`) to download your model's stock firmware `.bin` from Xiaomi Cloud.
2. Inspect the image header:
   ```bash
   python3 tools/parse_esp32_img.py firmware/<your-model>-stock.bin
   ```
   - Starts with `0xE9` (ESP-IDF app image magic), chip ID `ESP32`, and ends with a valid 4-byte Xiaomi CRC trailer (`python3 tools/append_crc.py --verify firmware/<your-model>-stock.bin` → `VERIFIED`).
   - If the stock image is encrypted or signed (Secure Boot), **stop** — do not flash unsigned ESPHome images over OTA.

---

## Step 2: Extract Candidate GPIOs & Polarity From Your Stock Binary

Before flashing anything, inspect the stock `.bin` for strings and LEDC initialization patterns:

```bash
strings firmware/<your-model>-stock.bin | grep -iE "gpio|ledc|yglc|shutdown|pwm" | head -n 40
```

Look for:
- **`yglc_circuit_shutdown_timer_cb`** → confirms a power-enable pin (like `GPIO4` on `color4`).
- **4 or 5 LEDC channels** → typical Yeelight ESP32 bulbs either use:
  - **5-channel Master + RGBW** (like `color4` / Color 1S: `GPIO2` master + 4 inverted `R/G/B/W` MOSFETs + `GPIO4` power enable), OR
  - **4-channel direct RGBW / 5-channel RGBWW** (independent LEDC channels, normal polarity, no shared master pin), OR
  - **2-channel CW/WW** (for tunable white bulbs like `ct2` / `mono*` / ceiling lights).

---

## Step 3: Flash `yeelight-color4-probe.yaml` First (Never Skip This!)

1. Edit [`configs/yeelight-color4-probe.yaml`](../configs/yeelight-color4-probe.yaml) with your candidate GPIOs and **keep all safety flags enabled**:
   ```yaml
   esp32:
     framework:
       type: esp-idf
       sdkconfig_options:
         CONFIG_FREERTOS_UNICORE: y
         CONFIG_PARTITION_TABLE_MD5: n
       advanced:
         ignore_efuse_mac_crc: true
         ignore_efuse_custom_mac: true
   ```
2. Optionally include `flash_probe.yaml` (from `syssi/esphome-yeelight-ceiling-light`) so you can verify:
   - Exact chip revision & core count (`1 core` vs `2 cores`)
   - Exact partition table (`miio_fw1` / `miio_fw2`)
   - Optional network dump of your exact factory firmware slot before your second flash!
3. Append the 4-byte Xiaomi CRC trailer, serve over HTTP/1.1 on port 80, and trigger `miIO.ota`.
4. Open `http://<bulb-ip>:8080` and test each slider at **~20% one at a time**:
   - **If all channels OFF (`0`) turns the bulb ON white, and `255` turns them OFF:** your color pins are **`inverted: true`** (just like `color4`!).
   - **If one channel (`CH4`) dims the entire bulb smoothly down to `1/255`:** that's your **master constant-current dimming pin** — use our `hpoint` time-division architecture (`configs/yeelight-color4.yaml`)!
   - **If each channel lights up independently at normal polarity:** you can use standard ESPHome `rgbww` / `rgbw` / `cwww` directly without the `hpoint` master script.

---

## Step 4: Calibrate Your Bulb's White LED & Kelvin Curve

Different Yeelight revisions use different native white LEDs (some use **2700 K** warm white, some like Color 1S use **4500 K** neutral white, and some have dual **CW + WW** white strings).

1. Turn on **100% pure native White** (RGB = 0) in a dark room and measure its **Kelvin** and **CIE 1931 `(x, y)`** off a white A4 paper using a smartphone CCT meter app.
2. Measure one mixed warm point and one mixed cool point.
3. Run our helper script:
   ```bash
   python3 tools/calibrate_cct.py \
     --native-k 4500 --native-xy 0.361 0.363 \
     --warm-dw 0.178 --warm-xy 0.411 0.398 \
     --cool-dw 0.701 --cool-xy 0.347 0.342
   ```
4. Plug the printed `X_W`, `K_warm`, and `K_cool` values into `update_yeelight_hw`, OTA-flash from ESPHome, and enjoy studio-accurate, zero-flicker lighting!
