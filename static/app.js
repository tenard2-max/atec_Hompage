const statusPayload = document.getElementById("kanbanStatuses");
const STATUSES = statusPayload
  ? JSON.parse(statusPayload.textContent)
  : [
  {status: "company", label: "회사 소개"},
  {status: "board", label: "게시판"},
  {status: "support", label: "고객센터"},
];

const API_BASE =
  window.location.port && window.location.port !== "5000" ? "http://127.0.0.1:5000" : "";
const IS_STATIC_DEPLOY = window.location.hostname.endsWith("github.io");

const COLUMN_ORDER_STORAGE_KEY = "atecHomepage.columnOrder.v2";
const CLICK_COUNT_STORAGE_KEY = "atecHomepage.clickCount.v2";

const ATEC_SECTION_PRESETS = {
  company: {
    title: "글로벌 No.1 자동화 플랫폼 전문기업",
    description: "1993년 설립 이후 금융·유통 자동화 플랫폼을 개발해 온 ㈜에이텍 소개 섹션입니다.",
    images: [
      "https://www.atec.kr/upload/banner/32019960_EwN0srRt_20201109050936.jpg",
      "https://www.atec.kr/assets/images/main/bg/main-off_1_m.png",
      "https://www.atec.kr/assets/images/main/logo.png",
    ],
  },
  board: {
    title: "Smart Board Experience",
    description: "공지, 제품 소식, 고객 알림을 Toss처럼 빠르고 깨끗한 카드 흐름으로 보여주는 게시판입니다.",
    images: [
      "https://www.atec.kr/upload/notice/3551200958_ynruRxDW_20260106031804.png",
      "https://www.atec.kr/upload/financial/1025609414_hfm9yKbO_20240403110616.png",
      "https://www.atec.kr/upload/retail/1025609410_gU5ebFBP_20240903112719.png",
    ],
  },
  support: {
    title: "고객센터 1800-5200",
    description: "평일 08:30 - 18:00, 토요일 및 공휴일 09:00 - 18:00 운영 정보를 담은 고객센터 섹션입니다.",
    images: [
      "https://www.atec.kr/upload/overseas/3551200958_aZ17lwzm_20250612092213.png",
      "https://www.atec.kr/upload/financial/3551200958_gU7Zzr6p_20250528102108.png",
      "https://www.atec.kr/assets/images/main/bg/m_5.png",
    ],
  },
};

const state = {
  perPage: 120,
  selectedIds: new Set(),
  currentImageId: null,
  lastClickedId: null,
  lastClickedStatus: null,
  loading: {},
  columns: {},
  viewerScale: 1,
  viewerX: 0,
  viewerY: 0,
  draggingViewer: false,
  dragStartX: 0,
  dragStartY: 0,
  draggedColumnStatus: null,
  clickCount: Number(localStorage.getItem(CLICK_COUNT_STORAGE_KEY) || 0),
};

for (const item of STATUSES) {
  state.columns[item.status] = {
    page: 1,
    total: 0,
    loaded: 0,
    ids: [],
  };
  state.loading[item.status] = false;
}

const statusBox = document.getElementById("statusBox");
const searchInput = document.getElementById("searchInput");
const favoriteOnly = document.getElementById("favoriteOnly");
const selectedCount = document.getElementById("selectedCount");
const thumbSizeSlider = document.getElementById("thumbSizeSlider");
const thumbSizeText = document.getElementById("thumbSizeText");

const detailDrawer = document.getElementById("detailDrawer");
const detailPreview = document.getElementById("detailPreview");
const detailFilename = document.getElementById("detailFilename");
const detailPath = document.getElementById("detailPath");
const detailFolder = document.getElementById("detailFolder");
const detailStatus = document.getElementById("detailStatus");
const detailResolution = document.getElementById("detailResolution");
const detailFavorite = document.getElementById("detailFavorite");
const detailCreatedAt = document.getElementById("detailCreatedAt");
const tagsInput = document.getElementById("tagsInput");
const promptInput = document.getElementById("promptInput");
const memoInput = document.getElementById("memoInput");

