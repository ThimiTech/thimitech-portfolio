<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '@/api/api'
import AssetDialog from '@/components/app/inventory/AssetDialog.vue'
import AssignmentDialog from '@/components/app/inventory/AssignmentDialog.vue'
import CategoriesPanel from '@/components/app/inventory/CategoriesPanel.vue'
import RequestsPanel from '@/components/app/inventory/RequestsPanel.vue'
import PageHeader from '@/components/app/ui/PageHeader.vue'
import Modal from '@/components/app/ui/Modal.vue'
import TabBar from '@/components/app/ui/TabBar.vue'
import DataTable, { type Column } from '@/components/app/ui/DataTable.vue'
import EmptyState from '@/components/app/ui/EmptyState.vue'
import StatusPill from '@/components/app/ui/StatusPill.vue'
import SkeletonBlock from '@/components/app/ui/SkeletonBlock.vue'
import LoadError from '@/components/app/org/LoadError.vue'
import { useServerTable } from '@/components/app/ui/serverTable'
import { useTabQuery } from '@/components/app/ui/crumb'
import {
  timestamp,
  type Asset,
  type Assignment,
  type Category,
  type InventorySummary,
} from '@/components/app/inventory/inventory'
import { type Staff } from '@/components/app/finance/finance'
const categories = ref<Category[]>([])
const staff = ref<Staff[]>([])
const summary = ref<InventorySummary | null>(null)
const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const TABS = ['Assets', 'Assignments', 'Requests', 'Categories'].map((id) => ({ id, label: id }))
const tab = useTabQuery(() => TABS.map((t) => t.id), 'Assets')
const status = ref('all')
const detail = ref<Asset|null>(null)
function filterAssets(filter:string){
  assets.search.value=''
  assets.page.value=1
  tab.value='Assets'
  status.value=filter
}
const editor = ref(false)
const selected = ref<Asset | null>(null)
const assignmentAsset = ref<Asset | null>(null)
const assignmentMode = ref<'assign' | 'return'>('assign')
const historyAsset = ref<Asset | null>(null)
const photoOf = ref<Asset | null>(null)
const STATUSES = ['available', 'assigned', 'maintenance', 'retired']

// Both registers are paged, searched and sorted on the server.
const assets = useServerTable<Asset>('inventory/assets/', {
  params: () => ({ status: ['all','overdue'].includes(status.value) ? undefined : status.value, overdue: status.value==='overdue'?1:undefined }),
})
const history = useServerTable<Assignment>('inventory/assignments/', {
  params: () => ({ asset: historyAsset.value?.id }),
})

