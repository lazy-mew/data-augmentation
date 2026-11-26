import { useCallback, useEffect, useState } from 'react'
import { api, urls } from '../api.js'
import ImageGrid from './ImageGrid.jsx'
import TextTable from './TextTable.jsx'
import Pager from './Pager.jsx'

const STATUS = { pending: 'Đang chờ', running: 'Đang chạy', done: 'Hoàn tất', failed: 'Lỗi', cancelled: 'Đã dừng' }

export default function JobsPanel({ ds, onChanged }) {
  const [jobs, setJobs] = useState(null)
  const [open, setOpen] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(() => api.jobs(ds.id).then(setJobs).catch((e) => setError(e.message)), [ds.id])
  useEffect(() => { load() }, [load])
  const active = jobs?.some((j) => j.status === 'pending' || j.status === 'running')
  useEffect(() => {
    if (!active) return
    const t = setInterval(load, 1200)
    return () => clearInterval(t)
  }, [active, load])

  const act = async (fn) => { try { await fn(); await load(); onChanged() } catch (e) { setError(e.message) } }

  if (!jobs) return <p className="muted">Đang tải…</p>
  if (!jobs.length) return <p className="empty">Chưa có job nào. Sang tab "Tăng cường" để chọn phương án và chạy.</p>

  return (
    <>
      {error && <div className="alert error">{error}</div>}
      {jobs.map((j) => (
        <div key={j.id} className={`job ${j.status}`}>
          <div className="job-head">
            <div>
              <b>{j.config.steps.map((s) => s.name).join(' + ')}</b>
              <small className="muted"> · {j.config.copies} bản/mẫu · {j.config.mode === 'chain' ? 'chuỗi' : 'tách riêng'} · {j.created_at}</small>
            </div>
            <span className={`status ${j.status}`}>{STATUS[j.status]}</span>
          </div>
          <div className="bar"><div style={{ width: `${Math.round(j.progress * 100)}%` }} /><span>{j.done.toLocaleString()} / {j.total.toLocaleString()} mẫu · {j.result_count.toLocaleString()} kết quả</span></div>
          {j.error && <div className={`alert ${j.status === 'failed' ? 'error' : 'warn'}`}>{j.error}</div>}
          <div className="row">
            {(j.status === 'done' || j.status === 'cancelled') && j.result_count > 0 && (
              <>
                <button onClick={() => setOpen(open === j.id ? null : j.id)}>{open === j.id ? 'Ẩn kết quả' : 'Xem kết quả'}</button>
                {ds.type === 'image'
                  ? <a className="btn primary" href={urls.download(j.id)}>Tải .zip</a>
                  : <>
                      <a className="btn primary" href={urls.download(j.id, '?format=csv')}>Tải .csv</a>
                      <a className="btn" href={urls.download(j.id, '?format=json')}>Tải .json</a>
                    </>}
              </>
            )}
            {(j.status === 'pending' || j.status === 'running') && <button onClick={() => act(() => api.cancelJob(j.id))}>Dừng</button>}
            {j.status !== 'pending' && j.status !== 'running' && (
              <button className="ghost danger" onClick={() => confirm('Xoá job và kết quả của nó?') && act(() => api.deleteJob(j.id))}>Xoá</button>
            )}
          </div>
          {open === j.id && <Results job={j} type={ds.type} />}
        </div>
      ))}
    </>
  )
}

function Results({ job, type }) {
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const size = type === 'image' ? 24 : 20
  useEffect(() => { api.jobResults(job.id, page, size).then(setData) }, [job.id, page, size])
  if (!data) return <p className="muted">Đang tải…</p>
  return (
    <>
      {type === 'image' ? <ImageGrid jobId={job.id} items={data.items} /> : <TextTable items={data.items} showOps />}
      <Pager page={page} size={size} total={data.total} onPage={setPage} />
    </>
  )
}
