import { useCallback, useEffect, useRef, useState } from 'react'
import { api, fmtSize, uploadFiles } from '../api.js'
import ImageGrid from '../components/ImageGrid.jsx'
import TextTable from '../components/TextTable.jsx'
import Pager from '../components/Pager.jsx'
import AugmentPanel from '../components/AugmentPanel.jsx'
import JobsPanel from '../components/JobsPanel.jsx'

export default function DatasetDetail({ id, onBack }) {
  const [ds, setDs] = useState(null)
  const [tab, setTab] = useState('data')
  const [error, setError] = useState('')
  const reload = useCallback(() => api.dataset(id).then(setDs).catch((e) => setError(e.message)), [id])
  useEffect(() => { reload() }, [reload])

  if (error) return <div className="alert error">{error} <button className="link" onClick={onBack}>Quay lại</button></div>
  if (!ds) return <p className="muted">Đang tải…</p>

  return (
    <>
      <div className="crumbs">
        <button className="link" onClick={onBack}>Dataset</button> / <strong>{ds.name}</strong>
        <span className={`tag ${ds.type}`}>{ds.type === 'image' ? 'Ảnh' : 'Văn bản'}</span>
        <span className="muted">{ds.item_count.toLocaleString()} mẫu · {fmtSize(ds.total_size)}</span>
      </div>
      <nav className="tabs">
        {[['data', 'Dữ liệu'], ['augment', 'Tăng cường'], ['jobs', `Kết quả (${ds.job_count})`]].map(([k, label]) => (
          <button key={k} className={tab === k ? 'active' : ''} onClick={() => setTab(k)}>{label}</button>
        ))}
      </nav>
      {tab === 'data' && <DataTab ds={ds} onChanged={reload} />}
      {tab === 'augment' && <AugmentPanel ds={ds} onJobCreated={() => { reload(); setTab('jobs') }} />}
      {tab === 'jobs' && <JobsPanel ds={ds} onChanged={reload} />}
    </>
  )
}

function DataTab({ ds, onChanged }) {
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [data, setData] = useState(null)
  const [progress, setProgress] = useState(null)
  const [msg, setMsg] = useState(null)
  const [textColumn, setTextColumn] = useState('')
  const input = useRef()
  const size = ds.type === 'image' ? 24 : 20
  const isImage = ds.type === 'image'

  const load = useCallback(() => {
    api.items(ds.id, page, size, query).then(setData).catch((e) => setMsg({ error: e.message }))
  }, [ds.id, page, size, query])
  useEffect(() => { load() }, [load])

  const onFiles = async (fileList) => {
    const files = Array.from(fileList)
    if (!files.length) return
    setMsg(null); setProgress(0)
    try {
      const r = await uploadFiles(ds.id, files, { textColumn, onProgress: setProgress })
      setMsg({ ok: `Đã thêm ${r.added.toLocaleString()} mẫu${r.skipped ? `, bỏ qua ${r.skipped}` : ''}.`, errors: r.errors.slice(0, 5) })
      setPage(1); load(); onChanged()
    } catch (err) { setMsg({ error: err.message }) } finally { setProgress(null); input.current.value = '' }
  }

  const remove = async (item) => {
    await api.deleteItem(ds.id, item.id)
    load(); onChanged()
  }

  return (
    <>
      <div className="dropzone"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); onFiles(e.dataTransfer.files) }}>
        <div>
          <strong>{isImage ? 'Tải ảnh lên' : 'Tải văn bản lên'}</strong>
          <p className="muted">
            {isImage ? 'jpg, png, webp, bmp hoặc 1 file .zip chứa nhiều ảnh.' : 'txt (mỗi dòng 1 mẫu), csv, json, jsonl. Hỗ trợ cả tiếng Anh và tiếng Việt (UTF-8).'}
          </p>
        </div>
        {!isImage && <input className="small" placeholder="Tên cột chứa text (csv/json, tuỳ chọn)" value={textColumn} onChange={(e) => setTextColumn(e.target.value)} />}
        <input ref={input} type="file" multiple hidden
          accept={isImage ? '.jpg,.jpeg,.png,.webp,.bmp,.zip' : '.txt,.csv,.json,.jsonl'}
          onChange={(e) => onFiles(e.target.files)} />
        <button className="primary" disabled={progress !== null} onClick={() => input.current.click()}>Chọn tệp</button>
      </div>
      {progress !== null && <div className="bar"><div style={{ width: `${Math.round(progress * 100)}%` }} /><span>{progress < 1 ? `Đang tải lên ${Math.round(progress * 100)}%` : 'Đang xử lý trên server…'}</span></div>}
      {msg?.error && <div className="alert error">{msg.error}</div>}
      {msg?.ok && <div className="alert ok">{msg.ok}{msg.errors?.length > 0 && <ul>{msg.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>}</div>}

      {!isImage && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); setPage(1); setQuery(q) }}>
          <input placeholder="Tìm trong văn bản…" value={q} onChange={(e) => setQ(e.target.value)} />
          <button>Tìm</button>
        </form>
      )}

      {!data ? <p className="muted">Đang tải…</p> : data.total === 0 ? (
        <p className="empty">{query ? 'Không có mẫu nào khớp từ khoá.' : 'Dataset chưa có dữ liệu. Tải tệp lên để bắt đầu.'}</p>
      ) : (
        <>
          {isImage ? <ImageGrid dsId={ds.id} items={data.items} onDelete={remove} /> : <TextTable items={data.items} onDelete={remove} />}
          <Pager page={page} size={size} total={data.total} onPage={setPage} />
        </>
      )}
    </>
  )
}
