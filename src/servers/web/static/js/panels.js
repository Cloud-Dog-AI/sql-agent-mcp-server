// Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// Additional Panels Module - Activity, Context, Tables, Config, API Docs

// Combined Status & Activity Panel
let activityChart = null;

// Define validation functions at module level (always available)
window.validateTable = async function(tableName) {
    console.log('=== validateTable START ===');
    console.log('Table name:', tableName);
    console.log('apiRequest available:', typeof apiRequest);
    console.log('showToast available:', typeof showToast);
    console.log('escapeHtml available:', typeof escapeHtml);
    
    try {
        if (!tableName) {
            console.error('No table name provided');
            if (typeof showToast === 'function') showToast('Table name is required', 'error');
            return;
        }
        
        if (typeof apiRequest !== 'function') {
            console.error('apiRequest is not a function!');
            if (typeof showToast === 'function') showToast('API request function not available', 'error');
            return;
        }
        
        // Show loading indicator
        if (typeof showToast === 'function') showToast('Validating table...', 'info');
        
        // Create a loading modal
        const loadingModal = document.createElement('div');
        loadingModal.id = 'validationLoadingModal';
        loadingModal.style.cssText = 'position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.8); z-index: 10000; display: flex; align-items: center; justify-content: center;';
        loadingModal.innerHTML = `
            <div style="background: var(--bg-secondary); padding: 30px; border-radius: 8px; border: 2px solid var(--primary); text-align: center; min-width: 300px;">
                <div style="font-size: 24px; margin-bottom: 15px;">⏳</div>
                <h3 style="margin: 0 0 10px 0; color: var(--primary);">Running Validation...</h3>
                <div style="color: #999; margin-bottom: 20px;">Validating table: ${typeof escapeHtml === 'function' ? escapeHtml(tableName) : tableName}</div>
                <div style="background: #0a0a14; padding: 10px; border-radius: 4px; font-family: monospace; font-size: 12px; color: #4CAF50;" id="validationStatus">Initializing...</div>
            </div>
        `;
        document.body.appendChild(loadingModal);
        
        const statusDiv = loadingModal.querySelector('#validationStatus');
        
        const endpoint = `/api/v1/context/validate/${encodeURIComponent(tableName)}`;
        console.log('=== CALLING TABLE VALIDATION ===');
        console.log('Endpoint:', endpoint);
        console.log('Table name:', tableName);
        console.log('Timestamp:', new Date().toISOString());
        
        const startTime = Date.now();
        
        // Update status
        if (statusDiv) statusDiv.textContent = 'Calling validation API...';
        
        const result = await apiRequest(endpoint);
        const duration = Date.now() - startTime;
        
        // Remove loading modal
        loadingModal.remove();
        
        console.log('=== TABLE VALIDATION RESPONSE ===');
        console.log('Duration:', duration, 'ms');
        console.log('Full result:', result);
        console.log('Result keys:', Object.keys(result || {}));
        console.log('Status:', result?.status);
        console.log('Tests Run:', result?.tests_run?.length || 0);
        console.log('Errors:', result?.errors?.length || 0);
        console.log('Warnings:', result?.warnings?.length || 0);
        
        if (!result) {
            console.error('No result returned from API');
            if (typeof showToast === 'function') showToast('No validation result returned', 'error');
            return;
        }
        
        console.log('Full validation result:', result);
        console.log('Result keys:', Object.keys(result));
        console.log('Errors:', result.errors || []);
        console.log('Warnings:', result.warnings || []);
        console.log('Info:', result.info || result.info_messages || result.log || []);
        console.log('Debug:', result.debug || result.debug_messages || []);
        console.log('Tests Run:', result.tests_run || []);
        console.log('Tests Passed:', result.tests_passed || []);
        
        // Build formatted display
        const status = result.status || 'UNKNOWN';
        const passed = result.passed !== undefined ? result.passed : false;
        const errors = result.errors || [];
        const warnings = result.warnings || [];
        const info = result.info || result.info_messages || result.log || [];
        const debug = result.debug || result.debug_messages || [];
        const counts = result.counts || {};
        const testsRun = result.tests_run || [];
        const testsPassed = result.tests_passed || [];
        const testSummary = result.test_summary || {};
        
        const safeTableName = typeof escapeHtml === 'function' ? escapeHtml(tableName) : tableName;
        
        // Status badge color
        let statusColor = '#4CAF50'; // green
        let statusIcon = '✅';
        if (status === 'FAILED' || status === 'ERROR') {
            statusColor = '#f44336'; // red
            statusIcon = '❌';
        } else if (status === 'WARNING') {
            statusColor = '#ff9800'; // orange
            statusIcon = '⚠️';
        }
        
        // Build formatted HTML
        let formattedHtml = `
            <div style="margin-bottom: 15px; padding: 10px; background: #0a0a14; border-radius: 4px; border-left: 4px solid ${statusColor};">
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 10px;">
                    <span style="font-size: 24px;">${statusIcon}</span>
                    <div>
                        <div style="font-size: 18px; font-weight: bold; color: ${statusColor};">Status: ${status}</div>
                        <div style="font-size: 12px; color: #999;">Table: ${safeTableName}</div>
                    </div>
                </div>
                <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; font-size: 12px;">
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: ${errors.length > 0 ? '#f44336' : '#999'};">${errors.length}</div>
                        <div style="color: #999;">Errors</div>
                    </div>
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: ${warnings.length > 0 ? '#ff9800' : '#999'};">${warnings.length}</div>
                        <div style="color: #999;">Warnings</div>
                    </div>
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: #2196F3;">${info.length}</div>
                        <div style="color: #999;">Info</div>
                    </div>
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: #999;">${debug.length}</div>
                        <div style="color: #999;">Debug</div>
                    </div>
                </div>
            </div>`;
        
        // Errors section
        if (errors.length > 0) {
            formattedHtml += `
                <div style="margin-bottom: 15px;">
                    <h4 style="color: #f44336; margin: 0 0 10px 0; font-size: 14px;">❌ Errors (${errors.length}):</h4>
                    <div style="background: #1a0a0a; padding: 10px; border-radius: 4px; border-left: 3px solid #f44336;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.6;">
                            ${errors.map(e => `<li style="margin-bottom: 5px; color: #ff6b6b;">${typeof escapeHtml === 'function' ? escapeHtml(String(e)) : String(e)}</li>`).join('')}
                        </ul>
                    </div>
                </div>`;
        }
        
        // Warnings section
        if (warnings.length > 0) {
            formattedHtml += `
                <div style="margin-bottom: 15px;">
                    <h4 style="color: #ff9800; margin: 0 0 10px 0; font-size: 14px;">⚠️ Warnings (${warnings.length}):</h4>
                    <div style="background: #1a140a; padding: 10px; border-radius: 4px; border-left: 3px solid #ff9800;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.6;">
                            ${warnings.map(w => `<li style="margin-bottom: 5px; color: #ffb74d;">${typeof escapeHtml === 'function' ? escapeHtml(String(w)) : String(w)}</li>`).join('')}
                        </ul>
                    </div>
                </div>`;
        }
        
        // Info section
        if (info.length > 0) {
            formattedHtml += `
                <div style="margin-bottom: 15px;">
                    <h4 style="color: #2196F3; margin: 0 0 10px 0; font-size: 14px;">ℹ️ Info Messages (${info.length}):</h4>
                    <div style="background: #0a0a1a; padding: 10px; border-radius: 4px; border-left: 3px solid #2196F3;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.6;">
                            ${info.map(i => `<li style="margin-bottom: 5px; color: #64b5f6;">${typeof escapeHtml === 'function' ? escapeHtml(String(i)) : String(i)}</li>`).join('')}
                        </ul>
                    </div>
                </div>`;
        }
        
        // Debug section (collapsible)
        if (debug.length > 0) {
            formattedHtml += `
                <details style="margin-bottom: 15px;">
                    <summary style="color: #999; cursor: pointer; font-size: 14px; margin-bottom: 10px;">🔍 Debug Messages (${debug.length}) - Click to expand</summary>
                    <div style="background: #0a0a14; padding: 10px; border-radius: 4px; border-left: 3px solid #666;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 11px; line-height: 1.6; color: #999;">
                            ${debug.map(d => `<li style="margin-bottom: 5px;">${typeof escapeHtml === 'function' ? escapeHtml(String(d)) : String(d)}</li>`).join('')}
                        </ul>
                    </div>
                </details>`;
        }
        
        // Tests Run section (collapsible) - Show ALL tests
        if (testsRun.length > 0) {
            const systemContextTests = testsRun.filter(t => t.includes('SYSTEM_CONTEXT'));
            const databaseTests = testsRun.filter(t => t.includes('DATABASE'));
            const tableTests = testsRun.filter(t => t.includes('[TABLE:') && !t.includes('SYSTEM_CONTEXT'));
            const otherTests = testsRun.filter(t => !t.includes('SYSTEM_CONTEXT') && !t.includes('DATABASE') && !t.includes('[TABLE:'));
            
            formattedHtml += `
                <details open style="margin-top: 15px;">
                    <summary style="color: #4CAF50; cursor: pointer; font-size: 16px; margin-bottom: 10px; font-weight: bold; padding: 10px; background: #0a1a0a; border-radius: 4px;">
                        ✅ All Tests Run (${testsRun.length} total, ${testsPassed.length} passed) - Click to collapse/expand
                        <div style="font-size: 12px; color: #999; margin-top: 5px; font-weight: normal;">
                            System Context: ${systemContextTests.length} | Database: ${databaseTests.length} | Tables: ${tableTests.length} | Other: ${otherTests.length}
                        </div>
                    </summary>
                    <div style="background: #0a1a0a; padding: 15px; border-radius: 4px; border-left: 3px solid #4CAF50; margin-top: 10px; max-height: 600px; overflow-y: auto;">
                        ${systemContextTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #4CAF50; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">📄 System Context Tests (${systemContextTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${systemContextTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                        ${databaseTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #2196F3; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">🗄️ Database Tests (${databaseTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${databaseTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                        ${tableTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #ff9800; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">📋 Table Tests (${tableTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${tableTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                        ${otherTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #999; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">🔍 Other Tests (${otherTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${otherTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                    </div>
                </details>`;
        }
        
        // Raw JSON (collapsible)
        const resultStr = JSON.stringify(result, null, 2);
        formattedHtml += `
            <details style="margin-top: 15px;">
                <summary style="color: #999; cursor: pointer; font-size: 14px; margin-bottom: 10px;">📋 Raw JSON - Click to expand</summary>
                <pre style="background: #0a0a14; padding: 15px; border-radius: 4px; font-size: 11px; max-height: 300px; overflow: auto; white-space: pre-wrap; word-wrap: break-word; color: #999;">${typeof escapeHtml === 'function' ? escapeHtml(resultStr) : resultStr}</pre>
            </details>`;
        
        const modal = document.createElement('div');
        modal.id = 'validationModal';
        modal.style.cssText = 'position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.8); z-index: 10000; display: flex; align-items: center; justify-content: center;';
        
        modal.innerHTML = `
            <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; max-width: 90%; max-height: 90%; overflow: auto; border: 2px solid var(--primary);">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
                    <h3 style="margin: 0; color: var(--primary);">🔍 Validation Results: ${safeTableName}</h3>
                    <button id="closeValidationModal" style="background: var(--danger); color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer;">Close</button>
                </div>
                ${formattedHtml}
            </div>
        `;
        
        document.body.appendChild(modal);
        console.log('Modal appended to body');
        
        // Close button handler
        const closeBtn = modal.querySelector('#closeValidationModal');
        if (closeBtn) {
            closeBtn.onclick = () => {
                console.log('Close button clicked');
                modal.remove();
            };
        } else {
            console.warn('Close button not found in modal');
        }
        
        // Click outside to close
        modal.onclick = (e) => { 
            if (e.target === modal) {
                console.log('Modal background clicked');
                modal.remove();
            }
        };
        
        if (typeof showToast === 'function') showToast('Validation complete', 'success');
        console.log('=== validateTable SUCCESS ===');
    } catch (error) {
        console.error('=== validateTable ERROR ===');
        console.error('Error details:', error);
        console.error('Error message:', error.message);
        console.error('Error stack:', error.stack);
        if (typeof showToast === 'function') showToast(`Validation error: ${error.message || 'Unknown error'}`, 'error');
    }
};

