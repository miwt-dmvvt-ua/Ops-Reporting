#!/usr/bin/env node
/**
 * Перевірка зібраного Tailwind CSS перед деплоєм.
 * - файл існує і не порожній
 * - містить ключові утиліти
 * - розмір у розумних межах (оптимізований purge)
 */
const fs = require("fs");
const path = require("path");

const cssPath = path.join(__dirname, "..", "assets", "tailwind.min.css");
const htmlPath = path.join(__dirname, "..", "index.html");

if (!fs.existsSync(cssPath)) {
  console.error("FAIL: assets/tailwind.min.css не знайдено. Запустіть: npm run build:css");
  process.exit(1);
}

const css = fs.readFileSync(cssPath, "utf8");
const size = Buffer.byteLength(css, "utf8");
const kb = (size / 1024).toFixed(1);

if (size < 5_000) {
  console.error(`FAIL: CSS занадто малий (${kb} KB) — схоже, purge видалив усе.`);
  process.exit(1);
}
// CDN full build ~300KB+; purged має бути значно меншим
if (size > 250_000) {
  console.error(`FAIL: CSS занадто великий (${kb} KB). Перевірте content/safelist.`);
  process.exit(1);
}

const must = [".flex", ".grid", ".hidden", ".text-", ".bg-", ".rounded", ".p-", ".gap-"];
for (const m of must) {
  if (!css.includes(m)) {
    console.error(`FAIL: у CSS немає очікуваного фрагмента: ${m}`);
    process.exit(1);
  }
}

const html = fs.readFileSync(htmlPath, "utf8");
if (!html.includes("assets/tailwind.min.css") && !html.includes("tailwind.min.css")) {
  console.error("FAIL: index.html не підключає tailwind.min.css");
  process.exit(1);
}
// Не має тягнути повний Play CDN у проді (якщо лишився — попередження)
if (html.includes("cdn.tailwindcss.com")) {
  console.warn("WARN: у index.html залишилось посилання на cdn.tailwindcss.com — у CI воно має замінюватись або бути прибране.");
}

console.log(`OK: assets/tailwind.min.css — ${kb} KB (${size} bytes)`);
process.exit(0);
