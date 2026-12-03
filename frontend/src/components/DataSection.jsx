import DataTable from './DataTable';

export default function DataSection({ title, columns, rows }) {
  const tableColumns = columns.map((key) => ({ key, label: key }));
  return <section className="panel"><div className="section-head"><h3>{title}</h3></div>
    <DataTable columns={tableColumns} rows={rows} /></section>;
}
