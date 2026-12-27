<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import axios from "axios";
import api from "@/api/api";
import { useAuth } from "@/stores/auth";
import { pageTitle } from "@/components/app/ui/crumb";
import PageHeader from "@/components/app/ui/PageHeader.vue";
import EmptyState from "@/components/app/ui/EmptyState.vue";
import MonthPicker from "@/components/app/attendance/MonthPicker.vue";
import PersonSheet from "@/components/app/attendance/PersonSheet.vue";
import MonthPay from "@/components/app/finance/MonthPay.vue";
import { errMsg, fmtDay, fmtMonth, thisMonth, type PersonMonthResponse } from "@/components/app/attendance/attendance";

/** /app/people/:id/attendance?month=YYYY-MM — one person's month: attendance day by day (HR edits it),
 *  the salary it gives, and the money paid against the payslip. */
const route = useRoute();
const router = useRouter();
const { hasRole } = useAuth();

const allowed = computed(() => hasRole("manager") || hasRole("finance"));
const showPay = computed(() => hasRole("finance"));
const id = computed(() => Number(route.params.id));
const month = computed({
  get: () => (/^\d{4}-\d{2}$/.test(String(route.query.month ?? "")) ? String(route.query.month) : thisMonth()),
  set: (m: string) => router.replace({ query: { ...route.query, month: m === thisMonth() ? undefined : m } }),
});

const data = ref<PersonMonthResponse | null>(null);
const loading = ref(true);
const error = ref("");
const notFound = ref(false);
const payKey = ref(0);

async function load() {
  if (!allowed.value || route.name !== "app-person-month") return;
  loading.value = true;
  error.value = "";
  notFound.value = false;
  try {
    data.value = (await api.get<PersonMonthResponse>("attendance/person/", { params: { user: id.value, month: month.value } })).data;
  } catch (e) {
    if (axios.isAxiosError(e) && e.response?.status === 404) notFound.value = true;
    else error.value = errMsg(e, "Couldn't load this month.");
    data.value = null;
  } finally {
    loading.value = false;
  }
}
watch([id, month, allowed], load, { immediate: true });

function changed() {
  load();
  payKey.value++; // attendance moved: the pay preview follows
}

watch(data, (d) => (pageTitle.value = d ? `${d.user.full_name} · ${fmtMonth(d.month)}` : ""));
</script>

<template>
  <div>
    <EmptyState v-if="!allowed" title="Not available" hint="Managers, HR and finance can open someone's monthly sheet." />
    <template v-else>
      <PageHeader
        :title="data?.user.full_name ?? (notFound ? 'Not found' : 'Loading…')"
        :description="data ? [data.user.designation, data.user.department?.name].filter(Boolean).join(' · ') || data.user.email : undefined"
      >
        <template #actions>
          <MonthPicker v-model="month" />
          <RouterLink :to="`/app/people/${id}`" class="btn-ghost btn-sm">Profile</RouterLink>
        </template>
      </PageHeader>

      <p v-if="data?.countdown?.kind === 'internship' && data.countdown.days !== null" class="-mt-2 mb-5 text-sm text-ink/70">
        <strong class="readout text-lg text-flag">{{ data.countdown.days }}</strong> internship {{ data.countdown.days === 1 ? "day" : "days" }} left, {{ data.countdown.done }} of {{ data.countdown.total }} worked<template v-if="data.countdown.date">. Ends about {{ fmtDay(data.countdown.date) }} if no day is missed</template>.
      </p>
      <EmptyState v-if="notFound" title="No one to show" hint="This person isn't on your team, or no longer works here." />
      <div v-else-if="error" class="panel flex items-center justify-between gap-3 border-rust/25 p-5" role="alert">
        <p class="text-sm text-ink/70">{{ error }}</p>
        <button type="button" class="btn-ghost btn-sm" @click="load">Retry</button>
      </div>
      <div v-else-if="loading && !data" class="space-y-2">
        <div v-for="i in 8" :key="i" class="h-9 animate-pulse rounded border border-ink/10 bg-panel/30" />
      </div>
      <div v-else-if="data" class="grid grid-cols-1 items-start gap-6" :class="showPay ? 'lg:grid-cols-[minmax(0,1fr)_22rem]' : ''">
        <PersonSheet class="min-w-0" :data="data" :loading="loading" @changed="changed" />
        <div v-if="showPay" class="lg:sticky lg:top-20">
          <MonthPay :employee="data.user.id" :name="data.user.full_name" :period="`${data.month}-01`" :refresh-key="payKey" />
        </div>
      </div>
    </template>
  </div>
</template>
