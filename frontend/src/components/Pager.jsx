export default function Pager({ page, size, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / size))
  return (
    <div className="pager">
      <button disabled={page <= 1} onClick={() => onPage(page - 1)}>Trước</button>
      <span>Trang {page} / {pages} · {total.toLocaleString()} mục</span>
      <button disabled={page >= pages} onClick={() => onPage(page + 1)}>Sau</button>
    </div>
  )
}
