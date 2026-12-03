"""English + Georgian text for Aeon's first-run wizard, tour and help panel.

t(key, lang) returns the string; a missing Georgian entry falls back to English.
Keep sentences short and plain: these screens are for people who have
never used an AI assistant or an API key.
"""
from __future__ import annotations

CONSOLE = "https://console.anthropic.com"
CONSOLE_KEYS = "https://console.anthropic.com/settings/keys"
CONSOLE_LIMITS = "https://console.anthropic.com/settings/limits"
CONSOLE_BILLING = "https://console.anthropic.com/settings/billing"
PRICING = "https://www.anthropic.com/pricing"
GEMINI_KEYS = "https://aistudio.google.com/apikey"

S: dict[str, dict[str, str]] = {
    # ---- common
    "next": {"en": "Next", "ka": "შემდეგი"},
    "back": {"en": "Back", "ka": "უკან"},
    "skip": {"en": "Skip", "ka": "გამოტოვება"},
    "finish": {"en": "Start Aeon", "ka": "Aeon-ის გაშვება"},
    "close": {"en": "Close", "ka": "დახურვა"},
    "lang_label": {"en": "Language", "ka": "ენა"},

    # ---- wizard: welcome
    "w_title": {"en": "Welcome to Aeon", "ka": "მოგესალმებათ Aeon"},
    "w_body": {
        "en": "Aeon is an assistant that lives on your computer. You can talk to it out loud or "
              "type to it. It answers questions, opens apps and websites, finds your files, "
              "writes notes and emails, and can do longer jobs for you on the computer.\n\n"
              "Aeon's thinking is done by Claude, an AI made by Anthropic. To use Claude, "
              "Aeon needs your own Anthropic API key. This setup takes about 5 minutes.",
        "ka": "Aeon არის ასისტენტი, რომელიც თქვენს კომპიუტერში ცხოვრობს. შეგიძლიათ ხმამაღლა "
              "ელაპარაკოთ ან მისწეროთ. ის პასუხობს კითხვებს, ხსნის პროგრამებსა და საიტებს, "
              "პოულობს ფაილებს, წერს ჩანაწერებსა და წერილებს და კომპიუტერზე უფრო გრძელ "
              "საქმეებსაც აკეთებს.\n\n"
              "Aeon-ისთვის ფიქრობს Claude — Anthropic-ის ხელოვნური ინტელექტი. Claude-ის "
              "გამოსაყენებლად Aeon-ს თქვენი საკუთარი Anthropic API გასაღები სჭირდება. "
              "დაყენებას დაახლოებით 5 წუთი სჭირდება."},

    # ---- wizard: what is an API key
    "k_title": {"en": "What is an API key?", "ka": "რა არის API გასაღები?"},
    "k_body": {
        "en": "An API key is like a password that lets Aeon use Claude on your account. "
              "Anthropic counts what Aeon uses and bills your account, so only you pay for "
              "what you use — there is no Aeon subscription.\n\n"
              "Keep the key secret, like a password. Aeon stores it in your computer's secure "
              "keychain (Windows Credential Manager or the Linux keyring). It is never shown in "
              "full, never written to logs and never sent to your phone.\n\n"
              "Note: a Claude.ai chat subscription is not the same thing. Aeon needs an API key "
              "from the Anthropic Console.",
        "ka": "API გასაღები პაროლს ჰგავს — ის Aeon-ს საშუალებას აძლევს, Claude თქვენი "
              "ანგარიშით გამოიყენოს. Anthropic ითვლის, რამდენს იყენებს Aeon, და ანგარიშს "
              "თქვენ გიგზავნით — იხდით მხოლოდ იმაში, რასაც იყენებთ. Aeon-ის გამოწერა არ "
              "არსებობს.\n\n"
              "გასაღები საიდუმლოდ შეინახეთ, როგორც პაროლი. Aeon მას კომპიუტერის დაცულ "
              "საცავში ინახავს (Windows Credential Manager ან Linux keyring). ის არასდროს "
              "ჩანს სრულად, არ იწერება ლოგებში და არ იგზავნება ტელეფონზე.\n\n"
              "შენიშვნა: Claude.ai-ის ჩატის გამოწერა სხვა რამეა. Aeon-ს სჭირდება API გასაღები "
              "Anthropic Console-დან."},

    # ---- wizard: how to get one
    "g_title": {"en": "Get your key (step by step)", "ka": "გასაღების აღება (ნაბიჯ-ნაბიჯ)"},
    "g_body": {
        "en": "1. Press \"Open the Anthropic Console\" below. Your browser opens.\n"
              "2. Sign up or log in (email or Google account).\n"
              "3. Open Settings → Billing and add a small amount of credit, for example $5.\n"
              "4. Open Settings → API keys and press \"Create Key\". Give it a name, like \"Aeon\".\n"
              "5. Copy the key. It starts with sk-ant- . You can only see it once — if you lose "
              "it, just create a new one.\n"
              "6. Come back here and paste it on the next page.",
        "ka": "1. ქვემოთ დააჭირეთ „Anthropic Console-ის გახსნას“. გაიხსნება ბრაუზერი.\n"
              "2. დარეგისტრირდით ან შედით (ელფოსტით ან Google ანგარიშით).\n"
              "3. გახსენით Settings → Billing და დაამატეთ მცირე თანხა, მაგალითად 5 დოლარი.\n"
              "4. გახსენით Settings → API keys და დააჭირეთ „Create Key“. დაარქვით სახელი, "
              "მაგალითად „Aeon“.\n"
              "5. დააკოპირეთ გასაღები. ის იწყება sk-ant- -ით. მას მხოლოდ ერთხელ ნახავთ — თუ "
              "დაკარგავთ, უბრალოდ ახალი შექმენით.\n"
              "6. დაბრუნდით აქ და შემდეგ გვერდზე ჩასვით."},
    "g_open": {"en": "Open the Anthropic Console", "ka": "Anthropic Console-ის გახსნა"},

    # ---- wizard: cost
    "c_title": {"en": "What does it cost?", "ka": "რა ღირს?"},
    "c_body": {
        "en": "You pay Anthropic per use, not per month. Roughly:\n\n"
              "• A quick question or a short chat turn: well under 1 cent.\n"
              "• A longer job (writing code, working through many files or web pages): a few "
              "cents up to around a dollar for very big jobs.\n"
              "• Typical everyday use: a few dollars a month.\n\n"
              "Prices depend on the model and can change; Anthropic's pricing page has the "
              "current numbers.\n\n"
              "Strongly recommended: set a monthly spend limit in the Console (Settings → "
              "Limits). Then you can never be charged more than you chose, even if something "
              "goes wrong.",
        "ka": "Anthropic-ს იხდით გამოყენების მიხედვით და არა თვეში ერთხელ. დაახლოებით:\n\n"
              "• სწრაფი კითხვა ან მოკლე საუბარი: 1 ცენტზე გაცილებით ნაკლები.\n"
              "• უფრო გრძელი საქმე (კოდის წერა, ბევრ ფაილზე ან ვებგვერდზე მუშაობა): რამდენიმე "
              "ცენტიდან დაახლოებით ერთ დოლარამდე ძალიან დიდი საქმეებისთვის.\n"
              "• ჩვეულებრივი ყოველდღიური გამოყენება: რამდენიმე დოლარი თვეში.\n\n"
              "ფასები მოდელზეა დამოკიდებული და შეიძლება შეიცვალოს; მიმდინარე ფასებს "
              "Anthropic-ის ფასების გვერდზე ნახავთ.\n\n"
              "მკაცრად გირჩევთ: Console-ში დააყენეთ თვიური ხარჯის ლიმიტი (Settings → Limits). "
              "მაშინ არჩეულ თანხაზე მეტს ვერასდროს ჩამოგაჭრიან, რაც არ უნდა მოხდეს."},
    "c_limits": {"en": "Open spend limits", "ka": "ხარჯის ლიმიტების გახსნა"},
    "c_pricing": {"en": "See current prices", "ka": "მიმდინარე ფასები"},

    # ---- wizard: paste + test
    "p_title": {"en": "Paste your key", "ka": "ჩასვით გასაღები"},
    "p_body": {"en": "Paste the key you copied, then press Test. Aeon makes one tiny call to "
                     "Claude (it costs a tiny fraction of a cent) to check that it works.",
               "ka": "ჩასვით დაკოპირებული გასაღები და დააჭირეთ „შემოწმებას“. Aeon Claude-ს "
                     "ერთ პატარა მოთხოვნას გაუგზავნის (ცენტის მცირე ნაწილი ღირს), რომ "
                     "შეამოწმოს, მუშაობს თუ არა."},
    "p_placeholder": {"en": "sk-ant-...", "ka": "sk-ant-..."},
    "p_show": {"en": "Show", "ka": "ჩვენება"},
    "p_test": {"en": "Test", "ka": "შემოწმება"},
    "p_testing": {"en": "Testing…", "ka": "მოწმდება…"},
    "p_saved": {"en": "Saved in {where}. Aeon will show it only as {masked}.",
                "ka": "შენახულია: {where}. Aeon მას მხოლოდ ასე აჩვენებს: {masked}."},
    "p_where_keyring": {"en": "your system keychain", "ka": "სისტემის დაცული საცავი"},
    "p_where_file": {"en": "an encrypted file", "ka": "დაშიფრული ფაილი"},
    "p_need_ok": {"en": "Test the key first — Aeon needs a working key to think.",
                  "ka": "ჯერ შეამოწმეთ გასაღები — Aeon-ს სამუშაო გასაღები სჭირდება."},

    # ---- wizard: optional keys
    "o_title": {"en": "Optional extras", "ka": "დამატებითი (არასავალდებულო)"},
    "o_body": {
        "en": "Aeon works with just the Anthropic key. These are optional and can be added "
              "later in Settings → API keys:\n\n"
              "• Google Gemini key (free tier available): a faster, more natural live voice "
              "and better Georgian listening.\n"
              "• Gladia or ElevenLabs keys: cloud speech recognition for Georgian.",
        "ka": "Aeon მუშაობს მხოლოდ Anthropic-ის გასაღებითაც. ესენი არასავალდებულოა და "
              "მოგვიანებით შეგიძლიათ დაამატოთ: პარამეტრები → API გასაღებები:\n\n"
              "• Google Gemini გასაღები (არსებობს უფასო ვარიანტი): უფრო სწრაფი, ბუნებრივი "
              "ხმა და ქართულის უკეთ გაგება.\n"
              "• Gladia ან ElevenLabs გასაღებები: ქართული მეტყველების ამოცნობა ღრუბელში."},
    "o_gemini": {"en": "Gemini key (optional)", "ka": "Gemini გასაღები (არასავალდებულო)"},
    "o_get_gemini": {"en": "Get a Gemini key", "ka": "Gemini გასაღების აღება"},

    # ---- wizard: mic / voice / language test
    "m_title": {"en": "Microphone, voice and language", "ka": "მიკროფონი, ხმა და ენა"},
    "m_body": {"en": "Choose the language you'll speak. Then press \"Test microphone\" and say "
                     "something — the bar should move. Press \"Test voice\" to hear Aeon.",
               "ka": "აირჩიეთ ენა, რომელზეც ილაპარაკებთ. მერე დააჭირეთ „მიკროფონის "
                     "შემოწმებას“ და თქვით რამე — ზოლი უნდა აიწიოს. დააჭირეთ „ხმის "
                     "შემოწმებას“, რომ Aeon მოისმინოთ."},
    "m_speak_lang": {"en": "I'll speak", "ka": "ვილაპარაკებ"},
    "m_mic": {"en": "Test microphone", "ka": "მიკროფონის შემოწმება"},
    "m_voice": {"en": "Test voice", "ka": "ხმის შემოწმება"},
    "m_mic_ok": {"en": "I can hear you. ✓", "ka": "გესმით. ✓"},
    "m_mic_quiet": {"en": "I hear almost nothing. Check the microphone is plugged in, not muted, "
                          "and chosen as the input device in your system's sound settings.",
                    "ka": "თითქმის არაფერი მესმის. შეამოწმეთ, რომ მიკროფონი შეერთებულია, არ "
                          "არის დადუმებული და არჩეულია შემავალ მოწყობილობად ხმის პარამეტრებში."},
    "m_mic_none": {"en": "No microphone was found. You can still type to Aeon.",
                   "ka": "მიკროფონი ვერ მოიძებნა. Aeon-ს მაინც შეგიძლიათ მისწეროთ."},
    "m_voice_line": {"en": "Hello! I'm Aeon. If you can hear me, the sound works.",
                     "ka": "გამარჯობა! მე ვარ Aeon. თუ მესმის, ხმა მუშაობს."},
    "m_voice_ok": {"en": "Did you hear Aeon? If not, see Help → Troubleshooting → No sound.",
                   "ka": "გაიგეთ Aeon-ის ხმა? თუ არა, ნახეთ დახმარება → პრობლემები → ხმა არ ისმის."},
    "m_voice_fail": {"en": "Aeon couldn't play sound: {err}",
                     "ka": "Aeon-მა ხმის დაკვრა ვერ შეძლო: {err}"},
    "lang_en": {"en": "English", "ka": "ინგლისური"},
    "lang_ka": {"en": "Georgian", "ka": "ქართული"},
    "lang_auto": {"en": "Both (Aeon follows you)", "ka": "ორივე (Aeon მოგყვებათ)"},
    "m_name": {"en": "What should Aeon call you? (optional)",
               "ka": "რა დაგიძახოთ Aeon-მა? (არასავალდებულო)"},

    # ---- tour
    "t_title": {"en": "A 1-minute tour", "ka": "ერთწუთიანი გაცნობა"},
    "t1_title": {"en": "Talk or type", "ka": "ილაპარაკეთ ან მისწერეთ"},
    "t1_body": {"en": "Just talk — Aeon listens all the time while its window is open and "
                      "answers out loud. You can interrupt it by speaking. Prefer typing? Use the "
                      "text box at the bottom and press Enter. Say \"Aeon\" to wake it when it's "
                      "minimized to the small dot.",
                "ka": "უბრალოდ ილაპარაკეთ — სანამ ფანჯარა ღიაა, Aeon გისმენთ და ხმამაღლა "
                      "გპასუხობთ. შეგიძლიათ შეაწყვეტინოთ ლაპარაკით. გირჩევნიათ წერა? გამოიყენეთ "
                      "ტექსტის ველი ქვემოთ და დააჭირეთ Enter-ს. როცა პატარა წერტილადაა "
                      "დაპატარავებული, თქვით „Aeon“ და გაიღვიძებს."},
    "t2_title": {"en": "What Aeon can do", "ka": "რისი გაკეთება შეუძლია Aeon-ს"},
    "t2_body": {"en": "Quick things happen at once: open an app or site, change the volume, find "
                      "a file, set a timer, answer a question. Bigger jobs go to Aeon's working "
                      "brain (Claude): it can use the screen, the browser, files and the "
                      "terminal. You'll see every step it takes on the left side of the window.",
                "ka": "სწრაფი რამეები მაშინვე ხდება: პროგრამის ან საიტის გახსნა, ხმის "
                      "შეცვლა, ფაილის პოვნა, ტაიმერი, კითხვაზე პასუხი. დიდ საქმეებს Aeon-ის "
                      "სამუშაო ტვინი (Claude) აკეთებს: მას შეუძლია ეკრანის, ბრაუზერის, "
                      "ფაილებისა და ტერმინალის გამოყენება. მის ყველა ნაბიჯს ფანჯრის მარცხენა "
                      "მხარეს დაინახავთ."},
    "t3_title": {"en": "What needs your OK", "ka": "რას სჭირდება თქვენი თანხმობა"},
    "t3_body": {"en": "Aeon asks first before anything that is hard to undo: deleting files, "
                      "sending emails or messages, payments, closing windows with unsaved work, "
                      "and running commands that change your computer. Answer \"yes\" to go "
                      "ahead or \"no\" to stop. You can change this in Settings → Safety.",
                "ka": "Aeon ჯერ გეკითხებათ ყველაფერზე, რისი გაუქმებაც რთულია: ფაილების "
                      "წაშლა, წერილების ან შეტყობინებების გაგზავნა, გადახდები, შეუნახავი "
                      "სამუშაოს მქონე ფანჯრების დახურვა და ბრძანებები, რომლებიც კომპიუტერს "
                      "ცვლის. თქვით „კი“, რომ გააგრძელოს, ან „არა“, რომ გაჩერდეს. ამის შეცვლა "
                      "შეგიძლიათ: პარამეტრები → უსაფრთხოება."},
    "t4_title": {"en": "Help is always here", "ka": "დახმარება ყოველთვის აქაა"},
    "t4_body": {"en": "Press F1 (or the ? button) any time for example things to say, tips, "
                      "answers to common questions and fixes for sound, microphone and key "
                      "problems.",
                "ka": "ნებისმიერ დროს დააჭირეთ F1-ს (ან ? ღილაკს): ნახავთ სათქმელ მაგალითებს, "
                      "რჩევებს, ხშირ კითხვებზე პასუხებს და ხმის, მიკროფონისა და გასაღების "
                      "პრობლემების გადაწყვეტას."},

    # ---- help panel
    "h_title": {"en": "Aeon Help", "ka": "Aeon — დახმარება"},
    "h_try": {"en": "Try saying…", "ka": "სცადეთ თქვათ…"},
    "h_tips": {"en": "Asking well", "ka": "როგორ ვკითხოთ კარგად"},
    "h_faq": {"en": "FAQ", "ka": "ხშირი კითხვები"},
    "h_trouble": {"en": "Troubleshooting", "ka": "პრობლემები"},
    "h_keys": {"en": "API keys", "ka": "API გასაღებები"},
    "h_safety": {"en": "Safety", "ka": "უსაფრთხოება"},
    "h_tour": {"en": "Show the tour again", "ka": "გაცნობის თავიდან ჩვენება"},
    "h_wizard": {"en": "Run setup again", "ka": "დაყენების თავიდან გაშვება"},
    "keys_none": {"en": "not set", "ka": "არ არის"},
    "keys_change": {"en": "Change…", "ka": "შეცვლა…"},
    "keys_remove": {"en": "Remove", "ka": "წაშლა"},
    "keys_from_env": {"en": "(from an environment variable)", "ka": "(გარემოს ცვლადიდან)"},
    "safety_shell": {"en": "Ask before running commands that change my computer",
                     "ka": "მკითხე, სანამ კომპიუტერის შემცვლელ ბრძანებას გაუშვებ"},
    "h_phone": {"en": "Phone", "ka": "ტელეფონი"},
    "phone_body": {"en": "Use Aeon from your phone's browser on the same Wi-Fi. Each Aeon install "
                         "makes its own secret phone token and certificate; your browser will warn "
                         "once about the certificate (it is your own computer). Press \"Show pairing QR\" and "
                         "scan it with the phone.",
                   "ka": "გამოიყენეთ Aeon ტელეფონის ბრაუზერიდან იმავე Wi-Fi-ში. ყოველი დაყენება "
                         "საკუთარ საიდუმლო ტოკენს და სერტიფიკატს ქმნის; ბრაუზერი ერთხელ გაგაფრთხილებთ "
                         "სერტიფიკატზე (ეს თქვენივე კომპიუტერია). დააჭირეთ „QR კოდის ჩვენებას“ "
                         "და ტელეფონით დაასკანერეთ."},
    "phone_qr": {"en": "Show pairing QR", "ka": "QR კოდის ჩვენება"},
    "phone_rotate": {"en": "New phone token (logs every phone out)",
                     "ka": "ახალი ტოკენი (ყველა ტელეფონი გამოვა)"},
    "phone_rotated": {"en": "Done. The old token no longer works; pair your phone again.",
                      "ka": "მზადაა. ძველი ტოკენი აღარ მუშაობს; ტელეფონი თავიდან დააკავშირეთ."},
    "safety_risky": {"en": "Ask before deleting, sending, buying or closing unsaved work",
                     "ka": "მკითხე, სანამ რამეს წაშლი, გაგზავნი, იყიდი ან შეუნახავს დახურავ"},
    "safety_thoughts": {"en": "Background thoughts while idle (a few small Claude calls a day)",
                        "ka": "ფონური ფიქრები უქმობისას (დღეში რამდენიმე მცირე მოთხოვნა)"},
    "safety_restart": {"en": "Changes apply after Aeon restarts.",
                       "ka": "ცვლილებები Aeon-ის გადატვირთვის შემდეგ ამოქმედდება."},
}

