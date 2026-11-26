// Dựng form tham số từ param_schema do backend trả về
export default function ParamForm({ schema, values, onChange }) {
  const set = (k, v) => onChange({ ...values, [k]: v })
  return (
    <div className="params">
      {schema.map((p) => {
        const v = values[p.key] ?? p.default
        if (p.type === 'bool')
          return <label key={p.key} className="check"><input type="checkbox" checked={!!v} onChange={(e) => set(p.key, e.target.checked)} />{p.label}</label>
        if (p.type === 'select')
          return (
            <label key={p.key}>{p.label}
              <select value={v} onChange={(e) => set(p.key, e.target.value)}>{p.options.map((o) => <option key={o}>{o}</option>)}</select>
            </label>
          )
        return (
          <label key={p.key}>{p.label}: <b>{v}</b>
            <input type="range" min={p.min} max={p.max} step={p.step || (p.type === 'int' ? 1 : 0.05)} value={v}
              onChange={(e) => set(p.key, p.type === 'int' ? parseInt(e.target.value, 10) : parseFloat(e.target.value))} />
          </label>
        )
      })}
    </div>
  )
}
