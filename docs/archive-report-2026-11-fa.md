# گزارش تحویل مرحلهٔ دوم AVG

## استقرار واقعی دامنهٔ اصلی — ۳۰ نوامبر ۲۰۲۶

- **برخط:** <https://avgvolley.ch/> و <https://www.avgvolley.ch/>؛ ورودی پنل <https://panel.avgvolley.ch/dashboard/login/>. هر سه نام با گواهی معتبر Let’s Encrypt باز شدند؛ HTTP به HTTPS با 308 هدایت می‌شود. گواهی هر سه نام را پوشش می‌دهد و تا ۲۸ فوریهٔ ۲۰۲۷ معتبر است. `certbot.timer` فعال، `certbot renew --dry-run` موفق و hook بررسی/بارگذاری Nginx جداگانه اجرا و موفق شد. حساب ACME بدون ایمیل ثبت شد؛ هشدار انقضا با ایمیل هنوز پیکربندی نشده است.
- **سرور:** پس از تطبیق مستقل اثرانگشت SSH، موجودی فقط‌خواندنی نشان داد Ubuntu 26.04.1 و حدود ۳۵ گیگابایت فضای آزاد وجود دارد و سرویس وب یا PostgreSQL قبلی فعال یا نصب نبود. Nginx و Gunicorn با `avg.service` نصب شدند؛ فقط پورت‌های ۲۲، ۸۰ و ۴۴۳ عمومی گوش می‌دهند. PostgreSQL و Gunicorn به localhost محدودند. فایروال محلی از پیش غیرفعال بود و تغییری در آن داده نشد.
- **پایگاه تولید:** PostgreSQL 18.6، نام دیتابیس `avg_production`، کاربر اختصاصی `avg` با اتصال محلی peer. پیش از migration، dump خالی در `/var/backups/avg/pre-migrate-empty-20261130.dump` تهیه و ساختار آن خوانده شد. تمام migrationها از جمله `club.0005` موفق شدند؛ `makemigrations --check --dry-run` بدون تغییر بود. `check --deploy` دو هشدار W005 و W021 برای HSTS زیردامنه‌ها/preload دارد که برای جلوگیری از اثر بر زیردامنه‌های دیگر عمداً فعال نشده‌اند.
- **تست:** همهٔ ۲۰ تست Django همین release روی دیتابیس PostgreSQL آزمایشی جدا در سرور موفق شدند. سایت واقعی در مرورگر برای FR/EN/DE/FA و `dir=rtl` فارسی، لوگو و CSS بررسی شد. `/admin/` و `/dashboard/` روی هر دو میزبان عمومی 404 و صفحهٔ ورود پنل 200 بود؛ داشبورد ناشناس پنل به ورود هدایت شد. درخواست مسیر مستقیم نمونهٔ media خصوصی و شناسهٔ ناموجود media نیز 404 داد، اما چون تولید فاقد فایل پیش‌نویس واقعی است این دو پاسخ به‌تنهایی آزمون فایل خصوصی موجود نیستند.
- **بکاپ:** `avg-backup.timer` روزانه فعال است؛ یک snapshot دیتابیس و media با hash و کنترل ساختار در `/var/backups/avg/backup-CGkaHIt0/` موفق شد. بازیابی آن در دیتابیس جدا `avg_restore_check_20261130` شمار `26|1|0|0` برای migration/ClubSettings/Match/Player را با مبدأ تطبیق داد. آرشیو media استخراج شد اما media تولید خالی بود، پس بازیابی عکس واقعی در تولید هنوز آزمایش نشده است. این backupها روی همان دیسک هستند و بکاپ خارج از سرور هنوز لازم است. راه بازگشت: [ROLLBACK_FA.md](./deployment/ROLLBACK_FA.md) و `/srv/avg/ROLLBACK_FA.md` روی سرور؛ این نخستین release است و کد قبلی برای بازگشت وجود ندارد.
- **محدودیت‌های باقی‌مانده:** هیچ حساب مدیر یا مسابقه/بازیکن آزمایشی در تولید ساخته نشد. ساخت حساب مدیر و آزمون ورود و OTP واقعی نیازمند ورود تعاملی مالک است؛ جدول ست‌ها، پوستر و لینک نقشهٔ بازی واقعی نیز پس از ثبت محتوای واقعی باید آزموده شوند. صفحهٔ ورود پنل هنوز همهٔ متن‌هایش در چهار زبان کامل نیست. DNS/email تغییر نکرد؛ وضعیت Full (strict) در Cloudflare از این محیط قابل تأیید یا تغییر نبود و باید در حساب Cloudflare تنظیم/بررسی شود.

بخش‌های قدیمی زیر تاریخچهٔ پیش از استقرار هستند و وضعیت کنونی را این بخش مشخص می‌کند.

## بررسی استقرار اصلی — وضعیت در انتظار دسترسی SSH

به‌روزرسانی: کاربر SSH اکنون `root` اعلام شده است. تلاش اتصال با `StrictHostKeyChecking=yes` متوقف شد، زیرا کلید میزبان این IP در `known_hosts` ثبت و مستقلاً تأیید نشده بود. سرور SSH پاسخ داد، اما هیچ دستور راه‌دور یا احراز هویتی اجرا نشد. تأیید مستقل اثرانگشت میزبان از کنسول Hetzner برای ادامه لازم است.

