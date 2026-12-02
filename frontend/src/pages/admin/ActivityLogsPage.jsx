// Admin ▸ Activity Logs: the system-wide audit trail (backend accounts/audit_views.py).
// Every significant action — sign-ins, failed sign-ins, account changes, procurement
// transitions, bids, awards, BAC votes, blockchain anchoring — is recorded
// automatically with who did it, their role, the module, what happened, when, and
// how it ended. Entries can't be edited or deleted (append-only in the database).
// Search and filters run on the server, so they cover the whole log, not one page.
import { useEffect, useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, RotateCcw, Search, ShieldCheck } from 'lucide-react'
import { apiAuditLogFilters, apiAuditLogs } from '../../api'
import PageHeader from '../../components/ui/PageHeader'
import StatusBadge from '../../components/ui/StatusBadge'
import { ListSkeleton } from '../../components/Skeleton'
import { fmtDateTime } from '../../utils/format'
import '../../style/bac.css'

const EMPTY = { q: '', role: '', module: '', status: '', date_from: '', date_to: '' }
const PAGE_SIZE = 25
const STATUS_TONE = { success: 'success', failed: 'danger', denied: 'warning' }

function toCsv(rows) {
  const cols = [
    ['Date and time', (r) => fmtDateTime(r.created_at)],
    ['User', (r) => r.user_name],
    ['Username', (r) => r.username],
    ['Role', (r) => r.role_label],
    ['Module', (r) => r.module],
    ['Action', (r) => r.action],
    ['Description', (r) => r.description],
    ['Record', (r) => [r.entity_type, r.entity_id].filter(Boolean).join(' #')],
    ['Status', (r) => r.status],
    ['IP address', (r) => r.ip_address || ''],
  ]
  const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`
  return [cols.map(([h]) => esc(h)).join(','), ...rows.map((r) => cols.map(([, f]) => esc(f(r))).join(','))].join('\r\n')
}

export default function ActivityLogsPage() {
  const [filters, setFilters] = useState(EMPTY)
  const [query, setQuery] = useState(EMPTY)     // what was last applied (debounced)
  const [page, setPage] = useState(1)
  const [data, setData] = useState({ count: 0, results: [] })
  const [choices, setChoices] = useState({ roles: [], modules: [], statuses: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => { apiAuditLogFilters().then(setChoices).catch(() => {}) }, [])

  // Typing in the search box waits a moment; menus and dates apply at once.
  useEffect(() => {
    const t = setTimeout(() => { setQuery(filters); setPage(1) }, filters.q !== query.q ? 350 : 0)
    return () => clearTimeout(t)
  }, [filters]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    apiAuditLogs({ ...query, page, page_size: PAGE_SIZE })
      .then((res) => { if (!cancelled) setData(res) })
      .catch((e) => { if (!cancelled) setError(e.message || 'Could not load the activity logs.') })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [query, page])

  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }))
  const pages = Math.max(1, Math.ceil((data.count || 0) / PAGE_SIZE))
  const active = useMemo(() => Object.values(query).some(Boolean), [query])

  const exportCsv = () => {
    const blob = new Blob([toCsv(data.results)], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `activity-logs-page-${page}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="bac-page ad-content">
      <PageHeader title="Activity Logs"
        description="Audit trail of every significant action in the system. Entries are recorded automatically and can't be edited or deleted."
        actions={(
          <button type="button" className="ui-btn ui-btn--ghost ui-btn--sm" onClick={exportCsv} disabled={!data.results.length}>
            <Download size={13} /> Export page (CSV)
          </button>
        )} />

      <section className="bac-card" aria-label="Search and filters">
        <div className="bac-card-body">
          <div className="bac-form audit-filters">
            <div className="bac-field audit-search">
              <label htmlFor="al-q">Search</label>
              <div className="audit-search-box">
                <Search size={14} aria-hidden="true" />
                <input id="al-q" type="search" value={filters.q} onChange={set('q')}
                  placeholder="Name, username, action, description or record #" />
              </div>
            </div>
            <div className="bac-field">
              <label htmlFor="al-role">Role</label>
              <select id="al-role" value={filters.role} onChange={set('role')}>
                <option value="">All roles</option>
                {choices.roles.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
              </select>
            </div>
            <div className="bac-field">
              <label htmlFor="al-module">Module</label>
              <select id="al-module" value={filters.module} onChange={set('module')}>
                <option value="">All modules</option>
                {choices.modules.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </div>
            <div className="bac-field">
              <label htmlFor="al-status">Status</label>
              <select id="al-status" value={filters.status} onChange={set('status')}>
                <option value="">Any status</option>
                <option value="success">Success</option>
                <option value="failed">Failed</option>
                <option value="denied">Denied</option>
              </select>
            </div>
            <div className="bac-field">
              <label htmlFor="al-from">From</label>
              <input id="al-from" type="date" value={filters.date_from} onChange={set('date_from')} />
            </div>
            <div className="bac-field">
              <label htmlFor="al-to">To</label>
              <input id="al-to" type="date" value={filters.date_to} onChange={set('date_to')} />
            </div>
          </div>
          <div className="bac-actions audit-summary">
            <span className="bac-hint">
              <ShieldCheck size={13} aria-hidden="true" /> {data.count} entr{data.count === 1 ? 'y' : 'ies'}
              {active ? ' match the filters' : ' in the audit trail'}
            </span>
            {active && (
              <button type="button" className="ui-btn ui-btn--ghost ui-btn--sm" onClick={() => setFilters(EMPTY)}>
                <RotateCcw size={13} /> Clear filters
              </button>
            )}
          </div>
        </div>
      </section>

      <section className="bac-card" aria-label="Activity log entries">
        {error ? <div className="bac-card-body"><p className="bac-error" role="alert">{error}</p></div>
          : loading ? <div className="bac-card-body"><ListSkeleton rows={8} /></div>
          : !data.results.length ? <div className="bac-card-body"><p className="bac-hint">No activity matches these filters.</p></div>
          : (
            <div className="bac-table-wrap">
              <table className="bac-table audit-table">
                <caption className="sr-only">Activity log entries</caption>
                <thead>
                  <tr>
                    <th scope="col">Date and time</th>
                    <th scope="col">User</th>
                    <th scope="col">Module</th>
                    <th scope="col">Activity</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((r) => (
                    <tr key={r.id}>
                      <td className="audit-when">{fmtDateTime(r.created_at)}</td>
                      <td>
                        <strong>{r.user_name}</strong>
                        <div className="bac-hint">{r.username}{r.role_label && r.role_label !== '—' ? ` · ${r.role_label}` : ''}</div>
                      </td>
                      <td>{r.module}</td>
                      <td>
                        {r.description || r.action}
                        <div className="bac-hint">
                          <code>{r.action}</code>
                          {r.entity_type && ` · ${r.entity_type}${r.entity_id ? ` #${r.entity_id}` : ''}`}
                          {r.ip_address && ` · ${r.ip_address}`}
                        </div>
                      </td>
                      <td><StatusBadge tone={STATUS_TONE[r.status] || 'neutral'} label={r.status.charAt(0).toUpperCase() + r.status.slice(1)} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        <div className="bac-card-body bac-actions audit-pager">
          <span className="bac-hint">Page {page} of {pages}</span>
          <button type="button" className="ui-btn ui-btn--ghost ui-btn--sm" disabled={page <= 1 || loading}
            onClick={() => setPage((p) => p - 1)}><ChevronLeft size={13} /> Previous</button>
          <button type="button" className="ui-btn ui-btn--ghost ui-btn--sm" disabled={page >= pages || loading}
            onClick={() => setPage((p) => p + 1)}>Next <ChevronRight size={13} /></button>
        </div>
      </section>
    </div>
  )
}
