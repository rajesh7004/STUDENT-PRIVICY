export default function DatasetUpload({ dataset, setDataset, upload }) {
  return <section className="panel"><h3>Upload a dataset</h3><div className="upload">
    <select value={dataset} onChange={(event) => setDataset(event.target.value)}>
      {['students', 'marks', 'attendance', 'placements'].map((name) => <option key={name}>{name}</option>)}
    </select>
    <input type="file" accept=".csv" onChange={upload} />
    <small>CSV headers must match the selected dataset.</small>
  </div></section>;
}
