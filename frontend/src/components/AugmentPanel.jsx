import { useEffect, useState } from 'react'
import { api, urls } from '../api.js'
import ParamForm from './ParamForm.jsx'

export default function AugmentPanel({ ds, onJobCreated }) {
  const [catalog, setCatalog] = useState([])
  const [sel, setSel] = useState({}) // name -> { params, p }
  const [copies, setCopies] = useState(2)
  const [mode, setMode] = useState('chain')
  const [includeOriginal, setIncludeOriginal] = useState(true)
  const [seed, setSeed] = useState('')
  const [lang, setLang] = useState('auto')
  const [sampleText, setSampleText] = useState('')
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const isText = ds.type === 'text'

  useEffect(() => { api.augmentations(ds.type).then(setCatalog).catch((e) => setError(e.message)) }, [ds.type])

  const toggle = (a) => setSel((s) => {
    const n = { ...s }
    if (n[a.name]) delete n[a.name]
    else n[a.name] = { params: Object.fromEntries(a.params.map((p) => [p.key, p.default])), p: 1 }
    return n
  })

  const body = () => ({
    steps: Object.entries(sel).map(([name, v]) => ({ name, params: v.params, p: v.p })),
    copies, mode, include_original: includeOriginal, lang,
    seed: seed === '' ? null : parseInt(seed, 10),
  })
  const count = Object.keys(sel).length
  const outputs = mode === 'separate' ? count * copies : copies

  const run = async (kind) => {
    if (!count) { setError('Hãy chọn ít nhất 1 phương án tăng cường.'); return }
    setError(''); setBusy(kind)
    try {
      if (kind === 'preview') setPreview(await api.preview(ds.id, { pipeline: body(), text: isText && sampleText.trim() ? sampleText : null }))
      else { await api.createJob(ds.id, body()); onJobCreated() }
    } catch (err) { setError(err.message) } finally { setBusy('') }
  }

  return (
    <div className="augment">
      <section>
        <h3>1. Chọn phương án</h3>
        <div className="aug-list">
          {catalog.map((a) => (
            <div key={a.name} className={`aug ${sel[a.name] ? 'on' : ''}`}>
              <label className="check head">
                <input type="checkbox" checked={!!sel[a.name]} onChange={() => toggle(a)} />
                <span><b>{a.label}</b><small>{a.description}</small></span>
              </label>
              {sel[a.name] && (
                <>
                  <ParamForm schema={a.params} values={sel[a.name].params}
                    onChange={(params) => setSel({ ...sel, [a.name]: { ...sel[a.name], params } })} />
                  {mode === 'chain' && (
                    <label>Xác suất áp dụng: <b>{sel[a.name].p}</b>
                      <input type="range" min="0.1" max="1" step="0.05" value={sel[a.name].p}
                        onChange={(e) => setSel({ ...sel, [a.name]: { ...sel[a.name], p: parseFloat(e.target.value) } })} />
                    </label>
                  )}
                </>
              )}
            </div>
          ))}
        </div>
      </section>

      <section>
        <h3>2. Cấu hình đầu ra</h3>
        <div className="opts">
          <label>Số bản sinh ra cho mỗi mẫu
            <input type="number" min="1" max="20" value={copies} onChange={(e) => setCopies(Math.max(1, Math.min(20, +e.target.value || 1)))} />
          </label>
          <label>Cách kết hợp
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="chain">Chuỗi: mỗi bản áp dụng các phép đã chọn (theo xác suất)</option>
              <option value="separate">Tách riêng: mỗi phép tạo các bản riêng</option>
            </select>
          </label>
          {isText && (
            <label>Ngôn ngữ văn bản
              <select value={lang} onChange={(e) => setLang(e.target.value)}>
                <option value="auto">Tự nhận diện</option><option value="vi">Tiếng Việt</option><option value="en">Tiếng Anh</option>
              </select>
            </label>
          )}
          <label>Seed (để trống = ngẫu nhiên)<input value={seed} onChange={(e) => setSeed(e.target.value.replace(/\D/g, ''))} /></label>
          <label className="check"><input type="checkbox" checked={includeOriginal} onChange={(e) => setIncludeOriginal(e.target.checked)} />Kèm dữ liệu gốc khi tải về</label>
        </div>
        <p className="muted">Mỗi mẫu sẽ sinh {count ? outputs : '…'} bản tăng cường.</p>
        {isText && <textarea rows={2} placeholder="(Tuỳ chọn) Nhập câu mẫu để xem thử; để trống sẽ lấy ngẫu nhiên 1 mẫu trong dataset" value={sampleText} onChange={(e) => setSampleText(e.target.value)} />}
        {error && <div className="alert error">{error}</div>}
        <div className="row">
          <button disabled={!!busy} onClick={() => run('preview')}>{busy === 'preview' ? 'Đang xem thử…' : 'Xem thử trên 1 mẫu'}</button>
          <button className="primary" disabled={!!busy || ds.item_count === 0} onClick={() => run('job')}>
            {busy === 'job' ? 'Đang tạo job…' : `Chạy trên toàn bộ ${ds.item_count.toLocaleString()} mẫu`}
          </button>
        </div>
      </section>

      {preview && (
        <section>
          <h3>Xem thử</h3>
          {preview.type === 'image' ? (
            <div className="preview-img">
              <figure><img src={urls.file(ds.id, preview.source.item_id)} alt="gốc" /><figcaption>Gốc</figcaption></figure>
              {preview.results.map((r, i) => (
                <figure key={i}><img src={r.image} alt={`bản ${i + 1}`} /><figcaption>{r.ops.join(' + ')}</figcaption></figure>
              ))}
            </div>
          ) : (
            <table className="table text"><tbody>
              <tr><td className="muted">Gốc</td><td lang="vi">{preview.source.text}</td></tr>
              {preview.results.map((r, i) => (
                <tr key={i}><td className="muted">Bản {i + 1}<br /><small>{r.ops.join(' + ')}</small></td><td lang="vi">{r.text}</td></tr>
              ))}
            </tbody></table>
          )}
        </section>
      )}
    </div>
  )
}
