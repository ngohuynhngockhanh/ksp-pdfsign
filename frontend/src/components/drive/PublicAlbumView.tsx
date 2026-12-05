import { useMemo, useState } from "react";
import {
  api,
  type DriveAlbumFolder,
  type DriveAlbumMediaItem,
  type DrivePublicAlbumResponse,
} from "../../api";
import { AppButton, AppIcon, EmptyState, StatusBadge } from "../ui";
import { classifyDriveItem, parseAlbumDayFolderName, shortMonthLabel } from "./driveUtils";

export type AlbumSubTab = "timeline" | "albums";

export interface PublicAlbumViewProps {
  token: string;
  album: DrivePublicAlbumResponse;
  canZip: boolean;
  activeSubTab: AlbumSubTab;
  onChangeSubTab: (tab: AlbumSubTab) => void;
  selectedMonthId: number | null;
  selectedDayId: number | null;
  onSelectMonth: (monthId: number | null) => void;
  onSelectDay: (dayId: number | null) => void;
  onOpenLightbox: (items: DriveAlbumMediaItem[], index: number) => void;
  onOpenVideo: (item: DriveAlbumMediaItem) => void;
}

interface DayGroup {
  folderId: number;
  folderName: string;
  folderDescription: string;
  parentFolderName: string;
  items: DriveAlbumMediaItem[];
}

function AlbumCollage({
  thumbs,
  maxCount = 4,
  altPrefix,
}: {
  thumbs?: string[];
  maxCount?: number;
  altPrefix: string;
}) {
  const list = (thumbs || []).slice(0, maxCount);
  if (list.length === 0) {
    return (
      <div className="alb-collage alb-collage--empty" aria-hidden="true">
        <AppIcon name="image" size={28} />
      </div>
    );
  }
  const countCls = `alb-collage alb-collage--${Math.min(list.length, 4)}`;
  return (
    <div className={countCls}>
      {list.map((src, idx) => (
        <img
          key={`${src}-${idx}`}
          src={src}
          alt={idx === 0 ? altPrefix : ""}
          loading="lazy"
          decoding="async"
        />
      ))}
    </div>
  );
}