- **انتشار انجام نشده است.** برای `avgvolley.ch` و `panel.avgvolley.ch` پاسخ عمومی A برابر `91.107.253.149` و برای `www.avgvolley.ch` پاسخ CNAME برابر `avgvolley.ch` دریافت شد. سرورهای نام Cloudflare هستند. نتیجهٔ DNS با DNS-only سازگار است ولی وضعیت proxy پنل Cloudflare و Full (strict) از DNS به‌تنهایی تأیید نمی‌شود. اتصال بیرونی HTTP/HTTPS روی ۸۰/۴۴۳ برقرار نشد؛ گواهی و تمدید بررسی نشده‌اند.
- SSH agent کلید دارد؛ در بررسی اولیه نام کاربر/alias پیدا نشد و سپس کاربر `root` را اعلام کرد. کلید میزبان IP در known_hosts ثبت نبود؛ بنابراین موجودی سیستم‌عامل، پورت‌ها، سرویس‌ها، وب‌سرور، پایگاه تولید و بکاپ/rollback سرور **بررسی نشده‌اند**. هیچ تغییری در سرور، DNS، firewall یا ایمیل انجام نشد.
- دو نقص امنیتی محلی رفع شد: OTP برای مسیرهای زبان‌دار پنل و admin نیز اجباری است؛ دسترسی مدیر به media پیش‌نویس علاوه بر نقش، OTP تأییدشده و میزبان پنل می‌خواهد. بازیابی اکنون رمز حساب و کد بازیابی یک‌بارمصرف را با هم می‌خواهد و مصرف کد از طریق UPDATE شرطی انجام می‌شود. ۲۰ تست Django و آزمون مرورگر ایزوله OTP/بازیابی موفق شدند.
- production در نبود secret، URL PostgreSQL، فهرست میزبان‌ها یا CSRF origins صریح خطا می‌دهد؛ STATIC_ROOT، validators رمز، gunicorn لینوکس و فونت جایگزین پوستر برای Linux آماده شدند. `check --deploy` محلی با مقادیر آزمایشی ۲ هشدار W005/W021 داشت؛ HSTS شامل همهٔ زیردامنه‌ها و preload عمداً تا بررسی HTTPS سایر زیردامنه‌ها فعال نشده‌اند.
- آزمون‌های PostgreSQL، بازیابی backup و هم‌زمانی ثبت‌شده در بخش زیر **مربوط به اجرای محلی قبلی** و پیش از migration 0005 هستند، نه تولید و نه نسخهٔ فعلی. migration، PostgreSQL و backup تولید، collectstatic، سرویس systemd، reverse proxy، HTTPS، renew، کنترل عمومی رسانه و آزمون بیرونی هنوز انجام نشده‌اند. برای جلوگیری از افشای media پیش‌نویس، وب‌سرور آینده نباید کل MEDIA_ROOT را مستقیم منتشر کند.
- راه ادامه: تأیید اثرانگشت میزبان از کنسول مستقل Hetzner؛ سپس ابتدا فقط موجودی سرور خوانده شود. در Cloudflare پس از تأیید HTTPS مبدأ باید Full (strict) فعال شود؛ دسترسی به پنل Cloudflare در این مرحله موجود نبود.

## هویت Afghan Volleyball Genève و آزمون استقرار محلی — ۳۰ نوامبر ۲۰۲۶

### ساخته و آزموده

- نام عمومی در سایت «Afghan Volleyball Genève»، کوتاه‌نام «AVG» و نام ثبت‌شده در Swiss Volley «Afghan Volley Genève» است. منبع بررسی‌شده: <https://www.volleyball.ch/fr/game-center/club/901025/team/14137> (تیم 2L M). منبع بازی نمونهٔ فدراسیون: <https://www.volleyball.ch/fr/game-center/game/418170>.
- migration `club.0005_clubsettings_profile_content` فیلدهای معرفی FR/EN/DE/FA و لوگو را به `ClubSettings` افزود. متن اولیه فقط برای فیلدهای خالی درج می‌شود؛ اجرای دوباره، ویرایش بعدی مدیر را بازنویسی نمی‌کند.
- مدیر از «مدیریت → Edit club profile» (`/dashboard/club/edit/`) نام، کوتاه‌نام، لوگو، ایمیل، پیوند Swiss Volley و چهار معرفی مستقل را ویرایش می‌کند. هر فیلد معرفی زبان محتوای خودش را دارد؛ ویرایش فارسی، فرانسه را عوض نمی‌کند. ذخیرهٔ این فرم فوراً در سایت عمومی دیده می‌شود و پیوند «View on website» دارد.
- لوگوی تحویل‌شده در سربرگ و معرفی صفحهٔ اول به‌عنوان fallback محلی استفاده می‌شود: `static/club/img/avg-logo.jpeg`. faviconهای بررسی‌شدهٔ 16×16 و 32×32 نیز در همان پوشه‌اند.
- QA مرورگر ایزوله `e2e/RUN_BROWSER_SANDBOX.ps1` با دیتابیس و media جدا اجرا شد. `e2e/verify_branding_ui.py` در viewportهای 390، 768 و 1440 برای خانه و جزئیات مسابقه مقدار `clientWidth=scrollWidth` ثبت کرد؛ لوگو و جدول ست‌ها حاضر بودند. انتخاب‌گر واقعی روی همان مسابقه به FR/EN/DE/FA رفت و به‌ترتیب `lang=fr/en/de/fa` و `dir=ltr/ltr/ltr/rtl` را ثبت کرد.
- شواهد این اجرا: `artifacts/browser-runs/ff92ab2695034204ba52edf2671c417c/branding-ui-evidence.json`، `home-fr-390.png`، `home-fr-768.png`، `home-fr-1440.png`، `match-fr-390.png`، `match-fr-768.png`، `match-fr-1440.png` و `match-fa-390.png`.
- `manage.py makemigrations --check --dry-run`: بدون migration معوق؛ `manage.py test club -v 1`: **۱۹ موفق**؛ `manage.py check`: موفق. `check --deploy` با تنظیمات production، hostها و کلید محلی موقت: بدون هشدار. `check --deploy` با تنظیمات توسعه عمداً ۷ هشدار HTTPS/DEBUG دارد و معیار استقرار نیست.

