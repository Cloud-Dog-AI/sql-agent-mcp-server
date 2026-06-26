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

// Jobs Management Module

let jobsFilterState = { limit: 20, status: '' };
let jobsRetryTimer = null;

function showSubmittedJobPlaceholder(jobId, question) {
    const jobsContainer = document.getElementById('jobsList');
    const refreshed = document.getElementById('jobsLastRefreshed');
    if (!jobsContainer) return;

    const safeQuestion = escapeHtml(question || '');
    jobsContainer.innerHTML = `
        <table style="width: 100%; border-collapse: collapse;">
            <thead>
                <tr style="border-bottom: 2px solid var(--border);">
                    <th style="padding: 10px; text-align: left;">Job ID</th>
                    <th>Question</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th>Duration</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
                <tr style="border-bottom: 1px solid var(--border);">
                    <td style="padding: 10px; font-family: monospace; font-size: 12px;">${escapeHtml(jobId)}</td>
                    <td style="padding: 10px; max-width: 300px;" title="${safeQuestion}">${safeQuestion}</td>
                    <td style="color: #2196F3; font-weight: bold;">● PENDING</td>
                    <td>just now</td>
                    <td>-</td>
                    <td style="white-space: nowrap;">Submitting…</td>
                </tr>
            </tbody>
        </table>`;

    if (refreshed) {
        refreshed.textContent = new Date().toLocaleTimeString();
    }
}

// Covers: FR-54
async function loadJobs(retryCount = 0) {
    try {
        console.log('Loading jobs...');
        
        // Get values from select elements
        const limitSelect = document.getElementById('jobsLimit');
        const statusSelect = document.getElementById('jobsStatus');
        
        if (limitSelect) jobsFilterState.limit = limitSelect.value;
        if (statusSelect) jobsFilterState.status = statusSelect.value;
        
        let url = '/api/v1/jobs?limit=' + jobsFilterState.limit;
        if (jobsFilterState.status) {
            url += '&status=' + jobsFilterState.status;
        }

        if (jobsRetryTimer) {
            clearTimeout(jobsRetryTimer);
            jobsRetryTimer = null;
        }
        
        const data = await apiRequest(url);
        const jobsContainer = document.getElementById('jobsList');
        
        if (!data.jobs || data.jobs.length === 0) {
            jobsContainer.innerHTML = '<div style="padding: 20px; text-align: center;">No jobs found</div>';
            return;
        }

        let html = '<table style="width: 100%; border-collapse: collapse;"><thead><tr style="border-bottom: 2px solid var(--border);"><th style="padding: 10px; text-align: left;">Job ID</th><th>Question</th><th>Status</th><th>Created</th><th>Duration</th><th>Actions</th></tr></thead><tbody>';
        
        data.jobs.forEach(job => {
            const statusColor = job.status === 'completed' ? '#4CAF50' : job.status === 'failed' ? '#f44336' : job.status === 'running' ? '#2196F3' : '#ff9800';
            const durationText = job.processing_time_seconds ? `${job.processing_time_seconds.toFixed(2)}s` : '-';
            const questionShort = job.question.length > 40 ? job.question.substring(0, 40) + '...' : job.question;
            
            // Build action buttons based on status
            let actions = `<button class="btn-xsmall" onclick="viewJobDetails('${job.job_id}')" title="View Details">👁️ View</button> `;
            
            if (job.status === 'running') {
                actions += `<button class="btn-xsmall" onclick="stopJob('${job.job_id}')" title="Stop Job" style="background: #f44336;">⏹️ Stop</button> `;
            }
            
            if (job.status === 'completed') {
                actions += `<button class="btn-xsmall" onclick="showResultModal('${job.job_id}')" title="View Result" style="background: #4CAF50;">📄 Result</button> `;
            }
            
            if (job.status === 'completed' || job.status === 'failed') {
                actions += `<button class="btn-xsmall" onclick="deleteJob('${job.job_id}')" title="Delete Job" style="background: #666;">🗑️ Delete</button>`;
            }
            
            html += `<tr style="border-bottom: 1px solid var(--border);">
                <td style="padding: 10px; font-family: monospace; font-size: 12px;">${job.job_id}</td>
                <td style="padding: 10px; max-width: 300px;" title="${job.question}">${questionShort}</td>
                <td style="color: ${statusColor}; font-weight: bold;">● ${job.status.toUpperCase()}</td>
                <td>${getRelativeTime(job.created_at)}</td>
                <td>${durationText}</td>
                <td style="white-space: nowrap;">${actions}</td>
            </tr>`;
        });
        
        html += '</tbody></table>';
        jobsContainer.innerHTML = html;
        
        document.getElementById('jobsLastRefreshed').textContent = new Date().toLocaleTimeString();
    } catch (error) {
        console.error('Error loading jobs:', error);
        const shouldRetry = retryCount < 10 && (
            String(error.message || '').includes('temporarily unavailable') ||
            String(error.message || '').includes('timed out') ||
            String(error.message || '').includes('Cannot reach API server')
        );

        if (shouldRetry) {
            document.getElementById('jobsList').innerHTML = '<div style="color: var(--warning);">Jobs are loading. Retrying...</div>';
            jobsRetryTimer = setTimeout(() => loadJobs(retryCount + 1), 1500);
            return;
        }

        document.getElementById('jobsList').innerHTML = `<div style="color: var(--danger);">Error: ${error.message}</div>`;
    }
}

