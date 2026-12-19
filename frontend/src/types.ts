export type Row = { id: string; [key: string]: unknown }
export type Workspace = { id: string; name: string; role: 'ops_manager' | 'pod_lead' | 'employee' }
export type Roster = { id: string; month: string; revision_no: number; version: number; status: string; solver_status: string | null; coverage_stale: boolean }
export type Entry = Row & { employee_id: string; employee_name: string; employee_code: string; pod_id: string; date: string; work_status: string }
export type Allocation = Row & { roster_entry_id: string; brand_process_id: string; shift_id: string; brand_name: string; process_name: string; shift_name: string; capacity_points: number }
export type Conflict = Row & { date: string | null; type: string; severity: string; brand_process_id: string | null; shift_id: string | null; details: { explanation?: string; next_action?: string; expected?: number; actual?: number } }
export type Coverage = { brand_process_id: string; day: string; shift_id: string; capacity: number; headcount: number; assigned_capacity: number; assigned_headcount: number }
export type RosterView = { roster: Roster; entries: Entry[]; allocations: Allocation[]; conflicts: Conflict[]; coverage: Coverage[] }
export const resources = ['employees', 'pods', 'brands', 'processes', 'brand_processes', 'assignments', 'employee_skills', 'shifts', 'coverage_rules', 'holidays', 'availability', 'weekly_off_rules', 'employee_preferences', 'leave_requests'] as const
export type Resource = typeof resources[number]
export type Catalog = Record<Resource, Row[]>
export const str = (value: unknown) => value == null ? '' : String(value)
export const num = (value: unknown) => typeof value === 'number' ? value : Number(value)
export const human = (value: string) => value.replaceAll('_', ' ')
