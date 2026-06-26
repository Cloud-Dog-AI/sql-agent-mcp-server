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

// Utility Functions Module

function showToast(message, type = 'info', duration = 3000) {
    const toastContainer = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    
    const bgColors = {
        'success': '#0d2b1a',
        'error': '#2b0d0d',
        'info': '#1a1a2e',
        'warning': '#2b1a0d'
    };
    
    const borderColors = {
        'success': '#4CAF50',
        'error': '#f44336',
        'info': '#2196F3',
        'warning': '#ff9800'
    };
    
    toast.style.cssText = `
        padding: 15px 20px;
        margin: 10px 0;
        border-radius: 8px;
        background: ${bgColors[type] || bgColors.info};
        border-left: 4px solid ${borderColors[type] || borderColors.info};
        color: #e0e0e0;
        font-size: 14px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.3);
        animation: slideIn 0.3s ease-out;
    `;
    
    toast.textContent = message;
    
    if (toastContainer) {
        toastContainer.appendChild(toast);
    } else {
        document.body.appendChild(toast);
    }
    
    setTimeout(() => {
        toast.style.animation = 'slideOut 0.3s ease-out';
        setTimeout(() => toast.remove(), 300);
    }, duration);
}

function showConfirmModal(title, message, onConfirm, onCancel = null) {
    // Create modal overlay
    const modal = document.createElement('div');
    modal.style.cssText = `
        position: fixed;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        background: rgba(0, 0, 0, 0.7);
        z-index: 2000;
        display: flex;
        align-items: center;
        justify-content: center;
        animation: fadeIn 0.2s;
    `;
    
    const modalContent = document.createElement('div');
    modalContent.style.cssText = `
        background: var(--bg-secondary);
        padding: 30px;
        border-radius: 12px;
        max-width: 450px;
        border: 2px solid var(--primary);
        box-shadow: 0 20px 60px rgba(0,0,0,0.5);
    `;
    
    modalContent.innerHTML = `
        <h2 style="margin: 0 0 15px 0; font-size: 20px; color: var(--text-primary);">${title}</h2>
        <p style="margin: 0 0 25px 0; font-size: 14px; color: #a0a0a0; line-height: 1.5;">${message}</p>
        <div style="display: flex; gap: 10px; justify-content: flex-end;">
            <button id="confirmCancel" style="padding: 10px 20px; background: #666; color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 14px;">Cancel</button>
            <button id="confirmOk" style="padding: 10px 20px; background: var(--primary); color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 14px; font-weight: 500;">Confirm</button>
        </div>
    `;
    
    modal.appendChild(modalContent);
    document.body.appendChild(modal);
    
    // Event handlers
    const closeModal = () => {
        modal.style.animation = 'fadeOut 0.2s';
        setTimeout(() => modal.remove(), 200);
    };
    
    document.getElementById('confirmOk').onclick = () => {
        closeModal();
        if (onConfirm) onConfirm();
    };
    
    document.getElementById('confirmCancel').onclick = () => {
        closeModal();
        if (onCancel) onCancel();
    };
    
    // Close on overlay click
    modal.onclick = (e) => {
        if (e.target === modal) {
            closeModal();
            if (onCancel) onCancel();
        }
    };
}

function getRelativeTime(date) {
    const now = new Date();
    const diff = now - new Date(date);
    const seconds = Math.floor(diff / 1000);
    const minutes = Math.floor(seconds / 60);
    const hours = Math.floor(minutes / 60);
    const days = Math.floor(hours / 24);

    if (seconds < 60) return 'just now';
    if (minutes < 60) return `${minutes}m ago`;
    if (hours < 24) return `${hours}h ago`;
    if (days < 7) return `${days}d ago`;
    return new Date(date).toLocaleDateString();
}

function logout() {
    window.location.href = '/logout';
}

function initPage() {
    // Set build timestamp
    const buildInfoEl = document.getElementById('buildInfo');
    if (buildInfoEl) {
        buildInfoEl.textContent = `Build: ${new Date().toLocaleString('en-UK')}`;
    }
}

function switchPanel(panelName, eventTarget = null) {
    // Hide all panels
    document.querySelectorAll('.panel').forEach(p => {
        p.classList.remove('active');
        p.style.display = 'none';
    });
    
    // Show target panel
    const panelId = `panel${panelName.charAt(0).toUpperCase() + panelName.slice(1)}`;
    const targetPanel = document.getElementById(panelId);
    
    if (targetPanel) {
        targetPanel.classList.add('active');
        targetPanel.style.display = 'block';
    } else {
        console.error(`Panel not found: ${panelId}`);
        return;
    }
    
    // Update active nav item
    document.querySelectorAll('.nav-item').forEach(item => item.classList.remove('active'));
    
    // If called from an event, use the event target
    if (eventTarget) {
        const navItem = eventTarget.closest('.nav-item');
        if (navItem) navItem.classList.add('active');
    } else {
        // Find matching nav item by panel name
        document.querySelectorAll('.nav-item').forEach(item => {
            if (item.getAttribute('onclick')?.includes(panelName)) {
                item.classList.add('active');
            }
        });
    }
    
    // Auto-load data for certain panels
    if (panelName === 'logs' && typeof refreshLogs === 'function') refreshLogs();
    if (panelName === 'status') {
        // Status panel needs both refreshStatus (server status) and refreshActivity (jobs/activity)
        if (typeof refreshStatus === 'function') refreshStatus();
        if (typeof refreshActivity === 'function') refreshActivity();
    }
    if (panelName === 'activity' && typeof refreshActivity === 'function') refreshActivity();
    if (panelName === 'context' && typeof refreshContext === 'function') refreshContext();
    if (panelName === 'tables' && typeof refreshTables === 'function') refreshTables();
    if (panelName === 'config' && typeof refreshConfig === 'function') refreshConfig();
    if (panelName === 'openapi' && typeof loadOpenAPI === 'function') loadOpenAPI();
    if (panelName === 'userManagement' && typeof initUserManagement === 'function') initUserManagement();
    if (panelName === 'adminConfig' && typeof initAdminConfig === 'function') initAdminConfig();
}

console.log('✓ Utils module loaded');