window.validateAllTables = async function() {
    console.log('=== validateAllTables START ===');
    console.log('apiRequest available:', typeof apiRequest);
    console.log('showToast available:', typeof showToast);
    
    try {
        if (typeof apiRequest !== 'function') {
            console.error('apiRequest is not a function!');
            if (typeof showToast === 'function') showToast('API request function not available', 'error');
            return;
        }
        
        // Show loading indicator
        if (typeof showToast === 'function') showToast('Validating all tables and system context... This may take a few seconds...', 'info');
        
        // Create a loading modal
        const loadingModal = document.createElement('div');
        loadingModal.id = 'validationLoadingModal';
        loadingModal.style.cssText = 'position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.8); z-index: 10000; display: flex; align-items: center; justify-content: center;';
        loadingModal.innerHTML = `
            <div style="background: var(--bg-secondary); padding: 30px; border-radius: 8px; border: 2px solid var(--primary); text-align: center; min-width: 300px;">
                <div style="font-size: 24px; margin-bottom: 15px;">⏳</div>
                <h3 style="margin: 0 0 10px 0; color: var(--primary);">Running Validation...</h3>
                <div style="color: #999; margin-bottom: 20px;">Validating all tables and system context</div>
                <div style="background: #0a0a14; padding: 10px; border-radius: 4px; font-family: monospace; font-size: 12px; color: #4CAF50;" id="validationStatus">Initializing...</div>
            </div>
        `;
        document.body.appendChild(loadingModal);
        
        const statusDiv = loadingModal.querySelector('#validationStatus');
        
        const endpoint = '/api/v1/context/validate';
        console.log('=== CALLING ALL TABLES VALIDATION ===');
        console.log('Endpoint:', endpoint);
        console.log('Timestamp:', new Date().toISOString());
        
        const startTime = Date.now();
        
        // Update status
        if (statusDiv) statusDiv.textContent = 'Calling validation API...';
        
        const result = await apiRequest(endpoint);
        const duration = Date.now() - startTime;
        
        // Remove loading modal
        loadingModal.remove();
        
        console.log('=== ALL TABLES VALIDATION RESPONSE ===');
        console.log('Duration:', duration, 'ms');
        console.log('Full result:', result);
        console.log('Result keys:', Object.keys(result || {}));
        console.log('Status:', result?.status);
        console.log('Tests Run:', result?.tests_run?.length || 0);
        console.log('Errors:', result?.errors?.length || 0);
        console.log('Warnings:', result?.warnings?.length || 0);
        
        if (!result) {
            console.error('No result returned from API');
            if (typeof showToast === 'function') showToast('No validation result returned', 'error');
            return;
        }
        
        console.log('Full validation result:', result);
        console.log('Result keys:', Object.keys(result));
        console.log('Errors:', result.errors || []);
        console.log('Warnings:', result.warnings || []);
        console.log('Info:', result.info || result.info_messages || result.log || []);
        console.log('Debug:', result.debug || result.debug_messages || []);
        console.log('Tests Run:', result.tests_run || []);
        console.log('Tests Passed:', result.tests_passed || []);
        
        // Build formatted display
        const status = result.status || 'UNKNOWN';
        const passed = result.passed !== undefined ? result.passed : false;
        const errors = result.errors || [];
        const warnings = result.warnings || [];
        const info = result.info || result.info_messages || result.log || [];
        const debug = result.debug || result.debug_messages || [];
        const counts = result.counts || {};
        const testsRun = result.tests_run || [];
        const testsPassed = result.tests_passed || [];
        const testSummary = result.test_summary || {};
        
        // Status badge color
        let statusColor = '#4CAF50'; // green
        let statusIcon = '✅';
        if (status === 'FAILED' || status === 'ERROR') {
            statusColor = '#f44336'; // red
            statusIcon = '❌';
        } else if (status === 'WARNING') {
            statusColor = '#ff9800'; // orange
            statusIcon = '⚠️';
        }
        
        // Build formatted HTML
        let formattedHtml = `
            <div style="margin-bottom: 15px; padding: 10px; background: #0a0a14; border-radius: 4px; border-left: 4px solid ${statusColor};">
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 10px;">
                    <span style="font-size: 24px;">${statusIcon}</span>
                    <div>
                        <div style="font-size: 18px; font-weight: bold; color: ${statusColor};">Status: ${status}</div>
                        <div style="font-size: 12px; color: #999;">All Tables Validation</div>
                    </div>
                </div>
                <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; font-size: 12px;">
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: ${errors.length > 0 ? '#f44336' : '#999'};">${errors.length}</div>
                        <div style="color: #999;">Errors</div>
                    </div>
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: ${warnings.length > 0 ? '#ff9800' : '#999'};">${warnings.length}</div>
                        <div style="color: #999;">Warnings</div>
                    </div>
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: #2196F3;">${info.length}</div>
                        <div style="color: #999;">Info</div>
                    </div>
                    <div style="text-align: center;">
                        <div style="font-size: 20px; font-weight: bold; color: #999;">${debug.length}</div>
                        <div style="color: #999;">Debug</div>
                    </div>
                </div>
            </div>`;
        
        // Errors section
        if (errors.length > 0) {
            formattedHtml += `
                <div style="margin-bottom: 15px;">
                    <h4 style="color: #f44336; margin: 0 0 10px 0; font-size: 14px;">❌ Errors (${errors.length}):</h4>
                    <div style="background: #1a0a0a; padding: 10px; border-radius: 4px; border-left: 3px solid #f44336;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.6;">
                            ${errors.map(e => `<li style="margin-bottom: 5px; color: #ff6b6b;">${typeof escapeHtml === 'function' ? escapeHtml(String(e)) : String(e)}</li>`).join('')}
                        </ul>
                    </div>
                </div>`;
        }
        
        // Warnings section
        if (warnings.length > 0) {
            formattedHtml += `
                <div style="margin-bottom: 15px;">
                    <h4 style="color: #ff9800; margin: 0 0 10px 0; font-size: 14px;">⚠️ Warnings (${warnings.length}):</h4>
                    <div style="background: #1a140a; padding: 10px; border-radius: 4px; border-left: 3px solid #ff9800;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.6;">
                            ${warnings.map(w => `<li style="margin-bottom: 5px; color: #ffb74d;">${typeof escapeHtml === 'function' ? escapeHtml(String(w)) : String(w)}</li>`).join('')}
                        </ul>
                    </div>
                </div>`;
        }
        
        // Info section
        if (info.length > 0) {
            formattedHtml += `
                <div style="margin-bottom: 15px;">
                    <h4 style="color: #2196F3; margin: 0 0 10px 0; font-size: 14px;">ℹ️ Info Messages (${info.length}):</h4>
                    <div style="background: #0a0a1a; padding: 10px; border-radius: 4px; border-left: 3px solid #2196F3;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.6;">
                            ${info.map(i => `<li style="margin-bottom: 5px; color: #64b5f6;">${typeof escapeHtml === 'function' ? escapeHtml(String(i)) : String(i)}</li>`).join('')}
                        </ul>
                    </div>
                </div>`;
        }
        
        // Debug section (collapsible)
        if (debug.length > 0) {
            formattedHtml += `
                <details style="margin-bottom: 15px;">
                    <summary style="color: #999; cursor: pointer; font-size: 14px; margin-bottom: 10px;">🔍 Debug Messages (${debug.length}) - Click to expand</summary>
                    <div style="background: #0a0a14; padding: 10px; border-radius: 4px; border-left: 3px solid #666;">
                        <ul style="margin: 0; padding-left: 20px; font-size: 11px; line-height: 1.6; color: #999;">
                            ${debug.map(d => `<li style="margin-bottom: 5px;">${typeof escapeHtml === 'function' ? escapeHtml(String(d)) : String(d)}</li>`).join('')}
                        </ul>
                    </div>
                </details>`;
        }
        
        // Tests Run section (collapsible) - Show ALL tests
        if (testsRun.length > 0) {
            const systemContextTests = testsRun.filter(t => t.includes('SYSTEM_CONTEXT'));
            const databaseTests = testsRun.filter(t => t.includes('DATABASE'));
            const tableTests = testsRun.filter(t => t.includes('[TABLE:') && !t.includes('SYSTEM_CONTEXT'));
            const otherTests = testsRun.filter(t => !t.includes('SYSTEM_CONTEXT') && !t.includes('DATABASE') && !t.includes('[TABLE:'));
            
            formattedHtml += `
                <details open style="margin-top: 15px;">
                    <summary style="color: #4CAF50; cursor: pointer; font-size: 16px; margin-bottom: 10px; font-weight: bold; padding: 10px; background: #0a1a0a; border-radius: 4px;">
                        ✅ All Tests Run (${testsRun.length} total, ${testsPassed.length} passed) - Click to collapse/expand
                        <div style="font-size: 12px; color: #999; margin-top: 5px; font-weight: normal;">
                            System Context: ${systemContextTests.length} | Database: ${databaseTests.length} | Tables: ${tableTests.length} | Other: ${otherTests.length}
                        </div>
                    </summary>
                    <div style="background: #0a1a0a; padding: 15px; border-radius: 4px; border-left: 3px solid #4CAF50; margin-top: 10px; max-height: 600px; overflow-y: auto;">
                        ${systemContextTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #4CAF50; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">📄 System Context Tests (${systemContextTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${systemContextTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                        ${databaseTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #2196F3; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">🗄️ Database Tests (${databaseTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${databaseTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                        ${tableTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #ff9800; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">📋 Table Tests (${tableTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${tableTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                        ${otherTests.length > 0 ? `
                        <div style="margin-bottom: 15px;">
                            <h4 style="color: #999; margin: 0 0 10px 0; font-size: 14px; font-weight: bold;">🔍 Other Tests (${otherTests.length}):</h4>
                            <ul style="margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.8;">
                                ${otherTests.map(test => {
                                    const passed = testsPassed.includes(test);
                                    const color = passed ? '#4CAF50' : '#ff9800';
                                    const icon = passed ? '✅' : '⚠️';
                                    return `<li style="margin-bottom: 5px; color: ${color};"><span style="margin-right: 5px;">${icon}</span>${typeof escapeHtml === 'function' ? escapeHtml(String(test)) : String(test)}</li>`;
                                }).join('')}
                            </ul>
                        </div>
                        ` : ''}
                    </div>
                </details>`;
        }
        
        // Raw JSON (collapsible)
        const resultStr = JSON.stringify(result, null, 2);
        formattedHtml += `
            <details style="margin-top: 15px;">
                <summary style="color: #999; cursor: pointer; font-size: 14px; margin-bottom: 10px;">📋 Raw JSON - Click to expand</summary>
                <pre style="background: #0a0a14; padding: 15px; border-radius: 4px; font-size: 11px; max-height: 300px; overflow: auto; white-space: pre-wrap; word-wrap: break-word; color: #999;">${typeof escapeHtml === 'function' ? escapeHtml(resultStr) : resultStr}</pre>
            </details>`;
        
        const modal = document.createElement('div');
        modal.id = 'validationAllModal';
        modal.style.cssText = 'position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.8); z-index: 10000; display: flex; align-items: center; justify-content: center;';
        
        modal.innerHTML = `
            <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; max-width: 90%; max-height: 90%; overflow: auto; border: 2px solid var(--primary);">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
                    <h3 style="margin: 0; color: var(--primary);">🔍 Validation Results: All Tables</h3>
                    <button id="closeValidationAllModal" style="background: var(--danger); color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer;">Close</button>
                </div>
                ${formattedHtml}
            </div>
        `;
        
        document.body.appendChild(modal);
        console.log('Modal appended to body');
        
        // Close button handler
        const closeBtn = modal.querySelector('#closeValidationAllModal');
        if (closeBtn) {
            closeBtn.onclick = () => {
                console.log('Close button clicked');
                modal.remove();
            };
        } else {
            console.warn('Close button not found in modal');
        }
        
        // Click outside to close
        modal.onclick = (e) => { 
            if (e.target === modal) {
                console.log('Modal background clicked');
                modal.remove();
            }
        };
        
        if (typeof showToast === 'function') showToast('Validation complete', 'success');
        console.log('=== validateAllTables SUCCESS ===');
    } catch (error) {
        console.error('=== validateAllTables ERROR ===');
        console.error('Error details:', error);
        console.error('Error message:', error.message);
        console.error('Error stack:', error.stack);
        if (typeof showToast === 'function') showToast(`Validation error: ${error.message || 'Unknown error'}`, 'error');
    }
};

// Covers: FR-58
async function refreshActivity() {
    try {
        // Get all jobs to calculate proper counts
        const jobsData = await apiRequest('/api/v1/jobs?limit=1000');
        const jobs = jobsData.jobs || [];
        
        // Calculate counts from all jobs
        const total = jobs.length;
        const running = jobs.filter(j => j.status === 'running').length;
        const pending = jobs.filter(j => j.status === 'pending').length;
        const completed = jobs.filter(j => j.status === 'completed').length;
        const failed = jobs.filter(j => j.status === 'failed').length;
        
        // Update DOM elements safely
        // Note: HTML uses statRunning/statPending but we also update activityTotal/activityCompleted/activityFailed
        const elements = {
            'activityTotal': total,
            'statRunning': running,      // HTML uses statRunning, not activityRunning
            'statPending': pending,      // HTML uses statPending, not activityPending
            'activityCompleted': completed,
            'activityFailed': failed
        };
        
        for (const [id, value] of Object.entries(elements)) {
            const el = document.getElementById(id);
            if (el) el.textContent = value;
        }
        
        // Calculate and display period coverage (first and latest job dates)
        if (jobs && jobs.length > 0) {
            // Sort jobs by created_at to find first and latest
            const sortedJobs = [...jobs].sort((a, b) => {
                const dateA = new Date(a.created_at || a.timestamp || 0);
                const dateB = new Date(b.created_at || b.timestamp || 0);
                return dateA - dateB;
            });
            
            const firstJob = sortedJobs[0];
            const latestJob = sortedJobs[sortedJobs.length - 1];
            
            const firstDate = new Date(firstJob.created_at || firstJob.timestamp);
            const latestDate = new Date(latestJob.created_at || latestJob.timestamp);
            
            const firstEl = document.getElementById('activityFirstDate');
            const latestEl = document.getElementById('activityLatestDate');
            
            if (firstEl) firstEl.textContent = firstDate.toLocaleString();
            if (latestEl) latestEl.textContent = latestDate.toLocaleString();
            
            // Update recent jobs list
            updateRecentJobsList(jobs);
            
            // Update timeline chart
            updateActivityTimeline(jobs);
        } else {
            // No jobs - show placeholder
            const firstEl = document.getElementById('activityFirstDate');
            const latestEl = document.getElementById('activityLatestDate');
            if (firstEl) firstEl.textContent = '-';
            if (latestEl) latestEl.textContent = '-';
            
            const recentJobsList = document.getElementById('recentJobsList');
            if (recentJobsList) {
                recentJobsList.innerHTML = '<div style="text-align: center; color: #999; padding: 20px;">No jobs yet</div>';
            }
        }
        
        console.log('✓ Activity refreshed:', {total, running, pending, completed, failed});
    } catch (error) {
        console.error('Error refreshing activity:', error);
        showToast('Error loading activity data', 'error');
    }
}

// ----- Admin Metadata Helpers -----
window.saveMetadataText = async function() {
    try {
        const textarea = document.getElementById('metadataTextArea');
        if (!textarea) {
            if (typeof showToast === 'function') showToast('Metadata editor not available', 'error');
            return;
        }
        const text = textarea.value || '';
        if (typeof showToast === 'function') showToast('Saving metadata...', 'info');
        await apiRequest('/api/v1/admin/metadata/text', {
            method: 'PUT',
            body: JSON.stringify({ metadata_text: text })
        });
        if (typeof showToast === 'function') showToast('Metadata saved', 'success');
        // Refresh context view (metadata may have changed)
        try { await refreshContext(); } catch (e) {}
    } catch (e) {
        console.error('Failed to save metadata text:', e);
        if (typeof showToast === 'function') showToast(`Save failed: ${e.message || e}`, 'error');
    }
};

window.rebuildDatabaseMetadata = async function() {
    try {
        if (typeof showToast === 'function') showToast('Rebuilding database metadata...', 'info');
        await apiRequest('/api/v1/context/rebuild_database_metadata', { method: 'POST' });
        if (typeof showToast === 'function') showToast('Database metadata rebuilt', 'success');
        try { await refreshContext(); } catch (e) {}
    } catch (e) {
        console.error('Failed to rebuild database metadata:', e);
        if (typeof showToast === 'function') showToast(`Rebuild failed: ${e.message || e}`, 'error');
    }
};

window.rebuildSystemContext = async function() {
    try {
        if (typeof showToast === 'function') showToast('Rebuilding system context...', 'info');
        await apiRequest('/api/v1/context/rebuild_system_context', { method: 'POST' });
        if (typeof showToast === 'function') showToast('System context summary rebuilt', 'success');
        try { await refreshContext(); } catch (e) {}
    } catch (e) {
        console.error('Failed to rebuild system context:', e);
        if (typeof showToast === 'function') showToast(`Rebuild failed: ${e.message || e}`, 'error');
    }
};

window.rebuildFullContext = async function() {
    try {
        if (typeof showToast === 'function') showToast('Starting full context rebuild...', 'info');
        await apiRequest('/api/v1/context/update?full_update=true', { method: 'POST' });
        if (typeof showToast === 'function') showToast('Full rebuild triggered', 'success');
        try { await refreshContext(); } catch (e) {}
    } catch (e) {
        console.error('Failed to trigger full rebuild:', e);
        if (typeof showToast === 'function') showToast(`Rebuild failed: ${e.message || e}`, 'error');
    }
};

