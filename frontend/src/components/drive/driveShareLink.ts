export interface PublicDriveShareUrlOptions {
  origin: string;
  token: string;
  fileId?: number | null;
  subId?: number | null;
}

/**
 * Parse positive integer `file` query param from a URL search string.
 * Returns null if missing, non-numeric, non-integer, <= 0, or unsafe integer.
 */
export function parseShareFileId(search: string): number | null {
  if (!search) return null;
  const params = new URLSearchParams(search);
  const raw = params.get("file");
  if (!raw || !/^\d+$/.test(raw.trim())) return null;
  const parsed = Number(raw.trim());
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
}

/**
 * Build a canonical public KSP Drive share URL using the caller's origin.
 * Never hardcodes a domain. Preserves `sub` for subfolder context and sets `file`
 * only for per-file deep links.
 */
export function buildPublicDriveShareUrl({
  origin,
  token,
  fileId = null,
  subId = null,
}: PublicDriveShareUrlOptions): string {
  const cleanOrigin = origin.replace(/\/+$/, "");
  const pathname = `/d/${encodeURIComponent(token)}`;
  const params = new URLSearchParams();
  if (typeof subId === "number" && Number.isSafeInteger(subId) && subId > 0) {
    params.set("sub", String(subId));
  }
  if (typeof fileId === "number" && Number.isSafeInteger(fileId) && fileId > 0) {
    params.set("file", String(fileId));
  }
  const qs = params.toString();
  return `${cleanOrigin}${pathname}${qs ? `?${qs}` : ""}`;
}

/**
 * Return a relative path+query+hash string derived from `href` with `?file=`
 * set (positive safe int) or removed (null), preserving all other query params.
 */
export function buildUrlWithFileParam(href: string, fileId: number | null): string {
  const url = new URL(href);
  if (typeof fileId === "number" && Number.isSafeInteger(fileId) && fileId > 0) {
    url.searchParams.set("file", String(fileId));
  } else {
    url.searchParams.delete("file");
  }
  const nextSearch = url.searchParams.toString();
  return `${url.pathname}${nextSearch ? `?${nextSearch}` : ""}${url.hash}`;
}

/**
 * Sync `?file=<id>` on the current URL via history.replaceState without
 * creating extra back-stack entries or discarding existing params/hash.
 */
export function syncFileQueryParam(fileId: number | null): void {
  if (typeof window === "undefined") return;
  const nextUrl = buildUrlWithFileParam(window.location.href, fileId);
  const currentUrl = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  if (currentUrl !== nextUrl) {
    window.history.replaceState(window.history.state, "", nextUrl);
  }
}

export interface DeepLinkStateInput {
  hasData: boolean;
  loading: boolean;
  modeReady: boolean;
  displayMode: "album" | "files";
  currentSubId: number | null;
  rootFolderId: number | null;
  pendingSubId: number | null;
  waitingSubId: number | null;
  pendingFileId: number | null;
  currentItemIds: number[];
  albumReady: boolean;
  albumError: boolean;
  albumItemIds: number[];
}

export type DeepLinkAction =
  | { type: "wait" }
  | { type: "open_sub"; subId: number }
  | { type: "open_file"; fileId: number; source: "current" | "album" }
  | { type: "clear_invalid_file" };

/**
 * Pure deterministic resolver for `/d/<token>?sub=<id>&file=<id>` deep-links.
 * Guarantees `?file=` is NEVER wiped before mode initialization, subfolder load,
 * or Album payload fetch have settled.
 */
export function resolveDeepLinkStep(state: DeepLinkStateInput): DeepLinkAction {
  if (!state.hasData || state.loading || !state.modeReady) {
    return { type: "wait" };
  }

  if (
    state.pendingSubId != null &&
    state.pendingSubId !== state.currentSubId &&
    state.pendingSubId !== state.rootFolderId
  ) {
    return { type: "open_sub", subId: state.pendingSubId };
  }

  if (state.waitingSubId != null) {
    return { type: "wait" };
  }

  if (state.pendingFileId == null) {
    return { type: "wait" };
  }

  if (state.currentItemIds.includes(state.pendingFileId)) {
    return { type: "open_file", fileId: state.pendingFileId, source: "current" };
  }

  if (state.displayMode === "album") {
    if (!state.albumReady && !state.albumError) {
      return { type: "wait" };
    }
    if (state.albumReady && state.albumItemIds.includes(state.pendingFileId)) {
      return { type: "open_file", fileId: state.pendingFileId, source: "album" };
    }
  }

  return { type: "clear_invalid_file" };
}

export function canUseWebShare(): boolean {
  return typeof navigator !== "undefined" && typeof navigator.share === "function";
}

/**
 * Copy a URL to the clipboard with a reliable hidden-textarea fallback
 * for iOS Safari / Telegram in-app browsers where navigator.clipboard may reject.
 */
export async function copyShareUrlToClipboard(url: string): Promise<boolean> {
  if (!url) return false;
  if (
    typeof navigator !== "undefined" &&
    navigator.clipboard &&
    typeof navigator.clipboard.writeText === "function"
  ) {
    try {
      await navigator.clipboard.writeText(url);
      return true;
    } catch {
      // Fall through to legacy textarea copy fallback
    }
  }
  if (typeof document === "undefined" || !document.body) return false;
  const ta = document.createElement("textarea");
  ta.value = url;
  ta.setAttribute("readonly", "");
  ta.setAttribute("aria-hidden", "true");
  ta.style.position = "fixed";
  ta.style.top = "0";
  ta.style.left = "-9999px";
  ta.style.opacity = "0";
  ta.style.fontSize = "16px";
  document.body.appendChild(ta);
  try {
    ta.focus({ preventScroll: true });
    ta.select();
    ta.setSelectionRange(0, url.length);
    return Boolean(document.execCommand("copy"));
  } catch {
    return false;
  } finally {
    document.body.removeChild(ta);
  }
}

export type NativeShareResult = "shared" | "aborted" | "unsupported" | "failed";

export async function nativeShareUrl(opts: {
  title: string;
  text?: string;
  url: string;
}): Promise<NativeShareResult> {
  if (!canUseWebShare()) return "unsupported";
  try {
    const payload: ShareData = { title: opts.title, url: opts.url };
    if (opts.text) payload.text = opts.text;
    await navigator.share(payload);
    return "shared";
  } catch (err) {
    if ((err as DOMException)?.name === "AbortError") {
      return "aborted";
    }
    return "failed";
  }
}
