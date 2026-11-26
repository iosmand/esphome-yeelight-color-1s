# Yeelight Color 1S (`YLDP13YL` / `yeelink.light.color4`) → ESPHome Rehberi

**[English](README.md)** | **Türkçe**

**Yeelight LED Bulb 1S (Color)** (`YLDP13YL` / `yeelink.light.color4`) — ve aynı ailedeki benzer ESP32 tabanlı Xiaomi / Yeelight akıllı ampulleri — **ampulü hiç açmadan, lehim yapmadan** Xiaomi Cloud'dan kurtarıp **%100 yerel ESPHome + Home Assistant** kontrolüne taşımak için adım adım rehber ve kalibreli hazır yazılım.

---

## Neden Stok Firmware Yerine Bu ESPHome Yazılımı?

- **Lehimsiz / Ampulü Açmadan Geçiş:** Xiaomi'nin kendi `miIO.ota` güncelleme mekanizmasını yerel ağdaki (LAN) HTTP/1.1 sunucusuna yönlendirerek plastik difüzörü hiç sökmeden geçiş yapılır.
- **%0.4 (`1/255`) Gece Lambası Tabanında Sıfır Titreme:** Orijinal Yeelight firmware'inde parlaklık çok kısıldığında titreme ve renk kayması yaşanır. Bu yazılımda genel parlaklık doğrudan analog filtreli ana akım sürücü pininden (`GPIO2`) kısıldığı için en dip seviyede (`%0.4`) bile titremesiz ve doğru renk elde edilir.
- **Donanımsal `hpoint` Faz Kaydırmalı Zaman Paylaşımı (`HSTimer0`):** Standart ESPHome `ledc` PWM'i tüm kanalları aynı anda (`hpoint=0`) açtığı için tek sabit-akım sürücü hattında hem ölü-zaman titremesine hem de düşük voltajlı (`Vf`) Kırmızı/Beyaz LED'lerin Yeşil LED'in akımını çalmasına yol açar. `CH0..CH3` kanallarını ortak `HSTimer0` sayacına kilitleyip arka arkaya çakışmasız zaman dilimlerine bölerek hem titremeyi sıfırladık hem de gerçek doğrusal renk karışımını açtık.
- **CIE 1931 Planckian Kalibrasyonu (`1700 K – 6500 K`):** Karanlık odada iPhone 14 Pro Max CCT ölçer ile ölçülen gerçek **`4500 K` (`Duv = 0.000`)** natif beyaz LED ve Beyaz/RGB ışık gücü oranları (`K_warm = 12.0`, `K_cool = 5.10`) kullanılarak tüm Kelvin bandı `Duv ≈ ±0.001–0.002` hassasiyetle kalibre edildi.
- **Uygulama Gibi Home Assistant Kontrolleri (Hiçbir Şey Hardcoded Değil):**
  - Temiz 2 sekmeli HA arayüzü (`color_interlock: true`): **Kelvin (`1700K–6500K`)** + **RGB Renk Tekerleği**
  - Kalıcı **`Açılış Modu`** seçimi: `Varsayılan Ayar` / `Son Durumu Hatırla` / `Kapalı Başla`
  - Tek tıkla **`Mevcut Ayarı Varsayılan Yap`** butonu (Yeelight uygulamasındaki gibi!) + **`Kayıtlı Varsayılan`** sensörü
  - Duvar anahtarından açıldığında Wi-Fi bağlantısını bile beklemeden `<0.2 sn` içinde doğrudan varsayılan ayarda yanma
- **Şifreli ESPHome OTA (`ota: encryption:`):** API anahtarı üzerinden Noise şifreli OTA + ampul kapandıktan 5 saniye sonra `GPIO4` ile LED sürücü devresinin gücünü otomatik kesme.
- **Tek Dosya YAML:** Harici bileşen/paket bağımlılığı yok — doğrudan ESPHome Device Builder'a yapıştırıp kullanabilirsiniz.

---

## Doğrulanmış Donanım Bilgileri

