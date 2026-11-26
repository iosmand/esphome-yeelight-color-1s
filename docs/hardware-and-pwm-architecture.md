# Hardware Reverse Engineering, `hpoint` Phase-Shifted PWM & CIE 1931 Calibration

This document records the hardware architecture and empirical findings discovered while migrating the **Yeelight LED Bulb 1S (Color)** (`YLDP13YL` / `yeelink.light.color4`, stock firmware `2.1.7_0039`) to ESPHome without opening the bulb.

---

## 1. Silicon & Flash Partition Layout

Probing the live chip via ESPHome (`debug:` + `flash_probe`) confirmed:

| Property | Value | Why It Matters |
|---|---|---|
| **MCU** | `ESP32 rev1.0, 1 core(s)` (**ESP32-SOLO**) | Standard dual-core ESPHome builds panic on startup trying to boot Core 1. **`CONFIG_FREERTOS_UNICORE: y` is mandatory.** |
| **Partition Table** | Stock Xiaomi legacy table (`miio_fw1` / `miio_fw2`, 1920 KB each, **no MD5 record**) | ESP-IDF defaults to `CONFIG_PARTITION_TABLE_MD5: y`, causing a silent boot loop before Wi-Fi/safe-mode. **`CONFIG_PARTITION_TABLE_MD5: n` is mandatory.** |
| **eFuse MAC** | Custom Xiaomi factory MAC | Set `ignore_efuse_mac_crc: true` and `ignore_efuse_custom_mac: true` so ESP-IDF doesn't abort on custom eFuse bits. |
| **OTA Mechanism** | Dual-slot (`miio_fw1` & `miio_fw2`) | First OTA flash installs ESPHome into the inactive slot while stock remains untouched in the other slot (until your second OTA flash). |

---

## 2. GPIO & LED Driver Topology

Extracted from stock firmware `2.1.7_0039` (`yglc_circuit_shutdown_timer_cb` and 5-channel LEDC config with polarity flags `1, 1, 1, 1, 0`) and verified live on hardware:

| Function | GPIO | LEDC Channel | Polarity | Frequency | Role |
|---|---|---|---|---|---|
| **Driver Power Enable** | `GPIO4` | — | Normal (`HIGH` = ON) | DC | Cuts power to the LED driver circuit 5s after the bulb turns off (`power_supply: led_power`). |
| **Master Current Dimming** | `GPIO2` | `CH4` (Timer 2) | Normal (`inverted: false`) | 1000 Hz | Drives the RC-filtered analog dimming reference (`ADIM`) of the shared constant-current LED driver. Verified flicker-free down to `1/255` (**0.4%** moonlight floor!). |
| **Red String** | `GPIO13` | `CH0` (`HSTimer0`) | Inverted (`inverted: true`) | 1000 Hz | Active-LOW MOSFET switch for the Red LED string (~2.1 V/LED). |
| **Green String** | `GPIO14` | `CH1` (`HSTimer0`) | Inverted (`inverted: true`) | 1000 Hz | Active-LOW MOSFET switch for the Green LED string (~3.2 V/LED). |
| **Blue String** | `GPIO5` | `CH2` (`HSTimer0`) | Inverted (`inverted: true`) | 1000 Hz | Active-LOW MOSFET switch for the Blue LED string (~3.0 V/LED). |
| **Native White String** | `GPIO15` | `CH3` (`HSTimer0`) | Inverted (`inverted: true`) | 1000 Hz | Active-LOW MOSFET switch for the native **4500 K** neutral-white LED string (~2.9 V/LED, `Duv = 0.000`). |

---

## 3. Why Standard PWM Flickers & Starves Green — And How `hpoint` Fixes Both

The Yeelight Color 1S does **not** have four independent constant-current drivers. Instead, it uses **one shared constant-current LED driver** (controlled by `GPIO2`) feeding all four LED strings (`R, G, B, W`), each switched by an active-LOW MOSFET (`GPIO13/14/5/15`).

### Problem with Default ESPHome LEDC (`hpoint = 0`)
When `R`, `G`, `B`, `W` all run with default `hpoint = 0` on separate timers:
1. **Dead-time flicker:** If you drive a mixed color like `W=37%, G=18%, B=45%`, all three channels turn ON simultaneously at the same phase of the 1 ms cycle, leaving **55% of every cycle completely open-circuit**. The constant-current driver spikes into OVP during the dead time, producing visible shimmer/flicker.
2. **Driver overload when sum > 100%:** If multiple channels run at high duty simultaneously (e.g. `R+G+B+W = 400%` on an uninitialized `rgbww` boot), the 8.5 W power supply trips into irregular brownout flicker.
3. **Forward-voltage (`Vf`) current hogging:** When Red (~2.1 V/LED) or White (~2.9 V/LED) and Green (~3.2 V/LED) are turned on **at the same microsecond** across a shared constant-current bus, the lower-`Vf` LED steals almost all the current — **starving Green completely**! In our early `hpoint=0` measurements, Green contributed nearly zero light (`M/G = -0.027` at 1700K, `-0.019` at 6500K).