const viewer = document.getElementById("viewer");
const viewerImage = document.getElementById("viewerImage");

function setStatus(message) {
  statusBox.textContent = message;
}

function updateSelectedCount() {
  selectedCount.textContent = state.selectedIds.size;
}

function recordInteraction() {
  state.clickCount += 1;
  localStorage.setItem(CLICK_COUNT_STORAGE_KEY, String(state.clickCount));
  updateInteractionProgress();
}

function updateInteractionProgress() {
  const cappedCount = Math.min(state.clickCount, 100);
  const progress = cappedCount;
  document.getElementById("clickCountText").textContent = `${state.clickCount} / 100`;
  document.getElementById("progressText").textContent = `${progress}%`;
  document.getElementById("progressBar").style.width = `${progress}%`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function getStatusLabel(status) {
  const item = STATUSES.find((candidate) => candidate.status === status);
  return item ? item.label : status;
}

function formatEmpty(value) {
  const text = String(value || "").trim();
  return text || "-";
}

async function fetchJson(url, options = {}) {
  const response = await fetch(`${API_BASE}${url}`, options);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || "요청 처리 중 오류가 발생했습니다.");
  }

  return data;
}

function mediaUrl(path) {
  return `${API_BASE}${path}`;
}

function buildQuery(status, page) {
  const params = new URLSearchParams();
  params.set("status", status);
  params.set("page", page);
  params.set("per_page", state.perPage);

  if (searchInput.value.trim()) {
    params.set("q", searchInput.value.trim());
  }

  if (favoriteOnly.checked) {
    params.set("favorite", "1");
  }

  return params;
}

async function loadStats() {
  if (IS_STATIC_DEPLOY) {
    document.getElementById("totalStat").textContent = "0";
    document.getElementById("companyStat").textContent = "0";
    document.getElementById("boardStat").textContent = "0";
    document.getElementById("supportStat").textContent = "0";
    updateInteractionProgress();

    for (const item of STATUSES) {
      renderCover(item.status, null);
    }
    return;
  }

  const data = await fetchJson("/api/stats");
  const counts = data.counts;

  document.getElementById("totalStat").textContent = counts.total.toLocaleString();
  document.getElementById("companyStat").textContent = counts.company.toLocaleString();
  document.getElementById("boardStat").textContent = counts.board.toLocaleString();
  document.getElementById("supportStat").textContent = counts.support.toLocaleString();
  updateInteractionProgress();

  for (const item of STATUSES) {
    renderCover(item.status, data.covers[item.status]);
  }
}

function renderCover(status, image) {
  const slot = document.getElementById(`cover-${status}`);

  if (!image) {
    const preset = ATEC_SECTION_PRESETS[status];
    slot.innerHTML = preset
      ? `
        <div class="cover-card preset-cover">
          <img src="${preset.images[0]}" alt="${escapeHtml(preset.title)}">
          <div class="cover-info">
            <p class="cover-info-title">${escapeHtml(preset.title)}</p>
            <p class="hint">${escapeHtml(preset.description)}</p>
          </div>
        </div>
      `
      : `<div class="cover-empty">대표 이미지 없음</div>`;
    return;
  }

  slot.innerHTML = `
    <div class="cover-card">
      <img src="${mediaUrl(`/thumbnail/${image.id}`)}" alt="${escapeHtml(image.filename)}">
      <div class="cover-info">
        <p class="cover-info-title">${escapeHtml(image.filename)}</p>
        <dl>
          <div>
            <dt>해상도</dt>
            <dd>${image.width || 0}x${image.height || 0}</dd>
          </div>
          <div>
            <dt>태그</dt>
            <dd title="${escapeHtml(formatEmpty(image.tags))}">${escapeHtml(formatEmpty(image.tags))}</dd>
          </div>
          <div>
            <dt>즐겨찾기</dt>
            <dd>${image.favorite ? "★ 예" : "아니오"}</dd>
          </div>
          <div>
            <dt>생성일</dt>
            <dd title="${escapeHtml(formatEmpty(image.created_at))}">${escapeHtml(formatEmpty(image.created_at))}</dd>
          </div>
        </dl>
      </div>
    </div>
  `;
}

