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

async function abrirMetaColecao(tagIpt) {
  const modal = document.getElementById("modal-colecao");
  const corpo = document.getElementById("modal-colecao-corpo");
  if (!modal || !corpo) return;
  corpo.innerHTML = '<p class="text-xs text-slate-500">Carregando metadados...</p>';
  modal.classList.remove("hidden");
  modal.classList.add("flex");
  try {
    const resp = await fetch(`/portal/colecao/${encodeURIComponent(tagIpt)}`);
    if (!resp.ok) {
      corpo.innerHTML = '<p class="text-xs text-red-700">Não foi possível carregar os metadados desta coleção.</p>';
      return;
    }
    corpo.innerHTML = await resp.text();
  } catch (_err) {
    corpo.innerHTML = '<p class="text-xs text-red-700">Erro de rede ao consultar metadados.</p>';
  }
}

function fecharMetaColecao() {
  const modal = document.getElementById("modal-colecao");
  if (modal) {
    modal.classList.add("hidden");
    modal.classList.remove("flex");
  }
}

function abrirModalEncaminhar() {
  const modal = document.getElementById("modal-encaminhar");
  if (modal) {
    modal.classList.remove("hidden");
    modal.classList.add("flex");
  }
}

function fecharModalEncaminhar() {
  const modal = document.getElementById("modal-encaminhar");
  if (modal) {
    modal.classList.add("hidden");
    modal.classList.remove("flex");
  }
}

let _coordTimer = null;
function buscarCoordenadorPorEmail(val) {
  const box = document.getElementById("enc-coord-sugestoes");
  if (!box) return;
  const q = (val || "").trim();
  if (_coordTimer) clearTimeout(_coordTimer);
  if (q.length < 3) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  _coordTimer = setTimeout(async () => {
    try {
      const resp = await fetch(`/portal/buscar-coordenador?q=${encodeURIComponent(q)}`);
      if (!resp.ok) return;
      const data = await resp.json();
      const items = data.coordenadores || [];
      if (items.length === 0) {
        box.classList.add("hidden");
        box.innerHTML = "";
        return;
      }
      box.innerHTML = "";
      for (const c of items) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "w-full text-left px-2.5 py-1.5 hover:bg-indigo-100 flex items-center justify-between gap-2";
        const info = document.createElement("span");
        info.innerHTML = `<strong>${c.nome}</strong> <span class="text-slate-600">(${c.email})</span>`;
        const tag = document.createElement("span");
        tag.className = "rounded bg-white px-1.5 py-0.5 text-[10px] text-indigo-800 border border-indigo-200";
        tag.textContent = c.taxa ? `CTFB: ${c.taxa}` : "CTFB";
        btn.appendChild(info);
        btn.appendChild(tag);
        btn.addEventListener("click", () => {
          document.getElementById("enc-email").value = c.email || "";
          document.getElementById("enc-nome").value = c.nome || "";
          box.classList.add("hidden");
        });
        box.appendChild(btn);
      }
      // Se houver correspondência exata de e-mail, preenche o nome automaticamente
      const exact = items.find((c) => (c.email || "").toLowerCase() === q.toLowerCase());
      if (exact) {
        const nomeEl = document.getElementById("enc-nome");
        if (nomeEl && !nomeEl.value.trim()) {
          nomeEl.value = exact.nome || "";
        }
      }
      box.classList.remove("hidden");
    } catch (_err) {
      // ignora erro de rede temporário
    }
  }, 220);
}

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") {
    fecharMapaModal();
    fecharMetaColecao();
    fecharModalEncaminhar();
  }
});
