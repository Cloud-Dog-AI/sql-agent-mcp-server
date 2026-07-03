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

// Admin Config Panel
//
// Real admin workflows via Web UI proxy routes:
// - /api/v1/admin/profiles
// - /api/v1/admin/groups
// - /api/v1/admin/api-keys

let _adminConfigAuth = null;
let _profiles = [];
let _groups = [];
let _apiKeys = [];
let _usersForAdmin = [];


async function initAdminConfig() {
    const container = document.getElementById('adminConfigContainer');
    if (!container) return;
    container.innerHTML = '<loading>Loading admin config...</loading>';

    try {
        _adminConfigAuth = await apiRequest('/api/v1/auth/status');
        if (!_adminConfigAuth?.is_system_admin) {
            container.innerHTML = `
                <div style="padding: 20px; background: var(--bg-secondary); border-radius: 8px; border-left: 4px solid var(--warning);">
                    <h3 style="margin: 0 0 10px 0; color: var(--warning);">Admin access required</h3>
                    <div style="color: #a0a0a0; font-size: 13px;">Admin config is restricted to system admins.</div>
                </div>
            `;
            return;
        }
        await refreshAdminConfig(true);
    } catch (e) {
        console.error('[AdminConfig] init failed:', e);
        container.innerHTML = `
            <div style="padding: 20px; background: var(--bg-secondary); border-radius: 8px; border-left: 4px solid var(--danger);">
                <h3 style="margin: 0 0 10px 0; color: var(--danger);">Failed to load</h3>
                <div style="color: #a0a0a0; font-size: 13px;">${escapeHtml(e?.message || 'Unknown error')}</div>
            </div>
        `;
    }
}


async function refreshAdminConfig(silent = false) {
    try {
        const [profilesResp, groupsResp, keysResp, usersResp] = await Promise.all([
            apiRequest('/api/v1/admin/profiles'),
            apiRequest('/api/v1/admin/groups'),
            apiRequest('/api/v1/admin/api-keys?include_disabled=true'),
            apiRequest('/api/v1/admin/users?include_disabled=true'),
        ]);
        _profiles = Array.isArray(profilesResp?.profiles) ? profilesResp.profiles : [];
        _groups = Array.isArray(groupsResp?.groups) ? groupsResp.groups : [];
        _apiKeys = Array.isArray(keysResp?.api_keys) ? keysResp.api_keys : [];
        _usersForAdmin = Array.isArray(usersResp?.users) ? usersResp.users : [];
        renderAdminConfig();
        if (!silent) showToast('Admin config refreshed', 'success');
    } catch (e) {
        console.error('[AdminConfig] refresh failed:', e);
        if (!silent) showToast(`Failed to refresh admin config: ${e?.message || 'Unknown error'}`, 'error');
        renderAdminConfig(e);
    }
}


function renderAdminConfig(loadError = null) {
    const container = document.getElementById('adminConfigContainer');
    if (!container) return;

    const errHtml = loadError
        ? `<div style="margin-bottom: 15px; padding: 10px; background: #2b0d0d; border-radius: 6px; border-left: 3px solid var(--danger); color: #ffb3b3;">
              ${escapeHtml(loadError?.message || 'Failed to load')}
           </div>`
        : '';

    container.innerHTML = `
        ${errHtml}
        <div style="display:flex; align-items:center; gap:10px; margin-bottom:15px;">
            <div style="font-size:13px; color:#a0a0a0;">Signed in as <b>${escapeHtml(_adminConfigAuth?.username || '')}</b> (system admin)</div>
            <div style="margin-left:auto; display:flex; gap:8px;">
                <button class="btn-small" onclick="refreshAdminConfig()">🔄 Refresh</button>
                <button class="btn-small" onclick="showCreateProfileModal()">➕ Profile</button>
                <button class="btn-small" onclick="showCreateGroupModal()">➕ Group</button>
                <button class="btn-small" onclick="showCreateGlobalKeyModal()">➕ API Key</button>
            </div>
        </div>
        <div style="display:grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 15px;">
            <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--primary);">
                <h3 style="margin:0 0 10px 0;">Profiles</h3>
                <div style="font-size:12px; color:#999; margin-bottom:10px;">${_profiles.length} total</div>
                <div style="max-height: 420px; overflow-y:auto;">
                    ${_profiles.length === 0 ? '<div style="color:#999;">No profiles returned.</div>' : _profiles.map(renderProfileRow).join('')}
                </div>
            </div>
            <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--info);">
                <h3 style="margin:0 0 10px 0;">Groups</h3>
                <div style="font-size:12px; color:#999; margin-bottom:10px;">${_groups.length} total</div>
                <div style="max-height: 420px; overflow-y:auto;">
                    ${_groups.length === 0 ? '<div style="color:#999;">No groups returned.</div>' : _groups.map(renderGroupRow).join('')}
                </div>
            </div>
            <div style="background: var(--bg-secondary); padding: 15px; border-radius: 8px; border-left: 4px solid var(--success);">
                <h3 style="margin:0 0 10px 0;">API Keys</h3>
                <div style="font-size:12px; color:#999; margin-bottom:10px;">${_apiKeys.length} total</div>
                <div style="max-height: 420px; overflow-y:auto;">
                    ${_apiKeys.length === 0 ? '<div style="color:#999;">No API keys returned.</div>' : _apiKeys.map(renderAdminKeyRow).join('')}
                </div>
            </div>
        </div>
    `;
}


