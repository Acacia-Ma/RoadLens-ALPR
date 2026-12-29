import { shallowRef } from 'vue';

interface Question {
  title: string;
  message: string;
  action: string;
  tone?: 'danger' | 'privacy' | 'review';
  detail?: string;
}

// One active question. No queued action can outlive the page that requested it.
export const confirmation = shallowRef<Question | null>(null);
let resolvePending: ((answer: boolean) => void) | undefined;

export function ask(question: Question) {
  if (confirmation.value) return Promise.resolve(false);
  return new Promise<boolean>((resolve) => {
    resolvePending = resolve;
    confirmation.value = question;
  });
}

export function answer(approved: boolean) {
  const finish = resolvePending;
  if (!finish) return;
  resolvePending = undefined;
  confirmation.value = null;
  finish(approved);
}
