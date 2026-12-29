// Browser storage may be unavailable in a restricted or private window.
// Cosmetic preferences still work for this session. An explicit preset save
// is handled separately, since users must know if it cannot be persisted.
export function readPreference(key: string) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function savePreference(key: string, value?: string) {
  try {
    if (value === undefined) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Keep the in-memory selection.
  }
}
