let mapaModal = null;
let marcadorModal = null;
let mapaGeral = null;

function abrirMapaItem(btn) {
  const lat = parseFloat(btn.dataset.lat);
  const lon = parseFloat(btn.dataset.lon);
  const titulo = btn.dataset.titulo || "Registro georreferenciado";
  const detalhe = btn.dataset.detalhe || "";
  const linkGbif = btn.dataset.gbif || "";

  const modal = document.getElementById("modal-mapa");
  document.getElementById("modal-mapa-titulo").textContent = titulo;
  document.getElementById("modal-mapa-detalhe").textContent =
    `${detalhe} (lat: ${lat.toFixed(5)}, lon: ${lon.toFixed(5)})`;

  const gbifEl = document.getElementById("modal-mapa-gbif");
  if (linkGbif) {
    gbifEl.href = linkGbif;
    gbifEl.classList.remove("hidden");
  } else {
    gbifEl.classList.add("hidden");
  }

  modal.classList.remove("hidden");
  modal.classList.add("flex");

  setTimeout(() => {
    if (!mapaModal) {
      mapaModal = L.map("mapa-modal-canvas").setView([lat, lon], 6);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 18,
        attribution: "&copy; OpenStreetMap",
      }).addTo(mapaModal);
    } else {
      mapaModal.invalidateSize();
      mapaModal.setView([lat, lon], 6);
    }
    if (marcadorModal) {
      mapaModal.removeLayer(marcadorModal);
    }
    marcadorModal = L.circleMarker([lat, lon], {
      radius: 8,
      color: "#b91c1c",
      fillColor: "#ef4444",
      fillOpacity: 0.75,
      weight: 2,
    })
      .addTo(mapaModal)
      .bindPopup(`<strong>${titulo}</strong><br>${detalhe}`)
      .openPopup();
  }, 60);
}

function fecharMapaModal() {
  const modal = document.getElementById("modal-mapa");
  if (modal) {
    modal.classList.add("hidden");
    modal.classList.remove("flex");
  }
}

async function carregarMapaGeral(codigo = "", taxon = "") {
  const el = document.getElementById("mapa-geral-canvas");
  if (!el) return;
  const params = new URLSearchParams();
  if (codigo) params.set("codigo", codigo);
  if (taxon) params.set("taxon", taxon);
  const qs = params.toString();
  const url = qs ? `/portal/mapa-dados?${qs}` : "/portal/mapa-dados";
  const resp = await fetch(url);
  if (!resp.ok) return;
  const data = await resp.json();
  const pontos = data.pontos || [];

  const statusEl = document.getElementById("mapa-geral-status");
  if (statusEl) {
    statusEl.textContent =
      pontos.length === 0
        ? "Nenhum item georreferenciado neste filtro."
        : `Exibindo ${pontos.length} pontos georreferenciados (limite de 500 por visualização).`;
  }

  if (mapaGeral) {
    mapaGeral.remove();
    mapaGeral = null;
  }
  mapaGeral = L.map("mapa-geral-canvas").setView([-14.2, -51.9], 4);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "&copy; OpenStreetMap",
  }).addTo(mapaGeral);

  const cores = {
    "COL-05": "#dc2626",
    "COL-06": "#d97706",
    "COL-11": "#7c3aed",
  };
  const bounds = [];
  for (const p of pontos) {
    const cor = cores[p.codigo] || "#0284c7";
    const nome = p.nome_publicado || p.nome_ctfb || "(sem nome)";
    const cat = p.catalogNumber || p.occurrenceID || "";
    const gbif = p.link_gbif
      ? `<br><a href="${p.link_gbif}" target="_blank" rel="noopener" style="color:#0f766e;text-decoration:underline">Abrir no GBIF</a>`
      : "";
    L.circleMarker([p.lat, p.lon], {
      radius: 5,
      color: cor,
      fillColor: cor,
      fillOpacity: 0.65,
      weight: 1.5,
    })
      .addTo(mapaGeral)
      .bindPopup(
        `<strong>${p.codigo}</strong> · <em>${nome}</em><br>Catálogo: ${cat}<br>${p.detalhe || ""}${gbif}`
      );
    bounds.push([p.lat, p.lon]);
  }
  if (bounds.length > 0) {
    mapaGeral.fitBounds(bounds, { padding: [24, 24], maxZoom: 8 });
  }
}

function copiarTexto(btn, texto) {
  navigator.clipboard.writeText(texto).then(() => {
    const orig = btn.textContent;
    btn.textContent = "Copiado!";
    setTimeout(() => (btn.textContent = orig), 1800);
  });
}

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") fecharMapaModal();
});