async function loadColumn(status, reset = false) {
  if (IS_STATIC_DEPLOY) {
    const column = state.columns[status];
    if (reset) {
      column.page = 1;
      column.loaded = 0;
      column.total = 0;
      column.ids = [];
    }
    document.getElementById(`list-${status}`).innerHTML = renderSectionPreset(status);
    return;
  }

  if (state.loading[status]) {
    return;
  }

  const column = state.columns[status];
  if (!reset && column.loaded >= column.total && column.total !== 0) {
    return;
  }

  state.loading[status] = true;

  try {
    if (reset) {
      column.page = 1;
      column.loaded = 0;
      column.total = 0;
      column.ids = [];
      document.getElementById(`list-${status}`).innerHTML = "";
    }

    const data = await fetchJson(`/api/images?${buildQuery(status, column.page)}`);
    column.total = data.total;
    column.loaded += data.items.length;
    column.ids.push(...data.items.map((image) => image.id));
    renderImages(status, data.items);
    column.page += 1;
  } catch (error) {
    setStatus(error.message);
  } finally {
    state.loading[status] = false;
  }
}

function renderImages(status, items) {
  const list = document.getElementById(`list-${status}`);

  if (items.length === 0 && state.columns[status].loaded === 0) {
    list.innerHTML = renderSectionPreset(status);
    return;
  }

  const empty = list.querySelector(".empty-column");
  if (empty) {
    empty.remove();
  }

  for (const image of items) {
    list.appendChild(createImageCard(image));
  }
}

function renderSectionPreset(status) {
  const preset = ATEC_SECTION_PRESETS[status];
  if (!preset) {
    return `<div class="empty-column">이미지가 없습니다.</div>`;
  }

  const cards = preset.images
    .map(
      (url, index) => `
        <article class="site-card">
          <img src="${url}" alt="${escapeHtml(preset.title)} ${index + 1}" loading="lazy">
          <div class="card-body">
            <p class="filename">${escapeHtml(preset.title)}</p>
            <div class="meta">${escapeHtml(preset.description)}</div>
          </div>
        </article>
      `
    )
    .join("");

  return `
    <div class="empty-column section-empty">
      <strong>섹션 폴더에 이미지가 없어서 ATEC 원본 사이트 이미지를 표시합니다.</strong>
      <span>폴더 스캔 후에는 실제 섹션 이미지가 이 위치에 표시됩니다.</span>
    </div>
    ${cards}
  `;
}