TRY_SAYING = {
    "en": [
        ("Everyday", ["What's the weather like today?", "Set a timer for 10 minutes.",
                      "What time is it in Tokyo?", "Turn the volume down to 30."]),
        ("Your computer", ["Open Spotify.", "Find my CV and open it.",
                           "Why is my computer slow?", "Close the browser tab."]),
        ("Writing", ["Write a note with my shopping list: milk, eggs, bread.",
                     "Draft an email to my landlord saying the rent is paid.",
                     "Make this sound more polite: …"]),
        ("Learning", ["Explain how a car engine works.", "Quiz me on Spanish verbs.",
                      "What's 434 euros in dollars?"]),
        ("Bigger jobs", ["Clean up my Downloads folder — ask me before deleting anything.",
                         "Make me a simple budget spreadsheet.",
                         "Research the best laptops under $800 and summarize."]),
        ("From your phone", ["(After pairing in Settings → Phone) anything above — your phone's "
                             "browser talks to the Aeon on your computer.",
                             "What's on my computer screen right now?"]),
    ],
    "ka": [
        ("ყოველდღიური", ["როგორი ამინდია დღეს?", "დააყენე ტაიმერი 10 წუთზე.",
                         "რომელი საათია ტოკიოში?", "ხმა 30-ზე დაუწიე."]),
        ("კომპიუტერი", ["გახსენი Spotify.", "იპოვე ჩემი CV და გახსენი.",
                        "რატომ მუშაობს კომპიუტერი ნელა?", "დახურე ბრაუზერის ჩანართი."]),
        ("წერა", ["დაწერე ჩანაწერი საყიდლების სიით: რძე, კვერცხი, პური.",
                  "მომიმზადე წერილი მეპატრონისთვის, რომ ქირა გადახდილია.",
                  "ეს უფრო თავაზიანად ჩამოაყალიბე: …"]),
        ("სწავლა", ["ამიხსენი, როგორ მუშაობს მანქანის ძრავა.",
                    "გამომცადე ესპანური ზმნებით.", "434 ევრო რამდენი დოლარია?"]),
        ("დიდი საქმეები", ["დაალაგე ჩემი Downloads საქაღალდე — წაშლამდე მკითხე.",
                           "გამიკეთე მარტივი ბიუჯეტის ცხრილი.",
                           "მოიძიე 800 დოლარამდე საუკეთესო ლეპტოპები და შემიჯამე."]),
        ("ტელეფონიდან", ["(პარამეტრები → ტელეფონი-ში დაკავშირების შემდეგ) ყველაფერი ზემოთ — "
                         "ტელეფონის ბრაუზერი კომპიუტერზე მყოფ Aeon-ს ესაუბრება.",
                         "რა ჩანს ახლა ჩემი კომპიუტერის ეკრანზე?"]),
    ],
}

