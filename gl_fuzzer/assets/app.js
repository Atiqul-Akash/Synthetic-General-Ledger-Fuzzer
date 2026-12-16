    let currentData = null;
    let benfordChartInstance = null;

    function updateSliderLabels() {
      const count = document.getElementById('count-slider').value;
      const rate = document.getElementById('rate-slider').value;
      document.getElementById('count-val').innerText = parseInt(count).toLocaleString();
      document.getElementById('rate-val').innerText = `${rate}%`;
    }

    function applyPreset(preset) {
      if (preset === 'clean') {
        document.getElementById('count-slider').value = 1000;
        document.getElementById('rate-slider').value = 0;
      } else if (preset === 'standard') {
        document.getElementById('count-slider').value = 1000;
        document.getElementById('rate-slider').value = 6;
      } else if (preset === 'stress') {
        document.getElementById('count-slider').value = 5000;
        document.getElementById('rate-slider').value = 15;
      }
      updateSliderLabels();
      triggerGenerate();
    }

    async function triggerGenerate() {
      const btn = document.getElementById('generate-btn');
      const spinner = document.getElementById('gen-spinner');
      btn.disabled = true;
      spinner.classList.remove('hidden');

      const payload = {
        count: parseInt(document.getElementById('count-slider').value),
        anomaly_rate: parseFloat(document.getElementById('rate-slider').value) / 100.0,
        seed: parseInt(document.getElementById('seed-input').value) || 42,
        tax_jurisdiction: document.getElementById('tax-jur').value || null,
        enable_wht: document.getElementById('ent-wht').checked,
        enable_subledgers: document.getElementById('ent-subledgers').checked,
        multi_currency: document.getElementById('ent-mc').checked,
        seasonality: document.getElementById('ent-season').checked,
        fagl_fcv: document.getElementById('ent-fcv').checked,
        enabled_anomalies: {
          smurfing: document.getElementById('anom-smurfing').checked,
          ghost: document.getElementById('anom-ghost').checked,
          benford: document.getElementById('anom-benford').checked,
          pairings: document.getElementById('anom-pairings').checked,
          round_trip: document.getElementById('anom-roundtrip').checked,
        }
      };

      try {
        const res = await fetch('/api/generate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        currentData = data;
        renderDashboard(data);
      } catch (err) {
        alert('Generation failed: ' + err);
      } finally {
        btn.disabled = false;
        spinner.classList.add('hidden');
      }
    }

    function renderDashboard(data) {
      if (!data || data.status !== 'READY') return;

      document.getElementById('metric-entries').innerText = data.total_entries.toLocaleString();
      document.getElementById('metric-lines').innerText = `${data.total_lines.toLocaleString()} line items`;
      document.getElementById('metric-debits').innerText = `$${data.total_debits}`;
      document.getElementById('metric-credits').innerText = `$${data.total_credits}`;
      document.getElementById('metric-delta').innerText = `$${data.balance_delta}`;
      document.getElementById('metric-anomalies').innerText = data.anomalous_entries_count.toLocaleString();
      document.getElementById('metric-rate').innerText = `${(data.anomaly_rate * 100).toFixed(1)}% effective`;

      filterTransactions();
    }

    function escapeHtml(str) {
      if (str === null || str === undefined) return '';
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function filterTransactions() {
      if (!currentData || !currentData.sample_entries) return;

      const q = (document.getElementById('tx-search').value || '').toLowerCase().trim();
      const cycle = document.getElementById('cycle-filter').value;
      const status = document.getElementById('status-filter').value;

      const tbody = document.getElementById('tx-table-body');
      tbody.innerHTML = '';

      const filtered = currentData.sample_entries.filter(e => {
        if (cycle !== 'ALL' && e.business_cycle !== cycle) return false;
        if (status === 'CLEAN' && e.is_anomaly) return false;
        if (status === 'ANOMALOUS' && !e.is_anomaly) return false;
        if (q) {
          const matchDoc = (e.document_number || '').toLowerCase().includes(q);
          const matchHead = (e.header_text || '').toLowerCase().includes(q);
          const matchLines = (e.lines || []).some(l => 
            (l.account_code || '').toLowerCase().includes(q) || 
            (l.account_name || '').toLowerCase().includes(q) || 
            (l.line_text || '').toLowerCase().includes(q) || 
            (l.vendor_id || '').toLowerCase().includes(q) || 
            (l.customer_id || '').toLowerCase().includes(q)
          );
          if (!matchDoc && !matchHead && !matchLines) return false;
        }
        return true;
      });

      filtered.forEach((e, idx) => {
        const tr = document.createElement('tr');
        tr.className = "hover:bg-slate-50 transition";
        const anomCount = (e.anomaly_ids || []).length;
        const statusBadge = e.is_anomaly
          ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800">Anomaly (${anomCount})</span>`
          : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">Clean</span>`;

        tr.innerHTML = `
          <td class="px-3.5 py-2.5 font-semibold text-slate-800">${escapeHtml(e.document_number)}</td>
          <td class="px-3.5 py-2.5"><span class="px-1.5 py-0.5 bg-slate-100 text-slate-600 rounded text-[10px] font-mono">${escapeHtml(e.document_type)}</span></td>
          <td class="px-3.5 py-2.5 text-slate-600">${escapeHtml(e.posting_date)} <span class="text-slate-400 text-[10px]">${escapeHtml(e.entry_time)}</span></td>
          <td class="px-3.5 py-2.5"><span class="px-2 py-0.5 bg-blue-50 text-blue-700 rounded-md font-semibold text-[10px]">${escapeHtml(e.business_cycle)}</span></td>
          <td class="px-3.5 py-2.5 text-slate-700 truncate max-w-xs">${escapeHtml(e.header_text)}</td>
          <td class="px-3.5 py-2.5 text-right font-mono font-medium text-emerald-700">$${escapeHtml(e.total_debits)}</td>
          <td class="px-3.5 py-2.5 text-right font-mono font-medium text-emerald-700">$${escapeHtml(e.total_credits)}</td>
          <td class="px-3.5 py-2.5 text-center">${statusBadge}</td>
          <td class="px-3.5 py-2.5 text-center">
            <button onclick="inspectEntry('${escapeHtml(e.entry_id)}')" class="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-medium transition">
              Inspect
            </button>
          </td>
        `;
        tbody.appendChild(tr);
      });

      const note = document.getElementById('explorer-note');
      if (note && currentData) {
        const totalDataset = currentData.total_entries || currentData.sample_entries.length;
        note.innerText = `Showing ${filtered.length} of ${currentData.sample_entries.length} previewed vouchers (${currentData.anomalous_entries_count || 0} total anomalies across ${totalDataset} entries in dataset).`;
      }
    }

    function inspectEntry(entryId) {
      if (!currentData || !currentData.sample_entries) return;
      const entry = currentData.sample_entries.find(e => e.entry_id === entryId);
      if (!entry) return;

      document.getElementById('modal-doc-number').innerText = `Document #${entry.document_number}`;
      document.getElementById('modal-header-text').innerText = entry.header_text;
      document.getElementById('modal-type-badge').innerText = `${entry.business_cycle} / ${entry.document_type}`;
      document.getElementById('modal-bukrs').innerText = entry.company_code;
      document.getElementById('modal-budat').innerText = entry.posting_date;
      document.getElementById('modal-cputm').innerText = entry.entry_time;
      document.getElementById('modal-usnam').innerText = entry.created_by;

      const tbody = document.getElementById('modal-lines-body');
      tbody.innerHTML = '';
      (entry.lines || []).forEach(l => {
        const tr = document.createElement('tr');
        const dcColor = l.debit_credit === 'DEBIT' ? 'text-blue-700 bg-blue-50' : 'text-purple-700 bg-purple-50';
        const party = l.vendor_id ? 'Vendor: ' + l.vendor_id : (l.customer_id ? 'Cust: ' + l.customer_id : (l.trading_partner ? 'Partner: ' + l.trading_partner : (l.line_text || '')));
        tr.innerHTML = `
          <td class="px-3 py-2 text-slate-400">${escapeHtml(l.line_number)}</td>
          <td class="px-3 py-2 font-mono text-slate-600">${escapeHtml(l.posting_key)}</td>
          <td class="px-3 py-2"><span class="px-1.5 py-0.5 rounded font-bold text-[10px] ${dcColor}">${escapeHtml(l.debit_credit)}</span></td>
          <td class="px-3 py-2 font-mono font-semibold text-slate-800">${escapeHtml(l.account_code)} <span class="font-normal text-slate-500">(${escapeHtml(l.account_name)})</span></td>
          <td class="px-3 py-2 text-slate-600">${escapeHtml(party)}</td>
          <td class="px-3 py-2 text-right font-mono font-bold text-slate-900">$${escapeHtml(l.amount)}</td>
        `;
        tbody.appendChild(tr);
      });

      const anomBox = document.getElementById('modal-anomaly-box');
      if (entry.is_anomaly) {
        const joinedAnoms = escapeHtml((entry.anomaly_ids || []).join(', '));
        anomBox.innerHTML = `<span class="px-2.5 py-1 rounded-md bg-amber-100 text-amber-900 font-semibold text-[11px] inline-flex items-center">⚠ Injected Anomaly Signal: ${joinedAnoms}</span>`;
      } else {
        anomBox.innerHTML = `<span class="px-2.5 py-1 rounded-md bg-emerald-100 text-emerald-900 font-semibold text-[11px]">✓ Clean Baseline Journal Entry</span>`;
      }

      document.getElementById('voucher-modal').classList.remove('hidden');
    }

    function closeModal() {
      document.getElementById('voucher-modal').classList.add('hidden');
    }

    function switchTab(tabId) {
      ['tx', 'audit', 'adversarial', 'frontiers', 'agent', 'legacy', 'export'].forEach(t => {
        const btn = document.getElementById('tab-btn-' + t);
        const panel = document.getElementById('tab-content-' + t);
        if (btn) btn.className = "py-4 text-sm font-medium text-slate-500 hover:text-slate-700 whitespace-nowrap";
        if (panel) panel.classList.add('hidden');
      });

      const activeBtn = document.getElementById('tab-btn-' + tabId);
      const activePanel = document.getElementById('tab-content-' + tabId);
      if (activeBtn) activeBtn.className = "py-4 text-sm font-medium tab-active whitespace-nowrap";
      if (activePanel) activePanel.classList.remove('hidden');

      if (tabId === 'audit') {
        triggerAudit();
      }
    }

    async function runTaxReport() {
      const jur = document.getElementById('tax-rep-jur').value;
      const period = document.getElementById('tax-rep-period').value;
      const out = document.getElementById('tax-rep-output');
      const res = await fetch('/api/tax-report', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ jurisdiction: jur, period })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runFuzzLoop() {
      const target = document.getElementById('fuzz-target').value;
      const iterations = parseInt(document.getElementById('fuzz-iters').value) || 3;
      const out = document.getElementById('fuzz-output');
      out.innerText = 'Running adaptive fuzzer...';
      const res = await fetch('/api/fuzz-loop', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ target, iterations, count: 40 })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runAptCampaign() {
      const campaign_type = document.getElementById('apt-type').value;
      const out = document.getElementById('apt-output');
      const res = await fetch('/api/campaign', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ campaign_type, seed: 42 })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runMdmAudit() {
      const out = document.getElementById('mdm-output');
      const res = await fetch('/api/mdm-audit', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ seed: 42, inject_anomalies: true })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runRemediateVerify() {
      const rule_name = document.getElementById('rem-rule').value;
      const out = document.getElementById('rem-output');
      const res = await fetch('/api/remediate-verify', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ rule_name })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runAssetsSubledger() {
      const out = document.getElementById('subledger-output');
      const res = await fetch('/api/subledger-assets', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ method: 'COMPONENT', inject_zombie: true })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runTreasurySubledger() {
      const out = document.getElementById('subledger-output');
      const res = await fetch('/api/subledger-treasury', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ inject_breach: true })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runMlSynth(model_type) {
      const out = document.getElementById('ml-output');
      const res = await fetch('/api/ml-generate', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ model_type, samples: 25 })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runMultiCoreBench() {
      const out = document.getElementById('ml-output');
      out.innerText = 'Benchmarking worker pool...';
      const res = await fetch('/api/multicore-benchmark', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ entry_count: 600 })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runErpExport() {
      const erp_format = document.getElementById('erp-fmt').value;
      const out = document.getElementById('erp-dlt-output');
      const res = await fetch('/api/erp-export', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ erp_format })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runDltNotarize() {
      const out = document.getElementById('erp-dlt-output');
      const res = await fetch('/api/dlt-notarize', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ driver: 'evm' })
      });
      out.innerText = JSON.stringify(await res.json(), null, 2);
    }

    async function runDocGenerate(doc_kind) {
      const mismatch = document.getElementById('doc-mismatch').value;
      const out = document.getElementById('doc-output');
      const res = await fetch('/api/documents', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ doc_kind, mismatch })
      });
      const data = await res.json();
      out.innerHTML = `<div class="space-y-1"><div><strong>${escapeHtml(data.document_type)}</strong>: ${escapeHtml(data.mismatch_summary)}</div><div>Size: ${escapeHtml(data.file_size_bytes)} bytes — <a href="${escapeHtml(data.download_url)}" class="text-blue-600 hover:underline font-semibold">Download ${escapeHtml(data.filename)}</a></div></div>`;
    }

    async function generateAgentDialogue() {
      const btn = document.getElementById('agent-gen-btn');
      const spinner = document.getElementById('agent-spinner');
      const box = document.getElementById('agent-dialogue-box');

      btn.disabled = true;
      spinner.classList.remove('hidden');

      const persona = document.getElementById('agent-persona').value;
      const voucher = document.getElementById('agent-voucher').value;
      const amount = document.getElementById('agent-amount').value;
      const vendor = document.getElementById('agent-vendor').value;

      try {
        const res = await fetch('/api/agent-dialogue', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ persona, voucher, amount, vendor, scenario: 'APOLLO_OVERRIDE' })
        });
        const data = await res.json();

        box.innerHTML = `
          <div class="flex justify-between items-center pb-3 border-b border-slate-700 text-xs text-slate-300">
            <div>
              <span class="font-bold text-white">${escapeHtml(data.subject)}</span>
              <span class="text-slate-400 ml-2">ID: ${escapeHtml(data.thread_id)}</span>
            </div>
            <a href="${escapeHtml(data.eml_download)}" class="px-3 py-1 bg-purple-600 hover:bg-purple-500 text-white rounded text-xs font-semibold">
              Download .EML Chain
            </a>
          </div>
        `;

        (data.turns || []).forEach(t => {
          const isAgent = t.speaker_role === 'FRAUD_AGENT';
          const cardBg = isAgent ? 'bg-purple-950/60 border-purple-800/80' : 'bg-slate-800/80 border-slate-700';
          const badge = t.persuasion_tactic 
            ? `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30">${escapeHtml(t.persuasion_tactic)}</span>`
            : `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-700 text-slate-300">OBJECTION</span>`;
          const resolvedBadge = t.objection_resolved ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/20 text-emerald-400 ml-1">RESOLVED</span>` : '';

          const turnCard = document.createElement('div');
          turnCard.className = `p-4 rounded-xl border ${cardBg} space-y-2 text-xs`;
          turnCard.innerHTML = `
            <div class="flex justify-between items-center">
              <span class="font-bold text-slate-200">Turn ${escapeHtml(t.turn_index)}: ${escapeHtml(t.speaker_name)} <span class="font-normal text-slate-400">(${escapeHtml(t.speaker_role)})</span></span>
              <div>${badge}${resolvedBadge}</div>
            </div>
            <div class="text-slate-300 whitespace-pre-wrap leading-relaxed">${escapeHtml(t.message_body)}</div>
          `;
          box.appendChild(turnCard);
        });

      } catch (err) {
        box.innerHTML = `<p class="text-red-400 text-xs">Failed to generate agent dialogue: ${escapeHtml(err)}</p>`;
      } finally {
        btn.disabled = false;
        spinner.classList.add('hidden');
      }
    }

    async function executeLegacyProtocol() {
      const btn = document.getElementById('legacy-gen-btn');
      const spinner = document.getElementById('legacy-spinner');
      const box = document.getElementById('legacy-preview-box');
      const stats = document.getElementById('legacy-stats');
      const dlLink = document.getElementById('legacy-download-link');

      btn.disabled = true;
      spinner.classList.remove('hidden');

      const protocol = document.getElementById('legacy-proto').value;
      const count = parseInt(document.getElementById('legacy-count').value) || 5;
      const amount = parseFloat(document.getElementById('legacy-amount').value) || 12500.50;

      const anomalies = [];
      const anomIds = ['fuzz-delim', 'fuzz-env', 'fuzz-seg', 'fuzz-buf', 'fuzz-sign', 'fuzz-hash', 'fuzz-width', 'fuzz-null'];
      anomIds.forEach(id => {
        const cb = document.getElementById(id);
        if (cb && cb.checked) anomalies.push(cb.value);
      });

      try {
        const res = await fetch('/api/legacy-export', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ protocol, count, amount, anomalies })
        });
        const data = await res.json();

        stats.innerText = `Size: ${data.byte_size.toLocaleString()} bytes | Records: ${data.record_count} | Encoding: ${data.encoding} | Binary: ${data.is_binary}`;
        box.innerText = data.preview;
        dlLink.href = data.download_url;
        dlLink.classList.remove('hidden');
      } catch (err) {
        box.innerText = `Error executing legacy protocol: ${err}`;
      } finally {
        btn.disabled = false;
        spinner.classList.add('hidden');
      }
    }


    async function triggerAudit() {
      try {
        const res = await fetch('/api/audit', { method: 'POST' });
        const audit = await res.json();
        renderAuditFindings(audit);
      } catch (err) {
        console.error('Audit failed:', err);
      }
    }

    function renderAuditFindings(audit) {
      // 1. Benford
      const b = audit.benford;
      const bPill = document.getElementById('benford-pill');
      if (b.is_anomalous) {
        bPill.innerText = "Signal Flagged";
        bPill.className = "text-[10px] font-bold px-2 py-0.5 rounded-full bg-red-100 text-red-800";
      } else {
        bPill.innerText = "Compliant";
        bPill.className = "text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800";
      }
      document.getElementById('benford-verdict').innerText = `Chi2 = ${b.chi2_statistic}, p-value = ${b.p_value.toExponential(3)} (${b.forensic_conclusion})`;

      // Render Benford Chart
      const digits = [1, 2, 3, 4, 5, 6, 7, 8, 9];
      const observed = digits.map(d => b.empirical_percentages[`digit_${d}`] || 0);
      const expected = digits.map(d => b.theoretical_percentages[`digit_${d}`] || 0);

      const ctx = document.getElementById('benfordChart').getContext('2d');
      if (benfordChartInstance) benfordChartInstance.destroy();

      benfordChartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: digits.map(d => `Digit ${d}`),
          datasets: [
            {
              label: 'Observed %',
              data: observed,
              backgroundColor: 'rgba(234, 88, 12, 0.7)',
              borderRadius: 4,
            },
            {
              label: 'Benford Theoretical %',
              data: expected,
              type: 'line',
              borderColor: '#2563eb',
              borderWidth: 2,
              fill: false,
              tension: 0.3
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: 'bottom', labels: { boxWidth: 12, font: { size: 10 } } } },
          scales: { y: { beginAtZero: true, ticks: { callback: v => v + '%' } } }
        }
      });

      // 2. DOA
      const doa = audit.doa;
      const doaPill = document.getElementById('doa-pill');
      doaPill.innerText = `${doa.detected_clusters_count} Clusters`;
      doaPill.className = doa.has_doa_violations ? "text-[10px] font-bold px-2 py-0.5 rounded-full bg-red-100 text-red-800" : "text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800";

      const doaList = document.getElementById('doa-list');
      doaList.innerHTML = '';
      doa.clusters.forEach(c => {
        const item = document.createElement('div');
        item.className = "p-2 bg-white rounded-lg border border-slate-200 text-xs";
        item.innerHTML = `<strong>${escapeHtml(c.vendor)}</strong>: ${escapeHtml(c.cluster_size)} invoices totaling $${escapeHtml(c.total_amount)} just below $${escapeHtml(doa.threshold_checked)} DOA limit`;
        doaList.appendChild(item);
      });

      // 3. Off-Hours
      const oh = audit.off_hours;
      document.getElementById('offhours-pill').innerText = `${oh.off_hours_flagged_count} Flagged`;
      const ohList = document.getElementById('offhours-list');
      ohList.innerHTML = '';
      oh.flagged_entries.slice(0, 5).forEach(e => {
        const d = document.createElement('div');
        d.className = "p-1.5 bg-white rounded border border-slate-200 text-[11px]";
        d.innerText = `Doc #${e.document_number} @ ${e.entry_time} (${e.is_weekend ? 'Weekend' : 'Off-Hours'}) by ${e.created_by}`;
        ohList.appendChild(d);
      });

      // 4. Pairings
      const p = audit.pairings;
      document.getElementById('pairings-pill').innerText = `${p.flagged_pairings_count} Flagged`;
      const pList = document.getElementById('pairings-list');
      pList.innerHTML = '';
      p.pairings.slice(0, 5).forEach(item => {
        const d = document.createElement('div');
        d.className = "p-1.5 bg-white rounded border border-slate-200 text-[11px]";
        d.innerText = `Doc #${item.entry_id}: ${item.type} ($${item.amount})`;
        pList.appendChild(d);
      });

      // 5. Intercompany
      const ic = audit.intercompany;
      document.getElementById('ic-pill').innerText = `${ic.detected_cycles_count} Cycles`;
      const icList = document.getElementById('ic-list');
      icList.innerHTML = '';
      ic.cycles.forEach(cyc => {
        const d = document.createElement('div');
        d.className = "p-1.5 bg-white rounded border border-slate-200 text-[11px] font-mono font-semibold text-purple-800";
        d.innerText = `Loop: ${cyc.join(' -> ')}`;
        icList.appendChild(d);
      });
    }

    // Initialize on page load
    window.addEventListener('DOMContentLoaded', async () => {
      try {
        const res = await fetch('/api/status');
        const data = await res.json();
        currentData = data;
        renderDashboard(data);
      } catch (e) {
        console.error('Initial status fetch failed:', e);
      }
    });
