/* Interactive Visual Learning Studio Renderers
 * - Responsive full-workspace SVG Mind Map (wrapped labels, zoom, pan, fit-to-screen, expand/collapse)
 * - Responsive spacious SVG Concept Diagram (layered radial layout, labeled edges, click-to-inspect, zoom/pan)
 * - Properly scaled Mermaid.js Flowcharts (no tiny centered SVG bug!)
 * - Comparison Tables, Formula Sheets, Memory Aids, and Visual Revision Sheets
 */
window.Visuals = {
  _mermaidCounter: 0,

  initMermaid() {
    if (typeof mermaid !== "undefined") {
      const dark = document.documentElement.getAttribute("data-theme") === "dark";
      mermaid.initialize({
        startOnLoad: false,
        theme: dark ? "dark" : "default",
        securityLevel: "loose",
        flowchart: { curve: "basis", htmlLabels: true, nodeSpacing: 52, rankSpacing: 64, useMaxWidth: false },
      });
    }
  },

  _wrapText(text, maxChars = 34) {
    /** Wrap text into complete lines WITHOUT cutting off words or adding ellipses. */
    const words = String(text || "").split(/\s+/).filter(Boolean);
    const lines = [];
    let current = "";
    for (const w of words) {
      if (!current) {
        current = w;
      } else if ((current + " " + w).length <= maxChars) {
        current = current + " " + w;
      } else {
        lines.push(current);
        current = w;
      }
    }
    if (current) lines.push(current);
    return lines.length ? lines : [""];
  },

  _attachPanZoom(stage, getSvg, onZoomChange) {
    let dragging = false;
    let startX = 0, startY = 0;
    let scrollL = 0, scrollT = 0;
    stage.addEventListener("mousedown", (e) => {
      if (e.target.closest(".mm-node")) return;
      dragging = true;
      startX = e.clientX;
      startY = e.clientY;
      scrollL = stage.scrollLeft;
      scrollT = stage.scrollTop;
      stage.style.cursor = "grabbing";
    });
    window.addEventListener("mouseup", () => {
      dragging = false;
      stage.style.cursor = "grab";
    });
    window.addEventListener("mousemove", (e) => {
      if (!dragging) return;
      stage.scrollLeft = scrollL - (e.clientX - startX);
      stage.scrollTop = scrollT - (e.clientY - startY);
    });
    stage.addEventListener("wheel", (e) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.12 : -0.12;
      onZoomChange(delta);
    }, { passive: false });
  },

  async renderInto(container, visualType, payload, options = {}) {
    if (!container) return;
    container.innerHTML = "";

    if (visualType === "mindmap") {
      this.renderInteractiveMindMap(container, payload, options);
    } else if (visualType === "concept_diagram") {
      if (payload && Array.isArray(payload.nodes) && payload.nodes.length >= 2) {
        this.renderConceptDiagramSvg(container, payload);
      } else {
        await this.renderMermaidDiagram(container, payload);
      }
    } else if (visualType === "flowchart") {
      await this.renderMermaidDiagram(container, payload);
    } else if (visualType === "comparison") {
      this.renderComparisonTable(container, payload);
    } else if (visualType === "formula_sheet") {
      this.renderFormulaSheet(container, payload);
    } else if (visualType === "memory_aids") {
      this.renderMemoryAids(container, payload);
    } else if (visualType === "revision_sheet") {
      await this.renderRevisionSheet(container, payload);
    } else {
      container.innerHTML = `<pre>${UI.esc(JSON.stringify(payload, null, 2))}</pre>`;
    }
  },

  renderInteractiveMindMap(container, payload) {
    const root = (payload && payload.root) || { id: "root", label: "Topic", detail: "", children: [] };
    const collapsed = new Set();
    let zoom = 1;

    const wrap = document.createElement("div");
    const toolbar = document.createElement("div");
    toolbar.className = "visual-toolbar";
    toolbar.innerHTML = `
      <div class="flex flex-wrap">
        <span class="badge badge-purple">Interactive Mind Map</span>
        <span class="text-muted">Click branches to expand/collapse • Drag to pan • Click any node for details</span>
      </div>
      <div class="flex flex-wrap">
        <button class="btn btn-outline btn-sm" data-act="expand-all">Expand All</button>
        <button class="btn btn-outline btn-sm" data-act="collapse-all">Collapse</button>
        <button class="btn btn-outline btn-sm" data-act="zoom-out">−</button>
        <button class="btn btn-outline btn-sm" data-act="zoom-fit">Fit</button>
        <button class="btn btn-outline btn-sm" data-act="zoom-in">+</button>
        <button class="btn btn-secondary btn-sm" data-act="export-png">PNG</button>
        <button class="btn btn-outline btn-sm" data-act="print-pdf">PDF</button>
      </div>
    `;

    const stage = document.createElement("div");
    stage.className = "visual-stage";
    stage.style.cursor = "grab";

    const detail = document.createElement("div");
    detail.className = "mm-detail-panel";
    detail.innerHTML = `
      <div class="flex-between">
        <strong>${UI.esc(root.label)}</strong>
        ${root.module_name ? `<span class="badge badge-purple">${UI.esc(root.module_name)}</span>` : ""}
      </div>
      <p style="margin:6px 0 0;font-size:0.88rem;line-height:1.5;">${UI.esc(root.detail || "Click any branch node to explore subtopics, definitions, and source references.")}</p>
    `;

    wrap.appendChild(toolbar);
    wrap.appendChild(stage);
    wrap.appendChild(detail);
    container.appendChild(wrap);

    const draw = () => {
      const branches = root.children || [];
      const padV = 14;

      // Measure dynamic height for EVERY leaf node so nothing overlaps or gets cut off
      const branchLayouts = branches.map((b) => {
        const bChildren = b.children || [];
        const isCol = collapsed.has(b.id);
        const badgeSuffix = bChildren.length ? (isCol ? ` (+${bChildren.length})` : " (−)") : "";
        const bLines = this._wrapText((b.label || "") + badgeSuffix, 28);
        const bHeight = Math.max(52, bLines.length * 18 + padV * 2);

        const leaves = (!isCol && bChildren.length)
          ? bChildren.map((lf) => {
              const lLines = this._wrapText(lf.label || "", 44);
              const lHeight = Math.max(44, lLines.length * 17 + 20);
              return { data: lf, lines: lLines, h: lHeight };
            })
          : [];

        const leavesTotalH = leaves.length
          ? leaves.reduce((s, l) => s + l.h + 14, -14)
          : 0;
        const span = Math.max(bHeight, leavesTotalH) + 28;
        return { data: b, lines: bLines, h: bHeight, leaves, span, isCol };
      });

      const rootLines = this._wrapText(root.label || "Topic", 26);
      const rootH = Math.max(76, rootLines.length * 20 + 28);
      const totalContentH = Math.max(360, branchLayouts.reduce((s, bl) => s + bl.span, 0));

      const svgW = 1340;
      const svgH = Math.max(480, totalContentH + 80);
      const rootX = 185;
      const rootW = 290;
      const rootY = svgH / 2;
      const branchX = 565;
      const branchW = 270;
      const leafX = 1040;
      const leafW = 460;

      const paths = [];
      const nodes = [];

      nodes.push({
        x: rootX, y: rootY, w: rootW, h: rootH, color: "#1E1B4B",
        lines: rootLines, textColor: "#FFFFFF", data: root, isBranch: false, fontSize: 15,
      });

      let cursorY = 40;
      branchLayouts.forEach((bl) => {
        const b = bl.data;
        const by = cursorY + bl.span / 2;
        const bColor = b.color || "#6D28D9";

        paths.push(`<path d="M ${rootX + rootW / 2} ${rootY} C ${rootX + rootW / 2 + 80} ${rootY}, ${branchX - branchW / 2 - 80} ${by}, ${branchX - branchW / 2} ${by}" fill="none" stroke="${bColor}" stroke-width="3.2" stroke-opacity="0.78"/>`);

        nodes.push({
          x: branchX, y: by, w: branchW, h: bl.h, color: bColor,
          lines: bl.lines, textColor: "#FFFFFF", data: b, isBranch: true, fontSize: 13.5,
        });

        if (bl.leaves.length) {
          const blockH = bl.leaves.reduce((s, l) => s + l.h + 14, -14);
          let lyCursor = by - blockH / 2;
          bl.leaves.forEach((lf) => {
            const ly = lyCursor + lf.h / 2;
            paths.push(`<path d="M ${branchX + branchW / 2} ${by} C ${branchX + branchW / 2 + 55} ${by}, ${leafX - leafW / 2 - 55} ${ly}, ${leafX - leafW / 2} ${ly}" fill="none" stroke="${bColor}" stroke-width="2.1" stroke-opacity="0.5"/>`);
            nodes.push({
              x: leafX, y: ly, w: leafW, h: lf.h, color: "#FFFFFF", stroke: bColor,
              lines: lf.lines, textColor: "#1E1B4B", data: lf.data, isBranch: false, fontSize: 12.5,
            });
            lyCursor += lf.h + 14;
          });
        }
        cursorY += bl.span;
      });

      const nodeSvg = nodes.map((n, idx) => {
        const lineH = n.fontSize + 4;
        const startY = (n.h / 2) - ((n.lines.length - 1) * lineH) / 2 + 4;
        const textEls = n.lines
          .map((ln, li) => `<tspan x="${n.w / 2}" y="${startY + li * lineH}">${UI.esc(ln)}</tspan>`)
          .join("");
        return `
          <g class="mm-node" data-idx="${idx}" transform="translate(${n.x - n.w / 2}, ${n.y - n.h / 2})">
            <rect width="${n.w}" height="${n.h}" rx="14" fill="${n.color}" stroke="${n.stroke || n.color}" stroke-width="${n.stroke ? 2.2 : 0}" filter="drop-shadow(0 4px 10px rgba(30,27,75,0.10))" />
            <text text-anchor="middle" fill="${n.textColor}" font-family="Inter, sans-serif" font-size="${n.fontSize}" font-weight="600">${textEls}</text>
          </g>
        `;
      }).join("");

      const displayW = Math.round(svgW * zoom);
      stage.innerHTML = `
        <svg class="mindmap-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${svgW} ${svgH}" style="width:${zoom === 1 ? "100%" : displayW + "px"};max-width:none;height:auto;display:block;margin:0 auto;">
          ${paths.join("")}
          ${nodeSvg}
        </svg>
      `;

      stage.querySelectorAll(".mm-node").forEach((el) => {
        el.addEventListener("click", () => {
          const info = nodes[Number(el.getAttribute("data-idx"))];
          if (!info) return;
          const d = info.data || {};
          detail.innerHTML = `
            <div class="flex-between">
              <strong>${UI.esc(d.label || info.lines.join(" "))}</strong>
              ${d.ref ? `<span class="badge badge-muted">Source: ${UI.esc(d.ref)}</span>` : ""}
            </div>
            <p style="margin:6px 0 0;font-size:0.88rem;line-height:1.5;">${UI.esc(d.detail || "Extracted directly from your uploaded study material.")}</p>
          `;
          if (info.isBranch && (d.children || []).length) {
            if (collapsed.has(d.id)) collapsed.delete(d.id);
            else collapsed.add(d.id);
            draw();
          }
        });
      });
    };

    this._attachPanZoom(stage, () => stage.querySelector("svg"), (d) => {
      zoom = Math.max(0.55, Math.min(2.2, zoom + d));
      draw();
    });

    toolbar.addEventListener("click", (e) => {
      const act = e.target.getAttribute("data-act");
      if (!act) return;
      if (act === "zoom-in") { zoom = Math.min(2.2, zoom + 0.2); draw(); }
      else if (act === "zoom-out") { zoom = Math.max(0.55, zoom - 0.2); draw(); }
      else if (act === "zoom-fit") { zoom = 1; draw(); stage.scrollLeft = 0; stage.scrollTop = 0; }
      else if (act === "expand-all") { collapsed.clear(); draw(); }
      else if (act === "collapse-all") { (root.children || []).forEach((b) => collapsed.add(b.id)); draw(); }
      else if (act === "export-png") {
        const svg = stage.querySelector("svg");
        if (svg) this.exportSvgToPng(svg, `${(root.label || "mindmap").replace(/\s+/g, "_")}.png`);
      } else if (act === "print-pdf") {
        window.print();
      }
    });

    draw();
  },

  renderConceptDiagramSvg(container, payload) {
    const nodesIn = payload.nodes || [];
    const edgesIn = payload.edges || [];
    let zoom = 1;

    const wrap = document.createElement("div");
    const toolbar = document.createElement("div");
    toolbar.className = "visual-toolbar";
    toolbar.innerHTML = `
      <div class="flex flex-wrap">
        <span class="badge badge-purple">${UI.esc(payload.title || "Concept Diagram")}</span>
        ${payload.recommended_reason ? `<span class="badge badge-success" title="${UI.esc(payload.recommended_reason)}">Best fit: ${UI.esc((payload.recommended_format || "concept_diagram").replace("_", " "))}</span>` : ""}
        <span class="text-muted">Click any node to inspect • Drag to pan • Zoom & Fit</span>
      </div>
      <div class="flex flex-wrap">
        <button class="btn btn-outline btn-sm" data-cd="out">−</button>
        <button class="btn btn-outline btn-sm" data-cd="fit">Fit to Screen</button>
        <button class="btn btn-outline btn-sm" data-cd="in">+</button>
        <button class="btn btn-secondary btn-sm" data-cd="png">PNG</button>
        <button class="btn btn-outline btn-sm" data-cd="pdf">PDF</button>
      </div>
    `;

    const stage = document.createElement("div");
    stage.className = "visual-stage concept-stage";
    stage.style.cursor = "grab";

    const detail = document.createElement("div");
    detail.className = "mm-detail-panel";
    const core = nodesIn[0] || { label: "Core Concept", detail: "" };
    detail.innerHTML = `<strong>${UI.esc(core.label)}</strong><p style="margin:6px 0 0;font-size:0.88rem;line-height:1.5;">${UI.esc(core.detail || "Click any concept node to see its definition and source reference.")}</p>`;

    wrap.appendChild(toolbar);
    wrap.appendChild(stage);
    wrap.appendChild(detail);
    container.appendChild(wrap);

    const draw = () => {
      const others = nodesIn.slice(1);
      const count = others.length;
      const rx = count <= 4 ? 330 : 410;
      const ry = count <= 4 ? 195 : 230;

      const positioned = new Map();
      const coreLines = this._wrapText(core.label, 24);
      const coreH = Math.max(82, coreLines.length * 20 + 30);
      positioned.set(core.id, { ...core, x: 0, y: 0, w: 260, h: coreH, lines: coreLines });

      others.forEach((n, i) => {
        const angle = (-Math.PI / 2) + (i * (2 * Math.PI)) / Math.max(count, 1);
        const nx = rx * Math.cos(angle);
        const ny = ry * Math.sin(angle);
        const nLines = this._wrapText(n.label, 26);
        const nH = Math.max(60, nLines.length * 18 + 26);
        positioned.set(n.id, { ...n, x: nx, y: ny, w: 245, h: nH, lines: nLines });
      });

      // Compute tight bounding box so diagram fills the workspace crisply with zero wasted space
      const nodeArr = Array.from(positioned.values());
      const minX = Math.min(...nodeArr.map((n) => n.x - n.w / 2)) - 48;
      const maxX = Math.max(...nodeArr.map((n) => n.x + n.w / 2)) + 48;
      const minY = Math.min(...nodeArr.map((n) => n.y - n.h / 2)) - 48;
      const maxY = Math.max(...nodeArr.map((n) => n.y + n.h / 2)) + 48;
      const svgW = Math.round(maxX - minX);
      const svgH = Math.round(maxY - minY);

      const edgeSvg = edgesIn.map((e) => {
        const a = positioned.get(e.from);
        const b = positioned.get(e.to);
        if (!a || !b) return "";
        const mx = (a.x + b.x) / 2;
        const my = (a.y + b.y) / 2;
        return `
          <line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="${b.color || "#6D28D9"}" stroke-width="2.6" stroke-opacity="0.62" marker-end="url(#cdArrow)"/>
          <g transform="translate(${mx}, ${my})">
            <rect x="-38" y="-11" width="76" height="22" rx="11" fill="#F5F3FF" stroke="#DDD6FE" stroke-width="1"/>
            <text x="0" y="4" text-anchor="middle" fill="#4C1D95" font-family="Inter, sans-serif" font-size="11" font-weight="700">${UI.esc(e.label || "")}</text>
          </g>
        `;
      }).join("");

      const nodeSvg = nodeArr.map((n, idx) => {
        const isCore = n.kind === "core";
        const fSize = isCore ? 15.5 : 13;
        const lines = n.lines;
        const lh = fSize + 4;
        const startY = (n.h / 2) - ((lines.length - 1) * lh) / 2 + 4;
        const tspans = lines.map((ln, li) => `<tspan x="${n.w / 2}" y="${startY + li * lh}">${UI.esc(ln)}</tspan>`).join("");
        const tag = n.kind === "definition" ? "DEF" : (n.kind === "formula" ? "FORMULA" : (n.kind === "subtopic" ? "SUBTOPIC" : ""));
        return `
          <g class="mm-node" data-idx="${idx}" transform="translate(${n.x - n.w / 2}, ${n.y - n.h / 2})">
            <rect width="${n.w}" height="${n.h}" rx="${isCore ? 20 : 14}" fill="${isCore ? "#4C1D95" : "#FFFFFF"}" stroke="${n.color || "#6D28D9"}" stroke-width="${isCore ? 3 : 2.6}" filter="drop-shadow(0 6px 14px rgba(30,27,75,0.12))"/>
            ${tag ? `<rect x="10" y="-10" width="${tag.length * 7.5 + 14}" height="18" rx="9" fill="${n.color || "#6D28D9"}"/><text x="${10 + (tag.length * 7.5 + 14) / 2}" y="3" text-anchor="middle" fill="#fff" font-family="Inter, sans-serif" font-size="9.5" font-weight="800">${tag}</text>` : ""}
            <text text-anchor="middle" fill="${isCore ? "#FFFFFF" : "#1E1B4B"}" font-family="Inter, sans-serif" font-size="${fSize}" font-weight="${isCore ? 800 : 700}">${tspans}</text>
          </g>
        `;
      }).join("");

      const displayW = Math.round(svgW * zoom);
      stage.innerHTML = `
        <svg class="concept-svg" xmlns="http://www.w3.org/2000/svg" viewBox="${minX} ${minY} ${svgW} ${svgH}" style="width:${zoom === 1 ? "100%" : displayW + "px"};max-width:none;height:auto;display:block;margin:0 auto;">
          <defs>
            <marker id="cdArrow" markerWidth="10" markerHeight="10" refX="26" refY="3.5" orient="auto">
              <path d="M0,0 L8,3.5 L0,7 z" fill="#6D28D9" fill-opacity="0.72"/>
            </marker>
          </defs>
          ${edgeSvg}
          ${nodeSvg}
        </svg>
      `;

      stage.querySelectorAll(".mm-node").forEach((el) => {
        el.addEventListener("click", () => {
          const n = nodeArr[Number(el.getAttribute("data-idx"))];
          if (!n) return;
          detail.innerHTML = `
            <div class="flex-between">
              <strong>${UI.esc(n.label)}</strong>
              ${n.ref ? `<span class="badge badge-muted">Source: ${UI.esc(n.ref)}</span>` : ""}
            </div>
            <p style="margin:6px 0 0;font-size:0.88rem;line-height:1.5;">${UI.esc(n.detail || "Extracted directly from your uploaded notes.")}</p>
          `;
        });
      });
    };

    this._attachPanZoom(stage, () => stage.querySelector("svg"), (d) => {
      zoom = Math.max(0.6, Math.min(2.2, zoom + d));
      draw();
    });

    toolbar.addEventListener("click", (e) => {
      const act = e.target.getAttribute("data-cd");
      if (act === "in") { zoom = Math.min(2.2, zoom + 0.2); draw(); }
      else if (act === "out") { zoom = Math.max(0.6, zoom - 0.2); draw(); }
      else if (act === "fit") { zoom = 1; draw(); stage.scrollLeft = 0; stage.scrollTop = 0; }
      else if (act === "png") {
        const svg = stage.querySelector("svg");
        if (svg) this.exportSvgToPng(svg, "concept_diagram.png");
      } else if (act === "pdf") {
        window.print();
      }
    });

    draw();
  },

  async renderMermaidDiagram(container, payload) {
    this.initMermaid();
    const code = (payload && payload.mermaid) || "flowchart TD\nA[Start] --> B[End]";
    const id = `mmd_${++this._mermaidCounter}`;
    let zoom = 1;

    container.innerHTML = `
      <div class="visual-toolbar">
        <div class="flex">
          <span class="badge badge-purple">${UI.esc(payload.title || "Diagram")}</span>
        </div>
        <div class="flex flex-wrap">
          <button class="btn btn-outline btn-sm" data-m="out">−</button>
          <button class="btn btn-outline btn-sm" data-m="fit">Fit to Screen</button>
          <button class="btn btn-outline btn-sm" data-m="in">+</button>
          <button class="btn btn-secondary btn-sm" data-m="png">PNG</button>
          <button class="btn btn-outline btn-sm" data-m="pdf">PDF</button>
        </div>
      </div>
      <div class="visual-stage" id="${id}_stage" style="text-align:center;cursor:grab;"></div>
    `;

    const stage = container.querySelector(`#${id}_stage`);
    try {
      if (typeof mermaid !== "undefined") {
        const { svg } = await mermaid.render(id, code);
        stage.innerHTML = `<div id="${id}_wrap" class="mermaid-responsive-wrap">${svg}</div>`;
        const svgEl = stage.querySelector("svg");
        if (svgEl) {
          svgEl.style.maxWidth = "none";
          svgEl.style.width = "100%";
          svgEl.style.minWidth = "520px";
          svgEl.style.height = "auto";
          svgEl.removeAttribute("height");
        }
      } else {
        stage.innerHTML = `<pre style="text-align:left;padding:12px;">${UI.esc(code)}</pre>`;
      }
    } catch (_err) {
      stage.innerHTML = `<div class="card-soft" style="text-align:left;"><strong>Diagram Source (Mermaid)</strong><pre>${UI.esc(code)}</pre></div>`;
    }

    const applyZoom = () => {
      const svgEl = stage.querySelector("svg");
      if (!svgEl) return;
      svgEl.style.width = zoom === 1 ? "100%" : `${Math.round(zoom * 100)}%`;
    };

    container.querySelector(".visual-toolbar").addEventListener("click", (e) => {
      const m = e.target.getAttribute("data-m");
      if (m === "in") { zoom = Math.min(2.4, zoom + 0.2); applyZoom(); }
      else if (m === "out") { zoom = Math.max(0.5, zoom - 0.2); applyZoom(); }
      else if (m === "fit") { zoom = 1; applyZoom(); stage.scrollLeft = 0; stage.scrollTop = 0; }
      else if (m === "png") {
        const svg = stage.querySelector("svg");
        if (svg) this.exportSvgToPng(svg, "diagram.png");
      } else if (m === "pdf") {
        window.print();
      }
    });
  },

  renderComparisonTable(container, payload) {
    const headers = payload.headers || ["Criterion", "Concept A", "Concept B"];
    const rows = payload.rows || [];
    const examTip = payload.exam_tip || "";

    container.innerHTML = `
      <div class="mb-2 flex-between">
        <h4>${UI.esc(payload.title || "Comparison Table")}</h4>
        <button class="btn btn-outline btn-sm" onclick="window.print()">Export / Print</button>
      </div>
      <div class="styled-table-wrap">
        <table class="styled-table">
          <thead><tr>${headers.map((h) => `<th>${UI.esc(h)}</th>`).join("")}</tr></thead>
          <tbody>
            ${rows.length
              ? rows.map((r) => `<tr>${r.map((c) => `<td>${UI.esc(c)}</td>`).join("")}</tr>`).join("")
              : `<tr><td colspan="${headers.length}">No comparison rows extracted yet.</td></tr>`}
          </tbody>
        </table>
      </div>
      ${examTip ? `<div class="mm-detail-panel mt-2"><strong>Exam Point:</strong> ${UI.esc(examTip)}</div>` : ""}
    `;
  },

  renderFormulaSheet(container, payload) {
    const formulas = payload.formulas || [];
    if (!formulas.length) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">∑</div>
          <h4>No Formulas Detected</h4>
          <p>${UI.esc(payload.message || "This topic does not contain explicit formulas. We never invent formulas.")}</p>
        </div>
      `;
      return;
    }
    container.innerHTML = `
      <div class="mb-2 flex-between">
        <h4>${UI.esc(payload.title || "Formula Sheet")}</h4>
        <span class="badge badge-success">${formulas.length} Extracted Formula(s)</span>
      </div>
      <div class="grid grid-2">
        ${formulas.map((f) => `
          <div class="formula-card">
            <div class="formula-expr">${UI.esc(f.formula)}</div>
            <p style="margin:6px 0;font-size:0.86rem;"><strong>When to use:</strong> ${UI.esc(f.when_to_use || "")}</p>
            <p style="margin:6px 0;font-size:0.84rem;" class="text-muted"><strong>Variables:</strong> ${(f.variables || []).map((v) => `${UI.esc(v.symbol)}`).join(", ")}</p>
            <p style="margin:6px 0 0;font-size:0.82rem;" class="text-muted"><strong>Conditions:</strong> ${UI.esc(f.conditions || "")}</p>
            ${f.ref ? `<span class="badge badge-muted mt-1">${UI.esc(f.ref)}</span>` : ""}
          </div>
        `).join("")}
      </div>
    `;
  },

  renderMemoryAids(container, payload) {
    const breakdown = payload.breakdown || [];
    const hooks = payload.recall_hooks || [];
    container.innerHTML = `
      ${payload.acronym ? `
        <div class="acronym-banner">
          <div style="font-size:0.82rem;opacity:0.88;margin-bottom:4px;">ACRONYM MNEMONIC</div>
          <div class="acronym-letters">${UI.esc(payload.acronym)}</div>
          <div style="font-size:0.88rem;opacity:0.92;margin-top:6px;">${UI.renderMarkdown(payload.tip || "")}</div>
        </div>
      ` : ""}
      ${breakdown.length ? `
        <h4 class="mb-1">Concept Breakdown</h4>
        <div class="mnemonic-grid mb-2">
          ${breakdown.map((b) => `
            <div class="mnemonic-tile">
              <div class="letter">${UI.esc(b.letter)}</div>
              <div style="font-weight:700;font-size:0.9rem;">${UI.esc(b.term)}</div>
            </div>
          `).join("")}
        </div>
      ` : ""}
      ${hooks.length ? `
        <h4 class="mb-1">Quick Recall Hooks</h4>
        <div class="item-list">
          ${hooks.map((h) => `
            <div class="item-row">
              <div class="item-row-main">
                <div class="item-row-title">${UI.esc(h.term)}</div>
                <div class="item-row-sub markdown-output">${UI.renderMarkdown(h.hook)}</div>
              </div>
            </div>
          `).join("")}
        </div>
      ` : `<p class="text-muted">No extra recall hooks found for this topic yet.</p>`}
    `;
  },

  async renderRevisionSheet(container, payload) {
    const kws = payload.keywords || [];
    const defs = payload.definitions || [];
    const formulas = payload.formulas || [];
    container.innerHTML = `
      <div class="flex-between mb-2">
        <h3>${UI.esc(payload.title || "Visual Revision Sheet")}</h3>
        <button class="btn btn-primary btn-sm" onclick="window.print()">Download PDF / Print</button>
      </div>
      <div class="card-soft mb-2">
        <h4 class="mb-1">Quick Summary</h4>
        <p style="margin:0;font-size:0.92rem;line-height:1.55;">${UI.esc(payload.summary || "")}</p>
      </div>
      ${kws.length ? `<div class="mb-2"><h4 class="mb-1">Important Keywords</h4><div class="keyword-cloud">${kws.map((k) => `<span class="keyword-pill">${UI.esc(k)}</span>`).join("")}</div></div>` : ""}
      <div class="grid grid-2 mb-2">
        <div class="card-soft">
          <h4 class="mb-1">Key Definitions</h4>
          ${defs.length ? defs.map((d) => `<p style="margin:6px 0;font-size:0.86rem;"><strong>${UI.esc(d.term)}:</strong> ${UI.esc(d.definition)}</p>`).join("") : `<p class="text-muted">No explicit definitions detected.</p>`}
        </div>
        <div class="card-soft">
          <h4 class="mb-1">Formulas</h4>
          ${formulas.length ? formulas.map((f) => `<div class="formula-expr" style="font-size:0.92rem;display:block;">${UI.esc(f.formula)}</div>`).join("") : `<p class="text-muted">No formulas present in this topic.</p>`}
        </div>
      </div>
      <div id="revSheetFlow"></div>
    `;
    if (payload.flowchart_mermaid) {
      await this.renderMermaidDiagram(container.querySelector("#revSheetFlow"), {
        title: "Process Snapshot",
        mermaid: payload.flowchart_mermaid,
      });
    }
  },

  exportSvgToPng(svgEl, filename = "visual.png") {
    try {
      const clone = svgEl.cloneNode(true);
      clone.style.transform = "none";
      const box = svgEl.getBoundingClientRect();
      const vb = svgEl.viewBox && svgEl.viewBox.baseVal;
      const w = (vb && vb.width) || Math.max(960, box.width);
      const h = (vb && vb.height) || Math.max(540, box.height);
      clone.setAttribute("width", w);
      clone.setAttribute("height", h);
      const data = new XMLSerializer().serializeToString(clone);
      const svgBlob = new Blob([data], { type: "image/svg+xml;charset=utf-8" });
      const url = URL.createObjectURL(svgBlob);
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = w * 1.5;
        canvas.height = h * 1.5;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#FFFFFF";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        const a = document.createElement("a");
        a.download = filename;
        a.href = canvas.toDataURL("image/png");
        a.click();
        UI.toast("Exported visual as PNG!", "success");
      };
      img.src = url;
    } catch (err) {
      UI.toast(`PNG export failed: ${err.message}`, "error");
    }
  },
};