### ساخته ولی تأییدنشده

- پنل اختصاصی، OTP، کد بازیابی یک‌بارمصرف، جداسازی میزبان و media خصوصی در QA مستقل پیشین پوشش دارند؛ آزمون جامع جدیدِ «مدیر فارسی از راهنما تا ایجاد بازی، تصویر، معرفی و انتشار» پس از این تغییر هویت هنوز یک‌جا تکرار نشده است.
- PostgreSQL واقعی و backup/restore با شاهد `artifacts/postgres-qa/9d81f0fbbdbd/restore-verification.json` قبلاً PASS شده‌اند؛ migration تازهٔ 0005 هنوز روی همان پایگاه QA اجرا نشده و باید پیش از استقرار staging اجرا شود.

### تکمیل‌نشده

- پنل اکنون از کارت Content به فرم‌های `dashboard/stories/`، `dashboard/media/` و `dashboard/sponsors/` می‌رسد و ساخت مورد تازه را بدون Django Admin ممکن می‌کند؛ ویرایش/حذف موردهای موجود و ترجمهٔ مستقل داستان‌ها هنوز تجربهٔ اختصاصی کامل ندارند.
- پیش از استقرار آزمایشی واقعی همچنان اتصال PostgreSQL staging، دامنه/HTTPS/CSRF واقعی و ایمیل باشگاه باید پیکربندی و آزموده شوند؛ هیچ اتصال Hetzner، DNS، ایمیل یا انتشار عمومی انجام نشد.

**حکم فعلی: آمادهٔ استقرار آزمایشی مشروط** — مسیر مسابقه، نتیجه، چهار زبان عمومی، هویت و ویرایش معرفی/لوگو قابل استفاده‌اند؛ تکمیل فرم‌های اختصاصی داستان/رسانه/حامی و اجرای migration 0005 روی PostgreSQL staging شرط تحویل کامل مدیریت محتوای باشگاه است.

## PostgreSQL QA — اجرای موجود و اعتبارسنجی بازیابی (۳۰ نوامبر ۲۰۲۶)

- اجرای PostgreSQL موجود در `artifacts/postgres-qa/9d81f0fbbdbd/` تا پیش از کنترل نهایی بازیابی موفق بود: migration و `manage.py check` موفق شدند و مجموعهٔ `club.tests` با **۱۸ موفق و ۰ ناموفق** تمام شد.
- شاهد واقعی هم‌زمانی همان اجرا در `flow.json` است: مسابقهٔ `qa-concurrent-152814374594` یک نسخهٔ منتشرشده با نتیجهٔ **۳–۰** و یک نسخهٔ نتیجه دارد؛ از دو ذخیرهٔ هم‌زمان، یکی ذخیره شد و دیگری با `ValidationError` مربوط به تغییر مدیر دیگر رد شد. بنابراین بازنویسی خاموش در این اجرا رخ نداده است.
- dump و هر دو نسخهٔ فایل رسانه در همان اجرا باقی‌اند: `database.dump`، `media-source/players/qa-photo.txt` و `media-restored/players/qa-photo.txt`.
- **بازیابی database و media: PASS واقعی.** اجرای فقط‌خواندنی `e2e/RUN_POSTGRES_QA.ps1 -VerifyExistingRunId 9d81f0fbbdbd` روی PostgreSQL محلی `localhost:5432` موفق شد؛ role متصل `avg_local_qa` با `CREATEDB=true` تأیید شد. `verify_postgres_flow --verify-evidence` بدون ساخت دادهٔ تازه، شناسهٔ مسابقه، نتیجهٔ منتشرشده، شمار revision و SHA-256 فایل رسانهٔ مبدأ/بازیابی‌شده را تطبیق داد و خروجی PASS ساخت. جزئیات بدون راز در `artifacts/postgres-qa/9d81f0fbbdbd/restore-verification.json` ذخیره شده است.

## اجرای واقعی فرم سالن و بررسی PostgreSQL ویندوز — ۳۰ نوامبر ۲۰۲۶

### ساخته و آزموده

- آزمون مرورگر sandbox از راهنمای داخل پنل وارد فرم سالن شد، URL نامعتبر ثبت کرد، پیام خطای Django کنار فیلد را دید و همان مقدار واردشده را پس از POST حفظ‌شده یافت. سپس URL معتبر را ذخیره کرد و در نشست ناشناسِ میزبان عمومی، دکمهٔ «مسیریابی» صفحهٔ `browser-sandbox` دقیقاً همان مقصد ذخیره‌شده را داشت. شاهد قابل‌تکرار: `e2e/RUN_BROWSER_SANDBOX.ps1` و `e2e/verify_security_sandbox.py`؛ خروجی واقعی: `venue guide/form/public map: PASS`.
- علت اصلاح‌شده: اعتبارسنجی native مرورگر برای `type=url` ارسال POST را متوقف می‌کرد، پس خطای کنار فیلد دیده نمی‌شد. فرم‌های غنی پنل اکنون `novalidate` دارند تا اعتبارسنجی و پیام نگهدارندهٔ مقدار از Django ارائه شود.
- بعد از اصلاح: `manage.py test club.tests -v 1` = **۱۸ موفق**؛ `manage.py check` = موفق.

### PostgreSQL

