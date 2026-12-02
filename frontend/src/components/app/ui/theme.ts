import { computed, ref } from "vue";

export type ThemeMode = "light" | "dark" | "system";
const KEY = "thimi.theme";
const TEMPLATE_KEY = "thimi.template";

/** Theme templates: each recolours the whole workspace through the colour tokens in Tailwind.css
 *  (`html[data-app-theme=…]`). Most follow light/dark mode; a few are always one or the other. */
export const TEMPLATES = [
  { id: "ledger", name: "Field ledger", hint: "Warm paper and survey ink. The original.", swatch: ["#f4efe6", "#1a1a1a", "#aa4825", "#7a6a52"] },
  { id: "glacier", name: "Glacier", hint: "Cool Himalayan blues and slate.", swatch: ["#eef2f5", "#16202a", "#1f6f9f", "#4a6378"] },
  { id: "rhododendron", name: "Rhododendron", hint: "Soft rose with a deep crimson accent.", swatch: ["#f8eff0", "#241417", "#b8264a", "#7d5560"] },
  { id: "terai", name: "Terai", hint: "Fresh field greens.", swatch: ["#eef2e8", "#162016", "#2f7d3a", "#5c6f4a"] },
  { id: "midnight", name: "Midnight", hint: "Deep navy, always dark.", swatch: ["#0f1420", "#e3e8f2", "#4a7fe0", "#9fb0cc"], forced: "dark" },
  { id: "contrast", name: "High contrast", hint: "Black on white for maximum legibility.", swatch: ["#ffffff", "#000000", "#b00020", "#333333"], forced: "light" },
] as const;
export type TemplateId = (typeof TEMPLATES)[number]["id"];
const IDS = TEMPLATES.map((t) => t.id) as readonly string[];

function read(): ThemeMode {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}
function readTemplate(): TemplateId {
  try {
    const v = localStorage.getItem(TEMPLATE_KEY);
    return (v && IDS.includes(v) ? v : "ledger") as TemplateId;
  } catch {
    return "ledger";
  }
}

const mode = ref<ThemeMode>(read());
const template = ref<TemplateId>(readTemplate());
const media = typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
const systemDark = ref(!!media?.matches);
media?.addEventListener?.("change", (e) => (systemDark.value = e.matches));

const forced = computed(() => (TEMPLATES.find((t) => t.id === template.value) as { forced?: "dark" | "light" } | undefined)?.forced);
const isDark = computed(() =>
  forced.value ? forced.value === "dark" : mode.value === "system" ? systemDark.value : mode.value === "dark",
);

/** Workspace theme: a template plus light/dark mode. Remembered per browser and synced to the account. */
export function useTheme() {
  function setMode(m: ThemeMode) {
    mode.value = m;
    try {
      if (m === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, m);
    } catch {
      /* private mode: theme just isn't remembered */
    }
  }
  function setTemplate(t: string) {
    if (!IDS.includes(t)) return;
    template.value = t as TemplateId;
    try {
      localStorage.setItem(TEMPLATE_KEY, t);
    } catch {
      /* not remembered on this device */
    }
  }
  const toggle = () => setMode(isDark.value ? "light" : "dark");
  return { mode, template, forced, isDark, setMode, setTemplate, toggle };
}
