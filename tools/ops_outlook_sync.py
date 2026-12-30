import argparse
import datetime
import hashlib
import io
import os
import re
import socket
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile

import pymupdf
import requests
import win32com.client

# === НАЛАШТУВАННЯ ===
SUPABASE_URL = "https://bwbbchtyrjuapmgffwnb.supabase.co"
SUPABASE_KEY = os.getenv("OPS_SUPABASE_KEY", "sb_publishable_QN5a5daGNsZSsj8jG7kUTA_RA3osyNZ")
SCHEMA = "ops_reporting"

# Які скриньки/сховища в Outlook сканувати (порожній список = усі відкриті у вашому Outlook)
TARGET_STORES = []
# Чи сканувати додаткові папки (включно з підключеними .pst-файлами)
SCAN_PST_AND_SUBFOLDERS = True
# Пріоритетні папки для льодових/оперативних звітів АМПУ (напр. від o.somin@mtu.gov.ua у скриньці o.akimov@mtu.gov.ua)
PRIORITY_FOLDER_NAMES = {
    "звіти_ампу", "звіти ампу", "звіти-ампу",
    "ампу", "льодова", "льодові", "ice",
}
AUTO_REPORT_STATUS = "approved"  # або "submitted"

DEFAULT_LOCK_PORT = 47821
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sync.log")

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Accept-Profile": SCHEMA,
    "Content-Profile": SCHEMA,
    "Content-Type": "application/json",
}

MPRS_DEFS = [
    (1, "distress_signals", "Прийнято та опрацьовано сигналів лиха", False),
    (2, "sar_operations", "Проведено пошуково-рятувальних операцій", True),
    (3, "persons_rescued", "Врятовано/надано допомогу осіб", False),
    (4, "medical_consultations", "Організовано медичних консультацій", False),
    (5, "medical_evacuations", "Організовано/здійснено евакуацій за медичними показниками", True),
    (6, "aviation_sar", "Здійснено заходів з пошуково-рятувального забезпечення польотів авіації над морем", False),
    (7, "war_zone_escort", "Пошуково-рятувальне забезпечення переходу суден через зону воєнних дій встановленими маршрутами (у т.ч. з безпосереднім ескортуванням)", False),
    (8, "emergency_vessels", "Залучення плавзасобів для пошуково-рятувального забезпечення ліквідації надзвичайних подій у взаємодії з іншими суб’єктами НСПРМ", True),
    (9, "mas_assistance", "Надання допомоги морським суднам для запобігання виникнення надзвичайних подій (MAS) згідно резолюції IMO A.950(23)", True),
    (10, "safety_calls", "Прийнято та оброблено повідомлень/викликів категорії «Safety» від морських суден", False),
]

SKIP_FOLDER_NAMES = {
    "deleted items", "видалені",
    "junk email", "небажана пошта",
    "drafts", "чернетки",
    "outbox", "вихідні",
    "sent items", "надіслані",
    "contacts", "контакти",
    "calendar", "календар",
    "tasks", "завдання",
    "journal", "журнал",
    "notes", "нотатки",
    "sync issues", "проблеми синхронізації",
    "conflicts", "конфлікти",
    "local failures", "локальні помилки",
    "server failures", "помилки сервера",
    "rss feeds", "інформаційні канали rss",
    "quick step settings", "параметри швидких дій",
    "conversation action settings", "параметри дій із бесідами",
    "external contacts", "зовнішні контакти",
    "archive", "архів",
    "search folders", "папки пошуку",
}


