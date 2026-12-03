# Aeon User Guide · Aeon-ის სახელმძღვანელო

[English](#english) · [ქართული](#ქართული)

---

## English

### 1. Talking and typing
- **Just talk.** While Aeon's window is open it listens and answers out loud.
- **Interrupt** by simply speaking while Aeon talks — it stops and listens.
- **Prefer typing?** Use the text box at the bottom and press **Enter**.
- **Minimized to the small dot?** Say **"Aeon"** to wake it. The wake word can be turned off
  in the settings drawer.
- **Only want answers when you call it?** Say *"only answer when I say your name"*. Aeon then
  ignores speech that doesn't start with "Aeon". Say *"you can talk freely again"* to undo.
- **No microphone?** Aeon still starts and works by typing; it shows a note and picks up a
  microphone by itself when you plug one in.

### 2. Language
English and Georgian (ქართული). Pick one in the wizard, or **"both"** — then Aeon answers
each sentence in the language you spoke it in. You can switch any time in the settings drawer.

### 3. What Aeon can do
- **Quick things, instantly:** open apps and websites, change the volume, find a file, set a
  timer, answer a question.
- **Bigger jobs** go to Aeon's **working brain** (Claude). It can look at the screen, use the
  browser, read and write files and run terminal commands. Every step it takes is listed on
  the left side of the window, with a state: *working*, *waiting for you*, *done* or *failed*.
- **Skills:** ready-made know-how that loads automatically when it fits — e.g.
  *content-studio* for making short videos and posts, *remember* for notes you want kept.
- **Press F1** (or the **?** button) → **Try saying…** for many examples.

### 4. Which Claude model answers (and what it costs)
Aeon picks the model for each turn so you don't pay for more than you need:

| Job | Model | Price per million tokens (input / output) |
|---|---|---|
| Talking, simple tasks | Claude Sonnet 5.5 | $2 / $10 |
| Working brain, hard jobs (default) | Claude Opus 5.5 | $4 / $20 |
| Optional, the most capable | Claude Fable 5.2 | $8 / $40 |
| Testing your key, small background jobs | Claude Haiku 5.5 | $0.10 / $0.50 |

You can choose the working-brain model (Opus 5.5 or Fable 5.2) and its **effort** (low → max)
in the settings drawer. Lower effort = cheaper and faster. Aeon reuses the start of each
conversation (prompt caching), which makes repeated turns much cheaper.

**Typical cost:** light daily use is a few dollars a month; long screen/browser jobs on Fable
at high effort cost the most. **Always set a monthly spend limit** in the Anthropic Console
(Settings → Limits) — Aeon cannot spend more than that.

### 5. Safety: what Aeon asks first
Before anything hard to undo, Aeon asks and waits for your **"yes"**: deleting files, sending
emails or messages, payments, closing windows with unsaved work, and commands that change your
computer. Say **"no"** to stop. You can change this in **F1 → Safety** (we recommend leaving it
on). Aeon never reads its own key files or your browser passwords.

### 6. Phone
Use Aeon from your phone's browser on the same Wi-Fi:
1. **F1 → Phone → Show pairing QR**, scan it with the phone.
2. The connection is private to this computer (its own token and certificate). The phone may
   warn about the certificate the first time — that is expected; accept it.
3. Lost the phone or shared the link by mistake? **F1 → Phone → New phone token**. The old
   link stops working at once.

Linux: allow the port once with `sudo ufw allow 8797/tcp`. Windows: tick the firewall option
when installing for all users, or allow Aeon when Windows asks.

### 7. Settings and keys
- **F1 → API keys:** your Anthropic key (shown as the last 4 characters only) and optional
  keys (Google Gemini for a faster voice and better Georgian listening, ElevenLabs, Gladia).
- Keys are kept in your system's keyring (Windows Credential Manager / GNOME Keyring /
  KWallet). Never in plain text, never in logs, never sent to the phone.
- **F1** also reopens the **tour**, tips, FAQ and troubleshooting.

