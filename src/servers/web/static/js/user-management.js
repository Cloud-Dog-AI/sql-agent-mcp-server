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

// User Management Panel (Web UI)
//
// This module implements real admin workflows using Web UI -> API proxy routes:
// - GET /api/v1/auth/status (session info; Web UI only)
// - GET/POST /api/v1/admin/users (list/create; admin only)
// - POST /api/v1/admin/users/{id}/enable|disable (admin only)
// - GET/POST /api/v1/admin/users/{id}/api-keys (admin only)
//
// No secrets are embedded in the browser; all privileged operations are performed via the server-side proxy.

let _auth = null;          // { username, is_system_admin, ... }
let _users = [];           // list of user objects from API
let _selectedUserId = null;
let _selectedUserKeys = []; // list of api key objects for selected user


async function initUserManagement() {
    const container = document.getElementById('userManagementContainer');
    if (!container) return;
    container.innerHTML = '<loading>Loading user management...</loading>';

    try {
        _auth = await apiRequest('/api/v1/auth/status');
        if (!_auth?.is_system_admin) {
            container.innerHTML = `
                <div style="padding: 20px; background: var(--bg-secondary); border-radius: 8px; border-left: 4px solid var(--warning);">
                    <h3 style="margin: 0 0 10px 0; color: var(--warning);">Admin access required</h3>
                    <div style="color: #a0a0a0; font-size: 13px;">Signed in as <b>${escapeHtml(_auth?.username || '')}</b>. User management is restricted to system admins.</div>
                </div>
            `;
            return;
        }

        await refreshUserManagement(true);
    } catch (e) {
        console.error('[UserManagement] init failed:', e);
        container.innerHTML = `
            <div style="padding: 20px; background: var(--bg-secondary); border-radius: 8px; border-left: 4px solid var(--danger);">
                <h3 style="margin: 0 0 10px 0; color: var(--danger);">Failed to load</h3>
                <div style="color: #a0a0a0; font-size: 13px;">${escapeHtml(e?.message || 'Unknown error')}</div>
            </div>
        `;
    }
}


async function refreshUserManagement(silent = false) {
    try {
        const resp = await apiRequest('/api/v1/admin/users?include_disabled=true');
        _users = Array.isArray(resp?.users) ? resp.users : [];
        if (_users.length > 0 && (_selectedUserId === null || !_users.some(u => String(u?.id) === String(_selectedUserId)))) {
            _selectedUserId = _users[0]?.id ?? null;
        }
        await refreshSelectedUserKeys(true);
        renderUserManagement();
        if (!silent) showToast('User management refreshed', 'success');
    } catch (e) {
        console.error('[UserManagement] refresh failed:', e);
        if (!silent) showToast(`Failed to refresh: ${e?.message || 'Unknown error'}`, 'error');
        renderUserManagement(e);
    }
}


async function refreshSelectedUserKeys(silent = false) {
    _selectedUserKeys = [];
    if (_selectedUserId === null || _selectedUserId === undefined) return;
    try {
        const resp = await apiRequest(`/api/v1/admin/users/${encodeURIComponent(String(_selectedUserId))}/api-keys`);
        _selectedUserKeys = Array.isArray(resp?.api_keys) ? resp.api_keys : [];
    } catch (e) {
        console.error('[UserManagement] keys refresh failed:', e);
        if (!silent) showToast(`Failed to load API keys: ${e?.message || 'Unknown error'}`, 'error');
    }
}


