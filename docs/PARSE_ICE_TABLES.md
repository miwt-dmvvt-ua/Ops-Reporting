# Парсинг льодових бюлетенів Л-N (Word / PDF)

## Структура таблиці Word

Типовий льодовий звіт — **одна таблиця** з 4 колонок:

| C0 — об'єкт | C1 — характеристика | C2 — заходи | C3 — примітки |
|-------------|---------------------|-------------|---------------|
| п. Рені; | Рівень води +95 см. … | Катер «Арктур», буксир «Любомир» | Порт працює. |
| СМП Ольвія (Октябрськ); | Рівень води = 486 см. … | *довгий текст про фінплан* | СМП Ольвія: Порт не працює. |

`docxXmlToText` / `extract_text_docx` з’єднують клітинки рядка через ` | `:

```
СМП Ольвія (Октябрськ); | Рівень води = 486 см. … | На виконання окремих доручень … | СМП Ольвія: Порт не працює.
```

Далі `parseIceBulletin` (у `index.html`) або відповідний блок у `ops_outlook_sync.py` мапить рядок на порт/канал.

---

## Злиті комірки (merged cells)

У OOXML злиття кодується так:

| Тег | Значення |
|-----|----------|
| `w:gridSpan w:val="N"` | горизонтальне злиття на N колонок сітки |
| `w:vMerge w:val="restart"` | початок вертикального злиття |
| `w:vMerge` (без val або `continue`) | продовження вертикального злиття |

**Як обробляємо:**

1. **gridSpan** — після тексту клітинки додаємо `(N−1)` порожніх колонок-плейсхолдерів, щоб індекси C0–C3 не зсувались.
2. **vMerge continue** — підставляємо текст з рядка `restart` тієї ж колонки сітки (або порожній рядок, якщо restart не знайдено).
3. Порожні хвостові колонки відкидаємо; **внутрішні** порожні зберігаємо як ` |  | `, щоб `splitTableCols` бачив правильну кількість полів.

Фрагмент логіки (JS, `docxXmlToText`):

```javascript
var meta = cellMeta(tc); // {span, vMerge}
var ct = /* текст клітинки */;
if (meta.vMerge === "continue") {
  ct = colCarry[gridCol] || "";
} else if (meta.vMerge === "restart" || (meta.vMerge == null && ct)) {
  if (ct) colCarry[gridCol] = ct;
}
cols.push(ct);
for (var s = 1; s < meta.span; s++) {
  cols.push(""); // плейсхолдери gridSpan
  gridCol++;
}
gridCol++;
```

Аналогічна логіка — у `tools/ops_outlook_sync.py` → `extract_text_docx`.

---

## Вкладені таблиці (nested tables)

У зразку Л-16 вкладених таблиць **немає** (одна плоска таблиця). Якщо всередині клітинки з’явиться `w:tbl`:

| Рівень | Поведінка |
|--------|-----------|
| Top-level `tbl` | Кожен рядок → окремий line з колонками через ` \| ` |
| `tbl` всередині `tc` (depth > 0) | Усі рядки стискаються в **один** фрагмент у батьківській комірці: `[tbl] a \| b ‖ c \| d` |

Так батьківська 4-колонкова сітка льодового звіту не «роз’їжджається» через додаткові top-level рядки.

```javascript
// depth>0 → вкладена таблиця
if (depth > 0) {
  out.push("[tbl] " + nestedRows.join(" ‖ "));
} else {
  nestedRows.forEach(row => out.push(row));
}
```

---

## Excel / SheetJS — чи варто?

**Зараз не підключаємо SheetJS.** Причини:

1. Оперативні формати АМПУ / МПРС / «Льодова Л-N» — **DOCX і PDF**, не XLSX.
2. У репозиторії немає шаблонів Excel-звітів і немає згадок `.xlsx` у коді/регламенті.
3. SheetJS (xlsx) додав би ~200–500 KB і окремий шлях парсингу без покращення поточних льодових/бюлетенних файлів.

**Коли має сенс додати:** якщо з’являться регламентні табличні звіти (наприклад, зведена матриця рівнів води по портах у `.xlsx` з фіксованими іменами аркушів/колонок). Тоді:

```javascript
// приклад майбутнього шляху (НЕ в проді зараз)
// <script src="https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js"></script>
async function parseIceXlsx(file) {
  const ab = await file.arrayBuffer();
  const wb = XLSX.read(ab, { type: "array" });
  const sheet = wb.Sheets[wb.SheetNames[0]];
  const rows = XLSX.utils.sheet_to_json(sheet, { header: 1, defval: "" });
  // rows[0] = заголовки; далі мапити на knownObjects…
  return rows;
}
```

