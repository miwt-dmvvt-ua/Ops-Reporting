# PWA: встановлення, офлайн-дані, Lighthouse

## Що додано

| Файл | Призначення |
|------|-------------|
| `manifest.webmanifest` | Назва, іконки, `standalone`, theme color |
| `sw.js` | Кеш оболонки (HTML/CSS/іконки) |
| `assets/icons/*.png` | 192 / 512 / Apple / favicon |
| `index.html` | manifest, Apple meta, реєстрація SW |

Deploy (GitHub Pages) копіює manifest, SW і іконки в `_site`.

---

## Два шари «офлайну»

| Шар | Технологія | Що зберігає | Хто керує |
|-----|------------|-------------|-----------|
| **Оболонка UI** | Cache API (`sw.js`) | `index.html`, CSS, іконки, manifest | Service Worker |
| **Оперативні дані** | `localStorage` (у додатку вже є) | звіти, підприємства, тема, налаштування | `loadDb()` / `saveDb()` у `index.html` |

**Supabase і CDN не кешуються в SW** — токени, RLS і актуальність даних важливіші за «сліпий» офлайн API.

### Як уже працюють дані

```javascript
// index.html (спрощено)
function loadDb() {
  var r = localStorage.getItem(DB_KEY);
  if (r) return JSON.parse(r);
  // seed + запис у localStorage
}
function saveDb(d) {
  localStorage.setItem(DB_KEY, JSON.stringify(d));
}
```

Після успішного завантаження/парсингу звітів дані потрапляють у `db.reports` і в `localStorage`.  
Офлайн можна **переглядати** вже збережені звіти; нові з Supabase або CDN-парсинг без мережі не підтягнуться.

### Рекомендована політика кешу

| Ресурс | Стратегія | Чому |
|--------|-----------|------|
| `index.html` | Network first → fallback cache | Свіжий UI, але відкривається без мережі |
| CSS / іконки / manifest | Cache first | Рідко змінюються |
| `*.supabase.co`, API | **Не чіпати** (SW ігнорує other-origin) | Auth, актуальність |
| CDN (React, PDF.js…) | Не в shell-кеші | Великі, версіонуються URL |
| Звіти / довідники | `localStorage` (або IndexedDB) | Об’ємні JSON, під контролем додатка |

### Коли переходити на IndexedDB

`localStorage` ~5 MB. Якщо архів льодових бюлетенів + вкладення перевищить ліміт:

1. Зберігати метадані звітів у IndexedDB (`idb` / нативний API).
2. Тіла файлів — у Cache Storage окремим іменем, наприклад `ops-reports-files-v1`.
3. При `online` — синхронізація з Supabase (черга `outbox` для offline-submit).

Це окремий етап; для поточного обсягу `localStorage` достатньо.

### Оновлення shell-кешу після деплою

У `sw.js` змініть версію:

```javascript
const CACHE = "ops-reporting-shell-v2"; // було v1
```

Старі ключі кешу видаляються в `activate`.

---

## Встановлення додатка

### Android / Chrome

1. Відкрийте сайт по **HTTPS** (або localhost).
2. ⋮ → **Встановити додаток** / іконка ⊕ в адресному рядку.

### iOS Safari

Поділитися → **На екран «Додому»** (без `beforeinstallprompt`).

### Локально

```bash
npx --yes serve -l 5173 .
# http://localhost:5173
```

---

## Перевірка валідності PWA через Lighthouse

### У Chrome DevTools (найпростіше)

1. Відкрийте сайт у **Chrome** (не Incognito, якщо перевіряєте встановлення після візиту).
2. **F12** → вкладка **Lighthouse**.
3. Categories: увімкніть **Progressive Web App** (і за бажанням Performance / Best Practices).
4. Device: **Mobile** або Desktop.
5. **Analyze page load**.

Очікувані пункти PWA:

| Критерій | Очікування |
|----------|------------|
| Installable | Manifest + іконки 192/512 + SW |
| Registers a service worker | `sw.js` activated |
| Manifest has theme_color, name, start_url | є в `manifest.webmanifest` |
| Icons | 192 і 512 завантажуються без 404 |
| HTTPS | на Pages — так; на `file://` — ні |

### Application panel (ручна перевірка)

1. **Application** → **Manifest** — прев’ю іконок, `start_url`, немає червоних помилок.
2. **Service Workers** — status *activated and is running*.
3. **Cache Storage** → `ops-reporting-shell-v1` — список SHELL-файлів.
4. Offline: DevTools → Network → **Offline** → F5 — має відкритись оболонка (звіти з `localStorage`, якщо вже були збережені).

### CLI (CI / термінал)

```bash
# сайт має бути вже запущений, напр. http://localhost:5173
npx --yes lighthouse http://localhost:5173 \
  --only-categories=pwa \
  --preset=desktop \
  --output=html \
  --output-path=./lighthouse-pwa.html \
  --chrome-flags="--headless --no-sandbox"

# або JSON для гейтів
npx --yes lighthouse http://localhost:5173 \
  --only-categories=pwa \
  --output=json \
  --output-path=./lighthouse-pwa.json
```

У CI на GitHub Pages можна ганяти Lighthouse проти URL деплою після `workflow_dispatch`.

### Типові причини «не installable»

1. Відкрито як `file://` або HTTP на «чужому» хості.
2. Іконки 404 (не потрапили в `_site` — перевірте `pages.yml`).
3. SW не зареєструвався (помилка в Console).
4. `start_url` / `scope` не збігаються зі шляхом GitHub Pages (`./` у маніфесті розрахований на корінь сайту або підшлях з відносними шляхами).

Якщо репозиторій публікується як `https://user.github.io/Ops-Reporting/`, відносні `./` у manifest і SW зазвичай коректні; головне — однакова база для `index.html` і `sw.js`.

---

## Обмеження поточного SW

- Не кешує React / PDF.js / Tesseract / Supabase з CDN.
- Повний офлайн-парсинг PDF без мережі неможливий, доки скрипти не з локального origin.
- Дані звітів живуть у **localStorage**, не в Cache API.

Щоб «покращити офлайн даних», розширюйте `saveDb` / синхронізацію з сервером, а не кешування відповідей Supabase у service worker.
