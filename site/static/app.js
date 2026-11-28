/* ECO · FACTORY MANAGEMENT & REGIONAL DISTRIBUTION APPLICATION (KILLER EDITION) */
(function () {
  "use strict";

  const REGION_COORDS = {
    tashkent_city: { lat: 41.2995, lon: 69.2401, name: "Toshkent shahri" },
    tashkent_region: { lat: 41.2825, lon: 69.8597, name: "Toshkent viloyati" },
    samarkand: { lat: 39.6542, lon: 66.9597, name: "Samarqand viloyati" },
    bukhara: { lat: 39.7675, lon: 64.4217, name: "Buxoro viloyati" },
    andijan: { lat: 40.7821, lon: 72.3442, name: "Andijon viloyati" },
    fergana: { lat: 40.3864, lon: 71.7864, name: "Farg'ona viloyati" },
    namangan: { lat: 40.9983, lon: 71.6726, name: "Namangan viloyati" },
    kashkadarya: { lat: 38.8606, lon: 65.7891, name: "Qashqadaryo viloyati" },
    surkhandarya: { lat: 37.2286, lon: 67.2783, name: "Surxondaryo viloyati" },
    khorezm: { lat: 41.5504, lon: 60.6315, name: "Xorazm viloyati" },
    navoiy: { lat: 40.0844, lon: 65.3792, name: "Navoiy viloyati" },
    jizzakh: { lat: 40.1158, lon: 67.8422, name: "Jizzax viloyati" },
    sirdaryo: { lat: 40.4939, lon: 68.7844, name: "Sirdaryo viloyati" },
    karakalpakstan: { lat: 42.4604, lon: 59.6166, name: "Qoraqalpog'iston Res." },
  };

  const state = {
    user: null,
    summary: {},
    dealers: [],
    warehouse: [],
    movements: [],
    shipments: [],
    orders: [],
    finances: [],
    audit: [],
    products: [],
    users: [],
    statuses: {},
    statusEmojis: {},
    flow: [],
    activeTab: "overview",
    activeMap: null,
    activeMapMarker: null,
    dealersMap: null,
    dealersMarkers: [],
    currentDrillRegion: null,
    currentDrillDistrict: null,
    regionDistrictsSummary: null,
  };

  // ---------------- YORDAMCHILAR ----------------
  function money(n) {
    return Number(n || 0)
      .toLocaleString("en-US")
      .replace(/,/g, " ");
  }

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtDt(s) {
    if (!s) return "-";
    const m = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})/.exec(s);
    if (!m) return s;
    return `${m[3]}.${m[2]}.${m[1]} ${m[4]}:${m[5]}`;
  }

  let toastTimer = null;
  function showToast(msg, isError = false) {
    const el = document.getElementById("siteToast");
    el.textContent = msg;
    el.classList.toggle("error", Boolean(isError));
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
  }

  async function api(path, options = {}) {
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      options.headers || {}
    );
    const resp = await fetch(path, {
      method: options.method || "GET",
      headers,
      body: options.body,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || data.ok === false) {
      throw new Error(data.error || `Server xatosi (${resp.status})`);
    }
    return data;
  }

  function getRegionDistrictsList(rKey) {
    const d = state.dealers.find((x) => x.region_key === rKey);
    if (d && d.districts_json) {
      try {
        return JSON.parse(d.districts_json);
      } catch (e) {
        // fallback
      }
    }
    return [];
  }

  // ---------------- MODALLAR BOSHQARUVI ----------------
  function openModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove("hidden");
  }

  function closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.add("hidden");
  }

  function initModals() {
    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
    });
    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (e) => {
        if (e.target === backdrop) backdrop.classList.add("hidden");
      });
    });
  }

  // ---------------- TAB NAVIGATION ----------------
  function switchTab(tabId) {
    state.activeTab = tabId;
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabId);
    });

    const panes = {
      overview: "tabOverview",
      warehouse: "tabWarehouse",
      shipments: "tabShipments",
      dealers: "tabDealers",
      orders: "tabOrders",
      finance: "tabFinance",
      products: "tabProducts",
      users: "tabUsers",
      audit: "tabAudit",
    };

    Object.values(panes).forEach((id) => {
      const pane = document.getElementById(id);
      if (pane) pane.classList.remove("active");
    });

    const activeEl = document.getElementById(panes[tabId]);
    if (activeEl) activeEl.classList.add("active");

    // Re-render target
    if (tabId === "overview") renderOverview();
    else if (tabId === "warehouse") renderWarehouse();
    else if (tabId === "shipments") renderShipments();
    else if (tabId === "dealers") {
      // By default ensure Level 1 is open
      if (!state.currentDrillRegion) {
        showLevelView("all");
      }
      renderDealers();
    } else if (tabId === "orders") renderOrders();
    else if (tabId === "finance") renderFinance();
    else if (tabId === "products") renderProducts();
    else if (tabId === "users") renderUsers();
    else if (tabId === "audit") renderAudit();
  }

  function showLevelView(level) {
    const vAll = document.getElementById("viewAllRegions");
    const vDist = document.getElementById("viewRegionDistricts");
    const vOrders = document.getElementById("viewDistrictOrders");

    if (level === "all") {
      state.currentDrillRegion = null;
      state.currentDrillDistrict = null;
      if (vAll) vAll.classList.remove("hidden");
      if (vDist) vDist.classList.add("hidden");
      if (vOrders) vOrders.classList.add("hidden");
      if (state.dealersMap) {
        setTimeout(() => state.dealersMap.invalidateSize(), 150);
      }
    } else if (level === "districts") {
      state.currentDrillDistrict = null;
      if (vAll) vAll.classList.add("hidden");
      if (vDist) vDist.classList.remove("hidden");
      if (vOrders) vOrders.classList.add("hidden");
    } else if (level === "orders") {
      if (vAll) vAll.classList.add("hidden");
      if (vDist) vDist.classList.add("hidden");
      if (vOrders) vOrders.classList.remove("hidden");
    }

    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // ---------------- 1. OVERVIEW RENDERING ----------------
  function renderOverview() {
    const s = state.summary || {};
    const setT = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };

    setT("kpiTodaySales", `${money(s.today_sales)} so'm`);
    setT("kpiMonthSales", `${money(s.month_sales)} so'm`);
    setT("kpiTotalOrders", `${state.orders.length} ta buyurtma`);
    setT("kpiWarehouseStock", `${money(s.warehouse_stock_qty)} dona`);
    setT("kpiWarehouseCost", `Tannarx qiymati: ${money(s.warehouse_cost_value)} so'm`);
    setT("kpiDealerDebt", `${money(s.total_dealer_debt)} so'm`);
    setT("kpiDealerStock", `Dilerlar omborida: ${money(s.dealers_stock_qty)} dona`);

    // Overview dealers short table
    const dBody = document.getElementById("overviewDealersTable");
    if (dBody) {
      dBody.innerHTML = state.dealers.slice(0, 7).map((d) => `
        <tr>
          <td><strong>${esc(d.region_name)}</strong></td>
          <td>${esc(d.dealer_name)}</td>
          <td><strong class="gold">${money(d.total_sales)} so'm</strong></td>
          <td><span class="${d.debt > 0 ? "danger" : ""}">${money(d.debt)} so'm</span></td>
          <td>${money(d.total_stock)} ta</td>
        </tr>
      `).join("");
    }

    // Overview recent orders table
    const oBody = document.getElementById("overviewOrdersTable");
    if (oBody) {
      oBody.innerHTML = state.orders.slice(0, 7).map((o) => `
        <tr>
          <td>№${o.id}</td>
          <td>${esc(o.user_name)}</td>
          <td>${esc(o.region_name || "Toshkent")}</td>
          <td><strong class="gold">${money(o.total)} so'm</strong></td>
          <td><span class="badge badge-${esc(o.status)}">${esc(o.status_label)}</span></td>
        </tr>
      `).join("");
    }
  }

  // ---------------- 2. WAREHOUSE RENDERING ----------------
  function renderWarehouse() {
    const grid = document.getElementById("warehouseStockCards");
    grid.innerHTML = state.warehouse.map((w) => {
      const inTransit = w.in_transit_qty || 0;
      const imgPath = w.image ? (w.image.startsWith("/") ? w.image : "/" + w.image) : `/images/${w.key}.jpg`;

      return `
        <div class="stock-card">
          <div class="stock-media-wrap">
            <img src="${esc(imgPath)}" alt="${esc(w.name)}" class="stock-prod-thumb" onerror="this.src='/images/${esc(w.key)}.jpg'" />
            <span class="badge ${w.active ? "badge-accepted" : "badge-cancelled"}">
              ${w.active ? "Sotuvda faol" : "Nofaol"}
            </span>
          </div>

          <div class="stock-head">
            <div class="stock-name">
              <h4>${esc(w.name)}</h4>
              <span>Kod: <code>${esc(w.key)}</code></span>
            </div>
          </div>

          <div class="stock-qty-row">
            <div class="stock-big">${money(w.stock_qty)} <span>dona</span></div>
            <div class="stock-transit">🚚 Yo'lda: ${money(inTransit)} ta</div>
          </div>

          <div class="stock-pricing-grid">
            <div>
              <span>Tannarx</span>
              <strong>${money(w.cost_price)} so'm</strong>
            </div>
            <div>
              <span>Ulgurji (Diler)</span>
              <strong>${money(w.wholesale_price)} so'm</strong>
            </div>
            <div>
              <span>Chakana</span>
              <strong>${money(w.retail_price)} so'm</strong>
            </div>
          </div>

          <div class="stock-actions">
            <button type="button" class="btn btn-primary btn-sm flex-1" data-action="quick-kirim" data-pid="${w.product_id}" data-cost="${w.cost_price}">
              ➕ Kirim qilish
            </button>
            <button type="button" class="btn btn-secondary btn-sm" data-action="pricing" data-pid="${w.product_id}" data-pname="${esc(w.name)}" data-cost="${w.cost_price}" data-ws="${w.wholesale_price}" data-ret="${w.retail_price}">
              🏷 Narxlar
            </button>
          </div>
        </div>
      `;
    }).join("");

    const mBody = document.getElementById("warehouseMovementsTable");
    mBody.innerHTML = state.movements.length
      ? state.movements.map((m) => {
          const typeBadge = m.type === "in" ? `<span class="badge badge-accepted">➕ Kirim</span>` :
                            m.type === "out" ? `<span class="badge badge-cancelled">➖ Chiqim</span>` :
                            `<span class="badge badge-preparing">🔄 ${esc(m.type)}</span>`;
          return `
            <tr>
              <td>№${m.id}</td>
              <td><strong>${esc(m.product_name)}</strong></td>
              <td>${typeBadge}</td>
              <td><strong>${m.type === "in" ? "+" : "-"}${money(m.qty)} ta</strong></td>
              <td>${money(m.unit_cost)} so'm</td>
              <td>${money(m.total_cost)} so'm</td>
              <td><span class="muted small">${esc(m.note || "-")}</span></td>
              <td>${fmtDt(m.created_at)}</td>
            </tr>
          `;
        }).join("")
      : `<tr><td colspan="8" class="text-center muted" style="padding:24px;">Harakatlar jurnali bo'sh</td></tr>`;
  }

  // ---------------- 3. SHIPMENTS RENDERING ----------------
  function renderShipments() {
    const sBody = document.getElementById("shipmentsTable");
    const rKey = document.getElementById("shipmentRegionFilter").value;
    const st = document.getElementById("shipmentStatusFilter").value;

    const filtered = state.shipments.filter((s) => {
      if (rKey && s.region_key !== rKey) return false;
      if (st && s.status !== st) return false;
      return true;
    });

    sBody.innerHTML = filtered.length
      ? filtered.map((s) => {
          const statusBadge =
            s.status === "sent" ? `<span class="badge badge-preparing">🚚 Yo'lda</span>` :
            s.status === "accepted" ? `<span class="badge badge-accepted">✅ Qabul qilingan</span>` :
            s.status === "partial" ? `<span class="badge badge-warning">⚠️ Qisman (${s.accepted_qty}/${s.qty})</span>` :
            `<span class="badge badge-cancelled">❌ Bekor</span>`;

          const actionBtn = s.status === "sent"
            ? `<button type="button" class="btn btn-secondary btn-sm" data-action="update-shipment" data-sid="${s.id}" data-sno="${esc(s.shipment_no)}" data-rname="${esc(s.region_name)}" data-pname="${esc(s.product_name)}" data-qty="${s.qty}">Holatni o'zgartirish</button>`
            : `<span class="muted small">Bajarilgan</span>`;

          return `
            <tr>
              <td><strong>${esc(s.shipment_no)}</strong></td>
              <td>${esc(s.region_name)}</td>
              <td>${esc(s.dealer_name)}<br><span class="muted small">${esc(s.dealer_phone)}</span></td>
              <td><strong>${esc(s.product_name)}</strong></td>
              <td>${money(s.qty)} dona</td>
              <td>${money(s.unit_price)} so'm</td>
              <td><strong>${money(s.total_amount)} so'm</strong></td>
              <td><span class="badge ${s.model_type === "wholesale" ? "badge-preparing" : "badge-new"}">${s.model_type === "wholesale" ? "Ulgurji" : "Realizatsiya"}</span></td>
              <td>${statusBadge}</td>
              <td>${fmtDt(s.created_at)}</td>
              <td>${actionBtn}</td>
            </tr>
          `;
        }).join("")
      : `<tr><td colspan="11" class="text-center muted" style="padding:24px;">Jo'natmalar topilmadi</td></tr>`;
  }

  // ---------------- 4. DEALERS & REGIONS MULTI-LEVEL RENDERING ----------------
  function renderDealersMap() {
    const host = document.getElementById("dealersMap");
    if (!host || !window.L) return;

    if (!state.dealersMap) {
      state.dealersMap = L.map(host, {
        center: [41.3775, 64.5853], // O'zbekiston markazi
        zoom: 6,
        attributionControl: false,
      });
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 18,
      }).addTo(state.dealersMap);
    }

    // Clear old markers
    state.dealersMarkers.forEach((m) => state.dealersMap.removeLayer(m));
    state.dealersMarkers = [];

    // Add marker for each dealer/region
    state.dealers.forEach((d) => {
      const coords = REGION_COORDS[d.region_key] || { lat: 41.2995, lon: 69.2401 };
      const isUnassigned = !d.dealer_name || d.dealer_name === "Biriktirilmagan" || d.status === "unassigned";
      const isBlocked = !isUnassigned && !d.active;

      const markerColor = isBlocked ? "#ef4444" : isUnassigned ? "#f59e0b" : "#10b981";
      const marker = L.circleMarker([coords.lat, coords.lon], {
        radius: 9,
        fillColor: markerColor,
        color: "#ffffff",
        weight: 2,
        opacity: 1,
        fillOpacity: 0.9,
      }).addTo(state.dealersMap);

      const popupHtml = `
        <div style="font-family:sans-serif;min-width:220px;padding:4px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <strong style="font-size:14px;color:#d4af37;">🏛 ${esc(d.region_name)}</strong>
            <span style="font-size:10px;padding:2px 6px;border-radius:4px;background:${markerColor};color:#fff;">
              ${isBlocked ? "Bloklangan" : isUnassigned ? "Tayinlanmagan" : "Faol Diler"}
            </span>
          </div>
          <div style="font-size:12px;margin-bottom:6px;line-height:1.4;">
            👤 Diler: <b>${esc(d.dealer_name)}</b><br>
            📞 Tel: <a href="tel:${esc(d.phone)}" style="color:#d4af37;text-decoration:none;">${esc(d.phone || "Kiritilmagan")}</a>
          </div>
          <div style="background:rgba(0,0,0,0.06);padding:6px;border-radius:4px;font-size:11px;margin-bottom:8px;line-height:1.5;">
            📦 Zakazlar: <b>${d.total_orders} ta</b> (${money(d.total_sales)} so'm)<br>
            🏢 Tumanlar: <b>${d.districts_count || 12} ta</b> | Qoldiq: <b>${money(d.total_stock)} ta</b><br>
            🧾 Qarzdorlik: <b style="color:${d.debt > 0 ? "#ef4444" : "#10b981"}">${money(d.debt)} so'm</b>
          </div>
          <button type="button" class="btn btn-primary btn-sm" style="width:100%;margin-bottom:6px;font-size:12px;" onclick="window.ecoApp.openRegionDrill('${esc(d.region_key)}')">
            🔍 Tumanlar va Zakazlarga kirish ➡️
          </button>
          <div style="display:flex;gap:4px;">
            <a href="https://yandex.uz/maps/?pt=${coords.lon},${coords.lat}&z=11&l=map" target="_blank" rel="noopener" class="btn btn-secondary btn-sm" style="flex:1;text-align:center;font-size:11px;background:#fc3f1d;color:#fff;text-decoration:none;">
              🧭 Yandex
            </a>
            <a href="https://www.google.com/maps?q=${coords.lat},${coords.lon}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm" style="flex:1;text-align:center;font-size:11px;background:#4285f4;color:#fff;text-decoration:none;">
              📍 Google
            </a>
          </div>
        </div>
      `;

      marker.bindPopup(popupHtml);
      state.dealersMarkers.push(marker);
    });

    setTimeout(() => state.dealersMap.invalidateSize(), 200);
  }

  function renderDealers() {
    renderDealersMap();

    const grid = document.getElementById("dealersCardsGrid");
    const q = (document.getElementById("dealersSearchInput")?.value || "").trim().toLowerCase();
    const stFilter = document.getElementById("dealersStatusFilter")?.value || "";

    const filtered = state.dealers.filter((d) => {
      const isUnassigned = !d.dealer_name || d.dealer_name === "Biriktirilmagan" || d.status === "unassigned";
      const isBlocked = !isUnassigned && !d.active;
      const isActive = !isUnassigned && d.active;

      if (stFilter === "active" && !isActive) return false;
      if (stFilter === "blocked" && !isBlocked) return false;
      if (stFilter === "unassigned" && !isUnassigned) return false;

      if (q) {
        const text = `${d.region_name} ${d.dealer_name} ${d.phone} ${d.tg_username}`.toLowerCase();
        if (!text.includes(q)) return false;
      }
      return true;
    });

    grid.innerHTML = filtered.length
      ? filtered.map((d) => {
          const isUnassigned = !d.dealer_name || d.dealer_name === "Biriktirilmagan" || d.status === "unassigned";
          const isBlocked = !isUnassigned && !d.active;

          const badge = isUnassigned
            ? `<span class="badge badge-unassigned">🟡 Biriktirilmagan</span>`
            : isBlocked
            ? `<span class="badge badge-blocked">🔴 Bloklangan</span>`
            : `<span class="badge badge-accepted">🟢 Faol</span>`;

          const coords = REGION_COORDS[d.region_key] || { lat: 41.2995, lon: 69.2401 };

          return `
            <div class="dealer-card ${isBlocked ? "blocked-card" : ""}">
              <div class="dealer-head">
                <div class="dealer-title">
                  <h4>🏛 ${esc(d.region_name)}</h4>
                  <span>
                    👤 ${esc(d.dealer_name)} · 
                    <a href="tel:${esc(d.phone)}" style="color:var(--gold);text-decoration:none">${esc(d.phone || "Telefon yo'q")}</a>
                    ${d.tg_username ? ` · <a href="https://t.me/${esc(d.tg_username)}" target="_blank" rel="noopener" style="color:var(--text-muted);text-decoration:none">@${esc(d.tg_username)}</a>` : ""}
                  </span>
                </div>
                ${badge}
              </div>

              <div class="dealer-stats-row">
                <div class="stat-item">
                  <span>🏢 Tumanlar</span>
                  <strong>${d.districts_count || 12} ta</strong>
                </div>
                <div class="stat-item">
                  <span>📦 Buyurtmalar</span>
                  <strong>${d.total_orders} ta</strong>
                </div>
                <div class="stat-item">
                  <span>💰 Jami Savdo</span>
                  <strong>${money(d.total_sales)} so'm</strong>
                </div>
                <div class="stat-item">
                  <span>🧾 Qarzdorlik</span>
                  <strong class="${d.debt > 0 ? "danger" : ""}">${money(d.debt)} so'm</strong>
                </div>
              </div>

              <div class="dealer-actions" style="flex-direction:column;gap:8px;">
                <button type="button" class="btn btn-gold btn-sm" style="width:100%;font-weight:600" data-action="drill-region" data-rkey="${esc(d.region_key)}">
                  🔍 Tumanlar va Buyurtmalar (Drill-Down) ➡️
                </button>

                <div style="display:flex;gap:6px;width:100%;">
                  <button type="button" class="btn btn-secondary btn-sm flex-1" data-action="edit-dealer" data-did="${d.id}">
                    ✏️ Tahrirlash
                  </button>
                  <button type="button" class="btn ${isBlocked ? "btn-secondary" : "btn-danger"} btn-sm" data-action="toggle-block-dealer" data-did="${d.id}" data-active="${d.active ? 0 : 1}">
                    ${d.active ? "🔒 Bloklash" : "🔓 Ochish"}
                  </button>
                  <button type="button" class="btn btn-primary btn-sm flex-1" data-action="ship-to-dealer" data-rkey="${esc(d.region_key)}">
                    🚚 Jo'natish
                  </button>
                  ${d.debt > 0 ? `<button type="button" class="btn btn-gold btn-sm" data-action="pay-dealer" data-did="${d.id}" data-rname="${esc(d.region_name)}" data-debt="${d.debt}">💵 To'lov</button>` : ""}
                </div>

                <div style="display:flex;gap:6px;width:100%;font-size:11px;">
                  <a href="https://yandex.uz/maps/?pt=${coords.lon},${coords.lat}&z=11&l=map" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-yandex" style="flex:1;text-align:center;text-decoration:none;">
                    🧭 Yandex Karta
                  </a>
                  <a href="https://www.google.com/maps?q=${coords.lat},${coords.lon}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-gmaps" style="flex:1;text-align:center;text-decoration:none;">
                    📍 Google Maps
                  </a>
                </div>
              </div>
            </div>
          `;
        }).join("")
      : `<div class="text-center muted" style="padding:32px;grid-column:1/-1;">Qidiruv bo'yicha dilerlar topilmadi</div>`;
  }

  // Level 2: Drill-down into Region -> Districts
  async function openRegionDrillDown(regionKey) {
    try {
      showToast("Hudud tumanlari yuklanmoqda...");
      const res = await api(`/api/site/regions/${regionKey}/districts`);
      const data = res.data;
      state.currentDrillRegion = regionKey;
      state.regionDistrictsSummary = data;

      showLevelView("districts");

      const rName = data.region.name;
      const d = data.dealer || {};
      const coords = REGION_COORDS[regionKey] || { lat: 41.2995, lon: 69.2401 };

      document.getElementById("drillRegionTitle").textContent = `🏛 ${rName}`;
      document.getElementById("districtsHeaderTitle").textContent = `${rName} — ${data.districts.length} ta Tuman va Shahar`;

      // Region dealer summary card
      const summaryCard = document.getElementById("regionDealerSummaryCard");
      const isUnassigned = !d.dealer_name || d.dealer_name === "Biriktirilmagan";
      const isBlocked = !isUnassigned && !d.active;

      summaryCard.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:16px;">
          <div>
            <h3 style="margin:0 0 6px 0;display:flex;align-items:center;gap:8px;">
              <span>👤 Diler: <b>${esc(d.dealer_name || "Tayinlanmagan")}</b></span>
              <span class="badge ${isBlocked ? "badge-blocked" : isUnassigned ? "badge-unassigned" : "badge-accepted"}">
                ${isBlocked ? "🔴 Bloklangan" : isUnassigned ? "🟡 Tayinlanmagan" : "🟢 Faol"}
              </span>
            </h3>
            <div class="muted small" style="line-height:1.6;">
              📞 Telefon: <a href="tel:${esc(d.phone)}" style="color:var(--gold);text-decoration:none">${esc(d.phone || "Mavjud emas")}</a>
              ${d.tg_username ? ` · Telegram: <a href="https://t.me/${esc(d.tg_username)}" target="_blank" rel="noopener" style="color:var(--gold)">@${esc(d.tg_username)}</a>` : ""}
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-secondary btn-sm" data-action="edit-dealer" data-did="${d.id}">
              ✏️ Dilerni Tahrirlash
            </button>
            <button type="button" class="btn btn-primary btn-sm" data-action="ship-to-dealer" data-rkey="${esc(regionKey)}">
              🚚 Tovar Jo'natish
            </button>
            <a href="https://yandex.uz/maps/?pt=${coords.lon},${coords.lat}&z=11&l=map" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-yandex" style="text-decoration:none;">
              🧭 Yandex
            </a>
            <a href="https://www.google.com/maps?q=${coords.lat},${coords.lon}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-gmaps" style="text-decoration:none;">
              📍 Google
            </a>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(180px, 1fr));gap:12px;margin-top:16px;background:rgba(255,255,255,0.02);padding:12px;border-radius:8px;">
          <div>
            <span class="muted small">Jami buyurtmalar:</span><br>
            <strong class="gold" style="font-size:1.15rem">${data.orders.length} ta</strong>
          </div>
          <div>
            <span class="muted small">Jami savdo aylanmasi:</span><br>
            <strong class="gold" style="font-size:1.15rem">${money(data.orders.reduce((acc, o) => acc + (o.status !== "cancelled" ? o.total : 0), 0))} so'm</strong>
          </div>
          <div>
            <span class="muted small">Diler ombori qoldig'i:</span><br>
            <strong style="font-size:1.15rem">${money(d.total_stock || 0)} dona</strong>
          </div>
          <div>
            <span class="muted small">Diler qarzdorligi:</span><br>
            <strong class="${d.debt > 0 ? "danger" : ""}" style="font-size:1.15rem">${money(d.debt || 0)} so'm</strong>
          </div>
        </div>
      `;

      // Render districts grid
      const dGrid = document.getElementById("districtsGrid");
      dGrid.innerHTML = data.districts.map((dist) => {
        const hasOrders = dist.orders_count > 0;
        return `
          <div class="district-card ${hasOrders ? "has-orders" : ""}">
            <div class="district-head">
              <div class="district-title">
                <h4>🏢 ${esc(dist.name)}</h4>
                <span>Oxirgi zakaz: ${esc(dist.last_order_at)}</span>
              </div>
              <span class="badge ${hasOrders ? "badge-accepted" : "badge-new"}">
                ${dist.orders_count} ta zakaz
              </span>
            </div>

            <div class="district-stats">
              <div class="stat-box">
                <span>Jami summa:</span>
                <strong>${money(dist.total_amount)} so'm</strong>
              </div>
            </div>

            <div style="display:flex;gap:6px;margin-top:10px;">
              <button type="button" class="btn ${hasOrders ? "btn-gold" : "btn-secondary"} btn-sm flex-1" data-action="drill-district" data-rkey="${esc(regionKey)}" data-dist="${esc(dist.name)}">
                📦 Zakazlarni ko'rish (${dist.orders_count}) ➡️
              </button>
              <a href="https://yandex.uz/maps/?text=${encodeURIComponent(rName + ' ' + dist.name)}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-yandex" title="Yandex Kartada qidirish" style="text-decoration:none;">
                🧭
              </a>
              <a href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(rName + ' ' + dist.name)}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-gmaps" title="Google Maps'da qidirish" style="text-decoration:none;">
                📍
              </a>
            </div>
          </div>
        `;
      }).join("");

    } catch (err) {
      showToast(err.message, true);
    }
  }

  // Level 3: Specific District Orders Table
  function openDistrictOrders(regionKey, districtName) {
    state.currentDrillDistrict = districtName;
    showLevelView("orders");

    const data = state.regionDistrictsSummary || { orders: [] };
    const rName = data.region?.name || "Viloyat";

    document.getElementById("drillBreadcrumbRegion").textContent = rName;
    document.getElementById("drillDistrictTitle").textContent = districtName;
    document.getElementById("districtOrdersTableTitle").textContent = `${rName} · ${districtName} bo'yicha mijozlar va buyurtmalar`;

    // Map links row
    const mapLinksRow = document.getElementById("districtMapLinksRow");
    mapLinksRow.innerHTML = `
      <a href="https://yandex.uz/maps/?text=${encodeURIComponent(rName + ' ' + districtName)}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-yandex" style="text-decoration:none;">
        🧭 Yandex Xaritada ochish
      </a>
      <a href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(rName + ' ' + districtName)}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-gmaps" style="text-decoration:none;">
        📍 Google Maps'da ochish
      </a>
    `;

    // Filter orders
    const orders = data.orders.filter((o) => {
      if (!districtName || districtName === "all") return true;
      return o.district === districtName;
    });

    const oBody = document.getElementById("districtOrdersTableBody");
    oBody.innerHTML = orders.length
      ? orders.map((o) => {
          const itemsText = o.items.map((i) => `${esc(i.product_name)} × ${i.qty}`).join(", ");
          const statusBadge = `<span class="badge badge-${esc(o.status)}">${esc(state.statusEmojis[o.status] || "")} ${esc(state.statuses[o.status] || o.status)}</span>`;

          return `
            <tr>
              <td><strong>№${o.id}</strong></td>
              <td>${fmtDt(o.created_at)}</td>
              <td><strong>${esc(o.user_name)}</strong></td>
              <td><a href="tel:${esc(o.phone)}" style="color:var(--gold);text-decoration:none">${esc(o.phone)}</a></td>
              <td>${esc(o.district)}<br><span class="muted small">${Number(o.lat || 0).toFixed(4)}, ${Number(o.lon || 0).toFixed(4)}</span></td>
              <td><span class="muted small">${itemsText}</span></td>
              <td><strong class="gold">${money(o.total)} so'm</strong></td>
              <td>
                <div style="display:flex;gap:4px;">
                  <button type="button" class="btn btn-secondary btn-sm" data-action="view-map" data-oid="${o.id}" data-lat="${o.lat}" data-lon="${o.lon}" data-uname="${esc(o.user_name)}" data-phone="${esc(o.phone)}">
                    🗺 Karta
                  </button>
                  <a href="https://yandex.uz/maps/?rtext=~${o.lat},${o.lon}&rtt=auto" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-yandex" title="Yandex" style="text-decoration:none;">🧭</a>
                  <a href="https://www.google.com/maps?q=${o.lat},${o.lon}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-gmaps" title="Google" style="text-decoration:none;">📍</a>
                </div>
              </td>
              <td>${statusBadge}</td>
              <td>
                <button type="button" class="btn btn-secondary btn-sm" data-action="edit-order" data-oid="${o.id}">
                  ✏️ Tahrirlash
                </button>
              </td>
            </tr>
          `;
        }).join("")
      : `<tr><td colspan="10" class="text-center muted" style="padding:32px;">Ushbu tuman bo'yicha hali buyurtmalar tushmagan</td></tr>`;
  }

  // ---------------- 5. ORDERS TAB RENDERING ----------------
  function updateOrdersDistrictFilter() {
    const rKey = document.getElementById("ordersRegionFilter").value;
    const dFilter = document.getElementById("ordersDistrictFilter");
    if (!rKey) {
      dFilter.innerHTML = `<option value="">Barcha tumanlar</option>`;
      return;
    }
    const distList = getRegionDistrictsList(rKey);
    dFilter.innerHTML = `<option value="">Barcha tumanlar</option>` + distList.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
  }

  function renderOrders() {
    const oBody = document.getElementById("ordersFullTable");
    const q = document.getElementById("ordersSearchInput").value.trim().toLowerCase();
    const rKey = document.getElementById("ordersRegionFilter").value;
    const dist = document.getElementById("ordersDistrictFilter").value;
    const st = document.getElementById("ordersStatusFilter").value;

    const filtered = state.orders.filter((o) => {
      if (rKey && o.region_key !== rKey) return false;
      if (dist && o.district !== dist) return false;
      if (st && o.status !== st) return false;
      if (q) {
        const text = `${o.id} ${o.user_name} ${o.phone} ${o.district || ""}`.toLowerCase();
        if (!text.includes(q)) return false;
      }
      return true;
    });

    oBody.innerHTML = filtered.length
      ? filtered.map((o) => {
          const itemsText = o.items.map((i) => `${esc(i.product_name)} × ${i.qty}`).join(", ");
          const statusBadge = `<span class="badge badge-${esc(o.status)}">${esc(o.status_emoji)} ${esc(o.status_label)}</span>`;

          const actions = `
            <div style="display:flex;gap:4px;flex-wrap:wrap">
              <button type="button" class="btn btn-secondary btn-sm" data-action="edit-order" data-oid="${o.id}">
                ✏️ Tahrirlash
              </button>
              ${!o.is_final
                ? state.flow
                    .filter((code) => code !== o.status)
                    .slice(0, 2)
                    .map((code) => `<button type="button" class="btn btn-secondary btn-sm" data-action="set-order-status" data-oid="${o.id}" data-st="${code}">${state.statuses[code] || code}</button>`)
                    .join("")
                : ""}
            </div>
          `;

          return `
            <tr>
              <td><strong>№${o.id}</strong></td>
              <td>${fmtDt(o.created_at)}</td>
              <td><strong>${esc(o.user_name)}</strong></td>
              <td><a href="tel:${esc(o.phone)}" style="color:var(--text-main);text-decoration:none">${esc(o.phone)}</a></td>
              <td>${esc(o.region_name || "Toshkent")}</td>
              <td><strong>${esc(o.district || "Noma'lum")}</strong></td>
              <td><span class="muted small">${itemsText}</span></td>
              <td><strong class="gold">${money(o.total)} so'm</strong></td>
              <td>
                <div style="display:flex;gap:4px;align-items:center;">
                  <button type="button" class="btn btn-secondary btn-sm" data-action="view-map" data-oid="${o.id}" data-lat="${o.lat}" data-lon="${o.lon}" data-uname="${esc(o.user_name)}" data-phone="${esc(o.phone)}">
                    🗺 ${Number(o.lat || 0).toFixed(4)}, ${Number(o.lon || 0).toFixed(4)}
                  </button>
                  <a href="https://yandex.uz/maps/?rtext=~${o.lat},${o.lon}&rtt=auto" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-yandex" title="Yandex Xaritada ko'rish" style="text-decoration:none;">🧭</a>
                  <a href="https://www.google.com/maps?q=${o.lat},${o.lon}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-gmaps" title="Google Maps'da ko'rish" style="text-decoration:none;">📍</a>
                </div>
              </td>
              <td>${statusBadge}</td>
              <td>${actions}</td>
            </tr>
          `;
        }).join("")
      : `<tr><td colspan="11" class="text-center muted" style="padding:24px;">Buyurtmalar topilmadi</td></tr>`;
  }

  // ---------------- 6. FINANCE RENDERING ----------------
  function renderFinance() {
    const s = state.summary || {};
    document.getElementById("financeTotalPayments").textContent = `${money(s.total_payments_received)} so'm`;
    document.getElementById("financeTotalDebt").textContent = `${money(s.total_dealer_debt)} so'm`;
    document.getElementById("financeWarehouseVal").textContent = `${money(s.warehouse_cost_value)} so'm`;
    document.getElementById("financeDealerVal").textContent = `${money(s.dealers_stock_value)} so'm`;

    const fBody = document.getElementById("financeTransactionsTable");
    fBody.innerHTML = state.finances.length
      ? state.finances.map((f) => {
          const typeLabel = f.type === "payment_received" ? "📥 To'lov qabul qilindi" :
                            f.type === "sale_revenue" ? "🛒 Savdo tushumi" : f.type;
          return `
            <tr>
              <td>№${f.id}</td>
              <td>${esc(f.region_name || "-")}</td>
              <td><strong>${esc(f.dealer_name || "-")}</strong></td>
              <td><span class="badge ${f.type === "payment_received" ? "badge-accepted" : "badge-new"}">${typeLabel}</span></td>
              <td><strong class="gold">${money(f.amount)} so'm</strong></td>
              <td>${esc(f.payment_method)}</td>
              <td><span class="muted small">${esc(f.note || "-")}</span></td>
              <td>${fmtDt(f.created_at)}</td>
            </tr>
          `;
        }).join("")
      : `<tr><td colspan="8" class="text-center muted" style="padding:24px;">Moliyaviy amallar topilmadi</td></tr>`;
  }

  // ---------------- 7. PRODUCTS RENDERING ----------------
  function renderProducts() {
    const grid = document.getElementById("productsCardsGrid");
    const pBody = document.getElementById("productsTable");

    if (grid) {
      grid.innerHTML = state.products.map((p) => {
        const wh = (state.warehouse || []).find((w) => w.key === p.key || w.product_id === p.id) || {};
        const cost = Number(wh.cost_price || p.cost_price || 150000);
        const wholesale = Number(wh.wholesale_price || p.wholesale_price || 190000);
        const retail = Number(wh.retail_price || p.price || 225000);
        const imgPath = p.image_url || wh.image || `/images/${p.key}.jpg`;

        return `
          <div class="product-manage-card">
            <div class="product-manage-media">
              <img src="${esc(imgPath)}" alt="${esc(p.name)}" onerror="this.src='/images/${esc(p.key)}.jpg'" />
              <span class="badge ${p.active ? "badge-accepted" : "badge-cancelled"}" style="position:absolute;top:10px;right:10px;z-index:2;">
                ${p.active ? "Sotuvda Faol" : "Nofaol"}
              </span>
            </div>
            <div class="product-manage-body">
              <div class="pm-head">
                <div>
                  <h4 style="margin:0 0 4px 0;font-size:1.1rem;font-weight:700;">${esc(p.name)}</h4>
                  <span class="muted small">Tizim kodi: <code>${esc(p.key)}</code></span>
                </div>
              </div>
              <div class="pm-prices">
                <div>
                  <span>Tannarx</span>
                  <strong>${money(cost)}</strong>
                </div>
                <div>
                  <span>Ulgurji (Diler)</span>
                  <strong class="gold">${money(wholesale)}</strong>
                </div>
                <div>
                  <span>Chakana</span>
                  <strong style="color:var(--text-main);">${money(retail)}</strong>
                </div>
              </div>
              <div style="display:flex;gap:8px;margin-top:6px;">
                <button type="button" class="btn btn-secondary btn-sm flex-1" data-action="pricing" data-pid="${p.id}" data-pname="${esc(p.name)}" data-cost="${cost}" data-ws="${wholesale}" data-ret="${retail}">
                  🏷 Narxlarni sozlash
                </button>
                <button type="button" class="btn ${p.active ? "btn-secondary" : "btn-gold"} btn-sm" data-action="toggle-product" data-pid="${p.id}">
                  ${p.active ? "Muzlatish" : "Faollashtirish"}
                </button>
              </div>
            </div>
          </div>
        `;
      }).join("");
    }

    if (pBody) {
      pBody.innerHTML = state.products.map((p) => {
        const wh = (state.warehouse || []).find((w) => w.key === p.key || w.product_id === p.id) || {};
        const cost = Number(wh.cost_price || p.cost_price || 150000);
        const wholesale = Number(wh.wholesale_price || p.wholesale_price || 190000);
        const retail = Number(wh.retail_price || p.price || 225000);
        const imgPath = p.image_url || wh.image || `/images/${p.key}.jpg`;

        return `
          <tr>
            <td>
              <img src="${esc(imgPath)}" alt="${esc(p.name)}" class="table-prod-img" onerror="this.src='/images/${esc(p.key)}.jpg'" />
            </td>
            <td><strong>${esc(p.name)}</strong></td>
            <td><code>${esc(p.key)}</code></td>
            <td>${money(cost)} so'm</td>
            <td><strong class="gold">${money(wholesale)} so'm</strong></td>
            <td><strong>${money(retail)} so'm</strong></td>
            <td><span class="badge ${p.active ? "badge-accepted" : "badge-cancelled"}">${p.active ? "Faol" : "Nofaol"}</span></td>
            <td>
              <div style="display:flex;gap:6px;">
                <button type="button" class="btn btn-secondary btn-sm" data-action="pricing" data-pid="${p.id}" data-pname="${esc(p.name)}" data-cost="${cost}" data-ws="${wholesale}" data-ret="${retail}">
                  🏷 Narx
                </button>
                <button type="button" class="btn ${p.active ? "btn-secondary" : "btn-gold"} btn-sm" data-action="toggle-product" data-pid="${p.id}">
                  ${p.active ? "O'chirish" : "Yoqish"}
                </button>
              </div>
            </td>
          </tr>
        `;
      }).join("");
    }
  }

  // ---------------- 8. USERS RENDERING ----------------
  function renderUsers() {
    const uBody = document.getElementById("usersTable");
    uBody.innerHTML = state.users.map((u) => `
      <tr>
        <td><code>${u.tg_id}</code></td>
        <td><strong>${esc(u.name)}</strong></td>
        <td><a href="tel:${esc(u.phone)}" style="color:var(--text-main);text-decoration:none">${esc(u.phone)}</a></td>
        <td><span class="badge ${u.age_ok ? "badge-accepted" : "badge-warning"}">${u.age_ok ? "Tasdiqlangan 18+" : "Kutilmoqda"}</span></td>
        <td>${fmtDt(u.registered_at || u.created_at)}</td>
      </tr>
    `).join("");
  }

  // ---------------- 9. AUDIT RENDERING ----------------
  function renderAudit() {
    const aBody = document.getElementById("auditTable");
    aBody.innerHTML = state.audit.map((a) => `
      <tr>
        <td>№${a.id}</td>
        <td><strong>${esc(a.user_name)}</strong></td>
        <td><span class="badge badge-accepted">${esc(a.action)}</span></td>
        <td>${esc(a.details || "-")}</td>
        <td>${fmtDt(a.created_at)}</td>
      </tr>
    `).join("");
  }

  // ---------------- SELECT OPTIONS POPULATION ----------------
  function populateSelects() {
    const regionOptions = state.dealers.map((d) => `<option value="${esc(d.region_key)}">${esc(d.region_name)} (${esc(d.dealer_name)})</option>`).join("");

    const rFilter = document.getElementById("shipmentRegionFilter");
    if (rFilter) rFilter.innerHTML = `<option value="">Barcha viloyatlar</option>${regionOptions}`;

    const oFilter = document.getElementById("ordersRegionFilter");
    if (oFilter) oFilter.innerHTML = `<option value="">Barcha viloyatlar</option>${regionOptions}`;

    const shpSelect = document.getElementById("shipmentRegionSelect");
    if (shpSelect) shpSelect.innerHTML = regionOptions;

    const addDRegion = document.getElementById("addDealerRegion");
    if (addDRegion) {
      addDRegion.innerHTML = `<option value="">Viloyatni tanlang...</option>` +
        state.dealers.map((d) => `<option value="${esc(d.region_key)}">${esc(d.region_name)}</option>`).join("");
    }

    const editORegion = document.getElementById("editOrderRegion");
    if (editORegion) {
      editORegion.innerHTML = state.dealers.map((d) => `<option value="${esc(d.region_key)}">${esc(d.region_name)}</option>`).join("");
    }

    // Mahsulotlar selectlari
    const prodOptions = state.products.map((p) => `<option value="${p.id}" data-price="${p.price}">${esc(p.name)} (${money(p.price)} so'm)</option>`).join("");
    const addStkProd = document.getElementById("addStockProduct");
    if (addStkProd) addStkProd.innerHTML = prodOptions;
    const shpProdSel = document.getElementById("shipmentProductSelect");
    if (shpProdSel) shpProdSel.innerHTML = prodOptions;

    // To'lov diler selecti
    const dPaymentOptions = state.dealers.map((d) => `<option value="${d.id}" data-debt="${d.debt}">${esc(d.region_name)} — ${esc(d.dealer_name)} (${money(d.debt)} so'm qarz)</option>`).join("");
    const payDSel = document.getElementById("paymentDealerSelect");
    if (payDSel) payDSel.innerHTML = dPaymentOptions;
  }

  // ---------------- BOOTSTRAP ----------------
  async function loadData() {
    try {
      const data = await api("/api/site/bootstrap");
      state.user = data.user;
      state.summary = data.summary;
      state.dealers = data.dealers;
      state.warehouse = data.warehouse;
      state.movements = data.movements;
      state.shipments = data.shipments;
      state.orders = data.orders;
      state.finances = data.finances;
      state.audit = data.audit;
      state.products = data.products;
      state.users = data.users;
      state.statuses = data.statuses;
      state.statusEmojis = data.status_emojis;
      state.flow = data.flow;

      populateSelects();
      switchTab(state.activeTab);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // ---------------- HODISALAR (EVENT BINDINGS) ----------------
  function bindEvents() {
    // Contact links handler (Phone, Telegram, Instagram)
    document.addEventListener("click", (e) => {
      const a = e.target.closest("a");
      if (!a) return;
      const href = a.getAttribute("href") || "";

      if (href.startsWith("tel:")) {
        window.location.href = href;
        return;
      }

      if (href.includes("t.me/") || href.includes("instagram.com/")) {
        window.open(href, "_blank", "noopener,noreferrer");
        e.preventDefault();
        return;
      }
    });

    // Sidebar toggle (mobil)
    document.getElementById("sidebarToggle")?.addEventListener("click", () => {
      document.querySelector(".sidebar")?.classList.toggle("open");
    });

    // Nav tugmalari
    document.querySelectorAll(".nav-btn").forEach((b) => {
      b.addEventListener("click", () => switchTab(b.dataset.tab));
    });

    // Qayta yangilash tugmasi
    document.getElementById("btnRefreshAll")?.addEventListener("click", async () => {
      await loadData();
      showToast("Ma'lumotlar yangilandi ✅");
    });

    // Tezkor zaxiralash
    document.getElementById("btnQuickBackup")?.addEventListener("click", async () => {
      const btn = document.getElementById("btnQuickBackup");
      btn.disabled = true;
      try {
        const res = await api("/api/site/backup", { method: "POST" });
        showToast(`Zaxira nusxa yaratildi: ${res.filename} ✅`);
        await loadData();
      } catch (e) {
        showToast(e.message, true);
      } finally {
        btn.disabled = false;
      }
    });

    // Shortcut goto tab buttons
    document.addEventListener("click", (e) => {
      const goBtn = e.target.closest("[data-goto-tab]");
      if (goBtn) switchTab(goBtn.dataset.gotoTab);
    });

    // Modal ochuvchilar
    document.getElementById("btnOpenNewShipment")?.addEventListener("click", () => openModal("modalShipment"));
    document.getElementById("btnCreateShipmentModal")?.addEventListener("click", () => openModal("modalShipment"));
    document.getElementById("btnOpenAddStock")?.addEventListener("click", () => openModal("modalAddStock"));
    document.getElementById("btnWarehouseKirim")?.addEventListener("click", () => openModal("modalAddStock"));
    document.getElementById("btnOpenRecordPayment")?.addEventListener("click", () => openModal("modalRecordPayment"));
    document.getElementById("btnOpenAddProduct")?.addEventListener("click", () => openModal("modalAddProduct"));
    document.getElementById("btnOpenAddDealer")?.addEventListener("click", () => openModal("modalAddDealer"));
    document.getElementById("btnRefreshDealers")?.addEventListener("click", async () => {
      await loadData();
      showToast("Dilerlar va xarita yangilandi ✅");
    });

    // Breadcrumb orqaga tugmalari
    document.getElementById("btnBackToRegions")?.addEventListener("click", () => {
      showLevelView("all");
    });
    document.getElementById("btnBackToDistricts")?.addEventListener("click", () => {
      showLevelView("districts");
    });

    // 1. Kirim qilish formasi
    document.getElementById("formAddStock")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const pid = Number(document.getElementById("addStockProduct").value);
      const qty = Number(document.getElementById("addStockQty").value);
      const unit_cost = Number(document.getElementById("addStockUnitCost").value);
      const note = document.getElementById("addStockNote").value.trim();

      try {
        await api("/api/site/warehouse/stock", {
          method: "POST",
          body: JSON.stringify({ product_id: pid, qty, unit_cost, note }),
        });
        closeModal("modalAddStock");
        document.getElementById("formAddStock").reset();
        showToast("Omborga kirim qilindi ✅");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 2. Jo'natma yaratish formasi
    const shpProductSelect = document.getElementById("shipmentProductSelect");
    const shpQtyInput = document.getElementById("shipmentQty");
    const shpUnitPriceInput = document.getElementById("shipmentUnitPrice");
    const shpTotalVal = document.getElementById("shipmentTotalVal");

    function updateShipmentCalc() {
      if (!shpProductSelect || !shpUnitPriceInput || !shpTotalVal) return;
      const selected = shpProductSelect.options[shpProductSelect.selectedIndex];
      const p = state.products.find((x) => x.id === Number(selected?.value));
      const w = state.warehouse.find((x) => x.product_id === Number(selected?.value));
      if (p && !shpUnitPriceInput.value) {
        shpUnitPriceInput.value = w?.wholesale_price || Math.round(p.price * 0.8);
      }
      const qty = Number(shpQtyInput.value) || 0;
      const price = Number(shpUnitPriceInput.value) || 0;
      shpTotalVal.textContent = `${money(qty * price)} so'm`;
    }

    shpProductSelect?.addEventListener("change", () => {
      if (shpUnitPriceInput) shpUnitPriceInput.value = "";
      updateShipmentCalc();
    });
    shpQtyInput?.addEventListener("input", updateShipmentCalc);
    shpUnitPriceInput?.addEventListener("input", updateShipmentCalc);

    document.getElementById("formShipment")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const r_key = document.getElementById("shipmentRegionSelect").value;
      const pid = Number(document.getElementById("shipmentProductSelect").value);
      const qty = Number(document.getElementById("shipmentQty").value);
      const unit_price = Number(document.getElementById("shipmentUnitPrice").value);
      const model_type = document.getElementById("shipmentModelType").value;
      const note = document.getElementById("shipmentNote").value.trim();

      try {
        await api("/api/site/shipments/create", {
          method: "POST",
          body: JSON.stringify({ region_key: r_key, product_id: pid, qty, unit_price, model_type, note }),
        });
        closeModal("modalShipment");
        document.getElementById("formShipment").reset();
        showToast("Tovar dilerga jo'natildi 🚚");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 3. Jo'natma status formasi
    document.getElementById("shipmentNewStatusSelect")?.addEventListener("change", (e) => {
      const isPartial = e.target.value === "partial";
      const grp = document.getElementById("groupAcceptedQty");
      if (grp) grp.style.display = isPartial ? "block" : "none";
    });

    document.getElementById("formShipmentStatus")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const sid = Number(document.getElementById("statusShipmentId").value);
      const status = document.getElementById("shipmentNewStatusSelect").value;
      const accepted_qty = status === "partial" ? Number(document.getElementById("shipmentAcceptedQtyInput").value) : null;
      const note = document.getElementById("shipmentStatusNote").value.trim();

      try {
        await api(`/api/site/shipments/${sid}/status`, {
          method: "POST",
          body: JSON.stringify({ status, accepted_qty, note }),
        });
        closeModal("modalShipmentStatus");
        showToast("Jo'natma holati saqlandi ✅");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 4. Diler tahrirlash formasi
    document.getElementById("formEditDealer")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const did = Number(document.getElementById("editDealerId").value);
      const dealer_name = document.getElementById("editDealerName").value.trim();
      const phone = document.getElementById("editDealerPhone").value.trim();
      const tg_username = document.getElementById("editDealerUsername").value.trim();
      const debt = Number(document.getElementById("editDealerDebt").value) || 0;
      const active = document.getElementById("editDealerActive").checked ? 1 : 0;

      try {
        await api(`/api/site/dealers/${did}`, {
          method: "POST",
          body: JSON.stringify({ dealer_name, phone, tg_username, debt, active }),
        });
        closeModal("modalEditDealer");
        showToast("Diler ma'lumotlari muvaffaqiyatli saqlandi ✅");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 4b. Dilerni chiqarish (bo'shatish) tugmasi
    document.getElementById("btnRemoveDealerModal")?.addEventListener("click", async () => {
      const did = Number(document.getElementById("editDealerId").value);
      const dName = document.getElementById("editDealerName").value;
      if (!confirm(`Haqiqatan ham "${dName}" dilerini ushbu viloyatdan chiqarmoqchimisiz?`)) return;

      try {
        await api(`/api/site/dealers/${did}/remove`, { method: "POST" });
        closeModal("modalEditDealer");
        showToast("Diler viloyatdan chiqarildi va bo'shatildi 🗑");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 4c. Yangi diler tayinlash formasi
    document.getElementById("formAddDealer")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const region_key = document.getElementById("addDealerRegion").value;
      const dealer_name = document.getElementById("addDealerName").value.trim();
      const phone = document.getElementById("addDealerPhone").value.trim();
      const tg_username = document.getElementById("addDealerUsername").value.trim();
      const debt = Number(document.getElementById("addDealerDebt").value) || 0;
      const active = document.getElementById("addDealerActive").checked ? 1 : 0;

      try {
        await api("/api/site/dealers/create", {
          method: "POST",
          body: JSON.stringify({ region_key, dealer_name, phone, tg_username, debt, active }),
        });
        closeModal("modalAddDealer");
        document.getElementById("formAddDealer").reset();
        showToast("Yangi diler tayinlandi va saqlandi ✅");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 5. To'lov qabul qilish formasi
    const paymentDealerSelect = document.getElementById("paymentDealerSelect");
    paymentDealerSelect?.addEventListener("change", () => {
      const selected = paymentDealerSelect.options[paymentDealerSelect.selectedIndex];
      const debt = Number(selected?.dataset.debt) || 0;
      document.getElementById("dealerDebtDisplay").innerHTML = `Joriy qarzdorlik: <strong class="${debt > 0 ? "danger" : ""}">${money(debt)} so'm</strong>`;
    });

    document.getElementById("formRecordPayment")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const did = Number(document.getElementById("paymentDealerSelect").value);
      const amount = Number(document.getElementById("paymentAmountInput").value);
      const payment_method = document.getElementById("paymentMethodSelect").value;
      const note = document.getElementById("paymentNoteInput").value.trim();

      try {
        await api("/api/site/finance/payment", {
          method: "POST",
          body: JSON.stringify({ dealer_id: did, amount, payment_method, note }),
        });
        closeModal("modalRecordPayment");
        document.getElementById("formRecordPayment").reset();
        showToast("To'lov qabul qilindi va qarzdorlik kamaytirildi ✅");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 6. Buyurtmani tahrirlash formasi
    const editOrderRegSel = document.getElementById("editOrderRegion");
    const editOrderDistSel = document.getElementById("editOrderDistrict");
    editOrderRegSel?.addEventListener("change", () => {
      const rKey = editOrderRegSel.value;
      const dists = getRegionDistrictsList(rKey);
      editOrderDistSel.innerHTML = dists.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
    });

    document.getElementById("formEditOrder")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const oid = Number(document.getElementById("editOrderId").value);
      const user_name = document.getElementById("editOrderUserName").value.trim();
      const phone = document.getElementById("editOrderPhone").value.trim();
      const region_key = document.getElementById("editOrderRegion").value;
      const district = document.getElementById("editOrderDistrict").value;
      const total = Number(document.getElementById("editOrderTotal").value);
      const status = document.getElementById("editOrderStatus").value;

      try {
        await api(`/api/site/orders/${oid}/update`, {
          method: "POST",
          body: JSON.stringify({ user_name, phone, region_key, district, total, status }),
        });
        closeModal("modalEditOrder");
        showToast(`Buyurtma №${oid} yangilandi ✅`);
        await loadData();
        if (state.currentDrillRegion) {
          await openRegionDrillDown(state.currentDrillRegion);
          if (state.currentDrillDistrict) {
            openDistrictOrders(state.currentDrillRegion, state.currentDrillDistrict);
          }
        }
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("btnDeleteOrderModal")?.addEventListener("click", async () => {
      const oid = Number(document.getElementById("editOrderId").value);
      if (!confirm(`Haqiqatan ham №${oid} buyurtmani bekor qilmoqchimisiz?`)) return;

      try {
        await api(`/api/site/orders/${oid}/delete`, { method: "POST" });
        closeModal("modalEditOrder");
        showToast(`Buyurtma №${oid} bekor qilindi ❌`);
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 7. Narxlarni belgilash formasi
    document.getElementById("formEditPricing")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const pid = Number(document.getElementById("pricingProductId").value);
      const cost_price = Number(document.getElementById("pricingCost").value);
      const wholesale_price = Number(document.getElementById("pricingWholesale").value);
      const retail_price = Number(document.getElementById("pricingRetail").value);

      try {
        await api("/api/site/products/price", {
          method: "POST",
          body: JSON.stringify({ product_id: pid, cost_price, wholesale_price, retail_price }),
        });
        closeModal("modalEditPricing");
        showToast("Narxlar muvaffaqiyatli yangilandi ✅");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // 8. Yangi mahsulot yaratish formasi
    document.getElementById("formAddProduct")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const key = document.getElementById("newProductKey").value.trim().toLowerCase();
      const name = document.getElementById("newProductName").value.trim();
      const description = document.getElementById("newProductDesc").value.trim();
      const cost_price = Number(document.getElementById("newProductCost").value);
      const wholesale_price = Number(document.getElementById("newProductWholesale").value);
      const price = Number(document.getElementById("newProductPrice").value);

      try {
        await api("/api/site/products/create", {
          method: "POST",
          body: JSON.stringify({ key, name, description, cost_price, wholesale_price, price }),
        });
        closeModal("modalAddProduct");
        document.getElementById("formAddProduct").reset();
        showToast("Yangi mahsulot yaratildi ✅");
        await loadData();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // Filtrlash eventlari
    document.getElementById("shipmentRegionFilter")?.addEventListener("change", renderShipments);
    document.getElementById("shipmentStatusFilter")?.addEventListener("change", renderShipments);

    document.getElementById("dealersSearchInput")?.addEventListener("input", renderDealers);
    document.getElementById("dealersStatusFilter")?.addEventListener("change", renderDealers);

    document.getElementById("ordersRegionFilter")?.addEventListener("change", () => {
      updateOrdersDistrictFilter();
      renderOrders();
    });
    document.getElementById("ordersDistrictFilter")?.addEventListener("change", renderOrders);
    document.getElementById("ordersStatusFilter")?.addEventListener("change", renderOrders);
    document.getElementById("ordersSearchInput")?.addEventListener("input", renderOrders);
    document.getElementById("btnFilterOrders")?.addEventListener("click", renderOrders);

    // Dynamic Delegate Clicks
    document.addEventListener("click", async (e) => {
      const target = e.target.closest("[data-action]");
      if (!target) return;
      const action = target.dataset.action;

      // Drill down into region
      if (action === "drill-region") {
        const rKey = target.dataset.rkey;
        await openRegionDrillDown(rKey);
      }
      // Drill down into district
      else if (action === "drill-district") {
        const rKey = target.dataset.rkey;
        const dist = target.dataset.dist;
        openDistrictOrders(rKey, dist);
      }
      // Quick Kirim from warehouse card
      else if (action === "quick-kirim") {
        document.getElementById("addStockProduct").value = target.dataset.pid;
        document.getElementById("addStockUnitCost").value = target.dataset.cost;
        openModal("modalAddStock");
      }
      // Pricing modal
      else if (action === "pricing") {
        document.getElementById("pricingProductId").value = target.dataset.pid;
        document.getElementById("pricingProductName").textContent = target.dataset.pname;
        document.getElementById("pricingCost").value = target.dataset.cost;
        document.getElementById("pricingWholesale").value = target.dataset.ws;
        document.getElementById("pricingRetail").value = target.dataset.ret;
        openModal("modalEditPricing");
      }
      // Toggle product active
      else if (action === "toggle-product") {
        const pid = target.dataset.pid;
        try {
          await api(`/api/site/products/${pid}/toggle`, { method: "POST" });
          showToast("Mahsulot holati o'zgartirildi ✅");
          await loadData();
        } catch (err) {
          showToast(err.message, true);
        }
      }
      // Ship to dealer shortcut
      else if (action === "ship-to-dealer") {
        document.getElementById("shipmentRegionSelect").value = target.dataset.rkey;
        updateShipmentCalc();
        openModal("modalShipment");
      }
      // Edit dealer
      else if (action === "edit-dealer") {
        const did = Number(target.dataset.did);
        const d = state.dealers.find((x) => x.id === did);
        if (d) {
          document.getElementById("editDealerId").value = d.id;
          document.getElementById("editDealerRegionName").textContent = d.region_name;
          document.getElementById("editDealerName").value = d.dealer_name;
          document.getElementById("editDealerPhone").value = d.phone || "";
          document.getElementById("editDealerUsername").value = d.tg_username || "";
          document.getElementById("editDealerDebt").value = d.debt || 0;
          document.getElementById("editDealerActive").checked = Boolean(d.active);
          openModal("modalEditDealer");
        }
      }
      // Toggle block dealer
      else if (action === "toggle-block-dealer") {
        const did = Number(target.dataset.did);
        const active = Number(target.dataset.active);
        const actionName = active ? "faollashtirishni" : "bloklashni";
        if (!confirm(`Dilerni ${actionName} tasdiqlaysizmi?`)) return;

        try {
          await api(`/api/site/dealers/${did}/toggle-block`, {
            method: "POST",
            body: JSON.stringify({ active }),
          });
          showToast(`Diler holati yangilandi (${active ? "Faol" : "Bloklangan"}) ✅`);
          await loadData();
        } catch (err) {
          showToast(err.message, true);
        }
      }
      // Edit order
      else if (action === "edit-order") {
        const oid = Number(target.dataset.oid);
        const o = state.orders.find((x) => x.id === oid);
        if (o) {
          document.getElementById("editOrderId").value = o.id;
          document.getElementById("editOrderTitle").textContent = `№${o.id} · ${o.user_name} (${fmtDt(o.created_at)})`;
          document.getElementById("editOrderUserName").value = o.user_name;
          document.getElementById("editOrderPhone").value = o.phone;

          const regSel = document.getElementById("editOrderRegion");
          regSel.value = o.region_key || "tashkent_city";

          // Populate districts
          const dists = getRegionDistrictsList(regSel.value);
          const distSel = document.getElementById("editOrderDistrict");
          distSel.innerHTML = dists.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
          distSel.value = o.district || (dists[0] || "");

          document.getElementById("editOrderTotal").value = o.total;
          document.getElementById("editOrderStatus").value = o.status;

          openModal("modalEditOrder");
        }
      }
      // Pay dealer shortcut
      else if (action === "pay-dealer") {
        document.getElementById("paymentDealerSelect").value = target.dataset.did;
        document.getElementById("dealerDebtDisplay").innerHTML = `Joriy qarzdorlik: <strong class="danger">${money(target.dataset.debt)} so'm</strong>`;
        openModal("modalRecordPayment");
      }
      // Update shipment status
      else if (action === "update-shipment") {
        document.getElementById("statusShipmentId").value = target.dataset.sid;
        document.getElementById("statusShipmentInfo").innerHTML = `Partiya: <strong>${target.dataset.sno}</strong> (${target.dataset.rname})<br>Mahsulot: ${target.dataset.pname} — ${target.dataset.qty} dona`;
        document.getElementById("shipmentAcceptedQtyInput").value = target.dataset.qty;
        document.getElementById("groupAcceptedQty").style.display = "none";
        openModal("modalShipmentStatus");
      }
      // Change order status
      else if (action === "set-order-status") {
        const oid = target.dataset.oid;
        const status = target.dataset.st;
        try {
          await api(`/api/site/orders/${oid}/status`, {
            method: "POST",
            body: JSON.stringify({ status }),
          });
          showToast(`Buyurtma №${oid} holati yangilandi`);
          await loadData();
          if (state.currentDrillRegion) {
            await openRegionDrillDown(state.currentDrillRegion);
            if (state.currentDrillDistrict) {
              openDistrictOrders(state.currentDrillRegion, state.currentDrillDistrict);
            }
          }
        } catch (err) {
          showToast(err.message, true);
        }
      }
      // View Map Modal
      else if (action === "view-map") {
        const lat = Number(target.dataset.lat);
        const lon = Number(target.dataset.lon);
        const uname = target.dataset.uname;
        const phone = target.dataset.phone;
        const oid = target.dataset.oid;

        document.getElementById("mapModalTitle").textContent = `📍 Buyurtma №${oid} — ${uname} (${phone})`;
        document.getElementById("btnGmapsLink").href = `https://www.google.com/maps?q=${lat},${lon}`;
        document.getElementById("btnYandexLink").href = `https://yandex.uz/maps/?rtext=~${lat},${lon}&rtt=auto`;

        openModal("modalOrderMap");

        setTimeout(() => {
          const host = document.getElementById("orderMapHost");
          if (!state.activeMap && window.L) {
            state.activeMap = L.map(host, {
              center: [lat, lon],
              zoom: 14,
              attributionControl: false,
            });
            L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19 }).addTo(state.activeMap);
            state.activeMapMarker = L.marker([lat, lon]).addTo(state.activeMap);
          } else if (state.activeMap) {
            state.activeMap.setView([lat, lon], 14);
            state.activeMapMarker.setLatLng([lat, lon]);
            state.activeMap.invalidateSize();
          }
        }, 120);
      }
    });
  }

  // Global helper for Leaflet popups
  window.ecoApp = {
    openRegionDrill: (rKey) => openRegionDrillDown(rKey),
  };

  // ---------------- INITIALIZATION ----------------
  document.addEventListener("DOMContentLoaded", () => {
    initModals();
    bindEvents();
    loadData();
  });
})();