بررسی واقعی ویندوز انجام شد: هیچ service با نام `postgres*`، هیچ مسیر `C:\Program Files\PostgreSQL` یا `C:\Program Files (x86)\PostgreSQL`، و هیچ `psql`، `pg_dump` یا `pg_restore` در PATH یافت نشد. بنابراین PostgreSQL روی این دستگاه نصب/قابل‌استفاده نیست و ساخت دیتابیس، migration، آزمون هم‌زمانی و backup/restore با صداقت اجرا نشده‌اند.

برای ادامه، PostgreSQL for Windows (server و command-line tools) نصب شود. در مرحلهٔ نصب فقط حضور شما برای انتخاب رمز ابرکاربر PostgreSQL و در صورت درخواست، پورت لازم است؛ رمز را به گزارش یا کد پروژه وارد نکنید. بعد از نصب و اجرای service، من یک database و role مستقل staging می‌سازم، `AVG_DATABASE_URL` را فقط برای همان فرایند تنظیم می‌کنم، migration/test و backup/restore را اجرا می‌کنم.

## آماده‌سازی استقرار آزمایشی — ۳۰ نوامبر ۲۰۲۶

| مورد | نتیجهٔ واقعی |
|---|---|
| آزمون مرورگر | [RUN_BROWSER_SANDBOX.ps1](./e2e/RUN_BROWSER_SANDBOX.ps1) در هر اجرا شناسه، دیتابیس SQLite، media-root، پورت و رمز موقت تصادفی تازه می‌سازد. سپس [verify_security_sandbox.py](./e2e/verify_security_sandbox.py) در مرورگر ورود TOTP، نمایش کدهای بازیابی بدون ثبت‌شدنشان، خروج، ورود با یک کد بازیابی و رد همان کد در تلاش دوم را آزمود: PASS. |
| PostgreSQL آزمایشی | درایور `psycopg 3.3.9` نصب و `AVG_DATABASE_URL` برای PostgreSQL در تنظیمات پیاده شد. این رایانه هیچ `docker`، `psql`، `pg_dump` یا `pg_restore` و هیچ سرویس PostgreSQL قابل اتصال ندارد؛ بنابراین migration، تست هم‌زمانی و backup/restore واقعی PostgreSQL **اجرا و تأیید نشده‌اند**. |
| هم‌زمانی نتیجه | جلوگیری از بازنویسی پنهان در منطق revision/version موجود است و `test_stale_editor_is_rejected` در مجموعهٔ ۱۷ تست SQLite موفق است؛ معادل PostgreSQL هنوز نیازمند سرویس staging است. |
| SEO چندزبانه | canonical و `hreflang` با origin میزبان عمومی افزوده شد؛ sitemap اکنون URLهای عمومی چهار زبان مسابقه را تولید می‌کند و به panel host اشاره نمی‌کند. `manage.py test club.tests -v 1`: ۱۷ موفق؛ `manage.py check`: موفق. |
| راهنمای سالن | مسیر راهنما → فرم سالن در محیط توسعه وجود دارد. اعتبارسنجی URL در همان فیلد و حفظ سایر مقدارهای فرم در Django انجام می‌شود؛ اجرای تغییر‌دهندهٔ کامل در مرورگر باید فقط در sandbox تازه انجام شود و هنوز جداگانه ثبت نشده است. |

### آمادگی Hetzner staging

کد برای اتصال محیطی PostgreSQL با `AVG_DATABASE_URL`، cookie میزبان-محدود، hostهای جدا و اجرای migration آماده است. پیش از استقرار آزمایشی هنوز باید: یک PostgreSQL staging واقعی، backup/restore با `pg_dump`/`pg_restore`، دامنه و گواهی HTTPS، `DJANGO_ALLOWED_HOSTS` و `DJANGO_CSRF_TRUSTED_ORIGINS` واقعی، و ایمیل باشگاه/بازیابی عملیاتی فراهم شوند. هیچ DNS، ایمیل یا سرور Hetzner در این مرحله تغییر نکرد.

## به‌روزرسانی امنیت و آزمون محلی — ۳۰ نوامبر ۲۰۲۶

| سناریو | نتیجهٔ واقعی |
|---|---|
| جداسازی آزمون مرورگر | `AVG_DB_PATH` و `AVG_MEDIA_ROOT` افزوده شد؛ `e2e/RUN_BROWSER_SANDBOX.ps1` فقط `artifacts/browser-sandbox.sqlite3` و media هم‌نام را می‌سازد و `db.sqlite3`/`media` توسعه را لمس نمی‌کند. آغاز کار: تنها فصل `Local 2026–27` فعال بود؛ فصل فعال قبلی قابل تشخیص نبود و حدس زده نشد. |
| 2FA و بازیابی | ورود پنل پس از رمز به `/dashboard/two-factor/` می‌رود؛ OTP برای dashboard/admin اجباری است. کدهای بازیابی هش‌شده و یک‌بارمصرف‌اند. آزمون مرورگر sandbox OTP را تکمیل کرد؛ `test_recovery_code_is_consumed_once` مصرف دوم را رد کرد. رمز یا کد ثبت نشده است. |
| MediaAsset | فایل پیش‌نویس برای ناشناس ۴۰۴، برای مدیر مجاز قابل دیدن در preview، و پس از انتشار برای public قابل دریافت و نمایش است. شاهد: `test_private_media_requires_manager_and_public_media_requires_published_revision`. |
| آزمون | `manage.py test club.tests -v 1`: ۱۷ موفق؛ `manage.py check`: موفق؛ `e2e/verify_security_sandbox.py`: ۴۰۴ میزبان عمومی، OTP و عرض موبایل موفق. |

