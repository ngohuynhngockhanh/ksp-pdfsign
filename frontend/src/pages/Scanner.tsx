import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  DOC_TYPES,
  type Customer,
  type DriveFolderSummary,
  type OrderRec,
  type ScannerColorMode,
  type ScannerOcrStatus,
  type ScannerPageItem,
  type ScannerPageSize,
  type ScannerRotation,
  type ScannerSessionState,
  type ScannerSource,
  type ScannerStatusResponse,
} from "../api";
import {
  AppButton,
  AppIcon,
  AppModal,
  EmptyState,
  FormField,
  FormGrid,
  InlineAlert,
  PageHeader,
  PageShell,
  SectionCard,
  SkeletonBlock,
  SplitWorkspace,
  StatusBadge,
  useConfirm,
  useToast,
  type StatusBadgeTone,
} from "../components/ui";

export interface ScannerSignHandoff {
  docId: string;
  filename: string;
  docType: string;
  customerId: number | null;
  orderId?: number | null;
  existingDocumentId?: number | null;
}

export interface ScannerProps {
  onGoSign?: (doc: ScannerSignHandoff) => void;
  onGoDocuments?: (docPk: number) => void;
  onGoSettings?: () => void;
}

interface ScanPreset {
  id: string;
  title: string;
  subtitle: string;
  source: ScannerSource;
  dpi: number;
  colorMode: ScannerColorMode;
}

interface SavedCardState {
  id: number;
  docId: string;
  filename: string;
  docType: string;
  customerId: number | null;
  orderId: number | null;
  signed: boolean;
  pageCount: number;
  sizeBytes: number;
  warnings: string[];
  driveAttached: boolean;
  autoSaved: boolean;
}

const SESSION_STORAGE_SID = "ksp_scanner_active_session_id";
const SESSION_STORAGE_JID = "ksp_scanner_active_job_id";
const BROTHER_MAX_BYTES = 50 * 1024 * 1024;

const PRESETS: ScanPreset[] = [
  {
    id: "duplex_color",
    title: "2 mặt · Màu",
    subtitle: "300 DPI · ADF Duplex",
    source: "adf_duplex",
    dpi: 300,
    colorMode: "color",
  },
  {
    id: "duplex_gray",
    title: "2 mặt · Xám",
    subtitle: "300 DPI · ADF Duplex",
    source: "adf_duplex",
    dpi: 300,
    colorMode: "gray",
  },
  {
    id: "duplex_bw",
    title: "2 mặt · Đen trắng",
    subtitle: "300 DPI · Lineart nhẹ",
    source: "adf_duplex",
    dpi: 300,
    colorMode: "lineart",
  },
  {
    id: "simplex_color",
    title: "1 mặt · Màu",
    subtitle: "300 DPI · ADF Front",
    source: "adf_simplex",
    dpi: 300,
    colorMode: "color",
  },
  {
    id: "flatbed_color",
    title: "Mặt kính (Flatbed)",
    subtitle: "300 DPI · CMND / sổ đóng",
    source: "flatbed",
    dpi: 300,
    colorMode: "color",
  },
];

const SOURCE_LABELS: Record<ScannerSource, string> = {
  adf_duplex: "Khay nạp tự động 2 mặt (ADF Duplex)",
  adf_simplex: "Khay nạp tự động 1 mặt (ADF Front)",
  flatbed: "Mặt kính phẳng (Flatbed)",
};

const COLOR_LABELS: Record<ScannerColorMode, string> = {
  color: "Màu (Color)",
  gray: "Thang xám (Gray)",
  lineart: "Đen trắng (Lineart)",
};

const PAGE_SIZE_LABELS: Record<ScannerPageSize, string> = {
  a4: "A4 (210 × 297 mm)",
  letter: "Letter (216 × 279 mm)",
  legal: "Legal (216 × 356 mm)",
  auto: "Tự động theo khổ giấy",
};

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 KB";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function stripPdfExt(name: string): string {
  return name.replace(/\.pdf$/i, "").trim();
}

function normalizeRotation(deg: number): ScannerRotation {
  const n = ((deg % 360) + 360) % 360;
  if (n === 90 || n === 180 || n === 270) return n;
  return 0;
}

function shortAccountName(account?: string | null): string {
  const trimmed = (account || "").trim();
  if (!trimmed) return "";
  const atIdx = trimmed.indexOf("@");
  return atIdx > 0 ? trimmed.slice(0, atIdx) : trimmed;
}