function createImageCard(image) {
  const card = document.createElement("article");
  card.className = "image-card";
  card.dataset.id = image.id;
  card.dataset.status = image.status;
  card.draggable = true;

  if (state.selectedIds.has(image.id)) {
    card.classList.add("selected");
  }

  card.innerHTML = `
    <div class="thumb-wrap">
      <img src="${mediaUrl(`/thumbnail/${image.id}`)}" alt="${escapeHtml(image.filename)}" loading="lazy">
    </div>
    <div class="hover-actions">
      <button class="icon-button favorite ${image.favorite ? "active" : ""}" title="즐겨찾기">
        ${image.favorite ? "★" : "☆"}
      </button>
      <button class="icon-button info" title="상세보기">상세</button>
      <button class="icon-button brief" title="간략보기">간략</button>
      <button class="icon-button cover" title="대표 이미지">대표</button>
      <button class="icon-button delete" title="삭제">삭제</button>
    </div>
    <div class="card-body">
      <p class="filename">${escapeHtml(image.filename)}</p>
      <div class="meta">${image.width || 0}x${image.height || 0}</div>
    </div>
  `;

  card.addEventListener("click", (event) => handleCardClick(event, image));
  card.addEventListener("dblclick", () => openViewer(image.id));
  card.addEventListener("dragstart", (event) => handleDragStart(event, image.id));

  card.querySelector(".favorite").addEventListener("click", (event) => {
    event.stopPropagation();
    recordInteraction();
    toggleFavorite(image.id, !image.favorite);
  });
  card.querySelector(".info").addEventListener("click", (event) => {
    event.stopPropagation();
    recordInteraction();
    openDetail(image.id);
  });
  card.querySelector(".brief").addEventListener("click", (event) => {
    event.stopPropagation();
    recordInteraction();
    showBrief(image);
  });
  card.querySelector(".cover").addEventListener("click", (event) => {
    event.stopPropagation();
    recordInteraction();
    setCover(image.id);
  });
  card.querySelector(".delete").addEventListener("click", (event) => {
    event.stopPropagation();
    recordInteraction();
    deleteImages([image.id]);
  });

  return card;
}

function handleCardClick(event, image) {
  recordInteraction();

  if (event.ctrlKey || event.metaKey) {
    toggleSelected(image.id);
  } else if (event.shiftKey && state.lastClickedStatus === image.status) {
    selectRange(image.status, state.lastClickedId, image.id);
  } else {
    state.selectedIds.clear();
    toggleSelected(image.id, true);
  }

  state.lastClickedId = image.id;
  state.lastClickedStatus = image.status;
  updateSelectedStyles();
  updateSelectedCount();
  openDetail(image.id);
}

function showBrief(image) {
  setStatus(
    `간략보기: ${image.filename} · ${image.width || 0}x${image.height || 0} · ${getStatusLabel(image.status)}`
  );
}

function toggleSelected(imageId, forceValue = null) {
  if (forceValue === true) {
    state.selectedIds.add(imageId);
    return;
  }

  if (state.selectedIds.has(imageId)) {
    state.selectedIds.delete(imageId);
  } else {
    state.selectedIds.add(imageId);
  }
}

function selectRange(status, fromId, toId) {
  const ids = state.columns[status].ids;
  const fromIndex = ids.indexOf(fromId);
  const toIndex = ids.indexOf(toId);

  if (fromIndex === -1 || toIndex === -1) {
    state.selectedIds.add(toId);
    return;
  }

  const start = Math.min(fromIndex, toIndex);
  const end = Math.max(fromIndex, toIndex);
  for (const id of ids.slice(start, end + 1)) {
    state.selectedIds.add(id);
  }
}

function updateSelectedStyles() {
  document.querySelectorAll(".image-card").forEach((card) => {
    const imageId = Number(card.dataset.id);
    card.classList.toggle("selected", state.selectedIds.has(imageId));
  });
}

function handleDragStart(event, imageId) {
  if (!state.selectedIds.has(imageId)) {
    state.selectedIds.clear();
    state.selectedIds.add(imageId);
    updateSelectedStyles();
    updateSelectedCount();
  }

  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData(
    "application/json",
    JSON.stringify({ids: Array.from(state.selectedIds)})
  );
}

function setupDropZones() {
  document.querySelectorAll(".drop-zone").forEach((zone) => {
    zone.addEventListener("dragover", (event) => {
      if (Array.from(event.dataTransfer.types).includes("application/x-kanban-column")) {
        return;
      }

      event.preventDefault();
      event.stopPropagation();
      zone.classList.add("drag-over");
    });

    zone.addEventListener("dragleave", () => {
      zone.classList.remove("drag-over");
    });

    zone.addEventListener("drop", async (event) => {
      if (Array.from(event.dataTransfer.types).includes("application/x-kanban-column")) {
        return;
      }

      event.preventDefault();
      event.stopPropagation();
      zone.classList.remove("drag-over");

      const targetStatus = zone.dataset.status;
      const raw = event.dataTransfer.getData("application/json");
      const payload = raw ? JSON.parse(raw) : {ids: Array.from(state.selectedIds)};
      await moveImages(payload.ids, targetStatus);
    });
  });
}

