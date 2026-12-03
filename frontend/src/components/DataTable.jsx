export default function DataTable({ columns, rows, actions }) {
  return <div className="table-scroll"><table><thead><tr>{columns.map((column) =>
    <th key={column.key}>{column.label}</th>)}{actions && <th>Actions</th>}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={row.id ?? index}>
      {columns.map((column) => <td key={column.key}>{column.render ? column.render(row) : row[column.key] ?? '—'}</td>)}
      {actions && <td>{actions(row)}</td>}</tr>)}</tbody></table></div>;
}
