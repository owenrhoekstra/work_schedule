import { computed, type Ref, reactive, ref, watch } from "vue";
import { useFormErrors } from "@/composables/Login/useFormErrors";
import { apiMessage, fieldErrorsFromApi } from "@/composables/Settings/apiErrors";
import { ApiError } from "@/composables/useApi";

interface Options<S extends object, K extends keyof S & string> {
  /** Server value (usually a useQuery `data` ref). */
  source: Ref<S | undefined>;
  /** The editable subset of S. Anything else (id, counts...) is never sent. */
  fields: readonly K[];
  /** Resolve on success; throw (ApiError) on failure. */
  save: (changes: Partial<Pick<S, K>>, all: Pick<S, K>) => Promise<unknown>;
}

export function useSettingsForm<S extends object, K extends keyof S & string>(opts: Options<S, K>) {
  const { source, fields, save } = opts;

  const values = reactive({} as Record<string, unknown>) as unknown as Pick<S, K>;
  // Baseline = the last server snapshot we synced from. Dirty compares
  // against this, not against source.value, so a background refetch
  // updating source doesn't make a clean form look dirty (which would
  // suppress the reset() that would pick up the new server value).
  const baseline = ref<S | null>(null);
  const { formError, fieldErrors, clearAll, setFieldError, focusField } = useFormErrors<K>(fields);
  const saving = ref(false);
  const saved = ref(false);

  const isDirty = computed(
    () => !!baseline.value && fields.some((f) => values[f] !== (baseline.value as S)[f]),
  );

  function reset() {
    const src = source.value;
    if (!src) return;
    for (const f of fields) values[f] = src[f];
    baseline.value = { ...src };
    clearAll();
    saved.value = false;
  }

  // Sync from the server, but never clobber edits in progress. The
  // first load always syncs (baseline starts null).
  let initialised = false;
  watch(
    source,
    (src) => {
      if (!src) return;
      if (!initialised || !isDirty.value) {
        reset();
        initialised = true;
      }
    },
    { immediate: true },
  );

  watch(isDirty, (dirty) => {
    if (dirty) saved.value = false;
  });

  async function submit() {
    clearAll();
    saved.value = false;
    saving.value = true;
    try {
      const all = { ...values } as Pick<S, K>;
      const base = baseline.value as S | null;
      const changes: Partial<Pick<S, K>> = {};
      for (const f of fields) {
        if (!base || all[f] !== base[f]) changes[f] = all[f];
      }
      await save(changes, all);
      reset(); // pick up server normalisation (trimmed name...)
      saved.value = true;
    } catch (e) {
      let first: K | null = null;
      if (e instanceof ApiError && e.status === 422) {
        for (const [field, msg] of fieldErrorsFromApi(e.data)) {
          if ((fields as readonly string[]).includes(field)) {
            setFieldError(field as K, msg);
            first ??= field as K;
          }
        }
      }
      if (first) focusField(first);
      else formError.value = apiMessage(e);
    } finally {
      saving.value = false;
    }
  }

  return {
    values,
    isDirty,
    saving,
    saved,
    submit,
    reset,
    formError,
    fieldErrors,
  };
}