function renderProfileRow(profile) {
    const id = escapeHtml(String(profile?.id || ''));
    const name = escapeHtml(profile?.name || '(unnamed)');
    const target = escapeHtml(profile?.database_target || '');
    const masked = escapeHtml(profile?.connection_uri_masked || '');
    return `
        <div style="padding:10px; border:1px solid var(--border); border-radius:8px; margin-bottom:8px; background:#0a0a14;">
            <div style="display:flex; align-items:center; gap:8px;">
                <div style="font-weight:bold;">${name}</div>
                <div style="margin-left:auto; display:flex; gap:8px;">
                    <button class="btn-small" onclick="showEditProfileModal('${id}')">Edit</button>
                    <button class="btn-small" onclick="deleteProfile('${id}')">Delete</button>
                </div>
            </div>
            <div style="font-size:12px; color:#999; margin-top:4px;">${target ? `target: ${target}` : 'target: n/a'}${masked ? ` • ${masked}` : ''}</div>
        </div>
    `;
}


function renderGroupRow(group) {
    const id = escapeHtml(String(group?.id || ''));
    const name = escapeHtml(group?.name || '(unnamed)');
    const desc = escapeHtml(group?.description || '');
    const members = Number(group?.member_count || 0);
    return `
        <div style="padding:10px; border:1px solid var(--border); border-radius:8px; margin-bottom:8px; background:#0a0a14;">
            <div style="display:flex; align-items:center; gap:8px;">
                <div style="font-weight:bold;">${name}</div>
                <div style="margin-left:auto; display:flex; gap:8px;">
                    <button class="btn-small" onclick="showEditGroupModal('${id}')">Edit</button>
                    <button class="btn-small" onclick="deleteGroup('${id}')">Delete</button>
                </div>
            </div>
            <div style="font-size:12px; color:#999; margin-top:4px;">${members} member(s)${desc ? ` • ${desc}` : ''}</div>
        </div>
    `;
}


function renderAdminKeyRow(apiKey) {
    const id = escapeHtml(String(apiKey?.id || ''));
    const name = escapeHtml(apiKey?.name || '(unnamed)');
    const userId = escapeHtml(String(apiKey?.user_id || ''));
    const keyDisplay = escapeHtml(apiKey?.key_display || apiKey?.key_prefix || '(masked)');
    const disabled = Boolean(apiKey?.disabled);
    return `
        <div style="padding:10px; border:1px solid var(--border); border-radius:8px; margin-bottom:8px; background:#0a0a14;">
            <div style="display:flex; align-items:center; gap:8px;">
                <div style="font-weight:bold;">${name}</div>
                ${disabled ? '<span style="font-size:11px; padding:2px 6px; border-radius:10px; background:#2b0d0d; border:1px solid #f44336; color:#f44336;">disabled</span>' : ''}
                <div style="margin-left:auto; display:flex; gap:8px;">
                    <button class="btn-small" onclick="showEditApiKeyModal('${id}')">Edit</button>
                    <button class="btn-small" onclick="deleteApiKey('${id}')">Delete</button>
                </div>
            </div>
            <div style="font-size:12px; color:#999; margin-top:4px;">user_id: ${userId} • ${keyDisplay}</div>
        </div>
    `;
}