function formatOcrEngineLabel(engine?: string | null): string {
  const raw = (engine || "").trim();
  if (!raw) return "";
  const lower = raw.toLowerCase();
  if (lower.startsWith("agy-bu:")) {
    const model = raw.slice("agy-bu:".length).trim().replace(/^agycli\//i, "");
    return model ? `AGY-BU Vision (${model})` : "AGY-BU Vision";
  }
  if (lower === "agy-bu") {
    return "AGY-BU Vision";
  }
  if (lower.startsWith("tesseract")) {
    return "Tesseract VIE";
  }
  if (lower === "timestamp-fallback") {
    return "Theo thời gian";
  }
  return raw;
}

function ocrBadgeMeta(
  status: ScannerOcrStatus,
  engine?: string | null,
): { tone: StatusBadgeTone; label: string } {
  const engLabel = formatOcrEngineLabel(engine);
  const eng = engLabel ? ` · ${engLabel}` : "";
  switch (status) {
    case "running":
      return { tone: "info", label: "OCR: Đang đọc trang 1…" };
    case "done":
      return { tone: "success", label: `OCR xong${eng}` };
    case "fallback":
      return { tone: "warning", label: `OCR dự phòng${eng}` };
    case "error":
      return { tone: "danger", label: "OCR lỗi — nhập tay" };
    case "skipped":
      return { tone: "neutral", label: "OCR: Bỏ qua" };
    default:
      return { tone: "neutral", label: "OCR: Đang chờ trang 1" };
  }
}

function readStoredId(key: string): string | null {
  try {
    const val = window.sessionStorage.getItem(key);
    return val && val.trim() ? val.trim() : null;
  } catch {
    return null;
  }
}

function writeStoredId(key: string, value: string | null): void {
  try {
    if (value) window.sessionStorage.setItem(key, value);
    else window.sessionStorage.removeItem(key);
  } catch {
    /* ignore storage quota */
  }
}

export function Scanner({
  onGoSign,
  onGoDocuments,
  onGoSettings,
}: ScannerProps) {
  const toast = useToast();
  const confirmDialog = useConfirm();

  // Hardware & reference data
  const [status, setStatus] = useState<ScannerStatusResponse | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusErr, setStatusErr] = useState("");
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [orders, setOrders] = useState<OrderRec[]>([]);
  const [folders, setFolders] = useState<DriveFolderSummary[]>([]);

  // Scan parameters
  const [source, setSource] = useState<ScannerSource>("adf_duplex");
  const [dpi, setDpi] = useState<number>(300);
  const [colorMode, setColorMode] = useState<ScannerColorMode>("color");
  const [pageSize, setPageSize] = useState<ScannerPageSize>("a4");
  const [autoDropBlank, setAutoDropBlank] = useState(true);
  const [autoDeskew, setAutoDeskew] = useState(true);
  const [autoOcrTitle, setAutoOcrTitle] = useState(true);
  const [doubleFeedDetect, setDoubleFeedDetect] = useState(true);

  // Active scan job & staged session
  const [session, setSession] = useState<ScannerSessionState | null>(null);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [startingMode, setStartingMode] = useState<"preview" | "quick" | "append" | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [patching, setPatching] = useState(false);
  const [reOcring, setReOcring] = useState(false);
  const [saving, setSaving] = useState(false);
  const [lastJobAutoSave, setLastJobAutoSave] = useState(false);
  const [dismissedRotHint, setDismissedRotHint] = useState(false);

  // Title & destination form (shared between quick-save pre-select & save panel)
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState("");
  const [customerId, setCustomerId] = useState<string>("");
  const [orderId, setOrderId] = useState<string>("");
  const [folderId, setFolderId] = useState<string>("");
  const [note, setNote] = useState("");
  const [notifyTelegram, setNotifyTelegram] = useState(false);
  const [showQuickDest, setShowQuickDest] = useState(false);
  const titleTouchedRef = useRef(false);
  const docTypeTouchedRef = useRef(false);

  // Preview modal
  const [previewPageId, setPreviewPageId] = useState<string | null>(null);

  // Post-save result card + quick rename + Brother A4 print modal
  const [savedCard, setSavedCard] = useState<SavedCardState | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [renameDraft, setRenameDraft] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);
  const [printModalOpen, setPrintModalOpen] = useState(false);
  const [printDuplex, setPrintDuplex] = useState<"simplex" | "long">("simplex");
  const [printCopies, setPrintCopies] = useState(1);
  const [printBusy, setPrintBusy] = useState(false);

  const isScanning =
    session?.status === "running" ||
    session?.status === "processing" ||
    Boolean(activeJobId);

  const applySessionUpdate = useCallback(
    (next: ScannerSessionState, forceOcrFields = false) => {
      setSession(next);
      if (next.suggested_title) {
        if (forceOcrFields || !titleTouchedRef.current) {
          setTitle(stripPdfExt(next.suggested_title));
          if (forceOcrFields) titleTouchedRef.current = false;
        }
      }
      if (next.suggested_doc_type && next.suggested_doc_type in DOC_TYPES) {
        if (forceOcrFields || !docTypeTouchedRef.current) {
          setDocType(next.suggested_doc_type);
          if (forceOcrFields) docTypeTouchedRef.current = false;
        }
      }
    },
    [],
  );

  const refreshStatus = useCallback(async (silent = false) => {
    if (!silent) setStatusLoading(true);
    setStatusErr("");
    try {
      const st = await api.scannerStatus();
      setStatus(st);
    } catch (e) {
      setStatusErr((e as Error).message || "Không thể kiểm tra trạng thái máy scan.");
    } finally {
      setStatusLoading(false);
    }
  }, []);

  // Initial load: status, config defaults, lookup lists, and resume staged session
  useEffect(() => {
    let alive = true;
    (async () => {
      setStatusLoading(true);
      const [stRes, cfgRes, custRes, ordRes, fldRes] = await Promise.all([
        api.scannerStatus().catch((e) => ({ __err: (e as Error).message })),
        api.scannerGetConfig().catch(() => null),
        api.listCustomers().catch(() => [] as Customer[]),
        api.listOrders().catch(() => [] as OrderRec[]),
        api.driveListFolders({ archived: false, all: true }).catch(() => null),
      ]);
      if (!alive) return;

      if ("__err" in stRes) {
        setStatusErr(stRes.__err);
      } else {
        setStatus(stRes);
      }
      setStatusLoading(false);

      if (cfgRes) {
        setSource(cfgRes.scanner_default_source || "adf_duplex");
        setDpi(cfgRes.scanner_default_dpi || 300);
        setColorMode(cfgRes.scanner_default_color_mode || "color");
        setAutoDeskew(Boolean(cfgRes.scanner_auto_deskew));
        setAutoOcrTitle(Boolean(cfgRes.scanner_ocr_use_ai));
      }
      if (Array.isArray(custRes)) setCustomers(custRes);
      if (Array.isArray(ordRes)) setOrders(ordRes);
      if (fldRes && Array.isArray(fldRes.items)) setFolders(fldRes.items);

      // Resume previous staged session or running job after reload
      const storedJid = readStoredId(SESSION_STORAGE_JID);
      const storedSid = readStoredId(SESSION_STORAGE_SID);
      if (storedJid) {
        try {
          const j = await api.scannerGetJob(storedJid);
          if (!alive) return;
          applySessionUpdate(j);
          if (j.status === "running" || j.status === "processing") {
            setActiveJobId(j.job_id);
          } else {
            writeStoredId(SESSION_STORAGE_JID, null);
            if (j.status === "saved") writeStoredId(SESSION_STORAGE_SID, null);
          }
          return;
        } catch {
          writeStoredId(SESSION_STORAGE_JID, null);
        }
      }
      if (storedSid) {
        try {
          const s = await api.scannerGetSession(storedSid);
          if (!alive) return;
          if (s.status === "saved") {
            writeStoredId(SESSION_STORAGE_SID, null);
          } else {
            applySessionUpdate(s);
          }
        } catch {
          writeStoredId(SESSION_STORAGE_SID, null);
        }
      }
    })();
    return () => {
      alive = false;
    };
  }, [applySessionUpdate]);

  // Poll active scan job every 700ms until terminal state
  useEffect(() => {
    if (!activeJobId) return;
    let stopped = false;
    let timer: number | null = null;

    const poll = async () => {
      try {
        const next = await api.scannerGetJob(activeJobId);
        if (stopped) return;
        applySessionUpdate(next);

        if (next.status === "running" || next.status === "processing") {
          timer = window.setTimeout(poll, 700);
          return;
        }

        // Terminal state reached
        setActiveJobId(null);
        writeStoredId(SESSION_STORAGE_JID, null);
        void refreshStatus(true);

        if (next.status === "saved" && next.saved_document) {
          const doc = next.saved_document;
          const keptPages = next.pages.filter((p) => !p.excluded).length;
          setSavedCard({
            id: doc.id,
            docId: doc.doc_id,
            filename: doc.filename,
            docType: doc.doc_type || docType || "",
            customerId: doc.customer_id ?? (customerId ? Number(customerId) : null),
            orderId: orderId ? Number(orderId) : null,
            signed: doc.signed,
            pageCount: doc.page_count ?? keptPages,
            sizeBytes:
              doc.size_bytes ?? Math.round((next.estimated_pdf_mb || 0) * 1024 * 1024),
            warnings: next.warnings || [],
            driveAttached: Boolean(folderId),
            autoSaved: true,
          });
          setSession(null);
          writeStoredId(SESSION_STORAGE_SID, null);
          toast.success(`Đã quét và lưu tự động "${doc.filename}".`);
        } else if (next.status === "ready") {
          const kept = next.pages.filter((p) => !p.excluded).length;
          toast.success(
            `Quét xong ${next.pages_received} trang (${kept} trang giữ lại). Kiểm tra rồi nhấn Lưu.`,
          );
        } else if (next.status === "partial") {
          toast.warning(
            "Quét bị gián đoạn (kẹt giấy/mở nắp). Các trang đã nhận được giữ nguyên — nhấn Quét nối thêm.",
          );
        } else if (next.status === "empty") {
          toast.warning("Khay nạp giấy đang trống (không có tài liệu).");
        } else if (next.status === "cancelled") {
          toast.info("Đã hủy lệnh quét.");
        } else if (next.status === "error") {
          toast.error(next.error_message || "Lỗi khi quét tài liệu.");
        }
      } catch (e) {
        if (stopped) return;
        setActiveJobId(null);
        writeStoredId(SESSION_STORAGE_JID, null);
        toast.error(`Mất kết nối theo dõi lệnh quét: ${(e as Error).message}`);
        void refreshStatus(true);
      }
    };

    timer = window.setTimeout(poll, 450);
    return () => {
      stopped = true;
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [activeJobId, applySessionUpdate, customerId, docType, folderId, orderId, refreshStatus, toast]);

  const activePresetId = useMemo(() => {
    const found = PRESETS.find(
      (p) => p.source === source && p.dpi === dpi && p.colorMode === colorMode,
    );
    return found?.id || "";
  }, [source, dpi, colorMode]);

  const filteredOrders = useMemo(() => {
    if (!customerId) return orders;
    const cid = Number(customerId);
    return orders.filter((o) => o.customer_id === cid);
  }, [orders, customerId]);

  const pages = session?.pages ?? [];
  const keptPages = useMemo(() => pages.filter((p) => !p.excluded), [pages]);
  const hiddenBlankCount = useMemo(
    () => pages.filter((p) => p.is_blank && p.excluded).length,
    [pages],
  );

  const previewIndex = useMemo(
    () => (previewPageId ? pages.findIndex((p) => p.page_id === previewPageId) : -1),
    [pages, previewPageId],
  );
  const previewPage: ScannerPageItem | null =
    previewIndex >= 0 ? pages[previewIndex] : null;

  // Keyboard navigation inside large preview modal
  useEffect(() => {
    if (!previewPageId || pages.length <= 1) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "ArrowLeft" && previewIndex > 0) {
        ev.preventDefault();
        setPreviewPageId(pages[previewIndex - 1].page_id);
      } else if (ev.key === "ArrowRight" && previewIndex < pages.length - 1) {
        ev.preventDefault();
        setPreviewPageId(pages[previewIndex + 1].page_id);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [previewPageId, previewIndex, pages]);

  function selectPreset(preset: ScanPreset) {
    setSource(preset.source);
    setDpi(preset.dpi);
    setColorMode(preset.colorMode);
  }

  async function startScan(mode: "preview" | "quick" | "append") {
    const appendSessionId = mode === "append" ? session?.session_id ?? null : null;
    const autoSave = mode === "quick";
    setStartingMode(mode);
    setLastJobAutoSave(autoSave);
    setDismissedRotHint(false);

    if (mode !== "append") {
      setSavedCard(null);
      setRenaming(false);
      titleTouchedRef.current = Boolean(title.trim() && autoSave);
      docTypeTouchedRef.current = Boolean(docType);
    }

    try {
      const res = await api.scannerStartJob({
        source,
        dpi,
        color_mode: colorMode,
        page_size: pageSize,
        double_feed_detect: source === "flatbed" ? false : doubleFeedDetect,
        auto_drop_blank: autoDropBlank,
        auto_deskew: autoDeskew,
        auto_ocr_title: autoOcrTitle,
        auto_save: autoSave,
        session_id: appendSessionId,
        customer_id: customerId ? Number(customerId) : null,
        order_id: orderId ? Number(orderId) : null,
        folder_id: folderId ? Number(folderId) : null,
        doc_type: docType || null,
        note: note.trim() || null,
        title_override: autoSave && title.trim() ? title.trim() : null,
        notify_telegram: notifyTelegram,
      });

      writeStoredId(SESSION_STORAGE_SID, res.session_id);
      writeStoredId(SESSION_STORAGE_JID, res.job_id);
      setActiveJobId(res.job_id);
      setSession((prev) => ({
        job_id: res.job_id,
        session_id: res.session_id,
        status: "running",
        gateway_status: res.status,
        pages_scanned: mode === "append" ? prev?.pages_scanned ?? 0 : 0,
        pages_received: mode === "append" ? prev?.pages_received ?? 0 : 0,
        blank_count: mode === "append" ? prev?.blank_count ?? 0 : 0,
        error_code: null,
        error_message: null,
        ocr_status: autoOcrTitle ? "pending" : "skipped",
        ocr_engine: mode === "append" ? prev?.ocr_engine ?? null : null,
        suggested_title: mode === "append" ? prev?.suggested_title ?? null : null,
        suggested_doc_type: mode === "append" ? prev?.suggested_doc_type ?? null : null,
        suggested_rotation: null,
        ocr_excerpt: mode === "append" ? prev?.ocr_excerpt ?? null : null,
        pages: mode === "append" ? prev?.pages ?? [] : [],
        estimated_pdf_mb: mode === "append" ? prev?.estimated_pdf_mb ?? 0 : 0,
        saved_document: null,
        warnings: [],
      }));
      toast.info(
        mode === "append"
          ? "Đang quét nối thêm trang vào phiên hiện tại…"
          : autoSave
            ? "Đã gửi lệnh Quét nhanh & Tự lưu tới máy Fujitsu…"
            : "Đã gửi lệnh quét tới máy Fujitsu…",
      );
    } catch (e) {
      toast.error((e as Error).message || "Không thể khởi chạy lệnh quét.");
      void refreshStatus(true);
    } finally {
      setStartingMode(null);
    }
  }

  async function handleCancelJob() {
    const jid = activeJobId || session?.job_id;
    if (!jid) return;
    setCancelling(true);
    try {
      await api.scannerCancelJob(jid);
      toast.info("Đã gửi yêu cầu hủy quét…");
    } catch (e) {
      toast.error((e as Error).message || "Không thể hủy lệnh quét.");
    } finally {
      setCancelling(false);
    }
  }

  async function patchPagesList(nextPages: ScannerPageItem[]) {
    if (!session) return;
    setPatching(true);
    try {
      const updated = await api.scannerPatchPages(session.session_id, {
        pages: nextPages.map((p) => ({
          page_id: p.page_id,
          rotation: p.rotation,
          excluded: p.excluded,
        })),
      });
      applySessionUpdate(updated);
    } catch (e) {
      toast.error((e as Error).message || "Không thể cập nhật trang.");
    } finally {
      setPatching(false);
    }
  }

  async function handleRotatePage(page: ScannerPageItem, delta = 90) {
    if (!session) return;
    const nextRot = normalizeRotation(page.rotation + delta);
    const nextPages = pages.map((p) =>
      p.page_id === page.page_id ? { ...p, rotation: nextRot } : p,
    );
    await patchPagesList(nextPages);
  }

  async function handleToggleExclude(page: ScannerPageItem) {
    if (!session) return;
    const nextPages = pages.map((p) =>
      p.page_id === page.page_id ? { ...p, excluded: !p.excluded } : p,
    );
    await patchPagesList(nextPages);
  }

  async function handleMovePage(index: number, delta: -1 | 1) {
    if (!session) return;
    const target = index + delta;
    if (target < 0 || target >= pages.length) return;
    const nextPages = [...pages];
    const [moved] = nextPages.splice(index, 1);
    nextPages.splice(target, 0, moved);
    await patchPagesList(nextPages);
  }

  async function handleRotateAll(delta: 90 | 180 | 270) {
    if (!session) return;
    setPatching(true);
    try {
      const updated = await api.scannerPatchPages(session.session_id, {
        rotate_all_delta: delta,
      });
      setDismissedRotHint(true);
      applySessionUpdate(updated);
      toast.success(`Đã xoay tất cả trang thêm ${delta}°.`);
    } catch (e) {
      toast.error((e as Error).message || "Không thể xoay tất cả trang.");
    } finally {
      setPatching(false);
    }
  }

  async function handleReOcrTitle() {
    if (!session) return;
    setReOcring(true);
    try {
      const updated = await api.scannerOcrTitle(session.session_id);
      applySessionUpdate(updated, true);
      setDismissedRotHint(false);
      toast.success(
        updated.suggested_title
          ? `Đã trích tiêu đề mới: "${updated.suggested_title}"`
          : "Đã chạy lại OCR trang 1.",
      );
    } catch (e) {
      toast.error((e as Error).message || "Không thể chạy lại OCR trang 1.");
    } finally {
      setReOcring(false);
    }
  }

  async function handleDiscardSession() {
    if (!session) return;
    const ok = await confirmDialog({
      title: "Hủy phiên quét hiện tại?",
      message: `Toàn bộ ${pages.length} trang tạm trong phiên này sẽ bị xóa khỏi bộ nhớ tạm.`,
      confirmLabel: "Hủy phiên",
      cancelLabel: "Giữ lại",
      tone: "danger",
    });
    if (!ok) return;
    try {
      await api.scannerDeleteSession(session.session_id);
    } catch {
      /* session might already be expired */
    }
    setSession(null);
    setActiveJobId(null);
    setPreviewPageId(null);
    writeStoredId(SESSION_STORAGE_SID, null);
    writeStoredId(SESSION_STORAGE_JID, null);
    titleTouchedRef.current = false;
    docTypeTouchedRef.current = false;
    setTitle("");
    setDocType("");
    setNote("");
    toast.info("Đã hủy phiên quét.");
  }

  async function handleSaveSession() {
    if (!session) return;
    if (keptPages.length === 0) {
      toast.warning("Cần ít nhất 1 trang không bị ẩn để tạo file PDF.");
      return;
    }
    const cleanTitle = stripPdfExt(title) || stripPdfExt(session.suggested_title || "");
    if (!cleanTitle) {
      toast.warning("Vui lòng nhập tiêu đề / tên file PDF trước khi lưu.");
      return;
    }

    setSaving(true);
    try {
      const res = await api.scannerSaveSession(session.session_id, {
        title: cleanTitle,
        doc_type: docType || null,
        customer_id: customerId ? Number(customerId) : null,
        order_id: orderId ? Number(orderId) : null,
        folder_id: folderId ? Number(folderId) : null,
        note: note.trim() || null,
        notify_telegram: notifyTelegram,
      });
      setSavedCard({
        id: res.document.id,
        docId: res.document.doc_id,
        filename: res.document.filename,
        docType: res.document.doc_type || docType || "",
        customerId: res.document.customer_id ?? (customerId ? Number(customerId) : null),
        orderId: orderId ? Number(orderId) : null,
        signed: res.document.signed,
        pageCount: res.page_count,
        sizeBytes: res.size_bytes,
        warnings: res.warnings || [],
        driveAttached: Boolean(res.drive_item || folderId),
        autoSaved: false,
      });
      setSession(null);
      setPreviewPageId(null);
      writeStoredId(SESSION_STORAGE_SID, null);
      writeStoredId(SESSION_STORAGE_JID, null);
      toast.success(`Đã lưu "${res.document.filename}" (${res.page_count} trang) vào Kho hồ sơ.`);
    } catch (e) {
      toast.error((e as Error).message || "Không thể lưu hồ sơ PDF.");
    } finally {
      setSaving(false);
    }
  }

  async function handleQuickRename() {
    if (!savedCard) return;
    const clean = stripPdfExt(renameDraft);
    if (!clean) {
      toast.warning("Tên file không được để trống.");
      return;
    }
    const finalName = `${clean}.pdf`;
    setRenameBusy(true);
    try {
      const updated = await api.renameDocument(savedCard.id, finalName);
      setSavedCard((prev) => (prev ? { ...prev, filename: updated.filename } : prev));
      setRenaming(false);
      toast.success(`Đã đổi tên thành "${updated.filename}".`);
    } catch (e) {
      toast.error((e as Error).message || "Không thể đổi tên hồ sơ.");
    } finally {
      setRenameBusy(false);
    }
  }

  async function handlePrintBrother() {
    if (!savedCard) return;
    setPrintBusy(true);
    try {
      const res = await api.printDocumentA4(savedCard.id, {
        paper_size: "A4",
        duplex: printDuplex,
        copies: Math.max(1, Math.min(50, printCopies)),
        prefer_signed: false,
      });
      setPrintModalOpen(false);
      toast.success(
        res.message || `Đã gửi lệnh in "${savedCard.filename}" ra máy Brother A4.`,
      );
    } catch (e) {
      toast.error((e as Error).message || "Lỗi gửi lệnh in A4 Brother.");
    } finally {
      setPrintBusy(false);
    }
  }

  function handleStartNewScan() {
    setSavedCard(null);
    setRenaming(false);
    setSession(null);
    setActiveJobId(null);
    setPreviewPageId(null);
    writeStoredId(SESSION_STORAGE_SID, null);
    writeStoredId(SESSION_STORAGE_JID, null);
    titleTouchedRef.current = false;
    docTypeTouchedRef.current = false;
    setTitle("");
    setDocType("");
    setNote("");
    void refreshStatus(true);
  }

  // Hardware status badge metadata
  const primaryDevice = status?.devices?.[0] || null;
  const deviceLabel = primaryDevice
    ? `${primaryDevice.vendor} ${primaryDevice.model}`.trim()
    : "Fujitsu fi-6230";

  const hwBadge: { tone: StatusBadgeTone; text: string } = (() => {
    if (statusLoading && !status) {
      return { tone: "neutral", text: "Đang kiểm tra máy scan…" };
    }
    if (!status) {
      return { tone: "danger", text: "Không đọc được trạng thái" };
    }
    if (!status.enabled) {
      return { tone: "warning", text: "Máy scan đang tắt" };
    }
    if (!status.gateway_ok) {
      return { tone: "danger", text: `${deviceLabel} · Mất kết nối` };
    }
    if (status.busy || isScanning) {
      const who = status.active_job_owner ? ` (${status.active_job_owner})` : "";
      return { tone: "info", text: `${deviceLabel} · Đang quét${who}` };
    }
    if (status.devices.length === 0) {
      return { tone: "warning", text: "Chưa nhận thiết bị USB" };
    }
    return { tone: "success", text: `${deviceLabel} · Sẵn sàng` };
  })();

  const canTriggerScan =
    Boolean(status?.enabled && status?.gateway_ok) &&
    !isScanning &&
    !startingMode &&
    !saving &&
    !(status?.busy && !activeJobId);

  const ocrMeta = session
    ? ocrBadgeMeta(session.ocr_status, session.ocr_engine)
    : null;

  const cleanVisionModel = (status?.vision_model || "")
    .trim()
    .replace(/^agycli\//i, "");
  const agyShortAccount = shortAccountName(status?.agy_account);
  const agyBadgeLabel = cleanVisionModel
    ? agyShortAccount
      ? `AGY-BU · ${cleanVisionModel} · ${agyShortAccount}`
      : `AGY-BU · ${cleanVisionModel}`
    : agyShortAccount
      ? `AGY-BU · ${agyShortAccount}`
      : "";
  const agyBadgeTone: StatusBadgeTone =
    status?.agy_available === false ? "warning" : "brand";
  const agyBadgeTitle = status?.agy_account
    ? `AGY-BU CLI (chính hãng) · Tài khoản: ${status.agy_account}${
        status.agy_available === false
          ? " (chưa sẵn sàng — dự phòng Tesseract tiếng Việt)"
          : ""
      }`
    : "AGY-BU CLI (chính hãng) Vision OCR";

  const suggestedRot =
    session?.suggested_rotation === 90 ||
    session?.suggested_rotation === 180 ||
    session?.suggested_rotation === 270
      ? session.suggested_rotation
      : null;

  return (
    <PageShell data-page="scanner">
      <PageHeader
        variant="compact"
        icon="scan-line"
        eyebrow="INUT · REMOTE SCANNER"
        title="Quét tài liệu từ xa."
        subtitle="Điều khiển máy scan Fujitsu fi-6230 qua mạng, tự lọc trang trắng, tự OCR tiêu đề trang 1 bằng AGY-BU Vision và lưu thẳng vào Kho hồ sơ."
        badges={
          <>
            <StatusBadge tone={hwBadge.tone} dot>
              {hwBadge.text}
            </StatusBadge>
            {agyBadgeLabel && (
              <StatusBadge
                tone={agyBadgeTone}
                size="sm"
                icon="sparkles"
                title={agyBadgeTitle}
              >
                {agyBadgeLabel}
              </StatusBadge>
            )}
            {status?.tesseract_vie_available && (
              <StatusBadge tone="neutral" size="sm" icon="check">
                Tesseract VIE
              </StatusBadge>
            )}
          </>
        }
        actions={
          <div className="ui-row">
            <AppButton
              variant="secondary"
              size="sm"
              leftIcon="refresh"
              loading={statusLoading}
              onClick={() => void refreshStatus()}
            >
              Làm mới trạng thái
            </AppButton>
            {onGoSettings && (
              <AppButton
                variant="ghost"
                size="sm"
                leftIcon="settings"
                onClick={onGoSettings}
              >
                Cấu hình
              </AppButton>
            )}
          </div>
        }
      />

      {statusLoading && !status && (
        <SectionCard>
          <div className="ui-stack">
            <SkeletonBlock variant="title" />
            <SkeletonBlock variant="line" lines={2} />
          </div>
        </SectionCard>
      )}

      {statusErr && (
        <InlineAlert
          tone="danger"
          title="Không thể truy vấn dịch vụ máy scan"
          action={
            <AppButton
              variant="secondary"
              size="sm"
              leftIcon="refresh"
              onClick={() => void refreshStatus()}
            >
              Thử lại
            </AppButton>
          }
        >
          {statusErr}
        </InlineAlert>
      )}

      {status && !status.enabled && (
        <InlineAlert
          tone="warning"
          title="Tính năng máy scan từ xa đang tắt"
          action={
            onGoSettings ? (
              <AppButton variant="secondary" size="sm" onClick={onGoSettings}>
                Mở Cài đặt
              </AppButton>
            ) : undefined
          }
        >
          Bật tính năng và nhập địa chỉ Gateway AArch64 trong mục Cài đặt để bắt đầu quét.
        </InlineAlert>
      )}

      {status && status.enabled && !status.gateway_ok && (
        <InlineAlert
          tone="danger"
          title="Mất kết nối tới Scanner Gateway"
          action={
            <AppButton
              variant="secondary"
              size="sm"
              leftIcon="refresh"
              onClick={() => void refreshStatus()}
            >
              Kiểm tra lại
            </AppButton>
          }
        >
          {status.gateway_error || "Không kết nối được cổng máy scan."}{" "}
          {status.gateway_url && <code className="ui-code">{status.gateway_url}</code>}
        </InlineAlert>
      )}

      {status && status.enabled && status.gateway_ok && status.busy && !activeJobId && (
        <InlineAlert
          tone="info"
          title="Máy scan đang bận xử lý phiên khác"
          action={
            <AppButton
              variant="secondary"
              size="sm"
              leftIcon="refresh"
              onClick={() => void refreshStatus()}
            >
              Cập nhật
            </AppButton>
          }
        >
          {status.active_job_owner
            ? `Đang được sử dụng bởi ${status.active_job_owner}. Vui lòng đợi phiên hoàn tất.`
            : "Một lệnh quét khác đang chạy trên máy Fujitsu. Vui lòng chờ giây lát."}
        </InlineAlert>
      )}

      {/* Post-save success card */}
      {savedCard && (
        <SectionCard
          className="ui-card-stripe--success"
          eyebrow={
            savedCard.autoSaved ? "QUÉT NHANH & TỰ LƯU THÀNH CÔNG" : "ĐÃ LƯU VÀO KHO HỒ SƠ"
          }
          title="Tài liệu đã được lưu an toàn"
          icon="check-circle"
          actions={
            <StatusBadge tone="success" dot>
              Sẵn sàng sử dụng
            </StatusBadge>
          }
        >
          <div className="ui-stack">
            <div className="scan-saved-head">
              {renaming ? (
                <div className="scan-saved-rename">
                  <div className="scan-filename-wrap">
                    <input
                      className="ui-input ui-input-md"
                      value={renameDraft}
                      aria-label="Tên file mới"
                      onChange={(e) => setRenameDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void handleQuickRename();
                        if (e.key === "Escape") setRenaming(false);
                      }}
                    />
                    <span className="scan-filename-ext">.pdf</span>
                  </div>
                  <AppButton
                    variant="primary"
                    size="sm"
                    leftIcon="check"
                    loading={renameBusy}
                    onClick={() => void handleQuickRename()}
                  >
                    Lưu tên
                  </AppButton>
                  <AppButton
                    variant="ghost"
                    size="sm"
                    onClick={() => setRenaming(false)}
                  >
                    Hủy
                  </AppButton>
                </div>
              ) : (
                <div className="ui-row">
                  <span className="scan-saved-name">{savedCard.filename}</span>
                  <AppButton
                    variant="ghost"
                    size="sm"
                    leftIcon="edit"
                    onClick={() => {
                      setRenameDraft(stripPdfExt(savedCard.filename));
                      setRenaming(true);
                    }}
                  >
                    Đổi tên nhanh
                  </AppButton>
                </div>
              )}

              <div className="ui-row">
                <StatusBadge tone="brand" size="sm">
                  {DOC_TYPES[savedCard.docType] || DOC_TYPES.khac}
                </StatusBadge>
                <StatusBadge tone="neutral" size="sm" icon="layers">
                  {savedCard.pageCount} trang
                </StatusBadge>
                <StatusBadge tone="neutral" size="sm" icon="file-text">
                  {formatBytes(savedCard.sizeBytes)}
                </StatusBadge>
                {savedCard.driveAttached && (
                  <StatusBadge tone="info" size="sm" icon="folder-tree">
                    Đã gắn KSP Drive
                  </StatusBadge>
                )}
              </div>
            </div>

            {savedCard.warnings.length > 0 && (
              <InlineAlert tone="warning" title="Lưu ý về tệp PDF">
                {savedCard.warnings.join(" • ")}
              </InlineAlert>
            )}

            <div className="ui-row">
              {onGoSign && (
                <AppButton
                  variant="primary"
                  size="md"
                  leftIcon="file-signature"
                  onClick={() =>
                    onGoSign({
                      docId: savedCard.docId,
                      filename: savedCard.filename,
                      docType: savedCard.docType,
                      customerId: savedCard.customerId,
                      orderId: savedCard.orderId,
                      existingDocumentId: savedCard.id,
                    })
                  }
                >
                  Chuyển sang Ký số
                </AppButton>
              )}
              {onGoDocuments && (
                <AppButton
                  variant="secondary"
                  size="md"
                  leftIcon="folder-open"
                  onClick={() => onGoDocuments(savedCard.id)}
                >
                  Mở trong Kho hồ sơ
                </AppButton>
              )}
              <AppButton
                variant="secondary"
                size="md"
                leftIcon="eye"
                onClick={() =>
                  window.open(
                    api.documentViewUrl(savedCard.id),
                    "_blank",
                    "noopener,noreferrer",
                  )
                }
              >
                Xem PDF
              </AppButton>
              {savedCard.sizeBytes <= BROTHER_MAX_BYTES && (
                <AppButton
                  variant="secondary"
                  size="md"
                  leftIcon="printer"
                  onClick={() => setPrintModalOpen(true)}
                >
                  In Brother A4
                </AppButton>
              )}
              <AppButton
                variant="ghost"
                size="md"
                leftIcon="plus"
                onClick={handleStartNewScan}
              >
                Quét tài liệu mới
              </AppButton>
            </div>
          </div>
        </SectionCard>
      )}

      {/* Scan presets & options card */}
      <SectionCard
        eyebrow="CẤU HÌNH LỆNH QUÉT"
        title="Chọn chế độ quét nhanh"
        subtitle="Mặc định 2 mặt 300 DPI màu — tự động ẩn mặt giấy trắng và đọc tiêu đề trang 1 bằng AGY-BU Vision (fallback Tesseract tiếng Việt offline)."
        icon="sliders"
        actions={
          <AppButton
            variant="ghost"
            size="sm"
            leftIcon={showQuickDest ? "chevron-up" : "chevron-down"}
            onClick={() => setShowQuickDest((v) => !v)}
          >
            {showQuickDest ? "Ẩn đích lưu sẵn" : "Chọn sẵn Khách hàng / Thư mục"}
          </AppButton>
        }
      >
        <div className="ui-stack">
          <div className="scan-preset-grid" role="group" aria-label="Cấu hình quét nhanh">
            {PRESETS.map((preset) => {
              const active = activePresetId === preset.id;
              return (
                <AppButton
                  key={preset.id}
                  variant={active ? "primary" : "secondary"}
                  size="sm"
                  className="scan-preset-btn"
                  disabled={isScanning}
                  aria-pressed={active}
                  onClick={() => selectPreset(preset)}
                >
                  <span className="scan-preset-title">{preset.title}</span>
                  <span className="scan-preset-sub">{preset.subtitle}</span>
                </AppButton>
              );
            })}
          </div>

          <FormGrid cols={4}>
            <FormField label="Nguồn giấy" htmlFor="scan-source">
              <select
                id="scan-source"
                className="ui-select"
                value={source}
                disabled={isScanning}
                onChange={(e) => setSource(e.target.value as ScannerSource)}
              >
                {(Object.entries(SOURCE_LABELS) as [ScannerSource, string][]).map(
                  ([val, label]) => (
                    <option key={val} value={val}>
                      {label}
                    </option>
                  ),
                )}
              </select>
            </FormField>

            <FormField label="Độ phân giải (DPI)" htmlFor="scan-dpi">
              <select
                id="scan-dpi"
                className="ui-select"
                value={dpi}
                disabled={isScanning}
                onChange={(e) => setDpi(Number(e.target.value) || 300)}
              >
                <option value={150}>150 DPI (Nhẹ · gửi nhanh)</option>
                <option value={200}>200 DPI (Văn bản chuẩn)</option>
                <option value={300}>300 DPI (Khuyến nghị · OCR tốt nhất)</option>
                <option value={600}>600 DPI (Chi tiết cao · nặng)</option>
              </select>
            </FormField>

            <FormField label="Chế độ màu" htmlFor="scan-color">
              <select
                id="scan-color"
                className="ui-select"
                value={colorMode}
                disabled={isScanning}
                onChange={(e) => setColorMode(e.target.value as ScannerColorMode)}
              >
                {(Object.entries(COLOR_LABELS) as [ScannerColorMode, string][]).map(
                  ([val, label]) => (
                    <option key={val} value={val}>
                      {label}
                    </option>
                  ),
                )}
              </select>
            </FormField>

            <FormField label="Khổ giấy" htmlFor="scan-size">
              <select
                id="scan-size"
                className="ui-select"
                value={pageSize}
                disabled={isScanning}
                onChange={(e) => setPageSize(e.target.value as ScannerPageSize)}
              >
                {(Object.entries(PAGE_SIZE_LABELS) as [ScannerPageSize, string][]).map(
                  ([val, label]) => (
                    <option key={val} value={val}>
                      {label}
                    </option>
                  ),
                )}
              </select>
            </FormField>
          </FormGrid>

          <div className="cm-toggle-bar">
            <label className="ui-check-label">
              <input
                type="checkbox"
                checked={autoDropBlank}
                disabled={isScanning}
                onChange={(e) => setAutoDropBlank(e.target.checked)}
              />
              <span>Tự ẩn trang trắng</span>
            </label>
            <label className="ui-check-label">
              <input
                type="checkbox"
                checked={autoDeskew}
                disabled={isScanning}
                onChange={(e) => setAutoDeskew(e.target.checked)}
              />
              <span>Tự nắn thẳng trang</span>
            </label>
            <label className="ui-check-label">
              <input
                type="checkbox"
                checked={autoOcrTitle}
                disabled={isScanning}
                onChange={(e) => setAutoOcrTitle(e.target.checked)}
              />
              <span>Tự OCR tiêu đề trang 1 (AGY-BU Vision)</span>
            </label>
            <label className="ui-check-label">
              <input
                type="checkbox"
                checked={source === "flatbed" ? false : doubleFeedDetect}
                disabled={isScanning || source === "flatbed"}
                onChange={(e) => setDoubleFeedDetect(e.target.checked)}
              />
              <span>
                Cảm biến kéo giấy đôi
                {source === "flatbed" ? " (chỉ dùng cho khay ADF)" : ""}
              </span>
            </label>
          </div>

          {showQuickDest && (
            <div className="scan-quick-dest">
              <FormGrid cols={3}>
                <FormField label="Loại hồ sơ (để trống = tự nhận diện)" htmlFor="scan-pre-doctype">
                  <select
                    id="scan-pre-doctype"
                    className="ui-select"
                    value={docType}
                    disabled={isScanning}
                    onChange={(e) => {
                      docTypeTouchedRef.current = Boolean(e.target.value);
                      setDocType(e.target.value);
                    }}
                  >
                    {Object.entries(DOC_TYPES).map(([k, label]) => (
                      <option key={k} value={k}>
                        {k === "" ? "— Tự phân loại bằng OCR —" : label}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField label="Khách hàng mặc định" htmlFor="scan-pre-cust">
                  <select
                    id="scan-pre-cust"
                    className="ui-select"
                    value={customerId}
                    disabled={isScanning}
                    onChange={(e) => {
                      setCustomerId(e.target.value);
                      setOrderId("");
                    }}
                  >
                    <option value="">— Chưa gán khách hàng —</option>
                    {customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField label="Thư mục KSP Drive (tùy chọn)" htmlFor="scan-pre-folder">
                  <select
                    id="scan-pre-folder"
                    className="ui-select"
                    value={folderId}
                    disabled={isScanning}
                    onChange={(e) => setFolderId(e.target.value)}
                  >
                    <option value="">— Chỉ lưu Kho hồ sơ —</option>
                    {folders.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.name}
                        {f.project_code ? ` (${f.project_code})` : ""}
                      </option>
                    ))}
                  </select>
                </FormField>
              </FormGrid>
            </div>
          )}

          <div className="scan-cta-bar">
            <span className="ui-muted">
              Đặt tài liệu úp mặt vào khay ADF (hoặc lên mặt kính) rồi chọn 1 trong 2 chế độ quét.
            </span>
            <div className="scan-cta-group">
              <AppButton
                variant="secondary"
                size="lg"
                leftIcon="scan-line"
                loading={startingMode === "preview"}
                disabled={!canTriggerScan}
                onClick={() => void startScan("preview")}
              >
                Quét &amp; Xem trước
              </AppButton>
              <AppButton
                variant="primary"
                size="lg"
                leftIcon="zap"
                loading={startingMode === "quick"}
                disabled={!canTriggerScan}
                onClick={() => void startScan("quick")}
              >
                Quét nhanh &amp; Tự lưu
              </AppButton>
            </div>
          </div>
        </div>
      </SectionCard>

      {/* Live Progress Banner */}
      {isScanning && session && (
        <SectionCard className="ui-card-stripe--brand">
          <div className="scan-progress-body">
            <div className="scan-progress-head">
              <div className="scan-progress-title">
                <AppIcon name="loader" size={18} className="ui-spin" />
                <span>
                  {session.status === "processing"
                    ? "Đang hoàn tất xử lý trang, lọc trang trắng và nhận dạng tiêu đề…"
                    : lastJobAutoSave
                      ? "Đang quét nhanh từ máy Fujitsu (sẽ tự lưu vào Kho hồ sơ khi xong)…"
                      : "Đang kéo giấy và quét từ máy Fujitsu fi-6230…"}
                </span>
              </div>
              <AppButton
                variant="danger"
                size="sm"
                leftIcon="stop-circle"
                loading={cancelling}
                onClick={() => void handleCancelJob()}
              >
                Hủy quét
              </AppButton>
            </div>
            <div className="ui-row">
              <StatusBadge tone="brand" icon="scan-line">
                Đã quét: {session.pages_scanned} trang
              </StatusBadge>
              <StatusBadge tone="info" icon="download">
                Đã nhận: {session.pages_received} trang
              </StatusBadge>
              {session.blank_count > 0 && (
                <StatusBadge tone="warning" icon="eye-off">
                  Trang trắng ẩn: {session.blank_count}
                </StatusBadge>
              )}
              {ocrMeta && <StatusBadge tone={ocrMeta.tone}>{ocrMeta.label}</StatusBadge>}
            </div>
          </div>
        </SectionCard>
      )}

      {/* Session status alerts (empty / partial jam / error / cancelled) */}
      {session && !isScanning && session.status === "empty" && (
        <InlineAlert tone="warning" title="Khay nạp giấy đang trống">
          {session.error_message ||
            "Không phát hiện giấy trong khay ADF. Hãy đặt tài liệu vào khay rồi thử quét lại."}
        </InlineAlert>
      )}

      {session && !isScanning && session.status === "partial" && (
        <InlineAlert
          tone="warning"
          title="Quá trình quét bị gián đoạn (kẹt giấy / mở nắp)"
          action={
            <AppButton
              variant="primary"
              size="sm"
              leftIcon="plus"
              disabled={!canTriggerScan}
              loading={startingMode === "append"}
              onClick={() => void startScan("append")}
            >
              Quét nối thêm
            </AppButton>
          }
        >
          {lastJobAutoSave
            ? "Phiên Quét nhanh gặp gián đoạn nên đã tự chuyển sang chế độ Xem trước để không mất trang. Gỡ kẹt giấy rồi nhấn «Quét nối thêm» hoặc lưu ngay các trang hiện có."
            : session.error_message ||
              "Các trang đã quét được vẫn được giữ nguyên. Gỡ kẹt giấy rồi nhấn «Quét nối thêm» để tiếp tục."}
        </InlineAlert>
      )}

      {session && !isScanning && session.status === "error" && (
        <InlineAlert tone="danger" title="Lỗi trong quá trình quét">
          {session.error_message || "Máy scan trả về lỗi không xác định."}
          {session.error_code ? ` (${session.error_code})` : ""}
        </InlineAlert>
      )}

      {session && !isScanning && session.status === "cancelled" && (
        <InlineAlert tone="info" title="Lệnh quét đã được hủy">
          {pages.length > 0
            ? `Đã giữ lại ${pages.length} trang nhận được trước khi hủy. Bạn có thể lưu ngay hoặc quét nối thêm.`
            : "Chưa có trang nào được nhận trước khi hủy."}
        </InlineAlert>
      )}

      {/* Workspace: Page Strip + Save Panel OR Empty State */}
      {session && (pages.length > 0 || isScanning) ? (
        <SplitWorkspace
          variant="preview-right"
          mobileTabs={[`Trang đã quét (${pages.length})`, "Tiêu đề & Lưu"]}
          primary={
            <SectionCard
              eyebrow="XEM TRƯỚC & CHỈNH SỬA"
              title="Danh sách trang đã quét"
              subtitle="Nhấn vào ảnh để phóng to, xoay góc, đổi thứ tự hoặc khôi phục trang bị đánh dấu trắng."
              icon="layers"
              actions={
                <div className="ui-row">
                  <StatusBadge tone="brand" size="sm">
                    {keptPages.length}/{pages.length} trang sẽ lưu
                  </StatusBadge>
                  {hiddenBlankCount > 0 && (
                    <StatusBadge tone="warning" size="sm">
                      {hiddenBlankCount} trang trắng đã ẩn
                    </StatusBadge>
                  )}
                </div>
              }
            >
              <div className="ui-stack">
                <div className="scan-batch-bar">
                  <div className="ui-row">
                    <AppButton
                      variant="secondary"
                      size="sm"
                      leftIcon="rotate-ccw"
                      disabled={isScanning || patching || pages.length === 0}
                      onClick={() => void handleRotateAll(180)}
                    >
                      Xoay tất cả 180°
                    </AppButton>
                    <AppButton
                      variant="secondary"
                      size="sm"
                      leftIcon="plus"
                      loading={startingMode === "append"}
                      disabled={!canTriggerScan}
                      onClick={() => void startScan("append")}
                    >
                      Quét nối thêm
                    </AppButton>
                    <AppButton
                      variant="secondary"
                      size="sm"
                      leftIcon="sparkles"
                      loading={reOcring}
                      disabled={isScanning || keptPages.length === 0}
                      onClick={() => void handleReOcrTitle()}
                    >
                      OCR lại trang 1
                    </AppButton>
                  </div>
                  <AppButton
                    variant="ghost"
                    size="sm"
                    leftIcon="trash"
                    disabled={isScanning || saving}
                    onClick={() => void handleDiscardSession()}
                  >
                    Hủy phiên
                  </AppButton>
                </div>

                {suggestedRot && !dismissedRotHint && !isScanning && (
                  <InlineAlert
                    tone="info"
                    title={
                      suggestedRot === 180
                        ? "Trang 1 bị ngược — Xoay tất cả 180°?"
                        : `Trang 1 bị xoay ngang (${suggestedRot}°) — Xoay tất cả ${suggestedRot}°?`
                    }
                    onDismiss={() => setDismissedRotHint(true)}
                    action={
                      <AppButton
                        variant="primary"
                        size="sm"
                        leftIcon="rotate-ccw"
                        loading={patching}
                        onClick={() => void handleRotateAll(suggestedRot)}
                      >
                        Xoay tất cả {suggestedRot}°
                      </AppButton>
                    }
                  >
                    AGY-BU Vision / OCR nhận thấy hướng chữ trang đầu chưa thẳng đứng.
                  </InlineAlert>
                )}

                {pages.length === 0 ? (
                  <EmptyState
                    icon="loader"
                    title="Đang chờ trang đầu tiên…"
                    description="Ảnh xem trước từng mặt giấy sẽ xuất hiện ngay tại đây trong lúc máy đang kéo giấy."
                    compact
                  />
                ) : (
                  <div className="scan-page-grid">
                    {pages.map((page, idx) => (
                      <article
                        key={page.page_id}
                        className={`scan-page-card${page.excluded ? " is-excluded" : ""}`}
                      >
                        <div className="scan-page-head">
                          <span className="scan-page-num">Trang {idx + 1}</span>
                          {page.rotation !== 0 && (
                            <StatusBadge tone="info" size="sm">
                              {page.rotation}°
                            </StatusBadge>
                          )}
                        </div>

                        <div
                          className="scan-thumb-frame"
                          role="button"
                          tabIndex={0}
                          aria-label={`Xem lớn trang ${idx + 1}`}
                          onClick={() => setPreviewPageId(page.page_id)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              setPreviewPageId(page.page_id);
                            }
                          }}
                        >
                          <img
                            src={page.thumb_url}
                            alt={`Trang ${idx + 1}`}
                            loading="lazy"
                            className={`scan-thumb-img scan-rot-${page.rotation}`}
                          />
                        </div>

                        <div className="scan-page-flags">
                          {page.is_blank ? (
                            <StatusBadge
                              tone="warning"
                              size="sm"
                              title={page.blank_reason || undefined}
                            >
                              {page.excluded
                                ? "Trang trắng — đã ẩn"
                                : "Trang trắng (đã khôi phục)"}
                            </StatusBadge>
                          ) : page.excluded ? (
                            <StatusBadge tone="neutral" size="sm">
                              Đã ẩn khỏi PDF
                            </StatusBadge>
                          ) : (
                            <span className="ui-muted">
                              {formatBytes(page.size_bytes)}
                            </span>
                          )}
                        </div>

                        <div className="scan-page-actions">
                          <div className="ui-row ui-row--xs">
                            <AppButton
                              variant="ghost"
                              size="sm"
                              iconOnly
                              title="Xoay 90°"
                              aria-label={`Xoay trang ${idx + 1} thêm 90 độ`}
                              disabled={isScanning || patching}
                              onClick={() => void handleRotatePage(page, 90)}
                            >
                              <AppIcon name="rotate-ccw" size={14} />
                            </AppButton>
                            <AppButton
                              variant="ghost"
                              size="sm"
                              iconOnly
                              title="Đưa lên trước"
                              aria-label={`Đưa trang ${idx + 1} lên trước`}
                              disabled={isScanning || patching || idx === 0}
                              onClick={() => void handleMovePage(idx, -1)}
                            >
                              <AppIcon name="arrow-up" size={14} />
                            </AppButton>
                            <AppButton
                              variant="ghost"
                              size="sm"
                              iconOnly
                              title="Đưa xuống sau"
                              aria-label={`Đưa trang ${idx + 1} xuống sau`}
                              disabled={isScanning || patching || idx === pages.length - 1}
                              onClick={() => void handleMovePage(idx, 1)}
                            >
                              <AppIcon name="arrow-down" size={14} />
                            </AppButton>
                            <AppButton
                              variant="ghost"
                              size="sm"
                              iconOnly
                              title="Xem lớn"
                              aria-label={`Phóng to trang ${idx + 1}`}
                              onClick={() => setPreviewPageId(page.page_id)}
                            >
                              <AppIcon name="zoom-in" size={14} />
                            </AppButton>
                          </div>

                          <AppButton
                            variant={page.excluded ? "secondary" : "ghost"}
                            size="sm"
                            leftIcon={page.excluded ? "eye" : "eye-off"}
                            disabled={isScanning || patching}
                            onClick={() => void handleToggleExclude(page)}
                          >
                            {page.excluded ? "Khôi phục" : "Ẩn"}
                          </AppButton>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </div>
            </SectionCard>
          }
          secondary={
            <SectionCard
              eyebrow="ĐẶT TÊN & PHÂN LOẠI"
              title="Lưu vào Kho hồ sơ"
              icon="save"
              actions={
                ocrMeta ? (
                  <StatusBadge tone={ocrMeta.tone} size="sm">
                    {ocrMeta.label}
                  </StatusBadge>
                ) : undefined
              }
            >
              <div className="ui-stack">
                <FormField
                  label="Tiêu đề / Tên file (.pdf)"
                  htmlFor="scan-title"
                  required
                  hint="Tự động điền từ OCR trang 1; không ghi đè khi bạn đã tự sửa."
                >
                  <div className="scan-filename-wrap">
                    <input
                      id="scan-title"
                      className="ui-input"
                      value={title}
                      placeholder="VD: Bien ban ban giao thiet bi 2026-12"
                      onChange={(e) => {
                        titleTouchedRef.current = true;
                        setTitle(e.target.value);
                      }}
                    />
                    <span className="scan-filename-ext">.pdf</span>
                  </div>
                </FormField>

                {session.ocr_excerpt && (
                  <details className="scan-ocr-details">
                    <summary>Văn bản trích từ trang 1</summary>
                    <pre className="scan-ocr-excerpt">{session.ocr_excerpt}</pre>
                  </details>
                )}

                <FormField label="Loại hồ sơ" htmlFor="scan-doc-type">
                  <select
                    id="scan-doc-type"
                    className="ui-select"
                    value={docType}
                    onChange={(e) => {
                      docTypeTouchedRef.current = true;
                      setDocType(e.target.value);
                    }}
                  >
                    {Object.entries(DOC_TYPES).map(([k, label]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))}
                  </select>
                </FormField>

                <FormField label="Khách hàng" htmlFor="scan-customer">
                  <select
                    id="scan-customer"
                    className="ui-select"
                    value={customerId}
                    onChange={(e) => {
                      setCustomerId(e.target.value);
                      setOrderId("");
                    }}
                  >
                    <option value="">— Chưa gán khách hàng —</option>
                    {customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </FormField>

                {filteredOrders.length > 0 && (
                  <FormField label="Đơn hàng (tùy chọn)" htmlFor="scan-order">
                    <select
                      id="scan-order"
                      className="ui-select"
                      value={orderId}
                      onChange={(e) => setOrderId(e.target.value)}
                    >
                      <option value="">— Không gắn đơn hàng —</option>
                      {filteredOrders.map((o) => (
                        <option key={o.id} value={o.id}>
                          {o.code} — {o.name}
                        </option>
                      ))}
                    </select>
                  </FormField>
                )}

                <FormField label="Thư mục KSP Drive (tùy chọn)" htmlFor="scan-folder">
                  <select
                    id="scan-folder"
                    className="ui-select"
                    value={folderId}
                    onChange={(e) => setFolderId(e.target.value)}
                  >
                    <option value="">— Chỉ lưu trong Kho hồ sơ —</option>
                    {folders.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.name}
                        {f.project_code ? ` (${f.project_code})` : ""}
                      </option>
                    ))}
                  </select>
                </FormField>

                <FormField label="Ghi chú" htmlFor="scan-note">
                  <textarea
                    id="scan-note"
                    className="ui-textarea"
                    rows={2}
                    value={note}
                    placeholder="Ghi chú nội bộ về bộ hồ sơ scan…"
                    onChange={(e) => setNote(e.target.value)}
                  />
                </FormField>

                <label className="ui-check-label">
                  <input
                    type="checkbox"
                    checked={notifyTelegram}
                    onChange={(e) => setNotifyTelegram(e.target.checked)}
                  />
                  <span>Gửi thông báo Telegram sau khi lưu</span>
                </label>

                <div className="ui-row-between">
                  <span className="ui-muted">Dung lượng PDF ước tính</span>
                  <StatusBadge
                    tone={
                      session.estimated_pdf_mb > 50
                        ? "danger"
                        : session.estimated_pdf_mb > 25
                          ? "warning"
                          : "neutral"
                    }
                    size="sm"
                  >
                    ~{session.estimated_pdf_mb.toFixed(1)} MB · {keptPages.length} trang
                  </StatusBadge>
                </div>

                {session.estimated_pdf_mb > 50 ? (
                  <InlineAlert tone="warning" title="Tệp vượt ngưỡng 50 MB">
                    PDF dự kiến lớn hơn 50 MB — sẽ vượt giới hạn gửi in trực tiếp ra máy Brother A4.
                  </InlineAlert>
                ) : session.estimated_pdf_mb > 25 ? (
                  <InlineAlert tone="info" title="Tệp khá lớn (> 25 MB)">
                    Dung lượng lớn có thể mất thời gian khi tải lên lại hoặc gửi email; cân nhắc chế độ Xám nếu không cần màu.
                  </InlineAlert>
                ) : null}

                <AppButton
                  variant="primary"
                  size="lg"
                  fullWidth
                  leftIcon="save"
                  loading={saving}
                  disabled={isScanning || keptPages.length === 0}
                  onClick={() => void handleSaveSession()}
                >
                  Lưu vào Kho hồ sơ ({keptPages.length} trang)
                </AppButton>
              </div>
            </SectionCard>
          }
        />
      ) : (
        !savedCard && (
          <SectionCard>
            <EmptyState
              icon="scan-line"
              title="Sẵn sàng quét tài liệu"
              description="Đặt bộ hồ sơ vào khay nạp tự động của Fujitsu fi-6230, chọn cấu hình phía trên rồi nhấn «Quét & Xem trước» hoặc «Quét nhanh & Tự lưu»."
              action={
                <AppButton
                  variant="primary"
                  size="md"
                  leftIcon="scan-line"
                  disabled={!canTriggerScan}
                  onClick={() => void startScan("preview")}
                >
                  Bắt đầu quét &amp; xem trước
                </AppButton>
              }
            />
          </SectionCard>
        )
      )}

      {/* Large Page Preview Modal */}
      <AppModal
        open={Boolean(previewPage)}
        onClose={() => setPreviewPageId(null)}
        size="lg"
        title={
          previewPage
            ? `Xem chi tiết — Trang ${previewIndex + 1} / ${pages.length}`
            : "Xem chi tiết trang"
        }
        subtitle={
          previewPage
            ? `${previewPage.width} × ${previewPage.height} px · ${formatBytes(previewPage.size_bytes)} · Góc xoay ${previewPage.rotation}°`
            : undefined
        }
        footer={
          previewPage ? (
            <div className="ui-row-between">
              <div className="ui-row">
                <AppButton
                  variant="secondary"
                  size="sm"
                  leftIcon="chevron-left"
                  disabled={previewIndex <= 0}
                  onClick={() => {
                    if (previewIndex > 0) setPreviewPageId(pages[previewIndex - 1].page_id);
                  }}
                >
                  Trang trước
                </AppButton>
                <AppButton
                  variant="secondary"
                  size="sm"
                  rightIcon="chevron-right"
                  disabled={previewIndex >= pages.length - 1}
                  onClick={() => {
                    if (previewIndex < pages.length - 1) {
                      setPreviewPageId(pages[previewIndex + 1].page_id);
                    }
                  }}
                >
                  Trang sau
                </AppButton>
              </div>
              <div className="ui-row">
                <AppButton
                  variant="secondary"
                  size="sm"
                  leftIcon="rotate-ccw"
                  disabled={isScanning || patching}
                  onClick={() => void handleRotatePage(previewPage, 90)}
                >
                  Xoay 90°
                </AppButton>
                <AppButton
                  variant="secondary"
                  size="sm"
                  leftIcon={previewPage.excluded ? "eye" : "eye-off"}
                  disabled={isScanning || patching}
                  onClick={() => void handleToggleExclude(previewPage)}
                >
                  {previewPage.excluded ? "Khôi phục trang" : "Ẩn trang"}
                </AppButton>
                <AppButton variant="primary" size="sm" onClick={() => setPreviewPageId(null)}>
                  Đóng
                </AppButton>
              </div>
            </div>
          ) : undefined
        }
      >
        {previewPage && (
          <div className="scan-modal-stage">
            <img
              src={previewPage.preview_url}
              alt={`Xem lớn trang ${previewIndex + 1}`}
              className={`scan-modal-img scan-rot-${previewPage.rotation}`}
            />
          </div>
        )}
      </AppModal>

      {/* Brother A4 Print Modal */}
      <AppModal
        open={printModalOpen && Boolean(savedCard)}
        onClose={() => setPrintModalOpen(false)}
        size="sm"
        title="In tài liệu ra máy Brother A4"
        subtitle={savedCard?.filename}
        footer={
          <div className="ui-row-end">
            <AppButton
              variant="ghost"
              size="sm"
              onClick={() => setPrintModalOpen(false)}
            >
              Hủy
            </AppButton>
            <AppButton
              variant="primary"
              size="sm"
              leftIcon="printer"
              loading={printBusy}
              onClick={() => void handlePrintBrother()}
            >
              Gửi lệnh in A4
            </AppButton>
          </div>
        }
      >
        <div className="ui-stack">
          <FormGrid cols={2}>
            <FormField label="Chế độ in" htmlFor="scan-print-duplex">
              <select
                id="scan-print-duplex"
                className="ui-select"
                value={printDuplex}
                onChange={(e) => setPrintDuplex(e.target.value as "simplex" | "long")}
              >
                <option value="simplex">In 1 mặt (Simplex)</option>
                <option value="long">In 2 mặt lật cạnh dài (Duplex)</option>
              </select>
            </FormField>
            <FormField label="Số bản in" htmlFor="scan-print-copies">
              <input
                id="scan-print-copies"
                className="ui-input"
                type="number"
                min={1}
                max={20}
                value={printCopies}
                onChange={(e) => setPrintCopies(Math.max(1, Number(e.target.value) || 1))}
              />
            </FormField>
          </FormGrid>
        </div>
      </AppModal>
    </PageShell>
  );
}