async function moveImages(ids, targetStatus) {
  if (!ids.length) {
    setStatus("이동할 이미지가 없습니다.");
    return;
  }

  try {
    const data = await fetchJson("/api/move", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        ids,
        target_status: targetStatus,
      }),
    });

    state.selectedIds.clear();
    updateSelectedCount();
    recordInteraction();
    setStatus(`이동 완료: ${data.moved.length}개, 실패: ${data.failed.length}개`);
    await refreshBoard();
  } catch (error) {
    setStatus(error.message);
  }
}

async function toggleFavorite(imageId, favorite) {
  try {
    await fetchJson("/api/favorite", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: imageId, favorite}),
    });
    await refreshBoard();
  } catch (error) {
    setStatus(error.message);
  }
}

async function setCover(imageId) {
  try {
    await fetchJson("/api/cover", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: imageId}),
    });
    await loadStats();
    setStatus("대표 이미지를 지정했습니다.");
  } catch (error) {
    setStatus(error.message);
  }
}

async function deleteImages(ids) {
  if (!ids.length) {
    setStatus("삭제할 이미지가 없습니다.");
    return;
  }

  const ok = window.confirm(`${ids.length}개 이미지를 삭제할까요? 실제 파일도 삭제됩니다.`);
  if (!ok) {
    return;
  }

  try {
    const data = await fetchJson("/api/delete", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ids}),
    });
    for (const id of ids) {
      state.selectedIds.delete(id);
    }
    updateSelectedCount();
    setStatus(`삭제 완료: ${data.deleted.length}개, 실패: ${data.failed.length}개`);
    await refreshBoard();
  } catch (error) {
    setStatus(error.message);
  }
}

async function openDetail(imageId) {
  try {
    const image = await fetchJson(`/api/image/${imageId}`);
    state.currentImageId = image.id;

    detailDrawer.classList.remove("hidden");
    detailPreview.src = mediaUrl(`/thumbnail/${image.id}`);
    detailFilename.textContent = image.filename;
    detailPath.textContent = image.filepath || "-";
    detailFolder.textContent = image.folder || "-";
    detailStatus.textContent = getStatusLabel(image.status);
    detailResolution.textContent = `${image.width || 0}x${image.height || 0}`;
    detailFavorite.textContent = image.favorite ? "★ 즐겨찾기" : "아니오";
    detailCreatedAt.textContent = image.created_at || "-";
    tagsInput.value = image.tags || "";
    promptInput.value = image.prompt || "";
    memoInput.value = image.memo || "";
  } catch (error) {
    setStatus(error.message);
  }
}

async function saveMetadata() {
  if (!state.currentImageId) {
    setStatus("수정할 이미지를 먼저 선택하세요.");
    return;
  }

  try {
    await fetchJson(`/api/image/${state.currentImageId}`, {
      method: "PUT",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        tags: tagsInput.value,
        prompt: promptInput.value,
        memo: memoInput.value,
      }),
    });
    setStatus("이미지 정보를 저장했습니다.");
    await refreshBoard();
  } catch (error) {
    setStatus(error.message);
  }
}

async function syncFolders() {
  try {
    setStatus("폴더를 스캔하는 중입니다. 이미지가 많으면 시간이 걸릴 수 있습니다...");
    const data = await fetchJson("/api/sync", {method: "POST"});
    setStatus(
      `스캔 완료: ${data.scanned.toLocaleString()}개, 실패 ${data.skipped}개, 삭제 정리 ${data.removed}개`
    );
    await refreshBoard();
  } catch (error) {
    setStatus(error.message);
  }
}

