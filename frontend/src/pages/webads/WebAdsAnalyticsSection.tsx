import type { ReactNode } from "react";
import type {
  WebAdsCampaignRow,
  WebAdsChannelRow,
  WebAdsSectionRow,
} from "../../api";
import {
  DataView,
  EmptyState,
  MobileCard,
  MobileCardGrid,
  MobileCardHeader,
  MobileCardRow,
  SectionCard,
  SkeletonBlock,
  StatusBadge,
} from "../../components/ui";
import {
  WEB_VAT_RATE,
  fmtPct,
  fmtVnd,
  resolveChannelMeta,
  resolveSectionMeta,
  type SkuDemandRow,
} from "./webAdsMeta";

export interface WebAdsAnalyticsSectionProps {
  channels: WebAdsChannelRow[];
  sections: WebAdsSectionRow[];
  campaigns: WebAdsCampaignRow[];
  skuRows: SkuDemandRow[];
  maxSkuDemand: number;
  totalPageviews: number;
  utmCampaign: string;
  loading: boolean;
  emptyCampaigns: ReactNode;
  onToggleCampaign: (campaign: string) => void;
}

export function WebAdsAnalyticsSection({
  channels,
  sections,
  campaigns,
  skuRows,
  maxSkuDemand,
  totalPageviews,
  utmCampaign,
  loading,
  emptyCampaigns,
  onToggleCampaign,
}: WebAdsAnalyticsSectionProps) {
  const safeTotalPv = Math.max(
    totalPageviews,
    channels.reduce((sum, r) => sum + (r.pageviews ?? 0), 0),
  );
  const safeSectionTotalPv = Math.max(
    totalPageviews,
    sections.reduce((sum, r) => sum + (r.pageviews ?? 0), 0),
  );

  return (
    <div className="ui-stack--lg">
      {/* Row 1: Site-wide Traffic Channels & Page Sections */}
      <div className="ui-grid-cards-lg">
        <SectionCard
          padding="flush"
          icon="globe"
          title="Nguồn truy cập toàn site"
          subtitle="Tự động phân loại từ UTM, GCLID/FBCLID và referrer (YouTube, Google, AI Search / ChatGPT, Facebook, Zalo, Direct)."
          actions={
            <StatusBadge tone="neutral" size="sm">
              {channels.length} kênh
            </StatusBadge>
          }
        >
          <DataView
            mobileMode="card"
            loading={loading}
            skeletonRows={4}
            skeletonCols={6}
            empty={
              !loading && channels.length === 0 ? (
                <EmptyState
                  compact
                  icon="globe"
                  title="Chưa có dữ liệu nguồn truy cập"
                  description="Chưa ghi nhận lượt truy cập người dùng thực trong khoảng thời gian đã chọn."
                />
              ) : undefined
            }
            desktop={
              <div className="ui-table-scroll-wrap" tabIndex={0}>
                <table className="ui-table">
                  <thead>
                    <tr>
                      <th>Nguồn truy cập</th>
                      <th className="col-num">Xem</th>
                      <th className="col-num">Xem giá</th>
                      <th className="col-num">Gọi/Zalo</th>
                      <th className="col-num">Lead</th>
                      <th className="col-num">CR%</th>
                    </tr>
                  </thead>
                  <tbody>
                    {channels.map((row) => {
                      const meta = resolveChannelMeta(row.channel);
                      const rowClicks =
                        (row.call_clicks ?? 0) + (row.zalo_clicks ?? 0);
                      const sharePct =
                        safeTotalPv > 0
                          ? ((row.pageviews ?? 0) / safeTotalPv) * 100
                          : 0;
                      const cr =
                        row.conversion_rate ??
                        (row.pageviews > 0
                          ? (row.leads / row.pageviews) * 100
                          : 0);

                      return (
                        <tr key={row.channel}>
                          <td>
                            <div className="ui-row">
                              <StatusBadge
                                tone={meta.tone}
                                size="sm"
                                icon={meta.icon}
                              >
                                {meta.label}
                              </StatusBadge>
                              {sharePct > 0 && (
                                <span className="ui-muted ui-tabular">
                                  {fmtPct(sharePct)}
                                </span>
                              )}
                            </div>
                            {meta.subtitle && (
                              <div className="ui-muted ui-wrap">{meta.subtitle}</div>
                            )}
                          </td>
                          <td className="num">
                            <div>{(row.pageviews ?? 0).toLocaleString("vi-VN")}</div>
                            <div className="ui-muted ui-nowrap">
                              {(row.unique_visitors ?? 0).toLocaleString("vi-VN")} khách
                            </div>
                          </td>
                          <td className="num">
                            {(row.price_views ?? 0).toLocaleString("vi-VN")}
                          </td>
                          <td className="num">
                            {rowClicks.toLocaleString("vi-VN")}
                          </td>
                          <td className="num">
                            <span
                              className={
                                row.leads > 0
                                  ? "ui-text-brand ui-tabular"
                                  : undefined
                              }
                            >
                              {row.leads ?? 0}
                            </span>
                          </td>
                          <td className="num">
                            <StatusBadge
                              tone={
                                cr >= 3
                                  ? "success"
                                  : cr > 0
                                    ? "info"
                                    : "neutral"
                              }
                              size="sm"
                            >
                              {fmtPct(cr)}
                            </StatusBadge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            }
            mobileCards={
              <div className="ui-mobile-card-list ui-pad-3">
                {channels.map((row) => {
                  const meta = resolveChannelMeta(row.channel);
                  const rowClicks =
                    (row.call_clicks ?? 0) + (row.zalo_clicks ?? 0);
                  const cr =
                    row.conversion_rate ??
                    (row.pageviews > 0 ? (row.leads / row.pageviews) * 100 : 0);

                  return (
                    <MobileCard key={row.channel}>
                      <MobileCardHeader
                        title={meta.label}
                        subtitle={meta.subtitle || row.channel}
                        badge={
                          <StatusBadge
                            tone={meta.tone}
                            size="sm"
                            icon={meta.icon}
                          >
                            {fmtPct(cr)}
                          </StatusBadge>
                        }
                      />
                      <MobileCardGrid cols={2}>
                        <MobileCardRow
                          label="Xem"
                          value={(row.pageviews ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                        <MobileCardRow
                          label="Khách"
                          value={(row.unique_visitors ?? 0).toLocaleString(
                            "vi-VN",
                          )}
                          mono
                        />
                        <MobileCardRow
                          label="Gọi / Zalo"
                          value={rowClicks.toLocaleString("vi-VN")}
                          mono
                        />
                        <MobileCardRow
                          label="Lead"
                          value={(row.leads ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                      </MobileCardGrid>
                    </MobileCard>
                  );
                })}
              </div>
            }
          />
        </SectionCard>

        <SectionCard
          padding="flush"
          icon="layers"
          title="Nhóm trang toàn site"
          subtitle="Thống kê lượt xem theo phân khu iNut.vn (Tin tức /news/*, Tour 3D /tour, Nền tảng /platform, Landing sản phẩm…)."
          actions={
            <StatusBadge tone="neutral" size="sm">
              {sections.length} nhóm trang
            </StatusBadge>
          }
        >
          <DataView
            mobileMode="card"
            loading={loading}
            skeletonRows={4}
            skeletonCols={5}
            empty={
              !loading && sections.length === 0 ? (
                <EmptyState
                  compact
                  icon="layers"
                  title="Chưa có dữ liệu nhóm trang"
                  description="Chưa ghi nhận lượt xem trang nào trong khoảng thời gian đã chọn."
                />
              ) : undefined
            }
            desktop={
              <div className="ui-table-scroll-wrap" tabIndex={0}>
                <table className="ui-table">
                  <thead>
                    <tr>
                      <th>Nhóm trang</th>
                      <th className="col-num">Xem</th>
                      <th className="col-num">Xem giá</th>
                      <th className="col-num">Lead</th>
                      <th className="col-num">Visit→Lead</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sections.map((row) => {
                      const meta = resolveSectionMeta(row.section);
                      const sharePct =
                        safeSectionTotalPv > 0
                          ? ((row.pageviews ?? 0) / safeSectionTotalPv) * 100
                          : 0;
                      const leadRate =
                        row.visit_to_lead_rate ??
                        (row.pageviews > 0
                          ? (row.leads / row.pageviews) * 100
                          : 0);

                      return (
                        <tr key={row.section}>
                          <td>
                            <div className="ui-row">
                              <StatusBadge
                                tone={meta.tone}
                                size="sm"
                                icon={meta.icon}
                              >
                                {meta.label}
                              </StatusBadge>
                              {sharePct > 0 && (
                                <span className="ui-muted ui-tabular">
                                  {fmtPct(sharePct)}
                                </span>
                              )}
                            </div>
                            {meta.pathHint && (
                              <div className="ui-muted ui-mono ui-wrap">
                                {meta.pathHint}
                              </div>
                            )}
                          </td>
                          <td className="num">
                            <div>{(row.pageviews ?? 0).toLocaleString("vi-VN")}</div>
                            <div className="ui-muted ui-nowrap">
                              {(row.unique_visitors ?? 0).toLocaleString("vi-VN")} khách
                            </div>
                          </td>
                          <td className="num">
                            {(row.price_views ?? 0).toLocaleString("vi-VN")}
                          </td>
                          <td className="num">
                            <span
                              className={
                                row.leads > 0
                                  ? "ui-text-brand ui-tabular"
                                  : undefined
                              }
                            >
                              {row.leads ?? 0}
                            </span>
                          </td>
                          <td className="num">
                            <StatusBadge
                              tone={
                                leadRate >= 3
                                  ? "success"
                                  : leadRate > 0
                                    ? "info"
                                    : "neutral"
                              }
                              size="sm"
                            >
                              {fmtPct(leadRate)}
                            </StatusBadge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            }
            mobileCards={
              <div className="ui-mobile-card-list ui-pad-3">
                {sections.map((row) => {
                  const meta = resolveSectionMeta(row.section);
                  const leadRate =
                    row.visit_to_lead_rate ??
                    (row.pageviews > 0 ? (row.leads / row.pageviews) * 100 : 0);

                  return (
                    <MobileCard key={row.section}>
                      <MobileCardHeader
                        title={meta.label}
                        subtitle={meta.pathHint || row.section}
                        badge={
                          <StatusBadge
                            tone={meta.tone}
                            size="sm"
                            icon={meta.icon}
                          >
                            {fmtPct(leadRate)}
                          </StatusBadge>
                        }
                      />
                      <MobileCardGrid cols={2}>
                        <MobileCardRow
                          label="Xem"
                          value={(row.pageviews ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                        <MobileCardRow
                          label="Khách"
                          value={(row.unique_visitors ?? 0).toLocaleString(
                            "vi-VN",
                          )}
                          mono
                        />
                        <MobileCardRow
                          label="Xem giá"
                          value={(row.price_views ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                        <MobileCardRow
                          label="Lead"
                          value={(row.leads ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                      </MobileCardGrid>
                    </MobileCard>
                  );
                })}
              </div>
            }
          />
        </SectionCard>
      </div>

      {/* Row 2: Campaigns (UTM) & SKU Demand */}
      <div className="ui-grid-cards-lg">
        <SectionCard
          padding="flush"
          icon="target"
          title="Hiệu quả theo chiến dịch (UTM)"
          subtitle="Bấm vào chiến dịch gắn UTM để lọc nhanh danh sách Lead tương ứng."
          actions={
            <StatusBadge tone="neutral" size="sm">
              {campaigns.length} nguồn
            </StatusBadge>
          }
        >
          <DataView
            mobileMode="card"
            loading={loading}
            skeletonRows={4}
            skeletonCols={6}
            empty={!loading && campaigns.length === 0 ? emptyCampaigns : undefined}
            desktop={
              <div className="ui-table-scroll-wrap" tabIndex={0}>
                <table className="ui-table">
                  <thead>
                    <tr>
                      <th>Chiến dịch / Nguồn</th>
                      <th className="col-num">Xem</th>
                      <th className="col-num">Xem giá</th>
                      <th className="col-num">Gọi/Zalo</th>
                      <th className="col-num">Lead</th>
                      <th className="col-num">CR%</th>
                    </tr>
                  </thead>
                  <tbody>
                    {campaigns.map((row, idx) => {
                      const cr =
                        row.conversion_rate ??
                        (row.pageviews > 0
                          ? (row.leads / row.pageviews) * 100
                          : 0);
                      const rowClicks =
                        (row.call_clicks ?? 0) + (row.zalo_clicks ?? 0);
                      const isSyntheticLabel =
                        !row.utm_campaign ||
                        row.utm_campaign === "(direct)" ||
                        row.utm_campaign === "(organic)";
                      const clickable = !isSyntheticLabel;
                      const isSelected = Boolean(
                        utmCampaign && row.utm_campaign === utmCampaign,
                      );
                      const rowCls = [
                        clickable ? "ui-clickable" : "",
                        isSelected ? "ui-row-selected" : "",
                      ]
                        .filter(Boolean)
                        .join(" ");
                      const displayCampaign =
                        row.utm_campaign === "(organic)"
                          ? "Tự nhiên / Giới thiệu (Organic)"
                          : row.utm_campaign === "(direct)" || !row.utm_campaign
                            ? "Trực tiếp (Chưa gắn UTM)"
                            : row.utm_campaign;

                      return (
                        <tr
                          key={`${row.utm_campaign}-${row.utm_source}-${idx}`}
                          className={rowCls || undefined}
                          onClick={() => {
                            if (!clickable) return;
                            onToggleCampaign(row.utm_campaign);
                          }}
                        >
                          <td>
                            <div className="ui-text-strong ui-wrap">
                              {displayCampaign}
                            </div>
                            <div className="ui-muted">
                              {[row.utm_source, row.utm_medium]
                                .filter(Boolean)
                                .join(" / ") || "direct / organic"}
                            </div>
                          </td>
                          <td className="num">
                            {(row.pageviews ?? 0).toLocaleString("vi-VN")}
                          </td>
                          <td className="num">
                            {(row.price_views ?? 0).toLocaleString("vi-VN")}
                          </td>
                          <td className="num">
                            {rowClicks.toLocaleString("vi-VN")}
                          </td>
                          <td className="num">
                            <span
                              className={
                                row.leads > 0
                                  ? "ui-text-brand ui-tabular"
                                  : undefined
                              }
                            >
                              {row.leads ?? 0}
                            </span>
                          </td>
                          <td className="num">
                            <StatusBadge
                              tone={
                                cr >= 3
                                  ? "success"
                                  : cr > 0
                                    ? "info"
                                    : "neutral"
                              }
                              size="sm"
                            >
                              {fmtPct(cr)}
                            </StatusBadge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            }
            mobileCards={
              <div className="ui-mobile-card-list ui-pad-3">
                {campaigns.map((row, idx) => {
                  const cr =
                    row.conversion_rate ??
                    (row.pageviews > 0 ? (row.leads / row.pageviews) * 100 : 0);
                  const rowClicks =
                    (row.call_clicks ?? 0) + (row.zalo_clicks ?? 0);
                  const isSyntheticLabel =
                    !row.utm_campaign ||
                    row.utm_campaign === "(direct)" ||
                    row.utm_campaign === "(organic)";
                  const clickable = !isSyntheticLabel;
                  const isSelected = Boolean(
                    utmCampaign && row.utm_campaign === utmCampaign,
                  );
                  const displayCampaign =
                    row.utm_campaign === "(organic)"
                      ? "Tự nhiên / Giới thiệu (Organic)"
                      : row.utm_campaign === "(direct)" || !row.utm_campaign
                        ? "Trực tiếp (Chưa gắn UTM)"
                        : row.utm_campaign;

                  return (
                    <MobileCard
                      key={`${row.utm_campaign}-${row.utm_source}-${idx}`}
                      active={isSelected}
                      onClick={
                        clickable
                          ? () => onToggleCampaign(row.utm_campaign)
                          : undefined
                      }
                    >
                      <MobileCardHeader
                        title={displayCampaign}
                        subtitle={
                          [row.utm_source, row.utm_medium]
                            .filter(Boolean)
                            .join(" / ") || "direct / organic"
                        }
                        badge={
                          <StatusBadge
                            tone={
                              cr >= 3
                                ? "success"
                                : cr > 0
                                  ? "info"
                                  : "neutral"
                            }
                            size="sm"
                          >
                            {fmtPct(cr)}
                          </StatusBadge>
                        }
                      />
                      <MobileCardGrid cols={2}>
                        <MobileCardRow
                          label="Xem"
                          value={(row.pageviews ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                        <MobileCardRow
                          label="Xem giá"
                          value={(row.price_views ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                        <MobileCardRow
                          label="Gọi / Zalo"
                          value={rowClicks.toLocaleString("vi-VN")}
                          mono
                        />
                        <MobileCardRow
                          label="Lead"
                          value={(row.leads ?? 0).toLocaleString("vi-VN")}
                          mono
                        />
                      </MobileCardGrid>
                    </MobileCard>
                  );
                })}
              </div>
            }
          />
        </SectionCard>

        <SectionCard
          icon="package"
          title="Nhu cầu theo Model / SKU"
          subtitle={`Giá niêm yết iNut.vn đã gồm VAT ${WEB_VAT_RATE}%; Data Logger V1 (INUT-SC-DL10) áp dụng giá liên hệ.`}
        >
          {loading ? (
            <SkeletonBlock variant="card" lines={4} />
          ) : (
            <div className="ui-stack--sm">
              {skuRows.map((row) => {
                const score = row.leads * 3 + row.selects;
                const pct = Math.max(
                  score > 0 ? 8 : 0,
                  Math.round((score / maxSkuDemand) * 100),
                );
                const isHot = row.leads > 0;

                return (
                  <div
                    key={row.sku}
                    className={`ui-subpanel ui-stack--sm ui-pad-3${isHot ? " ui-stat-tile--accent" : " ui-subpanel--1"}`}
                  >
                    <div className="ui-row-between">
                      <div className="ui-row">
                        <code className="ui-mono ui-text-brand">{row.sku}</code>
                        <span className="ui-muted">{row.label}</span>
                        {row.contactForPrice ? (
                          <StatusBadge tone="neutral" size="sm">
                            Giá liên hệ
                          </StatusBadge>
                        ) : row.retailPriceVnd ? (
                          <StatusBadge tone="neutral" size="sm">
                            {fmtVnd(row.retailPriceVnd)} (VAT {WEB_VAT_RATE}%)
                          </StatusBadge>
                        ) : null}
                      </div>
                      <div className="ui-row">
                        <StatusBadge tone="info" size="sm">
                          Chọn: {row.selects}
                        </StatusBadge>
                        <StatusBadge
                          tone={isHot ? "success" : "neutral"}
                          size="sm"
                        >
                          Lead: {row.leads}
                        </StatusBadge>
                        {row.totalQuantity > 0 && (
                          <StatusBadge tone="warning" size="sm">
                            SL: {row.totalQuantity}
                          </StatusBadge>
                        )}
                      </div>
                    </div>
                    <progress
                      className={`ui-progress ui-progress--sm${isHot ? "" : " ui-progress--gold"}`}
                      value={pct}
                      max={100}
                      aria-label={`Mức độ quan tâm ${row.sku}: ${pct}%`}
                    />
                    {row.estimatedRevenue > 0 && (
                      <div className="ui-muted">
                        Giá trị dự kiến:{" "}
                        <strong className="ui-text-strong ui-wrap">
                          {fmtVnd(row.estimatedRevenue)}
                        </strong>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