TIPS = {
    "en": [
        "Say what you want as the result: \"a short email, friendly, saying I'll be late\" works "
        "better than \"email\".",
        "Give the details you already know: names, dates, file names, where to save.",
        "For big jobs, say what \"done\" looks like: \"a spreadsheet with one row per month\".",
        "You can correct Aeon mid-job: \"no, use the other folder\" — it adds that to the job.",
        "Say \"stop\" or \"cancel that\" to stop a running job.",
        "If an answer matters (money, health, law), ask Aeon to check the web and tell you "
        "where the information came from.",
        "Aeon can make mistakes. Check important results before you rely on them.",
    ],
    "ka": [
        "თქვით სასურველი შედეგი: „მოკლე, მეგობრული წერილი, რომ დავაგვიანებ“ უკეთ მუშაობს, "
        "ვიდრე უბრალოდ „წერილი“.",
        "მიეცით დეტალები, რაც უკვე იცით: სახელები, თარიღები, ფაილის სახელები, სად შეინახოს.",
        "დიდი საქმისთვის თქვით, როგორ გამოიყურება „მზა“: „ცხრილი, თითო თვეზე თითო სტრიქონი“.",
        "Aeon-ს საქმის შუაში შეგიძლიათ შეუსწოროთ: „არა, სხვა საქაღალდე გამოიყენე“.",
        "თქვით „გაჩერდი“ ან „გააუქმე“, რომ მიმდინარე საქმე შეწყდეს.",
        "თუ პასუხი მნიშვნელოვანია (ფული, ჯანმრთელობა, კანონი), სთხოვეთ Aeon-ს ინტერნეტში "
        "შეამოწმოს და გითხრათ, საიდან აიღო ინფორმაცია.",
        "Aeon-მა შეიძლება შეცდეს. მნიშვნელოვანი შედეგები ჯერ გადაამოწმეთ.",
    ],
}

