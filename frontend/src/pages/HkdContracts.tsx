import { useEffect, useState } from "react";
import {
  api,
  type HkdBusinessLine,
  type HkdContractDetail,
  type HkdContractItem,
  type HkdContractPayload,
  type HkdPartnerItem,
  type HkdPartnerPayload,
  type HkdVerifyResult,
  type HkdWorkPackage,
  type PieceworkCertificateInfo,
} from "../api";
import {
  AppButton,
  EmptyState,
  InlineAlert,
  KpiStrip,
  PageHeader,
  PageShell,
  ResponsiveTabs,
  StatusBadge,
  TableSkeleton,
  useConfirm,
  useToast,
} from "../components/ui";

function formatVnd(n: number): string {
  return `${Math.round(n || 0).toLocaleString("vi-VN")} đ`;
}

function statusMeta(st: string): { label: string; tone: "neutral" | "info" | "warning" | "success" | "danger" } {
  switch (st) {
    case "completed":
      return { label: "Hoàn tất (Đủ 2 đợt)", tone: "success" };
    case "acceptance_pending":
      return { label: "Đang nghiệm thu Đợt 2", tone: "info" };
    case "contract_signed":
      return { label: "Đã ký HĐ 2 bên", tone: "success" };
    case "owner_signed":
      return { label: "Chủ HKD đã ký eKYC", tone: "warning" };
    default:
      return { label: "Chờ Chủ HKD ký tay", tone: "neutral" };
  }
}

function emptyPartnerForm(): HkdPartnerPayload {
  return {
    code: "",
    name: "",
    tax_code: "",
    reg_number: "",
    reg_date: "",
    address: "",
    owner_name: "",
    owner_id_card: "",
    owner_id_card_date: "",
    owner_id_card_place: "Cục Cảnh sát QLHC về TTXH",
    owner_phone: "",
    owner_email: "",
    bank_account: "",
    bank_name: "",
    bank_account_holder: "",
    business_lines: [{ code: "7212", name: "Nghiên cứu khoa học và phát triển công nghệ", is_primary: true }],
    notes: "",
  };
}

function emptyContractForm(partner?: HkdPartnerItem): HkdContractPayload {
  const today = new Date().toISOString().slice(0, 10);
  return {
    partner_id: partner?.id ?? null,
    contract_code: "",
    decision_code: "",
    contract_category: "rd_software",
    accounting_mode: "rd_expense",
    signing_mode: "ekyc",
    title: "",
    project_name: "",
    location: "Đắk Lắk",
    decision_date: today,
    work_start_date: today,
    contract_date: today,
    expected_acceptance_date: today,
    acceptance_date: "",
    hkd_name: partner?.name || "",
    hkd_tax_code: partner?.tax_code || "",
    hkd_reg_number: partner?.reg_number || "",
    hkd_address: partner?.address || "",
    owner_name: partner?.owner_name || "",
    owner_id_card: partner?.owner_id_card || "",
    owner_id_card_date: partner?.owner_id_card_date || "",
    owner_id_card_place: partner?.owner_id_card_place || "Cục Cảnh sát QLHC về TTXH",
    owner_phone: partner?.owner_phone || "",
    owner_email: partner?.owner_email || "",
    bank_account: partner?.bank_account || "",
    bank_name: partner?.bank_name || "",
    bank_account_holder: partner?.bank_account_holder || partner?.name || "",
    business_lines: partner?.business_lines || [],
    warranty_months: 6,
    pay_on_acceptance_only: true,
    full_ip_transfer: true,
    include_rd_decision: true,
    items: [
      { code: "WP-01", name: "", scope: "", kpi: "", vsic: "7212", unit: "Gói", qty: 1, unit_price: 0, amount: 0 },
    ],
    custom_terms: "",
    note: "",
    acceptance_enabled: false,
    deliverable_package_name: "",
    deliverable_sha256: "",
    test_summary: "",
    acceptance_notes: "",
    invoice_number: "",
    invoice_date: "",
  };
}

