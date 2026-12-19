import { useEffect, useMemo, useState, type FormEvent } from 'react'
import type { Session } from '@supabase/supabase-js'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import * as Dialog from '@radix-ui/react-dialog'
import { flexRender, getCoreRowModel, getSortedRowModel, useReactTable, type ColumnDef } from '@tanstack/react-table'
import { api, downloadRoster, supabase } from './api'
import { type Allocation, type Catalog, type Conflict, type Entry, type Resource, type Roster, type RosterView, type Row, type Workspace, human, num, resources, str } from './types'

const NAV = ['Overview', 'Roster Workspace', 'Conflict Center', 'Team and Pods', 'Brands and Rules', 'Leaves and Holidays'] as const
type Page = typeof NAV[number]
const symbols = ['◫', '▦', '△', '♙', '◇', '◷']
const emptyCatalog = Object.fromEntries(resources.map(name => [name, []])) as unknown as Catalog
const dateLabel = (value: string) => new Date(value + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
const cap = (value: string) => human(value).replace(/^./, s => s.toUpperCase())
const errorMessage = (error: unknown) => error instanceof Error ? error.message : 'Operation failed'
const nameFor = (rows: Row[], id: unknown) => str(rows.find(row => row.id === id)?.name ?? rows.find(row => row.id === id)?.code ?? '—')
const bpName = (catalog: Catalog, id: unknown) => {
  const bp = catalog.brand_processes.find(row => row.id === id)
  return bp ? nameFor(catalog.brands, bp.brand_id) + ' / ' + nameFor(catalog.processes, bp.process_id) : 'Coverage requirement'
}
const today = new Date().toISOString().slice(0, 10)

function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!supabase) return
    setError(''); setBusy(true)
    try {
      const result = await supabase.auth.signInWithPassword({ email, password })
      if (result.error) setError('Sign-in failed. Check your assigned reviewer credentials.')
    } catch { setError('Unable to contact the identity provider.') }
    finally { setBusy(false) }
  }
  return <main className="login-shell"><div className="login-brand"><div className="logo-mark">R</div><h1>RosterDesk</h1><p>Workforce scheduling and coverage management</p></div>
    <form className="login-card" onSubmit={submit}><h2>Sign in</h2><p>Use your provisioned workspace account.</p>
      {!supabase && <div className="alert">Supabase configuration is required. See the local setup instructions.</div>}
      <label>Email<input type="email" value={email} onChange={e => setEmail(e.target.value)} autoComplete="username" required /></label>
      <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required /></label>
      {error && <div className="alert" role="alert">{error}</div>}
      <button className="primary" disabled={!supabase || busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
    </form></main>
}

function App() {
  const [session, setSession] = useState<Session | null>(null)
  const client = useQueryClient()
  useEffect(() => {
    if (!supabase) return
    const { data } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next)
      if (!next) client.clear()
    })
    return () => data.subscription.unsubscribe()
  }, [client])
  return session ? <WorkspaceApp key={session.user.id} session={session} /> : <Login />
}