FAQ = {
    "en": [
        ("Does Aeon cost money?", "Aeon itself is free. You pay Anthropic for what Claude does "
         "on your API key — usually a few dollars a month. Set a spend limit in the Anthropic "
         "Console so you're never surprised."),
        ("Is my Claude.ai subscription enough?", "No. Claude.ai (the chat website) and the "
         "Anthropic API are billed separately. Aeon uses the API, with your own key."),
        ("Where is my key stored?", "In your system keychain (Windows Credential Manager or the "
         "Linux Secret Service). If none is available, in an encrypted file in Aeon's data "
         "folder — Aeon warns you when that happens."),
        ("Does Aeon listen all the time?", "While its window is open, yes — the microphone is "
         "processed on your computer to find speech. Only what you say to Aeon is sent to be "
         "transcribed and answered. Minimize it to the dot, or close it, to stop."),
        ("What does Aeon send to the internet?", "Your words (and screenshots when a job needs "
         "the screen) go to Anthropic to be answered, and to Google if you added a Gemini key. "
         "Speech is turned into voice by Microsoft's Edge voice service, or by Piper offline."),
        ("Where are my files and settings?", "Windows: %APPDATA%\\Aeon. Linux: "
         "~/.local/share/aeon. Uninstalling keeps them unless you choose to delete them."),
        ("Can I use my phone?", "Yes, from its web browser on the same Wi-Fi: open Help → "
         "Phone → Show pairing QR and scan it with the phone. The browser warns once about the "
         "certificate — it is Aeon's own, made on your computer."),
    ],
    "ka": [
        ("Aeon ფასიანია?", "თავად Aeon უფასოა. Anthropic-ს იხდით იმაში, რასაც Claude თქვენი API "
         "გასაღებით აკეთებს — ჩვეულებრივ რამდენიმე დოლარი თვეში. Anthropic Console-ში "
         "ხარჯის ლიმიტი დააყენეთ, რომ მოულოდნელობა არ იყოს."),
        ("Claude.ai-ის გამოწერა საკმარისია?", "არა. Claude.ai (ჩატის საიტი) და Anthropic API "
         "ცალ-ცალკე იხდება. Aeon იყენებს API-ს, თქვენი საკუთარი გასაღებით."),
        ("სად ინახება ჩემი გასაღები?", "სისტემის დაცულ საცავში (Windows Credential Manager ან "
         "Linux Secret Service). თუ ის არ არის, Aeon-ის მონაცემთა საქაღალდეში, დაშიფრულ "
         "ფაილში — ამ შემთხვევაში Aeon გაგაფრთხილებთ."),
        ("Aeon სულ მისმენს?", "სანამ ფანჯარა ღიაა, კი — მიკროფონის ხმა თქვენს კომპიუტერზე "
         "მუშავდება, რომ მეტყველება იპოვოს. მხოლოდ ის, რასაც Aeon-ს ეუბნებით, იგზავნება "
         "ამოსაცნობად და საპასუხოდ. გასაჩერებლად დააპატარავეთ წერტილამდე ან დახურეთ."),
        ("რას აგზავნის Aeon ინტერნეტში?", "თქვენი სიტყვები (და ეკრანის სურათები, როცა საქმეს "
         "ეკრანი სჭირდება) Anthropic-ს ეგზავნება საპასუხოდ, ხოლო Gemini გასაღების შემთხვევაში "
         "Google-საც. ხმას ქმნის Microsoft-ის Edge ხმის სერვისი ან ოფლაინ Piper."),
        ("სად არის ჩემი ფაილები და პარამეტრები?", "Windows: %APPDATA%\\Aeon. Linux: "
         "~/.local/share/aeon. წაშლისას ისინი რჩება, თუ წაშლას თავად არ აირჩევთ."),
        ("ტელეფონიდან შემიძლია?", "კი, ტელეფონის ბრაუზერიდან, იმავე Wi-Fi-ში: გახსენით "
         "დახმარება → ტელეფონი → QR კოდის ჩვენება და ტელეფონით დაასკანერეთ. ბრაუზერი ერთხელ "
         "გაგაფრთხილებთ სერტიფიკატზე — ის Aeon-ისაა, თქვენს კომპიუტერზე შექმნილი."),
    ],
}

