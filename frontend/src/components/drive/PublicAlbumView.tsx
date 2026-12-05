import { useMemo, useState } from "react";
import {
  api,
  type DriveAlbumFolder,
  type DriveAlbumMediaItem,
  type DrivePublicAlbumResponse,
} from "../../api";
import { AppButton, AppIcon, EmptyState, StatusBadge } from "../ui";
import {
  classifyDriveItem,
  cleanAlbumNote,
  cleanVideoDisplayTitle,
  formatAlbumDayLabel,
  formatAlbumMediaCount,
  parseAlbumDayFolderName,
  shortMonthLabel,
} from "./driveUtils";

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
  const [failedThumbs, setFailedThumbs] = useState<Record<number, boolean>>({});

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
    const count = items.length;
    const allVideos = count > 0 && items.every((it) => classifyDriveItem(it) === "video");
    let variantCls = "alb-photo-grid--many";
    if (count === 1) {
      variantCls = allVideos ? "alb-photo-grid--video-solo" : "alb-photo-grid--1";
    } else if (count === 2) {
      variantCls = "alb-photo-grid--2";
    } else if (count === 3) {
      variantCls = "alb-photo-grid--3";
    } else if (count === 4) {
      variantCls = "alb-photo-grid--4";
    }

    return (
      <div className={`alb-photo-grid ${variantCls}`}>
        {items.map((item) => {
          const isVideo = classifyDriveItem(item) === "video";
          const thumbUrl =
            item.thumb_url || api.publicDriveItemThumbUrl(token, item.id, "sm");
          const label = isVideo
            ? cleanVideoDisplayTitle(item.display_name || item.original_filename, item.note)
            : item.display_name || item.original_filename || "Ảnh";
          const isPortrait = (item.height ?? 0) > (item.width ?? 0);
          const orientCls =
            count === 1 && !isVideo
              ? isPortrait
                ? "alb-tile--portrait"
                : "alb-tile--landscape"
              : "";
          const isFailed = Boolean(failedThumbs[item.id]);
          return (
            <AppButton
              key={item.id}
              variant="ghost"
              className={`alb-tile ${orientCls}`.trim()}
              aria-label={isVideo ? `Phát video ${label}` : `Xem ảnh ${label}`}
              onClick={() => openMediaTile(scopeImages, item)}
            >
              {thumbUrl && !isFailed ? (
                <img
                  src={thumbUrl}
                  alt={label}
                  className="alb-tile-img"
                  loading="lazy"
                  decoding="async"
                  onError={() =>
                    setFailedThumbs((prev) => ({ ...prev, [item.id]: true }))
                  }
                />
              ) : (
                <span className="alb-tile-fallback" aria-hidden="true">
                  <AppIcon name={isVideo ? "film" : "image"} size={28} />
                </span>
              )}
              {isVideo && (
                <>
                  <span className="alb-tile-play alb-tile-play--center" aria-hidden="true">
                    <AppIcon name="play" size={22} />
                  </span>
                  <span className="alb-video-tag" aria-hidden="true">
                    VIDEO
                  </span>
                </>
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
                const imgCount = group.items.filter(
                  (it) => classifyDriveItem(it) === "image",
                ).length;
                const vidCount = group.items.length - imgCount;
                const isSoloVideo = group.items.length === 1 && vidCount === 1;
                const parsed = parseAlbumDayFolderName(group.folderName);
                const soloVideoItem = isSoloVideo ? group.items[0] : null;
                const displayTitle = soloVideoItem
                  ? cleanVideoDisplayTitle(
                      soloVideoItem.display_name || soloVideoItem.original_filename,
                      soloVideoItem.note,
                    )
                  : parsed.title;
                const dateBadgeText = formatAlbumDayLabel(parsed.isoDate, parsed.dateLabel);
                const cleanStory = soloVideoItem
                  ? (soloVideoItem.note || "").trim()
                  : cleanAlbumNote(group.folderDescription, parsed.title);
                const countLabel = formatAlbumMediaCount(imgCount, vidCount);
                const isExpanded = Boolean(expandedNotes[group.folderId]);

                return (
                  <article key={group.folderId} className="alb-day-card">
                    <header className="alb-day-head">
                      <div className="alb-day-head-main">
                        <div className="alb-day-kicker">
                          {isSoloVideo ? (
                            <StatusBadge tone="brand" icon="film" size="sm">
                              Video kỷ niệm
                            </StatusBadge>
                          ) : (
                            dateBadgeText && (
                              <StatusBadge tone="brand" icon="calendar" size="sm" className="num">
                                {dateBadgeText}
                              </StatusBadge>
                            )
                          )}
                          {group.parentFolderName && group.parentFolderName !== album.folder.name && (
                            <span className="alb-day-month ui-muted">
                              {shortMonthLabel(group.parentFolderName)}
                            </span>
                          )}
                          <span className="alb-day-count ui-muted num">{countLabel}</span>
                        </div>
                        <h3 className="alb-day-title">{displayTitle}</h3>
                      </div>

                      {canZip && !isSoloVideo && (
                        <a
                          className="ui-btn ui-btn--ghost ui-btn--sm ui-btn--icon-only"
                          href={api.publicDriveZipUrl(token, group.folderId)}
                          title={`Tải mục ${dateBadgeText || displayTitle} (.zip)`}
                          aria-label={`Tải album ${dateBadgeText || displayTitle}`}
                        >
                          <AppIcon name="download" size={16} />
                        </a>
                      )}
                    </header>

                    {cleanStory && (
                      <div className="alb-day-story">
                        <p className={isExpanded ? "alb-day-note is-open" : "alb-day-note"}>
                          {cleanStory}
                        </p>
                        {cleanStory.length > 105 && (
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
                            {isExpanded ? "Thu gọn" : "Xem thêm"}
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
                const dayVidCount = dayDirectMedia.length - dayImages.length;
                const cleanDesc = cleanAlbumNote(activeDay.description || "", parsed.title);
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
                        <strong>
                          {formatAlbumDayLabel(parsed.isoDate, parsed.dateLabel) || activeDay.name}
                        </strong>
                        <span className="ui-muted num">
                          {formatAlbumMediaCount(dayImages.length, dayVidCount)}
                        </span>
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
                      {cleanDesc && <p className="alb-day-note is-open">{cleanDesc}</p>}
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
                    {monthChildDays.length > 0 ? `${monthChildDays.length} ngày · ` : ""}
                    {formatAlbumMediaCount(activeMonth.stats.images, activeMonth.stats.videos)}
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

              {monthDirectMedia.length > 0 && (
                <div className="alb-day-card">
                  <div className="alb-day-kicker">
                    <StatusBadge tone="brand" icon="film" size="sm">
                      Video tháng này
                    </StatusBadge>
                    <span className="ui-muted num">
                      {formatAlbumMediaCount(
                        monthDirectMedia.filter((m) => classifyDriveItem(m) === "image").length,
                        monthDirectMedia.filter((m) => classifyDriveItem(m) === "video").length,
                      )}
                    </span>
                  </div>
                  {renderPhotoGrid(
                    monthDirectMedia,
                    monthDirectMedia.filter((it) => classifyDriveItem(it) === "image"),
                  )}
                </div>
              )}

              {monthChildDays.length > 0 && (
                <div className="alb-story-grid">
                  {monthChildDays.map((day) => {
                    const parsed = parseAlbumDayFolderName(day.name);
                    const storySnippet = cleanAlbumNote(day.description || "", parsed.title);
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
                            <span className="ui-muted num">
                              {formatAlbumMediaCount(day.stats.images, day.stats.videos)}
                            </span>
                          </div>
                          <strong className="alb-story-title">{parsed.title}</strong>
                          {storySnippet && <span className="alb-story-desc">{storySnippet}</span>}
                        </div>
                      </AppButton>
                    );
                  })}
                </div>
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
                        {formatAlbumMediaCount(mf.stats.images, mf.stats.videos)}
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
