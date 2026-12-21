#!/usr/bin/env python3
"""Швидкі перевірки SPA перед деплоєм."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
html = (ROOT / "index.html").read_text(encoding="utf-8")
errors: list[str] = []

checks = [
    (len(html) > 50_000, "index.html занадто малий"),
    ("ops-login-shell" in html, "немає патчу сторінки входу (ops-login-shell)"),
    ("ReactDOM.createRoot" in html or "createRoot" in html, "немає React root"),
    ("supabase" in html.lower(), "немає Supabase клієнта"),
    ("leaflet" in html.lower(), "немає Leaflet"),
    ("assets/tailwind.min.css" in html or 'href="tailwind.min.css"' in html, "не підключено Tailwind CSS"),
    ("cdn.tailwindcss.com" not in html, "залишився Play CDN Tailwind (має бути зібраний CSS)"),
]

for ok, msg in checks:
    if not ok:
        errors.append(msg)

# Баланс простих дужок у великому inline-скрипті не перевіряємо глибоко
if "function App()" not in html and "function App(){" not in html:
    errors.append("немає App()")

if errors:
    print("FAIL:")
    for e in errors:
        print(f"  - {e}")
    sys.exit(1)

print("OK: index.html structure checks passed")
sys.exit(0)
