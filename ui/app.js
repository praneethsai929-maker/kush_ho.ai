document.addEventListener('DOMContentLoaded', () => {
    // Current State
    let currentTab = 'dashboard';
    let currentWorkflows = [];
    let activePollInterval = null;

    // DOM Elements
    const navItems = document.querySelectorAll('.nav-item');
    const tabContents = document.querySelectorAll('.tab-content');
    
    // Toggles
    const toggleBreakSelectors = document.getElementById('toggle-break-selectors');
    const toggleScamCoupon = document.getElementById('toggle-scam-coupon');
    const toggleRedirectLoop = document.getElementById('toggle-redirect-loop');

    // Run & Record Actions
    const selectWorkflow = document.getElementById('select-workflow');
    const btnRunExecution = document.getElementById('btn-run-execution');
    const recordTestName = document.getElementById('record-test-name');
    const recordUrl = document.getElementById('record-url');
    const btnStartRecord = document.getElementById('btn-start-record');

    // Logs Card
    const executionConsoleCard = document.getElementById('execution-console-card');
    const consoleLogs = document.getElementById('console-logs');
    const executionStatusBadge = document.getElementById('execution-status-badge');

    // Specs
    const requirementsText = document.getElementById('requirements-text');
    const btnParseRequirements = document.getElementById('btn-parse-requirements');
    const parsedRulesContainer = document.getElementById('parsed-rules-container');

    // Lists Containers
    const workflowsContainer = document.getElementById('workflows-container');
    const reportsContainer = document.getElementById('reports-container');
    const memorySelectorsTbody = document.getElementById('memory-selectors-tbody');
    const memoryDataTbody = document.getElementById('memory-data-tbody');

    // Modal
    const reportModal = document.getElementById('report-modal');
    const btnCloseModal = document.getElementById('btn-close-modal');
    const modalReportBody = document.getElementById('modal-report-body');

    // ----------------- Navigation -----------------
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const tabName = item.getAttribute('data-tab');
            switchTab(tabName);
        });
    });

    function switchTab(tabName) {
        currentTab = tabName;
        navItems.forEach(btn => {
            if (btn.getAttribute('data-tab') === tabName) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
        tabContents.forEach(sect => {
            if (sect.id === `tab-${tabName}`) {
                sect.classList.add('active');
            } else {
                sect.classList.remove('active');
            }
        });

        // Trigger updates on tab load
        if (tabName === 'workflows') loadWorkflows();
        if (tabName === 'reports') loadReports();
        if (tabName === 'memory') loadMemory();
    }

    // ----------------- Mock App Settings Toggles -----------------
    async function loadSettings() {
        try {
            const res = await fetch('/api/mock-app/settings');
            const data = await res.json();
            toggleBreakSelectors.checked = data.break_selectors;
            toggleScamCoupon.checked = data.scam_coupon;
            toggleRedirectLoop.checked = data.redirect_loop;
        } catch (e) {
            console.error("Failed to load settings:", e);
        }
    }

    async function saveSettings() {
        const settings = {
            break_selectors: toggleBreakSelectors.checked,
            scam_coupon: toggleScamCoupon.checked,
            redirect_loop: toggleRedirectLoop.checked
        };
        try {
            await fetch('/api/mock-app/settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(settings)
            });
        } catch (e) {
            console.error("Failed to save settings:", e);
        }
    }

    [toggleBreakSelectors, toggleScamCoupon, toggleRedirectLoop].forEach(el => {
        el.addEventListener('change', saveSettings);
    });

    // ----------------- Load / Manage Workflows -----------------
    async function loadWorkflows() {
        try {
            const res = await fetch('/api/workflows');
            currentWorkflows = await res.json();
            
            // Populate select dropdown
            selectWorkflow.innerHTML = '<option value="">-- Choose a Workflow --</option>';
            currentWorkflows.forEach(wf => {
                const opt = document.createElement('option');
                opt.value = wf.test_case_name;
                opt.textContent = wf.test_case_name;
                selectWorkflow.appendChild(opt);
            });
            btnRunExecution.disabled = selectWorkflow.value === "";

            // Populate Workflow builder tab
            if (currentWorkflows.length === 0) {
                workflowsContainer.innerHTML = '<p class="placeholder-text">No workflows recorded. Launch a recorder session below to create one!</p>';
                return;
            }

            workflowsContainer.innerHTML = '';
            currentWorkflows.forEach(wf => {
                const div = document.createElement('div');
                div.className = 'workflow-card';
                
                let stepsHtml = wf.actions.map(act => `
                    <div style="margin: 8px 0; padding-left: 12px; border-left: 2px solid var(--clr-primary); font-size: 13px;">
                        <strong>Step ${act.step}: ${act.intent}</strong><br>
                        <span style="color: var(--text-secondary); font-size: 11px;">Selector: <code>${act.selector}</code> ${act.value ? `| Value: "${act.value}"` : ''}</span>
                    </div>
                `).join('');

                div.innerHTML = `
                    <div style="width: 100%;">
                        <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
                            <strong style="color: var(--clr-primary); font-size: 16px;">${wf.test_case_name}</strong>
                            <span style="font-size: 12px; color: var(--text-secondary);">Start: <code>${wf.starting_url}</code></span>
                        </div>
                        <p style="margin: 0 0 12px 0; font-size: 13px; color: var(--text-secondary);">${wf.context || ''}</p>
                        <div style="background: rgba(0,0,0,0.2); padding: 12px; border-radius: 6px;">
                            ${stepsHtml}
                        </div>
                    </div>
                `;
                workflowsContainer.appendChild(div);
            });
        } catch (e) {
            console.error("Failed to load workflows:", e);
        }
    }

    selectWorkflow.addEventListener('change', () => {
        btnRunExecution.disabled = selectWorkflow.value === "";
    });

    // ----------------- Recording Session -----------------
    btnStartRecord.addEventListener('click', async () => {
        const testName = recordTestName.value.trim();
        const startUrl = recordUrl.value.trim();
        if (!testName) {
            alert("Please specify a test case name first.");
            return;
        }

        btnStartRecord.disabled = true;
        btnStartRecord.textContent = "Launching browser...";
        
        try {
            const res = await fetch('/api/record', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ test_case_name: testName, starting_url: startUrl })
            });
            const data = await res.json();
            alert("Recorder Window has launched! Interact with the page to complete your demonstration, then close the browser window when finished. The backend will parse the raw actions.");
            
            // Poll for workflow completion
            let checkAttempts = 0;
            const checkInterval = setInterval(async () => {
                checkAttempts++;
                await loadWorkflows();
                const exists = currentWorkflows.some(w => w.test_case_name === testName);
                if (exists || checkAttempts > 120) {
                    clearInterval(checkInterval);
                    btnStartRecord.disabled = false;
                    btnStartRecord.textContent = "🔴 Start Recording Session";
                    recordTestName.value = '';
                    if (exists) {
                        alert(`Success! Workflow '${testName}' is recorded and ready.`);
                        switchTab('workflows');
                    }
                }
            }, 2000);
        } catch (e) {
            alert("Failed to start recorder: " + e.message);
            btnStartRecord.disabled = false;
            btnStartRecord.textContent = "🔴 Start Recording Session";
        }
    });

    // ----------------- Execution Run Poll -----------------
    btnRunExecution.addEventListener('click', async () => {
        const wfName = selectWorkflow.value;
        if (!wfName) return;

        btnRunExecution.disabled = true;
        executionConsoleCard.classList.remove('hidden');
        consoleLogs.innerHTML = '🤖 Initializing live workflow replay...';
        executionStatusBadge.className = 'badge badge-running';
        executionStatusBadge.textContent = 'RUNNING';

        try {
            const res = await fetch('/api/execute', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ test_case_name: wfName })
            });
            const data = await res.json();
            const runId = data.run_id;

            let logCount = 0;
            activePollInterval = setInterval(async () => {
                try {
                    const runRes = await fetch(`/api/active-run/${runId}`);
                    const runData = await runRes.json();

                    // Render Logs
                    if (runData.logs && runData.logs.length > logCount) {
                        consoleLogs.innerHTML = runData.logs.map(line => `<div>${line}</div>`).join('');
                        consoleLogs.scrollTop = consoleLogs.scrollHeight;
                        logCount = runData.logs.length;
                    }

                    if (runData.status === 'completed' || runData.status === 'failed') {
                        clearInterval(activePollInterval);
                        btnRunExecution.disabled = false;
                        
                        const finalReport = runData.report;
                        if (finalReport) {
                            executionStatusBadge.textContent = finalReport.status;
                            if (finalReport.status === 'PASS') {
                                executionStatusBadge.className = 'badge badge-pass';
                            } else if (finalReport.status === 'HEALED') {
                                executionStatusBadge.className = 'badge badge-healed';
                            } else {
                                executionStatusBadge.className = 'badge badge-fail';
                            }
                        } else {
                            executionStatusBadge.textContent = 'FAILED';
                            executionStatusBadge.className = 'badge badge-fail';
                        }
                    }
                } catch (e) {
                    console.error("Polling error:", e);
                }
            }, 800);

        } catch (e) {
            consoleLogs.innerHTML = `<div>❌ Error starting execution: ${e.message}</div>`;
            btnRunExecution.disabled = false;
        }
    });

    // ----------------- Requirements Parsing -----------------
    async function loadRequirements() {
        try {
            const res = await fetch('/api/requirements');
            const data = await res.json();
            requirementsText.value = data.raw_text || '';
            renderRules(data.rules || []);
        } catch (e) {
            console.error("Failed to load specs:", e);
        }
    }

    function renderRules(rules) {
        if (!rules || rules.length === 0) {
            parsedRulesContainer.innerHTML = '<p class="placeholder-text">No requirements parsed yet. Paste specs and click Parse.</p>';
            return;
        }
        parsedRulesContainer.innerHTML = '';
        rules.forEach(rule => {
            const card = document.createElement('div');
            card.className = 'rule-item-card';
            card.innerHTML = `
                <div class="rule-item-name">${rule.name} <span style="font-size:10px; color:var(--text-secondary);">[${rule.rule_type}]</span></div>
                <div class="rule-item-desc">${rule.description}</div>
                ${rule.formula ? `<div class="rule-item-formula">Formula: ${rule.formula}</div>` : ''}
                ${rule.condition ? `<div class="rule-item-formula">Condition: ${rule.condition} &rarr; ${rule.consequent}</div>` : ''}
                <div style="font-size: 11px; margin-top:5px; color: var(--text-secondary);">
                    Variables selectors: ${JSON.stringify(rule.variables)}
                </div>
            `;
            parsedRulesContainer.appendChild(card);
        });
    }

    btnParseRequirements.addEventListener('click', async () => {
        const text = requirementsText.value.trim();
        if (!text) return;
        btnParseRequirements.disabled = true;
        btnParseRequirements.textContent = "Parsing via Gemini Agent...";
        
        try {
            const res = await fetch('/api/requirements/parse', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ raw_text: text })
            });
            const data = await res.json();
            renderRules(data.rules);
            alert("Specs parsed into validation logic rules successfully!");
        } catch (e) {
            alert("Failed to parse specifications: " + e.message);
        } finally {
            btnParseRequirements.disabled = false;
            btnParseRequirements.textContent = "🔍 Parse & Save Specs";
        }
    });

    // ----------------- Reports Listing -----------------
    async function loadReports() {
        try {
            const res = await fetch('/api/reports');
            const reports = await res.json();
            
            if (reports.length === 0) {
                reportsContainer.innerHTML = '<p class="placeholder-text">No test runs have been executed yet.</p>';
                return;
            }

            reportsContainer.innerHTML = '';
            // Display reversed (latest first)
            reports.reverse().forEach(rep => {
                const div = document.createElement('div');
                div.className = 'report-card';
                
                let badgeClass = 'badge-fail';
                if (rep.status === 'PASS') badgeClass = 'badge-pass';
                if (rep.status === 'HEALED') badgeClass = 'badge-healed';

                div.innerHTML = `
                    <div class="report-card-left">
                        <span class="report-title">${rep.workflow_name}</span>
                        <span class="report-meta">Run ID: ${rep.id} | Checked at: ${new Date(rep.timestamp).toLocaleString()}</span>
                    </div>
                    <div style="display:flex; align-items:center; gap:10px;">
                        ${rep.healed_selectors_count > 0 ? `<span style="font-size:12px; color:var(--clr-orange);">🔧 Healed Selector</span>` : ''}
                        ${rep.data_regenerations && rep.data_regenerations.length > 0 ? `<span style="font-size:12px; color:var(--clr-purple);">🧬 Regenerated Data</span>` : ''}
                        <span class="badge ${badgeClass}">${rep.status}</span>
                    </div>
                `;
                
                div.addEventListener('click', () => showReportModal(rep));
                reportsContainer.appendChild(div);
            });
        } catch (e) {
            console.error("Failed to load reports:", e);
        }
    }

    function showReportModal(rep) {
        modalReportBody.innerHTML = '';
        
        let badgeClass = 'badge-fail';
        if (rep.status === 'PASS') badgeClass = 'badge-pass';
        if (rep.status === 'HEALED') badgeClass = 'badge-healed';

        // Render Steps Status
        let stepsHtml = rep.steps.map(s => {
            let details = '';
            if (s.healed) {
                details += `<div style="color:var(--clr-orange); font-size:11px; margin-top:2px;">
                    🔧 UI Mapped: Broken <code>${s.healed_details.broken_selector}</code> healed to <code>${s.healed_details.healed_selector}</code> (Confidence: ${s.healed_details.confidence}%)
                </div>`;
            }
            if (s.data_remediated) {
                const regInfo = rep.data_regenerations.find(r => r.step === s.step);
                if (regInfo) {
                    details += `<div style="color:var(--clr-purple); font-size:11px; margin-top:2px;">
                        🧬 Data Fixed: Variable changed due to constraint. Rationale: ${regInfo.rationale}
                    </div>`;
                }
            }
            return `
                <div style="padding: 10px; border-bottom: 1px solid var(--border-color); font-size: 13px;">
                    <div style="display:flex; justify-content:space-between;">
                        <strong>Step ${s.step}: ${s.intent}</strong>
                        <span style="color:${s.status === 'SUCCESS' ? 'var(--clr-green)' : 'var(--clr-red)'}">${s.status}</span>
                    </div>
                    <div style="color:var(--text-secondary); font-size:11px; margin-top:4px;">
                        Selector: <code>${s.selector_used}</code> ${s.value_used ? `| Value input: "${s.value_used}"` : ''}
                    </div>
                    ${details}
                </div>
            `;
        }).join('');

        // Render Validation Levels
        const v = rep.validation;
        let valHtml = `
            <div style="margin-top: 15px; border-top:1px solid var(--border-color); padding-top:15px;">
                <h4 style="margin: 0 0 10px 0;">3-Level Validation Checklist</h4>
                
                <div style="margin-bottom: 8px; font-size:13px;">
                    <strong>Level 1: UI Integrity</strong> &rarr; 
                    <span class="badge ${v.level1.status === 'PASS' ? 'badge-pass' : 'badge-fail'}">${v.level1.status}</span>
                    ${v.level1.errors && v.level1.errors.length > 0 ? `<div style="color:var(--clr-red); font-size:11px; margin-left:15px;">Errors: ${v.level1.errors.join(', ')}</div>` : ''}
                </div>

                <div style="margin-bottom: 8px; font-size:13px;">
                    <strong>Level 2: Business Logic Calculations</strong> &rarr; 
                    <span class="badge ${v.level2.status === 'PASS' ? 'badge-pass' : 'badge-fail'}">${v.level2.status}</span>
                    <div style="margin-left: 15px; margin-top: 5px;">
                        ${v.level2.results.map(r => `
                            <div style="font-size:11px; margin-bottom:3px;">
                                <span style="color:${r.status === 'PASS' ? 'var(--clr-green)' : 'var(--clr-red)'}">[${r.status}]</span> 
                                <strong>${r.rule}</strong>: ${r.reason}
                            </div>
                        `).join('')}
                    </div>
                </div>

                <div style="margin-bottom: 8px; font-size:13px;">
                    <strong>Level 3: Semantic Goal Validation</strong> &rarr; 
                    <span class="badge ${v.level3.status === 'PASS' ? 'badge-pass' : 'badge-fail'}">${v.level3.status}</span>
                    <div style="color:var(--text-secondary); font-size:11px; margin-left:15px; margin-top:4px;">
                        Reasoning: ${v.level3.explanation || ''}
                    </div>
                </div>
            </div>
        `;

        // Compose Modal body grid
        modalReportBody.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:15px;">
                <span class="report-meta">Run ID: ${rep.id} | Executed: ${new Date(rep.timestamp).toLocaleString()}</span>
                <span class="badge ${badgeClass}">${rep.status}</span>
            </div>
            
            <div class="report-modal-grid">
                <div>
                    <h4>Workflow Replay Steps</h4>
                    <div style="background: rgba(0,0,0,0.2); border-radius:6px; max-height: 400px; overflow-y:auto; border: 1px solid var(--border-color);">
                        ${stepsHtml}
                    </div>
                    ${valHtml}
                </div>
                <div>
                    <h4>Final UI Screenshot State</h4>
                    ${rep.screenshot ? `<img src="${rep.screenshot}" class="screenshot-preview" alt="Final screenshot state">` : '<p class="placeholder-text" style="border: 1px solid var(--border-color); padding: 40px; border-radius:6px;">No screenshot recorded.</p>'}
                    
                    <h4 style="margin-top:20px;">Replay Output Logs</h4>
                    <div style="background:#05070a; color:#39ff14; font-family:monospace; font-size:10px; padding:10px; border-radius:6px; height:180px; overflow-y:auto; border: 1px solid var(--border-color);">
                        ${rep.logs.map(l => `<div>${l}</div>`).join('')}
                    </div>
                </div>
            </div>
        `;
        
        reportModal.classList.remove('hidden');
    }

    btnCloseModal.addEventListener('click', () => {
        reportModal.classList.add('hidden');
    });

    window.addEventListener('click', (e) => {
        if (e.target === reportModal) {
            reportModal.classList.add('hidden');
        }
    });

    // ----------------- Memory Agent Logs -----------------
    async function loadMemory() {
        try {
            const res = await fetch('/api/memory');
            const data = await res.json();

            // Render Selectors Table
            const h = data.healed_selectors || {};
            const keys = Object.keys(h);
            if (keys.length === 0) {
                memorySelectorsTbody.innerHTML = '<tr><td colspan="4" style="text-align:center; color:var(--text-secondary); font-style:italic;">No selectors learned yet. Enable selector mutations to trigger healing!</td></tr>';
            } else {
                memorySelectorsTbody.innerHTML = keys.map(k => `
                    <tr>
                        <td><code>${k}</code></td>
                        <td><code>${h[k].new_selector}</code></td>
                        <td>${h[k].intent}</td>
                        <td style="color:var(--clr-orange); font-weight:bold;">${h[k].confidence}%</td>
                    </tr>
                `).join('');
            }

            // Render Data Remediation Table
            const gen = data.generated_data || [];
            if (gen.length === 0) {
                memoryDataTbody.innerHTML = '<tr><td colspan="3" style="text-align:center; color:var(--text-secondary); font-style:italic;">No data generated yet. Registering an existing email triggers remediation!</td></tr>';
            } else {
                memoryDataTbody.innerHTML = gen.map(g => `
                    <tr>
                        <td><strong>${g.context}</strong></td>
                        <td><code>${JSON.stringify(g.fields)}</code></td>
                        <td style="color:var(--clr-purple); font-size:12px;">${g.rationale}</td>
                    </tr>
                `).join('');
            }

        } catch (e) {
            console.error("Failed to load memory:", e);
        }
    }

    // ----------------- Initial Load -----------------
    loadSettings();
    loadWorkflows();
    loadRequirements();
});
