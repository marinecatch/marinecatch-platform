import { color } from '../tokens.js';

/**
 * columns: [{ key, label, render?: (row) => node, width? }]
 * rows: array of data objects
 * rowKey: (row) => string|number
 */
export function DataTable({ columns, rows, rowKey, emptyMessage = 'No records found.', onRowClick }) {
  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13.5 }}>
        <thead>
          <tr>
            {columns.map(c => (
              <th key={c.key} style={{
                textAlign: 'left', padding: '10px 14px', color: color.textFaint, fontWeight: 700,
                fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.05em',
                borderBottom: `2px solid ${color.border}`, width: c.width, whiteSpace: 'nowrap',
              }}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr
              key={rowKey ? rowKey(row) : i}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              style={{
                background: i % 2 === 1 ? color.surfaceSunken : 'transparent',
                cursor: onRowClick ? 'pointer' : 'default',
                transition: 'background 0.1s ease',
              }}
              onMouseEnter={e => { if (onRowClick) e.currentTarget.style.background = color.infoBg; }}
              onMouseLeave={e => { e.currentTarget.style.background = i % 2 === 1 ? color.surfaceSunken : 'transparent'; }}
            >
              {columns.map(c => (
                <td key={c.key} style={{ padding: '11px 14px', color: color.text, borderBottom: `1px solid ${color.border}` }}>
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
            </tr>
          ))}
          {rows.length === 0 && (
            <tr>
              <td colSpan={columns.length} style={{ padding: '32px 14px', textAlign: 'center', color: color.textFaint, fontStyle: 'italic' }}>
                {emptyMessage}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