### Solution: Non-Overlapping `hpoint` Time-Division Multiplexing on Shared `HSTimer0`
Interestingly, the stock Yeelight binary imports `ledc_set_duty_with_hpoint` for this exact reason. In ESPHome:

1. **Normalize color channels to sum to `1.000`** (`rn + gn + bn + wn == 1.000`), and control overall brightness strictly via `GPIO2` (`hw_master`).
2. **Lock all 4 color channels (`CH0..CH3`) to the same 16-bit `HSTimer0` counter** on boot (ESP32 `DR_REG_LEDC_BASE = 0x3ff59000`):
   ```cpp
   *reinterpret_cast<volatile uint32_t *>(0x3ff59028) &= ~0x3u;  // HSCH2 (Blue)  -> HSTimer0
   *reinterpret_cast<volatile uint32_t *>(0x3ff5903C) &= ~0x3u;  // HSCH3 (White) -> HSTimer0
   ```
3. **Pack the 4 active-LOW windows back-to-back across the 1 ms period:**
   ```
   |<-------- 1.000 ms (65536 ticks on HSTimer0) -------->|
   [  Red  ][  Green  ][  Blue  ][         White         ]
   0       rn       rn+gn    rn+gn+bn                   1.0
   ```
   Because ESPHome's `LEDCOutput` implements `inverted: true` as software inversion (`duty_high = 1 - level`), the pin goes HIGH (OFF) at `hpoint` and LOW (ON) at `(hpoint + 1 - level) % 1`. Setting `phase_angle = end * 360°` places each channel's active-LOW pulse cleanly in `[end - level, end)`.

**Result:**
- At every microsecond of the 1 ms cycle, **exact 1 LED string** is connected to the constant-current driver.
- **0% overlap** → Red/White can never steal current from Green!
- **0% dead time** → Constant-current bus stays rock-steady with **zero flicker** across every color and Kelvin!
- **100% linear CIE 1931 color mixing!**

---

## 4. Empirical CIE 1931 Calibration Measurements

Measured in a dark room (curtains closed at night, zero ambient light) using an iPhone 14 Pro Max running *White Balance Kelvin Meter CCT* aimed closely at a matte white A4 sheet illuminated only by the bulb:

| Test Point | Hardware Mix (`hpoint` non-overlapping) | Measured Kelvin | M/G (`Duv`) | Measured CIE 1931 `(x, y)` | Flicker |
|---|---|---|---|---|---|
| **Native White (`GPIO15`)** | `W=100%` | **4500 K** | **0.000** | `(0.361, 0.363)` | None |
| **Warm Pre-Cal** | `W=55.6%, R=34.6%, G=9.8%` | 3850 K | -0.007 | `(0.384, 0.363)` | None |
| **Cool Pre-Cal** | `W=70.1%, G=11.0%, B=18.9%` | 4950 K | -0.006 | `(0.347, 0.342)` | None |
| **Mid-Warm Cal Check** | `W=17.8%, R=49.3%, G=32.9%` | 3400 K | **+0.002** | `(0.411, 0.398)` | None |
| **6500K Cal Check** | `W=37.2%, G=30.1%, B=32.7%` | **6700 K** | **-0.002** | `(0.311, 0.317)` | None |
| **Final 4500K Default** | `W=100%` | **4500 K** | **+0.001** | `(0.361, 0.367)` | None |

### Key Optical Finding
The native 4500 K white LED string is dramatically higher in luminous efficacy than the RGB LED strings:
- **`K_warm ≈ 12.0`** (White vs balanced `R+G` warm amber)
- **`K_cool ≈ 5.10`** (White vs balanced `G+B` cool cyan-blue)

Converting optical light mix fraction `a` (computed directly from the Kang et al. 2002 Planckian locus `x(T)`) to hardware PWM duty fraction `d_rgb` via:

```
d_rgb = (K * a) / (1 + (K - 1) * a)
d_w   = 1 - d_rgb
```

produces accurate Kelvin tracking from `1700 K` to `6500 K` with `Duv ≈ ±0.001–0.002` — without needing any lookup table or external library.