function renderUserManagement(loadError = null) {
    const container = document.getElementById('userManagementContainer');
    if (!container) return;

    const userOptions = _users
        .map(u => {
            const label = `${u?.username || 'unknown'}${u?.disabled ? ' (disabled)' : ''}${u?.is_system_admin ? ' [admin]' : ''}`;
            const selected = String(u?.id) === String(_selectedUserId) ? 'selected' : '';
            return `<option value="${escapeHtml(String(u?.id))}" ${selected}>${escapeHtml(label)}</option>`;
        })
        .join('');

    const errHtml = loadError
        ? `<div style="margin-bottom: 15px; padding: 10px; background: #2b0d0d; border-radius: 6px; border-left: 3px solid var(--danger); color: #ffb3b3;">
              ${escapeHtml(loadError?.message || 'Failed to load')}
           </div>`
        : '';

    container.innerHTML = `
        ${errHtml}
        <div style="display:flex; align-items:center; gap:10px; margin-bottom: 15px;">
            <div style="font-size: 13px; color:#a0a0a0;">
                Signed in as <b>${escapeHtml(_auth?.username || '')}</b> (system admin)
            </div>
            <div style="margin-left:auto; display:flex; gap:8px;">
                <button class="btn-small" onclick="refreshUserManagement()">🔄 Refresh</button>
                <button class="btn-small" onclick="showCreateUserModal()">➕ Create User</button>
            </div>
        </div>

        <div style="display:grid; grid-template-columns: 1fr 1fr; gap: 15px;">
            <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--primary);">
                <h3 style="margin:0 0 10px 0;">Users</h3>
                <div style="font-size:12px; color:#999; margin-bottom:10px;">${_users.length} total</div>
                <div style="max-height: 380px; overflow-y:auto;">
                    ${_users.length === 0 ? '<div style="color:#999;">No users returned.</div>' : _users.map(renderUserRow).join('')}
                </div>
            </div>

            <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--info);">
                <div style="display:flex; align-items:center; gap:10px;">
                    <h3 style="margin:0;">API Keys</h3>
                    <div style="margin-left:auto; display:flex; align-items:center; gap:10px;">
                        <select onchange="selectUserForKeys(this.value)" style="padding:6px; border-radius:6px;">
                            ${userOptions}
                        </select>
                        <button class="btn-small" onclick="showCreateApiKeyModal()">➕ Create Key</button>
                    </div>
                </div>
                <div style="font-size:12px; color:#999; margin:10px 0;">Keys are listed for the selected user. Plain keys are returned only once at creation.</div>
                <div style="max-height: 340px; overflow-y:auto;">
                    ${_selectedUserKeys.length === 0 ? '<div style="color:#999;">No API keys returned for selected user.</div>' : _selectedUserKeys.map(renderKeyRow).join('')}
                </div>
            </div>
        </div>
    `;
}


function renderUserRow(u) {
    const id = u?.id;
    const uname = u?.username || '';
    const email = u?.email || '';
    const disabled = Boolean(u?.disabled);
    const isAdmin = Boolean(u?.is_system_admin);

    const badge = isAdmin
        ? '<span style="font-size:11px; padding:2px 6px; border-radius:10px; background:#0a1a0a; border:1px solid #4CAF50; color:#4CAF50;">admin</span>'
        : '<span style="font-size:11px; padding:2px 6px; border-radius:10px; background:#0a0a14; border:1px solid #666; color:#aaa;">user</span>';
    const dis = disabled
        ? '<span style="font-size:11px; padding:2px 6px; border-radius:10px; background:#2b0d0d; border:1px solid #f44336; color:#f44336;">disabled</span>'
        : '';

    const actionBtn = disabled
        ? `<button class="btn-small" onclick="enableUser('${escapeHtml(String(id))}')">Enable</button>`
        : `<button class="btn-small" onclick="disableUser('${escapeHtml(String(id))}')">Disable</button>`;

    return `
        <div style="padding: 10px; border: 1px solid var(--border); border-radius: 8px; margin-bottom: 8px; background: #0a0a14;">
            <div style="display:flex; align-items:center; gap:8px;">
                <div style="font-weight:bold;">${escapeHtml(uname)}</div>
                ${badge} ${dis}
                <div style="margin-left:auto; display:flex; gap:8px;">
                    ${actionBtn}
                </div>
            </div>
            <div style="font-size:12px; color:#999; margin-top:4px;">
                id: ${escapeHtml(String(id))}${email ? ` • ${escapeHtml(email)}` : ''}
            </div>
        </div>
    `;
}


