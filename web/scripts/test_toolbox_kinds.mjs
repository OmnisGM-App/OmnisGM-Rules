// Подписи страниц записей «Gameplay Toolbox» (#560) сверяются с текстом главы SRD и со списком ресурсов парсера.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { TOOLBOX_KINDS, POISON_TYPE, TRAP_SEVERITY, trapTiersLabel } from '../src/lib/toolbox-kinds.ts';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
let failed = 0;
/** @param {string} name @param {boolean} ok @param {string} [detail] */
function check(name, ok, detail = '') {
  if (!ok) { failed++; console.error(`✗ ${name}${detail ? `: ${detail}` : ''}`); }
}
/** @type {(name: string, got: unknown, want: unknown) => void} */
const eq = (name, got, want) => check(name, JSON.stringify(got) === JSON.stringify(want), `${JSON.stringify(got)} ≠ ${JSON.stringify(want)}`);

const config = readFileSync(resolve(ROOT, '.github/scripts/config.py'), 'utf8');
const block = /_TOOLBOX = \{\n([\s\S]*?)\n\}/.exec(config)?.[1] ?? '';
const declared = [...block.matchAll(/^\s+"([a-z-]+)": \(\d+, "([^"]+)", "([^"]+)"\)/gm)].map((m) => ({ res: m[1], en: m[2], ru: m[3] }));
check('config.py: раздел _TOOLBOX прочитан', declared.length > 0);
eq('ресурсы сайта = ресурсы парсера', TOOLBOX_KINDS.map((k) => k.res).sort(), declared.map((d) => d.res).sort());
for (const d of declared) {
  eq(`заголовок раздела ${d.res} = раздел парсера`, TOOLBOX_KINDS.find((k) => k.res === d.res)?.section, [d.ru, d.en]);
}

const parser = readFileSync(resolve(ROOT, '.github/scripts/parsers/toolbox.py'), 'utf8');
/** @param {string} name */
const pyValues = (name) => [...new Set([...(new RegExp(`^${name} = \\{([^}]*)\\}`, 'm').exec(parser)?.[1] ?? '').matchAll(/: "([a-z]+)"/g)].map((m) => m[1]))].sort();
eq('ключи видов яда = значения парсера', Object.keys(POISON_TYPE).sort(), pyValues('POISON_TYPES'));
eq('ключи ступеней ловушки = значения парсера', Object.keys(TRAP_SEVERITY).sort(), pyValues('SEVERITY'));

for (const [i, lang] of /** @type {const} */ ([[0, 'ru'], [1, 'en']])) {
  const lines = readFileSync(resolve(ROOT, `src/dnd/srd-5.2/${lang}/09_GameplayToolbox.md`), 'utf8').split('\n');
  const italic = lines.map((l) => /^\*([^*].*)\*$/.exec(l)?.[1]).filter((l) => l !== undefined);
  const labels = Object.values(POISON_TYPE).map((p) => p[i]);
  const poisonLines = italic.filter((l) => / (Poison|яд)$/.test(l));
  check(`${lang}: строки вида яда найдены`, poisonLines.length > 0);
  for (const l of poisonLines) check(`${lang}: вид яда «${l}» есть в подписях`, labels.includes(l));
  const contagion = TOOLBOX_KINDS.find((k) => k.res === 'contagions')?.one[i] ?? '';
  check(`${lang}: подпись заражения «${contagion}» стоит строкой в главе`, italic.includes(contagion));

  const severityOf = Object.fromEntries(Object.entries(TRAP_SEVERITY).map(([k, v]) => [v[i].toLowerCase(), k]));
  const trapLines = italic.filter((l) => /\((Levels|уровни) \d+–\d+\)$/.test(l));
  check(`${lang}: строки ступеней ловушек найдены`, trapLines.length > 0);
  for (const l of trapLines) {
    const tiers = [...l.matchAll(/([^()]+?) \((?:Levels|уровни) (\d+–\d+)\)/g)].map((m) => ({
      severity: severityOf[m[1].trim().replace(/^(or|или) /, '').toLowerCase()],
      levels: m[2],
    }));
    check(`${lang}: ступени «${l}» распознаны`, tiers.every((t) => t.severity));
    if (!tiers.every((t) => t.severity)) continue;
    eq(`${lang}: подпись ступеней повторяет строку главы`, trapTiersLabel(tiers, lang), l);
  }
  check(`${lang}: есть ловушка с двумя ступенями`, trapLines.some((l) => / (or|или) /.test(l)));
}

if (failed) {
  console.error(`\n❌ Подписи записей «Gameplay Toolbox»: ${failed} проверок не прошло`);
  process.exit(1);
}
console.log('✓ Подписи записей «Gameplay Toolbox»: все проверки прошли');
