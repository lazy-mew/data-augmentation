import { useEffect, useState } from 'react'
import { clearToken, getToken } from './api.js'
import Login from './pages/Login.jsx'
import Datasets from './pages/Datasets.jsx'
import DatasetDetail from './pages/DatasetDetail.jsx'

export default function App() {
  const [authed, setAuthed] = useState(!!getToken())
  const [datasetId, setDatasetId] = useState(null)

  useEffect(() => {
    const out = () => { setAuthed(false); setDatasetId(null) }
    window.addEventListener('unauthorized', out)
    return () => window.removeEventListener('unauthorized', out)
  }, [])

  if (!authed) return <Login onLogin={() => setAuthed(true)} />

  return (
    <div className="shell">
      <header className="topbar">
        <button className="brand" onClick={() => setDatasetId(null)}>Data Augmentation Studio</button>
        <button className="ghost" onClick={() => { clearToken(); setAuthed(false); setDatasetId(null) }}>Đăng xuất</button>
      </header>
      <main className="content">
        {datasetId
          ? <DatasetDetail id={datasetId} onBack={() => setDatasetId(null)} />
          : <Datasets onOpen={setDatasetId} />}
      </main>
    </div>
  )
}
