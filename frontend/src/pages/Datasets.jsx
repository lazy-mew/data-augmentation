import { useEffect, useState } from 'react'
import { api, fmtSize } from '../api.js'

export default function Datasets({ onOpen }) {
  const [list, setList] = useState(null)
  const [name, setName] = useState('')
  const [type, setType] = useState('image')
  const [error, setError] = useState('')

  const load = () => api.datasets().then(setList).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  const create = async (e) => {
    e.preventDefault()
    if (!name.trim()) return
    try {
      const ds = await api.createDataset(name.trim(), type)
      setName('')
      onOpen(ds.id)
    } catch (err) { setError(err.message) }
  }

  const remove = async (ds) => {
    if (!confirm(`Xoá dataset "${ds.name}" cùng toàn bộ dữ liệu và kết quả?`)) return
    try { await api.deleteDataset(ds.id); load() } catch (err) { setError(err.message) }
  }

  return (
    <>
      <h2>Dataset</h2>
      <form className="row create" onSubmit={create}>
        <input placeholder="Tên dataset mới" value={name} onChange={(e) => setName(e.target.value)} />
        <select value={type} onChange={(e) => setType(e.target.value)}>
          <option value="image">Ảnh</option>
          <option value="text">Văn bản</option>
        </select>
        <button className="primary">Tạo dataset</button>
      </form>
      {error && <div className="alert error">{error}</div>}
      {list === null ? <p className="muted">Đang tải…</p> : list.length === 0 ? (
        <p className="empty">Chưa có dataset nào. Tạo dataset đầu tiên ở trên, rồi tải ảnh (hoặc file zip) / file txt, csv, json lên.</p>
      ) : (
        <table className="table">
          <thead><tr><th>Tên</th><th>Loại</th><th>Số mẫu</th><th>Dung lượng</th><th>Job</th><th /></tr></thead>
          <tbody>
            {list.map((d) => (
              <tr key={d.id}>
                <td><button className="link" onClick={() => onOpen(d.id)}>{d.name}</button></td>
                <td><span className={`tag ${d.type}`}>{d.type === 'image' ? 'Ảnh' : 'Văn bản'}</span></td>
                <td>{d.item_count.toLocaleString()}</td>
                <td>{fmtSize(d.total_size)}</td>
                <td>{d.job_count}</td>
                <td className="right"><button className="ghost danger" onClick={() => remove(d)}>Xoá</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}
