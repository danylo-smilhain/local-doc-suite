// Панель поиска инструментов: поле ввода и найденное (src/search.ts).
// Enter открывает лучший результат; Esc и клик вне панели закрывают ее (useDismiss).
import React, { forwardRef, useState } from 'react';
import { searchTools } from '../search';
import type { Tool } from '../tools';
import type { ToolText } from '../toolText';

type Props = {
  label: string;
  placeholder: string;
  empty: string;
  toolText: (id: string) => ToolText;
  onPick: (tool: Tool) => void;
};

export const ToolSearch = forwardRef<HTMLDivElement, Props>(({ label, placeholder, empty, toolText, onPick }, panelRef) => {
  const [query, setQuery] = useState('');
  const found = searchTools(query, toolText);
  return (
    <div ref={panelRef} id="tool-search" role="search"
         className="absolute inset-x-2 sm:inset-x-auto sm:end-4 sm:w-[28rem] top-full mt-2 max-h-[80vh] overflow-y-auto bg-white rounded-2xl shadow-[0_8px_30px_rgba(34,34,51,0.12)] p-4 text-start">
      <input type="search" autoFocus value={query} aria-label={label} placeholder={placeholder}
             onChange={(e) => setQuery(e.target.value)}
             onKeyDown={(e) => { if (e.key === 'Enter' && found.length) onPick(found[0]); }}
             className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-[#e5322d]" />
      {query.trim() && (found.length ? (
        <ul aria-label={label} className="mt-3 space-y-1">
          {found.map((tool) => (
            <li key={tool.id}>
              <button type="button" onClick={() => onPick(tool)}
                      className="flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-start hover:bg-gray-50 hover:text-[#e5322d] transition">
                <span className="shrink-0">{React.cloneElement(tool.icon, { size: 28 })}</span>
                <span>
                  <span className="block text-sm font-medium text-[#33333b]">{toolText(tool.id).t}</span>
                  <span className="block text-xs text-gray-500">{toolText(tool.id).d}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 px-2 text-sm text-gray-500">{empty}</p>
      ))}
    </div>
  );
});
ToolSearch.displayName = 'ToolSearch';
