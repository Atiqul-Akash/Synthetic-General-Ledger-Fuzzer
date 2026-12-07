/* Synthetic General Ledger Fuzzer v0.7.0 — Zero-Dependency Canvas Chart Engine */
(function (global) {
  "use strict";

  class Chart {
    constructor(ctxOrCanvas, config) {
      this.ctx = ctxOrCanvas && ctxOrCanvas.canvas ? ctxOrCanvas : (ctxOrCanvas ? ctxOrCanvas.getContext("2d") : null);
      this.canvas = this.ctx ? this.ctx.canvas : null;
      this.config = config || {};
      this.render();
    }

    destroy() {
      if (this.ctx && this.canvas) {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
      }
    }

    render() {
      const ctx = this.ctx;
      const canvas = this.canvas;
      if (!ctx || !canvas) return;

      const dpr = Math.min(global.devicePixelRatio || 1, 2);
      const cssW = canvas.parentElement ? Math.max(260, canvas.parentElement.clientWidth || 420) : 420;
      const cssH = canvas.parentElement ? Math.max(180, canvas.parentElement.clientHeight || 220) : 220;
      canvas.width = Math.floor(cssW * dpr);
      canvas.height = Math.floor(cssH * dpr);
      canvas.style.width = cssW + "px";
      canvas.style.height = cssH + "px";

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, cssW, cssH);

      const data = this.config.data || {};
      const labels = data.labels || [];
      const datasets = data.datasets || [];
      if (!labels.length || !datasets.length) {
        ctx.restore();
        return;
      }

      const barDs = datasets.find((d) => !d.type || d.type === "bar") || datasets[0];
      const lineDs = datasets.find((d) => d.type === "line");

      const valsA = (barDs && barDs.data) || [];
      const valsB = (lineDs && lineDs.data) || [];
      const maxVal = Math.max(35, ...valsA, ...valsB, 10);
      const yMax = Math.ceil(maxVal / 5) * 5;

      const padLeft = 42;
      const padRight = 14;
      const padTop = 14;
      const padBottom = 42;
      const plotW = Math.max(40, cssW - padLeft - padRight);
      const plotH = Math.max(40, cssH - padTop - padBottom);

      // Grid lines & Y ticks
      ctx.font = "10px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      const steps = 4;
      for (let i = 0; i <= steps; i++) {
        const yVal = (yMax / steps) * i;
        const yPos = padTop + plotH - (yVal / yMax) * plotH;
        ctx.strokeStyle = i === 0 ? "#cbd5e1" : "#e2e8f0";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(padLeft, yPos);
        ctx.lineTo(padLeft + plotW, yPos);
        ctx.stroke();

        ctx.fillStyle = "#64748b";
        ctx.fillText(Math.round(yVal) + "%", padLeft - 6, yPos);
      }

      const slotW = plotW / labels.length;
      const barW = Math.min(28, slotW * 0.56);

      // Bars (Observed %)
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      labels.forEach((lbl, idx) => {
        const val = Number(valsA[idx] || 0);
        const barH = Math.max(0, (val / yMax) * plotH);
        const x = padLeft + idx * slotW + (slotW - barW) / 2;
        const y = padTop + plotH - barH;

        ctx.fillStyle = barDs.backgroundColor || "rgba(234, 88, 12, 0.72)";
        ctx.beginPath();
        if (ctx.roundRect) {
          ctx.roundRect(x, y, barW, barH, [4, 4, 0, 0]);
        } else {
          ctx.rect(x, y, barW, barH);
        }
        ctx.fill();

        const shortLbl = String(lbl).replace("Digit ", "");
        ctx.fillStyle = "#475569";
        ctx.fillText(shortLbl, padLeft + idx * slotW + slotW / 2, padTop + plotH + 6);
      });

      // Overlay Line (Benford Theoretical %)
      if (lineDs && valsB.length) {
        ctx.strokeStyle = lineDs.borderColor || "#2563eb";
        ctx.lineWidth = lineDs.borderWidth || 2;
        ctx.beginPath();
        valsB.forEach((rawV, idx) => {
          const val = Number(rawV || 0);
          const x = padLeft + idx * slotW + slotW / 2;
          const y = padTop + plotH - (val / yMax) * plotH;
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();

        valsB.forEach((rawV, idx) => {
          const val = Number(rawV || 0);
          const x = padLeft + idx * slotW + slotW / 2;
          const y = padTop + plotH - (val / yMax) * plotH;
          ctx.fillStyle = "#ffffff";
          ctx.beginPath();
          ctx.arc(x, y, 3.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = lineDs.borderColor || "#2563eb";
          ctx.lineWidth = 1.8;
          ctx.stroke();
        });
      }

      // Bottom legend
      const legY = cssH - 14;
      ctx.font = "10px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "rgba(234, 88, 12, 0.85)";
      ctx.fillRect(padLeft, legY - 4, 10, 8);
      ctx.fillStyle = "#334155";
      ctx.fillText((barDs && barDs.label) || "Observed %", padLeft + 14, legY);

      if (lineDs) {
        const legX2 = padLeft + 110;
        ctx.strokeStyle = lineDs.borderColor || "#2563eb";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(legX2, legY);
        ctx.lineTo(legX2 + 12, legY);
        ctx.stroke();
        ctx.fillStyle = "#334155";
        ctx.fillText(lineDs.label || "Benford Theoretical %", legX2 + 16, legY);
      }

      ctx.restore();
    }
  }

  global.Chart = Chart;
})(window);
