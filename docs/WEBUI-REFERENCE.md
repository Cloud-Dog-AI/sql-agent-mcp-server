---
template-id: T-WUI
template-version: 1.0
applies-to: docs/WEBUI-REFERENCE.md
registry: service
required: conditional
when-applicable: ""
template-last-updated: 2026-06-12
template-owner: platform-standards

project: sql-agent-mcp-server
doc-last-updated: 2026-06-12
doc-git-commit: f742f5f30d4f0b20a0a43c35f6691057b8edcff7
doc-git-branch: main
doc-source-shas: []
doc-age-policy: 90d
doc-conformance-stamp: 2026-06-12T12:00:00Z
---

# sql-agent-mcp-server — WEBUI-REFERENCE

> **Template version:** T-WUI v1.0 — conditional: service has a WebUI panel.

## 1. Panel structure
Routes, panels, navigation, role gating.

| Route | Panel | Roles | Backend route |
|---|---|---|---|

## 2. Login
Flow (cookie vs api_key vs bootstrap), session storage, logout.

## 3. RBAC visibility matrix
**You MUST include:** what each role sees / can do per panel.

| Panel | admin | read-write | read-only | other |
|---|---|---|---|---|

## 4. Static routes
List of static UI routes registered in `_SPA_ENTRY_ROUTES` (see AGENT-LESSONS for the anon-gate trap).

## 5. Cross-references
- [API-REFERENCE.md](API-REFERENCE.md)
- [ROLES-AND-USECASES.md](ROLES-AND-USECASES.md)
- PS-77-webui-comprehensive.md
- PS-30-ui.md

## 6. Project-specific notes



<!-- W28C-1710a recovery: full content from archive/2026-06-12/WEB_UI.md (archived sha256=64452fb098d6, 715 lines) -->

## Recovered domain content — `archive/2026-06-12/WEB_UI.md` (715 lines)

_This section carries forward the full content of the archived predecessor doc verbatim. Topic checklist + SHA256 chain in `cloud-dog-ai-platform-standards/working/evidence/W28C-1710a/per-doc/sql-agent-mcp-server/WEB_UI.md.topics.tsv`. Archive contents are unchanged (sha256 stable)._

# Web UI Documentation

## Overview

The SQL Agent Web UI is a browser-based interface for interacting with the SQL Agent system. It provides an intuitive way to submit queries, view results, monitor system status, and manage database context.

**Default URL**: `http://localhost:8080`

**Authentication**: Username/password (configurable via env)

## Getting Started

### Login

1. Navigate to `http://localhost:8080`
2. Enter credentials (default: `admin` / `password`)
3. Click "Login"

**Configuration**:
```bash
CLOUD_DOG__WEB_SERVER__USERNAME=admin
CLOUD_DOG__WEB_SERVER__PASSWORD=your-secure-password
```

### Dashboard Overview

After login, you'll see the main dashboard with multiple panels accessible via the navigation bar:

- **Query** - Submit natural language queries
- **Jobs** - View and manage query jobs
- **Data Context** - Explore database schema and metadata
- **Configuration** - View system configuration
- **Activity** - System statistics and metrics
- **Server Status** - Monitor server health
- **API Document** - API documentation viewer
- **Logs** - View server logs
- **MCP Test** - Test MCP server integration
- **A2A Test** - Test A2A WebSocket server

---

## Main Panels

### 1. Query Panel

Submit natural language questions to the database.

#### Features

**Question Input**
- Large text area for entering questions
- Supports multi-line questions
- Auto-saves last query

**Output Format Selection**
- **JSON**: Structured data (default)
- **Table**: ASCII table format
- **Markdown**: Formatted markdown tables

**Submit Modes**
- **Submit Query**: Asynchronous (returns immediately with job ID)
- **Submit & Wait**: Synchronous (waits for result)

#### Example Workflow

1. Enter question: `"Show me the top 10 countries by GDP"`
2. Select format: `JSON`
3. Click **Submit Query**
4. Job ID appears (e.g., `JOB-001234`)
5. Navigate to **Jobs** panel to see results

#### Tips

- ✅ Be specific in your questions
- ✅ Mention table names if known
- ✅ Use comparative language ("highest", "lowest", "between")
- ❌ Avoid ambiguous terms without context

---

### 2. Jobs Panel

View and manage all query jobs.

#### Features

**Job List**
- Real-time status updates
- Color-coded status indicators:
  - 🟡 **Pending**: Queued for processing
  - 🔵 **Processing**: Currently executing
  - 🟢 **Completed**: Successfully finished
  - 🔴 **Failed**: Error occurred