راهنمای محلی چهارزبانه: `http://panel.localhost:8012/dashboard/help/`. فرم سالن URL نامعتبر را کنار همان فیلد نشان می‌دهد و مقدارهای دیگر را نگه می‌دارد؛ لینک معتبر از صفحهٔ عمومی خوانده می‌شود. آزمون تغییر‌دهندهٔ مرورگر سالن باید در sandbox انجام شود.

موارد باز: PostgreSQL، SEO چندزبانه (hreflang/canonical/structured data)، و انتقال تمام متن‌های قدیمی به catalog استاندارد Django. بازیابی end-to-end مرورگر فقط در sandbox تازه قابل تکرار است، زیرا کد بازیابی ذاتاً مصرف‌شدنی است.

## به‌روزرسانی شواهد محلی — 2026-11-30

### زبان و بازطراحی — یافتهٔ واقعی

- آزمایش واقعی با کلیک روی `<select>` قابل‌مشاهده از خانه انجام شد: انتخاب «فارسی» URL را به `/fa/` تغییر می‌داد و مقدار selector نیز `fa` می‌شد، اما پیش از اصلاح `document.documentElement.lang` خالی، `dir=ltr` و متن خانه فرانسوی بود. بنابراین مشکل از کلیک انتخاب‌گر یا مسیر نبود.
- علت‌ها: `django.template.context_processors.i18n` در تنظیمات نبود، catalogهای ترجمهٔ کامپایل‌شده وجود نداشتند و چند قالب متن ثابت داشتند. context processor، `LOCALE_PATHS` و catalogهای Django برای fr/en/de/fa افزوده شدند. بازبینی پاسخ محلی اکنون `<html lang="fa" dir="rtl">` و متن‌های فارسی منو/خانه را نشان می‌دهد.
- صفحهٔ خانه و جزئیات مسابقه با تابلوی سرمه‌ای `#12243A`، کاغذ گرم `#FAF8F3`، دکمهٔ نارنجی `#FF7849` و خطوط زمین والیبال بازطراحی شدند؛ هویت بصری در فرم امتیاز با برگهٔ امتیاز دو تیمی ادامه دارد. دارایی ساختگی افزوده نشده است.
- شواهد پیشین: `artifacts/score-mobile-fa-390-v2.png` و `artifacts/score-mobile-fr-390-v2.png`؛ پوسترها: `artifacts/result-before-3-2.png` و `artifacts/result-after-3-0-fa.png`. بخش Playwright تکرارپذیر: `e2e/mobile-score.spec.mjs`؛ هنوز اجرای مستقل آن به نصب Playwright محلی نیاز دارد.
- پوشش فعلی آزمون: `manage.py test club.tests` = ۱۰ موفق و `manage.py check` بدون خطا. PostgreSQL، 2FA اجباری، رسانهٔ خصوصی و SEO چندزبانه همچنان تکمیل‌نشده‌اند.

### ادامهٔ پنل مدیر

- فرم ثبت نتیجهٔ اختصاصی در چهار زبان به‌روزرسانی شد: برچسب میزبان/میهمان، راهنما، پیش‌نمایش، انتشار و پیام موفقیت از زبان جاری خوانده می‌شوند. بازبینی مرورگر تازه نشان داد فارسی «میزبان/میهمان» و فرانسوی «Domicile/Extérieur» را روی همان شناسهٔ مسابقه نشان می‌دهند.
- شاهد فارسی تازه: `artifacts/score-mobile-fa-390-v2.png`؛ آدرس `http://127.0.0.1:8012/fa/dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/score/`.
- اندازه‌گیری همان لحظهٔ فارسی: innerWidth=390، clientWidth=375، scrollWidth=399، DPR=1، ستون فرم=`287px` (تک‌ستونی)، حد چپ ۰ و حد راست ۳۷۵، دکمهٔ ذخیره موجود است. عنوان بلند مسابقه با `overflow-wrap:anywhere` اصلاح شد؛ دیگر عنصر معمولی از دو لبه بیرون نمی‌زند. با وجود آن، نسبت scrollWidth/clientWidth در مرورگر میزبان ۲۴px باقی است در حالی‌که هیچ عنصر محتوا از clientWidth خارج نیست؛ این ناسازگاری compositor باید پیش از پذیرش نهایی موبایل با مرورگر محلی واقعی دوباره اجرا شود.
- پنل اختصاصی مدیر برای فصل، بازیکن و عضویت افزوده شد: `/dashboard/roster/`؛ صفحهٔ عمومی فهرست: `/players/`. شماره و پست اکنون در Membership و مقید به فصل‌اند؛ آزمون ثابت می‌کند شمارهٔ فصل جدید شمارهٔ فصل قبلی را تغییر نمی‌دهد.
- وضعیت آزمون: ۱۰ آزمون Django موفق، `makemigrations --check --dry-run` بدون تغییر و `manage.py check` بدون خطا.
- تست browser قابل‌تکرار در `e2e/mobile-score.spec.mjs` افزوده شد؛ در این محیط اجرا نشد زیرا `npx`/Playwright محلی وجود ندارد. اجرای تعاملی موجود همچنان اختلاف ۲۴px را نشان می‌دهد، بنابراین معیار سخت `scrollWidth <= clientWidth + 1` هنوز تأییدشده نیست.

