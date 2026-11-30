// Поиск инструмента по словам: названию и описанию на языке интерфейса,
// английским названию и описанию, именам форматов и программ.
//
// Словарь
// - запрос: что человек ввел в поле поиска;
// - слово: часть запроса между пробелами; найдено должно быть каждое;
// - текст инструмента: все, где слово ищется, приведенное к одному виду
//   (регистр, диакритика и апострофы не важны: «ОБ’ЄДНАТИ» = «обєднати»).
import { en } from './locales';
import { toolsConfig, type Tool } from './tools';
import { toolTextOf, type ToolText } from './toolText';

// Одно и то же под разными именами: формат, его старый формат, программа
const SAME = [['docx', 'doc', 'word'], ['xlsx', 'xls', 'excel'], ['pptx', 'ppt', 'powerpoint'],
  ['md', 'markdown'], ['jpg', 'jpeg']];
const NAMES_OF: Record<string, string[]> = Object.fromEntries(SAME.flatMap((group) => group.map((n) => [n, group])));

// Один вид для сравнения: без регистра, диакритики (й ~ и, ё ~ е), апострофов
export const normalized = (text: string): string =>
  text.normalize('NFKD').replace(/\p{M}/gu, '').replace(/['’ʼ`´]/g, '').toLowerCase();

const wordsOf = (query: string): string[] =>
  normalized(query).split(/[\s,;/→>]+/).filter(Boolean);

function haystack(tool: Tool, own: ToolText): string {
  const english = toolTextOf(en, tool.id);
  const names = tool.id.split('-').flatMap((part) => NAMES_OF[part] ?? [part]);
  return normalized([own.t, own.d, english.t, english.d, ...names].join(' '));
}

// Лучше то, где совпало название: целиком, началом, всеми словами
function rank(title: string, query: string, words: string[]): number {
  const name = normalized(title);
  if (name === query) return 0;
  if (name.startsWith(query)) return 1;
  return words.every((w) => name.includes(w)) ? 2 : 3;
}

// Инструменты, в тексте которых есть каждое слово запроса, лучшие первыми;
// при равенстве — в порядке каталога.
export function searchTools(query: string, textOf: (id: string) => ToolText): Tool[] {
  const words = wordsOf(query);
  if (!words.length) return [];
  const whole = words.join(' ');
  return toolsConfig
    .map((tool, order) => ({ tool, order, own: textOf(tool.id) }))
    .filter(({ tool, own }) => {
      const text = haystack(tool, own);
      return words.every((w) => text.includes(w));
    })
    .map((hit) => ({ ...hit, score: rank(hit.own.t, whole, words) }))
    .sort((a, b) => a.score - b.score || a.order - b.order)
    .map(({ tool }) => tool);
}