TROUBLE = {
    "en": [
        ("No sound", "Check your volume and that the right speakers or headphones are the "
         "default output in your system's sound settings. Then open Help → Run setup again → "
         "Test voice. Without internet Aeon uses its offline voice (Piper); if that was never "
         "downloaded, Aeon tells you on screen."),
        ("Aeon doesn't hear me", "Make sure the microphone isn't muted and is the default input "
         "device. On Windows: Settings → Privacy → Microphone → allow desktop apps. On Linux: "
         "check the input in Settings → Sound. Then try Test microphone in setup."),
        ("It hears me wrong", "Speak a little closer to the mic, one sentence at a time. Choose "
         "the language you speak in setup. For Georgian, adding a Gemini key helps a lot."),
        ("\"Key not accepted\"", "The key was deleted, mistyped or only partly copied. Create a "
         "new key in the Anthropic Console and paste it in Help → API keys."),
        ("\"No credit\" / billing error", "Add credit in the Anthropic Console under Billing. "
         "Your key stays the same."),
        ("\"Too many requests\" / busy", "Anthropic is limiting requests for a moment. Wait a "
         "minute. New accounts have lower limits that grow over time."),
        ("Aeon is slow", "Big jobs take time — watch the steps on the left. Quick questions "
         "should answer within a few seconds; if not, check your internet connection."),
        ("The phone won't connect", "Phone and computer must be on the same Wi-Fi. Allow Aeon "
         "through the firewall when asked. Your browser will warn about the certificate the "
         "first time — that's Aeon's own private certificate; accept it."),
    ],
    "ka": [
        ("ხმა არ ისმის", "შეამოწმეთ ხმის დონე და რომ სწორი დინამიკები ან ყურსასმენებია "
         "არჩეული ძირითად გამომავალ მოწყობილობად. მერე: დახმარება → დაყენების თავიდან "
         "გაშვება → ხმის შემოწმება. ინტერნეტის გარეშე Aeon ოფლაინ ხმას (Piper) იყენებს; "
         "თუ ის არ ჩამოტვირთულა, Aeon ეკრანზე გეტყვით."),
        ("Aeon არ მისმენს", "დარწმუნდით, რომ მიკროფონი არ არის დადუმებული და ძირითადი "
         "შემავალი მოწყობილობაა. Windows: Settings → Privacy → Microphone → desktop "
         "აპლიკაციებისთვის ნების დართვა. Linux: Settings → Sound-ში შეამოწმეთ შემავალი. მერე "
         "სცადეთ მიკროფონის შემოწმება დაყენებაში."),
        ("არასწორად მესმის", "მიკროფონთან ცოტა ახლოს ილაპარაკეთ, თითო წინადადება. "
         "დაყენებაში აირჩიეთ თქვენი ენა. ქართულისთვის Gemini გასაღები ძალიან ეხმარება."),
        ("„გასაღები არ მიიღო“", "გასაღები წაშლილია, არასწორადაა აკრეფილი ან ბოლომდე არ "
         "დაკოპირდა. Anthropic Console-ში ახალი შექმენით და ჩასვით: დახმარება → API გასაღებები."),
        ("„კრედიტი არ არის“ / გადახდის შეცდომა", "Anthropic Console-ში, Billing-ში დაამატეთ "
         "თანხა. გასაღები იგივე რჩება."),
        ("„ძალიან ბევრი მოთხოვნა“ / დაკავებულია", "Anthropic წამით ზღუდავს მოთხოვნებს. ერთი "
         "წუთი მოიცადეთ. ახალ ანგარიშებს უფრო დაბალი ლიმიტი აქვთ, რომელიც დროთა განმავლობაში "
         "იზრდება."),
        ("Aeon ნელია", "დიდ საქმეს დრო სჭირდება — ნაბიჯები მარცხნივ ჩანს. სწრაფ კითხვაზე "
         "პასუხი რამდენიმე წამში უნდა მოვიდეს; თუ არა, ინტერნეტი შეამოწმეთ."),
        ("ტელეფონი ვერ უკავშირდება", "ტელეფონი და კომპიუტერი ერთ Wi-Fi-ზე უნდა იყოს. "
         "თხოვნისას Aeon-ს firewall-ში ნება დართეთ. პირველად ბრაუზერი სერტიფიკატზე "
         "გაგაფრთხილებთ — ეს Aeon-ის საკუთარი პირადი სერტიფიკატია; დაეთანხმეთ."),
    ],
}


def t(key: str, lang: str = "en", **fmt) -> str:
    entry = S.get(key) or {}
    s = entry.get(lang) or entry.get("en") or key
    return s.format(**fmt) if fmt else s