- آزمون بازگشت انتشار `test_public_result_poster_stays_on_published_revision_until_republish` افزوده شد. `manage.py test club.tests`: ۷ موفق؛ `manage.py check`: بدون خطا.
- آزمون ثابت می‌کند پیش‌نویس ۳–۰ صفحهٔ عمومی، کارت خانه و PNG نتیجهٔ منتشرشدهٔ ۳–۲ را تغییر نمی‌دهد و پس از انتشار، هر سه ۳–۰ می‌شوند.
- PNGهای واقعی: `artifacts/result-before-3-2.png` (۱۰۸۰×۱۹۲۰، `avg_score=3 – 2`، revision 1) و `artifacts/result-after-3-0-fa.png` (۱۰۸۰×۱۹۲۰، `avg_score=3 – 0`، revision 2). متادیتای PNG برای راستی‌آزمایی افزوده شده است. PNG فارسی پس از بازکردن، برچسب «نتیجه»، نام کامل تیم میهمان و ۳–۰ را نشان می‌دهد.
- اندازه‌گیری screenshot تازه در فرانسه و فارسی با درخواست viewport=390×844,dpr=1: `innerWidth=390`، `clientWidth=375`، `scrollWidth=399`، `dpr=1`. تصاویر واقعاً ۳۹۰×۸۴۴ هستند: `artifacts/score-mobile-fr-390.png` و `artifacts/score-mobile-fa-390.png`.
- مانع دقیق موبایل: فراخوانی ارزیابی بعدیِ همان ابزار، بدون تغییر درخواست، layout viewport را ۱۰۲۴ و grid را دو ستونه برگرداند؛ عکس ۳۹۰ خروجی compositor است و اثبات breakpoint قطعی نیست. CSS پروژه در media query فرم را تک‌ستونی می‌کند؛ overflow:hidden عمومی افزوده نشده است.
- مسیرهای همان مسابقه: FR `/dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/score/`، EN `/en/dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/score/`، DE `/de/dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/score/` و FA `/fa/dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/score/`.
- ترجمهٔ کامل چهارزبانه هنوز تکمیل نیست: بازبینی واقعی فرم فارسی همچنان `Home · set 1` و `Away · set 1` را نشان داد. پنل اختصاصی فصل/بازیکن/رسانه/حامی، PostgreSQL، 2FA اجباری و رسانهٔ خصوصی نیز تکمیل‌نشده‌اند.

تاریخ: ۲۹ نوامبر ۲۰۲۶ — این گزارش نتیجهٔ اجرای محلی است، نه انتشار عمومی.

## به‌روزرسانی محلی ۳۰ نوامبر ۲۰۲۶ — انتخاب زبان، فرم امتیاز و ظاهر

### علت واقعی و اصلاح

انتخاب‌گر قابل‌دیدن زبان قبلاً cookie را عوض می‌کرد، اما `next` با پیشوند زبان قبلی به همان URL بازمی‌گشت؛ بنابراین پس از English، انتخاب Deutsch یا فارسی عملاً انگلیسی می‌ماند. همچنین LocaleMiddleware برای URL بدون پیشوند، `Accept-Language` مرورگر را بر زبان پیش‌فرض فرانسوی مقدم می‌کرد. مسیر `i18n/setlang/` اکنون با `switch_language` مسیر را نرمال می‌کند، شناسهٔ مسابقه/پنل و query را حفظ می‌کند و cookie را می‌نویسد؛ middleware نیز فرانسوی را در بازدید اول پیش‌فرض نگه می‌دارد. `lang` و `dir` از زبان فعال در `base_v3.html` می‌آیند.

برای نصب تازه، وابستگی `polib` و دستور `python manage.py compile_locales` ثبت شده است؛ این دستور چهار catalog در `locale/` را به `.mo` تبدیل می‌کند. خطای واقعی ۲۵–۲۴ نیز با همان rule مدل `SetScore` اعتبارسنجی می‌شود، روی هر دو فیلد همان ست می‌ماند و مقدار واردشده حفظ می‌شود.

### آزمون مرورگر محلی قابل‌تکرار

اسکریپت `e2e/verify_local_ui.py` با Chromium محلی Playwright اجرا شد. انتخاب زبان با `<select>` قابل‌دیدن و submit طبیعی فرم انجام شد، نه با بازکردن مستقیم URL یا POST جاوااسکریپت. شاهد کامل ماشین‌خوان: `artifacts/local-ui-evidence.json`.

| صفحه × زبان | نتیجهٔ مرورگر |
|---|---|
| مسابقهٔ `browser-five-set` × Français | `/matches/browser-five-set/`، `lang=fr`، `dir=ltr` |
| همان مسابقه × English | `/en/matches/browser-five-set/`، `lang=en`، `dir=ltr` |
| همان مسابقه × Deutsch | `/de/matches/browser-five-set/`، `lang=de`، `dir=ltr` |
| همان مسابقه × فارسی | `/fa/matches/browser-five-set/`، `lang=fa`، `dir=rtl` |
| فرم پنل همان شناسه × چهار زبان | هر چهار URL بالا با مسیر `dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/score/`، زبان و جهت درست؛ زبان پنل در context جدا از صفحهٔ عمومی آزموده شد. |

در viewport واقعی ۳۹۰×۸۴۴ و DPR=1، فرم فرانسوی و فارسی هر دو `innerWidth=390`، `clientWidth=390` و `scrollWidth=390` داشتند. دکمهٔ واقعی ذخیره/پیش‌نمایش clickable بود. خطای ۲۵–۲۴ در چهار زبان دیده شد: FR، EN، DE و فارسی؛ مقدار `24` پس از submit در ورودی باقی ماند. برای حذف overflow، link دسترس‌پذیری Skip از مختصات منفی به الگوی clipped استاندارد تبدیل شد و عنوان بلند فرم فقط در همان عنوان wrap می‌شود؛ `overflow:hidden` عمومی به کار نرفته است.

### تصاویر فعلی طراحی

