import { useCallback, useEffect, useRef, useState } from "react";
import type { DriveItem } from "../../api";
import { AppButton, AppIcon, AppModal, StatusBadge, useToast } from "../ui";
import { formatBytes } from "./driveUtils";
import {
  buildUrlWithFileParam,
  copyShareUrlToClipboard,
  syncFileQueryParam,
} from "./driveShareLink";

export interface MediaLightboxCaptionMeta {
  dateLabel?: string;
  albumName?: string;
  parentAlbumName?: string;
  note?: string;
}

export interface MediaLightboxProps {
  images: DriveItem[];
  index: number;
  onChangeIndex: (nextIndex: number) => void;
  onClose: () => void;
  getViewUrl: (item: DriveItem) => string;
  getDownloadUrl: (item: DriveItem) => string;
  getThumbUrl?: (item: DriveItem) => string | null;
  getPreviewUrl?: (item: DriveItem) => string | null;
  getCaptionMeta?: (item: DriveItem) => MediaLightboxCaptionMeta | null;
  getShareUrl?: (item: DriveItem) => string;
  syncFileQuery?: boolean;
  canDownload?: boolean;
  albumTitle?: string;
}

interface TouchGestureState {
  mode: "none" | "tap_or_swipe" | "pan" | "pinch";
  axis: "x" | "y" | null;
  startX: number;
  startY: number;
  lastX: number;
  lastY: number;
  startTime: number;
  startPanX: number;
  startPanY: number;
  pinchDist: number;
  pinchScale: number;
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

function touchDistance(t1: Touch, t2: Touch): number {
  const dx = t1.clientX - t2.clientX;
  const dy = t1.clientY - t2.clientY;
  return Math.hypot(dx, dy);
}

export function MediaLightbox({
  images,
  index,
  onChangeIndex,
  onClose,
  getViewUrl,
  getDownloadUrl,
  getThumbUrl,
  getPreviewUrl,
  getCaptionMeta,
  getShareUrl,
  syncFileQuery = false,
  canDownload = true,
  albumTitle,
}: MediaLightboxProps) {
  const toast = useToast();
  const [zoomScale, setZoomScale] = useState(1);
  const [chromeVisible, setChromeVisible] = useState(true);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const [hiResReadyIdx, setHiResReadyIdx] = useState<number>(-1);
  const copyTimerRef = useRef<number | null>(null);

  const stageRef = useRef<HTMLDivElement | null>(null);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const backdropRef = useRef<HTMLDivElement | null>(null);
  const activeThumbRef = useRef<HTMLButtonElement | null>(null);

  const scaleRef = useRef(1);
  const panRef = useRef({ x: 0, y: 0 });
  const rafRef = useRef<number | null>(null);
  const tapTimerRef = useRef<number | null>(null);
  const lastTapRef = useRef<{ time: number; x: number; y: number }>({
    time: 0,
    x: 0,
    y: 0,
  });
  const gestureRef = useRef<TouchGestureState>({
    mode: "none",
    axis: null,
    startX: 0,
    startY: 0,
    lastX: 0,
    lastY: 0,
    startTime: 0,
    startPanX: 0,
    startPanY: 0,
    pinchDist: 0,
    pinchScale: 1,
  });

  const pushedHistoryRef = useRef(false);
  const closedByPopRef = useRef(false);
  const currentIdRef = useRef<number | null>(null);

  const open = index >= 0 && index < images.length;
  const current = open ? images[index] : null;
  currentIdRef.current = current?.id ?? null;
  const hasPrev = index > 0;
  const hasNext = index < images.length - 1;

  const applyTransform = useCallback(
    (tx: number, ty: number, scale: number, animate = false, backdropOpacity = "") => {
      const doWrite = () => {
        if (trackRef.current) {
          trackRef.current.style.transition = animate
            ? "transform 240ms cubic-bezier(0.22, 1, 0.36, 1)"
            : "none";
          trackRef.current.style.transform = `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${scale.toFixed(3)})`;
        }
        if (backdropRef.current) {
          backdropRef.current.style.transition = animate ? "opacity 220ms ease" : "none";
          backdropRef.current.style.opacity = backdropOpacity;
        }
      };
      if (rafRef.current != null) {
        window.cancelAnimationFrame(rafRef.current);
      }
      if (animate) {
        doWrite();
      } else {
        rafRef.current = window.requestAnimationFrame(doWrite);
      }
    },
    [],
  );

  const clampPan = useCallback((x: number, y: number, scale: number) => {
    if (scale <= 1.01) return { x: 0, y: 0 };
    const rect = stageRef.current?.getBoundingClientRect();
    const vw = rect?.width || window.innerWidth;
    const vh = rect?.height || window.innerHeight;
    const maxX = Math.max(0, (vw * (scale - 1)) / 2 + 24);
    const maxY = Math.max(0, (vh * (scale - 1)) / 2 + 24);
    return { x: clamp(x, -maxX, maxX), y: clamp(y, -maxY, maxY) };
  }, []);

  const setZoomTo = useCallback(
    (nextScale: number, cx = 0, cy = 0, animate = true) => {
      const clamped = clamp(nextScale, 1, 4);
      let nextPan = { x: 0, y: 0 };
      if (clamped > 1.01) {
        const rect = stageRef.current?.getBoundingClientRect();
        const midX = (rect?.left ?? 0) + (rect?.width ?? window.innerWidth) / 2;
        const midY = (rect?.top ?? 0) + (rect?.height ?? window.innerHeight) / 2;
        const offsetX = cx ? midX - cx : panRef.current.x;
        const offsetY = cy ? midY - cy : panRef.current.y;
        const factor = cx ? clamped - 1 : clamped / Math.max(1, scaleRef.current);
        nextPan = clampPan(
          cx ? offsetX * factor * 0.65 : offsetX * factor,
          cy ? offsetY * factor * 0.65 : offsetY * factor,
          clamped,
        );
      }
      scaleRef.current = clamped;
      panRef.current = nextPan;
      setZoomScale(clamped);
      applyTransform(nextPan.x, nextPan.y, clamped, animate);
    },
    [applyTransform, clampPan],
  );

  const handleClose = useCallback(() => {
    if (sheetOpen) {
      setSheetOpen(false);
      return;
    }
    onClose();
  }, [sheetOpen, onClose]);

  // Reset transform when changing photo
  useEffect(() => {
    scaleRef.current = 1;
    panRef.current = { x: 0, y: 0 };
    setZoomScale(1);
    setHiResReadyIdx(-1);
    setCopiedLink(false);
    applyTransform(0, 0, 1, false, "");
  }, [index, applyTransform]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current != null) window.clearTimeout(copyTimerRef.current);
    };
  }, []);

  // Center active thumbnail in filmstrip
  useEffect(() => {
    if (!open || !chromeVisible) return;
    activeThumbRef.current?.scrollIntoView({
      inline: "center",
      block: "nearest",
      behavior: "smooth",
    });
  }, [open, index, chromeVisible]);

  // Browser Back button closes Lightbox cleanly on smartphones.
  // When syncFileQuery is enabled, Entry #0 is guaranteed free of `?file=` before
  // Entry #1 (`kspLightbox: true`) is pushed with `?file=<currentId>`, so closing
  // via `×` (history.back) or Browser Back always restores a clean URL.
  useEffect(() => {
    if (!open) return;
    closedByPopRef.current = false;
    const prevState = window.history.state;
    if (!prevState?.kspLightbox) {
      if (syncFileQuery) {
        syncFileQueryParam(null);
      }
      const nextUrl =
        syncFileQuery && currentIdRef.current != null
          ? buildUrlWithFileParam(window.location.href, currentIdRef.current)
          : "";
      window.history.pushState({ ...(prevState || {}), kspLightbox: true }, "", nextUrl);
      pushedHistoryRef.current = true;
    } else if (syncFileQuery && currentIdRef.current != null) {
      syncFileQueryParam(currentIdRef.current);
    }
    const onPopState = () => {
      if (pushedHistoryRef.current) {
        pushedHistoryRef.current = false;
        closedByPopRef.current = true;
        onClose();
      }
    };
    window.addEventListener("popstate", onPopState);
    return () => {
      window.removeEventListener("popstate", onPopState);
      if (pushedHistoryRef.current && !closedByPopRef.current && window.history.state?.kspLightbox) {
        pushedHistoryRef.current = false;
        window.history.back();
      }
    };
  }, [open, onClose, syncFileQuery]);

  // Dynamic theme-color while immersive viewer is open
  useEffect(() => {
    if (!open) return;
    const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
    const prev = meta?.content ?? "";
    const lbBg = window
      .getComputedStyle(document.documentElement)
      .getPropertyValue("--lb-bg")
      .trim();
    if (meta && lbBg) meta.content = lbBg;
    return () => {
      if (meta && prev) meta.content = prev;
    };
  }, [open]);

  // Preload adjacent medium/view images (debounced, respecting Data Saver)
  useEffect(() => {
    if (!open) return;
    const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    if (conn?.saveData) return;

    const timer = window.setTimeout(() => {
      for (const adj of [index - 1, index + 1]) {
        if (adj < 0 || adj >= images.length) continue;
        const item = images[adj];
        const url =
          getPreviewUrl?.(item) || item.preview_url || getViewUrl(item);
        if (url) {
          const pre = new Image();
          pre.decoding = "async";
          pre.src = url;
        }
      }
    }, 150);
    return () => window.clearTimeout(timer);
  }, [open, index, images, getPreviewUrl, getViewUrl]);

  // Keyboard shortcuts
  useEffect(() => {
    if (!open) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "ArrowLeft" && index > 0) {
        ev.preventDefault();
        onChangeIndex(index - 1);
      } else if (ev.key === "ArrowRight" && index < images.length - 1) {
        ev.preventDefault();
        onChangeIndex(index + 1);
      } else if (ev.key === "Home" && index !== 0) {
        ev.preventDefault();
        onChangeIndex(0);
      } else if (ev.key === "End" && index !== images.length - 1) {
        ev.preventDefault();
        onChangeIndex(images.length - 1);
      } else if (ev.key === "+" || ev.key === "=") {
        ev.preventDefault();
        setZoomTo(scaleRef.current + 0.75);
      } else if (ev.key === "-") {
        ev.preventDefault();
        setZoomTo(scaleRef.current - 0.75);
      } else if (ev.key === "0") {
        ev.preventDefault();
        setZoomTo(1);
      } else if (ev.key.toLowerCase() === "i") {
        ev.preventDefault();
        setSheetOpen((s) => !s);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, index, images.length, onChangeIndex, setZoomTo]);

  useEffect(() => {
    return () => {
      if (tapTimerRef.current != null) window.clearTimeout(tapTimerRef.current);
      if (rafRef.current != null) window.cancelAnimationFrame(rafRef.current);
    };
  }, []);

  if (!current) return null;

  const capMeta = getCaptionMeta?.(current) || null;
  const dims =
    current.media_meta?.width && current.media_meta?.height
      ? `${current.media_meta.width}×${current.media_meta.height}`
      : null;
  const station = current.media_meta?.station_code
    ? `Trạm ${current.media_meta.station_code}`
    : null;
  const contextLine =
    capMeta?.dateLabel && capMeta?.albumName
      ? `${capMeta.dateLabel} · ${capMeta.albumName}`
      : capMeta?.albumName ||
        station ||
        current.display_name ||
        current.original_filename;
  const noteText = (capMeta?.note ?? current.note ?? "").trim();
  const displaySrc =
    getPreviewUrl?.(current) || current.preview_url || getViewUrl(current);
  const thumbSrc = getThumbUrl?.(current) ?? current.thumb_url ?? null;
  const downloadHref = getDownloadUrl(current);

  async function handleCopyLink() {
    if (!current) return;
    const targetUrl = getShareUrl?.(current) || window.location.href;
    const ok = await copyShareUrlToClipboard(targetUrl);
    if (ok) {
      setCopiedLink(true);
      toast.success("Đã sao chép link ảnh.");
      if (copyTimerRef.current != null) window.clearTimeout(copyTimerRef.current);
      copyTimerRef.current = window.setTimeout(() => {
        setCopiedLink(false);
        copyTimerRef.current = null;
      }, 2200);
    } else {
      toast.error("Không thể sao chép liên kết. Vui lòng thử lại.");
    }
  }

  async function handleShare() {
    if (!current || sharing) return;
    const fileTitle = current.display_name || current.original_filename || "Ảnh kỷ niệm";
    const shareTargetUrl = getShareUrl?.(current) || window.location.href;
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      setSharing(true);
      try {
        if (canDownload) {
          const res = await fetch(getViewUrl(current), { credentials: "include" });
          if (res.ok) {
            const blob = await res.blob();
            const mime = blob.type || current.mime_type || "image/jpeg";
            const fname = current.original_filename || `${fileTitle}.jpg`;
            const file = new File([blob], fname, { type: mime });
            if (typeof navigator.canShare === "function" && navigator.canShare({ files: [file] })) {
              await navigator.share({
                files: [file],
                title: albumTitle || fileTitle,
                text: noteText || contextLine,
              });
              return;
            }
          }
        }
        await navigator.share({
          title: albumTitle || fileTitle,
          text: noteText || contextLine,
          url: shareTargetUrl,
        });
        return;
      } catch (err) {
        if ((err as DOMException)?.name === "AbortError") return;
      } finally {
        setSharing(false);
      }
    }

    await handleCopyLink();
  }

  function handleTouchStart(ev: React.TouchEvent<HTMLDivElement>) {
    if (ev.touches.length === 2) {
      if (tapTimerRef.current != null) {
        window.clearTimeout(tapTimerRef.current);
        tapTimerRef.current = null;
      }
      const dist = touchDistance(
        ev.touches[0] as unknown as Touch,
        ev.touches[1] as unknown as Touch,
      );
      gestureRef.current = {
        ...gestureRef.current,
        mode: "pinch",
        axis: null,
        pinchDist: Math.max(10, dist),
        pinchScale: scaleRef.current,
        startPanX: panRef.current.x,
        startPanY: panRef.current.y,
      };
      return;
    }

    if (ev.touches.length !== 1) return;
    const t = ev.touches[0];
    gestureRef.current = {
      mode: scaleRef.current > 1.02 ? "pan" : "tap_or_swipe",
      axis: null,
      startX: t.clientX,
      startY: t.clientY,
      lastX: t.clientX,
      lastY: t.clientY,
      startTime: Date.now(),
      startPanX: panRef.current.x,
      startPanY: panRef.current.y,
      pinchDist: 0,
      pinchScale: scaleRef.current,
    };
  }

  function handleTouchMove(ev: React.TouchEvent<HTMLDivElement>) {
    const g = gestureRef.current;
    if (g.mode === "pinch" && ev.touches.length === 2) {
      const dist = touchDistance(
        ev.touches[0] as unknown as Touch,
        ev.touches[1] as unknown as Touch,
      );
      const nextScale = clamp(g.pinchScale * (dist / g.pinchDist), 0.85, 4);
      scaleRef.current = nextScale;
      const clampedPan = clampPan(g.startPanX, g.startPanY, nextScale);
      panRef.current = clampedPan;
      applyTransform(clampedPan.x, clampedPan.y, nextScale, false);
      return;
    }

    if (ev.touches.length !== 1) return;
    const t = ev.touches[0];
    const dx = t.clientX - g.startX;
    const dy = t.clientY - g.startY;
    g.lastX = t.clientX;
    g.lastY = t.clientY;

    if (g.mode === "pan") {
      const clampedPan = clampPan(g.startPanX + dx, g.startPanY + dy, scaleRef.current);
      panRef.current = clampedPan;
      applyTransform(clampedPan.x, clampedPan.y, scaleRef.current, false);
      return;
    }

    if (g.mode !== "tap_or_swipe") return;
    if (!g.axis && (Math.abs(dx) > 8 || Math.abs(dy) > 8)) {
      if (Math.abs(dx) > Math.abs(dy) * 1.15) g.axis = "x";
      else if (dy > 6 && Math.abs(dy) > Math.abs(dx) * 1.2) g.axis = "y";
    }

    if (g.axis === "x") {
      const atEdge = (dx > 0 && !hasPrev) || (dx < 0 && !hasNext);
      const tx = atEdge ? dx * 0.3 : dx;
      applyTransform(tx, 0, 1, false);
    } else if (g.axis === "y" && dy > 0) {
      const sc = Math.max(0.82, 1 - dy / 1400);
      const op = String(Math.max(0.25, 1 - dy / 420).toFixed(2));
      applyTransform(0, dy * 0.9, sc, false, op);
    }
  }

  function handleTouchEnd(ev: React.TouchEvent<HTMLDivElement>) {
    const g = gestureRef.current;
    if (g.mode === "pinch") {
      if (ev.touches.length < 2) {
        if (scaleRef.current < 1.08) {
          setZoomTo(1, 0, 0, true);
        } else {
          setZoomScale(scaleRef.current);
        }
        g.mode = "none";
      }
      return;
    }

    if (g.mode === "pan") {
      g.mode = "none";
      return;
    }

    if (g.mode !== "tap_or_swipe") return;
    const dx = g.lastX - g.startX;
    const dy = g.lastY - g.startY;
    const elapsed = Math.max(1, Date.now() - g.startTime);

    if (g.axis === "x") {
      const vx = dx / elapsed;
      const thresh = Math.min(88, window.innerWidth * 0.22);
      if ((dx > thresh || vx > 0.45) && hasPrev) {
        onChangeIndex(index - 1);
      } else if ((dx < -thresh || vx < -0.45) && hasNext) {
        onChangeIndex(index + 1);
      } else {
        applyTransform(0, 0, 1, true, "");
      }
      g.mode = "none";
      return;
    }

    if (g.axis === "y") {
      const vy = dy / elapsed;
      if (dy > 110 || vy > 0.55) {
        applyTransform(0, 0, 1, false, "");
        onClose();
      } else {
        applyTransform(0, 0, 1, true, "");
      }
      g.mode = "none";
      return;
    }

    // Short tap: detect double-tap zoom vs single-tap chrome toggle
    if (Math.hypot(dx, dy) < 12) {
      const now = Date.now();
      const prevTap = lastTapRef.current;
      const isDoubleTap =
        now - prevTap.time < 280 &&
        Math.hypot(g.lastX - prevTap.x, g.lastY - prevTap.y) < 32;

      if (isDoubleTap) {
        if (tapTimerRef.current != null) {
          window.clearTimeout(tapTimerRef.current);
          tapTimerRef.current = null;
        }
        lastTapRef.current = { time: 0, x: 0, y: 0 };
        setZoomTo(scaleRef.current > 1.2 ? 1 : 2.5, g.lastX, g.lastY, true);
      } else {
        lastTapRef.current = { time: now, x: g.lastX, y: g.lastY };
        if (tapTimerRef.current != null) window.clearTimeout(tapTimerRef.current);
        tapTimerRef.current = window.setTimeout(() => {
          setChromeVisible((v) => !v);
          tapTimerRef.current = null;
        }, 250);
      }
    }
    g.mode = "none";
  }

  return (
    <AppModal
      open={open}
      onClose={handleClose}
      variant="immersive"
      backdropRef={backdropRef}
      ariaLabel={`Xem ảnh ${index + 1} trên ${images.length}`}
      title={contextLine}
    >
      <div className="alb-lb" data-chrome={chromeVisible ? "on" : "off"}>
        <span className="sr-only" aria-live="polite">
          Ảnh {index + 1} trên {images.length}: {contextLine}
        </span>

        {/* Top Floating Bar */}
        <header className="alb-lb-top">
          <div className="alb-lb-meta">
            <StatusBadge tone="info" icon="image" size="sm" className="num">
              {index + 1} / {images.length}
            </StatusBadge>
            <div className="alb-lb-title-wrap">
              <strong className="alb-lb-title ui-truncate">{contextLine}</strong>
              {capMeta?.parentAlbumName && (
                <span className="alb-lb-sub ui-truncate">{capMeta.parentAlbumName}</span>
              )}
            </div>
          </div>
          <div className="alb-lb-top-acts">
            {getShareUrl && (
              <AppButton
                variant="secondary"
                size="sm"
                iconOnly
                leftIcon={copiedLink ? "check" : "link"}
                className="alb-lb-close"
                aria-label={copiedLink ? "Đã sao chép link ảnh" : "Sao chép link ảnh"}
                title={copiedLink ? "Đã sao chép" : "Sao chép link ảnh"}
                onClick={() => void handleCopyLink()}
              />
            )}
            <AppButton
              variant="secondary"
              size="sm"
              iconOnly
              leftIcon="x"
              className="alb-lb-close"
              aria-label="Đóng hộp thoại"
              onClick={onClose}
            />
          </div>
        </header>

        {/* Full-bleed Gesture Stage */}
        <div
          ref={stageRef}
          className="alb-lb-stage"
          onTouchStart={handleTouchStart}
          onTouchMove={handleTouchMove}
          onTouchEnd={handleTouchEnd}
          onDoubleClick={(e) =>
            setZoomTo(scaleRef.current > 1.2 ? 1 : 2.5, e.clientX, e.clientY, true)
          }
        >
          {hasPrev && (
            <AppButton
              variant="secondary"
              size="md"
              iconOnly
              leftIcon="chevron-left"
              className="alb-lb-arrow alb-lb-arrow--prev"
              aria-label="Ảnh trước"
              onClick={() => onChangeIndex(index - 1)}
            />
          )}

          <div ref={trackRef} className="alb-lb-track">
            {thumbSrc && hiResReadyIdx !== index && (
              <img
                src={thumbSrc}
                alt=""
                aria-hidden="true"
                className="alb-lb-img alb-lb-img--thumb"
                draggable={false}
              />
            )}
            <img
              key={current.id}
              src={displaySrc}
              alt={current.display_name || current.original_filename}
              className={`alb-lb-img${hiResReadyIdx === index || !thumbSrc ? " is-ready" : ""}`}
              draggable={false}
              onLoad={() => setHiResReadyIdx(index)}
            />
          </div>

          {hasNext && (
            <AppButton
              variant="secondary"
              size="md"
              iconOnly
              leftIcon="chevron-right"
              className="alb-lb-arrow alb-lb-arrow--next"
              aria-label="Ảnh tiếp theo"
              onClick={() => onChangeIndex(index + 1)}
            />
          )}
        </div>

        {/* Expandable Caption / Info Sheet */}
        {sheetOpen && (
          <section className="alb-lb-sheet" aria-label="Thông tin ảnh">
            <div className="alb-lb-sheet-head">
              <strong>Thông tin & lời nhắn</strong>
              <AppButton
                variant="ghost"
                size="sm"
                iconOnly
                leftIcon="x"
                aria-label="Ẩn thông tin"
                onClick={() => setSheetOpen(false)}
              />
            </div>
            {noteText && <p className="alb-lb-note">{noteText}</p>}
            <div className="alb-lb-specs">
              <span>{current.original_filename || current.display_name}</span>
              {dims && <span className="num">{dims} px</span>}
              <span className="num">{formatBytes(current.file_size)}</span>
              {station && <span>{station}</span>}
            </div>
          </section>
        )}

        {/* Bottom Thumb-Zone Dock */}
        <footer className="alb-lb-dock">
          {noteText && !sheetOpen && (
            <AppButton
              variant="ghost"
              size="sm"
              className="alb-lb-caption-bar"
              leftIcon="message-square"
              onClick={() => setSheetOpen(true)}
            >
              <span className="alb-lb-caption-txt ui-truncate">{noteText}</span>
            </AppButton>
          )}

          {images.length > 1 && (
            <div className="alb-lb-strip" role="listbox" aria-label="Chọn nhanh ảnh">
              {images.map((img, i) => {
                const tUrl = getThumbUrl?.(img) ?? img.thumb_url ?? getViewUrl(img);
                const isActive = i === index;
                return (
                  <AppButton
                    key={img.id}
                    ref={isActive ? activeThumbRef : undefined}
                    variant="ghost"
                    size="sm"
                    role="option"
                    aria-selected={isActive}
                    aria-label={`Ảnh ${i + 1}`}
                    className={`alb-lb-thumb-btn${isActive ? " is-active" : ""}`}
                    onClick={() => onChangeIndex(i)}
                  >
                    <img src={tUrl} alt="" loading="lazy" decoding="async" />
                  </AppButton>
                );
              })}
            </div>
          )}

          <div className="alb-lb-actions">
            {canDownload && (
              <a
                className="ui-btn ui-btn--primary ui-btn--sm alb-lb-act"
                href={downloadHref}
                download={current.original_filename || undefined}
              >
                <AppIcon name="download" size={16} />
                <span>Lưu ảnh</span>
              </a>
            )}
            <AppButton
              variant="secondary"
              size="sm"
              leftIcon="share"
              loading={sharing}
              className="alb-lb-act"
              onClick={() => void handleShare()}
            >
              Chia sẻ
            </AppButton>
            <AppButton
              variant={sheetOpen ? "primary" : "secondary"}
              size="sm"
              leftIcon="info"
              className="alb-lb-act"
              onClick={() => setSheetOpen((s) => !s)}
            >
              {noteText ? "Lời cô" : "Chi tiết"}
            </AppButton>
            <AppButton
              variant={zoomScale > 1.2 ? "primary" : "secondary"}
              size="sm"
              leftIcon={zoomScale > 1.2 ? "zoom-out" : "zoom-in"}
              className="alb-lb-act"
              onClick={() => setZoomTo(zoomScale > 1.2 ? 1 : 2.5)}
            >
              {zoomScale > 1.2 ? "Thu vừa" : "Phóng to"}
            </AppButton>
          </div>
        </footer>
      </div>
    </AppModal>
  );
}