async function saveAiReadyJson() {
  const ids = Array.from(state.selectedIds);
  if (!ids.length) {
    setStatus("AI 작업용 JSON으로 저장할 이미지를 선택하세요.");
    return;
  }

  try {
    const data = await fetchJson("/api/prepare-ai", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ids}),
    });
    setStatus(`AI JSON 저장 완료: ${data.count}개 · ${data.output}`);
  } catch (error) {
    setStatus(error.message);
  }
}

async function refreshBoard() {
  for (const item of STATUSES) {
    await loadColumn(item.status, true);
  }
  await loadStats();
  updateSelectedStyles();
}

function setupInfiniteLoading() {
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) {
          continue;
        }

        const status = entry.target.dataset.status;
        const column = state.columns[status];
        if (column.loaded < column.total || column.total === 0) {
          loadColumn(status);
        }
      }
    },
    {root: null, rootMargin: "500px"}
  );

  document.querySelectorAll(".sentinel").forEach((sentinel) => observer.observe(sentinel));
}

function applyThumbnailSize() {
  const size = `${thumbSizeSlider.value}px`;
  document.documentElement.style.setProperty("--thumb-size", size);
  thumbSizeText.textContent = size;
}

function getSavedColumnOrder() {
  const fallback = STATUSES.map((item) => item.status);
  try {
    const saved = JSON.parse(localStorage.getItem(COLUMN_ORDER_STORAGE_KEY) || "[]");
    const valid = saved.filter((status) => fallback.includes(status));
    const missing = fallback.filter((status) => !valid.includes(status));
    return [...valid, ...missing];
  } catch (error) {
    return fallback;
  }
}

function applyColumnOrder(order = getSavedColumnOrder()) {
  const board = document.querySelector(".kanban-board");
  for (const status of order) {
    const column = document.querySelector(`.kanban-column[data-status="${status}"]`);
    if (column) {
      board.appendChild(column);
    }
  }
}

function saveColumnOrder() {
  const order = Array.from(document.querySelectorAll(".kanban-column")).map(
    (column) => column.dataset.status
  );
  localStorage.setItem(COLUMN_ORDER_STORAGE_KEY, JSON.stringify(order));
}

function swapColumns(sourceStatus, targetStatus) {
  if (!sourceStatus || sourceStatus === targetStatus) {
    return;
  }

  const order = Array.from(document.querySelectorAll(".kanban-column")).map(
    (column) => column.dataset.status
  );
  const sourceIndex = order.indexOf(sourceStatus);
  const targetIndex = order.indexOf(targetStatus);
  if (sourceIndex === -1 || targetIndex === -1) {
    return;
  }

  [order[sourceIndex], order[targetIndex]] = [order[targetIndex], order[sourceIndex]];
  applyColumnOrder(order);
  saveColumnOrder();
  recordInteraction();
  setStatus("섹션 위치를 변경했습니다.");
}

