import { describe, it, expect } from 'vitest';
import { LANGUAGES, en, loadMessages, type Messages } from './locales';
import { toolsConfig } from './tools';
import { toolTextOf } from './toolText';
import { searchTools } from './search';

const ids = (query: string, t: Messages) => searchTools(query, (id) => toolTextOf(t, id)).map((tool) => tool.id);

describe('Tool search', () => {
  it('finds a tool by words of its name, the best match first', () => {
    expect(ids('pdf word', en)[0]).toBe('pdf-to-word');
    expect(ids('Merge PDF', en)[0]).toBe('merge-pdf');
  });

  it('needs every word: "merge" alone finds all merges, "merge xlsx" the spreadsheet ones', () => {
    const merges = toolsConfig.filter((tool) => tool.category === 'merge').map((tool) => tool.id);
    expect(ids('merge', en)).toEqual(expect.arrayContaining(merges));
    expect(ids('merge xlsx', en)).toEqual(['merge-xlsx', 'merge-xls']);     // XLS is the older XLSX
  });

  it('ignores case, accents and the kind of apostrophe', async () => {
    const uk = await loadMessages('uk');
    for (const query of ["об'єднати pdf", 'ОБ’ЄДНАТИ PDF', 'обʼєднати pdf', 'обєднати pdf']) {
      expect(ids(query, uk)[0], query).toBe('merge-pdf');
    }
    expect(ids('FUSIONNER pdf', await loadMessages('fr'))[0]).toBe('merge-pdf');
  });

  it('knows programs by name in any language: excel, word, powerpoint', async () => {
    const ja = await loadMessages('ja');
    expect(ids('excel', ja)).toEqual(expect.arrayContaining(['merge-xlsx', 'merge-xls', 'xlsx-to-xls']));
    expect(ids('word pdf', ja)).toContain('pdf-to-word');
    expect(ids('docx pdf', ja)).toContain('word-to-pdf');
    expect(ids('powerpoint', ja)).toContain('pdf-to-pptx');
  });

  it('understands English words whatever the interface language', async () => {
    expect(ids('merge pdf', await loadMessages('ar'))[0]).toBe('merge-pdf');
  });

  it.each(LANGUAGES.map((l) => l.code))('%s: every tool is found by its own name', async (code) => {
    const t = await loadMessages(code);
    for (const tool of toolsConfig) {
      const title = toolTextOf(t, tool.id).t;
      expect(ids(title, t), `${code} ${tool.id} "${title}"`).toContain(tool.id);
    }
  });

  it('finds nothing for an empty query or one no tool matches', () => {
    expect(ids('', en)).toEqual([]);
    expect(ids('   ', en)).toEqual([]);
    expect(ids('zzqx', en)).toEqual([]);
  });
});
