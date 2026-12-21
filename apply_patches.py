#!/usr/bin/env python3
"""
Застосування патчів до index.html (льодовий парсер, дашборди тощо).
Перед будь-якою зміною перевіряє наявність файлу.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TARGET = ROOT / "index.html"


def require_index(path: Path) -> Path:
    if not path.exists():
        print(f"ПОМИЛКА: файл не знайдено: {path}", file=sys.stderr)
        print("Переконайтеся, що index.html лежить у корені репозиторію (або вкажіть --target).", file=sys.stderr)
        sys.exit(1)
    if not path.is_file():
        print(f"ПОМИЛКА: шлях існує, але це не файл: {path}", file=sys.stderr)
        sys.exit(1)
    if path.stat().st_size < 10_000:
        print(f"ПОМИЛКА: файл занадто малий ({path.stat().st_size} байт) — схоже, не повний index.html.", file=sys.stderr)
        sys.exit(1)
    return path


def backup(path: Path) -> Path:
    bak = path.with_suffix(path.suffix + ".bak")
    shutil.copy2(path, bak)
    return bak


def already_patched(text: str) -> dict:
    return {
        "ice_parser": "function parseIceBulletin" in text and "isIceBulletinText" in text,
        "ice_dashboard": "Льодова обстановка" in text,
        "toggle_dashboard": "activeEntDash" in text,
        "h_in_app": "function App(){" in text and "var h = React.createElement" in text,
        "split_ports": "splitPortEntries" in text,
        "mail_ui": "mail_ingest_sources" in text,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Перевірка / застосування патчів Ops-Reporting")
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET, help="Шлях до index.html")
    ap.add_argument("--check-only", action="store_true", help="Лише перевірити стан, без змін")
    args = ap.parse_args()

    target = require_index(args.target.resolve())
    text = target.read_text(encoding="utf-8")
    status = already_patched(text)

    print(f"Файл: {target} ({target.stat().st_size:,} байт)")
    print("Стан патчів:")
    for k, v in status.items():
        print(f"  [{'OK' if v else '—'}] {k}")

    if args.check_only:
        missing = [k for k, v in status.items() if not v]
        sys.exit(0 if not missing else 2)

    if all(status.values()):
        print("Усі ключові патчі вже присутні. Змін не потрібно.")
        return

    # Цей репозиторій поставляється вже зібраним index.html.
    # Скрипт служить страховкою: якщо хтось підмінив файл — повідомляємо.
    print()
    print("Увага: цей репозиторій містить уже зібраний index.html.")
    print("Якщо патчі відсутні — відновіть файл з гілки main або з архіву релізу.")
    bak = backup(target)
    print(f"Резервну копію збережено: {bak}")
    sys.exit(2)


if __name__ == "__main__":
    main()
