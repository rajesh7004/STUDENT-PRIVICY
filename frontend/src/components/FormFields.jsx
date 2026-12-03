const departments = ['MCA', 'MBA', 'CSE', 'ISE'];

export function TextInput({ label, type = 'text', value, onChange, ...props }) {
  return <label>{label}<input type={type} value={value} onChange={(event) => onChange(event.target.value)} required {...props} /></label>;
}

export function SelectInput({ label, value, onChange, options }) {
  return <label>{label}<select value={value} onChange={(event) => onChange(event.target.value)}>{options.map((option) => <option key={option} value={option}>{option}</option>)}</select></label>;
}

export function DepartmentSelect({ value, onChange }) {
  return <SelectInput label="Department" value={value} onChange={onChange} options={departments} />;
}