const columns: Column<Asset>[] = [
  { key: 'tag', label: 'Tag', sortable: true, class: 'whitespace-nowrap' },
  { key: 'name', label: 'Asset', sortable: true, class: 'min-w-44' },
  { key: 'category_name', label: 'Category', sortable: true, orderBy: 'category__name' },
  { key: 'status', label: 'Status', sortable: true },
  { key: 'assigned_to', label: 'Assigned to', class: 'min-w-36' },
  { key: 'actions', label: 'Actions', srOnly: true, class: 'text-right' },
]
const historyColumns: Column<Assignment>[] = [
  { key: 'asset_tag', label: 'Asset', sortable: true, orderBy: 'asset__tag', class: 'min-w-36' },
  { key: 'employee_name', label: 'Staff member', sortable: true, orderBy: 'employee__first_name' },
  { key: 'assigned_at', label: 'Assigned (NPT)', sortable: true, class: 'min-w-36' },
  { key: 'due_back', label: 'Expected return', sortable: true },
  { key: 'returned_at', label: 'Returned (NPT)', sortable: true, class: 'min-w-36' },
  { key: 'condition', label: 'Condition / notes', class: 'min-w-48' },
]
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kathmandu' }).format(new Date())
async function load(initial = false) {
  if (initial) loading.value = true
  refreshing.value = true
  error.value = ''
  try {
    const [c, p, s] = await Promise.all([
      api.get<Category[]>('inventory/categories/'),
      api.get<Staff[]>('org/people/', { params: { is_active: true } }),
      api.get<InventorySummary>('inventory/summary/'),
      assets.load(),
      history.load(),
    ])
    categories.value = c.data
    staff.value = p.data
    summary.value = s.data
  } catch {
    error.value = 'Could not load inventory. Please try again.'
  } finally {
    loading.value = false
    refreshing.value = false
  }
}
function edit(asset?: Asset) {
  selected.value = asset || null
  editor.value = true
}
function assignment(asset: Asset, mode: 'assign' | 'return') {
  assignmentMode.value = mode
  assignmentAsset.value = asset
}
function showHistory(asset: Asset) {
  historyAsset.value = asset
  tab.value = 'Assignments'
}
onMounted(() => load(true))
</script>
<template>
  <div>
    <PageHeader
      title="Inventory"
      description="The asset register with photos, handovers, staff requests, and the full return history."
    >
      <template #actions>
        <button
          v-if="tab === 'Assets'"
          class="btn-primary"
          :disabled="!categories.length"
          :title="categories.length ? undefined : 'Add a category first'"
          @click="edit()"
        >
          <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
          Register asset
        </button>
      </template>
    </PageHeader>

    <nav v-if="summary" class="panel mb-6 grid grid-cols-2 overflow-hidden sm:grid-cols-3 lg:grid-cols-6" aria-label="Filter equipment">
      <button v-for="item in [
        {label:'Total assets',filter:'all',value:summary.total},
        {label:'Available',filter:'available',value:summary.available},
        {label:'Assigned',filter:'assigned',value:summary.assigned},
        {label:'Overdue returns',filter:'overdue',value:summary.overdue},
        {label:'Maintenance',filter:'maintenance',value:summary.maintenance},
        {label:'Retired',filter:'retired',value:summary.retired},
      ]" :key="item.filter" class="border-b-2 border-transparent px-4 py-3 text-left text-sm hover:bg-flag/10 aria-pressed:border-flag aria-pressed:bg-flag/10"
        :aria-pressed="tab==='Assets' && status===item.filter" @click="filterAssets(item.filter)">
        {{item.label}}<span class="readout block text-2xl font-semibold" :class="item.filter==='overdue' && item.value?'text-rust':''">{{item.value}}</span>
      </button>
    </nav>

    <TabBar v-model="tab" :tabs="TABS" label="Inventory views" id-prefix="inv" class="mb-6" />

    <SkeletonBlock v-if="loading" :rows="5" height="h-12" label="Loading inventory" />
    <LoadError v-else-if="error" :message="error" :busy="refreshing" @retry="load(true)" />
    <div v-else :id="`inv-panel-${tab}`" role="tabpanel" :aria-labelledby="`inv-tab-${tab}`" :aria-busy="refreshing">
      <template v-if="tab === 'Assets'">
        <div v-if="!categories.length" class="panel">
          <EmptyState title="No asset categories yet" hint="Categories group your equipment (laptops, survey gear, vehicles). Add one to start registering assets.">
            <button class="btn-ghost btn-sm" @click="tab = 'Categories'">Manage categories</button>
          </EmptyState>
        </div>
        <template v-else>
          <LoadError v-if="assets.error.value" :message="assets.error.value" :busy="assets.loading.value" @retry="assets.load()" />
          <DataTable
            v-model:page="assets.page.value"
            v-model:search="assets.search.value"
            v-model:ordering="assets.ordering.value"
            :rows="assets.rows.value"
            :total="assets.total.value"
            :loading="assets.loading.value"
            :page-size="assets.pageSize"
            :columns="columns"
            :row-key="(a) => a.id"
            caption="Asset register"
            search-placeholder="Tag, name, serial, location, category…"
            empty-title="No assets in this view"
            empty-hint="Register equipment to begin tracking it, or change the status filter."
          >
            <template #toolbar>
              <label class="sr-only" for="inv-status">Asset status</label>
              <select id="inv-status" v-model="status" class="input w-auto capitalize">
                <option value="all">All statuses</option><option value="overdue">Overdue returns</option>
                <option v-for="s in STATUSES" :key="s" :value="s">{{ s }}</option>
              </select>
            </template>
            <template #cell-tag="{ row }"><button class="readout text-xs text-flag hover:underline" @click="detail=row">{{ row.tag }}</button></template>
            <template #cell-name="{ row }">
              <span class="flex items-center gap-3">
                <button v-if="row.photo_url" type="button" class="h-10 w-10 shrink-0 overflow-hidden rounded-md border border-ink/10" :aria-label="`View photo of ${row.name}`" @click="photoOf = row">
                  <img :src="row.photo_url" alt="" class="h-full w-full object-cover" loading="lazy" />
                </button>
                <span v-else class="grid h-10 w-10 shrink-0 place-items-center rounded-md border border-ink/15 text-ink/25" aria-hidden="true">
                  <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="9" cy="11" r="2" /><path d="m21 17-5-5-8 8" /></svg>
                </span>
                <span class="min-w-0">
                  <button class="text-left font-semibold text-flag hover:underline" @click="detail=row">{{ row.name }}</button>
                  <span class="block text-xs text-ink/65">{{ row.serial_number || 'No serial' }} · {{ row.location || 'No location' }}</span>
                </span>
              </span>
            </template>
            <template #cell-status="{ row }"><StatusPill :status="row.status" /></template>
            <template #cell-assigned_to="{ row }">
              <template v-if="row.assigned_to">
                <RouterLink :to="'/app/people/'+row.assigned_to.id" class="hover:underline">{{ row.assigned_to.name }}</RouterLink>
                <span
                  v-if="row.assigned_to.due_back"
                  class="block text-xs"
                  :class="row.assigned_to.due_back < today ? 'text-rust' : 'text-ink/65'"
                >{{ row.assigned_to.due_back < today ? 'Overdue · ' : 'Return by ' }}{{ row.assigned_to.due_back }}</span>
              </template>
              <span v-else class="text-ink/65">—</span>
            </template>
            <template #cell-actions="{ row }">
              <div class="flex justify-end gap-1.5">
                <button
                  v-if="row.status === 'available'"
                  class="btn-ink btn-sm"
                  :aria-label="'Assign asset ' + row.tag"
                  @click="assignment(row, 'assign')"
                >Assign</button>
                <button
                  v-if="row.assigned_to"
                  class="btn-ink btn-sm"
                  :aria-label="'Return asset ' + row.tag"
                  @click="assignment(row, 'return')"
                >Return</button>
                <button class="btn-ghost btn-sm" :aria-label="'Edit asset ' + row.tag" @click="edit(row)">Edit</button>
                <button class="btn-ghost btn-sm" :aria-label="'Assignment history for ' + row.tag" @click="showHistory(row)">History</button>
              </div>
            </template>
          </DataTable>
        </template>
      </template>
      <section v-else-if="tab === 'Assignments'">
        <LoadError v-if="history.error.value" :message="history.error.value" :busy="history.loading.value" @retry="history.load()" />
        <DataTable
          v-model:page="history.page.value"
          v-model:search="history.search.value"
          v-model:ordering="history.ordering.value"
          :rows="history.rows.value"
          :total="history.total.value"
          :loading="history.loading.value"
          :page-size="history.pageSize"
          :columns="historyColumns"
          :row-key="(a) => a.id"
          caption="Assignment history"
          search-placeholder="Asset tag, name, or staff member…"
          empty-title="No assignments recorded"
          empty-hint="Handovers and returns appear here once an asset is assigned."
        >
          <template v-if="historyAsset" #toolbar>
            <span class="inline-flex items-center gap-2 rounded-full border border-ink/15 px-3 py-1 text-sm">
              Only {{ historyAsset.tag }} · {{ historyAsset.name }}
              <button type="button" class="rounded text-ink/65 hover:text-ink" :aria-label="'Show all assets, not just ' + historyAsset.tag" @click="historyAsset = null"><svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg></button>
            </span>
          </template>
          <template #cell-asset_tag="{ row }">
            <span class="readout text-xs text-flag">{{ row.asset_tag }}</span>
            <p class="mt-1 text-xs text-ink/70">{{ row.asset_name }}</p>
          </template>
          <template #cell-assigned_at="{ row }">{{ timestamp(row.assigned_at) }}</template>
          <template #cell-due_back="{ row }">{{ row.due_back || 'Open-ended' }}</template>
          <template #cell-returned_at="{ row }">
            <template v-if="row.returned_at">{{ timestamp(row.returned_at) }}</template>
            <StatusPill v-else status="assigned" label="Still assigned" />
          </template>
          <template #cell-employee_name="{row}"><RouterLink class="text-flag hover:underline" :to="'/app/people/'+row.employee">{{row.employee_name}}</RouterLink></template>
          <template #cell-condition="{ row }">
            {{ row.return_condition || 'On loan' }}
            <p v-if="row.notes" class="mt-1 text-xs text-ink/70">Handover: {{ row.notes }}</p>
            <p v-if="row.return_note" class="mt-1 text-xs text-ink/70">Return: {{ row.return_note }}</p>
          </template>
        </DataTable>
      </section>
      <RequestsPanel v-else-if="tab === 'Requests'" @changed="load()" />
      <CategoriesPanel v-else :categories="categories" @changed="load()" />
    </div>
    <Modal :open="!!detail" :title="detail?.name || 'Asset'" @close="detail=null">
      <template v-if="detail">
        <img v-if="detail.photo_url" :src="detail.photo_url" :alt="detail.name" class="mb-4 max-h-60 w-full object-contain"/>
        <StatusPill :status="detail.status" />
        <dl class="my-4 grid grid-cols-2 gap-4 text-sm">
          <div v-for="(value,label) in {Tag:detail.tag,Category:detail.category_name,Serial:detail.serial_number,Location:detail.location,Purchased:detail.purchase_date,Cost:detail.purchase_cost?detail.currency+' '+detail.purchase_cost:null,'Due back':detail.assigned_to?.due_back}" :key="label">
            <dt class="text-ink/65">{{label}}</dt><dd class="wrap-anywhere">{{value||'—'}}</dd>
          </div>
          <div v-if="detail.assigned_to"><dt>Assigned to</dt><dd><RouterLink class="text-flag underline" :to="'/app/people/'+detail.assigned_to.id">{{detail.assigned_to.name}}</RouterLink></dd></div>
        </dl>
        <p class="mb-5 text-sm whitespace-pre-wrap wrap-anywhere">{{detail.notes}}</p>
        <div class="flex flex-wrap gap-2">
          <button class="btn-ghost" @click="showHistory(detail);detail=null">Assignment history</button>
          <button class="btn-ghost" @click="edit(detail);detail=null">Edit</button>
          <button v-if="detail.assigned_to || detail.status==='available'" class="btn-primary" @click="assignment(detail,detail.assigned_to?'return':'assign');detail=null">{{detail.assigned_to?'Return':'Assign'}}</button>
        </div>
      </template>
    </Modal>
    <AssetDialog
      :open="editor"
      :asset="selected"
      :categories="categories"
      @close="editor = false"
      @saved="load()"
    /><Modal :open="!!photoOf" :title="photoOf ? `${photoOf.tag} · ${photoOf.name}` : ''" width="max-w-3xl" @close="photoOf = null">
      <img v-if="photoOf?.photo_url" :src="photoOf.photo_url" :alt="`Photo of ${photoOf.name}`" class="mx-auto max-h-[70vh] rounded-lg object-contain" />
    </Modal><AssignmentDialog
      :asset="assignmentAsset"
      :staff="staff"
      :mode="assignmentMode"
      @close="assignmentAsset = null"
      @saved="load()"
    />
  </div>
</template>
