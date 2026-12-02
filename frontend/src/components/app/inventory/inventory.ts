export interface Category {
  id: number
  name: string
  description: string
}
export interface Asset {
  id: number
  tag: string
  name: string
  category: number
  category_name: string
  serial_number: string
  location: string
  purchase_date: string | null
  purchase_cost: string | null
  currency: string
  status: string
  notes: string
  photo_url: string | null
  assigned_to: { assignment: number; id: number; name: string; due_back: string | null } | null
}
export interface Assignment {
  id: number
  asset: number
  asset_name: string
  asset_tag: string
  employee: number
  employee_name: string
  assigned_at: string
  due_back: string | null
  notes: string
  returned_at: string | null
  return_note: string
  return_condition: string
}
export interface InventorySummary {
  total: number
  available: number
  assigned: number
  maintenance: number
  retired: number
  overdue: number
}
export function timestamp(value: string) {
  return new Date(value).toLocaleString('en-GB', {
    timeZone: 'Asia/Kathmandu',
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}
/** GET inventory/my-assets/ — the signed-in employee's assignments, current first. */
export interface MyAssignment {
  id: number
  asset_name: string
  asset_tag: string
  category: string
  serial_number: string
  assigned_at: string
  due_back: string | null
  notes: string
  returned_at: string | null
  return_condition: string
  asset_photo: string | null
}

export type RequestStatus = 'pending' | 'approved' | 'fulfilled' | 'rejected' | 'cancelled'
export type Urgency = 'low' | 'normal' | 'high'
export const URGENCY_LABEL: Record<Urgency, string> = { low: 'Whenever possible', normal: 'Normal', high: 'Urgent' }
export const REQUEST_STATUS_LABEL: Record<RequestStatus, string> = {
  pending: 'Pending', approved: 'Approved', fulfilled: 'Fulfilled', rejected: 'Declined', cancelled: 'Cancelled',
}
export const REQUEST_TONE: Record<RequestStatus, string> = {
  pending: 'pending', approved: 'in_progress', fulfilled: 'done', rejected: 'rejected', cancelled: 'void',
}
/** Things people often ask for; anything else can be typed. */
export const COMMON_REQUESTS = ['Monitor', 'Keyboard', 'Mouse', 'Desk', 'Chair', 'Laptop stand', 'Headset', 'Drinking water', 'Stationery', 'Whiteboard markers']
export interface ResourceRequest {
  id: number
  requester: number
  requester_name: string
  requester_department: string
  item: string
  category: number | null
  category_name: string
  quantity: number
  reason: string
  urgency: Urgency
  status: RequestStatus
  decision_note: string
  decided_by_name: string
  decided_at: string | null
  asset: { id: number; tag: string; name: string } | null
  fulfilled_at: string | null
  created_at: string
}