async function viewJobDetails(jobId) {
    try {
        console.log('Viewing job details for:', jobId);
        const job = await apiRequest(`/api/v1/jobs/${jobId}`);
        
        // Fetch config data for system prompt and LLM parameters
        let configData = null;
        try {
            configData = await apiRequest('/api/v1/config');
        } catch (e) {
            console.warn('Could not fetch config data:', e);
        }
        
        // Set currentJobId for download functionality
        window.currentJobId = jobId;
        console.log('Set currentJobId to:', jobId);
        
        // Get modal elements
        const modal = document.getElementById('jobDetailsModal');
        const modalTitle = document.getElementById('jobDetailsTitle');
        const modalContent = document.getElementById('jobDetailsContent');
        
        if (!modal || !modalTitle || !modalContent) {
            console.error('Modal elements not found');
            showToast('Error: Modal elements not found', 'error');
            return;
        }
        
        modalTitle.textContent = `Job: ${job.job_id}`;
        
        const statusColor = job.status === 'completed' ? '#4CAF50' : job.status === 'failed' ? '#f44336' : job.status === 'running' ? '#2196F3' : '#ff9800';
        
        let html = `
            <div style="margin-bottom: 20px;">
                <div style="display: grid; grid-template-columns: 150px 1fr; gap: 10px; font-size: 14px;">
                    <div style="font-weight: bold;">Status:</div>
                    <div style="color: ${statusColor};">● ${job.status.toUpperCase()}</div>
                    
                    <div style="font-weight: bold;">Question:</div>
                    <div>${job.question}</div>
                    
                    <div style="font-weight: bold;">Created:</div>
                    <div>${new Date(job.created_at).toLocaleString()}</div>
                    
                    <div style="font-weight: bold;">Duration:</div>
                    <div>${job.processing_time_seconds ? job.processing_time_seconds.toFixed(2) + 's' : 'N/A'}</div>
                    
                    <div style="font-weight: bold;">Format:</div>
                    <div>${job.format_preference || 'json'}</div>
                </div>
            </div>`;
        
        // Render Request Metadata if available (Task 1.28)
        const hasRequestMeta = (
            job.request_source ||
            job.request_ip ||
            job.request_auth_method ||
            job.request_auth_identity ||
            job.request_user_agent
        );
        
        if (hasRequestMeta) {
            html += `
            <div style="margin-bottom: 20px; border: 1px solid var(--border); border-radius: 4px; overflow: hidden;">
                <div style="background: var(--bg-secondary); padding: 12px; font-weight: bold;">🔎 Request Metadata</div>
                <div style="padding: 12px; display: grid; grid-template-columns: 180px 1fr; gap: 8px; font-size: 13px; font-family: monospace;">
                    ${job.request_source ? `<div style="color: #999;">Source:</div><div>${escapeHtml(job.request_source)}</div>` : ''}
                    ${job.request_ip ? `<div style="color: #999;">IP:</div><div>${escapeHtml(job.request_ip)}</div>` : ''}
                    ${job.request_auth_method ? `<div style="color: #999;">Auth Method:</div><div>${escapeHtml(job.request_auth_method)}</div>` : ''}
                    ${job.request_auth_identity ? `<div style="color: #999;">Auth Identity:</div><div>${escapeHtml(job.request_auth_identity)}</div>` : ''}
                    ${job.request_user_agent ? `<div style="color: #999;">User Agent:</div><div>${escapeHtml(job.request_user_agent)}</div>` : ''}
                </div>
            </div>`;
        }
        
        // Add expandable Technical Details section
        if (configData) {
            html += `
            <div style="margin-bottom: 20px; border: 1px solid var(--border); border-radius: 4px; overflow: hidden;">
                <div onclick="document.getElementById('technicalDetails').style.display = document.getElementById('technicalDetails').style.display === 'none' ? 'block' : 'none'; this.querySelector('.expand-icon').textContent = document.getElementById('technicalDetails').style.display === 'none' ? '▶' : '▼';" 
                     style="background: var(--bg-secondary); padding: 12px; cursor: pointer; font-weight: bold; display: flex; justify-content: space-between;">
                    <span>🔧 Technical Details (System Prompt, LLM Config, Context)</span>
                    <span class="expand-icon">▶</span>
                </div>
                <div id="technicalDetails" style="display: none; padding: 15px; background: #0a0a14;">
                    ${configData.llm ? `
                    <div style="margin-bottom: 15px;">
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 8px;">⚙️ LLM Parameters:</div>
                        <div style="display: grid; grid-template-columns: 180px 1fr; gap: 8px; font-size: 13px; font-family: monospace;">
                            <div style="color: #999;">Model:</div><div>${configData.llm.model || 'N/A'}</div>
                            <div style="color: #999;">Temperature:</div><div>${configData.llm.temperature !== undefined ? configData.llm.temperature : 'N/A'}</div>
                            <div style="color: #999;">Max Tokens:</div><div>${configData.llm.max_tokens || 'N/A'}</div>
                            <div style="color: #999;">Query Timeout:</div><div>${configData.llm.query_timeout || 'N/A'} seconds</div>
                            <div style="color: #999;">Provider:</div><div>${configData.llm.provider || 'N/A'}</div>
                        </div>
                    </div>` : ''}
                    ${configData.agent && configData.agent.system_prompt ? `
                    <div style="margin-bottom: 15px;">
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 8px;">🤖 System Prompt:</div>
                        <div style="font-size: 11px; color: #999; margin-bottom: 5px;">
                            ${job.thinking && extractJSONFromText(job.thinking).length > 0 ? 
                                '📋 JSON Structured Query Process (Discovery → Tool Execution → SQL Generation)' : 
                                '📋 Standard Query Process'}
                        </div>
                        <pre style="background: #16213e; padding: 12px; border-radius: 4px; font-size: 11px; line-height: 1.5; max-height: 300px; overflow-y: auto; white-space: pre-wrap; word-wrap: break-word; border: 1px solid var(--border);">${escapeHtml(
                            job.thinking && extractJSONFromText(job.thinking).length > 0 && configData.agent.json_discovery_prompt ? 
                                configData.agent.json_discovery_prompt + '\n\n---\n\n' + (configData.agent.json_sql_generation_prompt || configData.agent.system_prompt) :
                                configData.agent.system_prompt
                        )}</pre>
                        <div style="margin-top: 5px; font-size: 11px; color: #999;">Length: ${configData.agent.system_prompt.length} characters</div>
                    </div>` : ''}
                    ${configData.context ? `
                    <div>
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 8px;">📊 Context Info:</div>
                        <div style="display: grid; grid-template-columns: 180px 1fr; gap: 8px; font-size: 13px; font-family: monospace;">
                            <div style="color: #999;">Query Method:</div><div>${job.thinking && extractJSONFromText(job.thinking).length > 0 ? 'JSON Structured (3-phase)' : 'Standard'}</div>
                            <div style="color: #999;">Tables Loaded:</div><div>${configData.context.tables_loaded || 'N/A'}</div>
                            <div style="color: #999;">Context TTL:</div><div>${configData.context.context_ttl || 'N/A'} seconds</div>
                            <div style="color: #999;">Max Records:</div><div>${configData.context.max_records || 'N/A'}</div>
                        </div>
                    </div>` : ''}
                </div>
            </div>`;}
        
        html += ``;
        
        if (job.sql_query) {
            html += `<div style="margin-bottom: 15px;">
                <div style="font-weight: bold; margin-bottom: 5px; display: flex; justify-content: space-between; align-items: center;">
                    <span>SQL Query:</span>
                    <button class="btn btn-secondary btn-small" onclick="copyResultToClipboard(\`${escapeHtml(job.sql_query).replace(/`/g, '\\`').replace(/\$/g, '\\$')}\`); showToast('SQL Query copied to clipboard', 'success');" style="font-size: 11px; padding: 4px 8px;">
                        📋 Copy
                    </button>
                </div>
                <pre style="background: #0a0a14; padding: 10px; border-radius: 4px; overflow-x: auto; font-size: 12px;">${escapeHtml(job.sql_query)}</pre>
            </div>`;
        }
        
        if (job.thinking) {
            // Check if thinking contains JSON
            const jsonMatches = extractJSONFromText(job.thinking);
            
            if (jsonMatches.length > 0) {
                // Render with JSON widgets
                html += `<div style="margin-bottom: 15px;">
                    <div style="font-weight: bold; margin-bottom: 5px;">Thinking:</div>
                    <div id="thinkingContainer" style="background: var(--bg-secondary); padding: 10px; border-radius: 4px; font-size: 13px;"></div>
                </div>`;
            } else {
                // Regular thinking display
                html += `<div style="margin-bottom: 15px;">
                    <div style="font-weight: bold; margin-bottom: 5px;">Thinking:</div>
                    <div id="thinkingContainer" style="background: var(--bg-secondary); padding: 10px; border-radius: 4px; font-size: 13px;"></div>
                </div>`;
            }
        }
        
        if (job.answer) {
            html += `<div style="margin-bottom: 15px;">
                <div style="font-weight: bold; margin-bottom: 5px;">Answer Preview:</div>
                <div id="answerPreviewContainer" style="background: var(--bg-secondary); padding: 10px; border-radius: 4px; font-size: 13px; max-height: 600px; overflow-y: auto; overflow-x: auto;"></div>
            </div>`;
        }
        
        // Display recommendations if available
        if (job.recommendations && job.recommendations.length > 0) {
            html += `<div style="margin-bottom: 15px; border: 1px solid #4CAF50; border-radius: 4px; padding: 10px; background: rgba(76, 175, 80, 0.1);">
                <div style="font-weight: bold; margin-bottom: 8px; color: #4CAF50;">💡 Query Refinement Suggestions:</div>
                <ul style="margin: 0; padding-left: 20px; font-size: 13px;">`;
            job.recommendations.forEach(rec => {
                html += `<li style="margin: 5px 0;">${escapeHtml(rec)}</li>`;
            });
            html += `</ul>
            </div>`;
        }
        
        if (job.error) {
            html += `<div style="margin-bottom: 15px;">
                <div style="font-weight: bold; margin-bottom: 5px; color: #f44336;">❌ Error:</div>
                <div style="background: #2b0d0d; padding: 10px; border-radius: 4px; color: #f44336; font-size: 13px;">${escapeHtml(job.error)}</div>
            </div>`;
        }
        
        // For failed jobs, show expandable detailed error analysis
        if (job.status === 'failed' && (job.thinking || job.sql_query || job.answer)) {
            html += `
            <div style="margin-bottom: 20px; border: 1px solid #f44336; border-radius: 4px; overflow: hidden;">
                <div onclick="document.getElementById('errorDetails').style.display = document.getElementById('errorDetails').style.display === 'none' ? 'block' : 'none'; this.querySelector('.expand-icon').textContent = document.getElementById('errorDetails').style.display === 'none' ? '▶' : '▼';" 
                     style="background: #2b0d0d; padding: 12px; cursor: pointer; font-weight: bold; display: flex; justify-content: space-between;">
                    <span>🔍 Detailed Error Analysis (LLM Thinking, Attempted SQL, Full Response)</span>
                    <span class="expand-icon">▶</span>
                </div>
                <div id="errorDetails" style="display: none; padding: 15px; background: #0a0a14;">
                    ${job.thinking ? `
                    <div style="margin-bottom: 15px;">
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 8px;">🤔 LLM Thinking Process:</div>
                        <div id="failedThinkingContainer" style="background: #16213e; padding: 12px; border-radius: 4px; font-size: 12px; line-height: 1.5; max-height: 400px; overflow-y: auto; white-space: pre-wrap; word-wrap: break-word; border: 1px solid var(--border);"></div>
                    </div>` : ''}
                    ${job.sql_query ? `
                    <div style="margin-bottom: 15px;">
                        <div style="font-weight: bold; color: #f44336; margin-bottom: 8px;">⚠️ Attempted SQL Query:</div>
                        <pre style="background: #2b0d0d; padding: 12px; border-radius: 4px; font-size: 11px; line-height: 1.5; max-height: 300px; overflow-y: auto; overflow-x: auto; border: 1px solid #f44336;">${escapeHtml(job.sql_query)}</pre>
                    </div>` : ''}
                    ${job.answer ? `
                    <div>
                        <div style="font-weight: bold; color: var(--primary); margin-bottom: 8px;">📄 Full LLM Response:</div>
                        <div id="failedAnswerContainer" style="background: #16213e; padding: 12px; border-radius: 4px; font-size: 12px; line-height: 1.5; max-height: 400px; overflow-y: auto; white-space: pre-wrap; word-wrap: break-word; border: 1px solid var(--border);"></div>
                    </div>` : ''}
                </div>
            </div>`;
        }
        
        // Add download all job details button
        html += `
            <div style="margin-top: 20px; padding-top: 15px; border-top: 1px solid var(--border);">
                <button class="btn btn-secondary" onclick="downloadAllJobDetails('${jobId}')" style="width: 100%;">
                    💾 Download All Job Details (JSON)
                </button>
            </div>`;
        
        modalContent.innerHTML = html;
        
        // Update download button label in View modal
        const downloadBtn = document.getElementById('btnDownloadJobDetails');
        if (downloadBtn) {
            const downloadLabel = job.format_preference === 'json' ? '💾 Download JSON' : 
                                job.format_preference === 'markdown' ? '💾 Download Markdown' : 
                                '💾 Download CSV';
            downloadBtn.textContent = downloadLabel;
        }
        
        // Render thinking based on format - detect and render JSON sections
        if (job.thinking) {
            const thinkingContainer = document.getElementById('thinkingContainer');
            if (thinkingContainer) {
                // Extract JSON from thinking text
                const jsonMatches = extractJSONFromText(job.thinking);
                
                if (jsonMatches.length > 0) {
                    // Split thinking into parts (text and JSON)
                    let parts = splitTextWithJSON(job.thinking, jsonMatches);
                    
                    // Track JSON object number separately (not array index)
                    let jsonObjectNumber = 0;
                    
                    parts.forEach((part, index) => {
                        if (part.isJSON) {
                            jsonObjectNumber++;
                            // Render JSON widget
                            const jsonWidget = createJSONWidget(part.json, part.rawText, jsonObjectNumber);
                            thinkingContainer.appendChild(jsonWidget);
                        } else {
                            // Render regular text (check for markdown)
                            const hasMarkdown = /(\*\*|__|###|##|#|\n-|\n\*|\[.*\]\(.*\))/.test(part.text);
                            if (hasMarkdown) {
                                const markdownDiv = document.createElement('div');
                                markdownDiv.className = 'markdown-content';
                                markdownDiv.innerHTML = marked.parse(part.text);
                                thinkingContainer.appendChild(markdownDiv);
                            } else {
                                const preElement = document.createElement('pre');
                                preElement.style.cssText = 'margin: 0; font-size: 13px; white-space: pre-wrap; word-wrap: break-word;';
                                preElement.textContent = part.text;
                                thinkingContainer.appendChild(preElement);
                            }
                        }
                    });
                } else {
                    // No JSON found, render normally
                    const hasMarkdown = /(\*\*|__|###|##|#|\n-|\n\*|\[.*\]\(.*\))/.test(job.thinking);
                    
                    if (hasMarkdown || job.format_preference === 'markdown') {
                        // Render as markdown with styling
                        const markdownDiv = document.createElement('div');
                        markdownDiv.className = 'markdown-content';
                        markdownDiv.innerHTML = marked.parse(job.thinking);
                        thinkingContainer.appendChild(markdownDiv);
                    } else {
                        // Plain text with line breaks preserved
                        const preElement = document.createElement('pre');
                        preElement.style.cssText = 'margin: 0; font-size: 13px; white-space: pre-wrap; word-wrap: break-word;';
                        preElement.textContent = job.thinking;
                        thinkingContainer.appendChild(preElement);
                    }
                }
            }
        }
        
        // Render failed job error details (thinking and answer) - also with JSON widgets
        if (job.status === 'failed') {
            if (job.thinking) {
                const failedThinkingContainer = document.getElementById('failedThinkingContainer');
                if (failedThinkingContainer) {
                    const jsonMatches = extractJSONFromText(job.thinking);
                    
                    if (jsonMatches.length > 0) {
                        const parts = splitTextWithJSON(job.thinking, jsonMatches);
                        let jsonObjectNumber = 0;
                        parts.forEach((part, index) => {
                            if (part.isJSON) {
                                jsonObjectNumber++;
                                const jsonWidget = createJSONWidget(part.json, part.rawText, jsonObjectNumber);
                                failedThinkingContainer.appendChild(jsonWidget);
                            } else {
                                const hasMarkdown = /(\*\*|__|###|##|#|\n-|\n\*|\[.*\]\(.*\))/.test(part.text);
                                if (hasMarkdown) {
                                    const markdownDiv = document.createElement('div');
                                    markdownDiv.className = 'markdown-content';
                                    markdownDiv.innerHTML = marked.parse(part.text);
                                    failedThinkingContainer.appendChild(markdownDiv);
                                } else {
                                    const preElement = document.createElement('pre');
                                    preElement.style.cssText = 'margin: 0; font-size: 12px; white-space: pre-wrap; word-wrap: break-word;';
                                    preElement.textContent = part.text;
                                    failedThinkingContainer.appendChild(preElement);
                                }
                            }
                        });
                    } else {
                        const hasMarkdown = /(\*\*|__|###|##|#|\n-|\n\*|\[.*\]\(.*\))/.test(job.thinking);
                        if (hasMarkdown) {
                            const markdownDiv = document.createElement('div');
                            markdownDiv.className = 'markdown-content';
                            markdownDiv.innerHTML = marked.parse(job.thinking);
                            failedThinkingContainer.appendChild(markdownDiv);
                        } else {
                            failedThinkingContainer.textContent = job.thinking;
                        }
                    }
                }
            }
            
            if (job.answer) {
                const failedAnswerContainer = document.getElementById('failedAnswerContainer');
                if (failedAnswerContainer) {
                    const hasMarkdown = /(\*\*|__|###|##|#|\n-|\n\*|\[.*\]\(.*\))/.test(job.answer);
                    if (hasMarkdown) {
                        const markdownDiv = document.createElement('div');
                        markdownDiv.className = 'markdown-content';
                        markdownDiv.innerHTML = marked.parse(job.answer);
                        failedAnswerContainer.appendChild(markdownDiv);
                    } else {
                        failedAnswerContainer.textContent = job.answer;
                    }
                }
            }
        }
        
        // Render answer preview - fetch formatted JSON from result endpoint
        // IMPORTANT: This runs AFTER innerHTML is set so container exists in DOM
        if (job.answer && job.status === 'completed') {
            const container = document.getElementById('answerPreviewContainer');
            if (container) {
                // Show loading message
                container.textContent = 'Loading result...';
                
                // Fetch JSON formatted result from /result endpoint
                try {
                    const resultData = await apiRequest(`/api/v1/jobs/${jobId}/result?format=json`);
                    const formattedResult = resultData.result;
                    
                    // Clear loading message
                    container.textContent = '';
                    
                    // First, try to parse as complete JSON (could be array or object)
                    try {
                        const parsed = JSON.parse(formattedResult);
                        
                        // If it's a valid JSON array or object, show it as a single widget
                        if (Array.isArray(parsed) || (typeof parsed === 'object' && parsed !== null)) {
                            const jsonFormatted = JSON.stringify(parsed, null, 2);
                            const jsonWidget = createJSONWidget(parsed, jsonFormatted, 1);
                            container.appendChild(jsonWidget);
                        } else {
                            // Not an object/array, show as text
                            const preElement = document.createElement('pre');
                            preElement.style.cssText = 'margin: 0; font-size: 13px; white-space: pre-wrap; word-wrap: break-word;';
                            preElement.textContent = formattedResult;
                            container.appendChild(preElement);
                        }
                    } catch (e) {
                        // Not valid complete JSON, check if it contains JSON objects embedded in text
                        const jsonMatches = extractJSONFromText(formattedResult);
                        
                        if (jsonMatches.length > 0) {
                            // Split answer into parts (text and JSON)
                            const parts = splitTextWithJSON(formattedResult, jsonMatches);
                            let jsonObjectNumber = 0;
                            
                            parts.forEach((part) => {
                                if (part.isJSON) {
                                    jsonObjectNumber++;
                                    const jsonWidget = createJSONWidget(part.json, part.rawText, jsonObjectNumber);
                                    container.appendChild(jsonWidget);
                                } else {
                                    // Only show text if it's not just brackets, commas, or whitespace
                                    const cleanedText = part.text.replace(/^[\s\[\],]*|[\s\[\],]*$/g, '');
                                    if (cleanedText.trim()) {
                                        const preElement = document.createElement('pre');
                                        preElement.style.cssText = 'margin: 0; font-size: 13px; white-space: pre-wrap; word-wrap: break-word;';
                                        preElement.textContent = part.text;
                                        container.appendChild(preElement);
                                    }
                                }
                            });
                        } else {
                            // No JSON found, show as plain text
                            const preElement = document.createElement('pre');
                            preElement.style.cssText = 'margin: 0; font-size: 13px; white-space: pre-wrap; word-wrap: break-word;';
                            preElement.textContent = formattedResult.substring(0, 2000);
                            container.appendChild(preElement);
                        }
                    }
                } catch (error) {
                    container.textContent = `Error loading result: ${error.message}`;
                }
            }
        } else if (job.answer) {
            // For non-completed jobs or failed jobs, show full answer as markdown
            const container = document.getElementById('answerPreviewContainer');
            if (container) {
                // Check if answer contains markdown formatting
                if (job.answer.includes('###') || job.answer.includes('**')) {
                    // Render as markdown-like text (preserve formatting)
                    const preElement = document.createElement('pre');
                    preElement.style.cssText = 'margin: 0; font-size: 13px; white-space: pre-wrap; word-wrap: break-word; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; line-height: 1.6;';
                    preElement.textContent = job.answer;
                    container.appendChild(preElement);
                } else {
                    // Plain text
                    const preElement = document.createElement('pre');
                    preElement.style.cssText = 'margin: 0; font-size: 13px; white-space: pre-wrap; word-wrap: break-word;';
                    preElement.textContent = job.answer.substring(0, 500) + (job.answer.length > 500 ? '...' : '');
                    container.appendChild(preElement);
                }
            }
        }
        
        modal.style.display = 'block';
    } catch (error) {
        console.error('Error in viewJobDetails:', error);
        showToast(`Error loading job details: ${error.message}`, 'error');
    }
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// NOTE: viewJobResult is DEPRECATED - use showResultModal instead
// viewJobResult has been removed in favor of the new Result Modal architecture
// that uses the /jobs/{job_id}/result?format=X endpoint for on-demand formatting

async function stopJob(jobId) {
    // Show confirmation modal instead of popup
    showConfirmModal(
        'Stop Job',
        `Stop job ${jobId}?`,
        async () => {
            try {
                await apiRequest(`/api/v1/jobs/${jobId}/stop`, { method: 'POST' });
                showToast(`Job ${jobId} stopped`, 'success');
                await loadJobs();
            } catch (error) {
                showToast(`Error stopping job: ${error.message}`, 'error');
            }
        }
    );
}

async function deleteJob(jobId) {
    // Show confirmation modal instead of popup
    showConfirmModal(
        'Delete Job',
        `Delete job ${jobId}? This cannot be undone.`,
        async () => {
            try {
                console.log('Deleting job:', jobId);
                await apiRequest(`/api/v1/jobs/${jobId}`, { method: 'DELETE' });
                showToast(`Job ${jobId} deleted`, 'success');
                
                // Close modal if open
                const modal = document.getElementById('jobDetailsModal');
                if (modal) modal.style.display = 'none';
                
                // Refresh jobs list immediately
                console.log('Refreshing jobs list after deletion...');
                await loadJobs();
                
                // Also refresh activity counts
                if (typeof refreshActivity === 'function') {
                    refreshActivity();
                }
            } catch (error) {
                console.error('Error deleting job:', error);
                showToast(`Error deleting job: ${error.message}`, 'error');
            }
        }
    );
}

function copyResultToClipboard(text) {
    if (!text) {
        showToast('Nothing to copy', 'error');
        return;
    }
    
    // Use modern clipboard API
    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text)
            .then(() => showToast('Copied to clipboard', 'success'))
            .catch(err => {
                console.error('Failed to copy:', err);
                showToast('Failed to copy to clipboard', 'error');
            });
    } else {
        // Fallback for older browsers
        const textarea = document.createElement('textarea');
        textarea.value = text;
        textarea.style.position = 'fixed';
        textarea.style.opacity = '0';
        document.body.appendChild(textarea);
        textarea.select();
        try {
            document.execCommand('copy');
            showToast('Copied to clipboard', 'success');
        } catch (err) {
            showToast('Failed to copy to clipboard', 'error');
        }
        document.body.removeChild(textarea);
    }
}

function downloadResultText(jobId, text) {
    if (!text) {
        showToast('Nothing to download', 'error');
        return;
    }
    
    try {
        const blob = new Blob([text], { type: 'text/plain' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${jobId}_result.txt`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
        showToast('Result downloaded', 'success');
    } catch (error) {
        console.error('Download error:', error);
        showToast('Failed to download result', 'error');
    }
}

async function submitNewQuery() {
    console.log('submitNewQuery called');
    
    const queryInput = document.getElementById('queryInput');
    const useHistory = document.getElementById('useHistory');
    const submitBtn = document.getElementById('submitQueryBtn');
    
    if (!queryInput) {
        showToast('Form elements not found', 'error');
        console.error('Missing form elements');
        return;
    }
    
    const question = queryInput.value.trim();
    if (!question) {
        showToast('Please enter a question', 'warning');
        return;
    }
    
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Submitting...';
    }
    
    try {
        const payload = {
            question: question,
            use_history: useHistory ? useHistory.checked : true
            // NOTE: format_preference removed - format is selected when viewing results
        };
        
        console.log('Submitting query:', payload);
        showToast('Submitting query...', 'info', 2000);
        
        const response = await apiRequest('/api/v1/query', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(payload)
        });
        
        console.log('Query response:', response);
        showToast(`Query submitted! Job ID: ${response.job_id}`, 'success');
        queryInput.value = '';
        
        // Switch to jobs panel and refresh
        switchPanel('jobs');
        showSubmittedJobPlaceholder(response.job_id, question);
        setTimeout(() => loadJobs(), 1000);
    } catch (error) {
        console.error('Error submitting query:', error);
        showToast(`Error: ${error.message}`, 'error');
    } finally {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Submit Query';
        }
    }
}

// Global variable to store current job ID for result modal
let currentResultJobId = null;

/**
 * Show result modal with format selector
 */
async function showResultModal(jobId) {
    currentResultJobId = jobId;
    const modal = document.getElementById('resultModal');
    if (modal) {
        modal.style.display = 'block';
        // Load with default JSON format
        document.getElementById('resultFormatSelector').value = 'json';
        await updateResultDisplay();
    }
}

/**
 * Close result modal
 */
function closeResultModal() {
    const modal = document.getElementById('resultModal');
    if (modal) {
        modal.style.display = 'none';
        currentResultJobId = null;
    }
}

/**
 * Update result display based on selected format
 */
async function updateResultDisplay() {
    if (!currentResultJobId) {
        showToast('No job selected', 'error');
        return;
    }
    
    const formatSelector = document.getElementById('resultFormatSelector');
    const resultContent = document.getElementById('resultContent');
    const format = formatSelector ? formatSelector.value : 'json';
    
    if (!resultContent) {
        console.error('Result content element not found');
        return;
    }
    
    try {
        resultContent.textContent = 'Loading...';
        
        // Fetch result with selected format
        const response = await apiRequest(`/api/v1/jobs/${currentResultJobId}/result?format=${format}`);
        
        if (response.result) {
            // Display the formatted result
            if (format === 'markdown') {
                // Render markdown as HTML
                const markdownDiv = document.createElement('div');
                markdownDiv.className = 'markdown-content';
                markdownDiv.innerHTML = marked.parse(response.result);
                resultContent.innerHTML = '';
                resultContent.appendChild(markdownDiv);
            } else {
                // Display as pre-formatted text for JSON, Table, CSV
                resultContent.textContent = response.result;
            }
        } else {
            resultContent.textContent = 'No result available';
        }
    } catch (error) {
        console.error('Error updating result display:', error);
        resultContent.textContent = `Error: ${error.message}`;
        showToast('Error loading result', 'error');
    }
}

/**
 * Download current result in selected format
 */
async function downloadCurrentResult() {
    if (!currentResultJobId) {
        showToast('No job selected', 'error');
        return;
    }
    
    const formatSelector = document.getElementById('resultFormatSelector');
    const format = formatSelector ? formatSelector.value : 'json';
    
    try {
        // Fetch result with selected format
        const response = await apiRequest(`/api/v1/jobs/${currentResultJobId}/result?format=${format}`);
        
        if (response.result) {
            // Determine MIME type and file extension
            let mimeType, extension;
            switch (format) {
                case 'json':
                    mimeType = 'application/json';
                    extension = 'json';
                    break;
                case 'markdown':
                    mimeType = 'text/markdown';
                    extension = 'md';
                    break;
                case 'csv':
                    mimeType = 'text/csv';
                    extension = 'csv';
                    break;
                case 'table':
                    mimeType = 'text/plain';
                    extension = 'txt';
                    break;
                default:
                    mimeType = 'text/plain';
                    extension = 'txt';
            }
            
            // Create blob and download
            const blob = new Blob([response.result], { type: mimeType });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `${currentResultJobId}.${extension}`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
            
            showToast(`Downloaded as ${extension.toUpperCase()}`, 'success');
        } else {
            showToast('No result available to download', 'error');
        }
    } catch (error) {
        console.error('Error downloading result:', error);
        showToast(`Error downloading: ${error.message}`, 'error');
    }
}

// Make functions globally available
window.showResultModal = showResultModal;
window.closeResultModal = closeResultModal;
window.updateResultDisplay = updateResultDisplay;
window.downloadCurrentResult = downloadCurrentResult;

/**
 * Extract JSON objects/arrays from text
 */
function extractJSONFromText(text) {
    if (!text || typeof text !== 'string') {
        return [];
    }
    
    const jsonMatches = [];
    let i = 0;
    
    while (i < text.length) {
        // Find start of potential JSON object (starts with {)
        if (text[i] === '{') {
            const start = i;
            let braceCount = 0;
            let inString = false;
            let escapeNext = false;
            let foundComplete = false;
            
            // Track braces to find complete JSON object
            for (let j = i; j < text.length; j++) {
                const char = text[j];
                
                if (escapeNext) {
                    escapeNext = false;
                    continue;
                }
                
                if (char === '\\') {
                    escapeNext = true;
                    continue;
                }
                
                if (char === '"' && !escapeNext) {
                    inString = !inString;
                    continue;
                }
                
                if (inString) continue;
                
                if (char === '{') {
                    braceCount++;
                } else if (char === '}') {
                    braceCount--;
                    if (braceCount === 0) {
                        // Found complete JSON object
                        let jsonStart = start;
                        let jsonEnd = j + 1;
                        let jsonStr = text.substring(start, j + 1);
                        
                        // Check if JSON is inside an array [ {...} ]
                        // If so, skip this object - we don't want to extract objects that are array elements
                        let isInsideArray = false;
                        if (start > 0 && text[start - 1] === '[') {
                            // Look backwards to find the opening bracket
                            let bracketPos = start - 1;
                            // Check if there's only whitespace/colon between bracket and JSON
                            const between = text.substring(bracketPos + 1, start);
                            if (/^[\s:]*$/.test(between)) {
                                // Check if there's a closing bracket after this JSON
                                if (j + 1 < text.length) {
                                    // Look forwards for closing bracket
                                    for (let k = j + 1; k < text.length && k < j + 10; k++) {
                                        if (text[k] === ']') {
                                            const afterBetween = text.substring(j + 1, k);
                                            if (/^[\s,]*$/.test(afterBetween)) {
                                                isInsideArray = true;
                                                break;
                                            }
                                        } else if (!/\s/.test(text[k]) && text[k] !== ',') {
                                            break;
                                        }
                                    }
                                }
                            }
                        }
                        
                        // Skip objects that are inside arrays - we only want standalone JSON objects
                        if (isInsideArray) {
                            foundComplete = true;
                            i = j + 1; // Move past this JSON object
                            break;
                        }
                        
                        try {
                            const parsed = JSON.parse(jsonStr);
                            // Only add if it's a valid object (not array wrapper)
                            if (typeof parsed === 'object' && parsed !== null && !Array.isArray(parsed)) {
                                jsonMatches.push({
                                    start: jsonStart,
                                    end: jsonEnd,
                                    text: jsonStr,
                                    parsed: parsed
                                });
                            }
                            foundComplete = true;
                            i = j + 1; // Move past this JSON object
                            break;
                        } catch (e) {
                            // Not valid JSON, continue searching
                            i++;
                            break;
                        }
                    }
                }
            }
            
            if (!foundComplete) {
                i++;
            }
        } else {
            i++;
        }
    }
    
    // Sort matches by start position to ensure correct order
    jsonMatches.sort((a, b) => a.start - b.start);
    
    // Remove overlapping matches (keep the first one)
    const filteredMatches = [];
    let lastEnd = -1;
    for (const match of jsonMatches) {
        if (match.start >= lastEnd) {
            filteredMatches.push(match);
            lastEnd = match.end;
        }
    }
    
    return filteredMatches;
}

/**
 * Split text into parts (text and JSON)
 */
function splitTextWithJSON(text, jsonMatches) {
    const parts = [];
    let lastIndex = 0;
    
    jsonMatches.forEach(match => {
        // Check if JSON is wrapped in array brackets [ {...} ]
        // Look for opening bracket before and closing bracket after
        let bracketStart = -1;
        let bracketEnd = -1;
        
        // Check for opening bracket before JSON
        if (match.start > 0) {
            // Look backwards for opening bracket with only whitespace/colon between
            for (let i = match.start - 1; i >= 0 && i >= match.start - 10; i--) {
                if (text[i] === '[') {
                    // Check if there's only whitespace/colon between bracket and JSON
                    const between = text.substring(i + 1, match.start);
                    if (/^[\s:]*$/.test(between)) {
                        bracketStart = i;
                        break;
                    }
                } else if (!/\s/.test(text[i]) && text[i] !== ':') {
                    break; // Found non-whitespace, stop looking
                }
            }
        }
        
        // Check for closing bracket after JSON
        if (match.end < text.length) {
            // Look forwards for closing bracket with only whitespace/comma between
            for (let i = match.end; i < text.length && i < match.end + 10; i++) {
                if (text[i] === ']') {
                    // Check if there's only whitespace/comma between JSON and bracket
                    const between = text.substring(match.end, i);
                    if (/^[\s,]*$/.test(between)) {
                        bracketEnd = i + 1;
                        break;
                    }
                } else if (!/\s/.test(text[i]) && text[i] !== ',') {
                    break; // Found non-whitespace, stop looking
                }
            }
        }
        
        // Add text before JSON (excluding brackets if found)
        const textStart = bracketStart >= 0 ? bracketStart : match.start;
        if (textStart > lastIndex) {
            const textPart = text.substring(lastIndex, textStart);
            if (textPart.trim()) {
                parts.push({ text: textPart, isJSON: false });
            }
        }
        
        // Add JSON (skip the brackets)
        parts.push({ json: match.parsed, rawText: match.text, isJSON: true });
        
        // Move past JSON and any closing bracket
        lastIndex = bracketEnd >= 0 ? bracketEnd : match.end;
    });
    
    // Add remaining text (excluding any trailing brackets)
    if (lastIndex < text.length) {
        let textPart = text.substring(lastIndex);
        // Remove leading bracket/comma/whitespace if it's just formatting
        textPart = textPart.replace(/^[\s\[\],]+/, '');
        if (textPart.trim()) {
            parts.push({ text: textPart, isJSON: false });
        }
    }
    
    return parts;
}

/**
 * Create JSON widget with structured view, copy, and download buttons
 */
function createJSONWidget(jsonObj, rawJson, index) {
    const widget = document.createElement('div');
    widget.className = 'json-widget';
    widget.style.cssText = 'margin: 10px 0; border: 1px solid var(--border); border-radius: 4px; overflow: hidden;';
    
    const header = document.createElement('div');
    header.style.cssText = 'background: var(--bg-tertiary); padding: 8px 12px; display: flex; justify-content: space-between; align-items: center; cursor: pointer;';
    
    const title = document.createElement('span');
    title.style.cssText = 'font-weight: bold; color: var(--primary);';
    title.textContent = `📋 JSON Object ${index + 1}`;
    header.appendChild(title);
    
    const buttons = document.createElement('div');
    buttons.style.cssText = 'display: flex; gap: 8px;';
    
    const copyBtn = document.createElement('button');
    copyBtn.className = 'btn btn-secondary btn-small';
    copyBtn.textContent = '📋 Copy';
    copyBtn.onclick = (e) => {
        e.stopPropagation();
        copyResultToClipboard(rawJson);
    };
    buttons.appendChild(copyBtn);
    
    const downloadBtn = document.createElement('button');
    downloadBtn.className = 'btn btn-secondary btn-small';
    downloadBtn.textContent = '💾 Download';
    downloadBtn.onclick = (e) => {
        e.stopPropagation();
        const blob = new Blob([rawJson], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${window.currentJobId || 'job'}_json_${index + 1}.json`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
        showToast('JSON downloaded', 'success');
    };
    buttons.appendChild(downloadBtn);
    
    const expandIcon = document.createElement('span');
    expandIcon.textContent = '▼';
    expandIcon.style.cssText = 'font-size: 12px; color: var(--text-secondary);';
    buttons.appendChild(expandIcon);
    
    header.appendChild(buttons);
    
    const content = document.createElement('div');
    content.className = 'json-content';
    content.style.cssText = 'padding: 12px; background: #0a0a14; max-height: 400px; overflow-y: auto; font-family: monospace; font-size: 12px;';
    
    // Render structured JSON view
    const jsonView = renderStructuredJSON(jsonObj);
    content.appendChild(jsonView);
    
    // Toggle expand/collapse
    header.onclick = () => {
        const isExpanded = content.style.display !== 'none';
        content.style.display = isExpanded ? 'none' : 'block';
        expandIcon.textContent = isExpanded ? '▶' : '▼';
    };
    
    widget.appendChild(header);
    widget.appendChild(content);
    
    return widget;
}

/**
 * Render structured JSON view
 */
function renderStructuredJSON(obj, depth = 0) {
    const container = document.createElement('div');
    container.style.cssText = `padding-left: ${depth * 20}px;`;
    
    if (Array.isArray(obj)) {
        obj.forEach((item, index) => {
            const itemDiv = document.createElement('div');
            itemDiv.style.cssText = 'margin: 4px 0;';
            
            const keySpan = document.createElement('span');
            keySpan.style.cssText = 'color: #4CAF50;';
            keySpan.textContent = `[${index}]`;
            itemDiv.appendChild(keySpan);
            
            if (typeof item === 'object' && item !== null) {
                itemDiv.appendChild(renderStructuredJSON(item, depth + 1));
            } else {
                const valueSpan = document.createElement('span');
                valueSpan.style.cssText = 'color: #FFC107; margin-left: 8px;';
                valueSpan.textContent = formatJSONValue(item);
                itemDiv.appendChild(valueSpan);
            }
            
            container.appendChild(itemDiv);
        });
    } else if (typeof obj === 'object' && obj !== null) {
        Object.keys(obj).forEach(key => {
            const itemDiv = document.createElement('div');
            itemDiv.style.cssText = 'margin: 4px 0;';
            
            const keySpan = document.createElement('span');
            keySpan.style.cssText = 'color: #2196F3;';
            keySpan.textContent = `"${key}":`;
            itemDiv.appendChild(keySpan);
            
            if (typeof obj[key] === 'object' && obj[key] !== null) {
                itemDiv.appendChild(renderStructuredJSON(obj[key], depth + 1));
            } else {
                const valueSpan = document.createElement('span');
                valueSpan.style.cssText = 'color: #FFC107; margin-left: 8px;';
                valueSpan.textContent = formatJSONValue(obj[key]);
                itemDiv.appendChild(valueSpan);
            }
            
            container.appendChild(itemDiv);
        });
    } else {
        const valueSpan = document.createElement('span');
        valueSpan.style.cssText = 'color: #FFC107;';
        valueSpan.textContent = formatJSONValue(obj);
        container.appendChild(valueSpan);
    }
    
    return container;
}

/**
 * Format JSON value for display
 */
function formatJSONValue(value) {
    if (value === null) return 'null';
    if (value === undefined) return 'undefined';
    if (typeof value === 'string') return `"${value}"`;
    return String(value);
}

/**
 * Download all job details as JSON
 */
async function downloadAllJobDetails(jobId) {
    try {
        const job = await apiRequest(`/api/v1/jobs/${jobId}`);
        const jsonStr = JSON.stringify(job, null, 2);
        const blob = new Blob([jsonStr], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${jobId}_full_details.json`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
        showToast('Job details downloaded', 'success');
    } catch (error) {
        console.error('Error downloading job details:', error);
        showToast(`Error: ${error.message}`, 'error');
    }
}

// Make functions globally available
window.downloadAllJobDetails = downloadAllJobDetails;

console.log('✓ Jobs module loaded');
