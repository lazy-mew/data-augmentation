import { useState } from 'react'
import { fmtSize, urls } from '../api.js'

// Dùng cho cả ảnh dataset (dsId) lẫn ảnh kết quả job (jobId)
export default function ImageGrid({ dsId, jobId, items, onDelete }) {
  const [open, setOpen] = useState(null)
  const thumb = (it) => (jobId ? urls.resultFile(jobId, it.id) : urls.thumb(dsId, it.id))
  const full = (it) => (jobId ? urls.resultFile(jobId, it.id) : urls.file(dsId, it.id))
  return (
    <>
      <div className="grid">
        {items.map((it) => (
          <figure key={it.id} onClick={() => setOpen(it)}>
            <img loading="lazy" src={thumb(it)} alt={it.filename} />
            <figcaption>
              <span title={it.filename}>{it.filename}</span>
              <small>{jobId ? (it.ops || []).join(' + ') : `${it.width}×${it.height} · ${fmtSize(it.size)}`}</small>
            </figcaption>
            {onDelete && <button className="x" title="Xoá" onClick={(e) => { e.stopPropagation(); onDelete(it) }}>×</button>}
          </figure>
        ))}
      </div>
      {open && (
        <div className="lightbox" onClick={() => setOpen(null)}>
          <img src={full(open)} alt={open.filename} />
          <p>{open.filename}</p>
        </div>
      )}
    </>
  )
}
