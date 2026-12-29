// Loaded once per tab, only for English. The reporting service reads the
// same catalog from disk so labels agree across HTML, CSV, and the UI.
let messages: Readonly<Record<string, string>> | undefined;

export async function loadEnglish() {
  messages ??= (await import('../../../locales/en.json')).default;
}

export function translate(source: string): string {
  return messages && Object.hasOwn(messages, source) ? messages[source] : source;
}
