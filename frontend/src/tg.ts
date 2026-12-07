// Thin wrapper around window.Telegram.WebApp
declare global {
  interface Window {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    Telegram?: { WebApp: any };
  }
}

export const wa = window.Telegram?.WebApp;
export const initData: string = wa?.initData ?? '';

export function initTelegram() {
  const dark = (wa?.colorScheme ?? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')) === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  try {
    wa?.ready();
    wa?.expand();
    wa?.disableVerticalSwipes?.();
    wa?.setHeaderColor?.(dark ? '#12111B' : '#F6F5FB');
    wa?.setBackgroundColor?.(dark ? '#12111B' : '#F6F5FB');
  } catch {
    /* running outside Telegram */
  }
}

export const haptic = {
  ok: () => wa?.HapticFeedback?.notificationOccurred('success'),
  err: () => wa?.HapticFeedback?.notificationOccurred('error'),
  tap: () => wa?.HapticFeedback?.impactOccurred('light'),
};

export function openInvoice(link: string): Promise<string> {
  return new Promise((resolve) => {
    if (!wa?.openInvoice) return resolve('failed');
    wa.openInvoice(link, (status: string) => resolve(status));
  });
}

export function confirmDialog(message: string): Promise<boolean> {
  return new Promise((resolve) => {
    if (wa?.showConfirm) wa.showConfirm(message, (ok: boolean) => resolve(ok));
    else resolve(window.confirm(message));
  });
}
