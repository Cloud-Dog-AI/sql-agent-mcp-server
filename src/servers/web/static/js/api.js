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

// API Communication Module
const API_BASE = window.location.origin;
const API_UNAVAILABLE_MESSAGE = 'API server is temporarily unavailable. The Web UI proxy will retry once the backend is ready.';

async function apiRequest(endpoint, options = {}) {
    const headers = options.headers || {};
    headers['Content-Type'] = 'application/json';

    try {
        const response = await fetch(`${API_BASE}${endpoint}`, {
            ...options,
            headers
        });

        if (response.status === 401) {
            logout();
            throw new Error('Unauthorized - please log in again');
        }

        if (response.status === 503) {
            throw new Error(API_UNAVAILABLE_MESSAGE);
        }

        if (response.status === 504) {
            throw new Error('API server request timed out');
        }

        if (!response.ok) {
            const data = await response.json().catch(() => ({}));
            throw new Error(data.detail || `HTTP ${response.status}: ${response.statusText}`);
        }

        return response.json();
    } catch (error) {
        if (error instanceof TypeError && error.message.includes('fetch')) {
            throw new Error(`Cannot reach API server at ${API_BASE}. Is it running?`);
        }
        throw error;
    }
}

console.log('✓ API module loaded');