function WorkspaceApp({ session }: { session: Session }) {
  const token = session.access_token
  const queryClient = useQueryClient()
  const [page, setPage] = useState<Page>('Overview')
  const [chosenWorkspace, setChosenWorkspace] = useState('')
  const [month, setMonth] = useState('2026-12')
  const [chosenRoster, setChosenRoster] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [failure, setFailure] = useState('')
  const [preview,setPreview]=useState<{rosterId:string;conflicts:Conflict[]}|null>(null)
  const workspaces = useQuery({ queryKey: ['workspaces', session.user.id], queryFn: () => api<Workspace[]>(token, '/workspaces') })
  const workspace = workspaces.data?.find(w => w.id === chosenWorkspace) ?? workspaces.data?.[0]
  const wid = workspace?.id ?? ''
  const role = workspace?.role
  const manager = role === 'ops_manager'
  const prefix = '/workspaces/' + wid
  const catalog = useQuery({ queryKey: ['catalog', wid], enabled: Boolean(wid), queryFn: async () => {
    const lists = await Promise.all(resources.map(async name => [name, await api<Row[]>(token, prefix + '/' + name)] as const))
    return Object.fromEntries(lists) as Catalog
  } })
  const versions = useQuery({ queryKey: ['rosters', wid, month], enabled: Boolean(wid), queryFn: () => api<Roster[]>(token, prefix + '/rosters?month=' + month + '-01') })
  const roster = versions.data?.find(r => r.id === chosenRoster) ?? versions.data?.[0]
  const rid = roster?.id ?? ''
  const detail = useQuery({ queryKey: ['roster', wid, rid], enabled: Boolean(rid), queryFn: () => api<RosterView>(token, prefix + '/rosters/' + rid) })
  const data = catalog.data ?? emptyCatalog
  async function action(task: () => Promise<unknown>, success: string, options: { resource?: Resource; refreshRosters?: boolean } = {}) {
    setBusy(true); setFailure(''); setNotice(''); setPreview(null)
    try {
      await task(); setNotice(success)
      if (options.resource) {
        const resource = options.resource
        const rows = await api<Row[]>(token, prefix + '/' + resource)
        queryClient.setQueryData<Catalog>(['catalog', wid], current => current ? { ...current, [resource]: rows } : current)
      }
      if (options.refreshRosters !== false) {
        await queryClient.invalidateQueries({ queryKey: ['rosters', wid] })
        await queryClient.invalidateQueries({ queryKey: ['roster', wid] })
      }
      return true
    } catch (e) { setFailure(errorMessage(e)); return false }
    finally { setBusy(false) }
  }
  async function generate() {
    await action(async () => {
      const result = await api<{ roster_id: string | null; status: string }>(token, prefix + '/rosters/generate', {
        method: 'POST', body: JSON.stringify({ month: month + '-01', baseline_id: roster?.id ?? null }),
      })
      if (!result.roster_id) throw new Error('Solver returned ' + result.status + ' without a verified candidate.')
      setChosenRoster(result.roster_id); setPage('Roster Workspace')
    }, 'New draft generated.')
  }
  async function signOut() {
    if (!supabase) return
    setFailure('')
    try {
      const { error } = await supabase.auth.signOut({ scope: 'local' })
      if (error) setFailure('Sign-out could not be completed. Please retry.')
    } catch {
      setFailure('Sign-out could not be completed. Please retry.')
    }
  }
  function publish() {
    if (!roster || !window.confirm('Publish this roster version?')) return
    void action(() => api(token, prefix + '/rosters/' + rid + '/publish', { method: 'POST', body: JSON.stringify({ expected_version: roster.version }) }), 'Roster published.')
  }
  const loading = workspaces.isPending || (Boolean(wid) && (catalog.isPending || versions.isPending))
  const errors = [workspaces.error, catalog.error, versions.error, detail.error].filter(Boolean)
  const view = detail.data
  async function revalidate() {
    await action(async ()=>{
      const result=await api<{publishable:boolean;stale:boolean;hard_valid:boolean;conflicts:Array<{code:string;day:string|null;severity:string;brand_process_id:string|null;shift_id:string|null;explanation:string;next_action:string;expected?:number;actual?:number}>}>(token,prefix+'/rosters/'+rid+'/validate')
      setPreview({rosterId:rid,conflicts:result.conflicts.map((c,i)=>({id:'preview-'+i,date:c.day,type:c.code,severity:c.severity,brand_process_id:c.brand_process_id,shift_id:c.shift_id,details:{explanation:c.explanation,next_action:c.next_action,expected:c.expected,actual:c.actual}}))})
      setPage('Conflict Center')
    },'Current inputs revalidated. Review the conflict preview before regeneration or publication.', { refreshRosters: false })
  }
  const conflictView=view&&preview?.rosterId===rid?{...view,conflicts:preview.conflicts}:view
  return <div className="app-shell">
    <aside className="sidebar"><div className="brand"><div className="logo-mark">R</div><div><strong>RosterDesk</strong><span>Operations</span></div></div>
      <div className="nav-caption">WORKSPACES</div>
      <nav>{NAV.map((item, index) => <button key={item} className={page === item ? 'nav active' : 'nav'} onClick={() => setPage(item)}><span aria-hidden>{symbols[index]}</span>{item}</button>)}</nav>
      <div className="sidebar-bottom"><span className="role-tag">{role ? cap(role) : 'Signed in'}</span><button className="nav" onClick={() => void signOut()}>↪ Sign out</button></div>
    </aside>
    <main className="main"><header className="topbar"><div><span className="breadcrumb">Operations / {page}</span><h1>{page}</h1></div>
      <div className="top-controls"><label className="compact-label">Workspace<select value={wid} onChange={e => { setChosenWorkspace(e.target.value); setChosenRoster('') }}>{workspaces.data?.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
        <label className="compact-label">Month<input type="month" value={month} onChange={e => { setMonth(e.target.value); setChosenRoster('') }} /></label>
      </div></header>
      {notice && <div className="notice" role="status">{notice}</div>}
      {failure && <div className="alert" role="alert">{failure}</div>}
      {errors.map((e,i) => <div className="alert" role="alert" key={i}>{errorMessage(e)}</div>)}
      {loading ? <div className="empty">Loading workspace…</div> : !workspace ? <div className="empty">No active workspace membership. Contact your administrator.</div> : <>
        <div className="toolbar"><div className="toolbar-left"><label className="compact-label">Roster version<select value={rid} onChange={e => setChosenRoster(e.target.value)}>
          {!versions.data?.length && <option value="">No roster</option>}{versions.data?.map(r => <option key={r.id} value={r.id}>#{r.revision_no} · {cap(r.status)}</option>)}</select></label>
          {roster && <><span className={'badge '+(roster.status === 'published' ? 'good' : 'neutral')}>{cap(roster.status)}</span><span className="muted">{roster.solver_status ?? 'Manual'}{roster.coverage_stale ? ' · stale coverage' : ''}</span></>}
        </div><div className="toolbar-right">{rid && <button onClick={() => void action(() => downloadRoster(token,wid,rid),'CSV exported.', { refreshRosters: false })} disabled={busy}>Export CSV</button>}
          {role!=='employee' && rid && <button disabled={busy} onClick={()=>void revalidate()}>Revalidate</button>}
          {manager && roster?.status === 'draft' && <button disabled={busy || !view || view.conflicts.some(c => c.severity === 'critical')} onClick={publish}>Publish</button>}
          {manager && <button className="primary" disabled={busy || !month} onClick={() => void generate()}>{busy ? 'Working…' : 'Generate roster'}</button>}</div></div>
        {detail.isFetching && rid && !view ? <div className="empty">Loading roster…</div> : <>
          {page === 'Overview' && <Overview catalog={data} view={view} onOpen={() => setPage('Conflict Center')} />}
          {page === 'Roster Workspace' && <RosterWorkspace view={view} catalog={data} role={role!} busy={busy} failure={failure} onEdit={(entry, allocations) => action(() => api(token,prefix+'/rosters/'+rid+'/edit',{method:'POST',body:JSON.stringify({employee_id:entry.employee_id,date:entry.date,expected_version:roster!.version,allocations})}),'Draft updated and revalidated.')} />}
          {page === 'Conflict Center' && <ConflictCenter view={conflictView} catalog={data} manager={role!=='employee'} getBackups={c => api(token,prefix+'/rosters/'+rid+'/backups',{method:'POST',body:JSON.stringify({brand_process_id:c.brand_process_id,date:c.date,shift_id:c.shift_id})})} />}
          {page === 'Team and Pods' && <ResourceWorkspace catalog={data} names={['employees','pods','employee_skills','weekly_off_rules','employee_preferences','availability']} role={role!} busy={busy} failure={failure} save={(name,body,row)=>action(()=>api(token,prefix+'/'+name+(row?'/'+row.id+'?expected_version='+row.version:''),{method:row?'PUT':'POST',body:JSON.stringify(body)}),'Scheduling input saved.', { resource: name })} />}
          {page === 'Brands and Rules' && <ResourceWorkspace catalog={data} names={['brands','processes','brand_processes','assignments','coverage_rules','shifts']} role={role!} busy={busy} failure={failure} save={(name,body,row)=>action(()=>api(token,prefix+'/'+name+(row?'/'+row.id+'?expected_version='+row.version:''),{method:row?'PUT':'POST',body:JSON.stringify(body)}),'Scheduling input saved.', { resource: name })} />}
          {page === 'Leaves and Holidays' && <ResourceWorkspace catalog={data} names={['leave_requests','holidays','availability']} role={role!} busy={busy} failure={failure} save={(name,body,row)=>action(()=>api(token,prefix+'/'+name+(row?'/'+row.id+'?expected_version='+row.version:''),{method:row?'PUT':'POST',body:JSON.stringify(body)}),'Scheduling input saved.', { resource: name })} decide={(row,status)=>action(()=>api(token,prefix+'/leave_requests/'+row.id+'/decision',{method:'POST',body:JSON.stringify({expected_version:row.version,status})}),'Leave decision saved.', { resource: 'leave_requests' })} />}
        </>}
      </>}
    </main>
  </div>
}

function Overview({ catalog, view, onOpen }: { catalog: Catalog; view?: RosterView; onOpen: () => void }) {
  const critical = view?.conflicts.filter(c => c.severity === 'critical') ?? []
  const covered = view?.coverage.filter(c => c.assigned_capacity >= c.capacity && c.assigned_headcount >= c.headcount).length ?? 0
  const percent = view?.coverage.length ? Math.round(100 * covered / view.coverage.length)+'%' : '—'
  return <div className="content"><div className="section-heading"><h2>Monthly operations</h2><span className="muted">Calculated from the selected workspace and roster</span></div>
    <div className="metrics">{[['Employees',catalog.employees.length],['Brands',catalog.brands.length],['Coverage',percent],['Critical conflicts',view ? critical.length : '—']].map(([label,value])=><section className="metric" key={label}><span>{label}</span><strong>{value}</strong></section>)}</div>
    <div className="panel"><div className="panel-heading"><h2>Coverage summary</h2>{view && <span className="badge neutral">Revision {view.roster.revision_no}</span>}</div>
      {!view ? <div className="empty">Generate or select a roster to inspect coverage.</div> : !view.coverage.length ? <div className="empty">Coverage totals are unavailable for this view.</div> : <><div className="coverage-bar"><div style={{width:percent}} /></div><p className="muted">{covered} of {view.coverage.length} open requirements fully covered</p></>}
      <div className="section-heading"><h3>Issues requiring attention</h3><button onClick={onOpen}>Open Conflict Center</button></div>
      {critical.length ? <table><thead><tr><th>Date</th><th>Requirement</th><th>Issue</th><th>Actual / required</th></tr></thead><tbody>{critical.slice(0,8).map(c=><tr key={c.id}><td>{c.date?dateLabel(c.date):'—'}</td><td>{bpName(catalog,c.brand_process_id)}</td><td>{cap(c.type)}</td><td>{c.details.actual??'—'} / {c.details.expected??'—'}</td></tr>)}</tbody></table> : <p className="muted">{view?'No critical conflicts in this roster view.':'No roster selected.'}</p>}
    </div>
  </div>
}

type EditAllocation = { brand_process_id: string; shift_id: string; capacity_points: number }
function RosterWorkspace({view,catalog,role,busy,failure,onEdit}:{view?:RosterView;catalog:Catalog;role:Workspace['role'];busy:boolean;failure:string;onEdit:(entry:Entry,allocations:EditAllocation[])=>Promise<boolean>}) {
  const [tab,setTab]=useState('Company')
  const [filter,setFilter]=useState('')
  const [selected,setSelected]=useState<Entry|null>(null)
  const [edits,setEdits]=useState<EditAllocation[]>([])
  const index=useMemo(()=>{
    const map=new Map<string,Allocation[]>()
    view?.allocations.forEach(a=>map.set(a.roster_entry_id,[...(map.get(a.roster_entry_id)??[]),a]))
    return map
  },[view])
  if(!view) return <div className="empty">Select or generate a monthly roster.</div>
  const dates=[...new Set(view.entries.map(e=>e.date))].sort()
  const employees=[...new Map(view.entries.map(e=>[e.employee_id,e])).values()].sort((a,b)=>a.employee_code.localeCompare(b.employee_code))
  const visible=employees.filter(e=>!filter||e.employee_id===filter||e.pod_id===filter)
  const entryIndex=new Map(view.entries.map(e=>[e.employee_id+e.date,e]))
  const openEntry=(entry:Entry)=>{setSelected(entry);setEdits((index.get(entry.id)??[]).map(a=>({brand_process_id:a.brand_process_id,shift_id:a.shift_id,capacity_points:a.capacity_points})))}
  const grouped=tab==='Brand'||tab==='Process'
  const groupLabel=(id:string)=>{const bp=catalog.brand_processes.find(row=>row.id===id);return bp?nameFor(tab==='Brand'?catalog.brands:catalog.processes,tab==='Brand'?bp.brand_id:bp.process_id):'Coverage requirement'}
  const groupRows=grouped?[...new Set([...view.coverage.map(c=>groupLabel(c.brand_process_id)),...view.allocations.map(a=>tab==='Brand'?a.brand_name:a.process_name)])].sort():[]
  const entryById=new Map(view.entries.map(e=>[e.id,e]))
  function coverageCell(group:string,day:string) {
    const slots=view!.coverage.filter(c=>c.day===day&&groupLabel(c.brand_process_id)===group)
    if(slots.length){
      const total=slots.reduce((sum,c)=>sum+c.assigned_capacity,0)
      const required=slots.reduce((sum,c)=>sum+c.capacity,0)
      const covered=slots.every(c=>c.assigned_capacity>=c.capacity&&c.assigned_headcount>=c.headcount)
      const state=covered?'covered':total===0?'gap':'understaffed'
      return <td key={day} className={state} title={cap(state)+': '+total+'/'+required+' points'}>{total}/{required}</td>
    }
    const allocations=view!.allocations.filter(a=>(tab==='Brand'?a.brand_name:a.process_name)===group&&entryById.get(a.roster_entry_id)?.date===day)
    return <td key={day} className={allocations.length?'work':'off'} title={allocations.length?'Allocated points':'Closed or no visible allocations'}>{allocations.length?allocations.reduce((sum,a)=>sum+a.capacity_points,0):'—'}</td>
  }
  const isEditable=role!=='employee'&&view.roster.status==='draft'
  return <div className="panel roster-panel"><div className="tabs">{['Company','Pod','Brand','Process','Employee'].map(t=><button className={tab===t?'selected':''} onClick={()=>{setTab(t);setFilter('')}} key={t}>{t}</button>)}</div>
    <div className="panel-heading"><div><h2>{tab} roster</h2><span className="muted">{dates.length} calendar dates · version {view.roster.revision_no}</span></div>
      {(tab==='Pod'||tab==='Employee')&&<select aria-label={tab+' filter'} value={filter} onChange={e=>setFilter(e.target.value)}><option value="">All {tab.toLowerCase()}s</option>{(tab==='Pod'?catalog.pods:employees).map(e=><option value={tab==='Pod'?e.id:str(e.employee_id)} key={e.id}>{str(tab==='Pod'?e.name:e.employee_name)}</option>)}</select>}</div>
    <div className="legend">{grouped&&<><span><i className="swatch covered"/> Covered</span><span><i className="swatch understaffed"/> Understaffed</span><span><i className="swatch gap"/> Gap</span><span><i className="swatch off"/> Closed / no allocation</span></>}<span><i className="swatch work"/> Work</span><span><i className="swatch off"/> Off</span><span><i className="swatch leave"/> Leave / comp-off</span><span><i className="swatch holiday"/> Holiday</span></div>
    <div className="table-scroll roster-scroll"><table className="roster-grid"><thead><tr><th className="sticky-col">{grouped?tab:'Employee'}</th>{dates.map(d=><th key={d} className={new Date(d+'T00:00:00').getDay()===0?'weekend':''}><span>{new Date(d+'T00:00:00').toLocaleDateString('en',{weekday:'short'})}</span><strong>{Number(d.slice(-2))}</strong></th>)}</tr></thead>
      <tbody>{grouped?groupRows.map(group=><tr key={group}><th className="sticky-col">{group}</th>{dates.map(d=>coverageCell(group,d))}</tr>):visible.map(employee=><tr key={employee.employee_id}><th className="sticky-col"><strong>{employee.employee_name}</strong><small>{employee.employee_code} · {nameFor(catalog.pods,employee.pod_id)}</small></th>{dates.map(d=>{const entry=entryIndex.get(employee.employee_id+d);const points=(index.get(entry?.id??'')??[]).reduce((s,a)=>s+a.capacity_points,0);return <td key={d} className={entry?.work_status??'off'}>{entry&&<button className="cell" onClick={()=>openEntry(entry)} title={cap(entry.work_status)}>{entry.work_status==='work'?points:entry.work_status==='comp_off'?'CO':entry.work_status==='leave'?'L':entry.work_status==='holiday'?'H':entry.work_status==='unavailable'?'U':'—'}</button>}</td>})}</tr>)}</tbody></table></div>
    <Dialog.Root open={Boolean(selected)} onOpenChange={open=>{if(!open)setSelected(null)}}><Dialog.Portal><Dialog.Overlay className="overlay"/><Dialog.Content className="dialog"><Dialog.Title>Roster entry</Dialog.Title><Dialog.Description>{selected?.employee_name} · {selected?dateLabel(selected.date):''}</Dialog.Description>
      {selected&&<><span className="badge neutral">{cap(selected.work_status)}</span><div className="allocation-list">{edits.map((a,i)=><div className="allocation-form" key={i}><label>Brand / process<select disabled={!isEditable} value={a.brand_process_id} onChange={e=>setEdits(edits.map((v,j)=>j===i?{...v,brand_process_id:e.target.value}:v))}>{catalog.brand_processes.map(bp=><option key={bp.id} value={bp.id}>{bpName(catalog,bp.id)}</option>)}</select></label><label>Shift<select disabled={!isEditable} value={a.shift_id} onChange={e=>setEdits(edits.map((v,j)=>j===i?{...v,shift_id:e.target.value}:v))}>{catalog.shifts.map(s=><option value={s.id} key={s.id}>{str(s.name)}</option>)}</select></label><label>Points<input disabled={!isEditable} type="number" min="1" max="100" value={a.capacity_points} onChange={e=>setEdits(edits.map((v,j)=>j===i?{...v,capacity_points:Number(e.target.value)}:v))}/></label>{isEditable&&<button onClick={()=>setEdits(edits.filter((_,j)=>j!==i))}>Remove</button>}</div>)}</div>
      {isEditable&&<button onClick={()=>setEdits([...edits,{brand_process_id:catalog.brand_processes[0]?.id??'',shift_id:catalog.shifts[0]?.id??'',capacity_points:20}])}>Add allocation</button>}{failure&&<div className="alert" role="alert">{failure}</div>}<div className="dialog-actions"><Dialog.Close asChild><button>Close</button></Dialog.Close>{isEditable&&<button className="primary" disabled={busy||edits.some(a=>!a.brand_process_id||!a.shift_id||a.capacity_points<1||a.capacity_points>100)} onClick={()=>void onEdit(selected,edits).then(ok=>{if(ok)setSelected(null)})}>Save and validate</button>}</div></>}
    </Dialog.Content></Dialog.Portal></Dialog.Root>
  </div>
}

function ConflictCenter({view,catalog,manager,getBackups}:{view?:RosterView;catalog:Catalog;manager:boolean;getBackups:(conflict:Conflict)=>Promise<unknown>}) {
  const [severity,setSeverity]=useState('critical')
  const [selected,setSelected]=useState<Conflict|null>(null)
  const [backups,setBackups]=useState<unknown>(null)
  const [error,setError]=useState('')
  const [loading,setLoading]=useState(false)
  if(!view)return <div className="empty">Select a roster to inspect conflicts.</div>
  const conflicts=view.conflicts.filter(c=>severity==='all'||c.severity===severity)
  async function inspect(c:Conflict){setSelected(c);setBackups(null);setError('');if(manager&&c.brand_process_id&&c.shift_id&&c.date){setLoading(true);try{setBackups(await getBackups(c))}catch(e){setError(errorMessage(e))}finally{setLoading(false)}}}
  return <section className="panel"><div className="panel-heading"><h2>Conflicts ({conflicts.length})</h2><select value={severity} onChange={e=>setSeverity(e.target.value)}><option value="critical">Critical</option><option value="warning">Warnings</option><option value="all">All</option></select></div>
    {conflicts.length?<div className="table-scroll"><table><thead><tr><th>Severity</th><th>Date</th><th>Requirement</th><th>Reason</th><th>Actual / expected</th><th></th></tr></thead><tbody>{conflicts.map(c=><tr key={c.id}><td><span className={'badge '+(c.severity==='critical'?'danger':'warning')}>{cap(c.severity)}</span></td><td>{c.date?dateLabel(c.date):'—'}</td><td>{bpName(catalog,c.brand_process_id)}</td><td>{c.details.explanation??cap(c.type)}</td><td>{c.details.actual??'—'} / {c.details.expected??'—'}</td><td><button onClick={()=>void inspect(c)}>Details</button></td></tr>)}</tbody></table></div>:<div className="empty">No matching conflicts.</div>}
    <Dialog.Root open={Boolean(selected)} onOpenChange={open=>{if(!open)setSelected(null)}}><Dialog.Portal><Dialog.Overlay className="overlay"/><Dialog.Content className="dialog"><Dialog.Title>{cap(selected?.type??'Conflict')}</Dialog.Title><Dialog.Description>{selected?.details.explanation}</Dialog.Description><p>{selected?.details.next_action}</p><h3>Eligible backup candidates</h3>{loading?<p>Checking residual capacity…</p>:error?<div className="alert">{error}</div>:Array.isArray(backups)&&backups.length?backups.map((b,i)=><div className="candidate" key={i}><strong>{nameFor(catalog.employees,b.allocation.employee_id)}</strong><span>{b.allocation.points} points · {b.remaining_capacity} remaining</span></div>):<p className="muted">No verified backup candidate available for this requirement.</p>}<Dialog.Close asChild><button>Close</button></Dialog.Close></Dialog.Content></Dialog.Portal></Dialog.Root>
  </section>
}

type Field = { key:string; label:string; kind?: 'number'|'boolean'|'date'|'time'|'select'; source?:Resource; options?:string[]; default?:unknown }
const active:Field={key:'active',label:'Active',kind:'boolean',default:true}
const fields:Partial<Record<Resource,Field[]>>={
  employees:[{key:'name',label:'Name'},{key:'code',label:'Code'},{key:'pod_id',label:'Pod',kind:'select',source:'pods'},{key:'capacity',label:'Daily points',kind:'number',default:100},{key:'max_weekly_days',label:'Weekly days',kind:'number',default:6},{key:'holiday_work_allowed',label:'Holiday eligible',kind:'boolean',default:false},{key:'comp_off_eligible',label:'Comp-off eligible',kind:'boolean',default:false},active],
  pods:[{key:'name',label:'Name'},{key:'lead_employee_id',label:'Pod lead',kind:'select',source:'employees',default:''},active],
  brands:[{key:'name',label:'Name'},{key:'pod_id',label:'Pod',kind:'select',source:'pods'},active],
  processes:[{key:'name',label:'Name'},{key:'code',label:'Code'},active],
  brand_processes:[{key:'brand_id',label:'Brand',kind:'select',source:'brands'},{key:'process_id',label:'Process',kind:'select',source:'processes'},{key:'coverage_mode',label:'Mode',kind:'select',options:['fractional','dedicated'],default:'fractional'},{key:'min_allocation',label:'Minimum points',kind:'number',default:20},active],
  assignments:[{key:'employee_id',label:'Employee',kind:'select',source:'employees'},{key:'brand_process_id',label:'Brand / process',kind:'select',source:'brand_processes'},{key:'capacity_points',label:'Capacity points',kind:'number',default:100},{key:'is_backup',label:'Backup',kind:'boolean',default:false},active],
  employee_skills:[{key:'employee_id',label:'Employee',kind:'select',source:'employees'},{key:'process_id',label:'Process',kind:'select',source:'processes'},active],
  shifts:[{key:'name',label:'Name'},{key:'start_time',label:'Start',kind:'time',default:'09:00'},{key:'end_time',label:'End',kind:'time',default:'18:00'},active],
  coverage_rules:[{key:'brand_process_id',label:'Brand / process',kind:'select',source:'brand_processes'},{key:'shift_id',label:'Shift',kind:'select',source:'shifts'},{key:'weekday_mask',label:'Weekday mask (Mon=1, Sun=64)',kind:'number',default:63},{key:'holiday_policy',label:'Holidays',kind:'select',options:['include','exclude'],default:'exclude'},{key:'required_capacity',label:'Required points',kind:'number',default:100},{key:'minimum_headcount',label:'Minimum headcount',kind:'number',default:1},{key:'effective_from',label:'From',kind:'date',default:'2026-12-01'},{key:'effective_to',label:'To',kind:'date',default:'2026-12-31'},active],
  holidays:[{key:'name',label:'Name'},{key:'date',label:'Date',kind:'date',default:today},active],
  availability:[{key:'employee_id',label:'Employee',kind:'select',source:'employees'},{key:'date',label:'Date',kind:'date',default:today},{key:'available_capacity',label:'Available points',kind:'number',default:100},active],
  weekly_off_rules:[{key:'employee_id',label:'Employee',kind:'select',source:'employees'},{key:'weekday',label:'Weekday (Mon=0)',kind:'number',default:6},{key:'effective_from',label:'From',kind:'date',default:today},{key:'effective_to',label:'To',kind:'date'},active],
  employee_preferences:[{key:'employee_id',label:'Employee',kind:'select',source:'employees'},{key:'weekday',label:'Weekday (Mon=0)',kind:'number',default:6},{key:'effective_from',label:'From',kind:'date',default:today},{key:'effective_to',label:'To',kind:'date'},active],
  leave_requests:[{key:'employee_id',label:'Employee',kind:'select',source:'employees'},{key:'start_date',label:'From',kind:'date',default:today},{key:'end_date',label:'To',kind:'date',default:today},{key:'type',label:'Type',kind:'select',options:['leave','comp_off'],default:'leave'},{key:'reason',label:'Reason'},{key:'comp_off_source_date',label:'Comp-off source',kind:'date'}],
}
function fieldLabel(catalog:Catalog,f:Field,value:unknown){return f.source==="brand_processes"?bpName(catalog,value):f.source?nameFor(catalog[f.source],value):f.kind==="boolean"?value?"Yes":"No":str(value)||"—"}
function ResourceWorkspace({catalog,names,role,busy,failure,save,decide}:{catalog:Catalog;names:Resource[];role:Workspace['role'];busy:boolean;failure:string;save:(resource:Resource,body:Record<string,unknown>,row?:Row)=>Promise<boolean>;decide?:(row:Row,status:string)=>Promise<boolean>}) {
  const [chosen,setChosen]=useState<Resource>(names[0])
  const name=names.includes(chosen)?chosen:names[0]
  const [search,setSearch]=useState('')
  const [form,setForm]=useState<Record<string,unknown>|null>(null)
  const [editing,setEditing]=useState<Row|undefined>()
  const schema=useMemo(()=>fields[name]??[],[name])
  const rows=catalog[name]
  const editable=role==='ops_manager'||role==='pod_lead'&&['employees','assignments','employee_skills','availability','weekly_off_rules','employee_preferences','leave_requests'].includes(name)||name==='leave_requests'
  const label=(f:Field,value:unknown)=>fieldLabel(catalog,f,value)
  const filtered=useMemo(()=>rows.filter(row=>schema.some(f=>fieldLabel(catalog,f,row[f.key]).toLowerCase().includes(search.toLowerCase()))),[rows,schema,catalog,search])
  const columns=useMemo<ColumnDef<Row>[]>(()=>schema.map(f=>({id:f.key,header:f.label,accessorFn:row=>fieldLabel(catalog,f,row[f.key])})),[schema,catalog])
  const table=useReactTable({data:filtered,columns,getCoreRowModel:getCoreRowModel(),getSortedRowModel:getSortedRowModel()})
  function open(row?:Row){setEditing(row);setForm(Object.fromEntries(schema.map(f=>[f.key,row?.[f.key]??f.default??(f.kind==='select'?(f.source?catalog[f.source][0]?.id??'':f.options?.[0]??''):'')])))}
  async function submit(event:FormEvent){event.preventDefault();if(!form)return;const body=Object.fromEntries(schema.map(f=>[f.key,form[f.key]===''&&['effective_to','lead_employee_id','comp_off_source_date','reason'].includes(f.key)?null:form[f.key]]));if(await save(name,body,editing))setForm(null)}
  return <section className="panel"><div className="tabs">{names.map(n=><button key={n} className={n===name?'selected':''} onClick={()=>{setChosen(n);setForm(null);setSearch('')}}>{cap(n)}</button>)}</div><div className="panel-heading"><div><h2>{cap(name)}</h2><span className="muted">{rows.length} records</span></div><div className="toolbar-right"><input aria-label="Search" placeholder="Search records…" value={search} onChange={e=>setSearch(e.target.value)}/>{editable&&!(role==='pod_lead'&&name==='employees')&&<button className="primary" onClick={()=>open()}>Add {name==='leave_requests'?'request':'record'}</button>}</div></div>
    <div className="table-scroll"><table><thead><tr>{table.getFlatHeaders().map(h=><th key={h.id}><button className="sort-heading" onClick={h.column.getToggleSortingHandler()}>{flexRender(h.column.columnDef.header,h.getContext())}{h.column.getIsSorted()==="asc"?" ↑":h.column.getIsSorted()==="desc"?" ↓":""}</button></th>)}{name==='leave_requests'&&<th>Status</th>}<th>Actions</th></tr></thead><tbody>{table.getRowModel().rows.map(({original:row})=><tr key={row.id}>{schema.map(f=><td key={f.key}>{label(f,row[f.key])}</td>)}{name==='leave_requests'&&<td><span className={'badge '+(row.status==='approved'?'good':'neutral')}>{cap(str(row.status))}</span></td>}<td>{editable&&name!=='leave_requests'&&<button onClick={()=>open(row)}>Edit</button>}{name==='leave_requests'&&row.status==='pending'&&decide&&<div className="inline-actions">{role!=='employee'&&<><button onClick={()=>void decide(row,'approved')} disabled={busy}>Approve</button><button onClick={()=>void decide(row,'rejected')} disabled={busy}>Reject</button></>}<button onClick={()=>void decide(row,'cancelled')} disabled={busy}>Cancel</button></div>}</td></tr>)}</tbody></table></div>{!filtered.length&&<div className="empty">No matching records.</div>}
    <Dialog.Root open={Boolean(form)} onOpenChange={o=>{if(!o)setForm(null)}}><Dialog.Portal><Dialog.Overlay className="overlay"/><Dialog.Content className="dialog"><Dialog.Title>{editing?'Edit':'Add'} {human(name)}</Dialog.Title><Dialog.Description>Changes update scheduling inputs and may require regeneration.</Dialog.Description>{form&&<form onSubmit={e=>void submit(e)} className="resource-form">{schema.map(f=><label key={f.key}>{f.label}{f.kind==='boolean'?<input type="checkbox" checked={Boolean(form[f.key])} onChange={e=>setForm({...form,[f.key]:e.target.checked})}/>:f.kind==='select'?<select value={str(form[f.key])} onChange={e=>setForm({...form,[f.key]:e.target.value})}>{f.key==='lead_employee_id'&&<option value="">None</option>}{f.source?catalog[f.source].map(r=><option key={r.id} value={r.id}>{label(f,r.id)}</option>):f.options?.map(v=><option key={v} value={v}>{cap(v)}</option>)}</select>:<input type={f.kind??'text'} value={str(form[f.key])} onChange={e=>setForm({...form,[f.key]:f.kind==='number'?num(e.target.value):e.target.value})}/>}</label>)}{failure&&<div className="alert" role="alert">{failure}</div>}<div className="dialog-actions"><Dialog.Close asChild><button type="button">Close</button></Dialog.Close><button className="primary" disabled={busy}>Save</button></div></form>}</Dialog.Content></Dialog.Portal></Dialog.Root>
  </section>
}
export default App