### 8. Your data
Everything stays on your computer: `%APPDATA%\Aeon` (Windows) or `~/.local/share/aeon` (Linux).
What you say goes to Anthropic (and, if you added them, the optional voice services) only to
answer you. To erase everything: uninstall and choose "also delete", or run
`aeon --delete-my-data`.

### 9. Troubleshooting
| Problem | Try this |
|---|---|
| "Your key was not accepted" | Copy the key again from console.anthropic.com (it starts with `sk-ant-`), paste it in F1 → API keys. |
| "No credit" / billing error | Add credit in the Anthropic Console → Billing. |
| "Too many requests" | Wait a minute; your account's rate limit was reached. |
| Aeon doesn't hear me | Check the right microphone in your system's Sound settings; F1 → Troubleshooting → Microphone. |
| No sound | Check volume and output device; F1 → Troubleshooting → No sound. |
| Voice sounds robotic | You're offline — Aeon switched to its offline voice. It returns to normal online. |
| Offline voice/listening missing | Run `aeon --voice-check` (it downloads and tests the speech models). |
| Something else | `aeon --self-test`, then look at the log in the data folder `logs/aeon.log`. |

---

## ქართული

### 1. ლაპარაკი და წერა
- **უბრალოდ ილაპარაკეთ.** სანამ Aeon-ის ფანჯარა ღიაა, ის გისმენთ და ხმამაღლა გპასუხობთ.
- **შეაწყვეტინეთ** — დაიწყეთ ლაპარაკი, როცა Aeon საუბრობს: გაჩერდება და მოგისმენთ.
- **გირჩევნიათ წერა?** ქვედა ტექსტის ველში დაწერეთ და დააჭირეთ **Enter**-ს.
- **პატარა წერტილადაა დაპატარავებული?** თქვით **„Aeon“** და გაიღვიძებს. ამის გამორთვა
  პარამეტრებშია შესაძლებელი.
- **გინდათ, მხოლოდ სახელზე გიპასუხოთ?** თქვით *„only answer when I say your name“*. გასაუქმებლად:
  *„you can talk freely again“*.
- **მიკროფონი არ გაქვთ?** Aeon მაინც ჩაირთვება და წერით მუშაობს; მიკროფონს მიერთებისთანავე
  თავად იპოვის.

### 2. ენა
ინგლისური და ქართული. ოსტატში აირჩიეთ ერთი, ან **„ორივე“** — მაშინ Aeon ყოველ წინადადებას იმ
ენაზე გიპასუხებთ, რომელზეც უთხარით. ენის შეცვლა ნებისმიერ დროს შეგიძლიათ პარამეტრებში.

### 3. რა შეუძლია Aeon-ს
- **სწრაფი საქმეები მყისიერად:** აპის ან საიტის გახსნა, ხმის შეცვლა, ფაილის პოვნა, ტაიმერი,
  კითხვაზე პასუხი.
- **დიდ საქმეებს** Aeon-ის **სამუშაო ტვინი** (Claude) აკეთებს: ეკრანი, ბრაუზერი, ფაილები,
  ტერმინალი. ყველა ნაბიჯი ფანჯრის მარცხნივ ჩანს სტატუსით: *მუშაობს*, *გელოდებათ*,
  *დასრულდა*, *ვერ შესრულდა*.
- **უნარები (skills):** მზა ცოდნა, რომელიც საჭიროებისას თავად ჩაირთვება — მაგ. *content-studio*
  მოკლე ვიდეოებისა და პოსტებისთვის.
- **დააჭირეთ F1-ს** (ან **?** ღილაკს) → **სცადეთ თქვათ…** — ბევრი მაგალითია.

### 4. რომელი Claude მოდელი პასუხობს (და რა ღირს)

| საქმე | მოდელი | ფასი მილიონ ტოკენზე (შეყვანა / გამოყვანა) |
|---|---|---|
| საუბარი, მარტივი საქმეები | Claude Sonnet 5.5 | $2 / $10 |
| სამუშაო ტვინი, რთული საქმეები (ნაგულისხმევი) | Claude Opus 5.5 | $4 / $20 |
| სურვილისამებრ, ყველაზე ძლიერი | Claude Fable 5.2 | $8 / $40 |
| გასაღების შემოწმება, მცირე ფონური საქმეები | Claude Haiku 5.5 | $0.10 / $0.50 |

