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

// Status Management Module

// Covers: FR-58
function updateServerStatus(serverName, statusData) {
    /**
     * Update server status indicator in the UI
     * @param {string} serverName - Name of the server (mcp, a2a, web)
     * @param {Object} statusData - Status data from API { running: bool, status: string, pid: number }
     */
    const elementId = `serverStatus${serverName.charAt(0).toUpperCase() + serverName.slice(1)}`;
    const statusElement = document.getElementById(elementId);
    
    if (!statusElement) return;
    
    if (!statusData) {
        statusElement.textContent = '🔴 Unknown';
        statusElement.title = 'Status unknown';
        return;
    }
    
    if (statusData.running) {
        statusElement.textContent = '🟢 Running';
        statusElement.title = `Running (PID: ${statusData.pid || 'N/A'})`;
    } else if (statusData.status === 'not_started') {
        statusElement.textContent = '⚪ Not Started';
        statusElement.title = 'Server not started';
    } else if (statusData.status === 'stopped') {
        statusElement.textContent = '🔴 Stopped';
        statusElement.title = 'Server stopped (PID file exists but process not running)';
    } else if (statusData.status === 'error') {
        statusElement.textContent = '🔴 Error';
        statusElement.title = `Error: ${statusData.error || 'Unknown error'}`;
    } else {
        statusElement.textContent = '🔴 Offline';
        statusElement.title = 'Server offline';
    }
}

// Covers: FR-58
async function refreshStatus() {
    try {
        console.log('Refreshing status...');
        const data = await apiRequest('/api/v1/status');
        
        // Check if server is still initializing OR building context in background
        if ((!data.ready || data.context_updating || data.skeleton_only) && data.context_progress) {
            displayInitializationProgress(data);
            
            // If server is ready but building, still update stats
            if (data.ready) {
                updateStatsAndServers(data);
            }
            
            window.serverConnected = true;
            return;
        }
        
        // Hide initialization progress if it was shown
        const initProgressDiv = document.getElementById('initializationProgress');
        if (initProgressDiv) {
            initProgressDiv.style.display = 'none';
        }
        
        updateStatsAndServers(data);
        
        window.serverConnected = true;
    } catch (error) {
        console.error('Error refreshing status:', error);
        window.serverConnected = false;
        const serverStatusApi = document.getElementById('serverStatusApi');
        if (serverStatusApi) serverStatusApi.textContent = '🔴 Offline';
    }
}

function updateStatsAndServers(data) {
    /**
     * Update stats and server status indicators
     * @param {Object} data - Status data from API
     */
    // Update stats - check if elements exist first
    const statRunning = document.getElementById('statRunning');
    const statPending = document.getElementById('statPending');
    const statTables = document.getElementById('statTables');
    const statusLlmProvider = document.getElementById('statusLlmProvider');
    const statusLlmModel = document.getElementById('statusLlmModel');
    const statusMaxConcurrent = document.getElementById('statusMaxConcurrent');
    
    if (statRunning) statRunning.textContent = data.job_manager?.running || 0;
    if (statPending) statPending.textContent = data.job_manager?.pending || 0;
    if (statTables) statTables.textContent = data.tables_loaded || 0;
    
    if (statusLlmProvider) statusLlmProvider.textContent = data.llm_provider || '-';
    if (statusLlmModel) statusLlmModel.textContent = data.llm_model || '-';
    if (statusMaxConcurrent) statusMaxConcurrent.textContent = data.job_manager?.max_concurrent || '-';
    
    // Update server status indicators
    updateServerStatus('mcp', data.servers?.mcp);
    updateServerStatus('a2a', data.servers?.a2a);
    updateServerStatus('web', data.servers?.web);

    // Update API server status
    const serverStatusApi = document.getElementById('serverStatusApi');
    if (serverStatusApi) {
        if (data.context_updating || data.skeleton_only) {
            serverStatusApi.textContent = '🟡 Building Context...';
        } else if (data.is_processing_query) {
            serverStatusApi.textContent = '🟡 Busy';
        } else {
            serverStatusApi.textContent = '🟢 Ready';
        }
    }
}