- خانه: `artifacts/home-fr-390.png`، `artifacts/home-fr-768.png`، `artifacts/home-fr-1440.png`
- صفحهٔ مسابقه: `artifacts/match-fr-390.png`، `artifacts/match-fr-768.png`، `artifacts/match-fr-1440.png`
- فرم واقعی با خطای ۲۵–۲۴: `artifacts/score-fr-390.png` و `artifacts/score-fa-390.png`

۱۲ آزمون Django و `manage.py check` همگی موفق بودند. این نوبت فقط محیط محلی را تغییر داد و هیچ انتشار عمومی انجام نشد.

### وضعیت صادقانهٔ باقی‌مانده

### به‌روزرسانی وضعیت مسابقه — ۳۰ نوامبر ۲۰۲۶

### جداسازی محلی سایت و پنل — ۳۰ نوامبر ۲۰۲۶

دو نام میزبان محلی مستقل و آزموده‌شده‌اند: `http://public.localhost:8012/` برای هوادار و `http://panel.localhost:8012/dashboard/login/` برای مدیر. middleware سمت‌سرور روی میزبان عمومی برای `/admin/`، `/dashboard/`، login و preview خصوصی 404 می‌دهد؛ روی میزبان پنل هم صفحه‌های هواداری 404 هستند. کوکی نشست مدیر host-only است (`SESSION_COOKIE_DOMAIN=None`) و آزمایش مرورگر نشان داد نشست `panel.localhost` به context ناشناس عمومی نرفت.

صفحهٔ اول پنل فارسی اقدام‌های ثبت نتیجه، تغییر عکس بازیکن، ویرایش تیم، ویرایش سالن/نقشه و پیوند راهنما را دارد. فرم تصویر، تصویر فعلی، انتخاب فایل گوشی، محدودیت JPG/PNG/WebP تا ۵MB و پیام موفقیت با پیوند «View on website» دارد. فرم سالن placeholder واقعی، اعتبارسنجی URL و دکمهٔ بازکردن نقشه دارد. راهنمای عملی در `/dashboard/help/` و از فرم‌ها قابل دسترسی است و نسخه‌های FR/EN/DE/FA برای عکس، بازیکن/فصل، بازی/ست، سالن/نقشه، ترجمه و تغییر دیده‌نشدن دارد. شواهد Playwright: `e2e/verify_host_split.py`.

تصویرهای واقعی گوشی: `artifacts/panel-home-fa-390.png`، `artifacts/panel-help-photo-fa-390.png` و `artifacts/panel-photo-success-fa-390.png`. آزمون همان سناریو، تصویر بازیکن را از نشست ناشناس در سایت عمومی دید و دسترسی preview را در public host با 404 بست. README شامل دو URL محلی، نام‌های production آینده `avgvolley.ch` / `panel.avgvolley.ch` و مراحل TLS/CSRF است.

باقی‌ماندهٔ صریح: ورود دومرحله‌ای اجباری و recovery flow واقعی هنوز پیاده نشده‌اند؛ بنابراین انتشار production تا تکمیل آن و بازبینی HTTPS/CSRF واقعی مجاز نیست. رسانهٔ عمومی player photo در محیط توسعه از `MEDIA_URL` سرو می‌شود؛ سیاست private media برای `MediaAsset` هنوز جداگانه پیاده نشده است.

مقدارهای ذخیره‌شدهٔ `scheduled`، `postponed`، `cancelled` و `finished` تغییر نکردند. لایهٔ ارائهٔ مشترک `club/presentation.py` اکنون آن‌ها را به‌ترتیب برای FR/EN/DE/FA برچسب می‌زند و همان برچسب در خانه، جزئیات، فهرست پنل و PNG پوستر استفاده می‌شود. نمونهٔ محلی لغوشده با slug `browser-cancelled` فقط در دیتابیس محلی ایجاد شد و هیچ انتشار خارجی صورت نگرفت.

آزمون مرورگر `e2e/verify_status_labels.py` از کنترل زبان قابل‌دیدن استفاده کرد و برای بازی پایان‌یافتهٔ `browser-five-set` و بازی لغوشدهٔ `browser-cancelled` چهار زبان را بررسی کرد. شاهد: `artifacts/status-label-evidence.json` و ۸ PNG دانلودشدهٔ `artifacts/status-<language>-<state>.png`. metadata پوستر شامل `avg_status` (مقدار داخلی) و `avg_status_label` (متن ارائه) است. نتیجهٔ نمونه: `finished → Terminé / Finished / Beendet / پایان‌یافته` و `cancelled → Annulé / Cancelled / Abgesagt / لغوشده`.

آزمون موبایل و تغییر زبان دوباره اجرا شد: `e2e/verify_local_ui.py`؛ در هر چهار زبان فرم امتیاز `390×844` با `clientWidth=scrollWidth=390` و دکمهٔ ذخیرهٔ قابل‌کلیک تأیید شد. ۱۴ آزمون Django و `manage.py check` نیز موفق‌اند.

هستهٔ مسیر مسابقه، وضعیت‌ها، فرم ثبت ست و انتخاب زبان چهارگانه آزموده شد؛ اما ترجمهٔ همهٔ متن‌های قدیمیِ صفحه‌های ثانویه هنوز کامل نیست و باید پیش از ادعای «تمام رابط چهارزبانه» به catalog استاندارد منتقل شود. PostgreSQL، ورود دومرحله‌ای اجباری، رسانهٔ خصوصی و SEO چندزبانه نیز همچنان تکمیل‌نشده‌اند.

## پیوندهای محلی و ورود

