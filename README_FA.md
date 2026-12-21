# AVG Volley

سایت و پنل مدیریت «افغان والیبال ژنو» به چهار زبان فرانسوی، انگلیسی، آلمانی و فارسی.

## شروع

```sh
make setup      # محیط مجازی، بسته‌ها و دیتابیس
make demo       # اختیاری: دادهٔ نمونهٔ ساختگی و نقش‌های پنل
venv/bin/python manage.py create_local_manager --username me --role "Club manager"
make run
```

- سایت: <http://public.localhost:8012/>
- پنل: <http://panel.localhost:8012/>

در اولین ورود، پنل یک کد QR نشان می‌دهد. آن را با برنامه‌ای مثل Google Authenticator اسکن کنید و کدهای بازیابی را نگه دارید.

## نقش‌ها

| نقش | دسترسی |
|---|---|
| Club manager | همه‌چیز |
| Sports manager | مسابقه، نتیجه، تمرین، بازیکن، تیم، سالن، پیام‌ها |
| Media manager | خبر، رسانه، حامیان، مشخصات باشگاه |

## کار روی کد

- `make -j6 test` تست‌ها، `make e2e` آزمون مرورگر واقعی، `make lint` بررسی کد
- نقشهٔ پروژه و قاعده‌های مهم: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- تنظیمات: [.env.example](.env.example)
- سرور و بازیابی: [deployment/ROLLBACK_FA.md](deployment/ROLLBACK_FA.md)