| Özellik | Değer |
|---|---|
| **Ürün** | Yeelight LED Bulb 1S (Color) — E27, 8.5 W, 800 lm |
| **Model / SKU** | `yeelink.light.color4` / `YLDP13YL` |
| **Test Edilen Stok Firmware** | `2.1.7_0039` (`miio_ver 0.0.9`) |
| **Çip** | **ESP32-SOLO** (`ESP32 rev1.0`, **tek çekirdek**, 4 MB flash) |
| **OTA Slotları** | Stok çift-slot (`miio_fw1` / `miio_fw2`, her biri 1920 KB, MD5'siz tablo) |
| **Test Edilen ESPHome** | `2026.11.1` (ESP-IDF `5.5.6`) |

### Doğrulanmış Pin Haritası

| Pin | Polarite | Görev |
|---|---|---|
| `GPIO4` | Normal (`HIGH` = Açık) | LED sürücü güç enable (`power_supply: led_power`, kapandıktan 5 sn sonra keser) |
| `GPIO2` | Normal (`1000 Hz`) | Ana sabit-akım sürücü parlaklık PWM'i (`CH4`) |
| `GPIO13` | Ters (`inverted: true`, `1000 Hz`) | Kırmızı LED (`CH0`, `HSTimer0`) |
| `GPIO14` | Ters (`inverted: true`, `1000 Hz`) | Yeşil LED (`CH1`, `HSTimer0`) |
| `GPIO5` | Ters (`inverted: true`, `1000 Hz`) | Mavi LED (`CH2`, `HSTimer0`) |
| `GPIO15` | Ters (`inverted: true`, `1000 Hz`) | Saf natif **4500 K** Beyaz LED (`CH3`, `HSTimer0`) |

> Elinizde **benzer ama farklı kodlu** bir Xiaomi / Yeelight ESP32 ampul varsa, yükleme yapmadan önce mutlaka **[docs/adapting-other-xiaomi-bulbs.md](docs/adapting-other-xiaomi-bulbs.md)** rehberini okuyun!

---

## Adım Adım Lehimsiz Geçiş Rehberi

> **Önemli güvenlik notu:** Ağ üzerinden yapılan OTA yalnızca pasif uygulama slotuna (`miio_fw1` veya `miio_fw2`) yazar; stok bootloader ve partition tablosu değişmez. Ancak uyumsuz bir imaj yüklenip cihaz boot edemezse kurtarma için ampulü açıp UART bağlamanız gerekir. Aşağıdaki **5 zorunlu kurala** birebir uyun — tamamı canlı `YLDP13YL` üzerinde doğrulandı.

### Ön Gereksinimler
- Ampulünüz 2.4 GHz Wi-Fi ağınıza ve Xiaomi / Mi Home hesabınıza bağlı olmalı *(sadece tek seferlik `miIO.ota` komutunu tetiklemek için; firmware dosyasının kendisi **asla yerel ağınızdan dışarı çıkmaz**)*.
- Aynı yerel ağda **Python 3** ve **ESPHome** (veya Docker: `ghcr.io/esphome/esphome:latest`) yüklü bir Linux/macOS/WSL bilgisayar.
- Test edilmiş ağ OTA araçları (`cloud_fw_info.py`, `append_crc.py`, `ota_server.py`, `cloud_ota.py`) için [`syssi/esphome-yeelight-ceiling-light`](https://github.com/syssi/esphome-yeelight-ceiling-light) reposunu klonlayın:
  ```bash
  git clone https://github.com/syssi/esphome-yeelight-ceiling-light.git syssi-yeelight
  cd syssi-yeelight
  python3 -m venv venv && source venv/bin/activate
  pip install requests pycryptodome
  ```

---

### Adım 1 — Stok Firmware'i Yedekleyin ve Modeli Doğrulayın
Xiaomi Cloud üzerinden modelinizin orijinal stok firmware dosyasını indirin (hem model kodunu doğrular hem de geri dönüş yedeğiniz olur):

```bash
python3 tools/cloud_fw_info.py --model yeelink.light.color4 --download
```

Stok imajın sonundaki 4 byte'lık Xiaomi CRC kodunu doğrulayın:
```bash
python3 tools/append_crc.py --verify firmware/yeelink.light.color4-stock-2.1.7_0039.bin
# Beklenen çıktı: VERIFIED
```

---

### Adım 2 — Sessiz Brick'i Önleyen 5 Kritik Kural
1. **`CONFIG_FREERTOS_UNICORE: y`** — `YLDP13YL` içinde tek çekirdekli **ESP32-SOLO** bulunur. Çift çekirdekli derlenen imaj Wi-Fi bile açılmadan çöker!
2. **`CONFIG_PARTITION_TABLE_MD5: n`** — Eski Xiaomi partition tablolarında MD5 kaydı yoktur; bu ayar kapatılmazsa boot sırasında ölümcül assert oluşur.
3. **`ignore_efuse_mac_crc: true` ve `ignore_efuse_custom_mac: true`** — Xiaomi fabrika eFuse MAC yapısını sorunsuz kabul eder.
4. **4-Byte Xiaomi CRC-32 Eki (`append_crc.py`)** — Standart ESPHome `.bin` dosyası ek olmadan stok `arch_ota_check_crc` kontrolünden geçemez (zararsız biçimde 3 kez deneyip stokta kalır).
5. **Port 80 Üzerinde HTTP/1.1 Sunucusu (`ota_server.py`)** — Xiaomi `MIoT` indiricisi HTTP/1.0 sunucularda bağlantıyı keser; ayrıca bazı firmware nesilleri URL'de `:port` varsa DNS hatası verir.

Bu repodaki `configs/` dosyalarının tamamında 1–3. kurallar hazırdır.

---

### Adım 3 — İlk ESPHome İmajını Derleyin
[`configs/yeelight-color4-tr.yaml`](configs/yeelight-color4-tr.yaml) (Türkçe HA arayüzü) veya [`configs/yeelight-color4.yaml`](configs/yeelight-color4.yaml) (İngilizce HA arayüzü) dosyasını alın *(farklı bir model deniyorsanız önce [`configs/yeelight-color4-probe.yaml`](configs/yeelight-color4-probe.yaml) ile başlayın)*.

`configs/secrets.yaml.example` dosyasını `secrets.yaml` olarak kopyalayıp kendi Wi-Fi ve 32-byte base64 API anahtarınızı (`openssl rand -base64 32`) yazın.

ESPHome ile derleyin:
```bash
docker run --rm -v "$(pwd):/config" ghcr.io/esphome/esphome:latest compile yeelight-color4-tr.yaml
```

Yüklemeden önce 2 kritik bayrağın gerçekten uygulandığını doğrulayın:
```bash
grep -E "CONFIG_FREERTOS_UNICORE|CONFIG_PARTITION_TABLE_MD5" .esphome/build/yeelight-color4/sdkconfig.yeelight-color4
# Beklenen çıktı:
# CONFIG_FREERTOS_UNICORE=y
# # CONFIG_PARTITION_TABLE_MD5 is not set
```

Derlenen uygulama dosyasına (`.factory.bin` **değil**, uygulama `.bin` dosyasına!) Xiaomi 4-byte CRC ekini ekleyin:
```bash
python3 tools/append_crc.py \
  .esphome/build/yeelight-color4/build/yeelight-color4.bin \
  firmware/yeelight-color4_crc.bin
```

---

### Adım 4 — Yerel HTTP/1.1 Sunucusu ve `miIO.ota` ile Kablosuz Yükleme

1. 1. terminalde yerel HTTP/1.1 sunucusunu 80 portunda başlatın *(güvenlik duvarında 80 portunun yerel ağa açık olduğundan emin olun)*:
   ```bash
   sudo python3 tools/ota_server.py --port 80 --file firmware/yeelight-color4_crc.bin
   ```

2. 2. terminalde Xiaomi Cloud RPC üzerinden yerel URL'yi ampule iletin:
   ```bash
   python3 tools/cloud_ota.py \
     --did <CIHAZ_DID_NUMARANIZ> \
     --url "http://<BILGISAYAR_YEREL_IP>/yeelight-color4_crc.bin"
   ```
   *(Cihaz `did` numarasını bilmiyorsanız önce `python3 tools/cloud_ota.py --list` çalıştırın.)*

3. 1. terminaldeki sunucu loglarını izleyin:
   - **Başarılı geçiş:** Ampul IP'sinden **tek seferlik** tam boyutlu `200 OK` GET gelir, durum `idle → downloading → installed` olur ve ~10 saniye içinde ampul **ESPHome** ile açılır!
   - **Zararsız red:** 3 kez tam indirme yapıp `idle`'a dönüyorsa CRC eki eksiktir — ampul stok yazılımda sağlam kalır.

---

### Adım 5 — Home Assistant ve ESPHome Device Builder'a Ekleme

1. `http://<ampul-ip>:8080` (veya `http://yeelight-color4.local:8080`) adresinden ESPHome web arayüzünün açıldığını doğrulayın.
2. **Home Assistant → Ayarlar → Cihazlar ve Hizmetler** altında `Yeelight Color 1S` otomatik keşfedilir; `secrets.yaml` içindeki `yeelight_api_key` değerini girerek ekleyin.
3. YAML dosyanızı **ESPHome Device Builder** paneline ekledikten sonra bundan sonraki tüm güncellemeler doğrudan şifreli ESPHome OTA üzerinden ~25 saniyede yapılır.
4. Home Assistant'ta cihazın **Yapılandırma** bölümünden:
   - **`Açılış Modu`** seçin (`Varsayılan Ayar` / `Son Durumu Hatırla` / `Kapalı Başla`).
   - Ampulü sevdiğiniz Kelvin / renk / parlaklığa getirip **`Mevcut Ayarı Varsayılan Yap`** butonuna tek tıkla basın — kalıcı flash belleğe kaydedilir ve **`Kayıtlı Varsayılan`** sensöründe anında görünür.

---

### Adım 6 (İsteğe Bağlı) — Kendi Ampulünüz İçin İnce Kelvin Kalibrasyonu

LED üretim serileri arasında küçük farklar olabilir. Kendi ampulünüzü stüdyo hassasiyetinde kalibre etmek isterseniz:
1. Perdeleri kapatıp odadaki diğer ışıkları söndürün.
2. Telefona bir Kelvin ölçer uygulaması kurun *(ör. iOS'ta White Balance Kelvin Meter CCT)*.
3. **Kamerayı doğrudan ampule tutmayın** — ampulün aydınlattığı düz beyaz bir A4 kağıda yakından tutup ölçün.
4. Ölçtüğünüz değerleri [`tools/calibrate_cct.py`](tools/calibrate_cct.py) script'ine vererek kendi `X_W`, `K_warm`, `K_cool` katsayılarınızı hesaplayıp `update_yeelight_hw` içine yazabilirsiniz.

Teknik detaylar, `hpoint` zaman paylaşımı mimarisi ve tüm CIE 1931 ölçüm tablomuz için: **[docs/hardware-and-pwm-architecture.md](docs/hardware-and-pwm-architecture.md)**.

---

## Teşekkür & Kaynakça

- **Ağ Üzerinden OTA Araçları ve Araştırma:** `miIO.ota` LAN aktarımını, Xiaomi CRC-32 algoritmasını, `CONFIG_PARTITION_TABLE_MD5: n` ve `ESP32-SOLO` tek çekirdek gereksinimlerini belgeleyen [`syssi/esphome-yeelight-ceiling-light`](https://github.com/syssi/esphome-yeelight-ceiling-light) projesine (Apache 2.0) çok teşekkürler.
- **Renk Bilimi:** Kang et al. (2002) Planckian locus polinom yaklaşımı.

## Lisans

Bu repodaki tüm rehberler, ESPHome yapılandırmaları ve `tools/calibrate_cct.py` **[MIT Lisansı](LICENSE)** ile paylaşılmıştır.