- Sortable columns (Job ID, Question, Status, Time)
- Auto-refresh every 10 seconds (configurable)

**Job Details**

Click on any job to expand and view:
- **Question**: Original natural language query
- **SQL Query**: Generated SQL
- **Thinking**: LLM's reasoning process
- **Results**: Query output (formatted)
- **Metadata**:
  - Processing time
  - Token usage (input/output)
  - Attempt number
  - Timestamps (created, started, completed)

**Job Actions**
- **View Results**: See formatted output
- **Rerun**: Execute the query again
- **Delete**: Remove job from history
- **Stop**: Cancel a running job
- **Copy SQL**: Copy generated SQL to clipboard

#### Filters

- Filter by status: All / Pending / Processing / Completed / Failed
- Search by question text
- Date range filtering

---

### 3. Data Context Panel

Explore database schema, tables, and metadata.

#### Features

**Database Overview**
- Database name and description
- Scope and scale information
- Keywords and tags
- Last context update timestamp

**Context Summary**
- Total tables count
- Total columns count
- Context version
- Last updated date

**Table Browser**

For each table:
- **Name**: Table identifier
- **Description**: Purpose and content
- **Row Count**: Number of records
- **Columns**: List with types and descriptions
- **Sample Data**: Preview of actual records
- **Metadata**:
  - Source information
  - Creator details
  - Notes and documentation
  - External URLs

**Metadata Integration**

Tables with rich metadata show:
- **Field Descriptions**: Human-readable explanations
- **Readable Field Names**: User-friendly aliases
- **Field Translations**: Alternative names
- **Relationships**: Foreign key information
- **Keywords**: Search terms
- **Trigger Words**: Query hints

#### Actions

- **Update Context**: Force rebuild database context
- **Download Context**: Export context JSON
- **Search Tables**: Filter by name or keyword

---

### 4. Configuration Panel

View system configuration settings.

#### Sections

**Database Configuration**
- Connection URI (masked)
- Connected database name
- Metadata table (if configured)

**LLM Configuration**
- Provider (Ollama)
- Base URL
- Model name (e.g., `qwen3:14b`)
- Temperature
- Max tokens
- Context window size
- Tool calling format

**API Server Settings**
- Port
- Host
- TLS enabled/disabled
- Request timeout
- Max request size

**Web Server Settings**
- Port
- Session max age
- CORS origins
- Polling intervals

**Feature Flags**

Visual indicators for:
- ✅ **SQL Normalization**: Enabled
- ✅ **Context Query Tool**: Enabled
- ✅ **Query Learning**: Enabled

Shows environment variable names for easy configuration.

**Logging Settings**
- Log level
- Log file paths
- Console logging

**System Prompt**
- Full system prompt displayed
- Properly formatted with line breaks
- Scrollable for long prompts

---

### 5. Activity Panel

System statistics and usage metrics.

#### Statistics Period

- **First Job**: Date/time of earliest job
- **Latest Job**: Date/time of most recent job
- Time range coverage

#### Metrics

**Overall Statistics**
- Total queries executed
- Successful queries count
- Failed queries count
- Success rate percentage

**Performance**
- Average processing time
- Fastest query time
- Slowest query time

**Recent Activity**
- Queries in last hour
- Queries in last 24 hours
- Queries in last 7 days

**Table Usage**
- Most queried tables
- Query count per table
- Table access frequency

**Error Analysis**
- Common error types
- Error frequency
- Failed queries by reason

---

### 6. Server Status Panel

Monitor health and status of all servers.

#### Server Indicators

**API Server** (Port 8083)
- 🟢 **Running**: Accepting requests
- 🔴 **Offline**: Not responding
- Shows active job count

**Web Server** (Port 8080)
- 🟢 **Running**: Serving pages
- 🔴 **Offline**: Not responding

**MCP Server** (Port 8081)
- 🟢 **Running**: Available for connections
- 🔴 **Offline**: Not responding
- Shows connected clients count

**A2A Server** (Port 8082)
- 🟢 **Running**: WebSocket active
- 🔴 **Offline**: Not responding
- Shows active WebSocket connections

#### LLM Configuration & Jobs

**Current LLM Model**
- Model name with icon
- Provider information
- Status indicator

**Running Jobs**
- Active jobs count
- Processing indicator
- Queue depth

#### System Information

- Uptime
- Database connection status
- Cache status
- Last context update

#### Refresh Rate

Status updates automatically every 10 seconds (configurable via `CLOUD_DOG__WEB_SERVER__STATUS_REFRESH_INTERVAL`).

---

### 7. API Document Panel

Interactive API documentation viewer.

#### Features

