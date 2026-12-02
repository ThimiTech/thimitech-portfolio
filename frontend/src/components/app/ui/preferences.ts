import api from "@/api/api";
import { useAuth, type Preferences } from "@/stores/auth";

/** Save some of my UI preferences (the server merges keys) and keep the signed-in user in step. */
export async function savePreferences(patch: Preferences) {
  const { user } = useAuth();
  if (user.value) user.value.preferences = { ...(user.value.preferences ?? {}), ...patch };
  const { data } = await api.patch<{ preferences: Preferences }>("me/", { preferences: patch });
  if (user.value) user.value.preferences = data.preferences;
  return data.preferences;
}
