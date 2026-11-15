import { useEffect, useMemo, useState } from 'react'
import './ResourceManagement.css'
import { bedApi } from '../services/api'
import type { Bed, Department } from '../types/hospital'

type Kind = 'equipment' | 'supplies' | 'pharmacy'
type ResourceRecord = { id: string; name: string; category: string; quantity: number; unit: string; location: string; status: string; notes: string; createdAt: string; updatedAt: string }
const keys: Record<Kind, string> = {
  equipment: 'intellicarex_resources_equipment_v1',
  supplies: 'intellicarex_resources_supplies_v1',
  pharmacy: 'intellicarex_resources_pharmacy_v1',
}
function read(key: string): ResourceRecord[] {
  try { const value: unknown = JSON.parse(localStorage.getItem(key) ?? '[]'); return Array.isArray(value) ? value.filter((x): x is ResourceRecord => !!x && typeof x === 'object' && typeof x.name === 'string' && typeof x.quantity === 'number') : [] } catch { return [] }
}
export default function ResourceAnalytics({ onBack, beds: initialBeds = [], departments: initialDepartments = [] }: { onBack: () => void; beds?: Bed[]; departments?: Department[] }) {
  const [equipment, setEquipment] = useState<ResourceRecord[]>(() => read(keys.equipment))
  const [supplies, setSupplies] = useState<ResourceRecord[]>(() => read(keys.supplies))
  const [pharmacy, setPharmacy] = useState<ResourceRecord[]>(() => read(keys.pharmacy))
  const [beds, setBeds] = useState<Bed[]>(initialBeds)
  const [departments, setDepartments] = useState<Department[]>(initialDepartments)
  const [error, setError] = useState('')
  useEffect(() => {
    const refresh = () => { setEquipment(read(keys.equipment)); setSupplies(read(keys.supplies)); setPharmacy(read(keys.pharmacy)) }
    window.addEventListener('storage', refresh)
    const id = window.setInterval(refresh, 1500)
    void bedApi.list().then(setBeds).catch((e: unknown) => setError(e instanceof Error ? e.message : 'Could not load bed analytics.'))
    return () => { window.removeEventListener('storage', refresh); window.clearInterval(id) }
  }, [])
  useEffect(() => { setBeds(initialBeds); setDepartments(initialDepartments) }, [initialBeds, initialDepartments])
  const all = useMemo(() => [...equipment, ...supplies, ...pharmacy], [equipment, supplies, pharmacy])
  const low = all.filter((r) => ['low stock', 'out of stock'].includes(r.status.toLowerCase()))
  const maintenance = [...equipment].filter((r) => ['maintenance', 'out of service'].includes(r.status.toLowerCase()))
  const availableBeds = beds.filter((b) => b.status.toLowerCase() === 'available').length
  const occupiedBeds = beds.filter((b) => b.status.toLowerCase() === 'occupied').length
  const bedUtilization = beds.length ? Math.round((occupiedBeds / beds.length) * 100) : 0
  const groups = [
    { title: 'Medical Equipment', records: equipment },
    { title: 'Supplies & Inventory', records: supplies },
    { title: 'Pharmacy Stock', records: pharmacy },
  ]
  const statusRows = ['Available', 'In Use', 'Maintenance', 'Out of Service', 'In Stock', 'Low Stock', 'Out of Stock'].map((status) => ({ status, count: all.filter((r) => r.status.toLowerCase() === status.toLowerCase()).length }))
  return <section className="resource-manager">
    <div className="resource-manager-heading"><div><p className="resource-eyebrow">INTELLICAREX INTELLIGENCE</p><h1>Resource Analytics</h1><p>Inventory levels, equipment availability and bed utilization in one view.</p></div><button className="resource-button secondary" onClick={onBack}>Back to Resources</button></div>
    {error && <p className="resource-message error" role="alert">Bed data could not be loaded: {error}. Inventory analytics below remain available.</p>}
    <div className="resource-metrics">
      <article className="resource-metric"><span>Resource records</span><strong>{all.length}</strong></article>
      <article className="resource-metric"><span>Total inventory quantity</span><strong>{all.reduce((n, r) => n + r.quantity, 0).toLocaleString()}</strong></article>
      <article className="resource-metric"><span>Low / out-of-stock records</span><strong>{low.length}</strong></article>
      <article className="resource-metric"><span>Equipment maintenance</span><strong>{maintenance.length}</strong></article>
      <article className="resource-metric"><span>Available beds</span><strong>{availableBeds}</strong></article>
      <article className="resource-metric"><span>Bed occupancy</span><strong>{bedUtilization}%</strong></article>
    </div>
    <div className="resource-table-card"><div className="resource-table-heading"><h2>Resource category summary</h2><span>Live from browser resource records</span></div><div className="resource-table-scroll"><table className="resource-table"><thead><tr><th>Module</th><th>Records</th><th>Total quantity</th><th>Low stock</th><th>Unavailable / maintenance</th></tr></thead><tbody>{groups.map(({title, records}) => <tr key={title}><td><strong>{title}</strong></td><td>{records.length}</td><td>{records.reduce((n,r)=>n+r.quantity,0).toLocaleString()}</td><td>{records.filter((r)=>['low stock','out of stock'].includes(r.status.toLowerCase())).length}</td><td>{records.filter((r)=>['maintenance','out of service'].includes(r.status.toLowerCase())).length}</td></tr>)}</tbody></table></div></div>
    <div className="resource-table-card"><div className="resource-table-heading"><h2>Stock and equipment status</h2><span>Counts by status</span></div><div className="resource-table-scroll"><table className="resource-table"><thead><tr><th>Status</th><th>Records</th></tr></thead><tbody>{statusRows.map((r)=> <tr key={r.status}><td>{r.status}</td><td>{r.count}</td></tr>)}</tbody></table></div></div>
    <div className="resource-table-card"><div className="resource-table-heading"><h2>Beds &amp; wards</h2><span>{beds.length} total beds</span></div><div className="resource-metrics"><article className="resource-metric"><span>Available</span><strong>{availableBeds}</strong></article><article className="resource-metric"><span>Occupied</span><strong>{occupiedBeds}</strong></article><article className="resource-metric"><span>Other statuses</span><strong>{beds.length - availableBeds - occupiedBeds}</strong></article><article className="resource-metric"><span>Departments</span><strong>{departments.length}</strong></article></div><div className="resource-table-scroll"><table className="resource-table"><thead><tr><th>Bed</th><th>Ward</th><th>Type</th><th>Department</th><th>Status</th></tr></thead><tbody>{beds.map((b)=><tr key={b.id}><td><strong>{b.bed_code}</strong></td><td>{b.ward}</td><td>{b.bed_type}</td><td>{departments.find((d)=>d.id===b.department_id)?.name ?? '—'}</td><td>{b.status}</td></tr>)}{beds.length===0 && <tr><td colSpan={5} className="resource-empty">No bed records found.</td></tr>}</tbody></table></div></div>
    <p className="resource-storage-note">Inventory figures are calculated from browser-local demo records. Bed figures are loaded from the IntelliCareX backend. This page reports current counts; it does not yet forecast future demand.</p>
  </section>
}
