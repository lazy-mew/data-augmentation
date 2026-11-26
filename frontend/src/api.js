const BASE = '/api'
export const getToken = () => localStorage.getItem('token')
export const setToken = (t) => localStorage.setItem('token', t)
export const clearToken = () => localStorage.removeItem('token')

// <img> và link tải về không gửi được header -> đính token vào query
export const withToken = (url) => `${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(getToken() || '')}`

async function request(path, { method = 'GET', body } = {}) {
  const headers = {}
  const t = getToken()
  if (t) headers.Authorization = `Bearer ${t}`
  if (body) headers['Content-Type'] = 'application/json'
  const res = await fetch(BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined })
  let json = null
  try { json = await res.json() } catch { /* không phải JSON */ }
  if (res.status === 401 && path !== '/auth/login') {
    clearToken()
    window.dispatchEvent(new Event('unauthorized'))
  }
  if (!res.ok) throw new Error(json?.error?.message || `Lỗi ${res.status}`)
  return json?.data
}

export const api = {
  login: (username, password) => request('/auth/login', { method: 'POST', body: { username, password } }),
  datasets: () => request('/datasets'),
  createDataset: (name, type) => request('/datasets', { method: 'POST', body: { name, type } }),
  dataset: (id) => request(`/datasets/${id}`),
  deleteDataset: (id) => request(`/datasets/${id}`, { method: 'DELETE' }),
  items: (id, page, size, q) =>
    request(`/datasets/${id}/items?page=${page}&size=${size}${q ? `&q=${encodeURIComponent(q)}` : ''}`),
  deleteItem: (id, itemId) => request(`/datasets/${id}/items/${itemId}`, { method: 'DELETE' }),
  augmentations: (type) => request(`/augmentations?type=${type}`),
  preview: (id, body) => request(`/datasets/${id}/augment/preview`, { method: 'POST', body }),
  createJob: (id, body) => request(`/datasets/${id}/jobs`, { method: 'POST', body }),
  jobs: (id) => request(`/datasets/${id}/jobs`),
  jobResults: (jobId, page, size) => request(`/jobs/${jobId}/results?page=${page}&size=${size}`),
  cancelJob: (jobId) => request(`/jobs/${jobId}/cancel`, { method: 'POST' }),
  deleteJob: (jobId) => request(`/jobs/${jobId}`, { method: 'DELETE' }),
}

export const urls = {
  thumb: (ds, item) => withToken(`${BASE}/datasets/${ds}/items/${item}/thumb`),
  file: (ds, item) => withToken(`${BASE}/datasets/${ds}/items/${item}/file`),
  resultFile: (job, res) => withToken(`${BASE}/jobs/${job}/results/${res}/file`),
  download: (job, params = '') => withToken(`${BASE}/jobs/${job}/download${params}`),
}

// Upload theo từng lô (tối đa 40 file / 80MB) có tiến độ; file lớn (zip, csv) đi 1 mình.
export async function uploadFiles(datasetId, files, { textColumn, onProgress } = {}) {
  const LIMIT_N = 40, LIMIT_B = 80 * 1024 * 1024
  const batches = []
  let cur = [], curBytes = 0
  for (const f of files) {
    if (cur.length && (cur.length >= LIMIT_N || curBytes + f.size > LIMIT_B)) { batches.push(cur); cur = []; curBytes = 0 }
    cur.push(f); curBytes += f.size
  }
  if (cur.length) batches.push(cur)
  const total = files.reduce((s, f) => s + f.size, 0) || 1
  const sum = { added: 0, skipped: 0, errors: [] }
  let sent = 0
  for (const batch of batches) {
    const bytes = batch.reduce((s, f) => s + f.size, 0)
    const r = await new Promise((resolve, reject) => {
      const form = new FormData()
      batch.forEach((f) => form.append('files', f))
      if (textColumn) form.append('text_column', textColumn)
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${BASE}/datasets/${datasetId}/items`)
      xhr.setRequestHeader('Authorization', `Bearer ${getToken()}`)
      xhr.upload.onprogress = (e) => onProgress?.(Math.min(1, (sent + e.loaded) / total))
      xhr.onload = () => {
        let j = null
        try { j = JSON.parse(xhr.responseText) } catch { /* bỏ qua */ }
        if (xhr.status >= 200 && xhr.status < 300) resolve(j.data)
        else if (xhr.status === 400 && j?.error) resolve({ added: 0, skipped: batch.length, errors: [j.error.message] })
        else reject(new Error(j?.error?.message || `Lỗi ${xhr.status}`))
      }
      xhr.onerror = () => reject(new Error('Không kết nối được tới server'))
      xhr.send(form)
    })
    sent += bytes
    sum.added += r.added; sum.skipped += r.skipped; sum.errors.push(...r.errors)
  }
  onProgress?.(1)
  return sum
}

export const fmtSize = (b) => {
  if (b < 1024) return `${b} B`
  if (b < 1024 ** 2) return `${(b / 1024).toFixed(1)} KB`
  if (b < 1024 ** 3) return `${(b / 1024 ** 2).toFixed(1)} MB`
  return `${(b / 1024 ** 3).toFixed(2)} GB`
}
