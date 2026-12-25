(() => {
  "use strict";

  const LABEL_PRESETS = {
    "4x6in": { widthMm: 101.6, heightMm: 152.4, label: "4×6 in", slug: "4x6in" },
    "100x150mm": { widthMm: 100.0, heightMm: 150.0, label: "100×150 mm", slug: "100x150mm" },
    "100x100mm": { widthMm: 100.0, heightMm: 100.0, label: "100×100 mm", slug: "100x100mm" },
  };

  const PRESETS = {
    full: { x: 0, y: 0, width: 1, height: 1, rotation: 0 },
    top_half: { x: 0, y: 0, width: 1, height: 0.5, rotation: 0 },
    bottom_half: { x: 0, y: 0.5, width: 1, height: 0.5, rotation: 0 },
    top_left: { x: 0, y: 0, width: 0.5, height: 0.5, rotation: 0 },
    colissimo: { x: 0.03, y: 0.03, width: 0.47, height: 0.48, rotation: 0 },
    mondial_relay: { x: 0.03, y: 0.04, width: 0.94, height: 0.45, rotation: 90 },
    vinted: { x: 0.03, y: 0.03, width: 0.47, height: 0.47, rotation: 0 },
    chronopost: { x: 0.03, y: 0.03, width: 0.94, height: 0.48, rotation: 90 },
  };

  const state = {
    settings: window.__INITIAL_SETTINGS__,
    step: 0, // 0: upload, 1: crop, 2: preview & print
    jobId: null,
    pages: [],
    currentPageUid: 0,
    cropper: null,
    crop: { x: 0, y: 0, width: 1, height: 1 },
    rotation: 0,
    threshold: window.__INITIAL_SETTINGS__.default_threshold || 150,
    bwMode: window.__INITIAL_SETTINGS__.default_bw_mode || "threshold",
    fitMode: window.__INITIAL_SETTINGS__.fit_mode || "contain",
    copies: 1,
    previewTimer: null,
  };

  // Screens
  const uploadScreen = document.getElementById("uploadScreen");
  const step1Screen = document.getElementById("step1Screen");
  const step2Screen = document.getElementById("step2Screen");

  // Upload & Header Elements
  const dropZone = document.getElementById("dropZone");
  const fileInput = document.getElementById("fileInput");
  const chooseFileBtn = document.getElementById("chooseFileBtn");
  const changePdfBtn = document.getElementById("changePdfBtn");
  const headerFileName = document.getElementById("headerFileName");
  const printerBadge = document.getElementById("printerBadge");
  const printerBadgeText = document.getElementById("printerBadgeText");

  // Step 1 Elements
  const cropImage = document.getElementById("cropImage");
  const autoDetectBtn = document.getElementById("autoDetectBtn");
  const saveProfileForm = document.getElementById("saveProfileForm");
  const newProfileName = document.getElementById("newProfileName");
  const confirmSaveProfileBtn = document.getElementById("confirmSaveProfileBtn");
  const cancelSaveProfileBtn = document.getElementById("cancelSaveProfileBtn");
  const customProfilesChips = document.getElementById("customProfilesChips");
  const pagesSection = document.getElementById("pagesSection");
  const pagesStrip = document.getElementById("pagesStrip");
  const goStep2Btn = document.getElementById("goStep2Btn");

  // Step 2 Elements
  const backStep1Btn = document.getElementById("backStep1Btn");
  const formatDpiBadge = document.getElementById("formatDpiBadge");
  const thermalPaper = document.getElementById("thermalPaper");
  const previewImage = document.getElementById("previewImage");
  const previewLoader = document.getElementById("previewLoader");
  const thresholdSlider = document.getElementById("thresholdSlider");
  const thresholdVal = document.getElementById("thresholdVal");
  const thresholdRow = document.getElementById("thresholdRow");
  const copiesVal = document.getElementById("copiesVal");
  const printBtn = document.getElementById("printBtn");
  const printBtnText = document.getElementById("printBtnText");
  const downloadPdfBtn = document.getElementById("downloadPdfBtn");
  const toastContainer = document.getElementById("toastContainer");

  // Modal Elements
  const settingsModal = document.getElementById("settingsModal");
  const logoutBtn = document.getElementById("logoutBtn");
  const logoutForm = document.getElementById("logoutForm");
  const closeSettingsBtn = document.getElementById("closeSettingsBtn");
  const cancelSettingsBtn = document.getElementById("cancelSettingsBtn");
  const settingsBackdrop = document.getElementById("settingsBackdrop");
  const settingsForm = document.getElementById("settingsForm");
  const cfgPrintMethod = document.getElementById("cfgPrintMethod");
  const cfgLabelSize = document.getElementById("cfgLabelSize");
  const customSizeFields = document.getElementById("customSizeFields");
  const cfgLabelWidthMm = document.getElementById("cfgLabelWidthMm");
  const cfgLabelHeightMm = document.getElementById("cfgLabelHeightMm");
  const cfgDpi = document.getElementById("cfgDpi");
  const cfgPxPreview = document.getElementById("cfgPxPreview");
  const zplFields = document.getElementById("zplFields");
  const cupsFields = document.getElementById("cupsFields");
  const discoverPrintersBtn = document.getElementById("discoverPrintersBtn");
  const discoveredPrintersList = document.getElementById("discoveredPrintersList");
  const testPrinterBtn = document.getElementById("testPrinterBtn");
  const testResult = document.getElementById("testResult");
  const profilesList = document.getElementById("profilesList");
  const checkUpdateBtn = document.getElementById("checkUpdateBtn");
  const updateStatusBox = document.getElementById("updateStatusBox");

  function showToast(message, type = "ok", duration = 4000) {
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    toastContainer.appendChild(el);
    setTimeout(() => el.remove(), duration);
  }

  function showStep(stepNumber) {
    state.step = stepNumber;
    uploadScreen.classList.toggle("hidden", stepNumber !== 0);
    step1Screen.classList.toggle("hidden", stepNumber !== 1);
    step2Screen.classList.toggle("hidden", stepNumber !== 2);

    if (stepNumber === 1 && state.cropper) {
      setTimeout(() => state.cropper.resize(), 40);
    }
    if (stepNumber === 2) {
      updatePreview();
    }
  }

  function resolveLabelFormat(s = state.settings) {
    const size = s.label_size || "4x6in";
    if (LABEL_PRESETS[size]) {
      return LABEL_PRESETS[size];
    }
    const w = Math.max(20, Math.min(300, Number(s.label_width_mm) || 101.6));
    const h = Math.max(20, Math.min(300, Number(s.label_height_mm) || 152.4));
    return {
      widthMm: w,
      heightMm: h,
      label: `${Number(w.toFixed(1))}×${Number(h.toFixed(1))} mm`,
      slug: `${Math.round(w)}x${Math.round(h)}mm`,
    };
  }

  function syncSettingsUI() {
    const s = state.settings;
    const fmt = resolveLabelFormat(s);
    formatDpiBadge.textContent = `${fmt.label} • ${s.dpi} DPI`;
    thermalPaper.style.aspectRatio = `${fmt.widthMm} / ${fmt.heightMm}`;

    if (s.print_method === "cups") {
      printerBadgeText.textContent = `CUPS: ${s.cups_printer}`;
    } else {
      printerBadgeText.innerHTML = `ZPL ${s.zebra_ip}<span class="printer-port">:${s.zebra_port}</span>`;
    }

    thresholdSlider.value = state.threshold;
    thresholdVal.textContent = String(state.threshold);
    thresholdRow.classList.toggle("hidden", state.bwMode === "dither");

    renderCustomProfileChips();
  }

  function clearActivePreset() {
    document.querySelectorAll("#presetsBar .chip").forEach((c) => c.classList.remove("active"));
  }

  function renderCustomProfileChips() {
    customProfilesChips.innerHTML = "";
    (state.settings.custom_profiles || []).forEach((prof) => {
      const chip = document.createElement("div");
      chip.className = "chip";

      const applyBtn = document.createElement("span");
      applyBtn.textContent = prof.name;
      chip.addEventListener("click", () => {
        clearActivePreset();
        chip.classList.add("active");
        applyNormalizedCrop({ x: prof.x, y: prof.y, width: prof.width, height: prof.height });
        setRotation(prof.rotation || 0);
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "chip-del";
      delBtn.title = "Supprimer ce cadre";
      delBtn.textContent = "×";
      delBtn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const res = await fetch(`/api/settings/profiles/${prof.id}`, { method: "DELETE" });
        if (res.ok) {
          state.settings = await res.json();
          syncSettingsUI();
          showToast(`Cadre « ${prof.name} » supprimé.`, "ok", 2500);
        }
      });

      chip.appendChild(applyBtn);
      chip.appendChild(delBtn);
      customProfilesChips.appendChild(chip);
    });
  }

  function setRotation(rot) {
    state.rotation = rot;
    document.querySelectorAll("#rotationControls .seg-btn").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.rot) === rot);
    });
    if (state.step === 2) {
      schedulePreview();
    }
  }

  function applyNormalizedCrop(norm) {
    state.crop = norm;
    if (!state.cropper) return;
    const imgData = state.cropper.getImageData();
    if (!imgData || !imgData.naturalWidth) return;
    state.cropper.setData({
      x: norm.x * imgData.naturalWidth,
      y: norm.y * imgData.naturalHeight,
      width: norm.width * imgData.naturalWidth,
      height: norm.height * imgData.naturalHeight,
    });
  }

  function readCropFromCropper() {
    if (!state.cropper) return;
    const imgData = state.cropper.getImageData();
    const data = state.cropper.getData(true);
    if (!imgData || !imgData.naturalWidth || !imgData.naturalHeight) return;

    const x = Math.max(0, Math.min(0.99, data.x / imgData.naturalWidth));
    const y = Math.max(0, Math.min(0.99, data.y / imgData.naturalHeight));
    const width = Math.max(0.01, Math.min(1 - x, data.width / imgData.naturalWidth));
    const height = Math.max(0.01, Math.min(1 - y, data.height / imgData.naturalHeight));
    state.crop = { x, y, width, height };
  }

  function schedulePreview() {
    if (state.step !== 2) return;
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(updatePreview, 160);
  }

  function buildRenderPayload() {
    return {
      job_id: state.jobId,
      page_uid: state.currentPageUid,
      crop: state.crop,
      rotation: state.rotation,
      dpi: state.settings.dpi,
      threshold: state.threshold,
      bw_mode: state.bwMode,
      fit_mode: state.fitMode,
      label_size: state.settings.label_size || "4x6in",
      label_width_mm: state.settings.label_width_mm || 101.6,
      label_height_mm: state.settings.label_height_mm || 152.4,
      copies: state.copies,
    };
  }

  async function updatePreview() {
    if (!state.jobId) return;
    previewLoader.classList.remove("hidden");
    try {
      const res = await fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildRenderPayload()),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Erreur d'aperçu");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      if (previewImage.dataset.blobUrl) {
        URL.revokeObjectURL(previewImage.dataset.blobUrl);
      }
      previewImage.dataset.blobUrl = url;
      previewImage.src = url;
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      previewLoader.classList.add("hidden");
    }
  }

  async function loadPage(pageUid) {
    state.currentPageUid = pageUid;
    document.querySelectorAll(".page-thumb-btn").forEach((el) => {
      el.classList.toggle("active", Number(el.dataset.uid) === pageUid);
    });

    const imgUrl = `/api/jobs/${state.jobId}/pages/${pageUid}/image`;
    if (state.cropper) {
      state.cropper.destroy();
      state.cropper = null;
    }

    cropImage.onload = async () => {
      state.cropper = new Cropper(cropImage, {
        viewMode: 1,
        autoCropArea: 1,
        responsive: true,
        background: false,
        zoomable: true,
        movable: true,
        cropend() {
          clearActivePreset();
          readCropFromCropper();
        },
      });
      await runAutoCrop();
    };
    cropImage.src = imgUrl;
  }

  async function runAutoCrop() {
    if (!state.jobId) return;
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/pages/${state.currentPageUid}/auto-crop`);
      if (res.ok) {
        const box = await res.json();
        applyNormalizedCrop(box);
        return;
      }
    } catch (_) {
      // Fallback to full page
    }
    applyNormalizedCrop(PRESETS.full);
  }

  function renderPagesStrip() {
    pagesStrip.innerHTML = "";
    if (state.pages.length <= 1) {
      pagesSection.classList.add("hidden");
      return;
    }
    pagesSection.classList.remove("hidden");
    state.pages.forEach((p, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "page-thumb-btn";
      btn.dataset.uid = p.page_uid;

      const img = document.createElement("img");
      img.loading = "lazy";
      img.alt = `Page ${idx + 1}`;
      img.src = `/api/jobs/${state.jobId}/pages/${p.page_uid}/thumb`;

      const label = document.createElement("span");
      label.textContent = `p.${idx + 1}`;

      btn.appendChild(img);
      btn.appendChild(label);
      btn.addEventListener("click", () => loadPage(p.page_uid));
      pagesStrip.appendChild(btn);
    });
  }

  async function loadJob(meta) {
    state.jobId = meta.job_id;
    state.pages = meta.pages || [];
    if (state.pages.length > 0) {
      const firstFile = state.pages[0].filename;
      headerFileName.textContent =
        state.pages.length === 1
          ? firstFile
          : `${firstFile} (${state.pages.length} p.)`;
    }
    showStep(1);
    renderPagesStrip();
    if (state.pages.length > 0) {
      await loadPage(state.pages[0].page_uid);
    }
  }

  async function uploadFiles(fileList) {
    const files = Array.from(fileList || []).filter(
      (f) => f.type === "application/pdf" || f.name.toLowerCase().endsWith(".pdf")
    );
    if (files.length === 0) {
      showToast("Veuillez sélectionner au moins un fichier PDF.", "err");
      return;
    }

    const formData = new FormData();
    files.forEach((f) => formData.append("files", f));

    try {
      const res = await fetch("/api/upload", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Échec de l'import PDF");
      await loadJob(data);
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  // Upload events
  chooseFileBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    fileInput.click();
  });
  changePdfBtn.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => {
    if (fileInput.files.length) uploadFiles(fileInput.files);
    fileInput.value = "";
  });
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    uploadFiles(e.dataTransfer.files);
  });

  // Step Navigation
  goStep2Btn.addEventListener("click", () => {
    readCropFromCropper();
    showStep(2);
  });
  backStep1Btn.addEventListener("click", () => {
    showStep(1);
  });

  // Auto-Detect
  autoDetectBtn.addEventListener("click", () => {
    clearActivePreset();
    runAutoCrop();
  });

  // Preset buttons
  document.getElementById("presetsBar").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-preset]");
    if (!btn) return;
    const key = btn.dataset.preset;
    if (PRESETS[key]) {
      clearActivePreset();
      btn.classList.add("active");
      const p = PRESETS[key];
      applyNormalizedCrop({ x: p.x, y: p.y, width: p.width, height: p.height });
      setRotation(p.rotation || 0);
    }
  });

  // Rotation
  document.getElementById("rotationControls").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-rot]");
    if (!btn) return;
    setRotation(Number(btn.dataset.rot));
  });

  // Save custom crop frame (inline)
  document.getElementById("saveProfileBtn").addEventListener("click", () => {
    saveProfileForm.classList.remove("hidden");
    newProfileName.value = "";
    newProfileName.focus();
  });
  cancelSaveProfileBtn.addEventListener("click", () => saveProfileForm.classList.add("hidden"));
  confirmSaveProfileBtn.addEventListener("click", async () => {
    const name = newProfileName.value.trim();
    if (!name) {
      showToast("Entrez un nom pour ce cadre.", "err");
      return;
    }
    readCropFromCropper();
    try {
      const res = await fetch("/api/settings/profiles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          x: state.crop.x,
          y: state.crop.y,
          width: state.crop.width,
          height: state.crop.height,
          rotation: state.rotation,
        }),
      });
      if (!res.ok) throw new Error("Impossible d'enregistrer le cadre.");
      state.settings = await res.json();
      syncSettingsUI();
      saveProfileForm.classList.add("hidden");
      showToast(`Cadre « ${name} » enregistré.`, "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  });

  // Step 2 Controls: B&W Mode, Fit Mode, Threshold, Copies
  document.getElementById("bwModeControls").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-mode]");
    if (!btn) return;
    state.bwMode = btn.dataset.mode;
    document.querySelectorAll("#bwModeControls .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === state.bwMode);
    });
    thresholdRow.classList.toggle("hidden", state.bwMode === "dither");
    schedulePreview();
  });

  document.getElementById("fitModeControls").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-fit]");
    if (!btn) return;
    state.fitMode = btn.dataset.fit;
    document.querySelectorAll("#fitModeControls .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.fit === state.fitMode);
    });
    schedulePreview();
  });

  thresholdSlider.addEventListener("input", () => {
    state.threshold = Number(thresholdSlider.value);
    thresholdVal.textContent = String(state.threshold);
    schedulePreview();
  });

  document.getElementById("copiesMinus").addEventListener("click", () => {
    state.copies = Math.max(1, state.copies - 1);
    copiesVal.textContent = String(state.copies);
  });
  document.getElementById("copiesPlus").addEventListener("click", () => {
    state.copies = Math.min(50, state.copies + 1);
    copiesVal.textContent = String(state.copies);
  });

  // Print & Download
  printBtn.addEventListener("click", async () => {
    if (!state.jobId) return;
    printBtn.disabled = true;
    printBtnText.textContent = "Envoi…";
    try {
      const res = await fetch("/api/print", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildRenderPayload()),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Erreur d'impression");
      showToast(data.message, "ok", 4500);
    } catch (err) {
      showToast(err.message, "err", 7000);
    } finally {
      printBtn.disabled = false;
      printBtnText.textContent = "Imprimer";
    }
  });

  downloadPdfBtn.addEventListener("click", async () => {
    if (!state.jobId) return;
    try {
      const res = await fetch("/api/download-pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildRenderPayload()),
      });
      if (!res.ok) throw new Error("Échec de génération du PDF.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const fmt = resolveLabelFormat();
      const a = document.createElement("a");
      a.href = url;
      a.download = `etiquette-${fmt.slug}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      showToast(err.message, "err");
    }
  });

  // Settings Modal
  function toggleMethodFields() {
    const isCups = cfgPrintMethod.value === "cups";
    zplFields.classList.toggle("hidden", isCups);
    cupsFields.classList.toggle("hidden", !isCups);
  }

  function updateModalSizePreview() {
    const isCustom = cfgLabelSize.value === "custom";
    customSizeFields.classList.toggle("hidden", !isCustom);
    const fmt = resolveLabelFormat({
      label_size: cfgLabelSize.value,
      label_width_mm: cfgLabelWidthMm.value,
      label_height_mm: cfgLabelHeightMm.value,
    });
    const dpi = Number(cfgDpi.value) || 203;
    const wPx = Math.max(1, Math.round((fmt.widthMm / 25.4) * dpi));
    const hPx = Math.max(1, Math.round((fmt.heightMm / 25.4) * dpi));
    cfgPxPreview.textContent = `Dimensions ZPL : ${wPx} × ${hPx} px (${dpi} DPI)`;
  }

  function renderProfilesList() {
    const profiles = state.settings.custom_profiles || [];
    if (profiles.length === 0) {
      profilesList.innerHTML = `<span class="label-inline">Aucun profil personnalisé enregistré.</span>`;
      return;
    }
    profilesList.innerHTML = "";
    profiles.forEach((p) => {
      const row = document.createElement("div");
      row.className = "profile-item";
      row.innerHTML = `<span>${p.name} (${p.rotation}°)</span>`;
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn btn-ghost btn-sm";
      del.textContent = "Supprimer";
      del.addEventListener("click", async () => {
        const res = await fetch(`/api/settings/profiles/${p.id}`, { method: "DELETE" });
        if (res.ok) {
          state.settings = await res.json();
          syncSettingsUI();
          renderProfilesList();
        }
      });
      row.appendChild(del);
      profilesList.appendChild(row);
    });
  }

  function openSettings() {
    const s = state.settings;
    cfgPrintMethod.value = s.print_method;
    document.getElementById("cfgZebraIp").value = s.zebra_ip;
    document.getElementById("cfgZebraPort").value = s.zebra_port;
    document.getElementById("cfgCupsPrinter").value = s.cups_printer;
    cfgDpi.value = String(s.dpi);
    cfgLabelSize.value = s.label_size || "4x6in";
    cfgLabelWidthMm.value = s.label_width_mm || 101.6;
    cfgLabelHeightMm.value = s.label_height_mm || 152.4;
    document.getElementById("cfgThreshold").value = s.default_threshold;
    document.getElementById("cfgBwMode").value = s.default_bw_mode;
    document.getElementById("cfgFitMode").value = s.fit_mode;
    testResult.classList.add("hidden");
    discoveredPrintersList.classList.add("hidden");
    discoveredPrintersList.innerHTML = "";
    toggleMethodFields();
    updateModalSizePreview();
    renderProfilesList();
    settingsModal.classList.remove("hidden");
  }

  function closeSettings() {
    settingsModal.classList.add("hidden");
  }

  document.querySelectorAll(".open-settings-btn").forEach((btn) => {
    btn.addEventListener("click", openSettings);
  });
  printerBadge.addEventListener("click", openSettings);
  closeSettingsBtn.addEventListener("click", closeSettings);
  cancelSettingsBtn.addEventListener("click", closeSettings);
  settingsBackdrop.addEventListener("click", closeSettings);
  if (logoutBtn && logoutForm) {
    logoutBtn.addEventListener("click", () => logoutForm.submit());
  }
  cfgPrintMethod.addEventListener("change", toggleMethodFields);
  cfgLabelSize.addEventListener("change", updateModalSizePreview);
  cfgLabelWidthMm.addEventListener("input", updateModalSizePreview);
  cfgLabelHeightMm.addEventListener("input", updateModalSizePreview);
  cfgDpi.addEventListener("change", updateModalSizePreview);

  discoverPrintersBtn.addEventListener("click", async () => {
    discoverPrintersBtn.disabled = true;
    discoverPrintersBtn.textContent = "Recherche en cours…";
    discoveredPrintersList.classList.remove("hidden");
    discoveredPrintersList.innerHTML = `<span class="label-inline">Scan TCP 9100 et CUPS…</span>`;

    try {
      const res = await fetch("/api/printers/discover");
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Erreur lors de la recherche");

      const printers = data.printers || [];
      discoveredPrintersList.innerHTML = "";
      if (printers.length === 0) {
        const msg = data.scanned_subnet
          ? `Aucune imprimante trouvée sur ${data.scanned_subnet} ni via CUPS.`
          : "Aucune imprimante trouvée (activez network_mode: host pour scanner le LAN).";
        discoveredPrintersList.innerHTML = `<span class="label-inline">${msg}</span>`;
        return;
      }

      printers.forEach((p) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "discovered-item";
        const badge = p.type === "cups" ? "CUPS" : "ZPL 9100";
        btn.innerHTML = `<span>${p.label}</span><span class="discovered-badge">${badge}</span>`;
        btn.addEventListener("click", () => {
          if (p.type === "cups") {
            cfgPrintMethod.value = "cups";
            document.getElementById("cfgCupsPrinter").value = p.cups_printer;
          } else {
            cfgPrintMethod.value = "zpl";
            document.getElementById("cfgZebraIp").value = p.ip;
            document.getElementById("cfgZebraPort").value = p.port || 9100;
            if (p.dpi) {
              cfgDpi.value = String(p.dpi);
              updateModalSizePreview();
            }
          }
          toggleMethodFields();
          showToast(`Imprimante sélectionnée : ${p.label}`, "ok", 2500);
        });
        discoveredPrintersList.appendChild(btn);
      });
    } catch (err) {
      discoveredPrintersList.innerHTML = `<span class="label-inline">${err.message}</span>`;
    } finally {
      discoverPrintersBtn.disabled = false;
      discoverPrintersBtn.textContent = "🔍 Rechercher des imprimantes";
    }
  });

  function setUpdateBadge(available) {
    document.querySelectorAll(".update-dot").forEach((dot) => {
      dot.classList.toggle("hidden", !available);
    });
  }

  function renderUpdateStatus(data) {
    updateStatusBox.classList.remove("hidden", "ok", "err");
    if (data.error) {
      updateStatusBox.classList.add("err");
      updateStatusBox.textContent = data.error;
      return;
    }

    setUpdateBadge(Boolean(data.update_available));

    if (data.update_available) {
      updateStatusBox.classList.add("ok");
      updateStatusBox.innerHTML = "";
      const msg = document.createElement("div");
      msg.innerHTML = `Nouvelle version disponible : <strong>v${data.latest_version}</strong> — `;
      const link = document.createElement("a");
      link.href = data.release_url || "#";
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.className = "update-link";
      link.textContent = "Voir sur GitHub";
      msg.appendChild(link);
      updateStatusBox.appendChild(msg);

      if (data.changelog) {
        const cl = document.createElement("div");
        cl.className = "update-changelog";
        cl.textContent = data.changelog;
        updateStatusBox.appendChild(cl);
      }

      const applyBtn = document.createElement("button");
      applyBtn.type = "button";
      applyBtn.className = "btn btn-primary btn-sm update-apply-btn";
      applyBtn.textContent = "Mettre à jour maintenant";
      applyBtn.addEventListener("click", () => applyUpdateNow(data.latest_version, applyBtn));
      updateStatusBox.appendChild(applyBtn);
    } else {
      updateStatusBox.classList.add("ok");
      updateStatusBox.textContent = `Vous êtes à jour (v${data.current_version}).`;
    }
  }

  async function waitForServerRestart() {
    const deadline = Date.now() + 45000;
    await new Promise((r) => setTimeout(r, 2200));
    while (Date.now() < deadline) {
      try {
        const res = await fetch("/api/health", { cache: "no-store" });
        if (res.ok) {
          window.location.reload();
          return;
        }
      } catch (_) {
        // Server is still restarting
      }
      await new Promise((r) => setTimeout(r, 1500));
    }
    showToast("Le redémarrage prend plus de temps que prévu. Rechargez la page manuellement.", "err", 6000);
  }

  async function applyUpdateNow(targetVersion, btn) {
    if (!window.confirm(`Mettre à jour LabelPrint vers v${targetVersion} et redémarrer le serveur ?`)) {
      return;
    }
    btn.disabled = true;
    checkUpdateBtn.disabled = true;
    btn.textContent = "Mise à jour en cours, redémarrage…";
    try {
      const res = await fetch("/api/apply-update", { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Échec de la mise à jour.");
      }
      if (!data.restarting) {
        updateStatusBox.classList.remove("err");
        updateStatusBox.classList.add("ok");
        updateStatusBox.textContent = data.message;
        btn.disabled = false;
        checkUpdateBtn.disabled = false;
        return;
      }
      updateStatusBox.classList.remove("err");
      updateStatusBox.classList.add("ok");
      updateStatusBox.textContent = "Mise à jour en cours, redémarrage…";
      await waitForServerRestart();
    } catch (err) {
      updateStatusBox.classList.remove("ok");
      updateStatusBox.classList.add("err");
      updateStatusBox.textContent = err.message;
      btn.disabled = false;
      btn.textContent = "Mettre à jour maintenant";
      checkUpdateBtn.disabled = false;
    }
  }

  async function checkUpdates(force = false, silent = false) {
    if (!silent) {
      checkUpdateBtn.disabled = true;
      checkUpdateBtn.textContent = "Vérification…";
      updateStatusBox.classList.remove("hidden", "ok", "err");
      updateStatusBox.textContent = "Interrogation de GitHub…";
    }
    try {
      const res = await fetch(`/api/check-update?force=${force ? "true" : "false"}`);
      if (!res.ok) throw new Error("Erreur lors de la vérification.");
      const data = await res.json();
      setUpdateBadge(Boolean(data.update_available));
      const versionBadgeLink = document.getElementById("versionBadgeLink");
      if (versionBadgeLink && data.release_url) {
        versionBadgeLink.href = data.release_url;
      }
      if (!silent) {
        renderUpdateStatus(data);
      }
    } catch (err) {
      if (!silent) {
        updateStatusBox.classList.remove("hidden", "ok");
        updateStatusBox.classList.add("err");
        updateStatusBox.textContent = err.message;
      }
    } finally {
      if (!silent) {
        checkUpdateBtn.disabled = false;
        checkUpdateBtn.textContent = "Vérifier les mises à jour";
      }
    }
  }

  checkUpdateBtn.addEventListener("click", () => checkUpdates(true, false));

  testPrinterBtn.addEventListener("click", async () => {
    testResult.classList.remove("hidden", "ok", "err");
    testResult.textContent = "Test en cours…";
    try {
      const res = await fetch("/api/settings/test-printer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          print_method: cfgPrintMethod.value,
          zebra_ip: document.getElementById("cfgZebraIp").value.trim(),
          zebra_port: Number(document.getElementById("cfgZebraPort").value),
          cups_printer: document.getElementById("cfgCupsPrinter").value.trim(),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Échec du test");
      testResult.classList.add("ok");
      testResult.textContent = data.message;
    } catch (err) {
      testResult.classList.add("err");
      testResult.textContent = err.message;
    }
  });

  settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      ...state.settings,
      print_method: cfgPrintMethod.value,
      zebra_ip: document.getElementById("cfgZebraIp").value.trim(),
      zebra_port: Number(document.getElementById("cfgZebraPort").value),
      cups_printer: document.getElementById("cfgCupsPrinter").value.trim(),
      dpi: Number(cfgDpi.value),
      label_size: cfgLabelSize.value,
      label_width_mm: Number(cfgLabelWidthMm.value) || 101.6,
      label_height_mm: Number(cfgLabelHeightMm.value) || 152.4,
      default_threshold: Number(document.getElementById("cfgThreshold").value),
      default_bw_mode: document.getElementById("cfgBwMode").value,
      fit_mode: document.getElementById("cfgFitMode").value,
    };
    try {
      const res = await fetch("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("Erreur de sauvegarde des paramètres.");
      state.settings = await res.json();
      state.threshold = state.settings.default_threshold;
      state.bwMode = state.settings.default_bw_mode;
      state.fitMode = state.settings.fit_mode;
      syncSettingsUI();
      closeSettings();
      if (state.step === 2) updatePreview();
      showToast("Paramètres enregistrés.", "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  });

  // PWA Service Worker & Web Share Target bootstrap
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  async function init() {
    syncSettingsUI();
    showStep(0);
    checkUpdates(false, true);
    const params = new URLSearchParams(window.location.search);
    const sharedJobId = window.__SHARED_JOB_ID__ || params.get("shared_id") || params.get("shared");
    const shareError = window.__SHARE_ERROR__ || params.get("share_error");

    if (shareError) {
      showToast("Le fichier partagé n'est pas un PDF valide.", "err");
      window.history.replaceState({}, "", "/");
    }
    if (sharedJobId) {
      try {
        const res = await fetch(`/api/jobs/${sharedJobId}`);
        if (res.ok) {
          const meta = await res.json();
          await loadJob(meta);
          showToast("Étiquette partagée prête à rogner.", "ok");
        }
      } catch (_) {
        showToast("Impossible de charger l'étiquette partagée.", "err");
      }
      window.history.replaceState({}, "", "/");
    }
  }

  init();
})();
