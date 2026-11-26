export default function TextTable({ items, onDelete, showOps }) {
  return (
    <table className="table text">
      <thead><tr><th>#</th><th>Nội dung</th>{showOps && <th>Phép áp dụng</th>}{onDelete && <th />}</tr></thead>
      <tbody>
        {items.map((it) => (
          <tr key={it.id}>
            <td className="muted">{it.id}</td>
            <td lang="vi">{it.text}{it.truncated && '…'}</td>
            {showOps && <td className="muted">{(it.ops || []).join(' + ')}</td>}
            {onDelete && <td className="right"><button className="ghost danger" onClick={() => onDelete(it)}>Xoá</button></td>}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