function _adminModal(title, bodyHtml) {
    const overlay = document.createElement('div');
    overlay.style.cssText = 'position:fixed; inset:0; background: rgba(0,0,0,0.7); z-index: 2600; display:flex; align-items:center; justify-content:center;';
    const box = document.createElement('div');
    box.style.cssText = 'background: var(--bg-secondary); border: 2px solid var(--primary); border-radius: 12px; padding: 20px; width: 560px; max-width: calc(100vw - 40px); box-shadow: 0 20px 60px rgba(0,0,0,0.5);';
    box.innerHTML = `
        <div style="display:flex; align-items:center; gap:10px; margin-bottom: 10px;">
            <h3 style="margin:0;">${escapeHtml(title)}</h3>
            <button class="btn-small" style="margin-left:auto;" id="acCloseBtn">✕</button>
        </div>
        ${bodyHtml}
    `;
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    const close = () => overlay.remove();
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
    box.querySelector('#acCloseBtn').addEventListener('click', close);
    return { close, box };
}


function showCreateProfileModal() {
    showEditProfileModal('');
}


function showEditProfileModal(profileId) {
    const existing = _profiles.find((profile) => String(profile?.id) === String(profileId)) || {};
    const { close, box } = _adminModal('Profile', `
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap: 10px;">
            <div style="grid-column: 1 / -1;"><label>Name</label><input id="ac_profile_name" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.name || '')}" /></div>
            <div><label>Database Target</label><input id="ac_profile_target" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.database_target || '')}" /></div>
            <div><label>LLM Override</label><input id="ac_profile_model" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.llm_model_override || '')}" /></div>
            <div><label>Query Timeout</label><input id="ac_profile_timeout" type="number" style="width:100%; padding:8px;" value="${escapeHtml(String(existing?.query_timeout || 300))}" /></div>
            <div><label>Max Rows</label><input id="ac_profile_rows" type="number" style="width:100%; padding:8px;" value="${escapeHtml(String(existing?.max_result_rows || 1000))}" /></div>
            <div style="grid-column: 1 / -1;"><label>Description</label><input id="ac_profile_desc" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.description || '')}" /></div>
            <div style="grid-column: 1 / -1;"><label>Connection URI</label><input id="ac_profile_uri" type="text" style="width:100%; padding:8px;" placeholder="${escapeHtml(existing?.connection_uri_masked || 'postgresql://<user>:<redacted>@host/db')}" /></div>
            <div style="grid-column: 1 / -1;"><label>Allowed Schemas</label><input id="ac_profile_schemas" type="text" style="width:100%; padding:8px;" value="${escapeHtml((existing?.allowed_schemas || []).join(','))}" /></div>
            <div style="grid-column: 1 / -1;"><label>Allowed Tables</label><input id="ac_profile_tables" type="text" style="width:100%; padding:8px;" value="${escapeHtml((existing?.allowed_tables || []).join(','))}" /></div>
            <div style="grid-column: 1 / -1; display:flex; align-items:center; gap:8px;">
                <input id="ac_profile_read_only" type="checkbox" ${existing?.read_only !== false ? 'checked' : ''} />
                <label for="ac_profile_read_only" style="margin:0;">Read-only profile</label>
            </div>
        </div>
        <div style="margin-top:15px; display:flex; justify-content:flex-end; gap:10px;">
            <button class="btn-secondary" id="acCancelBtn">Cancel</button>
            <button class="btn" id="acSaveBtn">Save</button>
        </div>
    `);
    box.querySelector('#acCancelBtn').addEventListener('click', close);
    box.querySelector('#acSaveBtn').addEventListener('click', async () => {
        const payload = {
            name: box.querySelector('#ac_profile_name').value.trim(),
            database_target: box.querySelector('#ac_profile_target').value.trim(),
            llm_model_override: box.querySelector('#ac_profile_model').value.trim(),
            query_timeout: Number(box.querySelector('#ac_profile_timeout').value || 300),
            max_result_rows: Number(box.querySelector('#ac_profile_rows').value || 1000),
            description: box.querySelector('#ac_profile_desc').value.trim(),
            allowed_schemas: box.querySelector('#ac_profile_schemas').value.split(',').map((value) => value.trim()).filter(Boolean),
            allowed_tables: box.querySelector('#ac_profile_tables').value.split(',').map((value) => value.trim()).filter(Boolean),
            read_only: box.querySelector('#ac_profile_read_only').checked,
        };
        const connectionUri = box.querySelector('#ac_profile_uri').value.trim();
        if (connectionUri) payload.connection_uri = connectionUri;
        try {
            if (profileId) {
                await apiRequest(`/api/v1/admin/profiles/${encodeURIComponent(String(profileId))}`, { method: 'PUT', body: JSON.stringify(payload) });
            } else {
                await apiRequest('/api/v1/admin/profiles', { method: 'POST', body: JSON.stringify(payload) });
            }
            close();
            await refreshAdminConfig(true);
            showToast('Profile saved', 'success');
        } catch (e) {
            showToast(`Failed to save profile: ${e?.message || 'Unknown error'}`, 'error');
        }
    });
}


