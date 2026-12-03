// Виды записей главы «Gameplay Toolbox» SRD 5.2 (#560): ресурс API, сегмент URL и подписи в терминах самой главы.
// Один список на страницы записей, хаб и счётчик хаба документа.

export interface ToolboxKind {
  res: string;
  seg: string;
  /** Подпись одной записи — для заголовка страницы. */
  one: [ru: string, en: string];
  /** Заголовок раздела главы, откуда записи. */
  section: [ru: string, en: string];
}

export const TOOLBOX_KINDS: ToolboxKind[] = [
  { res: 'poisons', seg: 'poisons', one: ['Яд', 'Poison'], section: ['Примеры ядов', 'Sample Poisons'] },
  { res: 'contagions', seg: 'contagions', one: ['Магическое заражение', 'Magical Contagion'], section: ['Примеры заражений', 'Example Contagions'] },
  { res: 'traps', seg: 'traps', one: ['Ловушка', 'Trap'], section: ['Примеры ловушек', 'Example Traps'] },
  {
    res: 'environmental-effects', seg: 'environmental-effects',
    one: ['Эффект окружающей среды', 'Environmental Effect'], section: ['Эффекты окружающей среды', 'Environmental Effects'],
  },
];

export const POISON_TYPE: Record<string, [string, string]> = {
  contact: ['Контактный яд', 'Contact Poison'],
  ingested: ['Проглатываемый яд', 'Ingested Poison'],
  inhaled: ['Вдыхаемый яд', 'Inhaled Poison'],
  injury: ['Раневой яд', 'Injury Poison'],
};

export const TRAP_SEVERITY: Record<string, [string, string]> = {
  deadly: ['Смертельная ловушка', 'Deadly Trap'],
  nuisance: ['Ловушка-неприятность', 'Nuisance Trap'],
};

/** Строка вида ловушки, как в главе: «Deadly Trap (Levels 11–16) or Nuisance Trap (Levels 17–20)». */
export function trapTiersLabel(tiers: { severity: string; levels: string }[], lang: 'en' | 'ru'): string {
  const i = lang === 'ru' ? 0 : 1;
  const parts = tiers.map((t) => `${TRAP_SEVERITY[t.severity][i]} (${lang === 'ru' ? 'уровни' : 'Levels'} ${t.levels})`);
  if (lang === 'ru') return parts.map((p, n) => (n ? p[0].toLowerCase() + p.slice(1) : p)).join(' или ');
  return parts.join(' or ');
}