window.openMetadataRecordEditor = async function(tableName) {
    try {
        if (!tableName) return;
        const safeTableName = String(tableName).replace(/\\/g, '\\\\').replace(/'/g, "\\'");
        if (typeof showToast === 'function') showToast(`Loading metadata record for ${tableName}...`, 'info');
        const data = await apiRequest(`/api/v1/admin/metadata/records/${encodeURIComponent(tableName)}`);
        const record = data?.record || {};

        // Build modal
        const existing = document.getElementById('metadataRecordModal');
        if (existing) existing.remove();

        const modal = document.createElement('div');
        modal.id = 'metadataRecordModal';
        modal.style.cssText = 'position: fixed; inset: 0; background: rgba(0,0,0,0.85); z-index: 10000; display: flex; align-items: center; justify-content: center; padding: 20px;';
        modal.innerHTML = `
            <div style="background: var(--bg-secondary); border: 1px solid var(--border); border-radius: 8px; width: min(900px, 95vw); max-height: 90vh; overflow: auto; padding: 18px;">
                <div style="display:flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 10px;">
                    <h3 style="margin:0; color: var(--primary);">✏️ Metadata Record: <span style="font-family: monospace;">${escapeHtml(tableName)}</span></h3>
                    <div style="display:flex; gap: 8px;">
                        <button class="btn btn-secondary btn-small" onclick="closeMetadataRecordEditor()" style="font-size: 11px; padding: 6px 12px;">✖ Close</button>
                    </div>
                </div>
                <div style="display:grid; gap: 10px;">
                    <div>
                        <div style="color:#999; font-size: 12px; margin-bottom: 6px;">Title</div>
                        <input id="mr_title" type="text" value="${escapeHtml(record.title || '')}" style="width:100%; background:#0a0a14; color:#ddd; border:1px solid #333; border-radius:4px; padding:8px; font-family: monospace; font-size:12px;">
                    </div>
                    <div>
                        <div style="color:#999; font-size: 12px; margin-bottom: 6px;">Description</div>
                        <textarea id="mr_description" style="width:100%; min-height:120px; background:#0a0a14; color:#ddd; border:1px solid #333; border-radius:4px; padding:8px; font-family: monospace; font-size:12px; line-height:1.5;">${escapeHtml(record.description || '')}</textarea>
                    </div>
                    <div>
                        <div style="color:#999; font-size: 12px; margin-bottom: 6px;">Notes (instructions, aliases, ordering, join hints, completeness, multilingual, etc.)</div>
                        <textarea id="mr_notes" style="width:100%; min-height:180px; background:#0a0a14; color:#ddd; border:1px solid #333; border-radius:4px; padding:8px; font-family: monospace; font-size:12px; line-height:1.5;">${escapeHtml(record.notes || '')}</textarea>
                    </div>
                    <div style="display:flex; justify-content:flex-end; gap: 8px; margin-top: 8px;">
                        <button class="btn btn-secondary btn-small" onclick="saveMetadataRecord('${safeTableName}')" style="font-size: 11px; padding: 6px 12px;">💾 Save + Rebuild table</button>
                    </div>
                </div>
            </div>
        `;
        document.body.appendChild(modal);
        if (typeof showToast === 'function') showToast('Metadata record loaded', 'success');
    } catch (e) {
        console.error('Failed to open metadata record editor:', e);
        if (typeof showToast === 'function') showToast(`Not available (admin only): ${e.message || e}`, 'error');
    }
};

window.closeMetadataRecordEditor = function() {
    const modal = document.getElementById('metadataRecordModal');
    if (modal) modal.remove();
};

window.saveMetadataRecord = async function(tableName) {
    try {
        const title = document.getElementById('mr_title')?.value || '';
        const description = document.getElementById('mr_description')?.value || '';
        const notes = document.getElementById('mr_notes')?.value || '';
        if (typeof showToast === 'function') showToast('Saving metadata record...', 'info');
        await apiRequest(`/api/v1/admin/metadata/records/${encodeURIComponent(tableName)}?rebuild=true`, {
            method: 'PUT',
            body: JSON.stringify({ title, description, notes })
        });
        if (typeof showToast === 'function') showToast('Metadata record saved', 'success');
        closeMetadataRecordEditor();
        try { await refreshContext(); } catch (e) {}
    } catch (e) {
        console.error('Failed to save metadata record:', e);
        if (typeof showToast === 'function') showToast(`Save failed: ${e.message || e}`, 'error');
    }
};

function updateRecentJobsList(jobs) {
    const container = document.getElementById('recentJobsList');
    if (!container) {
        console.warn('recentJobsList container not found');
        return;
    }
    
    // Sort by created_at descending, take last 10
    const recentJobs = [...jobs]
        .sort((a, b) => {
            const dateA = new Date(a.created_at || a.timestamp || 0);
            const dateB = new Date(b.created_at || b.timestamp || 0);
            return dateB - dateA;
        })
        .slice(0, 10);
    
    // Separate by status
    const runningJobs = recentJobs.filter(j => j.status === 'running');
    const pendingJobs = recentJobs.filter(j => j.status === 'pending');
    const completedJobs = recentJobs.filter(j => j.status === 'completed').slice(0, 5);
    const failedJobs = recentJobs.filter(j => j.status === 'failed').slice(0, 3);
    
    let html = '';
    
    if (runningJobs.length > 0) {
        html += '<div style="margin-bottom: 15px;"><div style="font-weight: bold; color: var(--warning); margin-bottom: 8px;">🟡 Running Jobs:</div>';
        runningJobs.forEach(job => {
            const date = new Date(job.created_at || job.timestamp);
            html += `<div style="padding: 8px; margin-bottom: 5px; background: #2b1f0d; border-left: 3px solid var(--warning); border-radius: 4px; cursor: pointer;" onclick="viewJobDetails('${job.job_id}')">
                <div style="font-weight: bold; font-size: 13px;">${job.job_id}</div>
                <div style="font-size: 11px; color: #999; margin-top: 4px;">${escapeHtml(job.question || '').substring(0, 60)}${job.question && job.question.length > 60 ? '...' : ''}</div>
                <div style="font-size: 10px; color: #666; margin-top: 4px;">Started: ${date.toLocaleString()}</div>
            </div>`;
        });
        html += '</div>';
    }
    
    if (pendingJobs.length > 0) {
        html += '<div style="margin-bottom: 15px;"><div style="font-weight: bold; color: var(--info); margin-bottom: 8px;">⏳ Pending Jobs:</div>';
        pendingJobs.forEach(job => {
            const date = new Date(job.created_at || job.timestamp);
            html += `<div style="padding: 8px; margin-bottom: 5px; background: #0d1a2b; border-left: 3px solid var(--info); border-radius: 4px; cursor: pointer;" onclick="viewJobDetails('${job.job_id}')">
                <div style="font-weight: bold; font-size: 13px;">${job.job_id}</div>
                <div style="font-size: 11px; color: #999; margin-top: 4px;">${escapeHtml(job.question || '').substring(0, 60)}${job.question && job.question.length > 60 ? '...' : ''}</div>
                <div style="font-size: 10px; color: #666; margin-top: 4px;">Queued: ${date.toLocaleString()}</div>
            </div>`;
        });
        html += '</div>';
    }
    
    if (completedJobs.length > 0) {
        html += '<div style="margin-bottom: 15px;"><div style="font-weight: bold; color: var(--success); margin-bottom: 8px;">✅ Recent Completed:</div>';
        completedJobs.forEach(job => {
            const date = new Date(job.completed_at || job.created_at || job.timestamp);
            html += `<div style="padding: 8px; margin-bottom: 5px; background: #0d2b1a; border-left: 3px solid var(--success); border-radius: 4px; cursor: pointer;" onclick="viewJobDetails('${job.job_id}')">
                <div style="font-weight: bold; font-size: 13px;">${job.job_id}</div>
                <div style="font-size: 11px; color: #999; margin-top: 4px;">${escapeHtml(job.question || '').substring(0, 60)}${job.question && job.question.length > 60 ? '...' : ''}</div>
                <div style="font-size: 10px; color: #666; margin-top: 4px;">Completed: ${date.toLocaleString()}</div>
            </div>`;
        });
        html += '</div>';
    }
    
    if (failedJobs.length > 0) {
        html += '<div style="margin-bottom: 15px;"><div style="font-weight: bold; color: var(--danger); margin-bottom: 8px;">❌ Recent Failed:</div>';
        failedJobs.forEach(job => {
            const date = new Date(job.completed_at || job.created_at || job.timestamp);
            html += `<div style="padding: 8px; margin-bottom: 5px; background: #2b0d0d; border-left: 3px solid var(--danger); border-radius: 4px; cursor: pointer;" onclick="viewJobDetails('${job.job_id}')">
                <div style="font-weight: bold; font-size: 13px;">${job.job_id}</div>
                <div style="font-size: 11px; color: #999; margin-top: 4px;">${escapeHtml(job.question || '').substring(0, 60)}${job.question && job.question.length > 60 ? '...' : ''}</div>
                <div style="font-size: 10px; color: #666; margin-top: 4px;">Failed: ${date.toLocaleString()}</div>
            </div>`;
        });
        html += '</div>';
    }
    
    if (!html) {
        html = '<div style="text-align: center; color: #999; padding: 20px;">No recent jobs</div>';
    }
    
    container.innerHTML = html;
}

function updateActivityTimeline(jobs) {
    const canvas = document.getElementById('activityTimelineChart');
    if (!canvas) {
        console.warn('activityTimelineChart canvas not found');
        return;
    }
    
    // Check if Chart is available
    if (typeof Chart === 'undefined') {
        console.error('Chart.js not loaded - cannot create timeline chart');
        canvas.parentElement.innerHTML = '<div style="color: #f44336; padding: 20px; text-align: center;">Chart.js not loaded. Please refresh the page.</div>';
        return;
    }
    
    // Sort jobs by time
    const sortedJobs = [...jobs].sort((a, b) => {
        const dateA = new Date(a.created_at || a.timestamp || 0);
        const dateB = new Date(b.created_at || b.timestamp || 0);
        return dateA - dateB;
    });
    
    if (sortedJobs.length === 0) {
        if (activityChart) {
            activityChart.destroy();
            activityChart = null;
        }
        return;
    }
    
    // Group jobs by hour
    const hourlyData = {};
    sortedJobs.forEach(job => {
        const date = new Date(job.created_at || job.timestamp);
        const hourKey = date.toISOString().substring(0, 13) + ':00:00';
        if (!hourlyData[hourKey]) {
            hourlyData[hourKey] = { running: 0, completed: 0, failed: 0, pending: 0 };
        }
        hourlyData[hourKey][job.status] = (hourlyData[hourKey][job.status] || 0) + 1;
    });
    
    const labels = Object.keys(hourlyData).sort();
    const runningData = labels.map(l => hourlyData[l].running || 0);
    const completedData = labels.map(l => hourlyData[l].completed || 0);
    const failedData = labels.map(l => hourlyData[l].failed || 0);
    const pendingData = labels.map(l => hourlyData[l].pending || 0);
    
    // Format labels for display
    const formattedLabels = labels.map(l => {
        const date = new Date(l);
        return date.toLocaleString('en-GB', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    });
    
    if (activityChart) {
        activityChart.data.labels = formattedLabels;
        activityChart.data.datasets[0].data = runningData;
        activityChart.data.datasets[1].data = completedData;
        activityChart.data.datasets[2].data = failedData;
        activityChart.data.datasets[3].data = pendingData;
        activityChart.update('none');
    } else {
        const ctx = canvas.getContext('2d');
        activityChart = new Chart(ctx, {
            type: 'line',
            data: {
                labels: formattedLabels,
                datasets: [
                    {
                        label: 'Running',
                        data: runningData,
                        borderColor: '#ff9800',
                        backgroundColor: 'rgba(255, 152, 0, 0.1)',
                        tension: 0.4
                    },
                    {
                        label: 'Completed',
                        data: completedData,
                        borderColor: '#4CAF50',
                        backgroundColor: 'rgba(76, 175, 80, 0.1)',
                        tension: 0.4
                    },
                    {
                        label: 'Failed',
                        data: failedData,
                        borderColor: '#f44336',
                        backgroundColor: 'rgba(244, 67, 54, 0.1)',
                        tension: 0.4
                    },
                    {
                        label: 'Pending',
                        data: pendingData,
                        borderColor: '#2196F3',
                        backgroundColor: 'rgba(33, 150, 243, 0.1)',
                        tension: 0.4
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: true,
                        position: 'top',
                        labels: {
                            color: '#fff',
                            usePointStyle: true
                        }
                    },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            title: function(context) {
                                return context[0].label;
                            },
                            label: function(context) {
                                return context.dataset.label + ': ' + context.parsed.y + ' jobs';
                            }
                        }
                    },
                    zoom: {
                        zoom: {
                            wheel: {
                                enabled: true
                            },
                            pinch: {
                                enabled: true
                            },
                            mode: 'x'
                        },
                        pan: {
                            enabled: true,
                            mode: 'x'
                        }
                    }
                },
                scales: {
                    x: {
                        ticks: {
                            color: '#999',
                            maxRotation: 45,
                            minRotation: 45
                        },
                        grid: {
                            color: '#333'
                        }
                    },
                    y: {
                        beginAtZero: true,
                        ticks: {
                            color: '#999',
                            stepSize: 1
                        },
                        grid: {
                            color: '#333'
                        }
                    }
                },
                interaction: {
                    mode: 'index',
                    intersect: false
                }
            },
            plugins: []
        });
    }
}

// Data Context Panel
// Covers: FR-55
async function refreshContext() {
    const container = document.getElementById('contextContainer');
    if (!container) {
        console.error('contextContainer not found');
        return;
    }
    
    try {
        container.innerHTML = '<div style="padding: 20px; text-align: center; color: #999;">Loading context data...</div>';
        
        const [contextData, configData] = await Promise.all([
            apiRequest('/api/v1/context/full'),
            apiRequest('/api/v1/config')
        ]);

        // Admin-only: attempt to load editable metadata text (file-backed via API server)
        let adminMetadata = null;
        try {
            adminMetadata = await apiRequest('/api/v1/admin/metadata/text');
        } catch (e) {
            adminMetadata = null; // non-admin or endpoint unavailable
        }
        
        if (!contextData) {
            container.innerHTML = '<div style="color: #f44336; padding: 20px;">No context data available</div>';
            return;
        }
        
        let html = '<div style="display: grid; gap: 20px;">';
        
        // System Context (from API) - The LLM-optimized summary
        try {
            const systemContextPayload = await apiRequest('/api/v1/context/system_summary');
            const systemContextText = systemContextPayload?.text || '';
            if (systemContextText) {
                // Store in global for copy/download
                window._systemContextText = systemContextText;

                html += `
                    <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border); border-left: 4px solid var(--success);">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
                            <h3 style="margin: 0; color: var(--success);">🎯 System Context (LLM-Optimized Summary)</h3>
                            <div style="display: flex; gap: 8px;">
                                <button class="btn btn-secondary btn-small" onclick="validateAllTables()" style="font-size: 11px; padding: 6px 12px;">
                                    🔍 Validate
                                </button>
                                <button class="btn btn-secondary btn-small" onclick="copySystemContext()" style="font-size: 11px; padding: 6px 12px;">
                                    📋 Copy
                                </button>
                                <button class="btn btn-secondary btn-small" onclick="downloadSystemContext()" style="font-size: 11px; padding: 6px 12px;">
                                    💾 Download
                                </button>
                            </div>
                        </div>
                        <div style="font-size: 12px; color: #999; margin-bottom: 10px;">
                            This is the refined markdown summary used by the LLM for SQL query generation (generated from context data)
                        </div>
                        <div style="max-height: 400px; overflow-y: auto; font-size: 13px; line-height: 1.6; white-space: pre-wrap; font-family: monospace; background: #0a0a14; padding: 12px; border-radius: 4px;">
${escapeHtml(systemContextText)}
                        </div>
                        <div style="margin-top: 8px; font-size: 12px; color: #999;">
                            Length: ${systemContextText.length.toLocaleString()} characters (~${Math.floor(systemContextText.length / 4).toLocaleString()} tokens)
                        </div>
                    </div>`;
            }
        } catch (error) {
            console.warn('Could not load system context summary:', error);
        }
        
        // Database Section (from context data) - NEW structure with LLM-generated metadata
        if (contextData.database) {
            const database = contextData.database;
            // Store in global for copy/download
            window._databaseOverviewData = JSON.stringify(database, null, 2);
            
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border); border-left: 4px solid var(--primary);">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
                        <h3 style="margin: 0; color: var(--primary);">🗄️ Database Overview (LLM-Generated)</h3>
                        <div style="display: flex; gap: 8px;">
                            <button class="btn btn-secondary btn-small" onclick="validateAllTables()" style="font-size: 11px; padding: 6px 12px;">
                                🔍 Validate
                            </button>
                            <button class="btn btn-secondary btn-small" onclick="copyDatabaseOverview()" style="font-size: 11px; padding: 6px 12px;">
                                📋 Copy
                            </button>
                            <button class="btn btn-secondary btn-small" onclick="downloadDatabaseOverview()" style="font-size: 11px; padding: 6px 12px;">
                                💾 Download
                            </button>
                        </div>
                    </div>
                    <div style="display: grid; gap: 12px;">`;
            
            if (database.scope) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 5px;">Scope:</div>
                        <div style="background: #0a0a14; padding: 12px; border-radius: 4px; font-size: 13px; line-height: 1.6;">
${escapeHtml(database.scope)}
                        </div>
                    </div>`;
            }
            
            if (database.keywords && database.keywords.length > 0) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 5px;">Keywords:</div>
                        <div style="display: flex; flex-wrap: wrap; gap: 8px;">
${database.keywords.map(kw => `<span style="background: var(--primary); color: white; padding: 4px 12px; border-radius: 12px; font-size: 12px;">${escapeHtml(kw)}</span>`).join('')}
                        </div>
                    </div>`;
            }
            
            if (database.themes && database.themes.length > 0) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 5px;">Themes:</div>
                        <div style="background: #0a0a14; padding: 12px; border-radius: 4px;">
                            <ul style="margin: 0; padding-left: 20px; font-size: 13px;">
${database.themes.map(theme => `<li style="margin-bottom: 4px;">${escapeHtml(theme)}</li>`).join('')}
                            </ul>
                        </div>
                    </div>`;
            }
            
            if (database.use_cases && database.use_cases.length > 0) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 5px;">Use Cases:</div>
                        <div style="background: #0a0a14; padding: 12px; border-radius: 4px;">
                            <ul style="margin: 0; padding-left: 20px; font-size: 13px;">
${database.use_cases.map(uc => `<li style="margin-bottom: 4px;">${escapeHtml(uc)}</li>`).join('')}
                            </ul>
                        </div>
                    </div>`;
            }
            
            html += `
                    </div>
                </div>`;
        }
        
        // General Context (from context data) - Overall database description (OLD structure, keep for backwards compat)
        if (contextData.general) {
            const general = contextData.general;
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border); border-left: 4px solid var(--warning);">
                    <h3 style="margin: 0 0 15px 0; color: var(--warning);">📖 General Context</h3>
                    <div style="display: grid; gap: 12px;">`;
            
            if (general.description) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--warning); margin-bottom: 5px;">Description:</div>
                        <div style="background: #0a0a14; padding: 12px; border-radius: 4px; font-size: 13px; line-height: 1.6; white-space: pre-wrap;">