function showCreateGroupModal() {
    showEditGroupModal('');
}


function showEditGroupModal(groupId) {
    const existing = _groups.find((group) => String(group?.id) === String(groupId)) || {};
    const userOptions = _usersForAdmin.map((user) => {
        const selected = (existing?.members || []).some((member) => String(member?.id) === String(user?.id)) ? 'selected' : '';
        return `<option value="${escapeHtml(String(user?.id))}" ${selected}>${escapeHtml(user?.username || '')}</option>`;
    }).join('');
    const adminOptions = _usersForAdmin.map((user) => {
        const selected = (existing?.admin_members || []).some((member) => String(member?.id) === String(user?.id)) ? 'selected' : '';
        return `<option value="${escapeHtml(String(user?.id))}" ${selected}>${escapeHtml(user?.username || '')}</option>`;
    }).join('');
    const { close, box } = _adminModal('Group', `
        <div style="display:grid; grid-template-columns: 1fr; gap: 10px;">
            <div><label>Name</label><input id="ac_group_name" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.name || '')}" /></div>
            <div><label>Description</label><input id="ac_group_desc" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.description || '')}" /></div>
            <div><label>Members</label><select id="ac_group_members" multiple style="width:100%; min-height:120px; padding:8px;">${userOptions}</select></div>
            <div><label>Admin Members</label><select id="ac_group_admins" multiple style="width:100%; min-height:120px; padding:8px;">${adminOptions}</select></div>
        </div>
        <div style="margin-top:15px; display:flex; justify-content:flex-end; gap:10px;">
            <button class="btn-secondary" id="acCancelBtn">Cancel</button>
            <button class="btn" id="acSaveBtn">Save</button>
        </div>
    `);
    box.querySelector('#acCancelBtn').addEventListener('click', close);
    box.querySelector('#acSaveBtn').addEventListener('click', async () => {
        const payload = {
            name: box.querySelector('#ac_group_name').value.trim(),
            description: box.querySelector('#ac_group_desc').value.trim(),
            member_user_ids: Array.from(box.querySelector('#ac_group_members').selectedOptions).map((opt) => Number(opt.value)),
            admin_user_ids: Array.from(box.querySelector('#ac_group_admins').selectedOptions).map((opt) => Number(opt.value)),
        };
        try {
            if (groupId) {
                await apiRequest(`/api/v1/admin/groups/${encodeURIComponent(String(groupId))}`, { method: 'PUT', body: JSON.stringify(payload) });
            } else {
                await apiRequest('/api/v1/admin/groups', { method: 'POST', body: JSON.stringify(payload) });
            }
            close();
            await refreshAdminConfig(true);
            showToast('Group saved', 'success');
        } catch (e) {
            showToast(`Failed to save group: ${e?.message || 'Unknown error'}`, 'error');
        }
    });
}


function showCreateGlobalKeyModal() {
    showEditApiKeyModal('');
}