export function HkdContracts() {
  const toast = useToast();
  const askConfirm = useConfirm();

  const [mainTab, setMainTab] = useState<"contracts" | "partners">("contracts");
  const [contracts, setContracts] = useState<HkdContractItem[]>([]);
  const [summary, setSummary] = useState({ total_contracts: 0, total_value: 0, signed_contracts: 0, completed_contracts: 0 });
  const [partners, setPartners] = useState<HkdPartnerItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);

  const [detail, setDetail] = useState<HkdContractDetail | null>(null);
  const [showContractForm, setShowContractForm] = useState(false);
  const [editingContractId, setEditingContractId] = useState<number | null>(null);
  const [contractForm, setContractForm] = useState<HkdContractPayload>(emptyContractForm());

  const [showPartnerForm, setShowPartnerForm] = useState(false);
  const [editingPartnerId, setEditingPartnerId] = useState<number | null>(null);
  const [partnerForm, setPartnerForm] = useState<HkdPartnerPayload>(emptyPartnerForm());

  const [signingTarget, setSigningTarget] = useState<HkdContractItem | null>(null);
  const [signStage, setSignStage] = useState<"contract" | "acceptance">("contract");
  const [signDate, setSignDate] = useState("");
  const [decisionSignDate, setDecisionSignDate] = useState("");
  const [signDecision, setSignDecision] = useState(true);
  const [allowUnsignedOwner, setAllowUnsignedOwner] = useState(false);
  const [certs, setCerts] = useState<PieceworkCertificateInfo[]>([]);
  const [certId, setCertId] = useState("");
  const [certPin, setCertPin] = useState("12345678");
  const [busy, setBusy] = useState(false);

  const [verifyData, setVerifyData] = useState<HkdVerifyResult | null>(null);
  const [photoCaption, setPhotoCaption] = useState("");

  async function refreshAll() {
    setLoading(true);
    setLoadError(null);
    try {
      const [cRes, pRes] = await Promise.all([
        api.listHkdContracts({ q: search, status: statusFilter }),
        api.listHkdPartners(search),
      ]);
      setContracts(cRes.items);
      setSummary(cRes.summary);
      setPartners(pRes.items);
    } catch (e: unknown) {
      setLoadError(e instanceof Error ? e.message : "Không tải được danh sách HĐ Hộ kinh doanh");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refreshAll();
  }, [statusFilter]);

  async function openDetail(cid: number) {
    try {
      const d = await api.getHkdContract(cid);
      setDetail(d);
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi tải chi tiết hợp đồng");
    }
  }

  function openCreateContract() {
    setEditingContractId(null);
    setContractForm(emptyContractForm(partners[0]));
    setShowContractForm(true);
  }

  async function openEditContract(cid: number) {
    try {
      const d = await api.getHkdContract(cid);
      setEditingContractId(cid);
      setContractForm({
        partner_id: d.partner_id,
        contract_code: d.contract_code,
        decision_code: d.decision_code,
        contract_category: d.contract_category,
        accounting_mode: d.accounting_mode,
        signing_mode: d.signing_mode || "ekyc",
        title: d.title,
        project_name: d.project_name,
        location: d.location,
        decision_date: d.decision_date,
        work_start_date: d.work_start_date || d.contract_date,
        contract_date: d.contract_date,
        expected_acceptance_date: d.expected_acceptance_date,
        acceptance_date: d.acceptance_date,
        hkd_name: d.hkd_name,
        hkd_tax_code: d.hkd_tax_code,
        hkd_reg_number: d.hkd_reg_number,
        hkd_address: d.hkd_address,
        owner_name: d.owner_name,
        owner_id_card: d.owner_id_card,
        owner_id_card_date: d.owner_id_card_date,
        owner_id_card_place: d.owner_id_card_place,
        owner_phone: d.owner_phone,
        owner_email: d.owner_email,
        bank_account: d.bank_account,
        bank_name: d.bank_name,
        bank_account_holder: d.bank_account_holder,
        business_lines: d.business_lines,
        total_amount: d.total_amount,
        deposit_amount: d.deposit_amount,
        warranty_months: d.warranty_months,
        pay_on_acceptance_only: d.pay_on_acceptance_only,
        full_ip_transfer: d.full_ip_transfer,
        include_rd_decision: d.include_rd_decision,
        items: d.items.length ? d.items : emptyContractForm().items,
        custom_terms: d.custom_terms,
        note: d.note,
        acceptance_enabled: d.acceptance_enabled,
        deliverable_package_name: d.deliverable_package_name,
        deliverable_sha256: d.deliverable_sha256,
        test_summary: d.test_summary,
        acceptance_notes: d.acceptance_notes,
        invoice_number: d.invoice_number,
        invoice_date: d.invoice_date,
        owner_signed_at: d.owner_signed_at ? d.owner_signed_at.slice(0, 16) : "",
        acceptance_owner_signed_at: d.acceptance_owner_signed_at ? d.acceptance_owner_signed_at.slice(0, 16) : "",
      });
      setShowContractForm(true);
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi tải form sửa");
    }
  }

  async function saveContract() {
    setBusy(true);
    try {
      const total = contractForm.items.reduce((s, it) => s + Number(it.amount || 0), 0);
      const payload: HkdContractPayload = {
        ...contractForm,
        total_amount: total,
        owner_signed_at: contractForm.owner_signed_at?.trim() || undefined,
        acceptance_owner_signed_at: contractForm.acceptance_owner_signed_at?.trim() || undefined,
      };
      const saved = editingContractId
        ? await api.updateHkdContract(editingContractId, payload)
        : await api.createHkdContract(payload);
      toast.success(editingContractId ? "Đã cập nhật Hợp đồng HKD" : "Đã tạo Hợp đồng HKD mới");
      setShowContractForm(false);
      if (detail?.id === saved.id) setDetail(saved);
      await refreshAll();
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi lưu hợp đồng");
    } finally {
      setBusy(false);
    }
  }

  async function savePartner() {
    setBusy(true);
    try {
      if (editingPartnerId) {
        await api.updateHkdPartner(editingPartnerId, partnerForm);
        toast.success("Đã cập nhật Hộ kinh doanh");
      } else {
        await api.createHkdPartner(partnerForm);
        toast.success("Đã thêm Hộ kinh doanh mới");
      }
      setShowPartnerForm(false);
      await refreshAll();
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi lưu Hộ kinh doanh");
    } finally {
      setBusy(false);
    }
  }

  async function openSignModal(c: HkdContractItem, stage: "contract" | "acceptance") {
    setSigningTarget(c);
    setSignStage(stage);
    const defaultYmd = stage === "contract" ? c.contract_date : (c.acceptance_date || c.expected_acceptance_date || c.contract_date);
    setSignDate(defaultYmd ? `${defaultYmd}T09:27` : "");
    setDecisionSignDate(c.decision_date ? `${c.decision_date}T14:18` : "");
    setSignDecision(c.include_rd_decision);
    setAllowUnsignedOwner(false);
    try {
      const res = await api.listPieceworkCertificates();
      setCerts(res.certificates || []);
      if (res.certificates?.length) setCertId(res.certificates[0].id);
    } catch {
      setCerts([]);
    }
  }

  async function doSignInut() {
    if (!signingTarget) return;
    setBusy(true);
    try {
      const isoDate = signDate ? `${signDate}:23+07:00` : undefined;
      const isoDec = decisionSignDate ? `${decisionSignDate}:17+07:00` : undefined;
      const res = await api.signHkdContractInut(signingTarget.id, {
        stage: signStage,
        sign_date: isoDate,
        decision_sign_date: isoDec,
        cert_id: certId || undefined,
        pin: certPin || undefined,
        allow_unsigned_owner: allowUnsignedOwner,
        sign_decision: signDecision,
      });
      toast.success(
        signStage === "contract"
          ? "Đã ký số WIN-CA Hợp đồng (& Quyết định R&D) thành công!"
          : "Đã ký số WIN-CA Biên bản Nghiệm thu & Thanh lý thành công!",
      );
      setSigningTarget(null);
      if (detail?.id === res.contract.id) setDetail(res.contract);
      await refreshAll();
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi ký số WIN-CA");
    } finally {
      setBusy(false);
    }
  }

  async function copyPortalLink(c: HkdContractItem) {
    const full = `${window.location.origin}${c.portal_url}`;
    try {
      await navigator.clipboard.writeText(full);
      toast.success(`Đã copy link ký eKYC: ${full}`);
    } catch {
      toast.info(full);
    }
  }

  async function handleUploadDoc(cid: number, kind: string, file: File | undefined) {
    if (!file) return;
    setBusy(true);
    try {
      const res = await api.uploadHkdContractDoc(cid, kind, file, kind === "result_photo" ? photoCaption : "");
      setDetail(res.contract);
      if (kind === "result_photo") setPhotoCaption("");
      toast.success("Đã tải tệp lên hồ sơ");
      await refreshAll();
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi tải tệp");
    } finally {
      setBusy(false);
    }
  }

  async function handleSyncDrive(cid: number) {
    setBusy(true);
    try {
      const res = await api.syncHkdContractDrive(cid);
      toast.success(`Đã đồng bộ ${res.files.length} tệp lên Drive Kế toán`);
      if (detail?.id === cid) await openDetail(cid);
      await refreshAll();
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi đồng bộ Drive");
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify(cid: number) {
    setBusy(true);
    try {
      const res = await api.verifyHkdContractSignatures(cid);
      setVerifyData(res);
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Lỗi thẩm định chữ ký");
    } finally {
      setBusy(false);
    }
  }

  function updateItem(idx: number, patch: Partial<HkdWorkPackage>) {
    setContractForm((prev) => ({
      ...prev,
      items: prev.items.map((it, i) => (i === idx ? { ...it, ...patch } : it)),
    }));
  }

  function updateBizLine(idx: number, patch: Partial<HkdBusinessLine>) {
    setPartnerForm((prev) => ({
      ...prev,
      business_lines: prev.business_lines.map((b, i) => (i === idx ? { ...b, ...patch } : b)),
    }));
  }

  return (
    <PageShell>
      <PageHeader
        title="Hợp đồng Hộ Kinh Doanh (Ký tay eKYC)"
        subtitle="Quản lý hợp đồng B2B Hộ kinh doanh: Chủ hộ ký tay + chụp ảnh eKYC online, tùy chọn lùi ngày ký & ký số WIN-CA 2 đợt (Hợp đồng R&D → Nghiệm thu & Thanh lý)."
        actions={
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <AppButton
              variant="secondary"
              onClick={() => {
                setEditingPartnerId(null);
                setPartnerForm(emptyPartnerForm());
                setShowPartnerForm(true);
              }}
            >
              + Thêm Hộ Kinh Doanh
            </AppButton>
            <AppButton variant="primary" onClick={openCreateContract}>
              + Tạo Hợp đồng HKD
            </AppButton>
          </div>
        }
      />

      <KpiStrip
        items={[
          { label: "Tổng hợp đồng HKD", value: String(summary.total_contracts) },
          { label: "Tổng giá trị hợp đồng", value: formatVnd(summary.total_value), tone: "info" },
          { label: "Đã ký 2 bên (Đợt 1)", value: String(summary.signed_contracts), tone: "success" },
          { label: "Hoàn tất Nghiệm thu & Thanh lý", value: String(summary.completed_contracts), tone: "success" },
        ]}
      />

      <ResponsiveTabs
        ariaLabel="Chuyển mục hợp đồng Hộ kinh doanh"
        active={mainTab}
        onChange={setMainTab}
        tabs={[
          { id: "contracts", label: "Hợp đồng HKD", icon: "file-text", badge: contracts.length },
          { id: "partners", label: "Danh bạ Hộ Kinh Doanh", icon: "users", badge: partners.length },
        ]}
      />

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 12 }}>
        <input
          className="ui-input"
          placeholder="Tìm theo số HĐ, tên HKD, MST, Chủ hộ, dự án..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && refreshAll()}
          style={{ minWidth: 260, flex: 1 }}
        />
        {mainTab === "contracts" && (
          <select className="ui-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">Tất cả trạng thái</option>
            <option value="waiting_owner_sign">Chờ Chủ HKD ký tay</option>
            <option value="owner_signed">Chủ HKD đã ký eKYC</option>
            <option value="contract_signed">Đã ký HĐ 2 bên</option>
            <option value="acceptance_pending">Đang nghiệm thu Đợt 2</option>
            <option value="completed">Hoàn tất đủ 2 đợt</option>
          </select>
        )}
        <AppButton variant="secondary" onClick={refreshAll}>
          Tìm / Làm mới
        </AppButton>
      </div>

      {loadError && <InlineAlert tone="danger" title="Lỗi tải dữ liệu">{loadError}</InlineAlert>}
      {loading && <TableSkeleton rows={5} />}

      {!loading && mainTab === "contracts" && (
        contracts.length === 0 ? (
          <EmptyState
            title="Chưa có hợp đồng Hộ kinh doanh"
            description="Tạo hợp đồng mới để gửi link ký tay eKYC cho Chủ hộ kinh doanh."
            action={<AppButton variant="primary" onClick={openCreateContract}>+ Tạo Hợp đồng HKD</AppButton>}
          />
        ) : (
          <div style={{ overflowX: "auto", background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 12 }}>
            <table className="ui-table" style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th>Số HĐ / Dự án</th>
                  <th>Hộ Kinh Doanh &amp; Chủ hộ</th>
                  <th>Mốc ngày (HĐ → NT)</th>
                  <th style={{ textAlign: "right" }}>Giá trị</th>
                  <th>Tiến độ 2 đợt</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {contracts.map((c) => {
                  const sm = statusMeta(c.status);
                  return (
                    <tr key={c.id}>
                      <td>
                        <div style={{ fontWeight: 700 }}>{c.contract_code}</div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{c.project_name || c.title}</div>
                        <div style={{ fontSize: 11, color: "#0369a1" }}>
                          {c.accounting_mode === "rd_expense" ? "Hướng B: Chi phí R&D" : "Hướng A: TSCĐ Vô hình"}
                          {c.pay_on_acceptance_only ? " · 0% cọc" : ""}
                          {c.full_ip_transfer ? " · 100% IP INUT" : ""}
                        </div>
                      </td>
                      <td>
                        <div style={{ fontWeight: 700 }}>{c.hkd_name}</div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                          MST: <code>{c.hkd_tax_code}</code> · Chủ hộ: <b>{c.owner_name}</b>
                        </div>
                      </td>
                      <td style={{ fontSize: 12 }}>
                        <div>Ký HĐ: <b>{c.contract_date}</b></div>
                        <div>Nghiệm thu: <b>{c.acceptance_date || c.expected_acceptance_date || "—"}</b></div>
                      </td>
                      <td style={{ textAlign: "right", fontWeight: 700, color: "#b91c1c" }}>{formatVnd(c.total_amount)}</td>
                      <td>
                        <StatusBadge tone={sm.tone}>{sm.label}</StatusBadge>
                        <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 4 }}>
                          Đợt 1: {c.checklist.stage1_done}/{c.checklist.stage1_total} · Đợt 2: {c.checklist.stage2_done}/{c.checklist.stage2_total}
                        </div>
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <AppButton size="sm" variant="secondary" onClick={() => copyPortalLink(c)}>
                            🔗 Link ký eKYC
                          </AppButton>
                          <AppButton size="sm" variant="secondary" onClick={() => openDetail(c.id)}>
                            👁️ Chi tiết &amp; PDF
                          </AppButton>
                          <AppButton size="sm" variant="primary" onClick={() => openSignModal(c, "contract")}>
                            ✍️ Ký Đợt 1
                          </AppButton>
                          {c.acceptance_enabled && (
                            <AppButton size="sm" variant="primary" onClick={() => openSignModal(c, "acceptance")}>
                              📦 Ký Đợt 2
                            </AppButton>
                          )}
                          <AppButton size="sm" variant="secondary" onClick={() => openEditContract(c.id)}>
                            Sửa
                          </AppButton>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )
      )}

      {!loading && mainTab === "partners" && (
        <div style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))" }}>
          {partners.map((p) => (
            <div key={p.id} style={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                <div>
                  <div style={{ fontWeight: 800, fontSize: 15 }}>{p.name}</div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    Mã: <code>{p.code}</code> · MST: <b>{p.tax_code}</b>
                  </div>
                </div>
                {p.has_cached_ekyc && <StatusBadge tone="success">Có kho eKYC</StatusBadge>}
              </div>
              <div style={{ fontSize: 12.5, marginTop: 8, lineHeight: 1.5 }}>
                <div>Chủ hộ: <b>{p.owner_name}</b> {p.owner_phone ? `· ${p.owner_phone}` : ""}</div>
                <div>Địa chỉ: {p.address}</div>
                <div>TK: <b>{p.bank_account}</b> — {p.bank_name}</div>
              </div>
              <div style={{ marginTop: 8, display: "flex", flexWrap: "wrap", gap: 4 }}>
                {p.business_lines.map((b, i) => (
                  <span
                    key={i}
                    style={{
                      fontSize: 11,
                      padding: "2px 6px",
                      borderRadius: 6,
                      background: b.is_primary ? "#0f3d68" : "#eff6ff",
                      color: b.is_primary ? "#fff" : "#1e40af",
                      fontWeight: 700,
                    }}
                  >
                    {b.code}{b.is_primary ? " (Chính)" : ""} · {b.name.slice(0, 36)}
                  </span>
                ))}
              </div>
              <div style={{ marginTop: 10, display: "flex", gap: 6, flexWrap: "wrap" }}>
                <AppButton
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setEditingPartnerId(p.id);
                    setPartnerForm({
                      code: p.code,
                      name: p.name,
                      tax_code: p.tax_code,
                      reg_number: p.reg_number,
                      reg_date: p.reg_date,
                      address: p.address,
                      owner_name: p.owner_name,
                      owner_id_card: p.owner_id_card,
                      owner_id_card_date: p.owner_id_card_date,
                      owner_id_card_place: p.owner_id_card_place,
                      owner_phone: p.owner_phone,
                      owner_email: p.owner_email,
                      bank_account: p.bank_account,
                      bank_name: p.bank_name,
                      bank_account_holder: p.bank_account_holder,
                      business_lines: p.business_lines,
                      notes: p.notes,
                    });
                    setShowPartnerForm(true);
                  }}
                >
                  Sửa thông tin
                </AppButton>
                <label className="ui-btn ui-btn--secondary ui-btn--sm" style={{ cursor: "pointer" }}>
                  📎 Tải ảnh GCN ĐKHKD
                  <input
                    type="file"
                    accept="image/*,.pdf"
                    hidden
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      try {
                        await api.uploadHkdPartnerDoc(p.id, "dkkd", f);
                        toast.success("Đã cập nhật ảnh GCN ĐKHKD");
                        await refreshAll();
                      } catch (err: unknown) {
                        toast.error(err instanceof Error ? err.message : "Lỗi tải GCN");
                      }
                    }}
                  />
                </label>
                {p.dkkd_doc_id && (
                  <a
                    href={`/api/hkd/docs/${p.dkkd_doc_id}`}
                    target="_blank"
                    rel="noreferrer"
                    className="ui-btn ui-btn--secondary ui-btn--sm"
                    style={{ textDecoration: "none" }}
                  >
                    Xem GCN
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal Chi tiết & Quản lý 2 giai đoạn */}
      {detail && (
        <div className="modal-backdrop" onClick={() => setDetail(null)}>
          <div className="modal-card" style={{ maxWidth: 920, maxHeight: "90vh", overflowY: "auto" }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, marginBottom: 12 }}>
              <div>
                <h3 style={{ margin: 0 }}>{detail.contract_code} — {detail.hkd_name}</h3>
                <div style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                  {detail.title} · Giá trị: <b style={{ color: "#b91c1c" }}>{formatVnd(detail.total_amount)}</b>
                </div>
              </div>
              <AppButton size="sm" variant="secondary" onClick={() => setDetail(null)}>Đóng</AppButton>
            </div>

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
              <AppButton size="sm" variant="primary" onClick={() => copyPortalLink(detail)}>🔗 Copy Link Ký eKYC (/hkd/...)</AppButton>
              <a className="ui-btn ui-btn--secondary ui-btn--sm" href={`/hkd/${detail.portal_token}`} target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                🌐 Mở Cổng ký eKYC
              </a>
              {detail.include_rd_decision && (
                <a className="ui-btn ui-btn--secondary ui-btn--sm" href={`/api/hkd/contracts/${detail.id}/pdf/decision`} target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                  📄 PDF QĐ R&amp;D
                </a>
              )}
              <a className="ui-btn ui-btn--secondary ui-btn--sm" href={`/api/hkd/contracts/${detail.id}/pdf/contract`} target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                📄 PDF Hợp đồng
              </a>
              <a className="ui-btn ui-btn--secondary ui-btn--sm" href={`/api/hkd/contracts/${detail.id}/pdf/acceptance`} target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                📦 PDF BBNT Mã nguồn
              </a>
              <a className="ui-btn ui-btn--secondary ui-btn--sm" href={`/api/hkd/contracts/${detail.id}/pdf/liquidation`} target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>
                ✅ PDF Thanh lý &amp; IP
              </a>
              <AppButton size="sm" variant="secondary" disabled={busy} onClick={() => handleVerify(detail.id)}>
                🛡️ Thẩm định CKS
              </AppButton>
              <AppButton size="sm" variant="secondary" disabled={busy} onClick={() => handleSyncDrive(detail.id)}>
                ☁️ Đồng bộ Drive Kế toán
              </AppButton>
            </div>

            {detail.drive_link && (
              <div style={{ fontSize: 12, marginBottom: 10 }}>
                Drive Kế toán: <a href={detail.drive_link} target="_blank" rel="noreferrer">{detail.drive_folder}</a>
              </div>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 12 }}>
              <div style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 12 }}>
                <div style={{ fontWeight: 700, marginBottom: 6 }}>Đợt 1 — Ký Hợp đồng ({detail.contract_date})</div>
                {detail.checklist.stage1.map((x) => (
                  <div key={x.key} style={{ fontSize: 12.5, marginBottom: 3 }}>
                    {x.ok ? "✅" : "⬜"} {x.label}
                  </div>
                ))}
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 8 }}>
                  <AppButton size="sm" variant="primary" onClick={() => openSignModal(detail, "contract")}>
                    ✍️ INUT Ký số Đợt 1
                  </AppButton>
                  {!detail.is_signed_by_owner && (
                    <AppButton
                      size="sm"
                      variant="secondary"
                      disabled={busy}
                      onClick={async () => {
                        try {
                          const r = await api.reuseHkdOwnerEkyc(detail.id, { stage: "contract", signed_at: detail.contract_date });
                          setDetail(r.contract);
                          toast.success("Đã lấy chữ ký & ảnh eKYC từ kho HKD");
                          refreshAll();
                        } catch (e: unknown) {
                          toast.error(e instanceof Error ? e.message : "Chưa có chữ ký trong kho");
                        }
                      }}
                    >
                      📋 Dán eKYC từ kho
                    </AppButton>
                  )}
                  {detail.is_signed_by_owner && (
                    <AppButton
                      size="sm"
                      variant="secondary"
                      onClick={async () => {
                        const ok = await askConfirm({ title: "Mở khóa Đợt 1?", message: "Xóa chữ ký tay Đợt 1 để Chủ HKD ký lại?" });
                        if (!ok) return;
                        const r = await api.unlockHkdOwnerSign(detail.id, "contract");
                        setDetail(r.contract);
                        toast.info("Đã mở khóa ký lại Đợt 1");
                        refreshAll();
                      }}
                    >
                      🔓 Mở khóa ký lại
                    </AppButton>
                  )}
                </div>
              </div>

              <div style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 12 }}>
                <div style={{ fontWeight: 700, marginBottom: 6 }}>Đợt 2 — Nghiệm thu &amp; Thanh lý ({detail.acceptance_date || detail.expected_acceptance_date})</div>
                {detail.checklist.stage2.map((x) => (
                  <div key={x.key} style={{ fontSize: 12.5, marginBottom: 3 }}>
                    {x.ok ? "✅" : "⬜"} {x.label}
                  </div>
                ))}
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 8 }}>
                  <AppButton size="sm" variant="primary" onClick={() => openSignModal(detail, "acceptance")}>
                    ✍️ INUT Ký số Đợt 2
                  </AppButton>
                  {detail.is_signed_by_owner && !detail.is_acceptance_signed_by_owner && (
                    <AppButton
                      size="sm"
                      variant="secondary"
                      disabled={busy}
                      onClick={async () => {
                        const r = await api.reuseHkdOwnerEkyc(detail.id, {
                          stage: "acceptance",
                          signed_at: detail.acceptance_date || detail.expected_acceptance_date,
                        });
                        setDetail(r.contract);
                        toast.success("Đã áp dụng chữ ký eKYC Chủ HKD cho Nghiệm thu & Thanh lý");
                        refreshAll();
                      }}
                    >
                      📋 Dán eKYC vào Đợt 2
                    </AppButton>
                  )}
                </div>
              </div>
            </div>

            <div style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 12, marginBottom: 12 }}>
              <div style={{ fontWeight: 700, marginBottom: 8 }}>Tải chứng từ đính kèm (GCN ĐKHKD / CCCD / UNC / Hóa đơn / Ảnh kết quả)</div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                {(
                  [
                    ["dkkd", "GCN ĐKHKD"],
                    ["dkkd_extra", "GCN Mặt trước"],
                    ["id_card_front", "CCCD Mặt trước"],
                    ["id_card_back", "CCCD Mặt sau"],
                    ["bank_proof", "UNC Techcombank"],
                    ["invoice", "HĐĐT HKD"],
                  ] as const
                ).map(([k, lbl]) => (
                  <label key={k} className="ui-btn ui-btn--secondary ui-btn--sm" style={{ cursor: "pointer" }}>
                    📎 {lbl}
                    <input type="file" accept="image/*,.pdf" hidden onChange={(e) => handleUploadDoc(detail.id, k, e.target.files?.[0])} />
                  </label>
                ))}
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 10, flexWrap: "wrap" }}>
                <input
                  className="ui-input"
                  placeholder="Chú thích ảnh kết quả nghiệm thu (vd: Nhận diện biển số 2 dòng VN)..."
                  value={photoCaption}
                  onChange={(e) => setPhotoCaption(e.target.value)}
                  style={{ flex: 1, minWidth: 240 }}
                />
                <label className="ui-btn ui-btn--primary ui-btn--sm" style={{ cursor: "pointer" }}>
                  📸 Tải ảnh kết quả nghiệm thu
                  <input type="file" accept="image/*" hidden onChange={(e) => handleUploadDoc(detail.id, "result_photo", e.target.files?.[0])} />
                </label>
              </div>
              {detail.result_photos.length > 0 && (
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
                  {detail.result_photos.map((p, idx) => (
                    <div key={idx} style={{ width: 140, border: "1px solid var(--border)", borderRadius: 8, padding: 6, textAlign: "center" }}>
                      <img src={`/api/hkd/docs/${p.doc_id}`} alt={p.caption} style={{ width: "100%", height: 80, objectFit: "cover", borderRadius: 4 }} />
                      <div style={{ fontSize: 11, marginTop: 4 }}>{p.caption}</div>
                      <AppButton
                        size="sm"
                        variant="secondary"
                        onClick={async () => {
                          const r = await api.deleteHkdResultPhoto(detail.id, idx);
                          setDetail(r.contract);
                        }}
                      >
                        Xóa
                      </AppButton>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Modal Ký số WIN-CA INUT (chọn ngày tùy ý / lùi ngày) */}
      {signingTarget && (
        <div className="modal-backdrop" onClick={() => setSigningTarget(null)}>
          <div className="modal-card" style={{ maxWidth: 520 }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ marginTop: 0 }}>
              ✍️ Ký số WIN-CA — {signStage === "contract" ? "Đợt 1 (Hợp đồng & QĐ R&D)" : "Đợt 2 (BBNT & Thanh lý)"}
            </h3>
            <div style={{ fontSize: 12.5, color: "var(--text-muted)", marginBottom: 12 }}>
              HĐ: <b>{signingTarget.contract_code}</b> · {signingTarget.hkd_name}
            </div>
            <div style={{ display: "grid", gap: 10 }}>
              <div>
                <label className="ui-label">Ngày giờ ký số (tùy chọn lùi ngày theo ngày HĐ/NT):</label>
                <input className="ui-input" type="datetime-local" value={signDate} onChange={(e) => setSignDate(e.target.value)} />
              </div>
              {signStage === "contract" && signingTarget.include_rd_decision && (
                <div>
                  <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, marginBottom: 4 }}>
                    <input type="checkbox" checked={signDecision} onChange={(e) => setSignDecision(e.target.checked)} />
                    Ký số đồng thời Quyết định phê duyệt R&amp;D ({signingTarget.decision_code})
                  </label>
                  {signDecision && (
                    <input className="ui-input" type="datetime-local" value={decisionSignDate} onChange={(e) => setDecisionSignDate(e.target.value)} />
                  )}
                </div>
              )}
              <div>
                <label className="ui-label">Chứng thư USB Token WIN-CA:</label>
                <select className="ui-select" value={certId} onChange={(e) => setCertId(e.target.value)}>
                  <option value="">-- Chọn chứng thư số WIN-CA --</option>
                  {certs.map((ct) => (
                    <option key={ct.id} value={ct.id}>
                      {ct.subject || ct.id}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="ui-label">PIN USB Token:</label>
                <input className="ui-input" type="password" value={certPin} onChange={(e) => setCertPin(e.target.value)} />
              </div>
              <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
                <input type="checkbox" checked={allowUnsignedOwner} onChange={(e) => setAllowUnsignedOwner(e.target.checked)} />
                Cho phép ký trước khi Chủ HKD ký tay eKYC (chỉ dùng khi cần in/thử)
              </label>
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 14 }}>
              <AppButton variant="secondary" onClick={() => setSigningTarget(null)}>Hủy</AppButton>
              <AppButton variant="primary" disabled={busy} onClick={doSignInut}>
                {busy ? "Đang ký số..." : "Thực hiện ký số WIN-CA"}
              </AppButton>
            </div>
          </div>
        </div>
      )}

      {/* Modal Tạo / Sửa Hợp đồng HKD */}
      {showContractForm && (
        <div className="modal-backdrop" onClick={() => setShowContractForm(false)}>
          <div className="modal-card" style={{ maxWidth: 880, maxHeight: "90vh", overflowY: "auto" }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ marginTop: 0 }}>{editingContractId ? "Cập nhật Hợp đồng Hộ Kinh Doanh" : "Tạo Hợp đồng Hộ Kinh Doanh mới"}</h3>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label className="ui-label">Chọn Hộ Kinh Doanh từ danh bạ</label>
                <select
                  className="ui-select"
                  value={contractForm.partner_id ?? ""}
                  onChange={(e) => {
                    const pid = e.target.value ? Number(e.target.value) : null;
                    const p = partners.find((x) => x.id === pid);
                    setContractForm((prev) => ({
                      ...prev,
                      partner_id: pid,
                      ...(p
                        ? {
                            hkd_name: p.name,
                            hkd_tax_code: p.tax_code,
                            hkd_reg_number: p.reg_number,
                            hkd_address: p.address,
                            owner_name: p.owner_name,
                            owner_id_card: p.owner_id_card,
                            owner_phone: p.owner_phone,
                            owner_email: p.owner_email,
                            bank_account: p.bank_account,
                            bank_name: p.bank_name,
                            bank_account_holder: p.bank_account_holder || p.name,
                            business_lines: p.business_lines,
                          }
                        : {}),
                    }));
                  }}
                >
                  <option value="">-- Nhập thủ công / Chọn HKD --</option>
                  {partners.map((p) => (
                    <option key={p.id} value={p.id}>{p.name} ({p.tax_code})</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="ui-label">Số Hợp đồng (*)</label>
                <input className="ui-input" value={contractForm.contract_code} onChange={(e) => setContractForm({ ...contractForm, contract_code: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Số Quyết định R&amp;D (Hướng B)</label>
                <input className="ui-input" value={contractForm.decision_code || ""} onChange={(e) => setContractForm({ ...contractForm, decision_code: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Chế độ hạch toán</label>
                <select className="ui-select" value={contractForm.accounting_mode || "rd_expense"} onChange={(e) => setContractForm({ ...contractForm, accounting_mode: e.target.value })}>
                  <option value="rd_expense">Hướng B: Chi phí R&amp;D trong kỳ (VAS 04)</option>
                  <option value="intangible_asset">Hướng A: TSCĐ Vô hình (TK 213)</option>
                </select>
              </div>
              <div>
                <label className="ui-label">Hình thức ký Hợp đồng</label>
                <select className="ui-select" value={contractForm.signing_mode || "ekyc"} onChange={(e) => setContractForm({ ...contractForm, signing_mode: e.target.value })}>
                  <option value="paper">Bản giấy (02 bản ký tay trực tiếp)</option>
                  <option value="ekyc">Điện tử (eKYC online + WIN-CA)</option>
                </select>
              </div>
              <div>
                <label className="ui-label">Ngày bắt đầu thực hiện công việc</label>
                <input className="ui-input" type="date" value={contractForm.work_start_date || contractForm.contract_date} onChange={(e) => setContractForm({ ...contractForm, work_start_date: e.target.value })} />
              </div>
              <div style={{ gridColumn: "span 2" }}>
                <label className="ui-label">Tiêu đề nhiệm vụ / hợp đồng (*)</label>
                <input className="ui-input" value={contractForm.title} onChange={(e) => setContractForm({ ...contractForm, title: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Tên dự án</label>
                <input className="ui-input" value={contractForm.project_name || ""} onChange={(e) => setContractForm({ ...contractForm, project_name: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Ngày Quyết định R&amp;D</label>
                <input className="ui-input" type="date" value={contractForm.decision_date || ""} onChange={(e) => setContractForm({ ...contractForm, decision_date: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Ngày ký Hợp đồng (tùy chọn lùi ngày) (*)</label>
                <input className="ui-input" type="date" value={contractForm.contract_date} onChange={(e) => setContractForm({ ...contractForm, contract_date: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Ngày dự kiến / thực tế Nghiệm thu</label>
                <input className="ui-input" type="date" value={contractForm.expected_acceptance_date || ""} onChange={(e) => setContractForm({ ...contractForm, expected_acceptance_date: e.target.value, acceptance_date: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Tên Hộ Kinh Doanh</label>
                <input className="ui-input" value={contractForm.hkd_name || ""} onChange={(e) => setContractForm({ ...contractForm, hkd_name: e.target.value })} />
              </div>
              <div>
                <label className="ui-label">Chủ Hộ Kinh Doanh</label>
                <input className="ui-input" value={contractForm.owner_name || ""} onChange={(e) => setContractForm({ ...contractForm, owner_name: e.target.value })} />
              </div>
              <div style={{ gridColumn: "span 2", display: "flex", gap: 14, flexWrap: "wrap", padding: "6px 0" }}>
                <label style={{ fontSize: 12.5 }}>
                  <input type="checkbox" checked={Boolean(contractForm.pay_on_acceptance_only)} onChange={(e) => setContractForm({ ...contractForm, pay_on_acceptance_only: e.target.checked })} /> Khoán kết quả 0% cọc (Không đạt KPI = 0 đ)
                </label>
                <label style={{ fontSize: 12.5 }}>
                  <input type="checkbox" checked={Boolean(contractForm.full_ip_transfer)} onChange={(e) => setContractForm({ ...contractForm, full_ip_transfer: e.target.checked })} /> INUT JSC nắm 100% toàn quyền SHTT
                </label>
                <label style={{ fontSize: 12.5 }}>
                  <input type="checkbox" checked={Boolean(contractForm.include_rd_decision)} onChange={(e) => setContractForm({ ...contractForm, include_rd_decision: e.target.checked })} /> Kèm Quyết định phê duyệt R&amp;D
                </label>
                <label style={{ fontSize: 12.5 }}>
                  <input type="checkbox" checked={Boolean(contractForm.acceptance_enabled)} onChange={(e) => setContractForm({ ...contractForm, acceptance_enabled: e.target.checked })} /> Mở Đợt 2 (Nghiệm thu &amp; Thanh lý)
                </label>
              </div>
            </div>

            <div style={{ marginTop: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                <b>Phân rã gói công việc (WBS / KPI / Mã ngành)</b>
                <AppButton
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    setContractForm((prev) => ({
                      ...prev,
                      items: [
                        ...prev.items,
                        { code: `WP-0${prev.items.length + 1}`, name: "", scope: "", kpi: "", vsic: "7212", amount: 0 },
                      ],
                    }))
                  }
                >
                  + Thêm gói
                </AppButton>
              </div>
              {contractForm.items.map((it, idx) => (
                <div key={idx} style={{ display: "grid", gridTemplateColumns: "80px 1fr 90px 120px 36px", gap: 6, marginBottom: 6 }}>
                  <input className="ui-input" value={it.code} onChange={(e) => updateItem(idx, { code: e.target.value })} placeholder="WP-01" />
                  <div style={{ display: "grid", gap: 4 }}>
                    <input className="ui-input" value={it.name} onChange={(e) => updateItem(idx, { name: e.target.value })} placeholder="Tên hạng mục" />
                    <input className="ui-input" value={it.kpi} onChange={(e) => updateItem(idx, { kpi: e.target.value })} placeholder="KPI nghiệm thu bắt buộc" />
                  </div>
                  <input className="ui-input" value={it.vsic} onChange={(e) => updateItem(idx, { vsic: e.target.value })} placeholder="7212" />
                  <input className="ui-input" type="number" value={it.amount} onChange={(e) => updateItem(idx, { amount: Number(e.target.value || 0) })} />
                  <AppButton
                    size="sm"
                    variant="secondary"
                    onClick={() => setContractForm((prev) => ({ ...prev, items: prev.items.filter((_, i) => i !== idx) }))}
                  >
                    ✕
                  </AppButton>
                </div>
              ))}
            </div>

            {editingContractId && (
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 10, paddingTop: 10, borderTop: "1px dashed var(--border)" }}>
                <div>
                  <label className="ui-label">Gói mã nguồn bàn giao (.zip)</label>
                  <input className="ui-input" value={contractForm.deliverable_package_name || ""} onChange={(e) => setContractForm({ ...contractForm, deliverable_package_name: e.target.value })} />
                </div>
                <div>
                  <label className="ui-label">Mã băm SHA-256 gói mã nguồn</label>
                  <input className="ui-input" value={contractForm.deliverable_sha256 || ""} onChange={(e) => setContractForm({ ...contractForm, deliverable_sha256: e.target.value })} />
                </div>
                <div>
                  <label className="ui-label">Kết quả kiểm thử tự động</label>
                  <input className="ui-input" value={contractForm.test_summary || ""} onChange={(e) => setContractForm({ ...contractForm, test_summary: e.target.value })} />
                </div>
                <div>
                  <label className="ui-label">Số HĐĐT HKD (2C26TAA)</label>
                  <input className="ui-input" value={contractForm.invoice_number || ""} onChange={(e) => setContractForm({ ...contractForm, invoice_number: e.target.value })} />
                </div>
                <div>
                  <label className="ui-label">Chỉnh/lùi ngày ký Chủ HKD (Đợt 1)</label>
                  <input className="ui-input" type="datetime-local" value={contractForm.owner_signed_at || ""} onChange={(e) => setContractForm({ ...contractForm, owner_signed_at: e.target.value })} />
                </div>
                <div>
                  <label className="ui-label">Chỉnh ngày ký Chủ HKD (Đợt 2)</label>
                  <input className="ui-input" type="datetime-local" value={contractForm.acceptance_owner_signed_at || ""} onChange={(e) => setContractForm({ ...contractForm, acceptance_owner_signed_at: e.target.value })} />
                </div>
              </div>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 14 }}>
              <AppButton variant="secondary" onClick={() => setShowContractForm(false)}>Hủy</AppButton>
              <AppButton variant="primary" disabled={busy} onClick={saveContract}>
                {busy ? "Đang lưu..." : "Lưu Hợp đồng HKD"}
              </AppButton>
            </div>
          </div>
        </div>
      )}

      {/* Modal Thêm/Sửa Hộ Kinh Doanh */}
      {showPartnerForm && (
        <div className="modal-backdrop" onClick={() => setShowPartnerForm(false)}>
          <div className="modal-card" style={{ maxWidth: 720, maxHeight: "90vh", overflowY: "auto" }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ marginTop: 0 }}>{editingPartnerId ? "Cập nhật Hộ Kinh Doanh" : "Thêm Hộ Kinh Doanh mới"}</h3>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              <div><label className="ui-label">Tên Hộ Kinh Doanh (*)</label><input className="ui-input" value={partnerForm.name} onChange={(e) => setPartnerForm({ ...partnerForm, name: e.target.value })} /></div>
              <div><label className="ui-label">Mã số thuế (*)</label><input className="ui-input" value={partnerForm.tax_code} onChange={(e) => setPartnerForm({ ...partnerForm, tax_code: e.target.value })} /></div>
              <div><label className="ui-label">Chủ Hộ Kinh Doanh (*)</label><input className="ui-input" value={partnerForm.owner_name} onChange={(e) => setPartnerForm({ ...partnerForm, owner_name: e.target.value })} /></div>
              <div><label className="ui-label">Điện thoại</label><input className="ui-input" value={partnerForm.owner_phone || ""} onChange={(e) => setPartnerForm({ ...partnerForm, owner_phone: e.target.value })} /></div>
              <div style={{ gridColumn: "span 2" }}><label className="ui-label">Địa chỉ ĐKHKD</label><input className="ui-input" value={partnerForm.address || ""} onChange={(e) => setPartnerForm({ ...partnerForm, address: e.target.value })} /></div>
              <div><label className="ui-label">Số TK Ngân hàng HKD</label><input className="ui-input" value={partnerForm.bank_account || ""} onChange={(e) => setPartnerForm({ ...partnerForm, bank_account: e.target.value })} /></div>
              <div><label className="ui-label">Tên Ngân hàng</label><input className="ui-input" value={partnerForm.bank_name || ""} onChange={(e) => setPartnerForm({ ...partnerForm, bank_name: e.target.value })} /></div>
            </div>
            <div style={{ marginTop: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                <b>Ngành nghề kinh doanh trên GCN ĐKHKD</b>
                <AppButton size="sm" variant="secondary" onClick={() => setPartnerForm((p) => ({ ...p, business_lines: [...p.business_lines, { code: "", name: "", is_primary: false }] }))}>+ Thêm ngành</AppButton>
              </div>
              {partnerForm.business_lines.map((b, i) => (
                <div key={i} style={{ display: "grid", gridTemplateColumns: "90px 1fr 75px 36px", gap: 6, marginBottom: 5 }}>
                  <input className="ui-input" value={b.code} onChange={(e) => updateBizLine(i, { code: e.target.value })} placeholder="7212" />
                  <input className="ui-input" value={b.name} onChange={(e) => updateBizLine(i, { name: e.target.value })} placeholder="Tên ngành nghề" />
                  <label style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 4 }}>
                    <input type="checkbox" checked={Boolean(b.is_primary)} onChange={(e) => updateBizLine(i, { is_primary: e.target.checked })} /> Chính
                  </label>
                  <AppButton size="sm" variant="secondary" onClick={() => setPartnerForm((p) => ({ ...p, business_lines: p.business_lines.filter((_, idx) => idx !== i) }))}>✕</AppButton>
                </div>
              ))}
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 12 }}>
              <AppButton variant="secondary" onClick={() => setShowPartnerForm(false)}>Hủy</AppButton>
              <AppButton variant="primary" disabled={busy} onClick={savePartner}>Lưu Hộ Kinh Doanh</AppButton>
            </div>
          </div>
        </div>
      )}

      {/* Modal kết quả thẩm định chữ ký số */}
      {verifyData && (
        <div className="modal-backdrop" onClick={() => setVerifyData(null)}>
          <div className="modal-card" style={{ maxWidth: 580 }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ marginTop: 0 }}>🛡️ Thẩm định Chữ ký số — {verifyData.contract_code}</h3>
            {(
              [
                ["Quyết định R&D", verifyData.decision],
                ["Hợp đồng HKD", verifyData.contract],
                ["Biên bản Nghiệm thu", verifyData.acceptance],
                ["Biên bản Thanh lý", verifyData.liquidation],
              ] as const
            ).map(([label, entry]) => (
              <div key={label} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 10, marginBottom: 8 }}>
                <div style={{ fontWeight: 700 }}>
                  {label}: {entry.present ? (entry.valid ? "✅ Hợp lệ mật mã" : "❌ Chưa hợp lệ") : "⏳ Chưa ký số"}
                </div>
                {entry.signatures.map((s, idx) => (
                  <div key={idx} style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                    CN: <b>{s.signer_cn}</b> · Issuer: {s.issuer_cn} · Intact: {String(s.intact)} · Trusted: {String(s.trusted)} · Ký lúc: {s.signed_at}
                  </div>
                ))}
              </div>
            ))}
            <div style={{ textAlign: "right" }}>
              <AppButton variant="primary" onClick={() => setVerifyData(null)}>Đóng</AppButton>
            </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}