${escapeHtml(general.description)}
                        </div>
                    </div>`;
            }
            
            if (general.scope) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--warning); margin-bottom: 5px;">Scope:</div>
                        <div style="background: #0a0a14; padding: 12px; border-radius: 4px; font-size: 13px;">
${escapeHtml(general.scope)}
                        </div>
                    </div>`;
            }
            
            if (general.scale) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--warning); margin-bottom: 5px;">Scale:</div>
                        <div style="background: #0a0a14; padding: 12px; border-radius: 4px; font-size: 13px;">
${escapeHtml(general.scale)}
                        </div>
                    </div>`;
            }
            
            if (general.keywords && general.keywords.length > 0) {
                html += `
                    <div>
                        <div style="font-weight: bold; color: var(--warning); margin-bottom: 5px;">Keywords:</div>
                        <div style="display: flex; flex-wrap: wrap; gap: 8px;">
${general.keywords.map(kw => `<span style="background: #1a1a2e; padding: 4px 12px; border-radius: 12px; font-size: 12px;">${escapeHtml(kw)}</span>`).join('')}
                        </div>
                    </div>`;
            }
            
            html += `
                    </div>
                </div>`;
        }
        
        // Metadata (read-only for users; editable for admins if configured)
        if (adminMetadata && adminMetadata.success) {
            const metaUri = adminMetadata.metadata_uri || '';
            const metaExists = adminMetadata.metadata_uri_exists ? '✅' : '⚠️';
            const metaText = adminMetadata.metadata_text || '';
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border); border-left: 4px solid var(--info);">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                        <h3 style="margin: 0; color: var(--info);">📝 Metadata (Admin)</h3>
                        <div style="display: flex; gap: 8px;">
                            <button class="btn btn-secondary btn-small" onclick="saveMetadataText()" style="font-size: 11px; padding: 6px 12px;">💾 Save</button>
                            <button class="btn btn-secondary btn-small" onclick="rebuildDatabaseMetadata()" style="font-size: 11px; padding: 6px 12px;">🗄️ Rebuild DB metadata</button>
                            <button class="btn btn-secondary btn-small" onclick="rebuildSystemContext()" style="font-size: 11px; padding: 6px 12px;">🎯 Rebuild system context</button>
                            <button class="btn btn-secondary btn-small" onclick="rebuildFullContext()" style="font-size: 11px; padding: 6px 12px;">♻️ Full rebuild</button>
                        </div>
                    </div>
                    <div style="font-size: 12px; color: #999; margin-bottom: 10px;">
                        Source: ${metaExists} <span style="font-family: monospace;">${escapeHtml(metaUri)}</span>
                    </div>
                    <textarea id="metadataTextArea" style="width: 100%; min-height: 220px; resize: vertical; background: #0a0a14; color: #ddd; border: 1px solid #333; border-radius: 4px; padding: 10px; font-family: monospace; font-size: 12px; line-height: 1.5;">${escapeHtml(metaText)}</textarea>
                    <div style="margin-top: 8px; font-size: 12px; color: #999;">
                        Length: ${metaText.length.toLocaleString()} characters
                    </div>
                </div>`;
        } else if (contextData.metadata_text) {
            // Non-admin view: show a short preview of metadata_text present in context data (if any)
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border); border-left: 4px solid var(--info);">
                    <h3 style="margin: 0 0 15px 0; color: var(--info);">📝 Metadata</h3>
                    <div style="max-height: 200px; overflow-y: auto; font-size: 13px; line-height: 1.6; white-space: pre-wrap; font-family: monospace; background: #0a0a14; padding: 12px; border-radius: 4px;">