**API Information**
- API title and version
- Description
- Base URL
- Spec generation date

**Download OpenAPI Spec**
- Click "💾 Download OpenAPI Spec" button
- Downloads `openapi.json` file
- Compatible with tools like Postman, Insomnia

**Endpoint Browser**

For each endpoint:
- HTTP method (GET, POST, DELETE)
- Endpoint path
- Description
- Request parameters
- Request body schema
- Response schema
- Status codes
- Example requests/responses

**Search & Filter**
- Search endpoints by path or description
- Filter by HTTP method
- Collapse/expand sections

---

### 8. Logs Panel

View server logs in real-time.

#### Features

**Log Type Selection**
- **API Server**: Main API logs
- **Web Server**: Web UI logs
- **MCP Server**: MCP protocol logs
- **A2A Server**: WebSocket logs

**Log Viewer**
- Monospace font for readability
- Syntax highlighting for log levels:
  - 🔵 **DEBUG**: Detailed diagnostic info
  - 🟢 **INFO**: Informational messages
  - 🟡 **WARNING**: Warning messages
  - 🔴 **ERROR**: Error messages
  - 🔴 **CRITICAL**: Critical failures
- Auto-scroll to latest
- Line numbers

**Controls**
- **Refresh**: Reload log content
- **Clear**: Clear log file (use with caution)
- **Download**: Download log file
- **Tail Lines**: Configure number of lines to display

**Auto-Refresh**
- Logs refresh automatically
- Configurable refresh interval
- Pause/resume auto-refresh

---

### 9. MCP Test Panel

Interactive testing interface for MCP server.

#### Features

**Question Input**
- Text area for test queries
- Format selection (JSON/Table/Markdown)

**Submit Test**
- Sends query to MCP server
- Displays job ID
- Polls for result (up to 8 minutes)

**Test History**
- Previous test results
- Timestamps
- Status indicators
- Expandable result details

**Use Cases**
- Testing MCP integration
- Debugging MCP communication
- Validating query processing

---

### 10. A2A Test Panel

Interactive testing interface for Agent-to-Agent WebSocket server.

#### Features

**WebSocket Connection**
- Connect to A2A server
- Connection status indicator
- Auto-reconnect on failure

**Message Sender**
- JSON message editor
- Send custom messages
- Pre-filled templates

**Message History**
- Sent messages log
- Received messages log
- Timestamps
- Message type indicators

**Use Cases**
- Testing A2A WebSocket communication
- Debugging agent-to-agent messaging
- Validating real-time updates

---

## UI Customization

### Theme

The UI uses a dark theme optimized for long viewing sessions:

**Colors**:
- Background: `#0a0a14`
- Secondary: `#1a1a2e`
- Tertiary: `#2a2a3e`
- Primary: `#4CAF50` (green)
- Success: `#4CAF50`
- Warning: `#FFC107`
- Error: `#f44336`
- Info: `#2196F3`

### Layout

- **Responsive design**: Works on desktop, tablet, and mobile
- **Navigation bar**: Fixed top bar with panel links
- **Content area**: Scrollable main content
- **Footer**: Build info and copyright

---

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl + Q` | Focus query input |
| `Ctrl + Enter` | Submit query |
| `Ctrl + J` | Go to Jobs panel |
| `Ctrl + R` | Refresh current panel |
| `Ctrl + L` | Go to Logs panel |
| `Esc` | Close modal/dropdown |

---

## Configuration

### Polling Intervals

Configure how often the UI refreshes data:

```bash
# Status panel refresh (default: 10s)
CLOUD_DOG__WEB_SERVER__STATUS_REFRESH_INTERVAL=10000

# Jobs list refresh (default: 10s)
CLOUD_DOG__WEB_SERVER__JOBS_REFRESH_INTERVAL=10000