function renderKeyRow(k) {
    const name = k?.name || '(unnamed)';
    const keyHash = k?.key_hash || '';
    const createdAt = k?.created_at || '';
    const groups = Array.isArray(k?.groups) ? k.groups : [];
    const masked = keyHash ? `sk_live_***${String(keyHash).slice(-8)}` : '(masked)';

    return `
        <div style="padding: 10px; border: 1px solid var(--border); border-radius: 8px; margin-bottom: 8px; background: #0a0a14;">
            <div style="display:flex; align-items:center; gap:10px;">
                <div style="font-weight:bold;">${escapeHtml(name)}</div>
                <div style="margin-left:auto; font-family: monospace; font-size: 12px; color:#aaa;">${escapeHtml(masked)}</div>
            </div>
            <div style="font-size:12px; color:#999; margin-top:4px;">
                ${createdAt ? `created: ${escapeHtml(String(createdAt))}` : ''}${groups.length ? ` • groups: ${escapeHtml(groups.join(','))}` : ''}
            </div>
        </div>
    `;
}


async function selectUserForKeys(userId) {
    _selectedUserId = userId;
    await refreshSelectedUserKeys(true);
    renderUserManagement();
}


function _modal(title, bodyHtml) {
    const overlay = document.createElement('div');
    overlay.style.cssText = 'position:fixed; inset:0; background: rgba(0,0,0,0.7); z-index: 2500; display:flex; align-items:center; justify-content:center;';
    const box = document.createElement('div');
    box.style.cssText = 'background: var(--bg-secondary); border: 2px solid var(--primary); border-radius: 12px; padding: 20px; width: 520px; max-width: calc(100vw - 40px); box-shadow: 0 20px 60px rgba(0,0,0,0.5);';
    box.innerHTML = `
        <div style="display:flex; align-items:center; gap:10px; margin-bottom: 10px;">
            <h3 style="margin:0;">${escapeHtml(title)}</h3>
            <button class="btn-small" style="margin-left:auto;" id="umCloseBtn">✕</button>
        </div>
        ${bodyHtml}
    `;
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    const close = () => overlay.remove();
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
    box.querySelector('#umCloseBtn').addEventListener('click', close);
    return { overlay, close, box };
}


function showCreateUserModal() {
    const { close, box } = _modal('Create user', `
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap: 10px;">
            <div>
                <label>Username</label>
                <input id="um_username" type="text" style="width:100%; padding:8px;" placeholder="username" />
            </div>
            <div>
                <label>Email</label>
                <input id="um_email" type="text" style="width:100%; padding:8px;" placeholder="user@example" />
            </div>
            <div style="grid-column: 1 / -1;">
                <label>Name</label>
                <input id="um_name" type="text" style="width:100%; padding:8px;" placeholder="Display name" />
            </div>
            <div style="grid-column: 1 / -1;">
                <label>Password</label>
                <input id="um_password" type="password" style="width:100%; padding:8px;" placeholder="Strong password" />
            </div>
            <div style="grid-column: 1 / -1;">
                <label>Groups (comma separated)</label>
                <input id="um_groups" type="text" style="width:100%; padding:8px;" value="default" />
            </div>
            <div style="grid-column: 1 / -1; display:flex; align-items:center; gap:8px;">
                <input id="um_is_admin" type="checkbox" />
                <label for="um_is_admin" style="margin:0;">System admin</label>
            </div>
        </div>
        <div style="display:flex; justify-content:flex-end; gap:10px; margin-top: 15px;">
            <button class="btn-small" id="umCancel">Cancel</button>
            <button class="btn-small" id="umCreate" style="background: var(--primary);">Create</button>
        </div>
    `);

    box.querySelector('#umCancel').onclick = close;
    box.querySelector('#umCreate').onclick = async () => {
        try {
            const username = (box.querySelector('#um_username').value || '').trim();
            const email = (box.querySelector('#um_email').value || '').trim();
            const name = (box.querySelector('#um_name').value || '').trim();
            const password = String(box.querySelector('#um_password').value || '');
            const groupsRaw = (box.querySelector('#um_groups').value || '').trim();
            const isAdmin = Boolean(box.querySelector('#um_is_admin').checked);

            if (!username || !password) {
                showToast('Username and password are required', 'warning');
                return;
            }
            const groups = groupsRaw ? groupsRaw.split(',').map(s => s.trim()).filter(Boolean) : ['default'];

            const resp = await apiRequest('/api/v1/admin/users', {
                method: 'POST',
                body: JSON.stringify({
                    username,
                    name: name || username,
                    email,
                    password,
                    is_system_admin: isAdmin,
                    groups,
                }),
            });
            if (!resp?.success) throw new Error(resp?.error || 'Create user failed');
            close();
            showToast('User created', 'success');
            await refreshUserManagement(true);
        } catch (e) {
            console.error('[UserManagement] create user failed:', e);
            showToast(`Create user failed: ${e?.message || 'Unknown error'}`, 'error');
        }
    };
}