${escapeHtml(contextData.metadata_text.substring(0, 2000))}${contextData.metadata_text.length > 2000 ? '...' : ''}
                    </div>
                </div>`;
        }
        
        // Context Summary - Key Metrics
        const tableCount = contextData.table_count || (contextData.tables ? (Array.isArray(contextData.tables) ? contextData.tables.length : Object.keys(contextData.tables).length) : 0);
        const totalColumns = Array.isArray(contextData.tables) ? contextData.tables.reduce((sum, t) => sum + (t.schema?.columns?.length || 0), 0) : 0;
        html += `
            <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border);">
                <h3 style="margin: 0 0 15px 0; color: var(--primary);">📊 Context Summary</h3>
                <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px;">
                    <div style="background: var(--bg-tertiary); padding: 15px; border-radius: 6px; text-align: center;">
                        <div style="font-size: 32px; font-weight: bold; color: var(--primary);">${tableCount}</div>
                        <div style="color: #999; margin-top: 5px;">Tables</div>
                    </div>
                    <div style="background: var(--bg-tertiary); padding: 15px; border-radius: 6px; text-align: center;">
                        <div style="font-size: 32px; font-weight: bold; color: var(--success);">${totalColumns}</div>
                        <div style="color: #999; margin-top: 5px;">Total Columns</div>
                    </div>
                    <div style="background: var(--bg-tertiary); padding: 15px; border-radius: 6px; text-align: center;">
                        <div style="font-size: 18px; font-weight: bold; color: var(--info);">${contextData.version || '1.0'}</div>
                        <div style="color: #999; margin-top: 5px;">Context Version</div>
                    </div>
                    <div style="background: var(--bg-tertiary); padding: 15px; border-radius: 6px; text-align: center;">
                        <div style="font-size: 14px; font-weight: bold; color: var(--warning);">${new Date(contextData.last_updated || contextData.timestamp || Date.now()).toLocaleDateString()}</div>
                        <div style="color: #999; margin-top: 5px;">Last Updated</div>
                    </div>
                </div>
            </div>`;
        
        // Context Settings Card - Only show fields that are actually set and used
        html += `
            <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border);">
                <h3 style="margin: 0 0 15px 0; color: var(--primary);">⚙️ Context Settings</h3>
                <div style="display: grid; grid-template-columns: 200px 1fr; gap: 10px; font-size: 14px;">
                    <div style="color: #999;">Tables Loaded:</div>
                    <div>${tableCount || 'N/A'}</div>
                    
                    <div style="color: #999;">Context Source:</div>
                    <div style="color: var(--success);">✅ Global (from API)</div>
                    
                    <div style="color: #999;">Context Created:</div>
                    <div>${contextData.context_created || contextData.timestamp || 'Unknown'}</div>
                    
                    <div style="color: #999;">Context Version:</div>
                    <div>${contextData.version || '1.0'}</div>
                </div>
            </div>`;
        
        // Full Context Data Card - All 121k in expandable sections
        // Handle both list and object formats for tables
        const tablesList = Array.isArray(contextData.tables) ? contextData.tables : 
                          (contextData.tables && typeof contextData.tables === 'object' ? Object.values(contextData.tables) : []);
        
        // Validation functions are now defined at module level (always available)
        if (tablesList && tablesList.length > 0) {
            const fullContextJson = JSON.stringify(contextData, null, 2);
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border);">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
                        <h3 style="margin: 0; color: var(--primary);">📚 Full Context Data</h3>
                        <div style="display: flex; gap: 10px;">
                            <button class="btn btn-secondary btn-small" onclick="validateAllTables()" style="font-size: 11px; padding: 6px 12px;">
                                🔍 Validate All Tables
                            </button>
                            <button class="btn btn-secondary btn-small" onclick="downloadContextJSON()" style="font-size: 11px; padding: 6px 12px;">
                                💾 Download JSON
                            </button>
                        </div>
                    </div>
                    <div style="margin-bottom: 10px; font-size: 12px; color: #999;">
                        Complete context from global API (${fullContextJson.length.toLocaleString()} characters)
                    </div>`;
            
            // Display each table's context in expandable sections
            // Store table data in a global object to avoid template literal issues
            if (!window._tableContextData) {
                window._tableContextData = {};
            }
            
            for (const tableData of tablesList) {
                const tableName = tableData.name || 'unknown';
                const tableJson = JSON.stringify(tableData, null, 2);
                const tableDisplayName = escapeHtml(tableData.name || tableName);
                // Escape for JavaScript string (not HTML) - handle quotes and backslashes
                const safeTableName = tableName.replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/"/g, '\\"');
                
                // Store table JSON in global object to avoid template literal escaping issues
                window._tableContextData[tableName] = tableJson;
                
                html += `
                    <details style="margin-bottom: 10px; border: 1px solid #333; border-radius: 4px; background: #0d0d1a;">
                        <summary style="cursor: pointer; padding: 12px; font-weight: 500; color: #4CAF50; font-size: 13px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                            <span>📋 ${tableDisplayName} (${tableJson.length.toLocaleString()} chars)</span>
                            <div style="display: flex; gap: 8px; flex-shrink: 0;" onclick="event.stopPropagation();">
                                <button class="btn btn-secondary btn-small" onclick="validateTable('${safeTableName}'); event.stopPropagation();" style="font-size: 10px; padding: 4px 8px;">
                                    🔍 Validate
                                </button>
                                <button class="btn btn-secondary btn-small" onclick="openMetadataRecordEditor('${safeTableName}'); event.stopPropagation();" style="font-size: 10px; padding: 4px 8px;">
                                    ✏️ Metadata
                                </button>
                                <button class="btn btn-secondary btn-small" onclick="copyTableJSONByName('${safeTableName}'); event.stopPropagation();" style="font-size: 10px; padding: 4px 8px;">
                                    📋 Copy
                                </button>
                                <button class="btn btn-secondary btn-small" onclick="downloadTableJSONByName('${safeTableName}'); event.stopPropagation();" style="font-size: 10px; padding: 4px 8px;">
                                    💾 Download
                                </button>
                            </div>
                        </summary>
                        <div style="padding: 15px; max-height: 400px; overflow-y: auto; background: #0a0a14; border-top: 1px solid #333;">
                            <pre style="margin: 0; font-size: 10px; line-height: 1.4; white-space: pre-wrap; word-wrap: break-word; font-family: monospace;">${escapeHtml(tableJson)}</pre>
                        </div>
                    </details>`;
            }
            
            html += `</div>`;
        }
        
        html += '</div>';
        container.innerHTML = html;
        
        // Add helper functions for context operations (always define/update them)
        window.downloadContextJSON = function() {
            const contextJson = window._lastContextData || contextData;
            const jsonStr = JSON.stringify(contextJson, null, 2);
            const blob = new Blob([jsonStr], { type: 'application/json' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'context_data.json';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
            showToast('Context JSON downloaded', 'success');
        };
        
        window.copyTableJSONByName = function(tableName) {
            console.log('copyTableJSONByName called with:', tableName);
            console.log('Available tables:', Object.keys(window._tableContextData || {}));
            const jsonStr = window._tableContextData?.[tableName];
            if (jsonStr) {
                copyResultToClipboard(jsonStr);
                showToast(`Table ${tableName} JSON copied to clipboard`, 'success');
            } else {
                console.error(`Table ${tableName} not found in _tableContextData`);
                showToast(`Table ${tableName} data not found. Available: ${Object.keys(window._tableContextData || {}).join(', ')}`, 'error');
            }
        };
        
        window.downloadTableJSONByName = function(tableName) {
            console.log('downloadTableJSONByName called with:', tableName);
            console.log('Available tables:', Object.keys(window._tableContextData || {}));
            const jsonStr = window._tableContextData?.[tableName];
            if (jsonStr) {
                const blob = new Blob([jsonStr], { type: 'application/json' });
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `${tableName}_context_data.json`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                window.URL.revokeObjectURL(url);
                showToast(`Table ${tableName} JSON downloaded`, 'success');
            } else {
                console.error(`Table ${tableName} not found in _tableContextData`);
                showToast(`Table ${tableName} data not found. Available: ${Object.keys(window._tableContextData || {}).join(', ')}`, 'error');
            }
        };
        
        // System Context helper functions
        window.copySystemContext = function() {
            if (!window._systemContextText) {
                if (typeof showToast === 'function') showToast('System context not available', 'error');
                return;
            }
            if (typeof copyResultToClipboard === 'function') {
                copyResultToClipboard(window._systemContextText);
                if (typeof showToast === 'function') showToast('System context copied to clipboard', 'success');
            } else {
                navigator.clipboard.writeText(window._systemContextText).then(() => {
                    if (typeof showToast === 'function') showToast('System context copied to clipboard', 'success');
                }).catch(err => {
                    console.error('Failed to copy:', err);
                    if (typeof showToast === 'function') showToast('Failed to copy', 'error');
                });
            }
        };
        
        window.downloadSystemContext = function() {
            if (!window._systemContextText) {
                if (typeof showToast === 'function') showToast('System context not available', 'error');
                return;
            }
            const blob = new Blob([window._systemContextText], { type: 'text/markdown' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'system_context_summary.md';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
            if (typeof showToast === 'function') showToast('System context downloaded', 'success');
        };
        
        // Database Overview helper functions
        window.copyDatabaseOverview = function() {
            if (!window._databaseOverviewData) {
                if (typeof showToast === 'function') showToast('Database overview not available', 'error');
                return;
            }
            if (typeof copyResultToClipboard === 'function') {
                copyResultToClipboard(window._databaseOverviewData);
                if (typeof showToast === 'function') showToast('Database overview copied to clipboard', 'success');
            } else {
                navigator.clipboard.writeText(window._databaseOverviewData).then(() => {
                    if (typeof showToast === 'function') showToast('Database overview copied to clipboard', 'success');
                }).catch(err => {
                    console.error('Failed to copy:', err);
                    if (typeof showToast === 'function') showToast('Failed to copy', 'error');
                });
            }
        };
        
        window.downloadDatabaseOverview = function() {
            if (!window._databaseOverviewData) {
                if (typeof showToast === 'function') showToast('Database overview not available', 'error');
                return;
            }
            const blob = new Blob([window._databaseOverviewData], { type: 'application/json' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'database_overview.json';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
            if (typeof showToast === 'function') showToast('Database overview downloaded', 'success');
        };
        
        // Validation functions are defined at module level (always available)
        
        html += '</div>';
        container.innerHTML = html;
        
        // Store contextData in closure for helper functions
        if (!window._lastContextData) {
            window._lastContextData = contextData;
        } else {
            window._lastContextData = contextData;
        }
        
        console.log('✓ Context refreshed');
    } catch (error) {
        console.error('Error loading context:', error);
        console.error('Error stack:', error.stack);
        if (container) {
            container.innerHTML = 
                `<div style="color: #f44336; padding: 20px;">
                    <h3>Error Loading Context</h3>
                    <p>${escapeHtml(error.message)}</p>
                    <button onclick="refreshContext()" class="btn btn-small" style="margin-top: 10px;">Retry</button>
                </div>`;
        }
        if (typeof showToast === 'function') {
            showToast('Error loading context data', 'error');
        }
    }
}

// Tables Panel
// Covers: FR-60
async function refreshTables() {
    const container = document.getElementById('tablesContainer');
    if (!container) {
        console.error('tablesContainer not found');
        return;
    }
    
    try {
        container.innerHTML = '<div style="padding: 20px; text-align: center; color: #999;">Loading tables data...</div>';
        
        const [tablesData, configData] = await Promise.all([
            apiRequest('/api/v1/tables'),
            apiRequest('/api/v1/config')
        ]);
        
        if (!tablesData || !tablesData.tables || tablesData.tables.length === 0) {
            container.innerHTML = '<div style="padding: 20px; color: #f44336;">No tables found</div>';
            return;
        }
        
        // Get DB connection info from config
        // Try multiple possible config structures
        let dbHost = 'Not set';
        let dbName = 'Not set';
        let dbUri = 'Not available';
        
        // Try _runtime.database_uri_display first (already masked)
        if (configData?._runtime?.database_uri_display) {
            dbUri = configData._runtime.database_uri_display;
            // Parse URI to extract host and database
            try {
                const uriMatch = dbUri.match(/:\/\/([^:]+):\d+\/([^?]+)/);
                if (uriMatch) {
                    dbHost = uriMatch[1];
                    dbName = uriMatch[2];
                }
            } catch (e) {
                console.warn('Could not parse URI:', e);
            }
        }
        
        // Try db.uri (may be masked)
        if (dbUri === 'Not available' && configData?.db?.uri) {
            const rawUri = configData.db.uri;
            // Check if already masked
            if (rawUri.includes('****')) {
                dbUri = rawUri;
            } else {
                // Mask password
                dbUri = rawUri.replace(/:([^:@]+)@/, ':****@');
            }
            // Parse URI
            try {
                const uriMatch = dbUri.match(/:\/\/([^:]+):\d+\/([^?]+)/);
                if (uriMatch) {
                    dbHost = uriMatch[1];
                    dbName = uriMatch[2];
                }
            } catch (e) {
                console.warn('Could not parse URI:', e);
            }
        }
        
        // Try database.uri (alternative structure)
        if (dbUri === 'Not available' && configData?.database?.uri) {
            const rawUri = configData.database.uri;
            if (rawUri.includes('****')) {
                dbUri = rawUri;
            } else {
                dbUri = rawUri.replace(/:([^:@]+)@/, ':****@');
            }
            try {
                const uriMatch = dbUri.match(/:\/\/([^:]+):\d+\/([^?]+)/);
                if (uriMatch) {
                    dbHost = uriMatch[1];
                    dbName = uriMatch[2];
                }
            } catch (e) {
                console.warn('Could not parse URI:', e);
            }
        }
        
        // Try direct db config values
        if (dbHost === 'Not set' && configData?.db?.host) {
            dbHost = configData.db.host;
        }
        if (dbName === 'Not set' && configData?.db?.database) {
            dbName = configData.db.database;
        }
        if (dbHost === 'Not set' && configData?.database?.host) {
            dbHost = configData.database.host;
        }
        if (dbName === 'Not set' && configData?.database?.database) {
            dbName = configData.database.database;
        }
        
        // Get context data for insights
        let contextData = null;
        try {
            contextData = await apiRequest('/api/v1/context/full');
        } catch (e) {
            console.warn('Could not load context for insights:', e);
        }
        
        let html = '<div style="padding: 20px;">';
        
        // DB Connection Card
        html += `
            <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; margin-bottom: 20px; border: 1px solid var(--border);">
                <div style="font-weight: bold; margin-bottom: 8px; color: var(--primary);">📊 Database Connection</div>
                <div style="display: grid; grid-template-columns: 120px 1fr; gap: 8px; font-size: 13px;">
                    <div style="color: #999;">Host:</div>
                    <div>${dbHost}</div>
                    <div style="color: #999;">Database:</div>
                    <div>${dbName}</div>
                    <div style="color: #999;">URI:</div>
                    <code style="font-size: 11px; color: #4CAF50; word-break: break-all;">${dbUri}</code>
                </div>
            </div>`;
        
        // Tables Grid
        html += '<div style="display: grid; gap: 15px;">';
        
        tablesData.tables.forEach(table => {
            // Get context insights for this table - handle both list and object formats
            let tableContext = null;
            if (contextData && contextData.tables) {
                if (Array.isArray(contextData.tables)) {
                    // Find table by name in list
                    tableContext = contextData.tables.find(t => t.name === table.name);
                } else if (typeof contextData.tables === 'object') {
                    // Object format - lookup by name
                    tableContext = contextData.tables[table.name];
                }
            }
            
            let insightsHtml = '';
            
            if (tableContext) {
                const insights = [];
                
                // Zero handling info (table-level)
                if (tableContext.zero_as_missing !== undefined) {
                    insights.push(`Zero handling: ${tableContext.zero_as_missing ? 'Zeros treated as missing' : 'Zeros are valid values'}`);
                }
                
                // Temporal columns (from schema or table-level)
                const temporalCols = tableContext.temporal_columns || 
                                   (tableContext.schema && tableContext.schema.temporal_keys) ||
                                   [];
                if (temporalCols.length > 0) {
                    insights.push(`Temporal columns: ${temporalCols.join(', ')}`);
                }
                
                // Column ranges and zero handling from column metadata
                if (tableContext.schema && tableContext.schema.columns) {
                    const ranges = [];
                    const zeroHandling = [];
                    
                    // Handle both list and object column formats
                    let columns = [];
                    if (Array.isArray(tableContext.schema.columns)) {
                        columns = tableContext.schema.columns.map(col => 
                            typeof col === 'string' ? {name: col} : col
                        );
                    } else if (typeof tableContext.schema.columns === 'object') {
                        // Object format: {columnName: {metadata}}
                        columns = Object.entries(tableContext.schema.columns).map(([name, data]) => ({
                            name: name,
                            ...(typeof data === 'object' ? data : {})
                        }));
                    }
                    
                    for (const col of columns) {
                        const colName = col.name || 'unknown';
                        const colData = col;
                        
                        // Value ranges (from deep_analysis.value_range or direct metadata)
                        const valueRange = colData.deep_analysis?.value_range || 
                                         (colData.min_value !== undefined || colData.max_value !== undefined ? {
                                             min: colData.min_value,
                                             max: colData.max_value
                                         } : null);
                        
                        if (valueRange && (valueRange.min !== undefined || valueRange.max !== undefined)) {
                            const range = [];
                            if (valueRange.min !== undefined) range.push(`min: ${valueRange.min}`);
                            if (valueRange.max !== undefined) range.push(`max: ${valueRange.max}`);
                            if (range.length > 0) {
                                ranges.push(`${colName} (${range.join(', ')})`);
                            }
                        }
                        
                        // Zero handling per column (from column_metadata or deep_analysis)
                        const zeroAsMissing = colData.zero_as_missing !== undefined ? colData.zero_as_missing :
                                             colData.deep_analysis?.zero_as_missing;
                        if (zeroAsMissing !== undefined) {
                            zeroHandling.push(`${colName}: ${zeroAsMissing ? 'zeros=missing' : 'zeros=valid'}`);
                        }
                    }
                    
                    if (ranges.length > 0) {
                        insights.push(`Value ranges: ${ranges.slice(0, 3).join('; ')}${ranges.length > 3 ? '...' : ''}`);
                    }
                    
                    if (zeroHandling.length > 0) {
                        insights.push(`Column zero handling: ${zeroHandling.slice(0, 3).join(', ')}${zeroHandling.length > 3 ? '...' : ''}`);
                    }
                }
                
                // Zero counts (from sample_analysis)
                if (tableContext.sample_analysis && tableContext.sample_analysis.zero_counts) {
                    const zeroCols = Object.entries(tableContext.sample_analysis.zero_counts)
                        .filter(([_, count]) => count > 0)
                        .map(([col, count]) => `${col}: ${count}`)
                        .slice(0, 3);
                    if (zeroCols.length > 0) {
                        insights.push(`Zero value counts: ${zeroCols.join(', ')}`);
                    }
                }
                
                // Row count
                if (tableContext.row_count !== undefined) {
                    insights.push(`Row count: ${tableContext.row_count.toLocaleString()}`);
                }
                
                if (insights.length > 0) {
                    insightsHtml = `
                        <div style="margin-top: 10px; padding: 10px; background: #0d1a2b; border-left: 3px solid var(--info); border-radius: 4px;">
                            <div style="font-weight: bold; color: var(--info); margin-bottom: 5px; font-size: 12px;">📊 Context Insights:</div>
                            <ul style="margin: 0; padding-left: 20px; font-size: 11px; color: #ccc;">
                                ${insights.map(i => `<li style="margin: 3px 0;">${escapeHtml(i)}</li>`).join('')}
                            </ul>
                        </div>`;
                }
            }
            
            html += `
                <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border: 1px solid var(--border);">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
                        <h4 style="margin: 0; color: var(--primary);">📋 ${table.name}</h4>
                        <div style="font-size: 12px; color: #999;">
                            ${table.record_count !== null && table.record_count !== undefined ? table.record_count.toLocaleString() : '?'} records | ${table.field_count || 0} fields
                        </div>
                    </div>
                    ${insightsHtml}
                    ${table.fields && table.fields.length > 0 ? `
                        <details style="margin-top: 10px;">
                            <summary style="cursor: pointer; color: #2196F3; font-size: 13px;">▶ Show Fields (${table.fields.length})</summary>
                            <div style="margin-top: 10px; max-height: 250px; overflow-y: auto; background: #0a0a14; padding: 10px; border-radius: 4px;">
                                <table style="width: 100%; font-size: 11px; border-collapse: collapse;">
                                    <thead>
                                        <tr style="background: #1a1a2e; position: sticky; top: 0;">
                                            <th style="padding: 6px; text-align: left; border-bottom: 2px solid #333;">Field</th>
                                            <th style="padding: 6px; text-align: left; border-bottom: 2px solid #333;">Type</th>
                                            <th style="padding: 6px; text-align: center; border-bottom: 2px solid #333;">Nullable</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        ${table.fields.map(f => {
                                            // Store field data for popup
                                            const fieldDataKey = `field_${table.name}_${f.name}`;
                                            
                                            // Extract field context - handle both object and array formats
                                            let fieldContext = null;
                                            if (tableContext?.schema?.columns) {
                                                if (typeof tableContext.schema.columns === 'object' && !Array.isArray(tableContext.schema.columns)) {
                                                    // Object format: {fieldName: {metadata}}
                                                    fieldContext = tableContext.schema.columns[f.name] || null;
                                                } else if (Array.isArray(tableContext.schema.columns)) {
                                                    // Array format: [{name: 'field', ...}, ...]
                                                    fieldContext = tableContext.schema.columns.find(c => {
                                                        const colName = typeof c === 'string' ? c : (c.name || c);
                                                        return colName === f.name;
                                                    });
                                                    // If found as string, convert to object
                                                    if (typeof fieldContext === 'string') {
                                                        fieldContext = { name: fieldContext, type: f.type };
                                                    }
                                                }
                                            }
                                            
                                            // Get sample_analysis data for this field
                                            const sampleAnalysis = tableContext?.sample_analysis || {};
                                            const columnStats = sampleAnalysis.column_stats?.[f.name] || {};
                                            const zeroCounts = sampleAnalysis.zero_counts?.[f.name] || null;
                                            
                                            // Find relationships that use this field
                                            const fieldRelationships = [];
                                            if (tableContext?.relationships) {
                                                tableContext.relationships.forEach(rel => {
                                                    if (rel.on && Array.isArray(rel.on)) {
                                                        rel.on.forEach(join => {
                                                            if (join.left === f.name || join.right === f.name) {
                                                                fieldRelationships.push({
                                                                    table: rel.table,
                                                                    join: join,
                                                                    note: rel.note
                                                                });
                                                            }
                                                        });
                                                    }
                                                });
                                            }
                                            
                                            // Store field data globally for popup with ALL available information
                                            window[fieldDataKey] = {
                                                field: f,
                                                tableName: table.name,
                                                context: fieldContext,
                                                relationships: fieldRelationships,
                                                tableContext: tableContext,
                                                contextData: contextData, // Store full context for common_fields lookup
                                                sampleAnalysis: sampleAnalysis,
                                                columnStats: columnStats,
                                                zeroCounts: zeroCounts
                                            };
                                            
                                            return `
                                                <tr style="border-bottom: 1px solid #222; cursor: pointer;" 
                                                    onclick="showFieldDetails('${fieldDataKey}')"
                                                    onmouseover="this.style.background='#1a1a2e'" 
                                                    onmouseout="this.style.background='transparent'">
                                                    <td style="padding: 6px; font-weight: 500; color: #2196F3;">${f.name}</td>
                                                    <td style="padding: 6px; color: #4CAF50; font-family: monospace;">${f.type}</td>
                                                    <td style="padding: 6px; text-align: center;">${f.nullable ? '✓' : '✗'}</td>
                                                </tr>
                                            `;
                                        }).join('')}
                                    </tbody>
                                </table>
                            </div>
                        </details>
                    ` : '<div style="font-size: 12px; color: #999; margin-top: 10px;">No field information available</div>'}
                </div>`;
        });
        
        html += '</div></div>';
        container.innerHTML = html;
        console.log('✓ Tables refreshed:', tablesData.tables.length, 'tables');
    } catch (error) {
        console.error('Error loading tables:', error);
        console.error('Error stack:', error.stack);
        if (container) {
            container.innerHTML = 
                `<div style="color: #f44336; padding: 20px;">
                    <h3>Error Loading Tables</h3>
                    <p>${escapeHtml(error.message)}</p>
                    <button onclick="refreshTables()" class="btn btn-small" style="margin-top: 10px;">Retry</button>
                </div>`;
        }
        if (typeof showToast === 'function') {
            showToast('Error loading tables data', 'error');
        }
    }
}

// Field details popup function
window.showFieldDetails = function(fieldDataKey) {
    const fieldData = window[fieldDataKey];
    if (!fieldData) {
        console.error('Field data not found:', fieldDataKey);
        return;
    }
    
    const { field, tableName, context, relationships, tableContext, contextData, sampleAnalysis, columnStats, zeroCounts } = fieldData;
    
    console.log('Field data for popup:', {
        field: field.name,
        hasContext: !!context,
        contextKeys: context ? Object.keys(context) : [],
        hasDeepAnalysis: !!(context?.deep_analysis),
        hasColumnStats: !!columnStats,
        zeroCounts: zeroCounts
    });
    
    // Build popup content
    let html = `
        <div style="max-width: 800px; max-height: 90vh; overflow-y: auto; padding: 20px;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; border-bottom: 2px solid var(--primary); padding-bottom: 10px;">
                <h2 style="margin: 0; color: var(--primary);">📋 Field: ${escapeHtml(field.name)}</h2>
                <button onclick="this.closest('.modal-overlay').remove()" style="background: #f44336; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; font-size: 14px;">✕ Close</button>
            </div>
            
            <div style="display: grid; gap: 20px;">
                <!-- Basic Information -->
                <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--primary);">
                    <h3 style="margin: 0 0 10px 0; color: var(--primary); font-size: 16px;">📊 Basic Information</h3>
                    <div style="display: grid; grid-template-columns: 150px 1fr; gap: 8px; font-size: 13px;">
                        <div style="color: #999;">Table:</div>
                        <div style="font-weight: 500;">${escapeHtml(tableName)}</div>
                        <div style="color: #999;">Field Name:</div>
                        <div style="font-weight: 500; font-family: monospace; color: var(--primary);">${escapeHtml(field.name)}</div>
                        <div style="color: #999;">Type:</div>
                        <div style="font-family: monospace; color: #4CAF50;">${escapeHtml(field.type)}</div>
                        <div style="color: #999;">Nullable:</div>
                        <div>${field.nullable ? '<span style="color: #4CAF50;">✓ Yes</span>' : '<span style="color: #f44336;">✗ No</span>'}</div>
                    </div>
                </div>`;
    
    // Context Information - Show ALL available field information
    const deepAnalysis = context?.deep_analysis || {};
    const llmInterpretation = deepAnalysis.llm_interpretation || {};
    // sampleAnalysis is already destructured from fieldData on line 1780, provide fallback if needed
    const fieldSampleAnalysis = sampleAnalysis || tableContext?.sample_analysis || {};
    const columnValueExamples = fieldSampleAnalysis?.column_value_examples?.[field.name] || [];
    const columnValueRanges = fieldSampleAnalysis?.column_value_ranges?.[field.name] || null;
    const columnDistinctExamples = fieldSampleAnalysis?.column_distinct_examples?.[field.name] || [];
    const columnDistinctCount = fieldSampleAnalysis?.column_distinct_count?.[field.name];
    
    // Get zero_as_missing from top level or deep_analysis
    const zeroAsMissingTop = context?.zero_as_missing;
    const zeroAsMissingDeep = deepAnalysis.zero_as_missing;
    const zeroAsMissing = zeroAsMissingTop !== undefined ? zeroAsMissingTop : zeroAsMissingDeep;
    
    const hasContext = context || deepAnalysis || columnStats || zeroCounts !== null || sampleAnalysis;
    
    if (hasContext) {
        html += `
                <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--info);">
                    <h3 style="margin: 0 0 10px 0; color: var(--info); font-size: 16px;">📚 Field Context Information</h3>
                    <div style="display: grid; gap: 10px; font-size: 13px;">`;
        
        // Field Analysis Status
        if (deepAnalysis.analyzed !== undefined) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">Analysis Status:</div>
                            <div style="color: ${deepAnalysis.analyzed ? '#4CAF50' : '#ff9800'};">
                                ${deepAnalysis.analyzed ? '✓ Field has been analyzed' : '⚠️ Field not analyzed'}
                            </div>
                        </div>`;
        }
        
        // Field type (detailed)
        const fieldType = deepAnalysis.field_type || context?.type || field.type;
        if (fieldType && fieldType !== field.type) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">Detailed Type:</div>
                            <div style="font-family: monospace; color: #4CAF50;">${escapeHtml(String(fieldType))}</div>
                        </div>`;
        }
        
        // Table Row Count
        if (deepAnalysis.table_row_count !== undefined) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">Table Row Count:</div>
                            <div style="color: #2196F3;">${deepAnalysis.table_row_count.toLocaleString()} rows</div>
                        </div>`;
        }
        
        // Value Range (from deep_analysis, columnStats, or sample_analysis)
        const valueRange = deepAnalysis.value_range || columnStats.value_range || 
                          (columnValueRanges ? {
                              min: columnValueRanges.min,
                              max: columnValueRanges.max
                          } : null) ||
                          (columnStats.min_value !== undefined || columnStats.max_value !== undefined ? {
                              min: columnStats.min_value,
                              max: columnStats.max_value,
                              avg: columnStats.avg_value
                          } : null);
        
        if (valueRange) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">📊 Value Range:</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px;">
                                ${valueRange.min !== undefined && valueRange.min !== null ? `<div>Min: <span style="color: #4CAF50; font-weight: bold;">${escapeHtml(String(valueRange.min))}</span></div>` : ''}
                                ${valueRange.max !== undefined && valueRange.max !== null ? `<div>Max: <span style="color: #4CAF50; font-weight: bold;">${escapeHtml(String(valueRange.max))}</span></div>` : ''}
                                ${valueRange.avg !== undefined && valueRange.avg !== null ? `<div>Avg: <span style="color: #2196F3; font-weight: bold;">${typeof valueRange.avg === 'number' ? valueRange.avg.toFixed(2) : escapeHtml(String(valueRange.avg))}</span></div>` : ''}
                            </div>
                        </div>`;
        }
        
        // Zero Handling Information (comprehensive) - Check all sources
        const zeroCount = zeroCounts !== null ? zeroCounts : deepAnalysis.zero_count;
        const zeroPercentage = deepAnalysis.zero_percentage;
        const zeroConfidence = context?.zero_as_missing_confidence !== undefined ? context.zero_as_missing_confidence : 
                              (deepAnalysis.zero_as_missing_confidence !== undefined ? deepAnalysis.zero_as_missing_confidence : null);
        const zeroSource = context?.zero_as_missing_source || deepAnalysis.zero_as_missing_source;
        const zeroReason = context?.zero_as_missing_reason || deepAnalysis.zero_as_missing_reason;
        const zeroValidity = llmInterpretation.zero_validity;
        const zeroValidityConfidence = llmInterpretation.zero_validity_confidence;
        const zeroValidityReason = llmInterpretation.zero_validity_reason;
        
        if (zeroAsMissing !== null || zeroAsMissing !== undefined || zeroCount !== null || zeroCount !== undefined || zeroValidity) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">🔢 Zero Handling:</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px;">
                                ${zeroAsMissing !== null && zeroAsMissing !== undefined ? `
                                    <div style="margin-bottom: 5px;">
                                        <span style="color: ${zeroAsMissing ? '#ff9800' : '#4CAF50'}; font-weight: bold;">
                                            ${zeroAsMissing ? '⚠️ Zeros treated as missing values' : '✓ Zeros are valid values'}
                                        </span>
                                        ${zeroConfidence !== null && zeroConfidence !== undefined ? `<span style="color: #999; font-size: 11px; margin-left: 10px;">(confidence: ${(zeroConfidence * 100).toFixed(0)}%)</span>` : ''}
                                    </div>
                                ` : ''}
                                ${zeroValidity ? `
                                    <div style="margin-bottom: 5px;">
                                        <span style="color: ${zeroValidity === 'missing' ? '#ff9800' : '#4CAF50'}; font-weight: bold;">
                                            LLM Zero Validity: ${zeroValidity === 'missing' ? '⚠️ Missing' : '✓ Valid'}
                                        </span>
                                        ${zeroValidityConfidence !== undefined ? `<span style="color: #999; font-size: 11px; margin-left: 10px;">(confidence: ${(zeroValidityConfidence * 100).toFixed(0)}%)</span>` : ''}
                                    </div>
                                ` : ''}
                                ${zeroCount !== null && zeroCount !== undefined ? `
                                    <div>Zero count: <span style="color: #ff9800; font-weight: bold;">${zeroCount.toLocaleString()}</span></div>
                                ` : ''}
                                ${zeroPercentage !== undefined ? `
                                    <div>Zero percentage: <span style="color: #ff9800; font-weight: bold;">${zeroPercentage.toFixed(2)}%</span></div>
                                ` : ''}
                                ${zeroSource ? `
                                    <div style="margin-top: 5px; font-size: 11px; color: #999;">Source: ${escapeHtml(zeroSource)}</div>
                                ` : ''}
                                ${zeroReason ? `
                                    <div style="margin-top: 5px; font-size: 11px; color: #ccc; line-height: 1.4; padding: 5px; background: #1a1a1a; border-radius: 3px;">
                                        <strong>Reason:</strong> ${escapeHtml(zeroReason)}
                                    </div>
                                ` : ''}
                                ${zeroValidityReason && zeroValidityReason !== zeroReason ? `
                                    <div style="margin-top: 5px; font-size: 11px; color: #ccc; line-height: 1.4; padding: 5px; background: #1a1a1a; border-radius: 3px;">
                                        <strong>LLM Validity Reason:</strong> ${escapeHtml(zeroValidityReason)}
                                    </div>
                                ` : ''}
                            </div>
                        </div>`;
        }
        
        // Gaps Information
        const hasGaps = context?.has_gaps || deepAnalysis.has_gaps;
        if (hasGaps !== null && hasGaps !== undefined) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">📉 Data Gaps:</div>
                            <div style="color: ${hasGaps ? '#ff9800' : '#4CAF50'};">
                                ${hasGaps ? `⚠️ Field has gaps: ${escapeHtml(String(hasGaps))}` : '✓ No gaps detected'}
                            </div>
                        </div>`;
        }
        
        // Statistics (from deep_analysis or columnStats)
        const totalCount = deepAnalysis.total_count || columnStats.total_count;
        const nullCount = deepAnalysis.null_count || columnStats.null_count;
        const uniqueCount = deepAnalysis.unique_count || columnStats.unique_count;
        const nullPercentage = deepAnalysis.null_percentage || columnStats.null_percentage;
        const cardinality = deepAnalysis.cardinality;
        
        if (totalCount !== undefined || nullCount !== undefined || uniqueCount !== undefined) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">📈 Statistics:</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px;">
                                ${totalCount !== undefined ? `<div>Total count: <span style="color: #4CAF50;">${totalCount.toLocaleString()}</span></div>` : ''}
                                ${nullCount !== undefined ? `<div>Null count: <span style="color: ${nullCount > 0 ? '#ff9800' : '#4CAF50'};">${nullCount.toLocaleString()}</span></div>` : ''}
                                ${nullPercentage !== undefined ? `<div>Null percentage: <span style="color: ${nullPercentage > 0 ? '#ff9800' : '#4CAF50'};">${nullPercentage.toFixed(2)}%</span></div>` : ''}
                                ${uniqueCount !== undefined ? `<div>Unique values: <span style="color: #2196F3;">${uniqueCount.toLocaleString()}</span></div>` : ''}
                                ${cardinality ? `<div>Cardinality: <span style="color: #2196F3;">${escapeHtml(cardinality)}</span></div>` : ''}
                            </div>
                        </div>`;
        }
        
        // Sample Values (from deep_analysis)
        const sampleValues = deepAnalysis.sample_values || columnStats.sample_values || [];
        if (sampleValues && sampleValues.length > 0) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">🔍 Sample Values (from analysis):</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px; font-family: monospace; font-size: 12px; max-height: 150px; overflow-y: auto;">
                                ${sampleValues.slice(0, 20).map(v => `<span style="margin-right: 8px; color: #4CAF50;">${escapeHtml(String(v))}</span>`).join('')}
                                ${sampleValues.length > 20 ? `<div style="color: #999; margin-top: 5px;">... and ${sampleValues.length - 20} more</div>` : ''}
                            </div>
                        </div>`;
        }
        
        // Column Value Examples (from sample_analysis)
        if (columnValueExamples && columnValueExamples.length > 0) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">📋 Column Value Examples (sample data):</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px; font-family: monospace; font-size: 12px; max-height: 150px; overflow-y: auto;">
                                ${columnValueExamples.slice(0, 20).map(v => `<span style="margin-right: 8px; color: #2196F3;">${escapeHtml(String(v))}</span>`).join('')}
                                ${columnValueExamples.length > 20 ? `<div style="color: #999; margin-top: 5px;">... and ${columnValueExamples.length - 20} more</div>` : ''}
                            </div>
                        </div>`;
        }
        
        // Column Distinct Examples
        if (columnDistinctExamples && columnDistinctExamples.length > 0) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">🔢 Distinct Value Examples:</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px; font-family: monospace; font-size: 12px; max-height: 150px; overflow-y: auto;">
                                ${columnDistinctExamples.slice(0, 20).map(v => `<span style="margin-right: 8px; color: #ff9800;">${escapeHtml(String(v))}</span>`).join('')}
                                ${columnDistinctExamples.length > 20 ? `<div style="color: #999; margin-top: 5px;">... and ${columnDistinctExamples.length - 20} more</div>` : ''}
                            </div>
                        </div>`;
        }
        
        // Column Distinct Count
        if (columnDistinctCount !== undefined && columnDistinctCount !== null) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">🔢 Distinct Value Count:</div>
                            <div style="color: #2196F3; font-weight: bold;">${columnDistinctCount.toLocaleString()} unique values</div>
                        </div>`;
        }
        
        // LLM Interpretation Details (before the JSON widget)
        if (llmInterpretation && Object.keys(llmInterpretation).length > 0) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">🤖 LLM Interpretation Details:</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px;">
                                ${llmInterpretation.data_interpretation ? `
                                    <div style="margin-bottom: 8px;">
                                        <div style="font-weight: bold; color: #2196F3; margin-bottom: 3px;">Data Interpretation:</div>
                                        <div style="color: #fff; line-height: 1.5;">${escapeHtml(llmInterpretation.data_interpretation)}</div>
                                    </div>
                                ` : ''}
                                ${llmInterpretation.field_purpose ? `
                                    <div style="margin-bottom: 8px;">
                                        <div style="font-weight: bold; color: #2196F3; margin-bottom: 3px;">Field Purpose:</div>
                                        <div style="color: #fff; line-height: 1.5;">${escapeHtml(llmInterpretation.field_purpose)}</div>
                                    </div>
                                ` : ''}
                                ${llmInterpretation.data_quality_notes ? `
                                    <div style="margin-bottom: 8px;">
                                        <div style="font-weight: bold; color: #ff9800; margin-bottom: 3px;">Data Quality Notes:</div>
                                        <div style="color: #fff; line-height: 1.5;">${escapeHtml(llmInterpretation.data_quality_notes)}</div>
                                    </div>
                                ` : ''}
                                ${llmInterpretation.possible_joins && Array.isArray(llmInterpretation.possible_joins) && llmInterpretation.possible_joins.length > 0 ? `
                                    <div style="margin-bottom: 8px;">
                                        <div style="font-weight: bold; color: #4CAF50; margin-bottom: 3px;">Possible Joins (from LLM):</div>
                                        <div style="display: grid; gap: 5px;">
                                            ${llmInterpretation.possible_joins.map(join => `
                                                <div style="font-family: monospace; font-size: 11px; color: #4CAF50; padding: 5px; background: #1a1a1a; border-radius: 3px;">
                                                    ${escapeHtml(join.table)}.${escapeHtml(join.field)}
                                                </div>
                                            `).join('')}
                                        </div>
                                    </div>
                                ` : ''}
                            </div>
                        </div>`;
        }
        
        // LLM Analysis Time
        if (deepAnalysis.llm_analysis_time !== undefined) {
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">⏱️ LLM Analysis Time:</div>
                            <div style="color: #999; font-size: 11px;">${deepAnalysis.llm_analysis_time.toFixed(2)} seconds</div>
                        </div>`;
        }
        
        // Field Names Readable (only if it's a proper readable name, not just capitalized field name)
        if (tableContext?.field_names_readable?.[field.name]) {
            const readableName = tableContext.field_names_readable[field.name];
            // Only show if it's different from the field name (not just capitalized)
            if (readableName.toLowerCase().replace(/\s+/g, '_') !== field.name.toLowerCase()) {
                html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">📝 Readable Name:</div>
                            <div style="color: #fff;">${escapeHtml(readableName)}</div>
                        </div>`;
            }
        }
        
        // Field Translations (only show if they exist and are meaningful)
        if (tableContext?.field_translations?.[field.name] && 
            typeof tableContext.field_translations[field.name] === 'object') {
            const translations = tableContext.field_translations[field.name];
            const translationEntries = Object.entries(translations).filter(([lang, trans]) => 
                trans && String(trans).trim() && trans !== field.name
            );
            if (translationEntries.length > 0) {
                html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">🌐 Translations:</div>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px;">
                                ${translationEntries.map(([lang, trans]) => 
                                    `<div style="margin-bottom: 3px;"><strong style="color: #2196F3;">${escapeHtml(lang)}:</strong> <span style="color: #fff;">${escapeHtml(String(trans))}</span></div>`
                                ).join('')}
                            </div>
                        </div>`;
            }
        }
        
        // LLM Interpretation (if available) - Use JSON widget
        let jsonWidgetId = null;
        if (deepAnalysis.llm_interpretation) {
            // Create a unique ID for this JSON widget
            jsonWidgetId = `llm_interpretation_${tableName}_${field.name}`;
            
            html += `
                        <div>
                            <div style="font-weight: bold; color: #999; margin-bottom: 5px;">🤖 LLM Interpretation:</div>
                            <div id="${jsonWidgetId}" style="margin-top: 10px;"></div>
                        </div>`;
        }
        
        // Full context JSON (collapsible) - Show ALL field context data
        const allFieldData = {
            basic: context,
            deep_analysis: deepAnalysis,
            column_stats: columnStats,
            zero_counts: zeroCounts,
            sample_analysis: sampleAnalysis
        };
        
        html += `
                        <details style="margin-top: 10px;">
                            <summary style="cursor: pointer; color: #999; font-size: 12px;">🔍 Show Full Field Context JSON</summary>
                            <div style="background: #0a0a14; padding: 10px; border-radius: 4px; margin-top: 5px; font-family: monospace; font-size: 11px; max-height: 400px; overflow-y: auto;">
                                <pre style="margin: 0; white-space: pre-wrap; word-wrap: break-word;">${escapeHtml(JSON.stringify(allFieldData, null, 2))}</pre>
                            </div>
                        </details>`;
        
        html += `
                    </div>
                </div>`;
    } else {
        html += `
                <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid #666;">
                    <h3 style="margin: 0 0 10px 0; color: #999; font-size: 16px;">📚 Field Context Information</h3>
                    <div style="color: #999; font-size: 13px;">No additional context information available for this field.</div>
                </div>`;
    }
    
    // Join/Relationship Information
    if (relationships && relationships.length > 0) {
        html += `
                <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--success);">
                    <h3 style="margin: 0 0 10px 0; color: var(--success); font-size: 16px;">🔗 Join Information</h3>
                    <div style="display: grid; gap: 10px; font-size: 13px;">`;
        
        relationships.forEach((rel, idx) => {
            html += `
                        <div style="background: #0a0a14; padding: 12px; border-radius: 4px; border-left: 3px solid var(--success);">
                            <div style="font-weight: bold; color: var(--success); margin-bottom: 5px;">
                                Join ${idx + 1}: ${escapeHtml(tableName)} ↔ ${escapeHtml(rel.table)}
                            </div>
                            <div style="font-family: monospace; font-size: 12px; color: #4CAF50; margin-bottom: 5px;">
                                ${escapeHtml(tableName)}.${escapeHtml(rel.join.left)} = ${escapeHtml(rel.table)}.${escapeHtml(rel.join.right)}
                            </div>
                            ${rel.note ? `<div style="color: #ff9800; font-size: 11px; margin-top: 5px;">⚠️ ${escapeHtml(rel.note)}</div>` : ''}
                        </div>`;
        });
        
        html += `
                    </div>
                </div>`;
    } else {
        html += `
                <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid #666;">
                    <h3 style="margin: 0 0 10px 0; color: #999; font-size: 16px;">🔗 Join Information</h3>
                    <div style="color: #999; font-size: 13px;">No join relationships found for this field.</div>
                </div>`;
    }
    
    // Common fields (database-level) - try to get from cached context
    if (contextData?.database?.common_fields?.[field.name]) {
        const commonField = contextData.database.common_fields[field.name];
        html += `
                <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--warning);">
                    <h3 style="margin: 0 0 10px 0; color: var(--warning); font-size: 16px;">🌐 Database-Level Common Field</h3>
                    <div style="font-size: 13px;">
                        <div style="margin-bottom: 5px;">This field is a common join key used across multiple tables:</div>
                        <div style="background: #0a0a14; padding: 10px; border-radius: 4px; font-family: monospace; font-size: 12px;">
                            ${escapeHtml(JSON.stringify(commonField, null, 2))}
                        </div>
                    </div>
                </div>`;
    }
    
    html += `
            </div>
        </div>`;
    
    // Create and show modal
    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.style.cssText = 'position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.85); z-index: 10000; display: flex; align-items: center; justify-content: center; padding: 20px;';
    modal.innerHTML = `
        <div style="background: var(--bg-primary); border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.5); max-width: 900px; width: 100%; max-height: 90vh; overflow: hidden; display: flex; flex-direction: column;">
            ${html}
        </div>
    `;
    
    // Close on click outside
    modal.addEventListener('click', (e) => {
        if (e.target === modal) {
            modal.remove();
        }
    });
    
    // Close on Escape key
    const closeHandler = (e) => {
        if (e.key === 'Escape') {
            modal.remove();
            document.removeEventListener('keydown', closeHandler);
        }
    };
    document.addEventListener('keydown', closeHandler);
    
    document.body.appendChild(modal);
    
    // Render JSON widget for LLM interpretation after modal is in DOM
    if (deepAnalysis.llm_interpretation && typeof createJSONWidget === 'function' && jsonWidgetId) {
        const widgetContainer = document.getElementById(jsonWidgetId);
        if (widgetContainer) {
            try {
                const llmInterpretationJson = JSON.stringify(deepAnalysis.llm_interpretation, null, 2);
                const llmInterpretationObj = deepAnalysis.llm_interpretation;
                const jsonWidget = createJSONWidget(llmInterpretationObj, llmInterpretationJson, 1);
                // Update the title to be more specific
                const titleElement = jsonWidget.querySelector('span');
                if (titleElement) {
                    titleElement.textContent = '🤖 LLM Interpretation JSON';
                }
                widgetContainer.appendChild(jsonWidget);
            } catch (e) {
                console.error('Error creating JSON widget for LLM interpretation:', e);
                // Fallback to plain JSON display
                const llmInterpretationJson = JSON.stringify(deepAnalysis.llm_interpretation, null, 2);
                widgetContainer.innerHTML = `
                    <div style="background: #0a0a14; padding: 10px; border-radius: 4px; font-family: monospace; font-size: 11px; max-height: 300px; overflow-y: auto;">
                        <pre style="margin: 0; white-space: pre-wrap; word-wrap: break-word;">${escapeHtml(llmInterpretationJson)}</pre>
                    </div>`;
            }
        }
    }
};

// Configuration Panel
// Helper function to convert config key path to environment variable name
function configKeyToEnvVar(category, key, subKey = null) {
    // Convert category and key to CLOUD_DOG__ format
    // Examples:
    //   category='Database', key='uri' -> CLOUD_DOG__DATABASE__URI
    //   category='LLM', key='model' -> CLOUD_DOG__LLM__MODEL
    //   category='Database', key='metadata', subKey='metadata_table' -> CLOUD_DOG__DATABASE__METADATA_TABLE
    //   category='Agent', key='agent', subKey='json_sql_generation_prompt' -> CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT
    
    const categoryMap = {
        'Application': 'APP',
        'MCP Server': 'MCP_SERVER',
        'A2A Server': 'A2A_SERVER',
        'API Server': 'API_SERVER',
        'Web Server': 'WEB_SERVER',
        'Database': 'DATABASE',
        'LLM': 'LLM',
        'Agent': 'AGENT',
        'Context Generation': 'CONTEXT',
        'Query': 'QUERY',
        'Learning': 'LEARNING',
        'Logging': 'LOG'
    };
    
    const envCategory = categoryMap[category] || category.toUpperCase().replace(/\s+/g, '_');
    
    // Build the key path
    let keyPath = '';
    if (subKey) {
        // For nested keys, combine parent and child
        // e.g., metadata_table under database.metadata -> DATABASE__METADATA_TABLE
        keyPath = subKey.toUpperCase().replace(/\s+/g, '_');
    } else {
        keyPath = key.toUpperCase().replace(/\s+/g, '_');
    }
    
    return `CLOUD_DOG__${envCategory}__${keyPath}`;
}

// Covers: FR-56
async function refreshConfig() {
    const container = document.getElementById('configContainer');
    if (!container) {
        console.error('configContainer not found');
        return;
    }
    
    try {
        container.innerHTML = '<div style="padding: 20px; text-align: center; color: #999;">Loading configuration...</div>';
        
        const data = await apiRequest('/api/v1/config');
        
        let html = '<div style="padding: 20px; display: grid; gap: 20px;">';
        
        // Prompts Section - Show all prompts with file/default indicators
        const prompts = {};
        if (data.agent) {
            if (data.agent.system_prompt) prompts.system_prompt = { value: data.agent.system_prompt, source: data.agent._prompt_source?.system_prompt || 'default' };
            if (data.agent.refinement_prompt) prompts.refinement_prompt = { value: data.agent.refinement_prompt, source: data.agent._prompt_source?.refinement_prompt || 'default' };
            if (data.agent.json_discovery_prompt) prompts.json_discovery_prompt = { value: data.agent.json_discovery_prompt, source: data.agent._prompt_source?.json_discovery_prompt || 'default' };
            if (data.agent.json_sql_generation_prompt) prompts.json_sql_generation_prompt = { value: data.agent.json_sql_generation_prompt, source: data.agent._prompt_source?.json_sql_generation_prompt || 'default' };
        }
        
        // Store prompts globally for access by event handlers (avoids embedding in onclick)
        if (Object.keys(prompts).length > 0) {
            if (!window._promptsData) window._promptsData = {};
            window._promptsData = prompts;
            
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border); border-left: 4px solid var(--primary);">
                    <h3 style="margin: 0 0 15px 0; color: var(--primary);">📝 Prompts</h3>
                    <div style="display: grid; gap: 20px;" id="promptsContainer">
                    </div>
                </div>`;
        }
        
        // Group configuration by category - ORDERED BY IMPORTANCE
        const categories = {
            'Application': ['app'],
            'MCP Server': ['mcp_server'],
            'A2A Server': ['a2a_server'],
            'API Server': ['api_server'],
            'Web Server': ['web_server'],
            'Database': ['db', 'database'],
            'LLM': ['llm'],
            'Agent': ['agent'],
            'Context Generation': ['context'],  // Renamed for clarity
            'Query': ['query'],
            'Learning': ['learning'],
            'Logging': ['log', 'logging']
        };
        
        // Track which keys have been displayed
        const displayedKeys = new Set();
        
        for (const [category, keys] of Object.entries(categories)) {
            const categoryData = {};
            for (const key of keys) {
                if (data[key]) {
                    displayedKeys.add(key);
                    Object.assign(categoryData, typeof data[key] === 'object' ? data[key] : { [key]: data[key] });
                }
            }
            
            if (Object.keys(categoryData).length > 0) {
                html += `
                    <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border);">
                        <h3 style="margin: 0 0 15px 0; color: var(--primary);">${category}</h3>
                        <div style="display: grid; grid-template-columns: 250px 1fr 300px; gap: 10px; font-size: 13px;">
                        <div style="color: #999; font-weight: bold; border-bottom: 1px solid #333; padding-bottom: 5px;">Setting</div>
                        <div style="color: #999; font-weight: bold; border-bottom: 1px solid #333; padding-bottom: 5px;">Value</div>
                        <div style="color: #999; font-weight: bold; border-bottom: 1px solid #333; padding-bottom: 5px;">Environment Variable</div>
                `;
                
                for (const [k, v] of Object.entries(categoryData)) {
                    // Skip prompts - they're shown in the Prompts section above
                    if (k === 'system_prompt' || k === 'refinement_prompt' || k === 'json_discovery_prompt' || k === 'json_sql_generation_prompt' || k === '_prompt_source') {
                        continue;
                    }
                    // Mask password in database URI
                    if (k === 'uri' && category === 'Database' && typeof v === 'string') {
                        const maskedUri = v.replace(/:([^:@]+)@/, ':****@');
                        const envVar = configKeyToEnvVar(category, k);
                        html += `
                            <div style="color: #999;">${k}:</div>
                            <code style="font-size: 11px; color: #4CAF50; word-break: break-all;">${escapeHtml(maskedUri)}</code>
                            <code style="font-size: 10px; color: #666; font-family: monospace;">${envVar}</code>
                        `;
                    } else if (typeof v === 'object' && v !== null) {
                        // For nested objects (like context.enhancement), recursively display
                        html += `
                            <div style="color: #999; align-self: start; font-weight: bold; grid-column: 1 / -1; margin-top: 10px; padding-top: 10px; border-top: 1px dashed #333;">${k}:</div>
                            <div style="grid-column: 2 / -1;"></div>
                            <div style="grid-column: 3 / -1;"></div>
                        `;
                        
                        // Recursively display object properties
                        for (const [subK, subV] of Object.entries(v)) {
                            // Skip prompts and prompt source - shown in Prompts section
                            if (subK === 'system_prompt' || subK === 'refinement_prompt' || subK === 'json_discovery_prompt' || subK === 'json_sql_generation_prompt' || subK === '_prompt_source') {
                                continue;
                            }
                            // Mask password in URI
                            if (subK === 'uri' && typeof subV === 'string') {
                                const maskedUri = subV.replace(/:([^:@]+)@/, ':****@');
                                const envVar = configKeyToEnvVar(category, k, subK);
                                html += `
                                    <div style="color: #999; padding-left: 20px;">${subK}:</div>
                                    <code style="font-size: 11px; color: #4CAF50; word-break: break-all; padding-left: 20px;">${escapeHtml(maskedUri)}</code>
                                    <code style="font-size: 10px; color: #666; font-family: monospace;">${envVar}</code>
                                `;
                            } else {
                                const subValue = typeof subV === 'object' ? JSON.stringify(subV, null, 2) : String(subV);
                                const envVar = configKeyToEnvVar(category, k, subK);
                                html += `
                                    <div style="color: #999; padding-left: 20px;">${subK}:</div>
                                    <div style="font-family: monospace; word-break: break-all; white-space: pre-wrap; padding-left: 20px;">${escapeHtml(subValue)}</div>
                                    <code style="font-size: 10px; color: #666; font-family: monospace;">${envVar}</code>
                                `;
                            }
                        }
                    } else {
                        const value = typeof v === 'object' ? JSON.stringify(v, null, 2) : String(v);
                        const masked = (k.includes('password') || k.includes('key') || k.includes('secret') || k.includes('api_key')) ? '********' : value;
                        const envVar = configKeyToEnvVar(category, k);
                        html += `
                            <div style="color: #999;">${k}:</div>
                            <div style="font-family: monospace; word-break: break-all; white-space: pre-wrap;">${escapeHtml(masked)}</div>
                            <code style="font-size: 10px; color: #666; font-family: monospace;">${envVar}</code>
                        `;
                    }
                }
                
                html += `</div></div>`;
            }
        }
        
        // Add "Other Configuration" section for any unmapped keys (excluding duplicates and internal keys)
        const skipKeys = ['features', '_runtime', 'mcp', 'a2a', 'web', 'api', 'tls'];  // Skip duplicates and internal
        const otherData = {};
        for (const [key, value] of Object.entries(data)) {
            if (!displayedKeys.has(key) && !skipKeys.includes(key)) {
                otherData[key] = value;
            }
        }
        
        if (Object.keys(otherData).length > 0) {
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border);">
                    <h3 style="margin: 0 0 15px 0; color: var(--primary);">⚙️ Other Configuration</h3>
                    <div style="font-size: 12px; color: #999; margin-bottom: 15px;">
                        Additional configuration values not categorized above
                    </div>
                    <div style="display: grid; grid-template-columns: 250px 1fr 300px; gap: 10px; font-size: 13px;">
                    <div style="color: #999; font-weight: bold; border-bottom: 1px solid #333; padding-bottom: 5px;">Setting</div>
                    <div style="color: #999; font-weight: bold; border-bottom: 1px solid #333; padding-bottom: 5px;">Value</div>
                    <div style="color: #999; font-weight: bold; border-bottom: 1px solid #333; padding-bottom: 5px;">Environment Variable</div>
            `;
            
            for (const [k, v] of Object.entries(otherData)) {
                const value = typeof v === 'object' ? JSON.stringify(v, null, 2) : String(v);
                const masked = (k.includes('password') || k.includes('key') || k.includes('secret')) ? '********' : value;
                const envVar = `CLOUD_DOG__${k.toUpperCase().replace(/\s+/g, '_')}`;
                html += `
                    <div style="color: #999;">${k}:</div>
                    <div style="font-family: monospace; word-break: break-all; white-space: pre-wrap; max-height: 200px; overflow-y: auto; background: #0a0a14; padding: 8px; border-radius: 4px;">${escapeHtml(masked)}</div>
                    <code style="font-size: 10px; color: #666; font-family: monospace;">${envVar}</code>
                `;
            }
            
            html += `</div></div>`;
        }
        
        // Add Feature Flags section
        if (data.features) {
            html += `
                <div style="background: var(--bg-secondary); padding: 20px; border-radius: 8px; border: 1px solid var(--border);">
                    <h3 style="margin: 0 0 15px 0; color: var(--primary);">🎛️ Feature Flags</h3>
                    <div style="font-size: 12px; color: #999; margin-bottom: 15px;">
                        Feature flags control advanced behavior. These are read-only and configured in env/config files.
                    </div>
                    <div style="display: grid; gap: 15px;">`;
            
            // SQL Normalization
            const normStatus = data.features.sql_normalization_enabled;
            html += `
                <div style="background: #0a0a14; padding: 15px; border-radius: 6px; border-left: 3px solid ${normStatus ? '#4CAF50' : '#666'};">
                    <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                        <span style="font-size: 20px;">${normStatus ? '✅' : '⬜'}</span>
                        <strong style="color: ${normStatus ? '#4CAF50' : '#999'};">SQL Normalization</strong>
                    </div>
                    <div style="font-size: 12px; color: #bbb; line-height: 1.5; margin-left: 30px;">
                        Automatically injects DISTINCT keywords and normalizes SQL queries to prevent duplicate results.
                        <div style="margin-top: 5px; color: #666;">
                            Config: <code>CLOUD_DOG__AGENT__SQL_NORMALIZATION_ENABLED</code>
                        </div>
                    </div>
                </div>`;
            
            // Context Query Tool
            const contextStatus = data.features.context_query_tool_enabled;
            html += `
                <div style="background: #0a0a14; padding: 15px; border-radius: 6px; border-left: 3px solid ${contextStatus ? '#4CAF50' : '#666'};">
                    <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                        <span style="font-size: 20px;">${contextStatus ? '✅' : '⬜'}</span>
                        <strong style="color: ${contextStatus ? '#4CAF50' : '#999'};">Context Query Tool</strong>
                    </div>
                    <div style="font-size: 12px; color: #bbb; line-height: 1.5; margin-left: 30px;">
                        Allows the LLM to query the full database context for detailed table and field information.
                        <div style="margin-top: 5px; color: #666;">
                            Config: <code>CLOUD_DOG__AGENT__CONTEXT_QUERY_TOOL_ENABLED</code>
                        </div>
                    </div>
                </div>`;
            
            // Query Learning
            const learningStatus = data.features.learning_enabled;
            html += `
                <div style="background: #0a0a14; padding: 15px; border-radius: 6px; border-left: 3px solid ${learningStatus ? '#4CAF50' : '#666'};">
                    <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                        <span style="font-size: 20px;">${learningStatus ? '✅' : '⬜'}</span>
                        <strong style="color: ${learningStatus ? '#4CAF50' : '#999'};">Query Learning</strong>
                    </div>
                    <div style="font-size: 12px; color: #bbb; line-height: 1.5; margin-left: 30px;">
                        Learns from successful queries and provides examples to improve future query generation.
                        <div style="margin-top: 5px; color: #666;">
                            Config: <code>CLOUD_DOG__LEARNING__ENABLED</code>
                        </div>
                    </div>
                </div>`;
            
            html += `
                    </div>
                </div>`;
        }
        
        html += '</div>';
        container.innerHTML = html;
        
        // Now add prompts using DOM manipulation to avoid template literal issues
        if (window._promptsData && Object.keys(window._promptsData).length > 0) {
            const promptsContainer = document.getElementById('promptsContainer');
            if (promptsContainer) {
                // Clear any existing content
                promptsContainer.innerHTML = '';
                
                for (const [promptName, promptData] of Object.entries(window._promptsData)) {
                    const isFile = promptData.source && promptData.source !== 'default';
                    const sourceLabel = isFile ? `📄 File: ${promptData.source}` : '⚙️ Default (from config)';
                    
                    const promptCard = document.createElement('div');
                    promptCard.style.cssText = 'background: #0a0a14; padding: 15px; border-radius: 6px; border: 1px solid #333;';
                    
                    // Header
                    const header = document.createElement('div');
                    header.style.cssText = 'display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;';
                    
                    const headerLeft = document.createElement('div');
                    const promptTitle = document.createElement('div');
                    promptTitle.style.cssText = 'font-weight: bold; color: var(--primary); font-size: 14px;';
                    promptTitle.textContent = promptName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
                    
                    const promptSource = document.createElement('div');
                    promptSource.style.cssText = 'font-size: 11px; color: #999; margin-top: 4px;';
                    promptSource.textContent = sourceLabel;
                    
                    headerLeft.appendChild(promptTitle);
                    headerLeft.appendChild(promptSource);
                    
                    const headerRight = document.createElement('div');
                    headerRight.style.cssText = 'display: flex; gap: 8px;';
                    
                    // Copy button - use data attribute instead of embedding in onclick
                    const copyBtn = document.createElement('button');
                    copyBtn.className = 'btn btn-secondary btn-small';
                    copyBtn.style.cssText = 'font-size: 11px; padding: 6px 12px;';
                    copyBtn.textContent = '📋 Copy';
                    copyBtn.setAttribute('data-prompt-name', promptName);
                    copyBtn.setAttribute('data-prompt-action', 'copy');
                    copyBtn.addEventListener('click', function() {
                        const name = this.getAttribute('data-prompt-name');
                        if (window._promptsData && window._promptsData[name]) {
                            const promptValue = window._promptsData[name].value;
                            copyResultToClipboard(promptValue);
                            showToast(`${name} copied to clipboard`, 'success');
                        }
                    });
                    
                    // Download button - use data attribute instead of embedding in onclick
                    const downloadBtn = document.createElement('button');
                    downloadBtn.className = 'btn btn-secondary btn-small';
                    downloadBtn.style.cssText = 'font-size: 11px; padding: 6px 12px;';
                    downloadBtn.textContent = '💾 Download';
                    downloadBtn.setAttribute('data-prompt-name', promptName);
                    downloadBtn.setAttribute('data-prompt-action', 'download');
                    downloadBtn.addEventListener('click', function() {
                        const name = this.getAttribute('data-prompt-name');
                        if (window._promptsData && window._promptsData[name]) {
                            const promptValue = window._promptsData[name].value;
                            const blob = new Blob([promptValue], { type: 'text/plain' });
                            const url = window.URL.createObjectURL(blob);
                            const a = document.createElement('a');
                            a.href = url;
                            a.download = `${name}.txt`;
                            document.body.appendChild(a);
                            a.click();
                            document.body.removeChild(a);
                            window.URL.revokeObjectURL(url);
                            showToast(`${name} downloaded`, 'success');
                        }
                    });
                    
                    headerRight.appendChild(copyBtn);
                    headerRight.appendChild(downloadBtn);
                    
                    header.appendChild(headerLeft);
                    header.appendChild(headerRight);
                    
                    // Prompt content - use textContent for safe insertion (this is the key fix)
                    const promptPre = document.createElement('pre');
                    promptPre.style.cssText = 'background: #0d0d1a; padding: 12px; border-radius: 4px; font-family: monospace; font-size: 11px; line-height: 1.5; white-space: pre-wrap; max-height: 400px; overflow-y: auto; border: 1px solid #222; margin: 0; word-wrap: break-word; overflow-wrap: break-word;';
                    // Use textContent - this safely handles all special characters
                    promptPre.textContent = promptData.value || '';
                    
                    // Length info
                    const lengthInfo = document.createElement('div');
                    lengthInfo.style.cssText = 'margin-top: 8px; font-size: 11px; color: #666;';
                    lengthInfo.textContent = `Length: ${(promptData.value || '').length.toLocaleString()} characters`;
                    
                    promptCard.appendChild(header);
                    promptCard.appendChild(promptPre);
                    promptCard.appendChild(lengthInfo);
                    promptsContainer.appendChild(promptCard);
                }
            }
        }
        
        console.log('✓ Config refreshed');
    } catch (error) {
        console.error('Error loading config:', error);
        console.error('Error stack:', error.stack);
        if (container) {
            container.innerHTML = 
                `<div style="color: #f44336; padding: 20px;">
                    <h3>Error Loading Configuration</h3>
                    <p>${escapeHtml(error.message)}</p>
                    <button onclick="refreshConfig()" class="btn btn-small" style="margin-top: 10px;">Retry</button>
                </div>`;
        }
        if (typeof showToast === 'function') {
            showToast('Error loading configuration', 'error');
        }
    }
}

// API Docs Panel
// Covers: FR-61
async function loadOpenAPI() {
    try {
        const data = await apiRequest('/openapi.json');
        const container = document.getElementById('openapiContainer');
        
        if (!data || !data.paths) {
            container.innerHTML = '<div style="padding: 20px; color: #f44336;">No API documentation available</div>';
            return;
        }
        
        let html = '<div style="padding: 20px;">';
        
        // API Info Header with Download Link and Swagger UI Link
        if (data.info) {
            const generatedDate = new Date().toISOString().split('T')[0];  // Today's date as proxy
            html += `
                <div style="background: var(--bg-secondary); padding: 25px; border-radius: 8px; margin-bottom: 20px; border: 2px solid var(--primary);">
                    <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 12px;">
                        <h2 style="margin: 0; color: var(--primary);">📖 ${data.info.title || 'API Documentation'}</h2>
                        <div style="display: flex; gap: 10px;">
                            <a href="/api/v1/docs" target="_blank" style="padding: 8px 16px; background: #10b981; color: white; text-decoration: none; border-radius: 4px; font-size: 13px; font-weight: bold;">🔗 Interactive Swagger UI</a>
                            <a href="/openapi.json" download="openapi.json" style="padding: 8px 16px; background: var(--primary); color: white; text-decoration: none; border-radius: 4px; font-size: 13px; font-weight: bold;">💾 Download OpenAPI Spec</a>
                        </div>
                    </div>
                    <p style="margin: 0 0 15px 0; color: #b0b0b0; line-height: 1.6;">${data.info.description || 'No description available'}</p>
                    <div style="display: flex; gap: 20px; font-size: 12px; flex-wrap: wrap;">
                        <div><strong>Version:</strong> <span style="color: #4CAF50;">${data.info.version || 'N/A'}</span></div>
                        ${data.servers && data.servers[0] ? `<div><strong>Base URL:</strong> <code style="color: #2196F3;">${data.servers[0].url}</code></div>` : ''}
                        <div><strong>Total Endpoints:</strong> <span style="color: #4CAF50;">${Object.keys(data.paths || {}).length}</span></div>
                        <div><strong>Spec Generated:</strong> <span style="color: #999;">${generatedDate}</span></div>
                    </div>
                </div>`;
        }
        
        // Group endpoints by tag (or categorize by path prefix if no tags)
        const endpointsByTag = {};
        for (const [path, methods] of Object.entries(data.paths)) {
            for (const [method, details] of Object.entries(methods)) {
                // Use tag if available, otherwise categorize by path prefix
                let tag = (details.tags && details.tags[0]);
                if (!tag) {
                    // Categorize by path prefix
                    if (path.startsWith('/test/')) {
                        tag = 'Testing';
                    } else if (path.startsWith('/context/validate') || path.includes('/validate')) {
                        tag = 'Validation';
                    } else if (path.startsWith('/context/')) {
                        tag = 'Context Management';
                    } else if (path.startsWith('/jobs/')) {
                        tag = 'Job Management';
                    } else if (path.startsWith('/search/')) {
                        tag = 'Search Operations';
                    } else if (path.startsWith('/field/')) {
                        tag = 'Field Analysis';
                    } else if (path.startsWith('/measurement_terms/')) {
                        tag = 'Measurement Terms';
                    } else if (path === '/query' || path === '/query-sync') {
                        tag = 'Query Execution';
                    } else if (path === '/' || path === '/health' || path === '/status') {
                        tag = 'Core Endpoints';
                    } else if (path === '/config') {
                        tag = 'Configuration';
                    } else if (path.startsWith('/history')) {
                        tag = 'History';
                    } else {
                        tag = 'Other';
                    }
                }
                if (!endpointsByTag[tag]) {
                    endpointsByTag[tag] = [];
                }
                endpointsByTag[tag].push({ path, method, details });
            }
        }
        
        // Sort tags for better organization
        const tagOrder = [
            'Core Endpoints',
            'Query Execution',
            'Job Management',
            'Context Management',
            'Validation',
            'Field Analysis',
            'Search Operations',
            'Measurement Terms',
            'Testing',
            'Configuration',
            'History',
            'Other'
        ];
        
        // Sort endpoints within each tag by path
        for (const tag in endpointsByTag) {
            endpointsByTag[tag].sort((a, b) => {
                // Sort by method first (GET before POST), then by path
                const methodOrder = { 'get': 1, 'post': 2, 'put': 3, 'delete': 4, 'patch': 5 };
                const methodDiff = (methodOrder[a.method.toLowerCase()] || 99) - (methodOrder[b.method.toLowerCase()] || 99);
                if (methodDiff !== 0) return methodDiff;
                return a.path.localeCompare(b.path);
            });
        }
        
        // Render by category in defined order
        const sortedTags = Object.keys(endpointsByTag).sort((a, b) => {
            const aIndex = tagOrder.indexOf(a);
            const bIndex = tagOrder.indexOf(b);
            if (aIndex === -1 && bIndex === -1) return a.localeCompare(b);
            if (aIndex === -1) return 1;
            if (bIndex === -1) return -1;
            return aIndex - bIndex;
        });
        
        for (const tag of sortedTags) {
            const endpoints = endpointsByTag[tag];
            html += `
                <div style="margin-bottom: 30px;">
                    <h3 style="margin: 0 0 15px 0; padding-bottom: 8px; border-bottom: 2px solid var(--border); color: var(--primary);">
                        ${tag}
                    </h3>
                    <div style="display: grid; gap: 12px;">`;
            
            endpoints.forEach(({ path, method, details }) => {
                const methodColors = {
                    'get': { bg: '#1b5e20', border: '#4CAF50', text: '#4CAF50' },
                    'post': { bg: '#0d47a1', border: '#2196F3', text: '#2196F3' },
                    'put': { bg: '#e65100', border: '#ff9800', text: '#ff9800' },
                    'delete': { bg: '#b71c1c', border: '#f44336', text: '#f44336' }
                };
                const colors = methodColors[method.toLowerCase()] || { bg: '#424242', border: '#999', text: '#999' };
                
                // Authentication requirement
                const needsAuth = !path.includes('/health') && !path.includes('/login');
                const authBadge = needsAuth ? '<span style="background: #f44336; padding: 2px 8px; border-radius: 3px; font-size: 10px; margin-left: 10px;">🔐 AUTH REQUIRED</span>' : '';
                
                // Build parameter list
                let paramsHtml = '';
                if (details.parameters && details.parameters.length > 0) {
                    paramsHtml = `
                        <details style="margin-top: 10px;">
                            <summary style="cursor: pointer; color: #2196F3; font-size: 12px;">📋 Parameters (${details.parameters.length})</summary>
                            <div style="margin-top: 8px; background: #0a0a14; padding: 10px; border-radius: 4px; font-size: 11px;">
                                ${details.parameters.map(p => `
                                    <div style="padding: 6px 0; border-bottom: 1px solid #222;">
                                        <div style="margin-bottom: 4px;">
                                            <strong style="color: #4CAF50;">${p.name}</strong> 
                                            <span style="color: #999;">(${p.in})${p.required ? ' <span style="color: #f44336;">*required</span>' : ' <span style="color: #666;">optional</span>'}</span>
                                        </div>
                                        ${p.schema ? `<div style="color: #2196F3; font-size: 10px;">Type: ${p.schema.type || 'any'}${p.schema.enum ? ` [${p.schema.enum.join(', ')}]` : ''}${p.schema.default !== undefined ? ` (default: ${p.schema.default})` : ''}</div>` : ''}
                                        ${p.description ? `<div style="color: #999; font-size: 10px; margin-top: 2px;">${p.description}</div>` : ''}
                                    </div>
                                `).join('')}
                            </div>
                        </details>`;
                }
                
                // Build request body
                let bodyHtml = '';
                if (details.requestBody) {
                    const exampleBody = method.toLowerCase() === 'post' && path.includes('/query') 
                        ? '{"question": "What are the top 5 countries by GDP?", "format_preference": "json", "use_history": true}'
                        : '{}';
                    bodyHtml = `
                        <div style="margin-top: 10px; font-size: 11px;">
                            <div style="color: #ff9800; margin-bottom: 4px;">📤 Request Body ${details.requestBody.required ? '<span style="color: #f44336;">*required</span>' : '(optional)'}</div>
                            <div style="background: #0a0a14; padding: 8px; border-radius: 4px; font-family: monospace; color: #4CAF50;">
                                ${exampleBody}
                            </div>
                        </div>`;
                }
                
                // Build curl example
                let curlExample = `curl -X ${method.toUpperCase()} ${window.location.origin}${path}`;
                if (needsAuth) {
                    curlExample += ' \\\n  -H "X-API-Key: YOUR_API_KEY"';
                }
                if (method.toLowerCase() === 'post' || method.toLowerCase() === 'put') {
                    curlExample += ' \\\n  -H "Content-Type: application/json"';
                    if (path.includes('/query')) {
                        curlExample += ' \\\n  -d \'{"question": "Your question here", "format_preference": "json", "use_history": true}\'';
                    } else if (details.requestBody) {
                        curlExample += ' \\\n  -d \'{}\'';
                    }
                }
                // Handle path parameters
                if (path.includes('{')) {
                    curlExample = curlExample.replace(/\{([^}]+)\}/g, '<$1>');
                }
                
                html += `
                    <div style="background: var(--bg-secondary); padding: 15px; border-radius: 6px; border-left: 3px solid ${colors.border};">
                        <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 10px;">
                            <span style="background: ${colors.bg}; color: white; padding: 5px 14px; border-radius: 4px; font-weight: bold; font-size: 11px; min-width: 60px; text-align: center; border: 1px solid ${colors.border};">
                                ${method.toUpperCase()}
                            </span>
                            <code style="font-size: 13px; color: ${colors.text}; font-weight: 500; flex: 1;">${path}</code>
                            ${authBadge}
                        </div>
                        <div style="font-size: 13px; color: #d0d0d0; line-height: 1.5; padding-left: 74px; margin-bottom: 10px;">
                            ${details.summary || details.description || '<em style="color: #666;">No description</em>'}
                        </div>
                        ${needsAuth ? '<div style="padding-left: 74px; font-size: 11px; color: #f44336; margin-bottom: 8px;">⚠️ Requires API Key authentication via X-API-Key header</div>' : ''}
                        ${paramsHtml}
                        ${bodyHtml}
                        <details style="margin-top: 12px;">
                            <summary style="cursor: pointer; color: #ff9800; font-size: 12px; font-weight: 500;">💻 cURL Example</summary>
                            <div style="margin-top: 8px; background: #0a0a14; padding: 12px; border-radius: 4px; border: 1px solid #333;">
                                <pre style="margin: 0; font-size: 10px; color: #4CAF50; white-space: pre-wrap; word-wrap: break-word; font-family: monospace; line-height: 1.6;">${curlExample}</pre>
                            </div>
                        </details>
                    </div>`;
            });
            
            html += '</div></div>';
        }
        
        html += '</div>';
        container.innerHTML = html;
        
        // Count total endpoints (all methods across all paths)
        let totalEndpoints = 0;
        for (const [path, methods] of Object.entries(data.paths)) {
            totalEndpoints += Object.keys(methods).length;
        }
        console.log('✓ API Docs loaded:', totalEndpoints, 'endpoints across', Object.keys(data.paths).length, 'paths');
    } catch (error) {
        console.error('Error loading OpenAPI:', error);
        document.getElementById('openapiContainer').innerHTML = 
            `<div style="color: #f44336; padding: 20px;">
                <h3>Error Loading API Documentation</h3>
                <p>${error.message}</p>
                <p style="font-size: 12px; color: #999;">Check that the server is running and you're authenticated.</p>
            </div>`;
        showToast('Error loading API docs', 'error');
    }
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

console.log('✓ Panels module loaded');