- خانه: `http://127.0.0.1:8012/`
- بازی پنج‌سته: `http://127.0.0.1:8012/matches/browser-five-set/`
- بازی فارسی: `http://127.0.0.1:8012/fa/matches/browser-five-set/`
- پنل اختصاصی: `http://127.0.0.1:8012/dashboard/login/`
- پنل Django: `http://127.0.0.1:8012/admin/`

سرور با مفسر `.venv\\Scripts\\python.exe` روی پورت 8012 باز مانده است. پاسخ بازی با AVG، نام بلند حریف و ۳–۲ از همین دیتابیس تأیید شد. ورود محلی آزمون: `avg_manager` / `[حذف شد]` با نقش Sports manager. این حساب صرفاً محلی است و باید پیش از انتشار حذف یا رمز آن عوض شود. دستور `create_local_manager` هیچ رمز پیش‌فرضی در کد ندارد.

## نیازها و وضعیت

| نیاز | وضعیت | شاهد |
|---|---|---|
| محیط مستقل و اجرای 8012 | ساخته و آزموده | `.venv` و پاسخ واقعی مسابقه |
| ساخت مسابقه، پنج ست، پیش‌نمایش، انتشار | ساخته و آزموده | `dashboard/` و `browser-five-set` |
| پیش‌نویس بدون تغییر عمومی تا انتشار | ساخته و آزموده | `MatchRevision` و آزمون اختصاصی |
| ویرایش هم‌زمان | ساخته و آزموده | version و آزمون stale editor |
| اعتبارسنجی ست | ساخته و آزموده | خطای واقعی ۲۵–۲۴ و آزمون |
| PNG دعوت/نتیجه ۱۰۸۰×۱۹۲۰ | ساخته و آزموده | دو فایل PNG زیر |
| URL چهار زبان | ساخته ولی تأییدنشده | `/fa/…` همان بازی را حفظ می‌کند؛ ترجمهٔ همهٔ متن‌ها کامل نیست |
| سه نقش مدیر | ساخته ولی تأییدنشده | گروه‌ها و کنترل سمت‌سرور مسیر امتیاز؛ ماتریس کامل تست نشده |
| پنل فصل/بازیکن/داستان/رسانه/حامی | تکمیل‌نشده | فقط تیم، سالن و درخواست پایه موجود است |
| 2FA اجباری، محدودیت ورود، private media، PostgreSQL | تکمیل‌نشده | django-otp نصب است ولی flow اجباری و backend تولیدی نداریم |
| SEO کامل و structured data | تکمیل‌نشده | sitemap پایه وجود دارد |

## آزمون‌ها و بررسی‌ها

`manage.py test` در `.venv` اجرا شد: **۶ آزمون موفق**:

- `test_public_match_and_calendar_work`
- `test_valid_five_set_result`
- `test_invalid_set_is_rejected`
- `test_draft_does_not_change_public_result_until_publish`
- `test_stale_editor_is_rejected`
- `test_home_card_uses_published_revision_not_legacy_sets`

در مرورگر: مدیر وارد شد، مسابقه ساخت، خطای ست نامعتبر ۲۵–۲۴ را دید، نتیجهٔ معتبر ۳–۲ را پیش‌نمایش و منتشر کرد، سپس صفحهٔ عمومی باز شد. سپس یک اصلاح ۳–۰ به‌صورت پیش‌نویس ذخیره شد؛ صفحهٔ عمومی جداگانه همچنان ۳–۲ و پنج ست قدیمی را نمایش داد. پس از انتشار، همان صفحهٔ جداگانه و کارت خانه ۳–۰ را نمایش دادند. آزمون بازگشت کارت خانه نیز اضافه شد. `check` عادی بدون خطا گذشت. `check --deploy` با تنظیمات توسعه ۷ هشدار مورد انتظار دارد؛ با `avg_project.settings_production` و کلید آزمایشی ۵۰+ کاراکتری بدون هشدار گذشت.

## شواهد بازشدنی

- خانهٔ موبایل: `E:/AVG-Volley/artifacts/home-mobile-fa.png`
- فرم واقعی ثبت ست‌ها: `E:/AVG-Volley/artifacts/dashboard-score-390.png`
- نتیجهٔ فارسی: `E:/AVG-Volley/artifacts/public-match-fa.png`
- پوستر دعوت: `E:/AVG-Volley/artifacts/browser-invitation-fa.png`
- پوستر نتیجه: `E:/AVG-Volley/artifacts/browser-result-fa.png`

هر دو پوستر با Pillow باز و PNG با اندازهٔ دقیق ۱۰۸۰×۱۹۲۰ تأیید شدند. نام بلند تیم در مسیر مرورگر و پوستر آزمون شد. شکل‌دهی RTL پوستر فعال است، اما فونت مجاز برند باید پیش از پذیرش بصری نهایی داده شود.

## پیش‌نیاز انتشار

داده‌ها ساختگی‌اند. مدل‌های فصل، بازیکن/عضویت، داستان باشگاه، رسانه و حامی به پنل Django افزوده شده‌اند، اما گردش اختصاصی چهاربانه و آزمون نقش‌به‌نقش آن‌ها تکمیل نشده است. رمز مدیر دیگر از آرگومان خط فرمان دریافت نمی‌شود و `prepare_acceptance_demo` و `create_local_manager` در `DEBUG=False` دادهٔ نمونه/حساب محلی نمی‌سازند. محتوای واقعی باشگاه، مالک نقش‌ها، PostgreSQL، رسانهٔ خصوصی، HTTPS، پشتیبان‌گیری/بازیابی، 2FA واقعی، rate limiting و ترجمهٔ کامل چهار زبان باید پیش از انتشار عمومی تکمیل شوند.