სამუშაო ტვინის მოდელს (Opus 5.5 ან Fable 5.2) და **სიღრმეს** (low → max) პარამეტრებში
აირჩევთ. ნაკლები სიღრმე = იაფი და სწრაფი. ჩვეულებრივი გამოყენება თვეში რამდენიმე დოლარი
ჯდება. **აუცილებლად დააყენეთ თვიური ლიმიტი** Anthropic Console-ში (Settings → Limits).

### 5. უსაფრთხოება: რას გკითხავთ ჯერ
ყველაფერზე, რისი დაბრუნებაც ძნელია, Aeon ჯერ გკითხავთ და თქვენს **„კი“**-ს დაელოდება: ფაილების
წაშლა, წერილების ან შეტყობინებების გაგზავნა, გადახდები, შეუნახავი სამუშაოს მქონე ფანჯრების
დახურვა, კომპიუტერის შემცვლელი ბრძანებები. **„არა“** — გაჩერდება. შეცვლა: **F1 → უსაფრთხოება**.

### 6. ტელეფონი
1. **F1 → ტელეფონი → Show pairing QR**, დაასკანერეთ ტელეფონით (იგივე Wi-Fi).
2. კავშირი მხოლოდ ამ კომპიუტერისაა (საკუთარი ტოკენი და სერტიფიკატი). პირველად ბრაუზერი
   სერტიფიკატზე გაგაფრთხილებთ — ეს ნორმალურია.
3. ტელეფონი დაკარგეთ? **F1 → ტელეფონი → ახალი ტოკენი** — ძველი ბმული მაშინვე წყვეტს მუშაობას.

### 7. პარამეტრები და გასაღებები
- **F1 → API გასაღებები:** Anthropic გასაღები (ჩანს მხოლოდ ბოლო 4 სიმბოლო) და დამატებითი
  გასაღებები (Google Gemini, ElevenLabs, Gladia).
- გასაღებები ინახება სისტემის keyring-ში — არასდროს ღია ტექსტად, ჟურნალში ან ტელეფონზე.
- **F1**-ით ხელახლა გახსნით ტურს, რჩევებს, ხშირ კითხვებს და პრობლემების მოგვარებას.

### 8. თქვენი მონაცემები
ყველაფერი თქვენს კომპიუტერზე რჩება: `%APPDATA%\Aeon` ან `~/.local/share/aeon`. ნათქვამი
Anthropic-ს (და თუ დაამატეთ, ხმის სერვისებს) მხოლოდ პასუხისთვის ეგზავნება. ყველაფრის
წასაშლელად: წაშლისას აირჩიეთ „წაშლა“, ან გაუშვით `aeon --delete-my-data`.

### 9. პრობლემები
| პრობლემა | სცადეთ |
|---|---|
| „გასაღები არ მიიღო“ | ხელახლა დააკოპირეთ console.anthropic.com-დან (`sk-ant-`-ით იწყება), ჩასვით F1 → API გასაღებები. |
| კრედიტი არ არის | Anthropic Console → Billing → დაამატეთ კრედიტი. |
| „ძალიან ბევრი მოთხოვნა“ | დაელოდეთ ერთ წუთს. |
| არ მესმის | შეამოწმეთ მიკროფონი სისტემის ხმის პარამეტრებში; F1 → პრობლემები → მიკროფონი. |
| ხმა არ ისმის | ხმის დონე და დინამიკი; F1 → პრობლემები → ხმა. |
| ხმა რობოტულია | ინტერნეტი არ არის — Aeon ოფლაინ ხმაზე გადავიდა. |
| სხვა | `aeon --self-test`, შემდეგ ნახეთ `logs/aeon.log` მონაცემების საქაღალდეში. |
