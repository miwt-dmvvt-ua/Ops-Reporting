# Ops-Reporting

Система оперативної звітності морського та внутрішнього водного транспорту  
**КП «МПРС»** і **ДП «АМПУ»** (Міністерство з відновлення, інфраструктури та транспорту України / ДМВВТ).

| | URL |
|---|-----|
| Репозиторій | [miwt-dmvvt-ua/Ops-Reporting](https://github.com/miwt-dmvvt-ua/Ops-Reporting) |
| Інструкція користувача | [USER_GUIDE.md](./USER_GUIDE.md) |

---

## Можливості

| Модуль | Опис |
|--------|------|
| **Парольний вхід** | Адмін: `2101`–`2110`; паролі підприємств — в адмінці |
| **Парсинг PDF/DOCX** | Добові МПРС, бюлетені АМПУ, льодові **Л-1 / Л-2 / …** |
| **Календар** | Поточний місяць і сьогодні (Europe/Kyiv) |
| **Дашборди** | KPI АМПУ / МПРС; вкладка **❄ Льодова обстановка** |
| **Алерти** | Закриті канали; індикатор щоденного Л-1 |
| **GIS-карта** | Суліна, Бистре, БДЛК/ХМК, морський коридор |
| **Outlook → Supabase** | `tools/ops_outlook_sync.py` |
| **Довідки Word** | Експорт керівництву з графіками та таблицями |

---

## Швидкий старт (GitHub Pages)

1. Завантажте вміст цього репозиторію в гілку `main`.
2. **Settings → Pages → Source: GitHub Actions** (workflow `.github/workflows/pages.yml`).
3. Після push workflow збере Tailwind, покладе в артефакт лише `index.html`, `.nojekyll`, гайд і CSS, і задеплоїть сайт.

**Локально:** відкрийте `index.html` у браузері (потрібен доступ до CDN: React, Leaflet, Supabase, PDF.js тощо).

**Вхід адміністратора:** пароль — одне з чисел **`2101` … `2110`**.

---

## Структура репозиторію

```text
.
├── index.html                 # SPA (корінь — для GitHub Pages)
├── assets/tailwind.min.css    # Оптимізований Tailwind (purge + minify)
├── css/input.css
├── tailwind.config.js
├── package.json               # npm run build:css / ci
├── scripts/check-css.js
├── scripts/check-app.py
├── .nojekyll
├── README.md
├── USER_GUIDE.md
├── .github/workflows/
│   ├── ci.yml                 # Validate + build CSS
│   └── pages.yml              # Deploy to Pages
├── sql/
│   ├── schema.sql             # Основна схема ops_reporting
│   ├── Ops-Reporting_V2.sql
│   ├── FIX_ICE_AMPU_SLOT.sql  # Л-1 і звичайний АМПУ в один час (06:00)
│   └── FIX_STALE_ICE_REPORTS.sql
├── tools/
│   ├── ops_outlook_sync.py    # Автоімпорт з Outlook
│   ├── schedule_daily_sync.ps1
│   ├── run_sync_once.bat
│   ├── requirements.txt
│   ├── apply_patches.py
│   └── patch_login_page.py    # Патч повноекранної сторінки входу
├── docs/
│   ├── CHANGELOG.md
│   ├── INSTALL.txt
│   └── INSTALL_DAILY.txt
└── patches/
    └── ice-parsing-fix.patch
```

У **Pages** публікуються лише файли з кореня, потрібні для SPA (`index.html`, CSS, `.nojekyll`, README/гайд). Каталоги `sql/`, `tools/`, `docs/`, `patches/` — для адміністраторів і розробки, у статичний сайт не потрапляють.

---

## Supabase

1. Створіть проєкт на [supabase.com](https://supabase.com).
2. **SQL Editor** → виконайте `sql/schema.sql` (за потреби — `sql/Ops-Reporting_V2.sql`).
3. Якщо льодовий **Л-1** і звичайний бюлетень АМПУ мають збігатися за датою/часом (наприклад обидва о 06:00):

```sql
-- див. sql/FIX_ICE_AMPU_SLOT.sql
DROP INDEX IF EXISTS ops_reporting.uq_ops_rep_slot;
-- далі partial unique index (std / ice)
```

4. У застосунку: **Адміністрування** → URL + publishable key → «Підключити та синхронізувати».

---

## Синхронізація з Outlook (Windows)

```powershell
cd tools
pip install -r requirements.txt
$env:OPS_SUPABASE_KEY = "service_role_або_anon_key"

python ops_outlook_sync.py --once
# або щоденно:
.\schedule_daily_sync.ps1 -Time 07:30
```

Деталі: `docs/INSTALL_DAILY.txt`.

---

## Регламент щоденної звітності

| Підприємство | Файли |
|--------------|--------|
| **ДП «АМПУ»** | Оперативний бюлетень (PDF/DOCX) + льодові **Л-1, Л-2, Л-3…** |
| **КП «МПРС»** | Добовий звіт (оперативна інформація) PDF/DOCX |

Подання — щодня за підсумками доби. Повторне завантаження того самого слота дати/часу блокується; правки — через «✏️ Коригувати» у Реєстрі.

---

## Патч сторінки входу

Повноекранна сторінка входу (без скролу на десктопі), модалки «Порядок подання / Інструкція / Контакти», регламент АМПУ/МПРС уже вбудовані в `index.html`.

Повторне застосування:

```bash
python tools/patch_login_page.py --target index.html
python tools/patch_login_page.py --check-only
```

---


## CI/CD

| Workflow | Файл | Коли | Що робить |
|----------|------|------|-----------|
| **CI** | `.github/workflows/ci.yml` | push / PR у `main` | Збирає Tailwind, перевіряє CSS і структуру `index.html`, маркери сторінки входу |
| **Pages** | `.github/workflows/pages.yml` | push у `main` або вручну | Ті самі quality gates → збирає `_site` → GitHub Pages |

Збірка CSS у CI: **standalone Tailwind CLI** (без важкого `node_modules` у кеші). Локально:

```bash
# потрібен Node 20+
npm run build:css    # → assets/tailwind.min.css (~80 KB, purge + minify)
npm run ci           # CSS + перевірки застосунку
```

У **Settings → Pages** джерело: **GitHub Actions**.

---

## Tailwind CSS (оптимізація)

- Play CDN **не використовується** у проді.
- `content: ["./index.html"]` — purge усіх невикористаних утиліт.
- `safelist` — класи, що збираються динамічно в JS (severity badges тощо).
- Результат: **`assets/tailwind.min.css` ≈ 80 KB** (замість сотень KB–MB повного білду).
- Конфіг: `tailwind.config.js`, вхід: `css/input.css`.

## Ліцензія / права

© Міністерство з відновлення, інфраструктури та транспорту України  
Департамент морського та внутрішнього водного транспорту
