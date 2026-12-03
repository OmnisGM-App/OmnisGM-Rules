import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

// Записи главы «Gameplay Toolbox» (#560): /{lang}/dnd/srd-5.2/gameplay-toolbox/{kind}/{slug}/ и хаб /all/.
const BASE = '/dnd/srd-5.2/gameplay-toolbox';
const DATA = path.resolve(process.cwd(), 'src/data/api/dnd/srd52');
const total = (lang: string) =>
  ['poisons', 'contagions', 'traps', 'environmental-effects']
    .map((r) => JSON.parse(fs.readFileSync(path.join(DATA, lang, r, 'meta.json'), 'utf-8')).total as number)
    .reduce((a, b) => a + b, 0);

const stat = (page: import('@playwright/test').Page, label: string) => page.locator('.item-stat .item-row', { hasText: label }).locator('dd');

test('яд: имя без цены, EN-имя, цена и вид, ссылка на состояние', async ({ page }) => {
  await page.goto(`/ru${BASE}/poisons/assassin-s-blood/`);
  await expect(page.locator('.rd-doc h1')).toContainText('Кровь убийцы');
  await expect(page.locator('.rd-doc h1')).not.toContainText('зм');
  await expect(page.locator('.ent-en')).toHaveText("Assassin's Blood");
  await expect(stat(page, 'Цена')).toHaveText('150 зм');
  await expect(stat(page, 'Вид')).toHaveText('Проглатываемый яд');
  await expect(page.locator('.rd-doc a.ent-link[href*="/rules-glossary/conditions/poisoned/"]').first()).toBeVisible();
});

test('магическое заражение: вид в шапке, строки курсивом в тексте нет', async ({ page }) => {
  await page.goto(`/en${BASE}/contagions/cackle-fever/`);
  await expect(page.locator('.rd-doc h1')).toContainText('Cackle Fever');
  await expect(page.locator('.item-meta-line')).toHaveText('Magical Contagion');
  await expect(page.locator('.rd-doc > p em', { hasText: /^Magical Contagion$/ })).toHaveCount(0);
});

test('ловушка: две ступени одной строкой, триггер, длительность, таблица в обёртке', async ({ page }) => {
  await page.goto(`/ru${BASE}/traps/rolling-stone/`);
  await expect(stat(page, 'Ловушка')).toHaveText('Смертельная ловушка (уровни 11–16) или ловушка-неприятность (уровни 17–20)');
  await expect(stat(page, 'Триггер')).toHaveText('Существо наступает на нажимную плиту');
  await expect(stat(page, 'Длительность')).not.toBeEmpty();
  await page.goto(`/en${BASE}/traps/collapsing-roof/`);
  await expect(page.locator('.rd-doc .rd-table-wrap > table')).toHaveCount(1);
});

test('эффект окружающей среды: страница и соседи того же вида', async ({ page }) => {
  await page.goto(`/en${BASE}/environmental-effects/extreme-cold/`);
  await expect(page.locator('.rd-doc h1')).toContainText('Extreme Cold');
  const rel = page.locator('.ent-related a');
  await expect(rel).toHaveCount(8);
  await expect(page.locator('.ent-related a[href$="/environmental-effects/extreme-cold/"]')).toHaveCount(0);
});

test('страница записи: футер SRD, строка о знаках, hreflang, индексируема, в sitemap и в индексе поиска', async ({ page, request }) => {
  const res = await page.goto(`/en${BASE}/traps/falling-net/`);
  expect(res?.status()).toBe(200);
  await expect(page.locator('.rd-attrib')).toContainText('CC BY 4.0');
  await expect(page.getByTestId('trademark')).toContainText('not affiliated with or endorsed by Wizards of the Coast');
  await expect(page.locator('link[rel="alternate"][hreflang="ru"]')).toHaveAttribute('href', /\/ru\/dnd\/srd-5\.2\/gameplay-toolbox\/traps\/falling-net\/$/);
  await expect(page.locator('meta[name="robots"][content*="noindex"]')).toHaveCount(0);
  await expect(page.locator('article.rd-doc[data-pagefind-body]')).toHaveAttribute('data-pagefind-meta', 'title:Falling Net');
  const sm = await (await request.get('/sitemap-0.xml')).text();
  for (const url of ['poisons/assassin-s-blood/', 'contagions/sight-rot/', 'traps/falling-net/', 'environmental-effects/thin-ice/', 'all/']) {
    expect(sm, url).toContain(`/en${BASE}/${url}`);
  }
});

test('хаб: ссылки на все записи языка, пункт навигации ведёт на него', async ({ page }) => {
  for (const lang of ['en', 'ru']) {
    await page.goto(`/${lang}${BASE}/all/`);
    await expect(page.locator('.hub-table tbody a')).toHaveCount(total(lang));
  }
  await expect(page.locator(`a[href="/ru${BASE}/all/"]`).first()).toBeAttached();
});