export function PublicAlbumView({
  token,
  album,
  canZip,
  activeSubTab,
  onChangeSubTab,
  selectedMonthId,
  selectedDayId,
  onSelectMonth,
  onSelectDay,
  onOpenLightbox,
  onOpenVideo,
}: PublicAlbumViewProps) {
  const [search, setSearch] = useState("");
  const [timelineMonthId, setTimelineMonthId] = useState<number | null>(null);
  const [expandedNotes, setExpandedNotes] = useState<Record<number, boolean>>({});

  const foldersById = useMemo(() => {
    const map = new Map<number, DriveAlbumFolder>();
    for (const f of album.folders) map.set(f.id, f);
    return map;
  }, [album.folders]);

  const depth1Folders = useMemo(
    () => album.folders.filter((f) => f.depth === 1),
    [album.folders],
  );
  const hasHierarchy = depth1Folders.length > 0;

  // Build parent -> subtree folder ID set for instant month filtering in Timeline
  const descendantMap = useMemo(() => {
    const childrenByParent = new Map<number, number[]>();
    for (const f of album.folders) {
      if (f.parent_id != null) {
        const arr = childrenByParent.get(f.parent_id) || [];
        arr.push(f.id);
        childrenByParent.set(f.parent_id, arr);
      }
    }
    const collect = (rootId: number): Set<number> => {
      const out = new Set<number>([rootId]);
      const stack = [rootId];
      while (stack.length > 0) {
        const cur = stack.pop()!;
        for (const ch of childrenByParent.get(cur) || []) {
          if (!out.has(ch)) {
            out.add(ch);
            stack.push(ch);
          }
        }
      }
      return out;
    };
    const res = new Map<number, Set<number>>();
    for (const m of depth1Folders) res.set(m.id, collect(m.id));
    return res;
  }, [album.folders, depth1Folders]);

  const timelineMedia = useMemo(() => {
    const q = search.trim().toLowerCase();
    const allowedIds =
      timelineMonthId != null ? descendantMap.get(timelineMonthId) ?? null : null;
    return album.media.filter((item) => {
      if (allowedIds && !allowedIds.has(item.folder_id)) return false;
      if (!q) return true;
      const hay = [
        item.display_name,
        item.original_filename,
        item.folder_name,
        item.parent_folder_name,
        item.folder_description,
        item.note,
        item.section_tag,
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [album.media, descendantMap, timelineMonthId, search]);

  const timelineImages = useMemo(
    () => timelineMedia.filter((it) => classifyDriveItem(it) === "image"),
    [timelineMedia],
  );

  const dayGroups = useMemo<DayGroup[]>(() => {
    const groups: DayGroup[] = [];
    const indexByFolder = new Map<number, number>();
    for (const item of timelineMedia) {
      let idx = indexByFolder.get(item.folder_id);
      if (idx === undefined) {
        idx = groups.length;
        indexByFolder.set(item.folder_id, idx);
        groups.push({
          folderId: item.folder_id,
          folderName: item.folder_name || album.folder.name,
          folderDescription: item.folder_description || "",
          parentFolderName: item.parent_folder_name || "",
          items: [],
        });
      }
      groups[idx].items.push(item);
    }
    return groups;
  }, [timelineMedia, album.folder.name]);

  function openMediaTile(scopeImages: DriveAlbumMediaItem[], item: DriveAlbumMediaItem) {
    if (classifyDriveItem(item) === "video") {
      onOpenVideo(item);
      return;
    }
    const idx = scopeImages.findIndex((img) => img.id === item.id);
    if (idx >= 0) onOpenLightbox(scopeImages, idx);
  }

  function renderPhotoGrid(items: DriveAlbumMediaItem[], scopeImages: DriveAlbumMediaItem[]) {
    return (
      <div className="alb-photo-grid">
        {items.map((item) => {
          const isVideo = classifyDriveItem(item) === "video";
          const thumbUrl =
            item.thumb_url ||
            (isVideo ? null : api.publicDriveItemThumbUrl(token, item.id, "sm"));
          const label = item.display_name || item.original_filename || "Ảnh";
          return (
            <AppButton
              key={item.id}
              variant="ghost"
              className="alb-tile"
              aria-label={isVideo ? `Phát video ${label}` : `Xem ảnh ${label}`}
              onClick={() => openMediaTile(scopeImages, item)}
            >
              {thumbUrl ? (
                <img src={thumbUrl} alt={label} loading="lazy" decoding="async" />
              ) : (
                <span className="alb-tile-fallback">
                  <AppIcon name="film" size={26} />
                </span>
              )}
              {isVideo && (
                <span className="alb-tile-play" aria-hidden="true">
                  <AppIcon name="play" size={16} />
                </span>
              )}
            </AppButton>
          );
        })}
      </div>
    );
  }

  const activeMonth = selectedMonthId != null ? foldersById.get(selectedMonthId) ?? null : null;
  const activeDay = selectedDayId != null ? foldersById.get(selectedDayId) ?? null : null;

  const monthChildDays = useMemo(() => {
    if (!activeMonth) return [];
    const q = search.trim().toLowerCase();
    return album.folders.filter((f) => {
      if (f.parent_id !== activeMonth.id) return false;
      if (!q) return true;
      const hay = `${f.name} ${f.description || ""}`.toLowerCase();
      return hay.includes(q);
    });
  }, [activeMonth, album.folders, search]);

  const dayDirectMedia = useMemo(() => {
    if (!activeDay) return [];
    const q = search.trim().toLowerCase();
    return album.media.filter((m) => {
      if (m.folder_id !== activeDay.id) return false;
      if (!q) return true;
      const hay = `${m.display_name} ${m.note || ""}`.toLowerCase();
      return hay.includes(q);
    });
  }, [activeDay, album.media, search]);

  const monthDirectMedia = useMemo(() => {
    if (!activeMonth) return [];
    return album.media.filter((m) => m.folder_id === activeMonth.id);
  }, [activeMonth, album.media]);

  return (
    <section className="alb-root ui-stack--sm" aria-label="Chế độ Album ảnh">
      {/* Sub-view Switcher & Cross-Album Search */}
      <div className="alb-toolbar">
        {hasHierarchy && (
          <div className="alb-subtabs" role="tablist" aria-label="Kiểu xem album">
            <AppButton
              variant={activeSubTab === "timeline" ? "primary" : "secondary"}
              size="sm"
              role="tab"
              aria-selected={activeSubTab === "timeline"}
              leftIcon="clock"
              onClick={() => onChangeSubTab("timeline")}
            >
              Dòng thời gian
            </AppButton>
            <AppButton
              variant={activeSubTab === "albums" ? "primary" : "secondary"}
              size="sm"
              role="tab"
              aria-selected={activeSubTab === "albums"}
              leftIcon="layers"
              onClick={() => onChangeSubTab("albums")}
            >
              Theo Tháng / Ngày
            </AppButton>
          </div>
        )}

        <div className="alb-search-wrap">
          <AppIcon name="search" size={15} className="alb-search-icon" aria-hidden />
          <input
            type="search"
            className="ui-input alb-search-input"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm hoạt động, ngày, lời cô…"
            aria-label="Tìm ảnh trong album"
          />
          {search && (
            <AppButton
              variant="ghost"
              size="sm"
              iconOnly
              leftIcon="x"
              className="alb-search-clear"
              aria-label="Xóa từ khóa tìm kiếm"
              onClick={() => setSearch("")}
            />
          )}
        </div>
      </div>

      {/* TAB 1: DÒNG THỜI GIAN (TIMELINE) */}
      {activeSubTab === "timeline" && (
        <div className="ui-stack--sm">
          {depth1Folders.length > 1 && (
            <nav className="alb-jump-strip" aria-label="Lọc nhanh theo tháng">
              <AppButton
                variant={timelineMonthId == null ? "primary" : "secondary"}
                size="sm"
                className="alb-jump-btn num"
                onClick={() => setTimelineMonthId(null)}
              >
                Tất cả ({album.media.length})
              </AppButton>
              {depth1Folders.map((mf) => {
                const count = mf.stats.images + mf.stats.videos;
                if (count === 0) return null;
                const isSelected = timelineMonthId === mf.id;
                return (
                  <AppButton
                    key={mf.id}
                    variant={isSelected ? "primary" : "secondary"}
                    size="sm"
                    className="alb-jump-btn num"
                    onClick={() => setTimelineMonthId(isSelected ? null : mf.id)}
                  >
                    {shortMonthLabel(mf.name)} ({count})
                  </AppButton>
                );
              })}
            </nav>
          )}

          {dayGroups.length === 0 ? (
            <EmptyState
              icon="image"
              title="Không có ảnh phù hợp"
              description={
                search
                  ? "Thử xóa từ khóa tìm kiếm hoặc chuyển sang tháng khác."
                  : "Chưa có hình ảnh nào trong mục này."
              }
              action={
                (search || timelineMonthId != null) && (
                  <AppButton
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setSearch("");
                      setTimelineMonthId(null);
                    }}
                  >
                    Xem tất cả ảnh
                  </AppButton>
                )
              }
            />
          ) : (
            <div className="alb-timeline-list">
              {dayGroups.map((group) => {
                const parsed = parseAlbumDayFolderName(group.folderName);
                const desc = group.folderDescription.trim();
                const showDesc = Boolean(
                  desc && desc.toLowerCase() !== parsed.title.toLowerCase(),
                );
                const isExpanded = Boolean(expandedNotes[group.folderId]);
                return (
                  <article key={group.folderId} className="alb-day-section">
                    <header className="alb-day-head">
                      <div className="alb-day-head-main">
                        <div className="alb-day-kicker">
                          {parsed.dateLabel && (
                            <StatusBadge tone="brand" icon="calendar" size="sm" className="num">
                              {parsed.dateLabel}
                            </StatusBadge>
                          )}
                          {group.parentFolderName && (
                            <span className="alb-day-month ui-muted">
                              {shortMonthLabel(group.parentFolderName)}
                            </span>
                          )}
                          <span className="alb-day-count ui-muted num">
                            {group.items.length} ảnh
                          </span>
                        </div>
                        <h3 className="alb-day-title">{parsed.title}</h3>
                      </div>

                      {canZip && (
                        <a
                          className="ui-btn ui-btn--ghost ui-btn--sm ui-btn--icon-only"
                          href={api.publicDriveZipUrl(token, group.folderId)}
                          title={`Tải ảnh ngày ${parsed.dateLabel || parsed.title} (.zip)`}
                          aria-label={`Tải album ngày ${parsed.dateLabel || parsed.title}`}
                        >
                          <AppIcon name="download" size={16} />
                        </a>
                      )}
                    </header>

                    {showDesc && (
                      <div className="alb-day-story">
                        <p className={isExpanded ? "alb-day-note is-open" : "alb-day-note"}>
                          {desc}
                        </p>
                        {desc.length > 110 && (
                          <AppButton
                            variant="ghost"
                            size="sm"
                            className="alb-note-toggle"
                            onClick={() =>
                              setExpandedNotes((prev) => ({
                                ...prev,
                                [group.folderId]: !prev[group.folderId],
                              }))
                            }
                          >
                            {isExpanded ? "Thu gọn" : "Xem lời cô"}
                          </AppButton>
                        )}
                      </div>
                    )}

                    {renderPhotoGrid(group.items, timelineImages)}
                  </article>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: THEO THÁNG / NGÀY */}
      {activeSubTab === "albums" && (
        <div className="ui-stack--sm">
          {/* Level 2: Inside a Day Album */}
          {activeDay ? (
            <div className="ui-stack--sm">
              {(() => {
                const parsed = parseAlbumDayFolderName(activeDay.name);
                const parentMonth =
                  activeDay.parent_id != null
                    ? foldersById.get(activeDay.parent_id) ?? null
                    : null;
                const dayImages = dayDirectMedia.filter(
                  (it) => classifyDriveItem(it) === "image",
                );
                return (
                  <>
                    <div className="alb-sub-nav">
                      <AppButton
                        variant="secondary"
                        size="sm"
                        leftIcon="arrow-left"
                        onClick={() => onSelectDay(null)}
                      >
                        {parentMonth ? shortMonthLabel(parentMonth.name) : "Quay lại"}
                      </AppButton>
                      <div className="alb-sub-nav-title">
                        <strong>{parsed.dateLabel || activeDay.name}</strong>
                        <span className="ui-muted num">{dayDirectMedia.length} ảnh</span>
                      </div>
                      {canZip && (
                        <a
                          className="ui-btn ui-btn--primary ui-btn--sm"
                          href={api.publicDriveZipUrl(token, activeDay.id)}
                        >
                          <AppIcon name="download" size={14} />
                          <span>Tải ngày</span>
                        </a>
                      )}
                    </div>

                    <div className="alb-story-banner">
                      <h3 className="alb-day-title">{parsed.title}</h3>
                      {activeDay.description && (
                        <p className="alb-day-note is-open">{activeDay.description}</p>
                      )}
                    </div>

                    {dayDirectMedia.length === 0 ? (
                      <EmptyState
                        icon="image"
                        title="Không có ảnh trong ngày này"
                        description="Thử xóa từ khóa tìm kiếm hoặc chọn ngày khác."
                      />
                    ) : (
                      renderPhotoGrid(dayDirectMedia, dayImages)
                    )}
                  </>
                );
              })()}
            </div>
          ) : activeMonth ? (
            /* Level 1: Inside a Month -> Daily Story Cards */
            <div className="ui-stack--sm">
              <div className="alb-sub-nav">
                <AppButton
                  variant="secondary"
                  size="sm"
                  leftIcon="arrow-left"
                  onClick={() => onSelectMonth(null)}
                >
                  Tất cả tháng
                </AppButton>
                <div className="alb-sub-nav-title">
                  <strong>{activeMonth.name}</strong>
                  <span className="ui-muted num">
                    {monthChildDays.length > 0
                      ? `${monthChildDays.length} ngày · ${activeMonth.stats.images} ảnh`
                      : `${activeMonth.stats.images} ảnh`}
                  </span>
                </div>
                {canZip && (
                  <a
                    className="ui-btn ui-btn--primary ui-btn--sm"
                    href={api.publicDriveZipUrl(token, activeMonth.id)}
                  >
                    <AppIcon name="download" size={14} />
                    <span>Tải tháng</span>
                  </a>
                )}
              </div>

              {monthChildDays.length > 0 && (
                <div className="alb-story-grid">
                  {monthChildDays.map((day) => {
                    const parsed = parseAlbumDayFolderName(day.name);
                    return (
                      <AppButton
                        key={day.id}
                        variant="ghost"
                        className="alb-story-card"
                        onClick={() => onSelectDay(day.id)}
                      >
                        <div className="alb-story-cover">
                          <AlbumCollage
                            thumbs={day.preview_thumbs}
                            maxCount={3}
                            altPrefix={parsed.title}
                          />
                        </div>
                        <div className="alb-story-body">
                          <div className="alb-story-top">
                            {parsed.dateLabel && (
                              <StatusBadge tone="brand" icon="calendar" size="sm" className="num">
                                {parsed.dateLabel}
                              </StatusBadge>
                            )}
                            <span className="ui-muted num">{day.stats.images} ảnh</span>
                          </div>
                          <strong className="alb-story-title">{parsed.title}</strong>
                          {day.description && (
                            <span className="alb-story-desc">{day.description}</span>
                          )}
                        </div>
                      </AppButton>
                    );
                  })}
                </div>
              )}

              {monthDirectMedia.length > 0 &&
                renderPhotoGrid(
                  monthDirectMedia,
                  monthDirectMedia.filter((it) => classifyDriveItem(it) === "image"),
                )}
            </div>
          ) : (
            /* Level 0: Month Collage Grid */
            <div className="alb-folder-grid">
              {depth1Folders
                .filter((f) =>
                  !search.trim()
                    ? true
                    : `${f.name} ${f.description || ""}`
                        .toLowerCase()
                        .includes(search.trim().toLowerCase()),
                )
                .map((mf) => (
                  <AppButton
                    key={mf.id}
                    variant="ghost"
                    className="alb-folder-card"
                    onClick={() => onSelectMonth(mf.id)}
                  >
                    <div className="alb-folder-cover">
                      <AlbumCollage thumbs={mf.preview_thumbs} maxCount={4} altPrefix={mf.name} />
                    </div>
                    <div className="alb-folder-meta">
                      <strong className="alb-folder-name">{mf.name}</strong>
                      <span className="ui-muted num">
                        {mf.stats.subfolder_count > 0 ? `${mf.stats.subfolder_count} ngày · ` : ""}
                        {mf.stats.images} ảnh
                      </span>
                    </div>
                  </AppButton>
                ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