function showEditApiKeyModal(apiKeyId) {
    const existing = _apiKeys.find((item) => String(item?.id) === String(apiKeyId)) || {};
    const userOptions = _usersForAdmin.map((user) => `<option value="${escapeHtml(String(user?.id))}" ${String(user?.id) === String(existing?.user_id || '') ? 'selected' : ''}>${escapeHtml(user?.username || '')}</option>`).join('');
    const { close, box } = _adminModal('API Key', `
        <div style="display:grid; grid-template-columns: 1fr; gap: 10px;">
            <div><label>User</label><select id="ac_key_user" style="width:100%; padding:8px;">${userOptions}</select></div>
            <div><label>Name</label><input id="ac_key_name" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.name || '')}" /></div>
            <div><label>Groups</label><input id="ac_key_groups" type="text" style="width:100%; padding:8px;" value="${escapeHtml((existing?.groups || []).join(','))}" /></div>
            <div><label>Expires At</label><input id="ac_key_expires" type="text" style="width:100%; padding:8px;" value="${escapeHtml(existing?.expires_at || '')}" placeholder="2026-12-31T23:59:59Z" /></div>
            <div style="display:flex; align-items:center; gap:8px;">
                <input id="ac_key_disabled" type="checkbox" ${existing?.disabled ? 'checked' : ''} />
                <label for="ac_key_disabled" style="margin:0;">Disabled</label>
            </div>
        </div>
        <div style="margin-top:15px; display:flex; justify-content:flex-end; gap:10px;">
            <button class="btn-secondary" id="acCancelBtn">Cancel</button>
            <button class="btn" id="acSaveBtn">Save</button>
        </div>
    `);
    box.querySelector('#acCancelBtn').addEventListener('click', close);
    box.querySelector('#acSaveBtn').addEventListener('click', async () => {
        const payload = {
            user_id: Number(box.querySelector('#ac_key_user').value || 0),
            name: box.querySelector('#ac_key_name').value.trim(),
            groups: box.querySelector('#ac_key_groups').value.split(',').map((value) => value.trim()).filter(Boolean),
            disabled: box.querySelector('#ac_key_disabled').checked,
        };
        const expiresAt = box.querySelector('#ac_key_expires').value.trim();
        if (expiresAt) payload.expires_at = expiresAt;
        try {
            let response;
            if (apiKeyId) {
                response = await apiRequest(`/api/v1/admin/api-keys/${encodeURIComponent(String(apiKeyId))}`, { method: 'PUT', body: JSON.stringify(payload) });
            } else {
                response = await apiRequest('/api/v1/admin/api-keys', { method: 'POST', body: JSON.stringify(payload) });
                const created = response?.api_key?.key;
                if (created) showToast(`New key: ${created}`, 'success', 12000);
            }
            close();
            await refreshAdminConfig(true);
            showToast('API key saved', 'success');
        } catch (e) {
            showToast(`Failed to save API key: ${e?.message || 'Unknown error'}`, 'error');
        }
    });
}


async function deleteProfile(profileId) {
    if (!confirm('Delete this profile?')) return;
    try {
        await apiRequest(`/api/v1/admin/profiles/${encodeURIComponent(String(profileId))}`, { method: 'DELETE' });
        await refreshAdminConfig(true);
        showToast('Profile deleted', 'success');
    } catch (e) {
        showToast(`Failed to delete profile: ${e?.message || 'Unknown error'}`, 'error');
    }
}


async function deleteGroup(groupId) {
    if (!confirm('Delete this group?')) return;
    try {
        await apiRequest(`/api/v1/admin/groups/${encodeURIComponent(String(groupId))}`, { method: 'DELETE' });
        await refreshAdminConfig(true);
        showToast('Group deleted', 'success');
    } catch (e) {
        showToast(`Failed to delete group: ${e?.message || 'Unknown error'}`, 'error');
    }
}


async function deleteApiKey(apiKeyId) {
    if (!confirm('Delete this API key?')) return;
    try {
        await apiRequest(`/api/v1/admin/api-keys/${encodeURIComponent(String(apiKeyId))}`, { method: 'DELETE' });
        await refreshAdminConfig(true);
        showToast('API key deleted', 'success');
    } catch (e) {
        showToast(`Failed to delete API key: ${e?.message || 'Unknown error'}`, 'error');
    }
}