function disableUser(userId) {
    showConfirmModal('Disable user', 'Disable this user account?', async () => {
        try {
            const resp = await apiRequest(`/api/v1/admin/users/${encodeURIComponent(String(userId))}/disable`, { method: 'POST' });
            if (!resp?.success) throw new Error(resp?.error || 'Disable failed');
            showToast('User disabled', 'success');
            await refreshUserManagement(true);
        } catch (e) {
            showToast(`Disable failed: ${e?.message || 'Unknown error'}`, 'error');
        }
    });
}


function enableUser(userId) {
    showConfirmModal('Enable user', 'Enable this user account?', async () => {
        try {
            const resp = await apiRequest(`/api/v1/admin/users/${encodeURIComponent(String(userId))}/enable`, { method: 'POST' });
            if (!resp?.success) throw new Error(resp?.error || 'Enable failed');
            showToast('User enabled', 'success');
            await refreshUserManagement(true);
        } catch (e) {
            showToast(`Enable failed: ${e?.message || 'Unknown error'}`, 'error');
        }
    });
}


function showCreateApiKeyModal() {
    if (_selectedUserId === null || _selectedUserId === undefined) {
        showToast('Select a user first', 'warning');
        return;
    }
    const { close, box } = _modal('Create API key', `
        <div>
            <label>Name</label>
            <input id="uk_name" type="text" style="width:100%; padding:8px;" placeholder="key name" value="webui" />
        </div>
        <div style="margin-top:10px;">
            <label>Groups (comma separated)</label>
            <input id="uk_groups" type="text" style="width:100%; padding:8px;" value="default" />
        </div>
        <div style="display:flex; justify-content:flex-end; gap:10px; margin-top: 15px;">
            <button class="btn-small" id="ukCancel">Cancel</button>
            <button class="btn-small" id="ukCreate" style="background: var(--primary);">Create</button>
        </div>
        <div style="margin-top: 10px; font-size: 12px; color:#999;">
            Note: the plain key is only shown once. Copy it immediately if you need it.
        </div>
        <div id="ukResult" style="display:none; margin-top:10px; padding: 10px; background:#0a0a14; border-radius: 6px; border: 1px solid var(--border); font-family: monospace;"></div>
    `);

    box.querySelector('#ukCancel').onclick = close;
    box.querySelector('#ukCreate').onclick = async () => {
        try {
            const name = (box.querySelector('#uk_name').value || '').trim() || 'webui';
            const groupsRaw = (box.querySelector('#uk_groups').value || '').trim();
            const groups = groupsRaw ? groupsRaw.split(',').map(s => s.trim()).filter(Boolean) : ['default'];

            const resp = await apiRequest(`/api/v1/admin/users/${encodeURIComponent(String(_selectedUserId))}/api-keys`, {
                method: 'POST',
                body: JSON.stringify({ name, groups }),
            });
            if (!resp?.success) throw new Error(resp?.error || 'Create key failed');

            const keyObj = resp?.api_key || {};
            const plain = keyObj?.key || '';
            const out = box.querySelector('#ukResult');
            if (out) {
                out.style.display = 'block';
                out.textContent = plain ? plain : '(no plain key returned)';
            }
            showToast('API key created', 'success');
            await refreshSelectedUserKeys(true);
            renderUserManagement();
        } catch (e) {
            console.error('[UserManagement] create key failed:', e);
            showToast(`Create key failed: ${e?.message || 'Unknown error'}`, 'error');
        }
    };
}


console.log('✓ User management module loaded');
