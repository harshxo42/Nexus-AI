/**
 * Safe clipboard helper for Nexus AI Chrome Extension Side Panel.
 * Uses navigator.clipboard.writeText when available and falls back to
 * a temporary selectable textarea + execCommand('copy') without requesting
 * clipboardRead permissions.
 */
export interface CopyResult {
  ok: boolean;
  error?: string;
}

export async function copyTextToClipboard(text: string): Promise<CopyResult> {
  if (!text) {
    return { ok: false, error: 'Nothing to copy.' };
  }

  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return { ok: true };
    }
  } catch {
    // Fall through to execCommand fallback
  }

  try {
    const textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.setAttribute('readonly', '');
    textarea.style.position = 'fixed';
    textarea.style.top = '-9999px';
    textarea.style.left = '-9999px';
    document.body.appendChild(textarea);
    textarea.select();
    textarea.setSelectionRange(0, text.length);
    const copied = document.execCommand('copy');
    document.body.removeChild(textarea);
    if (copied) {
      return { ok: true };
    }
    return { ok: false, error: 'Clipboard copy was blocked by the browser.' };
  } catch (err: any) {
    return { ok: false, error: err?.message || 'Unable to access clipboard.' };
  }
}
