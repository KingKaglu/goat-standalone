# Installing Aeon · Aeon-ის დაყენება

[English](#english) · [ქართული](#ქართული)

---

## English

Aeon is a desktop voice assistant for **Windows 10/11 (64-bit)** and **Linux (x86-64)**.
It runs on **your own Anthropic API key** — you do not need Python, Claude Code or a
Claude.ai subscription.

### What you need
- A microphone and speakers (or a headset). Typing works without them.
- An internet connection.
- An **Anthropic API key** — the setup wizard shows you how to get one, step by step.
  Using Aeon costs money on that key (usually a few dollars a month). **Set a monthly spend
  limit** in the Anthropic Console (Settings → Limits) before you start.
- About 1.5 GB of disk space (the app, plus ~210 MB of speech models downloaded on first run).

### Windows
1. Download `AeonSetup-<version>.exe`.
2. Run it. Windows SmartScreen may say "Windows protected your PC" because the installer
   is not code-signed yet: click **More info → Run anyway**.
3. By default Aeon installs for your user only (no admin rights). Choose
   "Install for all users" if you want the optional firewall rule for the phone app.
4. Aeon starts and opens the **setup wizard**.

Your settings, memory and logs live in `%APPDATA%\Aeon`. Your API key lives in
**Windows Credential Manager**.

**Uninstall:** Settings → Apps → Aeon → Uninstall. You'll be asked whether to also delete
your settings, memory and saved keys. Choose **No** to keep them for a later reinstall.

### Linux
Pick one:

- **AppImage** (any modern distribution):
  ```bash
  chmod +x Aeon-<version>-x86_64.AppImage
  ./Aeon-<version>-x86_64.AppImage
  ```
  If it says FUSE is missing: `sudo apt install libfuse2` (Ubuntu/Debian), or run it with
  `APPIMAGE_EXTRACT_AND_RUN=1 ./Aeon-...AppImage`.
- **.deb** (Ubuntu 24.04+, Debian 13+):
  ```bash
  sudo apt install ./aeon_<version>_amd64.deb
  aeon
  ```
  Aeon appears in your applications menu.

Your settings live in `~/.local/share/aeon`. Your API key lives in the **Secret Service**
(GNOME Keyring / KWallet). If no keyring is running, Aeon stores the key in an encrypted
file in its data folder and shows a warning.

Recommended extras (the .deb pulls most of these in):
`sudo apt install gnome-keyring tesseract-ocr pulseaudio-utils playerctl libnotify-bin`.
For screen control on Wayland: `ydotool`. On X11: `xdotool`.

**Phone on Linux:** allow the phone port once: `sudo ufw allow 8797/tcp`.

**Uninstall:** `sudo apt remove aeon` (or delete the AppImage). Your data is kept. To delete
it as well, run `aeon --delete-my-data` first (AppImage: `./Aeon-...AppImage --delete-my-data`).

### First run
The wizard walks you through:
1. What Aeon is and what an API key is.
2. Getting a key at <https://console.anthropic.com/settings/keys>, adding a little credit,
   and setting a spend limit.
3. Pasting the key. Aeon tests it with one tiny Claude Haiku call (a tiny fraction of a cent)
   and explains any problem in plain words.
4. A microphone, voice and language test (English or Georgian).
5. A short tour: talking vs typing, what Aeon can do, what it always asks first.

Then Aeon downloads its offline speech models (~210 MB, with progress and checksum check).

### Optional keys
Settings (the **?** button or F1) → **API keys** has optional slots:
- **Google Gemini** — a faster talking voice and better Georgian listening.
- **ElevenLabs**, **Gladia** — alternative voices / speech recognition.
Aeon works without any of them. Keys are shown as the last 4 characters only.

### Command line (support and testing)
| Command | What it does |
|---|---|
| `aeon --version` | prints the version |
| `aeon --self-test` | headless checks; add `--out file.txt` on Windows |
| `aeon --voice-check` | offline voice test: models, Piper voice, speech recognition |
| `aeon --check-key` | tests a key read from standard input; prints only the verdict |
| `aeon --delete-my-data` | removes your Aeon data folder and saved keys (asks first) |

### Building from source
See [`docs/BUILDING.md`](docs/BUILDING.md).

---

## ქართული

Aeon არის ხმოვანი ასისტენტი **Windows 10/11 (64-ბიტიანი)** და **Linux (x86-64)**
კომპიუტერებისთვის. ის მუშაობს **თქვენი საკუთარი Anthropic API გასაღებით** — Python,
Claude Code ან Claude.ai-ის გამოწერა საჭირო არ არის.

### რა გჭირდებათ
- მიკროფონი და დინამიკები (ან ყურსასმენი). წერით მათ გარეშეც მუშაობს.
- ინტერნეტი.
- **Anthropic API გასაღები** — დაყენების ოსტატი ნაბიჯ-ნაბიჯ გაჩვენებთ, როგორ მიიღოთ.
  Aeon-ის გამოყენება ამ გასაღებზე ფასიანია (ჩვეულებრივ რამდენიმე დოლარი თვეში).
  დაწყებამდე Anthropic Console-ში **დააყენეთ თვიური ხარჯის ლიმიტი** (Settings → Limits).
- დაახლოებით 1.5 GB ადგილი დისკზე (აპი + პირველ გაშვებაზე ჩამოტვირთული ~210 MB
  მეტყველების მოდელები).

### Windows
1. ჩამოტვირთეთ `AeonSetup-<ვერსია>.exe`.
2. გაუშვით. SmartScreen-მა შეიძლება თქვას „Windows protected your PC“, რადგან
   ინსტალერი ჯერ ხელმოწერილი არ არის: დააჭირეთ **More info → Run anyway**.
3. ნაგულისხმევად Aeon მხოლოდ თქვენი მომხმარებლისთვის დგება (ადმინის უფლების გარეშე).
   ტელეფონის აპისთვის firewall-ის წესი თუ გინდათ, აირჩიეთ „Install for all users“.
4. Aeon ჩაირთვება და **დაყენების ოსტატს** გახსნის.

პარამეტრები, მეხსიერება და ჟურნალები ინახება `%APPDATA%\Aeon`-ში, API გასაღები —
**Windows Credential Manager**-ში.

**წაშლა:** Settings → Apps → Aeon → Uninstall. გკითხავთ, წაშალოს თუ არა პარამეტრები,
მეხსიერება და გასაღებებიც. აირჩიეთ **არა**, თუ ხელახლა დაყენებისთვის გინდათ შენახვა.

### Linux
აირჩიეთ ერთი:

- **AppImage** (ნებისმიერი თანამედროვე დისტრიბუცია):
  ```bash
  chmod +x Aeon-<ვერსია>-x86_64.AppImage
  ./Aeon-<ვერსია>-x86_64.AppImage
  ```
  თუ FUSE აკლია: `sudo apt install libfuse2`, ან გაუშვით
  `APPIMAGE_EXTRACT_AND_RUN=1 ./Aeon-...AppImage`.
- **.deb** (Ubuntu 24.04+, Debian 13+):
  ```bash
  sudo apt install ./aeon_<ვერსია>_amd64.deb
  aeon
  ```

პარამეტრები ინახება `~/.local/share/aeon`-ში, გასაღები — **Secret Service**-ში
(GNOME Keyring / KWallet). თუ keyring არ მუშაობს, Aeon გასაღებს დაშიფრულ ფაილში
ინახავს და გაფრთხილებას გაჩვენებთ.

რეკომენდებული დამატებები:
`sudo apt install gnome-keyring tesseract-ocr pulseaudio-utils playerctl libnotify-bin`.

**ტელეფონი Linux-ზე:** ერთხელ გახსენით პორტი: `sudo ufw allow 8797/tcp`.

**წაშლა:** `sudo apt remove aeon` (ან წაშალეთ AppImage). მონაცემები რჩება. მათ
წასაშლელად ჯერ გაუშვით `aeon --delete-my-data`.

### პირველი გაშვება
ოსტატი გაგიძღვებათ:
1. რა არის Aeon და რა არის API გასაღები.
2. გასაღების მიღება: <https://console.anthropic.com/settings/keys>, მცირე კრედიტის
   დამატება და ხარჯის ლიმიტის დაყენება.
3. გასაღების ჩასმა. Aeon ამოწმებს მას ერთი პაწაწინა Claude Haiku მოთხოვნით
   (ცენტის მცირე ნაწილი) და ნებისმიერ პრობლემას მარტივად აგიხსნით.
4. მიკროფონის, ხმისა და ენის შემოწმება (ინგლისური ან ქართული).
5. მოკლე ტური: ლაპარაკი თუ წერა, რა შეუძლია Aeon-ს, რას გკითხავთ ყოველთვის.

შემდეგ Aeon ჩამოტვირთავს ოფლაინ მეტყველების მოდელებს (~210 MB, პროგრესით და
საკონტროლო ჯამის შემოწმებით).

### დამატებითი გასაღებები
პარამეტრები (**?** ღილაკი ან F1) → **API გასაღებები**: Google Gemini (უფრო სწრაფი ხმა და
უკეთესი ქართულის მოსმენა), ElevenLabs, Gladia. Aeon მათ გარეშეც მუშაობს.
გასაღებიდან მხოლოდ ბოლო 4 სიმბოლო ჩანს.

### წყაროდან აწყობა
იხილეთ [`docs/BUILDING.md`](docs/BUILDING.md).