До того часу PDF.js + DOCX XML покривають усі затверджені канали подання.

---

## Парсинг PDF

Ланцюжок у веб-додатку (`index.html`):

1. **PDF.js** — текстовий шар сторінок (`pdfjsLib.getDocument` → `getTextContent`).
2. Якщо літер кирилиці мало — **Tesseract.js** OCR по canvas сторінок.
3. Пост-обробка `fixOcrText` / `rejoinBrokenWords` (склеювання «зак рит» → «закрит» тощо).
4. Той самий `parsePdfText` → `parseIceBulletin` / бюлетень АМПУ / МПРС.

Приклад виклику (спрощено):

```javascript
async function parseIcePdf(file) {
  const ab = await file.arrayBuffer();
  const pdf = await pdfjsLib.getDocument({ data: new Uint8Array(ab) }).promise;
  const parts = [];
  for (let i = 1; i <= pdf.numPages; i++) {
    const page = await pdf.getPage(i);
    const content = await page.getTextContent();
    parts.push(content.items.map(it => it.str).join(" "));
  }
  let text = parts.join("\n");
  // за потреби OCR, якщо text майже без кирилиці
  const parsed = renumberIceBulletin(
    parsePdfText(text, file.name),
    file.name,
    existingReports
  );
  return parsed; // reportType: "ampu_ice", rawPayload.iceBulletin, portStatuses, …
}
```

У Python-синхронізації Outlook:

```python
text = extract_text_pdf(path)  # pdfminer / аналог
parsed = parse_report(text, filename)
renumber_ice_bulletin(parsed, filename, enterprise_id)
```

---

## Пріоритетний шлях: tableRecords

Якщо в тексті ≥ 5 рядків із двома і більше `|`, парсер будує `tableRecords`:

1. Розбиває рядок на колонки (`splitTableCols`).
2. C0 зіставляє з `knownObjects` (ключі на кшталт `СМП Ольвія (Октябрськ)`).
3. C1 → рівень води / лід / вітер / температури.
4. C2 → буксири або **довга примітка Ольвії**.
5. C3 → «Порт працює» / «Порт не працює».

Для Ольвії додатково:

```javascript
if (/Ольвія/i.test(obj.name)) {
  if (tr.measCol && /На\s+виконання|філією|ДК\s*021/i.test(tr.measCol)) {
    fields.note = tr.measCol.trim();
  }
  if (tr.noteCol && /Порт\s+не\s+працює/i.test(tr.noteCol)) {
    fields.workStatus = "Порт не працює";
    fields.isOpenOrWorking = false;
  }
}
```

---

## Нумерація Л-N

```javascript
function resolveIceNumber(parsedNum, fileNum, prevNum) {
  // 1) Ім'я файлу («Льодова Л-16 на …») — найнадійніше
  if (fileNum != null) return fileNum;
  if (parsedNum != null) {
    if (prevNum == null) return parsedNum;
    var exp = prevNum + 1;
    if (parsedNum === exp) return parsedNum;
    if (parsedNum <= prevNum) return exp; // шаблон не оновили
    // «Л – 12» замість «Л – 2» при prev < 10
    if (prevNum < 10 && parsedNum >= 10
        && (parsedNum % 10) === (exp % 10)
        && Math.floor(parsedNum / 10) === 1) return exp;
    return parsedNum; // великий розрив (Л-12 → Л-16) зберігаємо
  }
  return prevNum != null ? prevNum + 1 : null;
}
```

Після Л-12 наступні файли **не** збиваються на «Л – 12».

---

## Мінімальний приклад (Node / браузер)

```javascript
// 1) DOCX → текст
const xml = await (await JSZip.loadAsync(arrayBuffer))
  .file("word/document.xml").async("string");
const text = docxXmlToText(xml);

// 2) Парсинг льодового бюлетеня
const parsed = parsePdfText(text, "Льодова Л-16 на 30.12.2026.docx");
// parsed.reportType === "ampu_ice"
// parsed.rawPayload.iceBulletin.documentNumber === "№ Л – 16"

// 3) Виправлення номера відносно вже збережених звітів
const fixed = renumberIceBulletin(parsed, file.name, db.reports);

// 4) Порти
fixed.portStatuses.forEach(p => {
  console.log(p.portName, p.operationalMode, p.powerDetails, p.incidentsSummary);
});
```

Див. також: `index.html` (`docxXmlToText`, `parseIceBulletin`, `resolveIceNumber`), `tools/ops_outlook_sync.py`.