# Connection status check (default: 5s)
CLOUD_DOG__WEB_SERVER__CONNECTION_CHECK_INTERVAL=5000
```

Values are in milliseconds.

### Session Settings

```bash
# Session max age (default: 1 hour)
CLOUD_DOG__WEB_SERVER__SESSION_MAX_AGE=3600
```

### CORS Configuration

```bash
# Allowed origins (comma-separated)
CLOUD_DOG__WEB_SERVER__CORS_ORIGINS=http://localhost:8080,http://localhost:9999
```

---

## Troubleshooting

### Common Issues

**1. Cannot Login**
```
Error: Invalid credentials
Solution: Check CLOUD_DOG__WEB_SERVER__USERNAME and PASSWORD in env file
```

**2. API Connection Failed**
```
Error: Failed to connect to API server
Solution: Ensure API server is running on port 8083
Check CLOUD_DOG__WEB_SERVER__API_BASE_URL
```

**3. Jobs Not Updating**
```
Error: Jobs list not refreshing
Solution: Check browser console for errors
Verify auto-refresh is enabled
Clear browser cache
```

**4. Context Not Loading**
```
Error: Database context unavailable
Solution: Navigate to Data Context panel
Click "Update Context" button
Wait for context rebuild to complete
```

**5. Logs Not Displaying**
```
Error: Logs panel shows "No logs available"
Solution: Check log file permissions in logs/ directory
Verify CLOUD_DOG__LOG__* settings in env
```

### Browser Compatibility

**Supported Browsers**:
- ✅ Chrome/Chromium 90+
- ✅ Firefox 88+
- ✅ Safari 14+
- ✅ Edge 90+

**Not Supported**:
- ❌ Internet Explorer (any version)

### Developer Console

For debugging, open browser developer console:
- **Chrome**: F12 or Ctrl+Shift+I
- **Firefox**: F12 or Ctrl+Shift+K
- **Safari**: Cmd+Option+I

Look for JavaScript errors or network failures.

---

## Best Practices

### Query Submission

1. **Be Specific**: Include table names and column hints when possible
2. **Use Context**: Review Data Context panel before querying
3. **Check Status**: Monitor Jobs panel for query progress
4. **Review SQL**: Always check generated SQL for accuracy
5. **Learn from History**: Review successful queries in Jobs panel

### Performance

1. **Limit Result Size**: Use "top N" or "first X" in questions
2. **Avoid SELECT ***: Be specific about needed columns
3. **Monitor Processing Time**: Track slow queries in Activity panel
4. **Clear Old Jobs**: Regularly delete completed jobs to reduce clutter

### Security

1. **Change Default Password**: Update credentials on first login
2. **Use Strong Passwords**: Minimum 12 characters with mixed case
3. **Regular Logouts**: Logout when done, especially on shared computers
4. **Monitor Activity**: Review Activity panel for unusual patterns
5. **Secure API Key**: Never expose API key in browser logs

---

## Mobile Access

The Web UI is responsive and works on mobile devices:

**Mobile Features**:
- Touch-optimized buttons
- Swipe navigation
- Responsive tables (horizontal scroll)
- Collapsible panels
- Optimized for portrait and landscape

**Limitations**:
- Smaller screen = less data visible
- Complex tables may require horizontal scroll
- Keyboard shortcuts not available

---

## API Integration

The Web UI communicates with the API server via REST:

**Authentication**:
- Session-based for browser users
- API key passed to backend
- Automatic token refresh

**Endpoints Used**:
- `/api/v1/status` - Server status
- `/api/v1/jobs` - Job list
- `/api/v1/query` - Submit queries
- `/api/v1/context` - Database context
- `/api/v1/config` - Configuration
- `/api/v1/activity` - Statistics
- `/api/v1/logs` - Log viewing

All API calls are proxied through the Web Server to avoid CORS issues.

---

## Advanced Features

### Batch Query Submission

Submit multiple queries at once:
1. Use MCP Test or A2A Test panels
2. Send JSON array of questions
3. Monitor results in Jobs panel

### Custom Dashboards

Create custom views by:
1. Opening multiple browser tabs
2. Each tab on different panel
3. Arrange tabs for workflow

### Export & Reporting

- **Export Jobs**: Download job results as JSON
- **Export Context**: Download database schema
- **Export Logs**: Download log files
- **Export Activity**: Download statistics (future feature)

---

## Related Documentation

- [API Server Overview](./API_SERVER.md) - Backend architecture
- [API REST Interface](./API_REST_INTERFACE.md) - API endpoints reference
- [MCP Server](./MCP_SERVER.md) - Model Context Protocol
- [A2A Server](./A2A_SERVER.md) - Agent-to-Agent WebSocket

---

## Support

For issues or questions:
- **Repository**: https://example.com/your-org/sql-agent-mcp-server
- **License**: MIT

## Changelog

### Version 1.0.0 (2025-10-27)

**New Features**:
- ✅ Configurable polling intervals
- ✅ MCP/A2A server status indicators
- ✅ Complete configuration display
- ✅ Activity statistics with date range
- ✅ Context summary and general section
- ✅ API document with download link
- ✅ Log viewer for all servers
- ✅ Favicon support

**Improvements**:
- Enhanced table metadata display
- Better system prompt formatting
- Visual separation of server status sections
- First/latest job dates in Activity panel

**Bug Fixes**:
- Fixed MCP/A2A status authentication
- Fixed API server log display
- Corrected polling interval configuration
- Resolved favicon 404 errors
