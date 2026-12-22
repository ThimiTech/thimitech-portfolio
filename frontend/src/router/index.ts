import { createRouter, createWebHistory } from 'vue-router'
import NewLandingPage from '../pages/NewLandingPage.vue'
import ApplyPage from '../pages/ApplyPage.vue'
import DetailPage from '../pages/DetailPage.vue'
import { useAuth, type Access } from '../stores/auth'
import { onlyOverlayChanged } from './scroll'

declare module 'vue-router' {
  interface RouteMeta {
    /** Minimum role to enter. Inherited by children; the deepest match wins. */
    minRole?: Access
    /** Sidebar / topbar title (also sets document.title) */
    title?: string
    /** Signed-in users are sent on (to ?next or /app) instead of seeing this page */
    guestOnly?: boolean
  }
}

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/projects/:id', name: 'projects', component: DetailPage },
    { path: '/work', name: 'work', component: () => import('../pages/WorkPage.vue'), meta: { title: 'Our work' } },
    { path: '/work/:slug', name: 'work-detail', component: () => import('../pages/WorkDetailPage.vue') },
    { path: '/', name: 'home', component: NewLandingPage },
    // "The descent" used to live at /new; keep old links (and their #section) working.
    { path: '/new', redirect: (to) => ({ path: '/', hash: to.hash, query: to.query }) },
    { path: '/apply/:jobId', name: 'apply', component: ApplyPage },
    { path: '/s/:token', name: 'shared', component: () => import('../pages/SharedPage.vue'), meta: { title: 'Shared files' } },
    { path: '/login', name: 'login', component: () => import('../pages/AuthPage.vue'), meta: { title: 'Sign in', guestOnly: true } },
    { path: '/register', name: 'register', component: () => import('../pages/AuthPage.vue'), meta: { title: 'Create account', guestOnly: true } },
    { path: '/forgot-password', name: 'forgot-password', component: () => import('../pages/AuthPage.vue'), meta: { title: 'Reset password' } },
    // not guestOnly: an emailed link must work even in a browser that is still signed in
    { path: '/reset-password', name: 'reset-password', component: () => import('../pages/AuthPage.vue'), meta: { title: 'Choose a new password' } },

    // Thimi Tech OS — internal platform
    {
      path: '/app',
      component: () => import('../layouts/AppLayout.vue'),
      meta: { minRole: 'employee' },
      children: [
        { path: '', name: 'app-dashboard', component: () => import('../pages/app/DashboardPage.vue'), meta: { title: 'Dashboard' } },
        { path: 'projects', name: 'app-projects', component: () => import('../pages/app/ProjectsPage.vue'), meta: { title: 'Projects' } },
        { path: 'projects/:id', name: 'app-project', component: () => import('../pages/app/ProjectPage.vue'), meta: { title: 'Project' } },
        {
          // Delivery workspace: Jira-style views over one project's issues (see pages/app/WorkspacePage.vue)
          path: 'projects/:id/work',
          component: () => import('../pages/app/WorkspacePage.vue'),
          meta: { title: 'Delivery workspace', wide: true },
          children: [
            { path: '', name: 'workspace', redirect: (to) => ({ path: `${to.path.replace(/\/$/, '')}/board`, query: to.query }) },
            { path: 'summary', name: 'work-summary', component: () => import('../components/app/pm/work/views/SummaryView.vue'), meta: { view: 'summary' } },
            { path: 'backlog', name: 'work-backlog', component: () => import('../components/app/pm/work/views/BacklogView.vue'), meta: { view: 'backlog' } },
            { path: 'board', name: 'work-board', component: () => import('../components/app/pm/work/views/BoardView.vue'), meta: { view: 'board' } },
            { path: 'list', name: 'work-list', component: () => import('../components/app/pm/work/views/ListView.vue'), meta: { view: 'list' } },
            { path: 'modules', name: 'work-modules', component: () => import('../components/app/pm/work/views/ModulesView.vue'), meta: { view: 'modules' } },
            { path: 'modules/:itemId(\\d+)', name: 'work-module', component: () => import('../components/app/pm/work/views/ContainerView.vue'), meta: { view: 'item' } },
            { path: 'epics/:itemId(\\d+)', name: 'work-epic', component: () => import('../components/app/pm/work/views/ContainerView.vue'), meta: { view: 'item' } },
            { path: 'timeline', name: 'work-timeline', component: () => import('../components/app/pm/work/views/TimelineView.vue'), meta: { view: 'timeline' } },
            { path: 'reports', name: 'work-reports', component: () => import('../components/app/pm/work/views/ReportsView.vue'), meta: { view: 'reports' } },
          ],
        },
        { path: 'finance', name: 'app-finance', component: () => import('../pages/app/FinancePage.vue'), meta: { title: 'Finance', minRole: 'finance' } },
        { path: 'drive', name: 'app-drive', component: () => import('../pages/app/DrivePage.vue'), meta: { title: 'Drive' } },
        { path: 'ai', name: 'app-ai', component: () => import('../pages/app/AIPage.vue'), meta: { title: 'Claude', minRole: 'ai' } },
        { path: 'ai/sessions/:id', name: 'app-ai-session', component: () => import('../pages/app/AISessionPage.vue'), meta: { title: 'Claude session', minRole: 'ai' } },
        { path: 'ai/server/:id', name: 'app-ai-server', component: () => import('../pages/app/AIServerPage.vue'), meta: { title: 'Production', minRole: 'super_admin' } },
        { path: 'manage', name: 'app-manage', component: () => import('../pages/app/ManagePage.vue'), meta: { title: 'Manage company', minRole: 'hr_admin' } },
        { path: 'website', name: 'app-website', component: () => import('../pages/app/WebsitePage.vue'), meta: { title: 'Website', minRole: 'hr_admin' } },
        { path: 'inventory', name: 'app-inventory', component: () => import('../pages/app/InventoryPage.vue'), meta: { title: 'Inventory', minRole: 'hr_admin' } },
        { path: 'server', name: 'app-server', component: () => import('../pages/app/ServerHealthPage.vue'), meta: { title: 'Server health', minRole: 'server' } },
        { path: 'monitoring', name: 'app-monitoring', component: () => import('../pages/app/MonitoringPage.vue'), meta: { title: 'Monitoring', minRole: 'super_admin' } },
        { path: 'audit', name: 'app-audit', component: () => import('../pages/app/AuditPage.vue'), meta: { title: 'Audit trail', minRole: 'super_admin' } },
        { path: 'attendance', name: 'app-attendance', component: () => import('../pages/app/AttendancePage.vue'), meta: { title: 'Attendance' } },
        { path: 'leave', name: 'app-leave', component: () => import('../pages/app/LeavePage.vue'), meta: { title: 'Leave' } },
        { path: 'calendar', name: 'app-calendar', component: () => import('../pages/app/CalendarPage.vue'), meta: { title: 'Calendar' } },
        { path: 'notices', name: 'app-notices', component: () => import('../pages/app/NoticesPage.vue'), meta: { title: 'Notice board' } },
        { path: 'people', name: 'app-people', component: () => import('../pages/app/DirectoryPage.vue'), meta: { title: 'People' } },
        { path: 'people/:id', name: 'app-person', component: () => import('../pages/app/ProfilePage.vue'), meta: { title: 'Profile' } },
        // Managers, HR and finance (accountants included); the page and the API check, so no minRole here.
        { path: 'people/:id(\\d+)/attendance', name: 'app-person-month', component: () => import('../pages/app/PersonMonthPage.vue'), meta: { title: 'Attendance & pay' } },
        { path: 'hiring', name: 'app-hiring', component: () => import('../pages/app/HiringPage.vue'), meta: { title: 'Hiring', minRole: 'hr_admin' } },
        { path: 'mail', name: 'app-mail', component: () => import('../pages/app/MailPage.vue'), meta: { title: 'Mail' } },
        { path: 'mail/callback', name: 'app-mail-callback', component: () => import('../pages/app/MailCallbackPage.vue'), meta: { title: 'Connecting mail' } },
        { path: 'inquiries', name: 'app-inquiries', component: () => import('../pages/app/InquiriesPage.vue'), meta: { title: 'Inquiries', minRole: 'manager' } },
        // "Me": personal pages share one tabbed layout; the paths are unchanged so old links keep working.
        {
          path: 'me',
          component: () => import('../layouts/MeLayout.vue'),
          redirect: { name: 'app-profile' },
          children: [
            { path: '/app/profile', name: 'app-profile', component: () => import('../pages/app/ProfilePage.vue'), meta: { title: 'My profile' } },
            { path: '/app/my-pay', name: 'app-my-pay', component: () => import('../pages/app/MyPayPage.vue'), meta: { title: 'My pay' } },
            { path: '/app/my-pay/:id', name: 'app-my-payslip', component: () => import('../pages/app/MyPayslipPage.vue'), meta: { title: 'Payslip' } },
            { path: '/app/my-assets', name: 'app-my-assets', component: () => import('../pages/app/MyAssetsPage.vue'), meta: { title: 'My assets' } },
            { path: '/app/settings', name: 'app-settings', component: () => import('../pages/app/SettingsPage.vue'), meta: { title: 'Settings' } },
          ],
        },
        { path: 'organization', name: 'app-organization', component: () => import('../pages/app/OrganizationPage.vue'), meta: { title: 'Organization' } },
        { path: ':pathMatch(.*)*', name: 'app-not-found', component: () => import('../pages/NotFoundPage.vue'), meta: { title: 'Page not found' } },
      ],
    },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('../pages/NotFoundPage.vue'), meta: { title: 'Page not found' } },
  ],
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) return savedPosition
    // opening/closing the issue panel (?issue=) keeps the page behind it where it was
    if (onlyOverlayChanged(to, from)) return false
    if (to.hash) return { el: to.hash, top: 112, behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }
    return { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const { isLoggedIn, user, fetchMe, hasRole } = useAuth()

  if (to.meta.guestOnly) {
    if (!isLoggedIn.value) return true
    if (!user.value) await fetchMe()
    if (!user.value) return true // stale token: let them sign in again
    const next = typeof to.query.next === 'string' && to.query.next.startsWith('/') && !to.query.next.startsWith('//') ? to.query.next : null
    return next ?? (hasRole('employee') ? '/app' : '/')
  }

  const required = [...to.matched].reverse().find((r) => r.meta.minRole)?.meta.minRole
  if (!required) return true

  if (isLoggedIn.value && !user.value) await fetchMe()
  if (!user.value) return { name: 'login', query: { next: to.fullPath } }
  if (hasRole(required)) return true
  return hasRole('employee') ? { name: 'app-dashboard' } : { name: 'home', query: { denied: '1' } }
})

const BASE_TITLE = typeof document !== 'undefined' ? document.title : ''
router.afterEach((to) => {
  if (typeof document === 'undefined') return
  document.title = to.meta.title ? `${to.meta.title} · Thimitech` : BASE_TITLE
})

export default router