function setupColumnDrag() {
  document.querySelectorAll(".kanban-column").forEach((column) => {
    const header = column.querySelector(".column-header");
    if (header) {
      header.addEventListener("pointerup", (event) => {
        if (event.defaultPrevented || event.button !== 0 || state.draggedColumnStatus) {
          return;
        }

        const url = column.dataset.linkUrl;
        if (!url) {
          return;
        }

        recordInteraction();
        setStatus(`${getStatusLabel(column.dataset.status)} 페이지로 이동합니다.`);
        window.open(url, "_blank", "noopener,noreferrer");
      });
    }

    column.addEventListener("dragstart", (event) => {
      if (event.target.closest(".image-card")) {
        return;
      }

      state.draggedColumnStatus = column.dataset.status;
      column.classList.add("column-dragging");
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("application/x-kanban-column", state.draggedColumnStatus);
    });

    column.addEventListener("dragend", () => {
      state.draggedColumnStatus = null;
      column.classList.remove("column-dragging");
      document.querySelectorAll(".column-drop-target").forEach((target) => {
        target.classList.remove("column-drop-target");
      });
    });

    column.addEventListener("dragover", (event) => {
      if (!Array.from(event.dataTransfer.types).includes("application/x-kanban-column")) {
        return;
      }

      event.preventDefault();
      column.classList.add("column-drop-target");
    });

    column.addEventListener("dragleave", () => {
      column.classList.remove("column-drop-target");
    });

    column.addEventListener("drop", (event) => {
      const sourceStatus =
        event.dataTransfer.getData("application/x-kanban-column") || state.draggedColumnStatus;
      if (!sourceStatus) {
        return;
      }

      event.preventDefault();
      column.classList.remove("column-drop-target");
      swapColumns(sourceStatus, column.dataset.status);
    });
  });
}

function openViewer(imageId) {
  recordInteraction();
  state.viewerScale = 1;
  state.viewerX = 0;
  state.viewerY = 0;
  viewerImage.src = mediaUrl(`/image/${imageId}`);
  viewer.classList.remove("hidden");
  applyViewerTransform();
}

function closeViewer() {
  viewer.classList.add("hidden");
  viewerImage.src = "";
}

function applyViewerTransform() {
  viewerImage.style.transform = `
    translate(calc(-50% + ${state.viewerX}px), calc(-50% + ${state.viewerY}px))
    scale(${state.viewerScale})
  `;
}

viewer.addEventListener("wheel", (event) => {
  event.preventDefault();
  const delta = event.deltaY < 0 ? 0.12 : -0.12;
  state.viewerScale = Math.min(8, Math.max(0.2, state.viewerScale + delta));
  applyViewerTransform();
});

viewerImage.addEventListener("mousedown", (event) => {
  state.draggingViewer = true;
  state.dragStartX = event.clientX - state.viewerX;
  state.dragStartY = event.clientY - state.viewerY;
  viewerImage.classList.add("dragging");
});

window.addEventListener("mousemove", (event) => {
  if (!state.draggingViewer) {
    return;
  }

  state.viewerX = event.clientX - state.dragStartX;
  state.viewerY = event.clientY - state.dragStartY;
  applyViewerTransform();
});

window.addEventListener("mouseup", () => {
  state.draggingViewer = false;
  viewerImage.classList.remove("dragging");
});

window.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeViewer();
    detailDrawer.classList.add("hidden");
  }

  if (event.key === "Delete" && state.selectedIds.size > 0) {
    deleteImages(Array.from(state.selectedIds));
  }
});

document.getElementById("syncButton").addEventListener("click", syncFolders);
document.getElementById("aiReadyButton").addEventListener("click", saveAiReadyJson);
document.getElementById("searchButton").addEventListener("click", refreshBoard);
document.getElementById("resetButton").addEventListener("click", () => {
  searchInput.value = "";
  favoriteOnly.checked = false;
  state.selectedIds.clear();
  updateSelectedCount();
  refreshBoard();
});
document.getElementById("deleteSelectedButton").addEventListener("click", () => {
  deleteImages(Array.from(state.selectedIds));
});
document.getElementById("saveMetaButton").addEventListener("click", saveMetadata);
document.getElementById("closeDetailButton").addEventListener("click", () => {
  detailDrawer.classList.add("hidden");
});
document.getElementById("closeViewer").addEventListener("click", closeViewer);

searchInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    refreshBoard();
  }
});
favoriteOnly.addEventListener("change", refreshBoard);
thumbSizeSlider.addEventListener("input", applyThumbnailSize);

applyColumnOrder();
setupColumnDrag();
setupDropZones();
setupInfiniteLoading();
applyThumbnailSize();
updateInteractionProgress();
updateSelectedCount();
refreshBoard();
