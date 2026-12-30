import { useCallback, useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import {
  api,
  DriveApiError,
  type DriveAlbumMediaItem,
  type DriveItem,
  type DrivePublicAlbumResponse,
  type DrivePublicLockedResponse,
  type DrivePublicUnlockedResponse,
} from "../api";
import { DrivePreviewModal } from "../components/drive/DrivePreviewModal";
import {
  MediaLightbox,
  type MediaLightboxCaptionMeta,
} from "../components/drive/MediaLightbox";
import {
  PublicAlbumView,
  type AlbumSubTab,
} from "../components/drive/PublicAlbumView";
import {
  classifyDriveItem,
  firePublicDriveTelemetry,
  formatBytes,
  formatDate,
  formatDateTime,
  getDriveItemBadge,
  getDriveItemIcon,
  isItemSignedPdf,
  parseAlbumDayFolderName,
  shouldDefaultToAlbumMode,
} from "../components/drive/driveUtils";
import {
  buildPublicDriveShareUrl,
  canUseWebShare,
  copyShareUrlToClipboard,
  nativeShareUrl,
  parseShareFileId,
  resolveDeepLinkStep,
  syncFileQueryParam,
} from "../components/drive/driveShareLink";
import {
  AppButton,
  AppIcon,
  DataView,
  EmptyState,
  FilterBar,
  FormField,
  InlineAlert,
  MobileCard,
  MobileCardActions,
  MobileCardGrid,
  MobileCardHeader,
  MobileCardRow,
  PageHeader,
  PageShell,
  SectionCard,
  SkeletonBlock,
  StatusBadge,
  useToast,
} from "../components/ui";

type PublicFilter = "all" | "signed_pdf" | "image" | "video" | "other";
type DisplayMode = "album" | "files";

interface LightboxSession {
  items: DriveItem[];
  index: number;
}

function parseIntParam(raw: string | null): number | null {
  if (!raw) return null;
  const n = Number(raw);
  return Number.isInteger(n) && n > 0 ? n : null;
}

export function PublicDrive({ token }: { token: string }) {
  const toast = useToast();
  const pinInputId = useId();
  const telemetryFiredRef = useRef<string>("");
  const latestNonceRef = useRef<string>("");

  const [loading, setLoading] = useState(true);
  const [fatalErr, setFatalErr] = useState<{ status: number; message: string } | null>(null);
  const [lockedData, setLockedData] = useState<DrivePublicLockedResponse | null>(null);
  const [data, setData] = useState<DrivePublicUnlockedResponse | null>(null);
  const [currentSubId, setCurrentSubId] = useState<number | null>(null);
  const [logoBroken, setLogoBroken] = useState(false);

  // Album mode state
  const [displayMode, setDisplayMode] = useState<DisplayMode>("files");
  const modeInitializedRef = useRef<string>("");
  const [modeReadyToken, setModeReadyToken] = useState<string>("");
  const [albumData, setAlbumData] = useState<DrivePublicAlbumResponse | null>(null);
  const [albumLoading, setAlbumLoading] = useState(false);
  const [albumError, setAlbumError] = useState("");
  const [albumSubTab, setAlbumSubTab] = useState<AlbumSubTab>(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    return t === "albums" ? "albums" : "timeline";
  });
  const [selectedMonthId, setSelectedMonthId] = useState<number | null>(() =>
    parseIntParam(new URLSearchParams(window.location.search).get("m")),
  );
  const [selectedDayId, setSelectedDayId] = useState<number | null>(() =>
    parseIntParam(new URLSearchParams(window.location.search).get("d")),
  );

  // Passcode gate state
  const [passcode, setPasscode] = useState("");
  const [unlocking, setUnlocking] = useState(false);
  const [pinError, setPinError] = useState("");
  const [remainingAttempts, setRemainingAttempts] = useState<number | null>(null);

  // Classic Explorer UI state
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<PublicFilter>("all");
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [previewItem, setPreviewItem] = useState<DriveItem | null>(null);
  const [lightbox, setLightbox] = useState<LightboxSession | null>(null);

  // Share / copy-link visual feedback + deep-link auto-open refs
  const pendingFileIdRef = useRef<number | null>(
    typeof window !== "undefined" ? parseShareFileId(window.location.search) : null,
  );
  const pendingSubIdRef = useRef<number | null>(
    typeof window !== "undefined"
      ? parseIntParam(new URLSearchParams(window.location.search).get("sub"))
      : null,
  );
  const waitingSubIdRef = useRef<number | null>(null);
  const [copiedFolder, setCopiedFolder] = useState(false);
  const [sharingFolder, setSharingFolder] = useState(false);
  const [copiedItemId, setCopiedItemId] = useState<number | null>(null);
  const copyFolderTimerRef = useRef<number | null>(null);
  const copyItemTimerRef = useRef<number | null>(null);
  const webShareSupported = canUseWebShare();

  useEffect(() => {
    return () => {
      if (copyFolderTimerRef.current != null) window.clearTimeout(copyFolderTimerRef.current);
      if (copyItemTimerRef.current != null) window.clearTimeout(copyItemTimerRef.current);
    };
  }, []);

  const pushUrlParams = useCallback((mutate: (p: URLSearchParams) => void) => {
    const url = new URL(window.location.href);
    if (url.searchParams.get("view") == null) {
      // keep existing query params clean
    }
    mutate(url.searchParams);
    const nextSearch = url.searchParams.toString();
    const nextUrl = `${url.pathname}${nextSearch ? `?${nextSearch}` : ""}${url.hash}`;
    if (`${window.location.pathname}${window.location.search}${window.location.hash}` !== nextUrl) {
      window.history.pushState(window.history.state, "", nextUrl);
    }
  }, []);

  const loadRoot = useCallback(async () => {
    setLoading(true);
    setFatalErr(null);
    try {
      const res = await api.publicDriveGet(token);
      if (res.locked) {
        setLockedData(res);
        setData(null);
        setAlbumData(null);
      } else {
        setLockedData(null);
        setData(res);
        setCurrentSubId(null);
        if (res.telemetry_nonce) {
          latestNonceRef.current = res.telemetry_nonce;
        }
      }
    } catch (ex) {
      const err = ex as DriveApiError | Error;
      const status = err instanceof DriveApiError ? err.status : 500;
      setFatalErr({
        status,
        message:
          status === 410
            ? "Liên kết chia sẻ đã hết hạn hoặc đã được thu hồi."
            : status === 404
              ? "Không tìm thấy bộ hồ sơ tương ứng với đường dẫn này."
              : err.message || "Không thể tải dữ liệu bộ hồ sơ.",
      });
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    modeInitializedRef.current = "";
    setModeReadyToken("");
    pendingFileIdRef.current =
      typeof window !== "undefined" ? parseShareFileId(window.location.search) : null;
    pendingSubIdRef.current =
      typeof window !== "undefined"
        ? parseIntParam(new URLSearchParams(window.location.search).get("sub"))
        : null;
    waitingSubIdRef.current = null;
    setAlbumData(null);
    void loadRoot();
  }, [loadRoot]);

  // Dynamic browser page title
  useEffect(() => {
    const prevTitle = document.title;
    const activeTitle =
      data?.root_folder?.name || data?.folder.name || lockedData?.folder_name || "";
    if (activeTitle) document.title = activeTitle;
    return () => {
      document.title = prevTitle;
    };
  }, [data?.root_folder?.name, data?.folder.name, lockedData?.folder_name]);

  // Initialize Album vs Files default mode once unlocked data arrives
  useEffect(() => {
    if (!data || modeInitializedRef.current === token) return;
    modeInitializedRef.current = token;
    const rootStats = data.root_folder?.stats ?? data.stats;
    const rootMeta = data.root_folder?.cover_meta ?? data.folder.cover_meta;
    const urlView = new URLSearchParams(window.location.search).get("view");
    let chosen: DisplayMode;
    if (pendingSubIdRef.current != null) {
      chosen = "files";
    } else if (urlView === "album" || urlView === "files") {
      chosen = urlView;
    } else {
      const saved = window.sessionStorage.getItem(`ksp_drive_view_${token}`);
      if (saved === "album" || saved === "files") {
        chosen = saved;
      } else {
        chosen = shouldDefaultToAlbumMode(rootStats, rootMeta) ? "album" : "files";
      }
    }
    if ((rootStats?.images ?? 0) === 0) chosen = "files";
    setDisplayMode(chosen);
    setModeReadyToken(token);
  }, [data, token]);

  // Fetch /album payload lazily when Album mode is active
  const loadAlbum = useCallback(async () => {
    setAlbumLoading(true);
    setAlbumError("");
    try {
      const res = await api.publicDriveAlbum(token);
      setAlbumData(res);
    } catch (ex) {
      const err = ex as DriveApiError | Error;
      if (err instanceof DriveApiError && err.status === 401) {
        await loadRoot();
        return;
      }
      setAlbumError(err.message || "Không thể tải danh sách ảnh album.");
    } finally {
      setAlbumLoading(false);
    }
  }, [token, loadRoot]);

  useEffect(() => {
    if (!data || displayMode !== "album" || albumData || albumLoading) return;
    void loadAlbum();
  }, [data, displayMode, albumData, albumLoading, loadAlbum]);

  // Fire silent GeoIP telemetry once per session after unlocking
  useEffect(() => {
    if (!data || !data.telemetry_nonce) return;
    if (telemetryFiredRef.current === token) return;
    telemetryFiredRef.current = token;
    void firePublicDriveTelemetry(token, data.telemetry_nonce, "folder_open").then((nextNonce) => {
      if (nextNonce) latestNonceRef.current = nextNonce;
    });
  }, [data, token]);

  const openSubfolder = useCallback(
    async (subId: number | null, syncHistory = true) => {
      if (syncHistory) {
        pushUrlParams((p) => {
          p.set("view", "files");
          if (subId != null) p.set("sub", String(subId));
          else p.delete("sub");
          p.delete("file");
          p.delete("tab");
          p.delete("m");
          p.delete("d");
        });
      }
      if (subId == null) {
        await loadRoot();
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }
      setLoading(true);
      setFatalErr(null);
      try {
        const res = await api.publicDriveSubfolder(token, subId);
        setData(res);
        setCurrentSubId(subId);
        setSearch("");
        setTypeFilter("all");
        if (res.telemetry_nonce) latestNonceRef.current = res.telemetry_nonce;
        window.scrollTo({ top: 0, behavior: "smooth" });
      } catch (ex) {
        const err = ex as DriveApiError | Error;
        if (err instanceof DriveApiError && err.status === 401) {
          await loadRoot();
          return;
        }
        toast.error(err.message || "Không thể mở thư mục con.");
      } finally {
        if (waitingSubIdRef.current === subId) {
          waitingSubIdRef.current = null;
        }
        setLoading(false);
      }
    },
    [loadRoot, pushUrlParams, toast, token],
  );

  // Sync browser Back/Forward with album tabs, month/day drilldown & classic subfolders
  useEffect(() => {
    const onPopState = (ev: PopStateEvent) => {
      if (ev.state?.kspLightbox) return;
      const params = new URLSearchParams(window.location.search);
      const v = params.get("view");
      if (v === "album" || v === "files") setDisplayMode(v);
      setAlbumSubTab(params.get("tab") === "albums" ? "albums" : "timeline");
      setSelectedMonthId(parseIntParam(params.get("m")));
      setSelectedDayId(parseIntParam(params.get("d")));
      const subParam = parseIntParam(params.get("sub"));
      if (v === "files" && subParam !== currentSubId) {
        void openSubfolder(subParam, false);
      }
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [currentSubId, openSubfolder]);

  function switchDisplayMode(next: DisplayMode) {
    setDisplayMode(next);
    window.sessionStorage.setItem(`ksp_drive_view_${token}`, next);
    pushUrlParams((p) => {
      p.set("view", next);
      if (next === "album") {
        p.delete("sub");
      } else {
        p.delete("tab");
        p.delete("m");
        p.delete("d");
      }
    });
  }

  function handleChangeAlbumSubTab(nextTab: AlbumSubTab) {
    setAlbumSubTab(nextTab);
    if (nextTab === "timeline") {
      setSelectedDayId(null);
    }
    pushUrlParams((p) => {
      p.set("view", "album");
      p.set("tab", nextTab);
      if (nextTab === "timeline") p.delete("d");
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleSelectMonth(monthId: number | null) {
    setSelectedMonthId(monthId);
    setSelectedDayId(null);
    pushUrlParams((p) => {
      p.set("view", "album");
      p.set("tab", albumSubTab);
      if (monthId != null) p.set("m", String(monthId));
      else p.delete("m");
      p.delete("d");
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleSelectDay(dayId: number | null) {
    setSelectedDayId(dayId);
    pushUrlParams((p) => {
      p.set("view", "album");
      p.set("tab", "albums");
      if (selectedMonthId != null) p.set("m", String(selectedMonthId));
      if (dayId != null) p.set("d", String(dayId));
      else p.delete("d");
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function handleUnlock(e: FormEvent) {
    e.preventDefault();
    if (!passcode.trim()) {
      setPinError("Vui lòng nhập mã PIN để mở bộ hồ sơ.");
      return;
    }
    setUnlocking(true);
    setPinError("");
    try {
      await api.publicDriveUnlock(token, passcode.trim());
      setPasscode("");
      setRemainingAttempts(null);
      await loadRoot();
    } catch (ex) {
      const err = ex as DriveApiError | Error;
      if (err instanceof DriveApiError) {
        if (typeof err.remainingAttempts === "number") {
          setRemainingAttempts(err.remainingAttempts);
        }
        if (err.status === 429) {
          const mins = err.retryAfterSeconds
            ? Math.max(1, Math.ceil(err.retryAfterSeconds / 60))
            : 15;
          setPinError(
            `Bạn đã nhập sai mã PIN quá số lần cho phép. Vui lòng thử lại sau khoảng ${mins} phút.`,
          );
        } else {
          setPinError(err.message || "Mã PIN không chính xác.");
        }
      } else {
        setPinError(err.message || "Không thể xác thực mã PIN.");
      }
    } finally {
      setUnlocking(false);
    }
  }

  const rootFolder = data?.root_folder ?? data?.folder ?? null;
  const rootStats = rootFolder?.stats ?? data?.stats;
  const canDownload = data ? data.share.permission !== "view_only" : false;
  const canZip = Boolean(data && canDownload && data.share.allow_zip_download);
  const canUseAlbumMode = Boolean(data && (rootStats?.images ?? 0) > 0);
  const isAlbumContext = Boolean(canUseAlbumMode && (rootStats?.signed_pdfs ?? 0) === 0);
  const logoSrc = data?.branding?.logo_url || lockedData?.branding?.logo_url || "/api/logo";
  const rootFolderId = data?.breadcrumbs?.[0]?.id ?? rootFolder?.id ?? null;
  const activeShareSubId =
    currentSubId != null && currentSubId !== rootFolderId ? currentSubId : null;

  const getFolderShareUrl = useCallback(
    () =>
      buildPublicDriveShareUrl({
        origin: window.location.origin,
        token,
        subId: displayMode === "files" ? activeShareSubId : null,
      }),
    [token, displayMode, activeShareSubId],
  );

  const getFileShareUrl = useCallback(
    (fileId: number) =>
      buildPublicDriveShareUrl({
        origin: window.location.origin,
        token,
        fileId,
        subId: displayMode === "files" ? activeShareSubId : null,
      }),
    [token, displayMode, activeShareSubId],
  );

  const handleCopyFolderLink = useCallback(async () => {
    const ok = await copyShareUrlToClipboard(getFolderShareUrl());
    if (ok) {
      setCopiedFolder(true);
      toast.success("Đã sao chép link thư mục.");
      if (copyFolderTimerRef.current != null) window.clearTimeout(copyFolderTimerRef.current);
      copyFolderTimerRef.current = window.setTimeout(() => {
        setCopiedFolder(false);
        copyFolderTimerRef.current = null;
      }, 2200);
    } else {
      toast.error("Không thể sao chép liên kết. Vui lòng thử lại.");
    }
  }, [getFolderShareUrl, toast]);

  const handleShareFolder = useCallback(async () => {
    if (sharingFolder) return;
    setSharingFolder(true);
    try {
      const outcome = await nativeShareUrl({
        title: data?.folder.name || rootFolder?.name || "Hồ sơ KSP Drive",
        url: getFolderShareUrl(),
      });
      if (outcome === "failed" || outcome === "unsupported") {
        await handleCopyFolderLink();
      }
    } finally {
      setSharingFolder(false);
    }
  }, [data?.folder.name, getFolderShareUrl, handleCopyFolderLink, rootFolder?.name, sharingFolder]);

  const handleCopyFileLink = useCallback(
    async (item: DriveItem) => {
      const ok = await copyShareUrlToClipboard(getFileShareUrl(item.id));
      if (ok) {
        setCopiedItemId(item.id);
        toast.success("Đã sao chép link tệp.");
        if (copyItemTimerRef.current != null) window.clearTimeout(copyItemTimerRef.current);
        copyItemTimerRef.current = window.setTimeout(() => {
          setCopiedItemId((cur) => (cur === item.id ? null : cur));
          copyItemTimerRef.current = null;
        }, 2200);
      } else {
        toast.error("Không thể sao chép liên kết. Vui lòng thử lại.");
      }
    },
    [getFileShareUrl, toast],
  );

  const filteredItems = useMemo(() => {
    const list = data?.items || [];
    const q = search.trim().toLowerCase();
    return list.filter((item) => {
      if (q) {
        const hay = `${item.display_name} ${item.original_filename} ${item.note || ""} ${item.signer_name || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (typeFilter === "signed_pdf") return isItemSignedPdf(item);
      if (typeFilter === "image") return classifyDriveItem(item) === "image";
      if (typeFilter === "video") return classifyDriveItem(item) === "video";
      if (typeFilter === "other") {
        const c = classifyDriveItem(item);
        return c === "office" || c === "other" || (c === "pdf" && !isItemSignedPdf(item));
      }
      return true;
    });
  }, [data?.items, search, typeFilter]);

  const imageItems = useMemo(
    () => filteredItems.filter((it) => classifyDriveItem(it) === "image"),
    [filteredItems],
  );
  const reportItem = useMemo(
    () => (data?.items || []).find((it) => (it.file_ext || "").toLowerCase() === ".md"),
    [data?.items],
  );

  const openItem = useCallback(
    (item: DriveItem, allImgs?: DriveItem[]) => {
      if (classifyDriveItem(item) === "image") {
        const scope = allImgs ?? imageItems;
        const idx = scope.findIndex((img) => img.id === item.id);
        if (idx >= 0) {
          // MediaLightbox owns Entry #0 clean + Entry #1 pushState(?file=) via syncFileQuery
          setLightbox({ items: scope, index: idx });
          return;
        }
      }
      syncFileQueryParam(item.id);
      setPreviewItem(item);
    },
    [imageItems],
  );

  const closePreview = useCallback(() => {
    setPreviewItem(null);
    syncFileQueryParam(null);
  }, []);

  const closeLightbox = useCallback(() => {
    setLightbox(null);
    if (!window.history.state?.kspLightbox) {
      syncFileQueryParam(null);
    }
  }, []);

  // Unified deterministic deep-link resolver for `?sub=<id>` and `?file=<id>`.
  // Waits until mode initialization (`modeReadyToken === token`), subfolder fetch,
  // and Album payload fetch have settled before opening or clearing `?file=`.
  useEffect(() => {
    const action = resolveDeepLinkStep({
      hasData: Boolean(data),
      loading,
      modeReady: modeReadyToken === token,
      displayMode,
      currentSubId,
      rootFolderId,
      pendingSubId: pendingSubIdRef.current,
      waitingSubId: waitingSubIdRef.current,
      pendingFileId: pendingFileIdRef.current,
      currentItemIds: (data?.items || []).map((it) => it.id),
      albumReady: Boolean(albumData && !albumLoading),
      albumError: Boolean(albumError),
      albumItemIds: (albumData?.media || []).map((it) => it.id),
    });

    if (action.type === "wait") return;

    if (
      pendingSubIdRef.current != null &&
      (pendingSubIdRef.current === currentSubId || pendingSubIdRef.current === rootFolderId)
    ) {
      pendingSubIdRef.current = null;
    }

    if (action.type === "open_sub") {
      pendingSubIdRef.current = null;
      waitingSubIdRef.current = action.subId;
      setDisplayMode("files");
      void openSubfolder(action.subId, false);
      return;
    }

    if (action.type === "open_file") {
      pendingFileIdRef.current = null;
      if (action.source === "current" && data) {
        const hit = data.items.find((it) => it.id === action.fileId);
        if (hit) {
          const allRootImages = data.items.filter((it) => classifyDriveItem(it) === "image");
          openItem(hit, allRootImages);
        }
      } else if (action.source === "album" && albumData) {
        const hit = albumData.media.find((it) => it.id === action.fileId);
        if (hit) {
          const albumImgs = albumData.media.filter((it) => classifyDriveItem(it) === "image");
          openItem(hit, albumImgs);
        }
      }
      return;
    }

    if (action.type === "clear_invalid_file") {
      pendingFileIdRef.current = null;
      syncFileQueryParam(null);
    }
  }, [
    data,
    loading,
    modeReadyToken,
    token,
    displayMode,
    currentSubId,
    rootFolderId,
    albumData,
    albumLoading,
    albumError,
    openSubfolder,
    openItem,
  ]);

  function renderBrandLogo() {
    if (logoBroken) {
      return (
        <span className="ui-inline ui-text-brand">
          <AppIcon name={isAlbumContext ? "image" : "shield-check"} size={20} />
          <strong>INUT</strong>
        </span>
      );
    }
    return (
      <img
        src={logoSrc}
        alt="INUT"
        className="drive-pub-logo"
        onError={() => setLogoBroken(true)}
      />
    );
  }

  function getLightboxCaptionMeta(item: DriveItem): MediaLightboxCaptionMeta | null {
    const albItem = item as Partial<DriveAlbumMediaItem>;
    if (albItem.folder_name) {
      const parsed = parseAlbumDayFolderName(albItem.folder_name);
      return {
        dateLabel: parsed.dateLabel || item.section_tag || undefined,
        albumName: parsed.title,
        parentAlbumName: albItem.parent_folder_name || undefined,
        note: item.note || albItem.folder_description || "",
      };
    }
    return {
      dateLabel: item.section_tag || undefined,
      albumName: data?.folder.name,
      note: item.note || "",
    };
  }

  const activeZipSubId =
    displayMode === "album"
      ? selectedDayId ?? selectedMonthId ?? null
      : currentSubId != null && currentSubId !== rootFolderId
        ? currentSubId
        : null;
  const zipUrl = api.publicDriveZipUrl(token, activeZipSubId);

  const monthCount = useMemo(
    () => (albumData?.folders || []).filter((f) => f.depth === 1).length,
    [albumData?.folders],
  );

  const showClassicFilterBar = Boolean(
    data &&
      (data.items.length > 0 ||
        data.subfolders.length === 0 ||
        search.trim() ||
        typeFilter !== "all"),
  );

  const heroThumbs = useMemo(() => {
    const raw =
      albumData?.root_folder?.preview_thumbs ||
      rootFolder?.preview_thumbs ||
      [];
    return raw.slice(0, 4);
  }, [albumData?.root_folder?.preview_thumbs, rootFolder?.preview_thumbs]);

  return (
    <div className="drive-pub ui-stack--xs" data-page="public-drive">
      <header className="drive-pub-bar ui-row-between">
        <div className="ui-row ui-row--md ui-flex-1 drive-pub-brand">
          {renderBrandLogo()}
          <div className="ui-stack--xs ui-flex-1 drive-pub-brand-text">
            <strong className="ui-text-semibold ui-truncate">
              {isAlbumContext ? "Thư viện ảnh" : "Cổng Hồ Sơ Khách Hàng"}
            </strong>
            {(rootFolder?.customer_name || lockedData?.customer_name) && (
              <span className="ui-muted ui-truncate">
                {rootFolder?.customer_name || lockedData?.customer_name}
              </span>
            )}
          </div>
        </div>

        <div className="alb-header-acts">
          {canUseAlbumMode && (
            <div className="alb-mode-switch" role="group" aria-label="Chế độ hiển thị">
              <AppButton
                variant={displayMode === "album" ? "primary" : "ghost"}
                size="sm"
                leftIcon="image"
                className="alb-mode-btn"
                aria-pressed={displayMode === "album"}
                onClick={() => switchDisplayMode("album")}
              >
                Album
              </AppButton>
              <AppButton
                variant={displayMode === "files" ? "primary" : "ghost"}
                size="sm"
                leftIcon="folder"
                className="alb-mode-btn"
                aria-pressed={displayMode === "files"}
                onClick={() => switchDisplayMode("files")}
              >
                Thư mục
              </AppButton>
            </div>
          )}

          {data?.share.expires_at && displayMode === "files" && (
            <StatusBadge tone="neutral" icon="calendar" size="sm">
              Hạn {formatDate(data.share.expires_at)}
            </StatusBadge>
          )}

          {canZip && (
            <a
              className="ui-btn ui-btn--primary ui-btn--sm"
              href={zipUrl}
              aria-label="Tải toàn bộ tệp dạng ZIP"
            >
              <AppIcon name="download" size={14} />
              <span className="drive-pub-zip-txt">Tải (.zip)</span>
            </a>
          )}
        </div>
      </header>

      {/* Initial Loading Skeleton */}
      {loading && !data && !lockedData && !fatalErr && (
        <main className="ui-flex-1">
          <PageShell>
            <SkeletonBlock variant="title" />
            <SkeletonBlock variant="card" />
            <SkeletonBlock variant="line" lines={5} />
          </PageShell>
        </main>
      )}

      {/* Revoked / Expired / Not Found */}
      {fatalErr && (
        <main className="drive-pub-gate">
          <div className="ui-auth-card">
            <EmptyState
              icon="shield-alert"
              title={
                fatalErr.status === 410
                  ? "Liên kết chia sẻ đã hết hạn hoặc bị thu hồi"
                  : "Không thể truy cập bộ hồ sơ"
              }
              description={fatalErr.message}
              action={
                <AppButton variant="secondary" leftIcon="refresh" onClick={() => void loadRoot()}>
                  Thử tải lại
                </AppButton>
              }
            />
          </div>
        </main>
      )}

      {/* Passcode Gate */}
      {lockedData && !data && !fatalErr && (
        <main className="drive-pub-gate">
          <form className="ui-auth-card ui-stack" onSubmit={handleUnlock}>
            <div className="ui-stack--xs ui-text-center">
              <div className="ui-row-center">{renderBrandLogo()}</div>
              <span className="ui-kicker ui-mt-2">HỒ SƠ ĐƯỢC BẢO VỆ BẰNG MÃ PIN</span>
              <h1 className="ui-auth-title ui-wrap">{lockedData.folder_name}</h1>
              {lockedData.customer_name && (
                <div className="ui-row-center">
                  <StatusBadge tone="brand" icon="building-2" size="sm">
                    {lockedData.customer_name}
                  </StatusBadge>
                </div>
              )}
              {lockedData.expires_at && (
                <p className="ui-muted">Hiệu lực đến {formatDateTime(lockedData.expires_at)}</p>
              )}
            </div>

            <FormField label="Nhập mã PIN truy cập" htmlFor={pinInputId} required>
              <input
                id={pinInputId}
                type="password"
                inputMode="text"
                autoComplete="one-time-code"
                className="ui-input drive-pub-pin"
                value={passcode}
                placeholder="Nhập mã PIN…"
                autoFocus
                onChange={(e) => setPasscode(e.target.value)}
              />
            </FormField>

            {pinError && (
              <InlineAlert tone="danger">
                {pinError}
                {remainingAttempts !== null &&
                  remainingAttempts > 0 &&
                  !pinError.toLowerCase().includes("còn") && (
                    <> Còn lại {remainingAttempts} lần thử.</>
                  )}
              </InlineAlert>
            )}

            <AppButton
              type="submit"
              variant="primary"
              size="lg"
              fullWidth
              leftIcon="unlock"
              loading={unlocking}
            >
              Mở khóa hồ sơ
            </AppButton>
          </form>
        </main>
      )}

      {/* Unlocked Mode 1: Mobile-First Photo Album */}
      {data && !fatalErr && displayMode === "album" && (
        <main className="ui-flex-1">
          <PageShell>
            <div className="ui-stack--sm">
              <section className="alb-hero-cover" aria-label="Thông tin album">
                {heroThumbs.length > 0 && (
                  <div
                    className={`alb-hero-bg alb-hero-bg--${Math.min(heroThumbs.length, 4)}`}
                    aria-hidden="true"
                  >
                    {heroThumbs.map((src, idx) => (
                      <img key={`${src}-${idx}`} src={src} alt="" decoding="async" />
                    ))}
                  </div>
                )}
                <div className="alb-hero-scrim" aria-hidden="true" />
                <div className="alb-hero-content">
                  {rootFolder?.customer_name && (
                    <span className="alb-hero-eyebrow">{rootFolder.customer_name}</span>
                  )}
                  <h1 className="alb-hero-cover-title">
                    {rootFolder?.name || data.folder.name}
                  </h1>
                  <div className="alb-hero-badges">
                    <StatusBadge tone="info" icon="image" size="sm" className="num">
                      {rootStats?.images ?? 0} ảnh
                    </StatusBadge>
                    {(rootStats?.videos ?? 0) > 0 && (
                      <StatusBadge tone="brand" icon="video" size="sm" className="num">
                        {rootStats?.videos} video
                      </StatusBadge>
                    )}
                    {monthCount > 0 && (
                      <StatusBadge tone="neutral" icon="calendar" size="sm" className="num">
                        {monthCount} tháng
                      </StatusBadge>
                    )}
                    {!canDownload && (
                      <StatusBadge tone="neutral" icon="eye" size="sm">
                        Chế độ chỉ xem
                      </StatusBadge>
                    )}
                  </div>
                  <div className="alb-hero-share-row">
                    <AppButton
                      variant="secondary"
                      size="sm"
                      leftIcon={copiedFolder ? "check" : "link"}
                      className={`alb-hero-share-btn${copiedFolder ? " drive-share-copied" : ""}`}
                      onClick={() => void handleCopyFolderLink()}
                    >
                      {copiedFolder ? "Đã sao chép" : "Sao chép link"}
                    </AppButton>
                    {webShareSupported && (
                      <AppButton
                        variant="secondary"
                        size="sm"
                        leftIcon="share"
                        loading={sharingFolder}
                        className="alb-hero-share-btn"
                        onClick={() => void handleShareFolder()}
                      >
                        Chia sẻ
                      </AppButton>
                    )}
                  </div>
                </div>
              </section>

              {albumLoading && !albumData && (
                <div className="ui-stack--sm">
                  <SkeletonBlock variant="card" />
                  <SkeletonBlock variant="card" />
                </div>
              )}

              {albumError && !albumLoading && (
                <InlineAlert
                  tone="danger"
                  action={
                    <AppButton variant="secondary" size="sm" onClick={() => void loadAlbum()}>
                      Thử lại
                    </AppButton>
                  }
                >
                  {albumError}
                </InlineAlert>
              )}

              {albumData && (
                <PublicAlbumView
                  token={token}
                  album={albumData}
                  canZip={canZip}
                  activeSubTab={albumSubTab}
                  onChangeSubTab={handleChangeAlbumSubTab}
                  selectedMonthId={selectedMonthId}
                  selectedDayId={selectedDayId}
                  onSelectMonth={handleSelectMonth}
                  onSelectDay={handleSelectDay}
                  onOpenLightbox={(items, idx) => {
                    setLightbox({ items, index: idx });
                  }}
                  onOpenVideo={(item) => {
                    syncFileQueryParam(item.id);
                    setPreviewItem(item);
                  }}
                />
              )}
            </div>
          </PageShell>
        </main>
      )}

      {/* Unlocked Mode 2: Classic Customer Drive Explorer */}
      {data && !fatalErr && displayMode === "files" && (
        <main className="ui-flex-1">
          <PageShell>
            <PageHeader
              variant="compact"
              icon="folder-open"
              eyebrow={
                data.folder.project_code ||
                (isAlbumContext ? "KHO ẢNH & TỆP GỐC" : "BỘ HỒ SƠ BÀN GIAO")
              }
              title={data.folder.name}
              subtitle={
                data.folder.description ||
                (data.share.label
                  ? data.share.label
                  : isAlbumContext
                    ? "Duyệt theo từng thư mục tháng và ngày, tải ảnh gốc hoặc nén ZIP."
                    : "Xem trực tiếp tài liệu ký số, ảnh minh chứng và video.")
              }
              badges={
                <>
                  {data.folder.customer_name && (
                    <StatusBadge tone="brand" icon="building-2" size="sm">
                      {data.folder.customer_name}
                    </StatusBadge>
                  )}
                  {(data.stats.signed_pdfs > 0 || !isAlbumContext) && (
                    <StatusBadge tone="success" icon="shield-check" size="sm" className="num">
                      {data.stats.signed_pdfs} PDF ký số
                    </StatusBadge>
                  )}
                  <StatusBadge tone="info" icon="image" size="sm" className="num">
                    {data.stats.images} ảnh
                  </StatusBadge>
                  {(data.stats.videos > 0 || !isAlbumContext) && (
                    <StatusBadge tone="brand" icon="video" size="sm" className="num">
                      {data.stats.videos} video
                    </StatusBadge>
                  )}
                  {data.share.expires_at && (
                    <StatusBadge tone="warning" icon="clock" size="sm">
                      Hết hạn {formatDate(data.share.expires_at)}
                    </StatusBadge>
                  )}
                </>
              }
              actions={
                <div className="drive-pub-head-acts">
                  {reportItem && currentSubId == null && (
                    <a
                      className="ui-btn ui-btn--secondary ui-btn--sm"
                      href={`/d/${encodeURIComponent(token)}/report`}
                    >
                      <AppIcon name="file-text" size={15} />
                      <span>Xem báo cáo tổng hợp</span>
                    </a>
                  )}
                  <AppButton
                    variant="secondary"
                    size="sm"
                    leftIcon={copiedFolder ? "check" : "link"}
                    className={copiedFolder ? "drive-share-copied" : undefined}
                    onClick={() => void handleCopyFolderLink()}
                  >
                    {copiedFolder ? "Đã sao chép" : "Sao chép link"}
                  </AppButton>
                  {webShareSupported && (
                    <AppButton
                      variant="secondary"
                      size="sm"
                      leftIcon="share"
                      loading={sharingFolder}
                      onClick={() => void handleShareFolder()}
                    >
                      Chia sẻ
                    </AppButton>
                  )}
                  {!canDownload && (
                    <StatusBadge tone="neutral" icon="eye" size="sm">
                      Chế độ chỉ xem
                    </StatusBadge>
                  )}
                </div>
              }
            />

            {/* Sticky Breadcrumb Bar */}
            {data.breadcrumbs.length > 0 && (
              <nav className="ui-sticky-bar ui-sticky-bar--top" aria-label="Đường dẫn thư mục">
                <ol className="ui-breadcrumbs-list">
                  {data.breadcrumbs.map((crumb, idx) => {
                    const isLast = idx === data.breadcrumbs.length - 1;
                    return (
                      <li key={crumb.id} className="ui-breadcrumb-item">
                        {idx > 0 && (
                          <AppIcon name="chevron-right" size={12} className="ui-breadcrumb-sep" />
                        )}
                        {isLast ? (
                          <span className="ui-breadcrumb-current ui-wrap" aria-current="page">
                            {crumb.name}
                          </span>
                        ) : (
                          <AppButton
                            variant="ghost"
                            size="sm"
                            className="ui-wrap-btn"
                            onClick={() =>
                              void openSubfolder(idx === 0 ? null : crumb.id)
                            }
                          >
                            {crumb.name}
                          </AppButton>
                        )}
                      </li>
                    );
                  })}
                </ol>
              </nav>
            )}

            {/* Subfolders with Cover Thumbnails */}
            {data.subfolders.length > 0 && (
              <SectionCard
                padding="compact"
                icon="folder"
                title={`${isAlbumContext ? "Thư mục" : "Danh mục hồ sơ"} (${data.subfolders.length})`}
              >
                <div className="ui-draft-grid">
                  {data.subfolders.map((sub) => (
                    <div key={sub.id} className="ui-draft-card">
                      <AppButton
                        variant="ghost"
                        className="ui-draft-open"
                        leftIcon={sub.cover_thumb_url ? undefined : "folder-open"}
                        onClick={() => void openSubfolder(sub.id)}
                      >
                        {sub.cover_thumb_url && (
                          <img
                            src={sub.cover_thumb_url}
                            alt=""
                            className="drive-sub-thumb"
                            loading="lazy"
                            decoding="async"
                          />
                        )}
                        <span className="ui-draft-open-inner">
                          <strong>{sub.name}</strong>
                          <span>
                            {sub.stats.subfolder_count > 0
                              ? `${sub.stats.subfolder_count} thư mục · `
                              : ""}
                            {sub.stats.total_items} tệp · {formatBytes(sub.stats.total_bytes)}
                          </span>
                        </span>
                      </AppButton>
                    </div>
                  ))}
                </div>
              </SectionCard>
            )}

            {/* Search, Filter Chips & Grid/List Toggle */}
            {showClassicFilterBar && (
              <FilterBar
                collapsibleMobile
                search={{
                  value: search,
                  onChange: setSearch,
                  placeholder: isAlbumContext
                    ? "Tìm tên ảnh, ghi chú…"
                    : "Tìm tên tài liệu, mã trạm…",
                  ariaLabel: "Tìm tệp trong bộ hồ sơ",
                }}
                activeCount={(search.trim() ? 1 : 0) + (typeFilter !== "all" ? 1 : 0)}
                onReset={() => {
                  setSearch("");
                  setTypeFilter("all");
                }}
                filters={
                  <div className="ui-row ui-row--xs">
                    {(
                      [
                        ["all", "Tất cả"],
                        ["signed_pdf", "PDF ký số"],
                        ["image", isAlbumContext ? "Ảnh" : "Ảnh minh chứng"],
                        ["video", "Video"],
                      ] as const
                    ).map(([key, label]) => (
                      <AppButton
                        key={key}
                        variant={typeFilter === key ? "primary" : "secondary"}
                        size="sm"
                        onClick={() => setTypeFilter(key)}
                      >
                        {label}
                      </AppButton>
                    ))}
                  </div>
                }
                actions={
                  <div className="ui-row ui-row--xs">
                    <AppButton
                      variant={viewMode === "grid" ? "primary" : "secondary"}
                      size="sm"
                      iconOnly
                      leftIcon="grid"
                      aria-label="Hiển thị dạng lưới"
                      aria-pressed={viewMode === "grid"}
                      onClick={() => setViewMode("grid")}
                    />
                    <AppButton
                      variant={viewMode === "list" ? "primary" : "secondary"}
                      size="sm"
                      iconOnly
                      leftIcon="list"
                      aria-label="Hiển thị dạng danh sách"
                      aria-pressed={viewMode === "list"}
                      onClick={() => setViewMode("list")}
                    />
                  </div>
                }
              />
            )}

            {/* Files Explorer */}
            {(data.items.length > 0 || data.subfolders.length === 0 || search.trim() || typeFilter !== "all") &&
              (viewMode === "grid" ? (
                filteredItems.length === 0 ? (
                  <EmptyState
                    icon="folder-open"
                    title="Không có tệp nào khớp bộ lọc."
                    description={
                      search.trim() || typeFilter !== "all"
                        ? "Thử xóa bộ lọc hoặc nhập từ khóa khác."
                        : "Thư mục này chưa có tệp nào."
                    }
                  />
                ) : (
                  <div className="ui-draft-grid">
                    {filteredItems.map((item) => {
                      const badge = getDriveItemBadge(item, isAlbumContext);
                      const cat = classifyDriveItem(item);
                      const thumb =
                        cat === "image"
                          ? item.thumb_url || api.publicDriveItemThumbUrl(token, item.id)
                          : null;
                      const dlUrl =
                        item.download_url || api.publicDriveItemDownloadUrl(token, item.id);
                      return (
                        <article key={item.id} className="drive-card ui-stack--xs">
                          <div
                            className="drive-thumb ui-row-center ui-clickable"
                            onClick={() => openItem(item)}
                          >
                            {thumb ? (
                              <img
                                src={thumb}
                                alt={item.display_name || item.original_filename}
                                loading="lazy"
                              />
                            ) : (
                              <AppIcon name={getDriveItemIcon(item)} size={36} />
                            )}
                          </div>
                          <div className="ui-stack--xs ui-pad-3 ui-flex-1">
                            <strong
                              className="ui-truncate"
                              title={item.display_name || item.original_filename}
                            >
                              {item.display_name || item.original_filename}
                            </strong>
                            <div className="ui-row ui-row--xs">
                              <StatusBadge tone={badge.tone} icon={badge.icon} size="sm">
                                {badge.label}
                              </StatusBadge>
                              <span className="ui-muted ui-mono">{formatBytes(item.file_size)}</span>
                            </div>
                          </div>
                          <div className="drive-cfoot ui-row-between">
                            <AppButton
                              variant="secondary"
                              size="sm"
                              leftIcon="eye"
                              onClick={() => openItem(item)}
                            >
                              Xem trực tiếp
                            </AppButton>
                            <div className="drive-cfoot-acts">
                              <AppButton
                                variant="ghost"
                                size="sm"
                                iconOnly
                                leftIcon={copiedItemId === item.id ? "check" : "link"}
                                className={copiedItemId === item.id ? "drive-share-copied" : undefined}
                                title={copiedItemId === item.id ? "Đã sao chép link" : "Sao chép link tệp"}
                                aria-label={`Sao chép link ${item.display_name || item.original_filename}`}
                                onClick={() => void handleCopyFileLink(item)}
                              />
                              {canDownload && (
                                <a
                                  className="ui-btn ui-btn--ghost ui-btn--sm ui-btn--icon-only"
                                  href={dlUrl}
                                  title="Tải tệp gốc"
                                  aria-label={`Tải ${item.display_name || item.original_filename}`}
                                >
                                  <AppIcon name="download" size={15} />
                                </a>
                              )}
                            </div>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )
              ) : (
                <DataView
                  loading={loading}
                  skeletonRows={5}
                  skeletonCols={4}
                  empty={
                    !loading && filteredItems.length === 0 ? (
                      <EmptyState
                        icon="folder-open"
                        title="Không có tệp nào khớp bộ lọc."
                        description="Chọn danh mục thư mục phía trên hoặc thử từ khóa khác."
                      />
                    ) : undefined
                  }
                  desktop={
                    <div className="ui-table-scroll-wrap">
                      <table className="ui-table ui-w-full">
                        <thead>
                          <tr>
                            <th>Tài liệu / Tệp</th>
                            <th>Loại & Trạng thái</th>
                            <th>Dung lượng</th>
                            <th className="col-act">Thao tác</th>
                          </tr>
                        </thead>
                        <tbody>
                          {filteredItems.map((item) => {
                            const badge = getDriveItemBadge(item, isAlbumContext);
                            const dlUrl =
                              item.download_url || api.publicDriveItemDownloadUrl(token, item.id);
                            return (
                              <tr key={item.id}>
                                <td>
                                  <AppButton
                                    variant="ghost"
                                    size="sm"
                                    leftIcon={getDriveItemIcon(item)}
                                    className="doc-fname-trigger"
                                    onClick={() => openItem(item)}
                                  >
                                    {item.display_name || item.original_filename}
                                  </AppButton>
                                  {item.signer_name && (
                                    <div className="ui-muted">Người ký: {item.signer_name}</div>
                                  )}
                                </td>
                                <td>
                                  <StatusBadge tone={badge.tone} icon={badge.icon} size="sm">
                                    {badge.label}
                                  </StatusBadge>
                                </td>
                                <td className="ui-mono nowrap">{formatBytes(item.file_size)}</td>
                                <td className="col-act">
                                  <div className="ui-inline ui-row--nowrap">
                                    <AppButton
                                      variant="secondary"
                                      size="sm"
                                      leftIcon="eye"
                                      onClick={() => openItem(item)}
                                    >
                                      Xem
                                    </AppButton>
                                    <AppButton
                                      variant="ghost"
                                      size="sm"
                                      iconOnly
                                      leftIcon={copiedItemId === item.id ? "check" : "link"}
                                      className={copiedItemId === item.id ? "drive-share-copied" : undefined}
                                      title={copiedItemId === item.id ? "Đã sao chép link" : "Sao chép link tệp"}
                                      aria-label={`Sao chép link ${item.display_name || item.original_filename}`}
                                      onClick={() => void handleCopyFileLink(item)}
                                    />
                                    {canDownload && (
                                      <a className="ui-btn ui-btn--primary ui-btn--sm" href={dlUrl}>
                                        <AppIcon name="download" size={14} />
                                        <span>Tải</span>
                                      </a>
                                    )}
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  }
                  mobileCards={
                    <div className="ui-mobile-card-list">
                      {filteredItems.map((item) => {
                        const badge = getDriveItemBadge(item, isAlbumContext);
                        const cat = classifyDriveItem(item);
                        const thumb =
                          cat === "image"
                            ? item.thumb_url || api.publicDriveItemThumbUrl(token, item.id)
                            : null;
                        const dlUrl =
                          item.download_url || api.publicDriveItemDownloadUrl(token, item.id);
                        return (
                          <MobileCard key={item.id}>
                            <div className={thumb ? "drive-mobile-thumb-row" : undefined}>
                              {thumb && (
                                <img
                                  src={thumb}
                                  alt={item.display_name || item.original_filename}
                                  className="drive-mobile-thumb ui-clickable"
                                  loading="lazy"
                                  onClick={() => openItem(item)}
                                />
                              )}
                              <div className="ui-flex-1">
                                <MobileCardHeader
                                  title={
                                    <span className="ui-wrap">
                                      {item.display_name || item.original_filename}
                                    </span>
                                  }
                                  subtitle={
                                    item.signer_name ? `Ký bởi ${item.signer_name}` : undefined
                                  }
                                  badge={
                                    <StatusBadge tone={badge.tone} icon={badge.icon} size="sm">
                                      {badge.label}
                                    </StatusBadge>
                                  }
                                />
                              </div>
                            </div>
                            <MobileCardGrid cols={2}>
                              <MobileCardRow
                                label="Dung lượng"
                                value={formatBytes(item.file_size)}
                                mono
                              />
                              <MobileCardRow
                                label="Cập nhật"
                                value={formatDateTime(item.updated_at)}
                              />
                            </MobileCardGrid>
                            <MobileCardActions>
                              <AppButton
                                variant="secondary"
                                size="sm"
                                leftIcon="eye"
                                onClick={() => openItem(item)}
                              >
                                Xem trực tiếp
                              </AppButton>
                              <AppButton
                                variant="secondary"
                                size="sm"
                                iconOnly
                                leftIcon={copiedItemId === item.id ? "check" : "link"}
                                className={`drive-mc-copy-btn${copiedItemId === item.id ? " drive-share-copied" : ""}`}
                                title={copiedItemId === item.id ? "Đã sao chép link" : "Sao chép link tệp"}
                                aria-label={`Sao chép link ${item.display_name || item.original_filename}`}
                                onClick={() => void handleCopyFileLink(item)}
                              />
                              {canDownload && (
                                <a className="ui-btn ui-btn--primary ui-btn--sm" href={dlUrl}>
                                  <AppIcon name="download" size={14} />
                                  <span>Tải xuống</span>
                                </a>
                              )}
                            </MobileCardActions>
                          </MobileCard>
                        );
                      })}
                    </div>
                  }
                />
              ))}
          </PageShell>
        </main>
      )}

      {/* Integrated Viewers */}
      <DrivePreviewModal
        item={previewItem}
        onClose={closePreview}
        viewUrl={
          previewItem
            ? previewItem.view_url || api.publicDriveItemViewUrl(token, previewItem.id)
            : ""
        }
        downloadUrl={
          previewItem
            ? previewItem.download_url || api.publicDriveItemDownloadUrl(token, previewItem.id)
            : ""
        }
        pdfFormatUrl={
          previewItem ? api.publicDriveItemViewUrl(token, previewItem.id, "pdf") : undefined
        }
        shareUrl={previewItem ? getFileShareUrl(previewItem.id) : undefined}
        canDownload={canDownload}
        allowNeacVerify={Boolean(data?.share.allow_neac_verify)}
        onVerifyNeac={async (it) => api.publicDriveVerifyNeac(token, it.id)}
        onVideoPlay={(it) => {
          if (latestNonceRef.current) {
            void firePublicDriveTelemetry(
              token,
              latestNonceRef.current,
              "video_play",
              it.id,
            ).then((nextNonce) => {
              if (nextNonce) latestNonceRef.current = nextNonce;
            });
          }
        }}
      />

      <MediaLightbox
        images={lightbox?.items || []}
        index={lightbox ? lightbox.index : -1}
        onChangeIndex={(nextIdx) =>
          setLightbox((prev) => {
            if (!prev) return prev;
            const nextImg = prev.items[nextIdx];
            if (nextImg) syncFileQueryParam(nextImg.id);
            return { ...prev, index: nextIdx };
          })
        }
        onClose={closeLightbox}
        getViewUrl={(img) => img.view_url || api.publicDriveItemViewUrl(token, img.id)}
        getPreviewUrl={(img) =>
          img.preview_url || api.publicDriveItemThumbUrl(token, img.id, "md")
        }
        getThumbUrl={(img) => img.thumb_url || api.publicDriveItemThumbUrl(token, img.id, "sm")}
        getDownloadUrl={(img) =>
          img.download_url || api.publicDriveItemDownloadUrl(token, img.id)
        }
        getShareUrl={(img) => getFileShareUrl(img.id)}
        syncFileQuery
        getCaptionMeta={getLightboxCaptionMeta}
        canDownload={canDownload}
        albumTitle={rootFolder?.name || data?.folder.name}
      />

      <footer className="drive-pub-foot ui-text-center ui-muted">
        <span>
          Cảm ơn Quý khách đã tin tưởng sử dụng dịch vụ của{" "}
          <a href="https://inut.vn" target="_blank" rel="noreferrer" className="ui-link">
            Công ty Cổ phần Đầu tư và Phát triển Công nghệ iNut (iNut JSC)
          </a>
        </span>
      </footer>
    </div>
  );
}
