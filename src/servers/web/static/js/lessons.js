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

/**
 * Lessons Panel - Display Query Learning Knowledge Base (Task 1.22)
 */

// Global state
let currentLessons = null;
let lessonsRefreshInterval = null;

/**
 * Initialize lessons panel
 */
function initLessonsPanel() {
    console.log('[Lessons] Initializing lessons panel');
    loadLessons();
    
    // Auto-refresh every 30 seconds when panel is visible
    if (lessonsRefreshInterval) {
        clearInterval(lessonsRefreshInterval);
    }
    lessonsRefreshInterval = setInterval(() => {
        const panel = document.getElementById('panelLessons');
        if (panel && panel.classList.contains('active')) {
            loadLessons(true); // Silent refresh
        }
    }, 30000);
}

/**
 * Load lessons from the API
 */
async function loadLessons(silent = false) {
    if (!silent) {
        document.getElementById('lessonsContainer').innerHTML = '<loading>Loading lessons...</loading>';
    }
    
    try {
        // Check if lessons file exists by trying to fetch it
        const response = await fetch('/api/v1/lessons', {
            headers: { 'X-API-Key': API_KEY }
        });
        
        if (!response.ok) {
            if (response.status === 404) {
                displayNoLessons();
                return;
            }
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        const lessons = await response.json();
        currentLessons = lessons;
        renderLessons(lessons);
        
    } catch (error) {
        console.error('[Lessons] Failed to load:', error);
        if (!silent) {
            displayLessonsError(error.message);
        }
    }
}

/**
 * Display message when no lessons exist yet
 */
function displayNoLessons() {
    const container = document.getElementById('lessonsContainer');
    container.innerHTML = `
        <div style="text-align: center; padding: 60px 20px;">
            <div style="font-size: 64px; margin-bottom: 20px; opacity: 0.3;">📚</div>
            <h3 style="color: var(--text-secondary); margin-bottom: 15px;">No Lessons Yet</h3>
            <p style="color: var(--text-tertiary); max-width: 500px; margin: 0 auto 20px;">
                The lessons system will start learning from your queries once enabled.
                Run some queries to build the knowledge base!
            </p>
            <div style="padding: 15px; background: var(--bg-tertiary); border-radius: 8px; max-width: 600px; margin: 0 auto; text-align: left;">
                <p style="margin: 0 0 10px 0; font-weight: bold; color: var(--text-primary);">To enable learning:</p>
                <ol style="margin: 0; padding-left: 20px; color: var(--text-secondary);">
                    <li>Set <code>CLOUD_DOG__LEARNING__ENABLED=TRUE</code> in your env file</li>
                    <li>Restart the API server</li>
                    <li>Submit queries through the system</li>
                    <li>Watch this page to see lessons accumulate!</li>
                </ol>
            </div>
        </div>
    `;
}

/**
 * Display error loading lessons
 */
function displayLessonsError(errorMsg) {
    const container = document.getElementById('lessonsContainer');
    container.innerHTML = `
        <div style="padding: 20px; background: var(--bg-error); border-left: 4px solid #f44336; border-radius: 4px;">
            <h3 style="color: #f44336; margin-top: 0;">❌ Error Loading Lessons</h3>
            <p style="color: var(--text-secondary); margin-bottom: 10px;">${errorMsg}</p>
            <button class="btn" onclick="loadLessons()">Retry</button>
        </div>
    `;
}

/**
 * Render the lessons knowledge base
 */
function renderLessons(lessons) {
    const container = document.getElementById('lessonsContainer');
    
    // Extract counts
    const queryCount = Object.keys(lessons.queries || {}).length;
    const databaseCount = Object.keys(lessons.database || {}).length;
    const tableCount = Object.keys(lessons.tables || {}).length;
    const totalLessons = queryCount + databaseCount + tableCount;
    
    if (totalLessons === 0) {
        displayNoLessons();
        return;
    }
    
    // Build HTML
    let html = `
        <div style="margin-bottom: 25px;">
            <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-bottom: 20px;">
                <div style="padding: 20px; background: var(--bg-tertiary); border-radius: 8px; border-left: 4px solid #4caf50;">
                    <div style="font-size: 32px; font-weight: bold; color: #4caf50;">${totalLessons}</div>
                    <div style="color: var(--text-secondary); font-size: 14px;">Total Lessons</div>
                </div>
                <div style="padding: 20px; background: var(--bg-tertiary); border-radius: 8px; border-left: 4px solid #2196f3;">
                    <div style="font-size: 32px; font-weight: bold; color: #2196f3;">${queryCount}</div>
                    <div style="color: var(--text-secondary); font-size: 14px;">Query Patterns</div>
                </div>
                <div style="padding: 20px; background: var(--bg-tertiary); border-radius: 8px; border-left: 4px solid #ff9800;">
                    <div style="font-size: 32px; font-weight: bold; color: #ff9800;">${databaseCount}</div>
                    <div style="color: var(--text-secondary); font-size: 14px;">Database Lessons</div>
                </div>
                <div style="padding: 20px; background: var(--bg-tertiary); border-radius: 8px; border-left: 4px solid #9c27b0;">
                    <div style="font-size: 32px; font-weight: bold; color: #9c27b0;">${tableCount}</div>
                    <div style="color: var(--text-secondary); font-size: 14px;">Table Lessons</div>
                </div>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: center; padding: 15px; background: var(--bg-tertiary); border-radius: 8px;">
                <div>
                    <div style="font-size: 12px; color: var(--text-tertiary);">Version: ${lessons.version || 'N/A'}</div>
                    <div style="font-size: 12px; color: var(--text-tertiary);">Last Updated: ${formatTimestamp(lessons.last_updated)}</div>
                    <div style="font-size: 12px; color: var(--text-tertiary);">Context Hash: ${(lessons.context_version_hash || 'N/A').substring(0, 8)}...</div>
                </div>
                <button class="btn" onclick="loadLessons()" style="padding: 8px 16px;">🔄 Refresh</button>
            </div>
        </div>
    `;
    
    // Query Lessons Section
    if (queryCount > 0) {
        html += renderQueryLessons(lessons.queries);
    }
    
    // Database Lessons Section
    if (databaseCount > 0) {
        html += renderDatabaseLessons(lessons.database);
    }
    
    // Table Lessons Section
    if (tableCount > 0) {
        html += renderTableLessons(lessons.tables);
    }
    
    container.innerHTML = html;
}

/**
 * Render Query/Phrase Lessons
 */
function renderQueryLessons(queries) {
    let html = `
        <div style="margin-bottom: 30px;">
            <h3 style="color: var(--text-primary); border-bottom: 2px solid var(--border); padding-bottom: 10px; margin-bottom: 20px;">
                🔍 Query Patterns & Phrases
            </h3>
    `;
    
    for (const [key, lesson] of Object.entries(queries)) {
        const confidence = lesson.metadata.confidence;
        const confidenceColor = confidence === 'confirmed' ? '#4caf50' : confidence === 'questionable' ? '#ff9800' : '#f44336';
        const confidenceBadge = `<span style="display: inline-block; padding: 3px 8px; border-radius: 3px; font-size: 11px; background: ${confidenceColor}20; color: ${confidenceColor};">${confidence.toUpperCase()}</span>`;
        
        html += `
            <div style="margin-bottom: 15px; padding: 15px; background: var(--bg-tertiary); border-radius: 8px; border-left: 4px solid #2196f3;">
                <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 10px;">
                    <div>
                        <strong style="color: var(--text-primary); font-size: 16px;">${escapeHtml(lesson.query_pattern)}</strong>
                        ${confidenceBadge}
                    </div>
                    <div style="font-size: 11px; color: var(--text-tertiary); text-align: right;">
                        <div>Modified: ${formatTimestamp(lesson.metadata.modified_at)}</div>
                        <div>${lesson.metadata.source_job_ids.length} job(s)</div>
                    </div>
                </div>
                
                ${lesson.mapped_tables.length > 0 ? `
                    <div style="margin-bottom: 8px;">
                        <span style="color: var(--text-secondary); font-size: 13px;">📊 Tables: </span>
                        <span style="color: var(--text-primary);">${lesson.mapped_tables.join(', ')}</span>
                    </div>
                ` : ''}
                
                ${lesson.synonyms && lesson.synonyms.length > 0 ? `
                    <div style="margin-bottom: 8px;">
                        <span style="color: var(--text-secondary); font-size: 13px;">🔤 Synonyms: </span>
                        <span style="color: var(--text-primary);">${lesson.synonyms.join(', ')}</span>
                    </div>
                ` : ''}
                
                ${lesson.success_examples.length > 0 ? `
                    <details style="margin-top: 10px;">
                        <summary style="cursor: pointer; color: #4caf50; font-size: 13px;">✅ ${lesson.success_examples.length} Successful Example(s)</summary>
                        <div style="margin-top: 10px; padding-left: 15px;">
                            ${lesson.success_examples.map(ex => `
                                <div style="margin-bottom: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 4px;">
                                    <div style="color: var(--text-secondary); font-size: 12px; margin-bottom: 5px;">Q: ${escapeHtml(ex.question)}</div>
                                    <div style="color: var(--text-tertiary); font-size: 11px; font-family: monospace; max-height: 60px; overflow: hidden;">SQL: ${escapeHtml(ex.sql.substring(0, 100))}...</div>
                                </div>
                            `).join('')}
                        </div>
                    </details>
                ` : ''}
                
                ${lesson.failed_attempts.length > 0 ? `
                    <details style="margin-top: 10px;">
                        <summary style="cursor: pointer; color: #f44336; font-size: 13px;">❌ ${lesson.failed_attempts.length} Failed Attempt(s)</summary>
                        <div style="margin-top: 10px; padding-left: 15px;">
                            ${lesson.failed_attempts.map(ex => `
                                <div style="margin-bottom: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 4px; border-left: 3px solid #f44336;">
                                    <div style="color: var(--text-secondary); font-size: 12px; margin-bottom: 5px;">Q: ${escapeHtml(ex.question)}</div>
                                    <div style="color: #f44336; font-size: 12px; margin-bottom: 5px;">Error: ${escapeHtml(ex.error)}</div>
                                    <div style="color: var(--text-tertiary); font-size: 11px; font-family: monospace; max-height: 60px; overflow: hidden;">SQL: ${escapeHtml(ex.sql.substring(0, 100))}...</div>
                                </div>
                            `).join('')}
                        </div>
                    </details>
                ` : ''}
            </div>
        `;
    }
    
    html += '</div>';
    return html;
}

/**
 * Render Database Relationship Lessons
 */
function renderDatabaseLessons(database) {
    let html = `
        <div style="margin-bottom: 30px;">
            <h3 style="color: var(--text-primary); border-bottom: 2px solid var(--border); padding-bottom: 10px; margin-bottom: 20px;">
                🔗 Database Relationships & Join Patterns
            </h3>
    `;
    
    for (const [key, lesson] of Object.entries(database)) {
        const confidence = lesson.metadata.confidence;
        const confidenceColor = confidence === 'confirmed' ? '#4caf50' : confidence === 'questionable' ? '#ff9800' : '#f44336';
        const confidenceBadge = `<span style="display: inline-block; padding: 3px 8px; border-radius: 3px; font-size: 11px; background: ${confidenceColor}20; color: ${confidenceColor};">${confidence.toUpperCase()}</span>`;
        
        html += `
            <div style="margin-bottom: 15px; padding: 15px; background: var(--bg-tertiary); border-radius: 8px; border-left: 4px solid #ff9800;">
                <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 10px;">
                    <div>
                        <strong style="color: var(--text-primary); font-size: 16px;">${escapeHtml(lesson.relationship_type)}</strong>
                        ${confidenceBadge}
                    </div>
                    <div style="font-size: 11px; color: var(--text-tertiary); text-align: right;">
                        <div>Modified: ${formatTimestamp(lesson.metadata.modified_at)}</div>
                        <div>${lesson.metadata.source_job_ids.length} job(s)</div>
                    </div>
                </div>
                
                <div style="margin-bottom: 8px;">
                    <span style="color: var(--text-secondary); font-size: 13px;">📊 Tables: </span>
                    <span style="color: var(--text-primary);">${lesson.tables_involved.join(' ↔ ')}</span>
                </div>
                
                <div style="margin-bottom: 8px;">
                    <span style="color: var(--text-secondary); font-size: 13px;">💡 When to use: </span>
                    <span style="color: var(--text-primary);">${escapeHtml(lesson.when_to_use)}</span>
                </div>
                
                ${lesson.common_mistakes.length > 0 ? `
                    <div style="margin-top: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 4px; border-left: 3px solid #f44336;">
                        <div style="color: #f44336; font-size: 13px; margin-bottom: 5px;">⚠️ Common Mistakes:</div>
                        <ul style="margin: 0; padding-left: 20px; color: var(--text-secondary); font-size: 12px;">
                            ${lesson.common_mistakes.map(m => `<li>${escapeHtml(m)}</li>`).join('')}
                        </ul>
                    </div>
                ` : ''}
                
                <details style="margin-top: 10px;">
                    <summary style="cursor: pointer; color: var(--accent); font-size: 13px;">View Join Pattern</summary>
                    <pre style="margin-top: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 4px; overflow-x: auto; font-size: 11px; color: var(--text-primary);">${escapeHtml(lesson.join_pattern)}</pre>
                </details>
            </div>
        `;
    }
    
    html += '</div>';
    return html;
}

/**
 * Render Table-Specific Lessons
 */
function renderTableLessons(tables) {
    let html = `
        <div style="margin-bottom: 30px;">
            <h3 style="color: var(--text-primary); border-bottom: 2px solid var(--border); padding-bottom: 10px; margin-bottom: 20px;">
                📋 Table-Specific Lessons
            </h3>
    `;
    
    for (const [tableName, lesson] of Object.entries(tables)) {
        const confidence = lesson.metadata.confidence;
        const confidenceColor = confidence === 'confirmed' ? '#4caf50' : confidence === 'questionable' ? '#ff9800' : '#f44336';
        const confidenceBadge = `<span style="display: inline-block; padding: 3px 8px; border-radius: 3px; font-size: 11px; background: ${confidenceColor}20; color: ${confidenceColor};">${confidence.toUpperCase()}</span>`;
        
        html += `
            <div style="margin-bottom: 15px; padding: 15px; background: var(--bg-tertiary); border-radius: 8px; border-left: 4px solid #9c27b0;">
                <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 10px;">
                    <div>
                        <strong style="color: var(--text-primary); font-size: 16px;">${escapeHtml(tableName)}</strong>
                        ${confidenceBadge}
                    </div>
                    <div style="font-size: 11px; color: var(--text-tertiary); text-align: right;">
                        <div>Modified: ${formatTimestamp(lesson.metadata.modified_at)}</div>
                        <div>${lesson.metadata.source_job_ids.length} job(s)</div>
                    </div>
                </div>
                
                ${lesson.alternative_names.length > 0 ? `
                    <div style="margin-bottom: 8px;">
                        <span style="color: var(--text-secondary); font-size: 13px;">🔤 Also known as: </span>
                        <span style="color: var(--text-primary);">${lesson.alternative_names.join(', ')}</span>
                    </div>
                ` : ''}
                
                ${lesson.common_queries.length > 0 ? `
                    <div style="margin-bottom: 8px;">
                        <span style="color: var(--text-secondary); font-size: 13px;">❓ Answers queries like: </span>
                        <ul style="margin: 5px 0 0 0; padding-left: 20px; color: var(--text-primary); font-size: 12px;">
                            ${lesson.common_queries.slice(0, 3).map(q => `<li>${escapeHtml(q)}</li>`).join('')}
                        </ul>
                    </div>
                ` : ''}
                
                ${Object.keys(lesson.key_columns_hints).length > 0 ? `
                    <details style="margin-top: 10px;">
                        <summary style="cursor: pointer; color: var(--accent); font-size: 13px;">Column Hints</summary>
                        <div style="margin-top: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 4px;">
                            ${Object.entries(lesson.key_columns_hints).map(([col, hint]) => `
                                <div style="margin-bottom: 5px;">
                                    <code style="color: var(--accent);">${escapeHtml(col)}</code>: 
                                    <span style="color: var(--text-secondary); font-size: 12px;">${escapeHtml(hint)}</span>
                                </div>
                            `).join('')}
                        </div>
                    </details>
                ` : ''}
                
                ${lesson.join_requirements.length > 0 ? `
                    <div style="margin-top: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 4px; border-left: 3px solid #ff9800;">
                        <div style="color: #ff9800; font-size: 13px; margin-bottom: 5px;">⚠️ Join Requirements:</div>
                        <ul style="margin: 0; padding-left: 20px; color: var(--text-secondary); font-size: 12px;">
                            ${lesson.join_requirements.map(r => `<li>${escapeHtml(r)}</li>`).join('')}
                        </ul>
                    </div>
                ` : ''}
                
                ${lesson.what_we_dont_know.length > 0 ? `
                    <div style="margin-top: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 4px; border-left: 3px solid #2196f3;">
                        <div style="color: #2196f3; font-size: 13px; margin-bottom: 5px;">❓ Knowledge Gaps:</div>
                        <ul style="margin: 0; padding-left: 20px; color: var(--text-secondary); font-size: 12px;">
                            ${lesson.what_we_dont_know.map(g => `<li>${escapeHtml(g)}</li>`).join('')}
                        </ul>
                    </div>
                ` : ''}
            </div>
        `;
    }
    
    html += '</div>';
    return html;
}

/**
 * Format timestamp
 */
function formatTimestamp(timestamp) {
    if (!timestamp) return 'N/A';
    const date = new Date(timestamp);
    return date.toLocaleString();
}

/**
 * Escape HTML to prevent XSS
 */
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Initialize when panel is switched to
document.addEventListener('DOMContentLoaded', () => {
    // Hook into panel switching
    const originalSwitchPanel = window.switchPanel;
    window.switchPanel = function(panelName, element) {
        originalSwitchPanel(panelName, element);
        if (panelName === 'lessons') {
            initLessonsPanel();
        }
    };
});
