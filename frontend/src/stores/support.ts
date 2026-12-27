const key = 'employee-support'
export const ticket = sessionStorage.getItem(key)
export function startSupport(token: string, seconds: number) {
  sessionStorage.setItem(key, token)
  sessionStorage.setItem('support-end', String(Date.now() + seconds * 1000))
  location.assign('/app')
}
export function endSupport() {
  sessionStorage.removeItem(key)
  sessionStorage.removeItem('support-end')
  location.replace('/app/people')
}
if (ticket)
  window.setTimeout(
    endSupport,
    Math.max(0, Number(sessionStorage.getItem('support-end')) - Date.now()),
  )