function displayInitializationProgress(data) {
    /**
     * Display detailed initialization progress during server startup
     * @param {Object} data - Status data with context_progress
     */
    const serverStatusApi = document.getElementById('serverStatusApi');
    if (serverStatusApi) {
        serverStatusApi.textContent = '🟡 Initializing...';
    }
    
    // Create or update initialization progress div
    let initProgressDiv = document.getElementById('initializationProgress');
    if (!initProgressDiv) {
        initProgressDiv = document.createElement('div');
        initProgressDiv.id = 'initializationProgress';
        initProgressDiv.style.cssText = 'background: var(--bg-secondary); padding: 20px; border-radius: 8px; margin-top: 20px; border-left: 4px solid var(--warning);';
        
        // Insert after the server status grid
        const statusPanel = document.querySelector('#panelStatus > div');
        if (statusPanel && statusPanel.children.length > 1) {
            statusPanel.insertBefore(initProgressDiv, statusPanel.children[1]);
        }
    }
    
    initProgressDiv.style.display = 'block';
    
    const cp = data.context_progress || {};
    const percentage = cp.percentage || 0;
    const phase = cp.phase || 'initialization';
    const message = data.message || 'Initializing...';
    
    // Format ETA
    let etaText = '';
    if (cp.eta_seconds > 0) {
        const minutes = Math.floor(cp.eta_seconds / 60);
        const seconds = cp.eta_seconds % 60;
        if (minutes > 0) {
            etaText = `ETA: ${minutes}m ${seconds}s`;
        } else {
            etaText = `ETA: ${seconds}s`;
        }
    }
    
    // Format elapsed time
    let elapsedText = '';
    if (cp.elapsed_seconds > 0) {
        const minutes = Math.floor(cp.elapsed_seconds / 60);
        const seconds = cp.elapsed_seconds % 60;
        elapsedText = `${minutes}m ${seconds}s`;
    }
    
    initProgressDiv.innerHTML = `
        <h3 style="margin: 0 0 15px 0; color: var(--warning);">⏳ Server Initialization in Progress</h3>
        <div style="margin-bottom: 15px;">
            <div style="display: flex; justify-content: space-between; margin-bottom: 5px;">
                <span style="font-weight: bold;">${message}</span>
                <span style="color: var(--info);">${percentage.toFixed(1)}%</span>
            </div>
            <div style="background: var(--bg-tertiary); height: 24px; border-radius: 4px; overflow: hidden;">
                <div style="background: linear-gradient(90deg, var(--primary), var(--info)); height: 100%; width: ${percentage}%; transition: width 0.3s ease;"></div>
            </div>
        </div>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-top: 15px;">
            <div class="status-box">
                <div style="color: #999; font-size: 12px;">Phase</div>
                <div style="font-weight: bold; color: var(--info);">${phase}</div>
            </div>
            <div class="status-box">
                <div style="color: #999; font-size: 12px;">Tables</div>
                <div style="font-weight: bold;">${cp.tables_completed || 0} / ${cp.total_tables || 0}</div>
            </div>
            <div class="status-box">
                <div style="color: #999; font-size: 12px;">Fields Analyzed</div>
                <div style="font-weight: bold;">${cp.fields_analyzed || 0}</div>
            </div>
            <div class="status-box">
                <div style="color: #999; font-size: 12px;">Fields Skipped</div>
                <div style="font-weight: bold;">${cp.fields_skipped || 0}</div>
            </div>
            <div class="status-box">
                <div style="color: #999; font-size: 12px;">Total Fields</div>
                <div style="font-weight: bold;">${cp.total_fields || 0}</div>
            </div>
            <div class="status-box">
                <div style="color: #999; font-size: 12px;">Elapsed Time</div>
                <div style="font-weight: bold;">${elapsedText || '0s'}</div>
            </div>
            ${etaText ? `
            <div class="status-box">
                <div style="color: #999; font-size: 12px;">Estimated Time Remaining</div>
                <div style="font-weight: bold; color: var(--warning);">${etaText}</div>
            </div>
            ` : ''}
        </div>
        <div style="margin-top: 15px; padding: 10px; background: var(--bg-tertiary); border-radius: 4px; font-size: 12px; color: #999;">
            💡 The server is analyzing database schema and generating context. This may take a few minutes depending on database size.
        </div>
    `;
}

async function checkAllServers() {
    // Check MCP Server (port 8081) - via web proxy to avoid CORS
    const mcpStatus = document.getElementById('serverStatusMcp');
    if (mcpStatus) {
        try {
            // Check via web server proxy endpoint
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 3000);
            const response = await fetch('/api/v1/servers/mcp/status', { 
                method: 'GET',
                signal: controller.signal
            });
            clearTimeout(timeoutId);
            if (response.ok) {
                const data = await response.json();
                mcpStatus.textContent = data.running ? '🟢 Running' : '🔴 Offline';
            } else {
                mcpStatus.textContent = '🔴 Offline';
            }
        } catch (error) {
            mcpStatus.textContent = '🔴 Offline';
        }
    }
    
    // Check A2A Server (port 8082) - via web proxy to avoid CORS
    const a2aStatus = document.getElementById('serverStatusA2a');
    if (a2aStatus) {
        try {
            // Check via web server proxy endpoint
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 3000);
            const response = await fetch('/api/v1/servers/a2a/status', { 
                method: 'GET',
                signal: controller.signal
            });
            clearTimeout(timeoutId);
            if (response.ok) {
                const data = await response.json();
                a2aStatus.textContent = data.running ? '🟢 Running' : '🔴 Offline';
            } else {
                a2aStatus.textContent = '🔴 Offline';
            }
        } catch (error) {
            mcpStatus.textContent = '🔴 Offline';
        }
    }
}

async function checkServerStatus() {
    try {
        await apiRequest('/api/v1/status');
        return true;
    } catch {
        return false;
    }
}

console.log('✓ Status module loaded');