def log(msg, level="INFO"):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{level}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def sb_get(path, params=None):
    r = requests.get(f"{SUPABASE_URL}/rest/v1/{path}", headers=HEADERS, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def sb_post(path, payload):
    h = dict(HEADERS, Prefer="return=representation")
    r = requests.post(f"{SUPABASE_URL}/rest/v1/{path}", headers=h, json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def to_iso_date(dmy):
    d, m, y = dmy.split(".")
    return f"{y}-{m}-{d}"


def extract_text_docx(path):
    """Текст із word/document.xml у порядку документа.

    Таби/розриви рядка -> пробіл (інакше «№ Л – 1» і дата в шапці зливаються в «1216.12.2026»),
    клітинки таблиць розділяються « | », дубльований mc:Fallback пропускається.

    Злиті комірки:
      - w:gridSpan  — додаткові порожні колонки-плейсхолдери (збереження індексів C0–C3);
      - w:vMerge restart/continue — вертикальне об'єднання: continue успадковує текст restart.
    """
    with zipfile.ZipFile(path) as z:
        xml_bytes = z.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def local(el):
        return el.tag.rsplit("}", 1)[-1]

    def w_attr(el, name):
        return el.attrib.get(W + name) or el.attrib.get(name) or el.attrib.get("w:" + name)

    def inline(el):
        out = []
        for c in el:
            t = local(c)
            if t == "t":
                out.append(c.text or "")
            elif t in ("tab", "br", "cr", "ptab"):
                out.append(" ")
            elif t == "noBreakHyphen":
                out.append("-")
            elif t in ("Fallback", "pPr", "rPr", "instrText", "delText"):
                continue
            else:
                out.append(inline(c))
        return "".join(out)

    def cell_meta(tc):
        span, v_merge = 1, None
        for child in tc:
            if local(child) != "tcPr":
                continue
            for p in child:
                pt = local(p)
                if pt == "gridSpan":
                    try:
                        span = max(1, int(w_attr(p, "val") or "1"))
                    except ValueError:
                        span = 1
                if pt == "vMerge":
                    v_merge = w_attr(p, "val") or "continue"
        return span, v_merge

    def blocks(parent, out, depth=0):
        """depth>0: всередині клітинки. Вкладена tbl стискається в один рядок [tbl] … ‖ …"""
        for c in parent:
            t = local(c)
            if t == "p":
                line = re.sub(r"\s+", " ", inline(c)).strip()
                if line:
                    out.append(line)
            elif t == "tbl":
                col_carry = {}
                nested_rows = []
                for tr in c:
                    if local(tr) != "tr":
                        continue
                    cols = []
                    grid_col = 0
                    for tc in tr:
                        if local(tc) != "tc":
                            continue
                        span, v_merge = cell_meta(tc)
                        sub = []
                        blocks(tc, sub, depth + 1)
                        cell = re.sub(r"\s+", " ", " ".join(sub)).strip()
                        if v_merge == "continue":
                            cell = col_carry.get(grid_col, "")
                        elif v_merge == "restart" or (v_merge is None and cell):
                            if cell:
                                col_carry[grid_col] = cell
                        elif not cell and grid_col in col_carry and v_merge:
                            cell = col_carry[grid_col]
                        cols.append(cell)
                        for _ in range(1, span):
                            cols.append("")
                            grid_col += 1
                        grid_col += 1
                    while cols and not cols[-1]:
                        cols.pop()
                    if cols:
                        nested_rows.append(" | ".join(cols))
                if depth > 0:
                    if nested_rows:
                        out.append("[tbl] " + " ‖ ".join(nested_rows))
                else:
                    out.extend(nested_rows)
            elif t in ("sdt", "sdtContent", "customXml", "ins", "smartTag", "AlternateContent", "Choice", "txbxContent"):
                blocks(c, out, depth)

    body = root.find(W + "body")
    out = []
    blocks(body if body is not None else root, out, 0)
    return "\n".join(out)


def extract_text_doc_via_word(path):
    with open(path, "rb") as f:
        magic = f.read(4)
    if magic[:2] == b"PK":
        return extract_text_docx(path)
    word = win32com.client.Dispatch("Word.Application")
    word.Visible = False
    doc = None
    try:
        doc = word.Documents.Open(os.path.abspath(path), ReadOnly=True, AddToRecentFiles=False)
        raw = doc.Content.Text or ""
        # \x07 — кінець клітинки/рядка таблиці, \r — кінець абзацу, \t — таб
        return raw.replace("\x07\x07", "\n").replace("\x07", " | ").replace("\r", "\n").replace("\t", " ").replace("\x0b", " ").replace("\x0c", " ")
    finally:
        if doc is not None:
            doc.Close(False)
        word.Quit()


def extract_text_pdf(path):
    """Витягує текст з PDF (текстовий шар + таблиці; OCR для сканів)."""
    doc = pymupdf.open(path)
    parts = []
    for page in doc:
        # звичайний текстовий шар
        t = page.get_text("text") or ""
        if t.strip():
            parts.append(t)
        # блоки/таблиці — краще для льодових бюлетенів у вигляді таблиць
        try:
            blocks = page.get_text("blocks") or []
            block_lines = []
            for b in sorted(blocks, key=lambda x: (round(x[1], 1), round(x[0], 1))):
                if len(b) >= 5 and isinstance(b[4], str) and b[4].strip():
                    block_lines.append(b[4].strip())
            if block_lines and len("".join(block_lines)) > len(t):
                parts.append("\n".join(block_lines))
        except Exception:
            pass
    text = "\n".join(parts)
    letters = len(re.findall(r"[А-Яа-яІіЇїЄєҐґA-Za-z]", text))
    ice_or_ops = bool(re.search(
        r"канал|порт|відкрит|закрит|станом|мпрс|ампу|сулін|бистре|рівень\s+води|льоду|зимовий\s+період|№\s*Л",
        text, re.I,
    ))
    if letters < 80 or not ice_or_ops:
        try:
            import pytesseract
            from PIL import Image

            ocr_parts = []
            max_pages = min(len(doc), 10)
            for i in range(max_pages):
                # вищий DPI для таблиць льодового бюлетеня
                pix = doc[i].get_pixmap(dpi=220)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                try:
                    ocr_parts.append(pytesseract.image_to_string(img, lang="ukr+eng"))
                except Exception:
                    ocr_parts.append(pytesseract.image_to_string(img, lang="ukr"))
            ocr_text = "\n".join(ocr_parts)
            if len(re.findall(r"[А-Яа-яІіЇїЄєҐґ]", ocr_text)) > letters:
                text = ocr_text
                log(f"PDF OCR застосовано для '{os.path.basename(path)}' ({max_pages} стор.)")
        except Exception as ex:
            log(f"OCR не спрацював для '{os.path.basename(path)}': {ex}", "WARN")
    return text


def parse_report_text(text, filename, enterprise_hint="auto"):
    clean = re.sub(r"\s+", " ", text or "")
    clean = re.sub(r"(\d)\s*:\s*(\d)", r"\1:\2", clean)
    clean = re.sub(r"(\d{2})\s*\.\s*(\d{2})\s*\.\s*(\d{4})", r"\1.\2.\3", clean).strip()

    is_mprs = bool(re.search(r"МПРС|ДМРКЦ|сигналів лиха", clean, re.I))
    if not is_mprs and enterprise_hint == "MPRS" and not re.search(r"АМПУ|Адміністрація морських портів", clean, re.I):
        is_mprs = True

    head = clean[:380]
    status_m = re.search(r"станом\s+на[:\s]+(\d{1,2}:\d{2})\s+(\d{2}\.\d{2}\.\d{4})", head, re.I)
    per_m = re.search(r"з\s+(\d{1,2}:\d{2}\s+\d{2}\.\d{2}\.\d{4})\s+до\s+(\d{1,2}:\d{2}\s+\d{2}\.\d{2}\.\d{4})", head, re.I)
    fm = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", filename or "")
    dm = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", head)
    per_end_m = re.search(r"(\d{1,2}:\d{2})\s+(\d{2}\.\d{2}\.\d{4})", per_m.group(2)) if per_m else None

    if status_m:
        report_date, report_time = to_iso_date(status_m.group(2)), status_m.group(1).zfill(5)
    elif per_end_m:
        report_date, report_time = to_iso_date(per_end_m.group(2)), per_end_m.group(1).zfill(5)
    elif fm:
        report_date, report_time = to_iso_date(fm.group(0)), ("08:00" if is_mprs else "06:00")
    elif dm:
        report_date, report_time = to_iso_date(dm.group(0)), ("08:00" if is_mprs else "06:00")
    else:
        report_date, report_time = datetime.date.today().isoformat(), ("08:00" if is_mprs else "06:00")

    dmy = "-".join(reversed(report_date.split("-"))).replace("-", ".")

    if is_mprs:
        um = re.search(r"На чергуванні\s+Всього\s+(\d+)\s+(\d+)", clean, re.I) or re.search(
            r"постійній готовності до реагування[.\s]+(\d+)\s+(\d+)", clean, re.I
        )
        units_on_duty = int(um.group(1)) if um else 4
        units_total = int(um.group(2)) if um else 7
        rx_list = [
            r"сигналів лиха\s+(\d+)\s+(\d+)",
            r"пошуково-рятувальних операцій(?:\s*\*[^0-9]{0,90})?\s+(\d+)\s+(\d+)",
            r"Врятовано/надано допомогу осіб\s+(\d+)\s+(\d+)",
            r"медичних консультацій\s+(\d+)\s+(\d+)",
            r"за медичними показниками(?:\s*\*[^0-9]{0,90})?\s+(\d+)\s+(\d+)",
            r"польотів авіації над морем\s+(\d+)\s+(\d+)",
            r"встановленими маршрутами(?:\s*\([^)]*\))?\s+(\d+)\s+(\d+)",
            r"суб['’ʼ]?єктами НСПРМ(?:\s*\*[^0-9]{0,90})?\s+(\d+)\s+(\d+)",
            r"(?:від\s+15\.06\.2018|IMO\s+A\.950\(23\)[^0-9]*395/27/11-18\s+від\s+15\.06\.2018)(?:\s*\*[^0-9]{0,90})?\s+(\d+)\s+(\d+)",
            r"категорії\s*[«\"]Safety[»\"]\s*від морських суден\s+(\d+)\s+(\d+)",
        ]
        inds = []
        for idx, d in enumerate(MPRS_DEFS):
            m = re.search(rx_list[idx], clean, re.I)
            inds.append({
                "indicator_order": d[0],
                "indicator_code": d[1],
                "indicator_name": d[2],
                "daily_count": int(m.group(1)) if m else 0,
                "ytd_count": int(m.group(2)) if m else 0,
                "has_appendix": d[3],
            })
        saf, resc = inds[9], inds[2]
        notes = (
            f"ДМРКЦ та Береговий радіоцентр ГМЗЛБ (А1, А2) працюють цілодобово. "
            f"На чергуванні {units_on_duty} з {units_total} одиниць. "
            f"Safety: {saf['daily_count']} за добу ({saf['ytd_count']} з поч. року)."
            + (f" Врятовано за добу: {resc['daily_count']} осіб." if resc["daily_count"] else "")
        )
        return {
            "report_type": "mprs_daily",
            "report_date": report_date,
            "report_time": report_time,
            "title": f"Оперативна інформація КП «МПРС» станом на {report_time} {dmy}",
            "dispatcher_name": "ДМРКЦ КП «МПРС»",
            "source_filename": filename,
            "units_on_duty": units_on_duty,
            "units_total": units_total,
            "summary_notes": notes,
            "raw_payload": {"fullText": clean},
            "children": {"mprs_indicators": inds, "port_statuses": [], "canal_statuses": [], "security_incidents": []},
        }

    # Льодовий бюлетень АМПУ (форма Л-N: Л-1, Л-2, Л-3 …) — детальний розбір
    is_ice = bool(re.search(
        r"ОПЕРАТИВНА\s+ІНФОРМАЦІЯ[\s\S]{0,320}зимовий\s+період|"
        r"№\s*Л\s*[–—-]?\s*\d{1,3}|"
        r"(?:рівень\s+води).{0,80}(?:льоду\s+немає|дрейфуючий\s+лід|припай|шуга|Т\s*пов)",
        clean, re.I,
    )) or bool(re.search(r"льодов(?:ий|а)\s+(?:бюлетень|обстановка)|Льодова\s+Л[-\s–—]*\d+", filename or "", re.I))
    if is_ice and not is_mprs:
        # Номер форми: «№ Л – 12», «№ Л-2», «№ Л – –1»; терпимо до злиття з датою («№ Л – 1216.12.2026» -> 12)
        doc_m = (
            re.search(r"№\s*Л[\-–—−‑\s]*(\d{1,3})(?=\d{2}[./]\d{2}[./]\d{4}|\D|$)", clean, re.I)
            or re.search(r"Льодов\w*[\s_]+Л[-\s_–—]*(\d{1,3})(?!\d)", clean, re.I)
            or re.search(r"(?:^|[^А-Яа-яІіЇїЄєҐґA-Za-z])Л[-\s_–—]*(\d{1,3})(?!\d)", filename or "", re.I)
        )
        if doc_m:
            doc_num = f"№ Л – {int(doc_m.group(1))}"
        else:
            doc_num = "№ Л"
        months = {
            "січня": "01", "лютого": "02", "березня": "03", "квітня": "04", "травня": "05", "червня": "06",
            "липня": "07", "серпня": "08", "вересня": "09", "жовтня": "10", "листопада": "11", "грудня": "12",
        }

        def _fix_time(t):
            t = t.replace(".", ":")
            return "0" + t if len(t) == 4 else t

        # 1) «станом на 06.00 16 грудня 2026 року» (також «06:00 год.»)
        dt_m = re.search(
            r"станом\s+на\s+(\d{1,2}[:.]\d{2})\s*(?:год\.?)?\s+(\d{1,2})\s+([а-яіїєґ'’ʼ]+)\s+(\d{4})", clean, re.I
        )
        # 2) «станом на 06.00 16.12.2026»
        dt_n = None if dt_m else re.search(
            r"станом\s+на\s+(\d{1,2}[:.]\d{2})\s*(?:год\.?)?\s+(\d{1,2})[./](\d{2})[./](\d{4})", clean, re.I
        )
        if dt_m:
            report_time = _fix_time(dt_m.group(1))
            mo = months.get(dt_m.group(3).lower().replace("’", "'").replace("ʼ", "'"), "12")
            report_date = f"{dt_m.group(4)}-{mo}-{int(dt_m.group(2)):02d}"
            dmy = f"{int(dt_m.group(2)):02d}.{mo}.{dt_m.group(4)}"
        elif dt_n:
            report_time = _fix_time(dt_n.group(1))
            report_date = f"{dt_n.group(4)}-{dt_n.group(3)}-{int(dt_n.group(2)):02d}"
            dmy = f"{int(dt_n.group(2)):02d}.{dt_n.group(3)}.{dt_n.group(4)}"
        else:
            # Запасні варіанти — лише з шапки «№ Л – N дд.мм.рррр» або з імені файлу, НІКОЛИ не з будь-якого
            # збігу в тексті (інакше дата з приміток, напр. «від 20.05.2026», дає хибні «20:05 2026-05-20»).
            hdr_m = re.search(r"№\s*Л[\-–—−‑\s]*\d{1,3}\s*(\d{2})[./](\d{2})[./](\d{4})", clean, re.I)
            fn_m = re.search(r"(\d{2})[.\-_](\d{2})[.\-_](\d{4})", filename or "")
            src_m = hdr_m or fn_m
            if src_m:
                report_date = f"{src_m.group(3)}-{src_m.group(2)}-{src_m.group(1)}"
                dmy = f"{src_m.group(1)}.{src_m.group(2)}.{src_m.group(3)}"
        disp_m = re.search(
            r"ДП\s*«Адміністрація\s+морських\s+портів\s+України»\s*([А-ЯІЇЄҐ]\.\s*[А-ЯІЇЄҐ]\.\s*[А-ЯІЇЄҐ][а-яіїєґ'’ʼ\-]+)",
            clean, re.I,
        ) or re.search(r"Диспетчер[\s\S]{0,160}?([А-ЯІЇЄҐ]\.\s*[А-ЯІЇЄҐ]\.\s*[А-ЯІЇЄҐ][а-яіїєґ'’ʼ\-]+)", clean, re.I)
        dispatcher = disp_m.group(1).strip() if disp_m else "ДП «АМПУ»"

        # (ключі пошуку, канонічна назва, kind, сектор)
        object_defs = [
            (["п. Рені", "порт Рені"], "Морський порт Рені", "port", "I. Українська ділянка р. Дунай"),
            (["п. Ізмаїл", "порт Ізмаїл"], "Морський порт Ізмаїл", "port", "I. Українська ділянка р. Дунай"),
            (["п. Усть - Дунайськ", "п. Усть-Дунайськ", "порт Усть-Дунайськ"], "Морський порт Усть-Дунайськ", "port", "I. Українська ділянка р. Дунай"),
            (["Канал гирло «Бистре»", "МПК гирло «Бистре»", "гирло «Бистре»"], "МПК гирло «Бистре»", "canal", "I. Українська ділянка р. Дунай"),
            (["Бузько-Дніпровсько-Лиманський канал", "БДЛК"], "Бузько-Дніпровсько-Лиманський канал", "canal", "II. БДЛК та ХМК"),
            (["Херсонський морський канал", "ХМК"], "Херсонський морський канал", "canal", "II. БДЛК та ХМК"),
            (["п. Миколаїв", "порт Миколаїв"], "Морський порт Миколаїв", "port", "II. БДЛК та ХМК"),
            (["СМП Ольвія (Октябрськ)", "СМП «Ольвія» (Октябрськ)", "Ольвія (Октябрськ)", "СМП Ольвія", "СМП «Ольвія»", "Октябрськ"], "СМП «Ольвія»", "port", "II. БДЛК та ХМК"),
            (["п. Херсон", "порт Херсон"], "Морський порт Херсон", "port", "II. БДЛК та ХМК"),
            (["п. Білгород - Дністровський", "п. Білгород-Дністровський"], "Морський порт Білгород-Дністровський", "port", "IV. ПЗЧМ"),
            (["п. Чорноморськ", "порт Чорноморськ"], "Морський порт Чорноморськ", "port", "IV. ПЗЧМ"),
            (["п. Одеса", "порт Одеса"], "Морський порт Одеса", "port", "IV. ПЗЧМ"),
            (["п. Південний", "порт Південний"], "Морський порт Південний", "port", "IV. ПЗЧМ"),
            (["п. Скадовськ", "порт Скадовськ"], "Морський порт Скадовськ", "port", "IV. ПЗЧМ"),
            (["п. Маріуполь", "порт Маріуполь"], "Морський порт Маріуполь", "port", "III. Азовське море"),
            (["п. Бердянськ", "порт Бердянськ"], "Морський порт Бердянськ", "port", "III. Азовське море"),
        ]
        records = []
        for keys, name, kind, sector in object_defs:
            key_rx = "|".join(re.escape(k).replace(r"\ ", r"\s*") for k in keys)
            if not re.search(key_rx, clean, re.I):
                continue
            m = re.search(f"(?:{key_rx})" + r"(.{0,5000})", clean, re.I)
            seg = (m.group(0) if m else keys[0])
            # Обрізати сегмент до наступного порту/каналу, щоб не змішувати дані.
            # Для Ольвії не ріжемо на повторному «СМП Ольвія:» (статус у тій же комірці),
            # а лише на наступному об'єкті (п. Херсон / IV. / …).
            is_olvia = "Ольвія" in name or "Октябрськ" in name
            if is_olvia:
                next_port = re.search(
                    r"(?=\s*(?:п\.\s*(?:Херсон|Білгород|Чорноморськ|Одеса|Південний|Скадовськ|Маріуполь|Бердянськ)|"
                    r"ІІІ\.|IV\.|Диспетчер))",
                    seg[30:] if len(seg) > 30 else "",
                    re.I,
                )
            else:
                next_port = re.search(
                    r"(?=\s*(?:п\.\s*(?:Рені|Ізмаїл|Усть|Миколаїв|Херсон|Білгород|Чорноморськ|Одеса|Південний|Скадовськ|Маріуполь|Бердянськ)|"
                    r"СМП\s+Ольвія|Октябрськ|Канал\s+гирло|Бузько-Дніпровсько|Херсонський\s+морський\s+канал|БДЛК\s*:|ХМК\s*:|"
                    r"ІІІ\.|IV\.|Диспетчер))",
                    seg[20:] if len(seg) > 20 else "",
                    re.I,
                )
            if next_port:
                cut_at = (30 if is_olvia else 20) + next_port.start()
                seg = seg[:cut_at]

            wl = re.search(r"Рівень\s+води\s*=?\s*([+-]?\s*\d+(?:\s+\d+)*(?:[.,]\d+)?(?:\s*\([+-]?\s*\d+\))?)", seg, re.I)
            ice = re.search(
                r"(дрейфуючий\s+лід[^.;]{0,120}|припай[^.;]{0,80}|шуга[^.;]{0,80}|льоду\s+немає[^.;]{0,50}|лід\s+\d+[^.;]{0,80})",
                seg, re.I,
            )
            ice_txt = ice.group(0).strip() if ice else ("Дані про лід не зазначено" if wl else "—")
            has_ice = bool(
                ice
                and re.search(r"дрейфуючий|припай|шуга|лід\s+\d", ice_txt, re.I)
                and not re.search(r"льоду\s+немає", ice_txt, re.I)
            )
            wind = re.search(r"Вітер\s+([^Т\n]{2,50}?)(?=\s*Т\s*пов|\s*Т\s*води|\s*Видимість|$)", seg, re.I)
            t_air = re.search(r"Т\s*пов\.?\s*=?\s*([+-]?\s*\d+(?:[.,]\d+)?)", seg, re.I)
            t_w = re.search(r"Т\s*води\s*=?\s*([+-]?\s*\d+(?:[.,]\d+)?)", seg, re.I)
            vis = re.search(r"Видимість\s*=?\s*([^\n.;]{1,30})", seg, re.I)
            vessels = []
            for vm in re.finditer(
                r"(?:Катер(?:и)?(?:\s+з\s+льодовим\s+класом)?|Буксир(?:и)?|Криголам)\s*[«\"]([^»\"]+)[»\"]",
                seg, re.I,
            ):
                vessels.append(vm.group(0).strip())
            # Також прості імена на кшталт «Нібулон-1, Нібулон-6»
            if not vessels:
                for vm in re.finditer(r"\b(Нібулон[-\s]?\d+)\b", seg, re.I):
                    vessels.append(vm.group(1))
            note = None
            note_m = re.search(
                r"(?:На\s+виконання\s+окремих\s+доручень|На\s+виконання|філією\s*[«\"]?Ольвія[»\"]?|"
                r"службовими\s+листами|доопрацьований\s+проєкт|фінансов(?:ого|ий)\s+план|"
                r"ДК\s*021\s*:?\s*2015|доручень\s+ДП|витрати\s+на\s+закупівлю|льодового\s+класу|"
                r"Послуги\s+з\s+обслуговування\s+водних|Заходи\s*:|Примітк[аи]\s*:|"
                r"У\s+зв['’ʼ]?язку|Запланован|Потребує)[\s\S]*",
                seg, re.I,
            )
            if note_m:
                note = re.sub(r"\s+", " ", note_m.group(0))
                # не обрізати на «Порт не працює» / «СМП Ольвія:» — лише наступний об'єкт
                note = re.sub(
                    r"\s*(?:п\.\s*(?:Херсон|Білгород|Чорноморськ|Одеса|Південний|Скадовськ|Маріуполь)|IV\.|ІІІ\.|Диспетчер)[\s\S]*$",
                    "",
                    note,
                    flags=re.I,
                ).strip(" |;")
            elif not vessels and "|" in seg:
                tail = seg.rsplit("|", 1)[-1].strip(" |;")
                if len(tail) >= 20 and not re.search(
                    r"^(?:Порт\s+(?:не\s+)?працює|Рівень\s+води|Вітер\s+|Т\s*пов|Т\s*води|Видимість|льоду\s+немає)",
                    tail, re.I,
                ):
                    note = re.sub(r"\s+", " ", tail).strip()

            open_ = bool(re.search(r"відкрито\s+для\s+руху|Порт\s+працює", seg, re.I))
            closed = bool(re.search(
                r"закрито(?:\s+для\s+руху)?|Порт\s+не\s+працює|"
                r"БДЛК\s*:\s*закрито|ХМК\s*:\s*:?\s*закрито|"
                r":\s*закрито\b",
                seg, re.I,
            ))
            # Додатковий пошук статусу поруч із канонічною/короткою назвою в усьому тексті
            short = name.replace("Морський порт ", "п. ").replace("СМП «Ольвія»", "СМП Ольвія").replace("МПК гирло «Бистре»", "Бистре")
            near = re.search(re.escape(short) + r"[\s\S]{0,120}?(Порт\s+(?:не\s+)?працює|відкрито\s+для\s+руху|закрито)", clean, re.I)
            if near:
                phrase = near.group(1).lower()
                if "не працює" in phrase or phrase.startswith("закрито"):
                    closed, open_ = True, False
                elif "працює" in phrase or "відкрито" in phrase:
                    open_, closed = True, False
            if kind == "canal":
                # Статус каналу: локальний сегмент + точковий пошук у повному тексті
                canal_local = re.search(
                    r"(?:гирло\s*«?Бистре»?|БДЛК|ХМК|Бузько-Дніпровсько-Лиманський\s+канал|Херсонський\s+морський\s+канал)"
                    r"[\s\S]{0,100}?(відкрито\s+для\s+руху|закрито)",
                    seg, re.I,
                )
                if canal_local:
                    if "відкрито" in canal_local.group(1).lower():
                        open_, closed = True, False
                    else:
                        closed, open_ = True, False
                elif name in ("Бузько-Дніпровсько-Лиманський канал", "Херсонський морський канал"):
                    # У примітках часто «БДЛК: закрито» / «ХМК: закрито»
                    tag = "БДЛК" if "Бузько" in name else "ХМК"
                    if re.search(tag + r"\s*:\s*:?\s*закрито", clean, re.I):
                        closed, open_ = True, False
                status = "Відкрито для руху суден" if open_ and not closed else ("Закрито" if closed else "Не зазначено")
                is_working = bool(open_ and not closed)
            else:
                status = "Порт працює" if open_ and not closed else ("Порт не працює" if closed else "Не зазначено")
                is_working = open_ and not closed

            records.append({
                "objectName": name,
                "kind": kind,
                "sector": sector,
                "waterLevel": (re.sub(r"\s+", "", wl.group(1)) + " см") if wl else None,
                "iceCondition": ice_txt,
                "hasIce": has_ice,
                "wind": wind.group(1).strip().rstrip(".,;") if wind else None,
                "airTemp": t_air.group(1).strip().replace(",", ".") if t_air else None,
                "waterTemp": t_w.group(1).strip().replace(",", ".") if t_w else None,
                "visibility": vis.group(1).strip() if vis else None,
                "isOpenOrWorking": is_working,
                "workStatus": status,
                "vessels": vessels,
                "note": note,
            })
        # dedupe by name
        seen = set()
        uniq = []
        for r in records:
            if r["objectName"] in seen:
                continue
            seen.add(r["objectName"])
            uniq.append(r)
        records = uniq
        ports = [r for r in records if r["kind"] == "port"]
        canals = [r for r in records if r["kind"] == "canal"]
        all_vessels = []
        for r in records:
            for v in r.get("vessels") or []:
                if v not in all_vessels:
                    all_vessels.append(v)
        mapped_ports = [{
            "port_name": p["objectName"],
            "power_status": "normal",
            "power_details": " · ".join(filter(None, [
                f"Рівень води: {p['waterLevel']}" if p.get("waterLevel") else None,
                p.get("iceCondition"),
                f"Вітер {p['wind']}" if p.get("wind") else None,
                f"Т пов: {p['airTemp']}" if p.get("airTemp") else None,
                f"Т води: {p['waterTemp']}" if p.get("waterTemp") else None,
                f"Вид: {p['visibility']}" if p.get("visibility") else None,
            ])) or "Льодовий моніторинг",
            "incidents_summary": " | ".join(filter(None, [
                ("Заходи/плавзасоби: " + "; ".join(p["vessels"])) if p.get("vessels") else None,
                p.get("note"),
            ])) or "Льодовий моніторинг",
            "has_incident": False,
            "operational_mode": p.get("workStatus") or "Не зазначено",
        } for p in ports]
        mapped_canals = [{
            "canal_name": c["objectName"],
            "is_open": bool(c.get("isOpenOrWorking")),
            "status_text": "Відкрито" if c.get("isOpenOrWorking") else "Закрито для руху суден",
            "reason": c.get("iceCondition") or c.get("workStatus") or "",
        } for c in canals]
        ice_ports = sum(1 for p in ports if p.get("hasIce"))
        ice_canals = sum(1 for c in canals if c.get("hasIce"))
        working = sum(1 for p in ports if p.get("isOpenOrWorking"))
        open_canals = sum(1 for c in canals if c.get("isOpenOrWorking"))
        notes = (
            f"{doc_num} станом на {report_time} {dmy}. "
            f"Працює портів: {working}/{len(ports)}. Каналів відкрито: {open_canals}/{len(canals)}. "
            f"Лід: портів {ice_ports}, каналів {ice_canals}. "
            f"Плавзасобів: {len(all_vessels)}. Диспетчер: {dispatcher}."
        )
        return {
            "report_type": "ampu_ice",
            "report_date": report_date,
            "report_time": report_time,
            "title": f"Оперативна інформація ({doc_num}) АМПУ станом на {report_time} {dmy}",
            "dispatcher_name": dispatcher,
            "source_filename": filename,
            "units_on_duty": None,
            "units_total": None,
            "summary_notes": notes,
            "raw_payload": {
                "fullText": clean,
                "iceBulletin": {
                    "documentNumber": doc_num,
                    "reportDate": report_date,
                    "reportTime": report_time,
                    "dispatcherName": dispatcher,
                    "records": records,
                    "icePortsCount": ice_ports,
                    "iceCanalsCount": ice_canals,
                    "workingPortsCount": working,
                    "totalPortsCount": len(ports),
                    "openCanalsCount": open_canals,
                    "totalCanalsCount": len(canals),
                    "vesselsSummary": all_vessels,
                    "hasFinPlanNote": any(bool(r.get("note")) for r in records),
                },
            },
            "children": {
                "mprs_indicators": [],
                "port_statuses": mapped_ports,
                "canal_statuses": mapped_canals,
                "security_incidents": [],
            },
        }

    # АМПУ
    disp_m = re.search(r"Диспетчер[\s\S]{0,120}?України\s+([А-ЯІЇЄҐ]\.[А-ЯІЇЄҐ]\.\s*[А-ЯІЇЄҐ][а-яіїєґ']+)", clean, re.I)
    p_idx = clean.find("МОРСЬКИЙ ПОРТ ПІВДЕННИЙ")
    z_idx = clean.find("ІНФОРМАЦІЯ ЩОДО ЗНЕСТРУМЛЕННЯ")
    canal_block = clean[:p_idx] if p_idx > 0 else clean[:4000]
    inc_block = clean[p_idx:(z_idx if z_idx > p_idx else len(clean))] if p_idx >= 0 else ""
    pwr_block = clean[z_idx:] if z_idx >= 0 else ""

    canal_pairs = [
        ("Канал Суліна", r"Канал Суліна\s*[–—-]?\s*([^;]+)"),
        ("МПК гирло «Бистре»", r"МПК гирло «Бистре»\s*[–—-]?\s*([^;]+)"),
        ("Бузько-Дніпровсько-Лиманський канал", r"Бузько-Дніпровсько-Лиманський канал\s*[–—-]?\s*([^;]+)"),
        ("Херсонський морський канал", r"Херсонський морський канал\s*[–—-]?\s*([^;]+)"),
        ("Український морський коридор (Велика Одеса)", r"Прохід суден коридором[^.;]+"),
    ]
    canals = []
    for cname, rx in canal_pairs:
        m = re.search(rx, canal_block, re.I)
        line = m.group(0).strip() if m else ""
        norm = re.sub(r"\s+", "", line).lower()
        is_open = False if "закрит" in norm else ("відкрит" in norm)
        raw_reason = (m.group(1) if m and m.lastindex else line).strip()
        reason = re.sub(r"^(відкрито|закрито)(\s+для\s+руху\s+суден)?[\s–—-]*", "", raw_reason, flags=re.I).strip() or raw_reason
        canals.append({"canal_name": cname, "is_open": is_open, "status_text": "Відкрито" if is_open else "Закрито для руху суден", "reason": reason})

    pwr_keys = [
        ("Морський порт Південний", "МП Південний"),
        ("Морський порт Чорноморськ", "МП Чорноморськ"),
        ("Морський порт Одеса", "МП Одеса"),
        ("Морський порт Ізмаїл", "МП Ізмаїл"),
        ("Морський порт Рені", "МП Рені"),
        ("Морський порт Усть-Дунайськ", "МП Усть-Дунайськ"),
        ("Морський порт Миколаїв", "МП Миколаїв"),
        ("СМП «Ольвія»", "СМП «Ольвія»"),
        ("Морський порт Білгород-Дністровський", "МП Білгород-Дністровський"),
    ]
    inc_keys = [
        "МОРСЬКИЙ ПОРТ ПІВДЕННИЙ", "МОРСЬКИЙ ПОРТ ЧОРНОМОРЬСК", "МОРСЬКИЙ ПОРТ ОДЕСА",
        "МОРСЬКИЙ ПОРТ ІЗМАЇЛ", "МОРСЬКИЙ ПОРТ РЕНІ", "МОРСЬКИЙ ПОРТ УСТЬ-ДУНАЙСЬК",
        "МОРСЬКИЙ ПОРТ МИКОЛАЇВ", "СПЕЦІАЛІЗОВАНИЙ МОРСЬКИЙ ПОРТ ОЛЬВІЯ", "МОРСЬКИЙ ПОРТ БІЛГОРОД-ДНІСТРОВСЬКИЙ",
    ]
    all_pwr = [x[1] for x in pwr_keys]

    def slice_between(txt, marker, all_m, stop_w=None):
        idx = txt.find(marker)
        if idx < 0:
            return ""
        st = idx + len(marker)
        en = len(txt)
        for mm in all_m:
            if mm != marker:
                j = txt.find(mm, st)
                if st < j < en:
                    en = j
        if stop_w:
            sw = txt.find(stop_w, st)
            if st < sw < en:
                en = sw
        return txt[st:en].strip()

    ports, incs = [], []
    for idx, (pname, pmarker) in enumerate(pwr_keys):
        ptxt = slice_between(pwr_block, pmarker, all_pwr, "Диспетчер")
        itxt = slice_between(inc_block, inc_keys[idx], inc_keys) or slice_between(inc_block, pname.upper(), inc_keys)
        restricted = bool(re.search(r"відсутн[єя]\s+електроживлення|обмежен", ptxt, re.I)) or bool(
            re.search(re.escape(pname.replace("Морський порт ", "")) + r"[^;]{0,60}з обмеженнями", canal_block, re.I)
        )
        restored = (not restricted) and bool(re.search(r"відсутнє електропостачання[\s\S]*відновлено", itxt, re.I))
        has_inc = bool(itxt) and not re.search(r"Інформація щодо АП та НС за добу не надходила", itxt, re.I) and bool(
            re.search(r"влучання|БПЛА|пожеж|обстріл|пошкоджен", itxt, re.I)
        )
        pwr_details = (itxt.split("Інформація про руйнування")[0].replace("Для інформації", "").strip() + " " + ptxt).strip() if restored else (ptxt or "Працює в штатному режимі.")
        inc_sum = (itxt[itxt.find("Інформація про руйнування"):] if "Інформація про руйнування" in itxt else itxt) if has_inc else "Інформація щодо АП та НС за добу не надходила"

        if has_inc:
            cas_m = re.search(r"(\d+)\s*постраждал(?:ий|их)", inc_sum, re.I)
            is_marine = bool(re.search(r"аварійну\s+морську\s+подію|сів\s+на\s+мілину", inc_sum, re.I))
            incs.append({"port_or_area": pname, "incident_time": f"{report_date} {report_time}", "category": "marine_accident" if is_marine else "shelling_damage", "severity": "high" if (cas_m or not is_marine) else "medium", "description": inc_sum, "resolution": "Опрацьовано підрозділами ДСНС / АМПУ", "casualties": int(cas_m.group(1)) if cas_m else 0})
        if restored:
            incs.append({"port_or_area": pname, "incident_time": f"{report_date} {report_time}", "category": "power_outage", "severity": "medium", "description": itxt.split("Інформація про руйнування")[0].replace("Для інформації", "").strip(), "resolution": "Електропостачання відновлено на всіх об’єктах", "casualties": 0})
        if restricted:
            incs.append({"port_or_area": pname, "incident_time": f"{report_date} {report_time}", "category": "power_outage", "severity": "low", "description": ptxt or "Обмеження по енергозабезпеченню", "resolution": "Порт працює з обмеженнями по енергозабезпеченню", "casualties": 0})

        ports.append({
            "port_name": pname,
            "power_status": "restricted" if restricted else ("restored" if restored else "normal"),
            "power_details": pwr_details,
            "incidents_summary": inc_sum,
            "has_incident": has_inc,
            "operational_mode": "Обмеження живлення" if restricted else "Штатний режим",
        })

    return {
        "report_type": "ampu_bulletin",
        "report_date": report_date,
        "report_time": report_time,
        "period_start": per_m.group(1) if per_m else None,
        "period_end": per_m.group(2) if per_m else None,
        "title": f"Оперативна інформація ДП «АМПУ» станом на {report_time} {dmy}",
        "dispatcher_name": disp_m.group(1) if disp_m else "Диспетчер ДП «АМПУ»",
        "source_filename": filename,
        "units_on_duty": None,
        "units_total": None,
        "summary_notes": canal_block[:2000],
        "raw_payload": {"fullText": clean},
        "children": {"mprs_indicators": [], "port_statuses": ports, "canal_statuses": canals, "security_incidents": incs},
    }


def resolve_ice_number(parsed_num, file_num, prev_num):
    """Нумерація Л-1, Л-2, …: пріоритет — ім'я файлу, далі документ.
    Примусова послідовність лише для явних помилок шаблону (номер ≤ попереднього
    або «Л – 12» замість «Л – 2»). Великі розриви (Л-12 → Л-16) зберігаємо."""
    if file_num is not None:
        # Ім'я файлу («Льодова Л-16 на …») — найнадійніше; довіряємо йому завжди
        return file_num
    if parsed_num is not None:
        if prev_num is None:
            return parsed_num
        exp = prev_num + 1
        if parsed_num == exp:
            return parsed_num
        # Повтор того самого номера (шаблон не оновили) → наступний послідовний
        if parsed_num <= prev_num:
            return exp
        # Класична друкарська помилка: «Л – 12» замість «Л – 2» при prev < 10
        if prev_num < 10 and parsed_num >= 10 and (parsed_num % 10) == (exp % 10) and (parsed_num // 10) == 1:
            return exp
        return parsed_num
    return (prev_num + 1) if prev_num is not None else None


def renumber_ice_bulletin(parsed, filename, ent_id):
    """Виправляє номер Л (напр. «Л – 12» замість «Л – 2» через друкарську помилку в документі)."""
    ib = (parsed.get("raw_payload") or {}).get("iceBulletin")
    if not ib:
        return
    m = re.search(r"(\d+)\s*$", ib.get("documentNumber") or "")
    parsed_num = int(m.group(1)) if m else None
    fm = re.search(r"(?:^|[^А-Яа-яІіЇїЄєҐґA-Za-z])Л[-\s_–—]*(\d{1,3})(?!\d)", filename or "", re.I)
    file_num = int(fm.group(1)) if fm else None
    prev_num = None
    try:
        rows = sb_get("operational_reports", {
            "enterprise_id": f"eq.{ent_id}",
            "report_type": "eq.ampu_ice",
            "report_date": f"lte.{parsed['report_date']}",
            "select": "report_date,report_time,raw_payload,source_filename",
            "order": "report_date.desc,report_time.desc",
            "limit": "40",
        }) or []
        my_key = f"{parsed['report_date']} {parsed['report_time']}"
        best = ""
        for r in rows:
            b = (r.get("raw_payload") or {}).get("iceBulletin")
            if not b or (filename and r.get("source_filename") == filename):
                continue
            k = f"{str(r.get('report_date'))[:10]} {r.get('report_time')}"
            mm = re.search(r"(\d+)\s*$", b.get("documentNumber") or "")
            if not mm or k >= my_key:
                continue
            if prev_num is None or k > best:
                prev_num, best = int(mm.group(1)), k
    except Exception as ex:
        log(f"Не вдалося визначити попередній номер Л: {ex}", "WARN")
    num = resolve_ice_number(parsed_num, file_num, prev_num)
    if num is None or num == parsed_num:
        return
    old_doc, new_doc = ib["documentNumber"], f"№ Л – {num}"
    rx = re.compile(re.escape(old_doc) + r"(?!\d)")
    ib["documentNumber"] = new_doc
    for key in ("title", "summary_notes"):
        if parsed.get(key):
            parsed[key] = rx.sub(new_doc, parsed[key])


def get_smtp_sender(item):
    try:
        if getattr(item, "SenderEmailType", "") == "EX" and item.Sender is not None:
            ex = item.Sender.GetExchangeUser()
            if ex is not None and ex.PrimarySmtpAddress:
                return ex.PrimarySmtpAddress.strip().lower()
        return (getattr(item, "SenderEmailAddress", "") or "").strip().lower()
    except Exception:
        return (getattr(item, "SenderEmailAddress", "") or "").strip().lower()


def extract_forwarded_emails(body):
    return set(e.lower() for e in re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", body or "", re.I))


def collect_target_folders(store):
    folders = []
    try:
        inbox = store.GetDefaultFolder(6)
        folders.append((f"{store.DisplayName} / {inbox.Name}", inbox))
    except Exception as ex:
        log(f"Не вдалося відкрити 'Вхідні' у сховищі '{store.DisplayName}': {ex}", "WARN")

    if not SCAN_PST_AND_SUBFOLDERS:
        return folders

    def walk(folder, path_prefix):
        try:
            for sub in folder.Folders:
                sname = (getattr(sub, "Name", "") or "").strip()
                if sname.lower() in SKIP_FOLDER_NAMES:
                    continue
                spath = f"{path_prefix} / {sname}"
                if path_prefix == store.DisplayName and sname.lower() in {"inbox", "вхідні"}:
                    walk(sub, spath)
                    continue
                folders.append((spath, sub))
                walk(sub, spath)
        except Exception as ex:
            log(f"Помилка обходу підпапок '{path_prefix}': {ex}", "WARN")

    try:
        root = store.GetRootFolder()
        walk(root, store.DisplayName)
    except Exception as ex:
        log(f"Не вдалося прочитати кореневу папку сховища '{store.DisplayName}': {ex}", "WARN")

    # Пріоритет: папки на кшталт «Звіти_АМПУ» (листи від Сьоміна) — на початок списку
    def is_priority(path_name):
        low = (path_name or "").lower().replace("_", " ").replace("-", " ")
        return any(p in low for p in PRIORITY_FOLDER_NAMES)

    folders.sort(key=lambda x: (0 if is_priority(x[0]) else 1, x[0].lower()))
    priority = [p for p, _ in folders if is_priority(p)]
    if priority:
        log(f"Пріоритетні папки (Звіти_АМПУ тощо): {priority}")
    return folders


def run_once():
    log("Запуск циклу синхронізації Outlook -> Supabase...")
    sources = sb_get("mail_ingest_sources", {"is_active": "eq.true"})
    if not sources:
        log("У таблиці mail_ingest_sources немає активних джерел (is_active=true). Зупинка.", "WARN")
        return

    src_map = {s["email_address"].strip().lower(): s for s in sources}
    min_date = min(datetime.date.fromisoformat(s["sync_from_date"]) for s in sources)
    log(f"Активних джерел: {len(src_map)} ({', '.join(sorted(src_map.keys()))}); найраніша дата: {min_date}")

    enterprises = sb_get("enterprises", {"select": "id,code"})
    ent_by_code = {e["code"]: e["id"] for e in enterprises}

    outlook = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
    all_stores = list(outlook.Stores)
    log(f"Відкритих сховищ у Outlook: {len(all_stores)} -> {[s.DisplayName for s in all_stores]}")

    stats = {
        "mails_seen": 0,
        "mails_matched": 0,
        "mails_skipped_date": 0,
        "atts_found": 0,
        "saved": 0,
        "duplicates": 0,
        "errors": 0,
    }

    for store in all_stores:
        if TARGET_STORES and store.DisplayName not in TARGET_STORES:
            log(f"Пропущено сховище '{store.DisplayName}' (не в TARGET_STORES)")
            continue

        folders = collect_target_folders(store)
        log(f"Сховище '{store.DisplayName}': цільових папок — {len(folders)}")

        for fpath, folder in folders:
            try:
                items = folder.Items
                try:
                    items.Sort("[ReceivedTime]", True)
                except Exception:
                    pass
                total_items = items.Count
            except Exception as ex:
                log(f"Не вдалося отримати елементи з папки '{fpath}': {ex}", "WARN")
                continue

            log(f"Папка '{fpath}': елементів — {total_items}")
            folder_matched = 0

            for item in items:
                try:
                    if getattr(item, "Class", None) != 43:
                        continue
                    stats["mails_seen"] += 1

                    raw_dt = getattr(item, "ReceivedTime", None)
                    if not raw_dt:
                        continue
                    rec_dt = raw_dt.replace(tzinfo=None)

                    if rec_dt.date() < min_date:
                        stats["mails_skipped_date"] += 1
                        continue

                    sender = get_smtp_sender(item)
                    subject = getattr(item, "Subject", "") or "(без теми)"
                    body_emails = extract_forwarded_emails(getattr(item, "Body", ""))

                    matched_src = src_map.get(sender)
                    if not matched_src:
                        for em in body_emails:
                            if em in src_map:
                                matched_src = src_map[em]
                                break

                    if not matched_src:
                        continue

                    src_date = datetime.date.fromisoformat(matched_src["sync_from_date"])
                    if rec_dt.date() < src_date:
                        stats["mails_skipped_date"] += 1
                        continue

                    stats["mails_matched"] += 1
                    folder_matched += 1
                    log(f"Збіг листа [{rec_dt.strftime('%Y-%m-%d %H:%M')}] від '{sender or matched_src['email_address']}' | Тема: '{subject}'")

                    msg_id = (item.PropertyAccessor.GetProperty("http://schemas.microsoft.com/mapi/proptag/0x1035001E") or item.EntryID)[:200]
                    atts = list(item.Attachments)
                    if not atts:
                        log("  -> Лист не містить вкладень, пропущено.")
                        continue

                    for att in atts:
                        fname = getattr(att, "FileName", "") or ""
                        if not re.search(r"\.(pdf|docx|doc)$", fname, re.I):
                            log(f"  -> Вкладення '{fname}' пропущено (не PDF/DOC/DOCX).")
                            continue

                        stats["atts_found"] += 1

                        existing = sb_get("mail_ingest_logs", {"message_id": f"eq.{msg_id}", "filename": f"eq.{fname}", "select": "id"})
                        if existing:
                            stats["duplicates"] += 1
                            log(f"  -> Дублікат за message_id + filename: '{fname}'")
                            continue

                        with tempfile.TemporaryDirectory() as tmpdir:
                            fpath_local = os.path.join(tmpdir, fname)
                            att.SaveAsFile(fpath_local)
                            with open(fpath_local, "rb") as f:
                                sha = hashlib.sha256(f.read()).hexdigest()

                            if sb_get("mail_ingest_logs", {"file_sha256": f"eq.{sha}", "status": "eq.processed", "select": "id"}):
                                stats["duplicates"] += 1
                                log(f"  -> Дублікат за SHA-256: '{fname}'")
                                sb_post("mail_ingest_logs", {
                                    "mailbox": fpath,
                                    "message_id": msg_id,
                                    "sender_email": sender or matched_src["email_address"],
                                    "subject": subject,
                                    "received_at": rec_dt.isoformat(),
                                    "filename": fname,
                                    "file_sha256": sha,
                                    "status": "duplicate",
                                })
                                continue

                            try:
                                if fname.lower().endswith(".docx"):
                                    text = extract_text_docx(fpath_local)
                                elif fname.lower().endswith(".doc"):
                                    text = extract_text_doc_via_word(fpath_local)
                                else:
                                    text = extract_text_pdf(fpath_local)

                                parsed = parse_report_text(text, fname, matched_src.get("enterprise_hint", "auto"))
                                ent_code = "MPRS" if parsed["report_type"] == "mprs_daily" else "AMPU"
                                ent_id = ent_by_code[ent_code]
                                renumber_ice_bulletin(parsed, fname, ent_id)

                                # Льодовий бюлетень Л і звичайний бюлетень АМПУ мають однаковий report_type —
                                # дублікатом вважаємо лише запис того ж виду.
                                new_is_ice = bool((parsed.get("raw_payload") or {}).get("iceBulletin"))
                                dup = [
                                    d for d in (sb_get("operational_reports", {
                                        "enterprise_id": f"eq.{ent_id}",
                                        "report_type": f"eq.{parsed['report_type']}",
                                        "report_date": f"eq.{parsed['report_date']}",
                                        "report_time": f"eq.{parsed['report_time']}",
                                        "select": "id,raw_payload",
                                    }) or [])
                                    if bool((d.get("raw_payload") or {}).get("iceBulletin")) == new_is_ice
                                ]
                                if dup:
                                    stats["duplicates"] += 1
                                    log(f"  -> Звіт уже існує в БД ({ent_code} {parsed['report_date']} {parsed['report_time']}): '{fname}'")
                                    sb_post("mail_ingest_logs", {
                                        "mailbox": fpath,
                                        "message_id": msg_id,
                                        "sender_email": sender or matched_src["email_address"],
                                        "subject": subject,
                                        "received_at": rec_dt.isoformat(),
                                        "filename": fname,
                                        "file_sha256": sha,
                                        "status": "duplicate",
                                        "report_id": dup[0]["id"],
                                    })
                                    continue

                                children = parsed.pop("children")
                                parsed["enterprise_id"] = ent_id
                                parsed["status"] = AUTO_REPORT_STATUS
                                saved = sb_post("rpc/save_operational_report", {"p_report": parsed, "p_is_update": False, "p_children": children})
                                rep_id = saved["id"] if isinstance(saved, dict) else saved[0]["id"]

                                sb_post("mail_ingest_logs", {
                                    "mailbox": fpath,
                                    "message_id": msg_id,
                                    "sender_email": sender or matched_src["email_address"],
                                    "subject": subject,
                                    "received_at": rec_dt.isoformat(),
                                    "filename": fname,
                                    "file_sha256": sha,
                                    "status": "processed",
                                    "report_id": rep_id,
                                })
                                stats["saved"] += 1
                                log(f"  -> ЗБЕРЕЖЕНО звіт #{rep_id} [{ent_code} | {parsed['report_date']} {parsed['report_time']}] з файлу '{fname}'")
                            except Exception as ex:
                                stats["errors"] += 1
                                log(f"  -> ПОМИЛКА обробки файлу '{fname}': {ex}", "ERROR")
                                sb_post("mail_ingest_logs", {
                                    "mailbox": fpath,
                                    "message_id": msg_id,
                                    "sender_email": sender or matched_src["email_address"],
                                    "subject": subject,
                                    "received_at": rec_dt.isoformat(),
                                    "filename": fname,
                                    "file_sha256": sha,
                                    "status": "error",
                                    "error_message": str(ex)[:500],
                                })
                except Exception as item_ex:
                    stats["errors"] += 1
                    log(f"Помилка читання листа у папці '{fpath}': {item_ex}", "ERROR")

            log(f"Завершено папку '{fpath}': збігів листів — {folder_matched}")

    log(
        f"Підсумок циклу: перевірено листів={stats['mails_seen']}, "
        f"збігів за джерелом/датою={stats['mails_matched']}, пропущено за датою={stats['mails_skipped_date']}, "
        f"вкладень={stats['atts_found']}, збережено={stats['saved']}, "
        f"дублікатів={stats['duplicates']}, помилок={stats['errors']}"
    )


def parse_args():
    parser = argparse.ArgumentParser(description="Синхронізація звітів з Outlook у Supabase")
    parser.add_argument("--once", action="store_true", help="Виконати один прогін і завершити роботу")
    parser.add_argument("--interval", type=int, default=300, help="Інтервал фонового опитування в секундах (за замовчуванням 300)")
    parser.add_argument("--port", type=int, default=DEFAULT_LOCK_PORT, help=f"Локальний порт блокування копії (за замовчуванням {DEFAULT_LOCK_PORT})")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    _lock_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        _lock_sock.bind(("127.0.0.1", args.port))
    except OSError:
        print(f"Скрипт вже запущений або порт {args.port} зайнятий.", flush=True)
        sys.exit(0)

    if args.once:
        try:
            run_once()
        except Exception as exc:
            log(f"Помилка одноразового запуску: {exc}", "ERROR")
            sys.exit(1)
        sys.exit(0)

    log(f"Фонову синхронізацію запущено (порт {args.port}, інтервал {args.interval} сек). Лог: {LOG_PATH}")
    while True:
        try:
            run_once()
            log("Цикл перевірки Outlook завершено успішно.")
        except Exception as exc:
            log(f"Помилка циклу (Outlook ще не відкритий або збій мережі): {exc}", "ERROR")
        time.sleep(args.interval)
