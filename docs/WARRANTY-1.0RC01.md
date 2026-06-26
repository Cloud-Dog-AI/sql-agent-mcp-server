---
doc-id: WARRANTY-1.0RC01
project: sql-agent-mcp-server
generated: 2026-06-18T08:11:21Z
generator: scripts/build-warranty-table.py v1.0
standard: PS-CLOSEOUT-WARRANTY v1.0
---

# sql-agent-mcp-server — 1.0RC01 Release Warranty Table

Per PS-CLOSEOUT-WARRANTY: every row must reach `verdict=PASS` before the lane may close.
`PENDING` columns are filled by Stream-B (Section B) and Stream-C (Section C).

## Section A — Requirements + UseCases + Test-Design coverage

_W28E-1806A Stream-A finalised on 2026-06-18: requirement, use-case, semantic test-binding, and test-design rows are present. `cross_surface_covered` is YES for the Stream-A design matrix; `webui_observation_bound` is N/A except where the source row itself cites W28E-1806A observations in REQUIREMENTS.md. Sections B and C remain for later streams._

| id | kind | title | since | source_evidence | design_row_present | binding_row_present | cross_surface_covered | webui_observation_bound | verdict |
|---|---|---|---|---|---|---|---|---|---|
| `CS-001` | CS | `CS-001` \| Anon attempts data read \| `api`, `mcp`, `a2a`, `webui` \| `anon` \| | `84a130e` | `docs:line 556` | YES | YES | YES | N/A | **PASS** |
| `CS-002` | CS | `CS-002` \| read-only attempts write \| `api`, `mcp` \| `read-only` \| `403` \|  | `84a130e` | `docs:line 557` | YES | YES | YES | N/A | **PASS** |
| `CS-003` | CS | `CS-003` \| Missing required param \| `api` \| `admin` \| `422` \| (to be bound  | `84a130e` | `docs:line 558` | YES | YES | YES | N/A | **PASS** |
| `CS-004` | CS | `CS-004` \| Wrong-role privileged op \| `mcp` \| `read-write` \| `403` \| (to be | `84a130e` | `docs:line 559` | YES | YES | YES | N/A | **PASS** |
| `CS-005` | CS | `CS-005` \| anon-denied \| `api` \| `401` \| `anon` | `84a130e` | `docs:line 583` | YES | YES | YES | N/A | **PASS** |
| `CS-006` | CS | `CS-006` \| anon-denied \| `mcp` \| `401` \| `anon` | `84a130e` | `docs:line 584` | YES | YES | YES | N/A | **PASS** |
| `CS-007` | CS | `CS-007` \| anon-denied \| `a2a` \| `401` \| `anon` | `84a130e` | `docs:line 585` | YES | YES | YES | N/A | **PASS** |
| `CS-008` | CS | `CS-008` \| anon-denied \| `webui` \| `401` \| `anon` | `84a130e` | `docs:line 586` | YES | YES | YES | N/A | **PASS** |
| `CS-009` | CS | `CS-009` \| wrong-role-denied \| `api` \| `403` \| `read-only` | `84a130e` | `docs:line 587` | YES | YES | YES | N/A | **PASS** |
| `CS-010` | CS | `CS-010` \| wrong-role-denied \| `mcp` \| `403` \| `read-only` | `84a130e` | `docs:line 588` | YES | YES | YES | N/A | **PASS** |
| `CS-011` | CS | `CS-011` \| wrong-role-denied \| `a2a` \| `403` \| `read-only` | `84a130e` | `docs:line 589` | YES | YES | YES | N/A | **PASS** |
| `CS-012` | CS | `CS-012` \| wrong-role-denied \| `webui` \| `403` \| `read-only` | `84a130e` | `docs:line 590` | YES | YES | YES | N/A | **PASS** |
| `CS-013` | CS | `CS-013` \| missing-param-error \| `api` \| `422` \| `*` | `84a130e` | `docs:line 591` | YES | YES | YES | N/A | **PASS** |
| `CS-014` | CS | `CS-014` \| missing-param-error \| `mcp` \| `422` \| `*` | `84a130e` | `docs:line 592` | YES | YES | YES | N/A | **PASS** |
| `CS-015` | CS | `CS-015` \| missing-param-error \| `a2a` \| `422` \| `*` | `84a130e` | `docs:line 593` | YES | YES | YES | N/A | **PASS** |
| `CS-016` | CS | `CS-016` \| missing-param-error \| `webui` \| `422` \| `*` | `84a130e` | `docs:line 594` | YES | YES | YES | N/A | **PASS** |
| `FR-01` | FR | `FR-01` \| SQL Query & Execution \| The system shall support submit natural lang | `84a130e` | `docs:line 135` | YES | YES | YES | N/A | **PASS** |
| `FR-02` | FR | `FR-02` \| SQL Query & Execution \| The system shall support submit natural lang | `84a130e` | `docs:line 136` | YES | YES | YES | N/A | **PASS** |
| `FR-03` | FR | `FR-03` \| SQL Query & Execution \| The system shall support view query result a | `84a130e` | `docs:line 137` | YES | YES | YES | N/A | **PASS** |
| `FR-04` | FR | `FR-04` \| SQL Query & Execution \| The system shall support view generated sql  | `84a130e` | `docs:line 138` | YES | YES | YES | N/A | **PASS** |
| `FR-05` | FR | `FR-05` \| SQL Query & Execution \| The system shall support rerun query as an a | `84a130e` | `docs:line 139` | YES | YES | YES | N/A | **PASS** |
| `FR-06` | FR | `FR-06` \| SQL Query & Execution \| The system shall support copy generated sql  | `84a130e` | `docs:line 140` | YES | YES | YES | N/A | **PASS** |
| `FR-07` | FR | `FR-07` \| SQL Query & Execution \| The system shall support cross-interface que | `84a130e` | `docs:line 141` | YES | YES | YES | N/A | **PASS** |
| `FR-08` | FR | `FR-08` \| SQL Query & Execution \| The system shall support semantic query inte | `84a130e` | `docs:line 142` | YES | YES | YES | N/A | **PASS** |
| `FR-088` | FR | `FR-088` \| FR-1.22 \| 7 \| `mcp` \| `should` \| Functional capability covered b | `84a130e` | `docs:line 607` | YES | YES | YES | N/A | **PASS** |
| `FR-089` | FR | `FR-089` \| FR-1.29 \| 1 \| `internal` \| `should` \| Functional capability cove | `84a130e` | `docs:line 608` | YES | YES | YES | N/A | **PASS** |
| `FR-09` | FR | `FR-09` \| Context Management \| The system shall support build context (full) a | `84a130e` | `docs:line 143` | YES | YES | YES | N/A | **PASS** |
| `FR-090` | FR | `FR-090` \| FR-1.34 \| 65 \| `internal` \| `should` \| Functional capability cov | `84a130e` | `docs:line 609` | YES | YES | YES | N/A | **PASS** |
| `FR-091` | FR | `FR-091` \| FR-1.41 \| 6 \| `internal` \| `should` \| Functional capability cove | `84a130e` | `docs:line 610` | YES | YES | YES | N/A | **PASS** |
| `FR-092` | FR | `FR-092` \| FR-2.2 \| 8 \| `internal` \| `should` \| Functional capability cover | `84a130e` | `docs:line 611` | YES | YES | YES | N/A | **PASS** |
| `FR-093` | FR | `FR-093` \| R2 \| 8 \| `internal` \| `should` \| Functional capability covered b | `84a130e` | `docs:line 612` | YES | YES | YES | N/A | **PASS** |
| `FR-094` | FR | `FR-094` \| R2.15 \| 1 \| `internal` \| `should` \| Functional capability covere | `84a130e` | `docs:line 613` | YES | YES | YES | N/A | **PASS** |
| `FR-095` | FR | `FR-095` \| R5 \| 4 \| `internal` \| `should` \| Functional capability covered b | `84a130e` | `docs:line 614` | YES | YES | YES | N/A | **PASS** |
| `FR-096` | FR | `FR-096` \| unit \| 51 \| `a2a,mcp` \| `should` \| Unit (W28C-1711-R3 ADD-REQ cl | `84a130e` | `docs:line 625` | YES | YES | YES | N/A | **PASS** |
| `FR-097` | FR | `FR-097` \| application \| 20 \| `a2a,mcp,webui` \| `should` \| Application (W28 | `84a130e` | `docs:line 626` | YES | YES | YES | N/A | **PASS** |
| `FR-098` | FR | `FR-098` \| system \| 23 \| `a2a,mcp` \| `should` \| System (W28C-1711-R3 ADD-RE | `84a130e` | `docs:line 627` | YES | YES | YES | N/A | **PASS** |
| `FR-099` | FR | `FR-099` \| smoke \| 1 \| `internal` \| `should` \| Smoke (W28C-1711-R3 ADD-REQ  | `84a130e` | `docs:line 628` | YES | YES | YES | N/A | **PASS** |
| `FR-10` | FR | `FR-10` \| Context Management \| The system shall support rebuild context for ta | `84a130e` | `docs:line 144` | YES | YES | YES | N/A | **PASS** |
| `FR-100` | FR | `W28E-1806A-REQ-008` \| `FR-84` to `FR-87`, `FR-100` to `FR-103` \| `UC-84` to ` | `84a130e` | `docs:line 532` | YES | YES | YES | N/A | **PASS** |
| `FR-103` | FR | `W28E-1806A-REQ-008` \| `FR-84` to `FR-87`, `FR-100` to `FR-103` \| `UC-84` to ` | `84a130e` | `docs:line 532` | YES | YES | YES | N/A | **PASS** |
| `FR-104` | FR | `W28E-1806A-REQ-015` \| `FR-104`, `FR-105`, `NFR-14` \| `UC-81`, `UC-82`, `UC-83 | `84a130e` | `docs:line 539` | YES | YES | YES | N/A | **PASS** |
| `FR-105` | FR | `W28E-1806A-REQ-015` \| `FR-104`, `FR-105`, `NFR-14` \| `UC-81`, `UC-82`, `UC-83 | `84a130e` | `docs:line 539` | YES | YES | YES | N/A | **PASS** |
| `FR-106` | FR | `W28E-1806A-REQ-016` \| `NFR-19`, `NFR-20`, `NFR-21`, `FR-106`, `FR-107` \| `UC- | `84a130e` | `docs:line 540` | YES | YES | YES | N/A | **PASS** |
| `FR-107` | FR | `W28E-1806A-REQ-016` \| `NFR-19`, `NFR-20`, `NFR-21`, `FR-106`, `FR-107` \| `UC- | `84a130e` | `docs:line 540` | YES | YES | YES | N/A | **PASS** |
| `FR-11` | FR | `FR-11` \| Context Management \| The system shall support update context as an a | `84a130e` | `docs:line 145` | YES | YES | YES | N/A | **PASS** |
| `FR-12` | FR | `FR-12` \| Context Management \| The system shall support view context as an aud | `84a130e` | `docs:line 146` | YES | YES | YES | N/A | **PASS** |
| `FR-13` | FR | `FR-13` \| Context Management \| The system shall support view full context as a | `84a130e` | `docs:line 147` | YES | YES | YES | N/A | **PASS** |
| `FR-14` | FR | `FR-14` \| Context Management \| The system shall support validate context as an | `84a130e` | `docs:line 148` | YES | YES | YES | N/A | **PASS** |
| `FR-15` | FR | `FR-15` \| Context Management \| The system shall support view context build sta | `84a130e` | `docs:line 149` | YES | YES | YES | N/A | **PASS** |
| `FR-16` | FR | `FR-16` \| Context Management \| The system shall support download context as an | `84a130e` | `docs:line 150` | YES | YES | YES | N/A | **PASS** |
| `FR-17` | FR | `FR-17` \| Context Management \| The system shall support view tables as an audi | `84a130e` | `docs:line 151` | YES | YES | YES | N/A | **PASS** |
| `FR-18` | FR | `FR-18` \| Context Management \| The system shall support context quality metric | `84a130e` | `docs:line 152` | YES | YES | YES | N/A | **PASS** |
| `FR-19` | FR | `FR-19` \| Job Management \| The system shall support view job status as an audi | `84a130e` | `docs:line 153` | YES | YES | YES | N/A | **PASS** |
| `FR-20` | FR | `FR-20` \| Job Management \| The system shall support list jobs as an auditable  | `84a130e` | `docs:line 154` | YES | YES | YES | N/A | **PASS** |
| `FR-21` | FR | `FR-21` \| Job Management \| The system shall support view job details as an aud | `84a130e` | `docs:line 155` | YES | YES | YES | N/A | **PASS** |
| `FR-22` | FR | `FR-22` \| Job Management \| The system shall support delete job as an auditable | `84a130e` | `docs:line 156` | YES | YES | YES | N/A | **PASS** |
| `FR-23` | FR | `FR-23` \| Job Management \| The system shall support stop running job as an aud | `84a130e` | `docs:line 157` | YES | YES | YES | N/A | **PASS** |
| `FR-24` | FR | `FR-24` \| Job Management \| The system shall support cross-interface job lifecy | `84a130e` | `docs:line 158` | YES | YES | YES | N/A | **PASS** |
| `FR-25` | FR | `FR-25` \| Job Management \| The system shall support cross-interface error cont | `84a130e` | `docs:line 159` | YES | YES | YES | N/A | **PASS** |
| `FR-26` | FR | `FR-26` \| Job Management \| The system shall support cross-interface formatting | `84a130e` | `docs:line 160` | YES | YES | YES | N/A | **PASS** |
| `FR-27` | FR | `FR-27` \| Job Management \| The system shall support async wait=false job resol | `84a130e` | `docs:line 161` | YES | YES | YES | N/A | **PASS** |
| `FR-28` | FR | `FR-28` \| Authentication & Session \| The system shall support web ui login as  | `84a130e` | `docs:line 162` | YES | YES | YES | N/A | **PASS** |
| `FR-29` | FR | `FR-29` \| Authentication & Session \| The system shall support web ui logout as | `84a130e` | `docs:line 163` | YES | YES | YES | N/A | **PASS** |
| `FR-30` | FR | `FR-30` \| Authentication & Session \| The system shall support api key authenti | `84a130e` | `docs:line 164` | YES | YES | YES | N/A | **PASS** |
| `FR-31` | FR | `FR-31` \| Authentication & Session \| The system shall support cross-interface  | `84a130e` | `docs:line 165` | YES | YES | YES | N/A | **PASS** |
| `FR-32` | FR | `FR-32` \| Authentication & Session \| The system shall support cross-interface  | `84a130e` | `docs:line 166` | YES | YES | YES | N/A | **PASS** |
| `FR-33` | FR | `FR-33` \| Authentication & Session \| The system shall support web ui user mana | `84a130e` | `docs:line 167` | YES | YES | YES | N/A | **PASS** |
| `FR-34` | FR | `FR-34` \| Configuration \| The system shall support view configuration as an au | `84a130e` | `docs:line 168` | YES | YES | YES | N/A | **PASS** |
| `FR-35` | FR | `FR-35` \| Configuration \| The system shall support configuration chain integri | `84a130e` | `docs:line 169` | YES | YES | YES | N/A | **PASS** |
| `FR-36` | FR | `FR-36` \| Configuration \| The system shall support validate config at startup  | `84a130e` | `docs:line 170` | YES | YES | YES | N/A | **PASS** |
| `FR-37` | FR | `FR-37` \| Configuration \| The system shall support config rebuild trigger as a | `84a130e` | `docs:line 171` | YES | YES | YES | N/A | **PASS** |
| `FR-38` | FR | `FR-38` \| Configuration \| The system shall support view feature flags as an au | `84a130e` | `docs:line 172` | YES | YES | YES | N/A | **PASS** |
| `FR-39` | FR | `FR-39` \| Metadata Administration \| The system shall support view table metada | `84a130e` | `docs:line 173` | YES | YES | YES | N/A | **PASS** |
| `FR-40` | FR | `FR-40` \| Metadata Administration \| The system shall support update table meta | `84a130e` | `docs:line 174` | YES | YES | YES | N/A | **PASS** |
| `FR-41` | FR | `FR-41` \| Metadata Administration \| The system shall support search tables as  | `84a130e` | `docs:line 175` | YES | YES | YES | N/A | **PASS** |
| `FR-42` | FR | `FR-42` \| Metadata Administration \| The system shall support view sample data  | `84a130e` | `docs:line 176` | YES | YES | YES | N/A | **PASS** |
| `FR-43` | FR | `FR-43` \| Metadata Administration \| The system shall support view field descri | `84a130e` | `docs:line 177` | YES | YES | YES | N/A | **PASS** |
| `FR-44` | FR | `FR-44` \| Metadata Administration \| The system shall support context admin cov | `84a130e` | `docs:line 178` | YES | YES | YES | N/A | **PASS** |
| `FR-45` | FR | `FR-45` \| Observability & Monitoring \| The system shall support view health st | `84a130e` | `docs:line 179` | YES | YES | YES | N/A | **PASS** |
| `FR-46` | FR | `FR-46` \| Observability & Monitoring \| The system shall support view server st | `84a130e` | `docs:line 180` | YES | YES | YES | N/A | **PASS** |
| `FR-47` | FR | `FR-47` \| Observability & Monitoring \| The system shall support view activity  | `84a130e` | `docs:line 181` | YES | YES | YES | N/A | **PASS** |
| `FR-48` | FR | `FR-48` \| Observability & Monitoring \| The system shall support view logs as a | `84a130e` | `docs:line 182` | YES | YES | YES | N/A | **PASS** |
| `FR-49` | FR | `FR-49` \| Observability & Monitoring \| The system shall support download logs  | `84a130e` | `docs:line 183` | YES | YES | YES | N/A | **PASS** |
| `FR-50` | FR | `FR-50` \| Observability & Monitoring \| The system shall support clear logs as  | `84a130e` | `docs:line 184` | YES | YES | YES | N/A | **PASS** |
| `FR-51` | FR | `FR-51` \| Observability & Monitoring \| The system shall support api readiness  | `84a130e` | `docs:line 185` | YES | YES | YES | N/A | **PASS** |
| `FR-52` | FR | `FR-52` \| Web UI Operations \| The system shall support web ui dashboard as an  | `84a130e` | `docs:line 186` | YES | YES | YES | N/A | **PASS** |
| `FR-53` | FR | `FR-53` \| Web UI Operations \| The system shall support web ui query panel as a | `84a130e` | `docs:line 187` | YES | YES | YES | N/A | **PASS** |
| `FR-54` | FR | `FR-54` \| Web UI Operations \| The system shall support web ui jobs panel as an | `84a130e` | `docs:line 188` | YES | YES | YES | N/A | **PASS** |
| `FR-55` | FR | `FR-55` \| Web UI Operations \| The system shall support web ui data context pan | `84a130e` | `docs:line 189` | YES | YES | YES | N/A | **PASS** |
| `FR-56` | FR | `FR-56` \| Web UI Operations \| The system shall support web ui configuration pa | `84a130e` | `docs:line 190` | YES | YES | YES | N/A | **PASS** |
| `FR-57` | FR | `FR-57` \| Web UI Operations \| The system shall support web ui authentication p | `84a130e` | `docs:line 191` | YES | YES | YES | N/A | **PASS** |
| `FR-58` | FR | `FR-58` \| Web UI Operations \| The system shall support web ui activity panel a | `84a130e` | `docs:line 192` | YES | YES | YES | N/A | **PASS** |
| `FR-59` | FR | `FR-59` \| Web UI Operations \| The system shall support web ui logs panel as an | `84a130e` | `docs:line 193` | YES | YES | YES | N/A | **PASS** |
| `FR-60` | FR | `FR-60` \| Web UI Operations \| The system shall support web ui tables panel as  | `84a130e` | `docs:line 194` | YES | YES | YES | N/A | **PASS** |
| `FR-61` | FR | `FR-61` \| Web UI Operations \| The system shall support web ui api document pan | `84a130e` | `docs:line 195` | YES | YES | YES | N/A | **PASS** |
| `FR-62` | FR | `FR-62` \| Web UI Operations \| The system shall support web ui mcp test panel a | `84a130e` | `docs:line 196` | YES | YES | YES | N/A | **PASS** |
| `FR-63` | FR | `FR-63` \| Web UI Operations \| The system shall support web ui a2a test panel a | `84a130e` | `docs:line 197` | YES | YES | YES | N/A | **PASS** |
| `FR-64` | FR | `FR-64` \| MCP Protocol \| The system shall support mcp `initialize` as an audit | `84a130e` | `docs:line 198` | YES | YES | YES | N/A | **PASS** |
| `FR-65` | FR | `FR-65` \| MCP Protocol \| The system shall support mcp tools list as an auditab | `84a130e` | `docs:line 199` | YES | YES | YES | N/A | **PASS** |
| `FR-66` | FR | `FR-66` \| MCP Protocol \| The system shall support mcp tool call (query_databas | `84a130e` | `docs:line 200` | YES | YES | YES | N/A | **PASS** |
| `FR-67` | FR | `FR-67` \| MCP Protocol \| The system shall support mcp resources list/read as a | `84a130e` | `docs:line 201` | YES | YES | YES | N/A | **PASS** |
| `FR-68` | FR | `FR-68` \| MCP Protocol \| The system shall support mcp streamable http as an au | `84a130e` | `docs:line 202` | YES | YES | YES | N/A | **PASS** |
| `FR-69` | FR | `FR-69` \| MCP Protocol \| The system shall support mcp http json-rpc as an audi | `84a130e` | `docs:line 203` | YES | YES | YES | N/A | **PASS** |
| `FR-70` | FR | `FR-70` \| MCP Protocol \| The system shall support mcp legacy sse as an auditab | `84a130e` | `docs:line 204` | YES | YES | YES | N/A | **PASS** |
| `FR-71` | FR | `FR-71` \| MCP Protocol \| The system shall support mcp stdio mode as an auditab | `84a130e` | `docs:line 205` | YES | YES | YES | N/A | **PASS** |
| `FR-72` | FR | `FR-72` \| MCP Protocol \| The system shall support mcp async wait=false as an a | `84a130e` | `docs:line 206` | YES | YES | YES | N/A | **PASS** |
| `FR-73` | FR | `FR-73` \| A2A Protocol \| The system shall support a2a websocket connection as  | `84a130e` | `docs:line 207` | YES | YES | YES | N/A | **PASS** |
| `FR-74` | FR | `FR-74` \| A2A Protocol \| The system shall support a2a query submission as an a | `84a130e` | `docs:line 208` | YES | YES | YES | N/A | **PASS** |
| `FR-75` | FR | `FR-75` \| A2A Protocol \| The system shall support a2a custom messages as an au | `84a130e` | `docs:line 209` | YES | YES | YES | N/A | **PASS** |
| `FR-76` | FR | `FR-76` \| A2A Protocol \| The system shall support a2a real-time updates as an  | `84a130e` | `docs:line 210` | YES | YES | YES | N/A | **PASS** |
| `FR-77` | FR | `FR-77` \| System Operations \| The system shall support start servers as an aud | `84a130e` | `docs:line 211` | YES | YES | YES | N/A | **PASS** |
| `FR-78` | FR | `FR-78` \| System Operations \| The system shall support stop servers as an audi | `84a130e` | `docs:line 212` | YES | YES | YES | N/A | **PASS** |
| `FR-79` | FR | `FR-79` \| System Operations \| The system shall support restart servers as an a | `84a130e` | `docs:line 213` | YES | YES | YES | N/A | **PASS** |
| `FR-80` | FR | `FR-80` \| System Operations \| The system shall support view server status as a | `84a130e` | `docs:line 214` | YES | YES | YES | N/A | **PASS** |
| `FR-81` | FR | `FR-81` \| System Operations \| The system shall support docker fast-fail profil | `84a130e` | `docs:line 215` | YES | YES | YES | N/A | **PASS** |
| `FR-82` | FR | `FR-82` \| System Operations \| The system shall support docker full profile (48 | `84a130e` | `docs:line 216` | YES | YES | YES | N/A | **PASS** |
| `FR-83` | FR | `FR-83` \| System Operations \| The system shall support llm model swap as an au | `84a130e` | `docs:line 217` | YES | YES | YES | N/A | **PASS** |
| `FR-84` | FR | `FR-84` \| Multi-Language Support \| The system shall support query in non-engli | `84a130e` | `docs:line 218` | YES | YES | YES | N/A | **PASS** |
| `FR-85` | FR | `FR-85` \| Multi-Language Support \| The system shall support spanish discovery  | `84a130e` | `docs:line 219` | YES | YES | YES | N/A | **PASS** |
| `FR-86` | FR | `FR-86` \| Multi-Language Support \| The system shall support spanish legacy fal | `84a130e` | `docs:line 220` | YES | YES | YES | N/A | **PASS** |
| `FR-87` | FR | `FR-87` \| Multi-Language Support \| The system shall support multi-language con | `84a130e` | `docs:line 221` | YES | YES | YES | N/A | **PASS** |
| `FR-88` | FR | `W28E-1806A-REQ-003` \| `FR-03`, `FR-88`, `FR-89`, `FR-90` \| `UC-03`, `UC-21` \ | `84a130e` | `docs:line 527` | YES | YES | YES | N/A | **PASS** |
| `FR-89` | FR | `W28E-1806A-REQ-003` \| `FR-03`, `FR-88`, `FR-89`, `FR-90` \| `UC-03`, `UC-21` \ | `84a130e` | `docs:line 527` | YES | YES | YES | N/A | **PASS** |
| `FR-90` | FR | `W28E-1806A-REQ-003` \| `FR-03`, `FR-88`, `FR-89`, `FR-90` \| `UC-03`, `UC-21` \ | `84a130e` | `docs:line 527` | YES | YES | YES | N/A | **PASS** |
| `FR-91` | FR | `W28E-1806A-REQ-004` \| `FR-09` to `FR-18`, `FR-91`, `FR-92`, `FR-93` \| `UC-09` | `84a130e` | `docs:line 528` | YES | YES | YES | N/A | **PASS** |
| `FR-92` | FR | `W28E-1806A-REQ-004` \| `FR-09` to `FR-18`, `FR-91`, `FR-92`, `FR-93` \| `UC-09` | `84a130e` | `docs:line 528` | YES | YES | YES | N/A | **PASS** |
| `FR-93` | FR | `W28E-1806A-REQ-004` \| `FR-09` to `FR-18`, `FR-91`, `FR-92`, `FR-93` \| `UC-09` | `84a130e` | `docs:line 528` | YES | YES | YES | N/A | **PASS** |
| `FR-94` | FR | `W28E-1806A-REQ-005` \| `FR-94`, `FR-95` \| `UC-12`, `UC-15` \| `system_context` | `84a130e` | `docs:line 529` | YES | YES | YES | N/A | **PASS** |
| `FR-95` | FR | `W28E-1806A-REQ-005` \| `FR-94`, `FR-95` \| `UC-12`, `UC-15` \| `system_context` | `84a130e` | `docs:line 529` | YES | YES | YES | N/A | **PASS** |
| `FR-96` | FR | `W28E-1806A-REQ-006` \| `FR-39` to `FR-44`, `FR-96`, `FR-97` \| `UC-39` to `UC-4 | `84a130e` | `docs:line 530` | YES | YES | YES | N/A | **PASS** |
| `FR-97` | FR | `W28E-1806A-REQ-006` \| `FR-39` to `FR-44`, `FR-96`, `FR-97` \| `UC-39` to `UC-4 | `84a130e` | `docs:line 530` | YES | YES | YES | N/A | **PASS** |
| `FR-98` | FR | `W28E-1806A-REQ-007` \| `FR-17`, `FR-60`, `FR-98`, `FR-99` \| `UC-17`, `UC-60` \ | `84a130e` | `docs:line 531` | YES | YES | YES | N/A | **PASS** |
| `FR-99` | FR | `W28E-1806A-REQ-007` \| `FR-17`, `FR-60`, `FR-98`, `FR-99` \| `UC-17`, `UC-60` \ | `84a130e` | `docs:line 531` | YES | YES | YES | N/A | **PASS** |
| `NF-001` | NF | `NF-001` \| `NFR-01` \| Configuration precedence remains deterministic and expli | `84a130e` | `docs:line 346` | YES | YES | YES | N/A | **PASS** |
| `NF-003` | NF | `NF-003` \| `NFR-03`, `NFR-10`, `NFR-21` \| Secrets, authentication, authorisati | `84a130e` | `docs:line 347` | YES | YES | YES | N/A | **PASS** |
| `NF-013` | NF | `NF-013` \| `NFR-13`, `NFR-17`, `NFR-18` \| Documentation, traceability, tier or | `84a130e` | `docs:line 348` | YES | YES | YES | N/A | **PASS** |
| `NF-015` | NF | `NF-015` \| `NFR-15` \| Docker and local runtime modes preserve equivalent endpo | `84a130e` | `docs:line 349` | YES | YES | YES | N/A | **PASS** |
| `NF-019` | NF | `NF-019` \| `NFR-19`, `NFR-20`, `NFR-21` \| Audit logging persists structured, r | `84a130e` | `docs:line 350` | YES | YES | YES | N/A | **PASS** |
| `UC-01` | UC | `FR-01` / `UC-01` \| Query / create async job \| Submit Natural Language Query ( | `84a130e` | `docs:line 57` | YES | YES | YES | N/A | **PASS** |
| `UC-02` | UC | `FR-02` / `UC-02` \| Query / execute sync \| Submit Natural Language Query (Sync | `84a130e` | `docs:line 58` | YES | YES | YES | N/A | **PASS** |
| `UC-03` | UC | `FR-03` / `UC-03` \| Query result / read \| View Query Result \| `read-only`, `r | `84a130e` | `docs:line 59` | YES | YES | YES | N/A | **PASS** |
| `UC-04` | UC | `FR-04` / `UC-04` \| SQL text / read \| View Generated SQL \| `read-only`, `read | `84a130e` | `docs:line 60` | YES | YES | YES | N/A | **PASS** |
| `UC-05` | UC | `FR-05` / `UC-05` \| Query / rerun \| Rerun Query \| `read-write` \| WebUI, MCP  | `84a130e` | `docs:line 61` | YES | YES | YES | N/A | **PASS** |
| `UC-06` | UC | `FR-06` / `UC-06` \| SQL text / copy \| Copy Generated SQL \| `read-only`, `read | `84a130e` | `docs:line 62` | YES | YES | YES | N/A | **PASS** |
| `UC-07` | UC | `FR-07` / `UC-07` \| Query / compare \| Cross-Interface Query Equivalence \| `re | `84a130e` | `docs:line 63` | YES | YES | YES | N/A | **PASS** |
| `UC-08` | UC | `FR-08` / `UC-08` \| Query / interpret \| Semantic Query Interpretation \| `read | `84a130e` | `docs:line 64` | YES | YES | YES | N/A | **PASS** |
| `UC-09` | UC | `FR-09` to `FR-18` / `UC-09` to `UC-18` \| Context / build, update, validate, re | `84a130e` | `docs:line 65` | YES | YES | YES | N/A | **PASS** |
| `UC-17` | UC | Metadata and tables browser \| `admin`, `read-only`, `read-write`, `profile-scop | `84a130e` | `docs:line 92` | YES | YES | YES | N/A | **PASS** |
| `UC-18` | UC | `FR-09` to `FR-18` / `UC-09` to `UC-18` \| Context / build, update, validate, re | `84a130e` | `docs:line 65` | YES | YES | YES | N/A | **PASS** |
| `UC-19` | UC | `FR-19` to `FR-27` / `UC-19` to `UC-27` \| Job / lifecycle \| View Job Status; L | `84a130e` | `docs:line 66` | YES | YES | YES | N/A | **PASS** |
| `UC-21` | UC | Result downloads and job record presentation \| `read-only`, `read-write`, `audi | `84a130e` | `docs:line 90` | YES | YES | YES | N/A | **PASS** |
| `UC-27` | UC | `FR-19` to `FR-27` / `UC-19` to `UC-27` \| Job / lifecycle \| View Job Status; L | `84a130e` | `docs:line 66` | YES | YES | YES | N/A | **PASS** |
| `UC-28` | UC | `FR-28` to `FR-33` / `UC-28` to `UC-33` \| Auth/session/users/API keys \| Web UI | `84a130e` | `docs:line 67` | YES | YES | YES | N/A | **PASS** |
| `UC-29` | UC | Login/session \| `UC-28`, `UC-29`, `UC-57` \| all authenticated principals | `84a130e` | `docs:line 120` | YES | YES | YES | N/A | **PASS** |
| `UC-33` | UC | `FR-28` to `FR-33` / `UC-28` to `UC-33` \| Auth/session/users/API keys \| Web UI | `84a130e` | `docs:line 67` | YES | YES | YES | N/A | **PASS** |
| `UC-34` | UC | `FR-34` to `FR-38` / `UC-34` to `UC-38` \| Config/profile / read-write \| View C | `84a130e` | `docs:line 68` | YES | YES | YES | N/A | **PASS** |
| `UC-38` | UC | `FR-34` to `FR-38` / `UC-34` to `UC-38` \| Config/profile / read-write \| View C | `84a130e` | `docs:line 68` | YES | YES | YES | N/A | **PASS** |
| `UC-39` | UC | `FR-39` to `FR-44` / `UC-39` to `UC-44` \| Metadata / read-update-search \| View | `84a130e` | `docs:line 69` | YES | YES | YES | N/A | **PASS** |
| `UC-42` | UC | Tables \| `UC-17`, `UC-39`, `UC-42`, `UC-60` \| `read-only`, `read-write`, `admi | `84a130e` | `docs:line 122` | YES | YES | YES | N/A | **PASS** |
| `UC-44` | UC | `FR-39` to `FR-44` / `UC-39` to `UC-44` \| Metadata / read-update-search \| View | `84a130e` | `docs:line 69` | YES | YES | YES | N/A | **PASS** |
| `UC-45` | UC | `FR-45` to `FR-51` / `UC-45` to `UC-51` \| Observability / read-clear \| View He | `84a130e` | `docs:line 70` | YES | YES | YES | N/A | **PASS** |
| `UC-46` | UC | Dashboard \| `UC-52`, `UC-46`, `UC-47` \| `read-only`, `read-write`, `admin` | `84a130e` | `docs:line 115` | YES | YES | YES | N/A | **PASS** |
| `UC-47` | UC | Dashboard \| `UC-52`, `UC-46`, `UC-47` \| `read-only`, `read-write`, `admin` | `84a130e` | `docs:line 115` | YES | YES | YES | N/A | **PASS** |
| `UC-49` | UC | Result downloads and job record presentation \| `read-only`, `read-write`, `audi | `84a130e` | `docs:line 90` | YES | YES | YES | N/A | **PASS** |
| `UC-50` | UC | Logs/activity \| `UC-45` to `UC-50`, `UC-58`, `UC-59` \| `audit-log`, `admin`; o | `84a130e` | `docs:line 121` | YES | YES | YES | N/A | **PASS** |
| `UC-51` | UC | `FR-45` to `FR-51` / `UC-45` to `UC-51` \| Observability / read-clear \| View He | `84a130e` | `docs:line 70` | YES | YES | YES | N/A | **PASS** |
| `UC-52` | UC | `FR-52` to `FR-63` / `UC-52` to `UC-63` \| WebUI pages/actions \| Web UI Dashboa | `84a130e` | `docs:line 71` | YES | YES | YES | N/A | **PASS** |
| `UC-53` | UC | Query panel \| `UC-01`, `UC-02`, `UC-53` \| `read-write`, `admin`; `read-only` v | `84a130e` | `docs:line 116` | YES | YES | YES | N/A | **PASS** |
| `UC-54` | UC | Jobs panel \| `UC-19` to `UC-27`, `UC-54` \| `read-only` read; `job-control`/`ad | `84a130e` | `docs:line 117` | YES | YES | YES | N/A | **PASS** |
| `UC-55` | UC | Data Context \| `UC-09` to `UC-18`, `UC-55` \| `read-only` read; `admin` rebuild | `84a130e` | `docs:line 118` | YES | YES | YES | N/A | **PASS** |
| `UC-56` | UC | Configuration/settings and profile CRUD \| `admin`, `group-admin`, `service` \|  | `84a130e` | `docs:line 94` | YES | YES | YES | N/A | **PASS** |
| `UC-57` | UC | About/profile/session identity \| `admin`, `read-write`, `read-only`, `restricte | `84a130e` | `docs:line 97` | YES | YES | YES | N/A | **PASS** |
| `UC-58` | UC | Logs/activity \| `UC-45` to `UC-50`, `UC-58`, `UC-59` \| `audit-log`, `admin`; o | `84a130e` | `docs:line 121` | YES | YES | YES | N/A | **PASS** |
| `UC-59` | UC | Logs/activity \| `UC-45` to `UC-50`, `UC-58`, `UC-59` \| `audit-log`, `admin`; o | `84a130e` | `docs:line 121` | YES | YES | YES | N/A | **PASS** |
| `UC-60` | UC | Metadata and tables browser \| `admin`, `read-only`, `read-write`, `profile-scop | `84a130e` | `docs:line 92` | YES | YES | YES | N/A | **PASS** |
| `UC-61` | UC | API/A2A/MCP docs and console surfaces \| `admin`, `read-write`, `service` \| `UC | `84a130e` | `docs:line 96` | YES | YES | YES | N/A | **PASS** |
| `UC-62` | UC | MCP/A2A test panels \| `UC-62`, `UC-63` \| `read-write`, `admin`, service diagno | `84a130e` | `docs:line 124` | YES | YES | YES | N/A | **PASS** |
| `UC-63` | UC | `FR-52` to `FR-63` / `UC-52` to `UC-63` \| WebUI pages/actions \| Web UI Dashboa | `84a130e` | `docs:line 71` | YES | YES | YES | N/A | **PASS** |
| `UC-64` | UC | `FR-64` to `FR-72` / `UC-64` to `UC-72` \| MCP lifecycle/tools \| MCP Initialize | `84a130e` | `docs:line 72` | YES | YES | YES | N/A | **PASS** |
| `UC-66` | UC | Tool-call cache governance \| `admin`, `service`, `read-write` \| `UC-01`, `UC-0 | `84a130e` | `docs:line 98` | YES | YES | YES | N/A | **PASS** |
| `UC-72` | UC | `FR-64` to `FR-72` / `UC-64` to `UC-72` \| MCP lifecycle/tools \| MCP Initialize | `84a130e` | `docs:line 72` | YES | YES | YES | N/A | **PASS** |
| `UC-73` | UC | `FR-73` to `FR-76` / `UC-73` to `UC-76` \| A2A actions \| A2A WebSocket Connecti | `84a130e` | `docs:line 73` | YES | YES | YES | N/A | **PASS** |
| `UC-76` | UC | `FR-73` to `FR-76` / `UC-73` to `UC-76` \| A2A actions \| A2A WebSocket Connecti | `84a130e` | `docs:line 73` | YES | YES | YES | N/A | **PASS** |
| `UC-77` | UC | `FR-77` to `FR-83` / `UC-77` to `UC-83` \| Operations / lifecycle \| Start Serve | `84a130e` | `docs:line 74` | YES | YES | YES | N/A | **PASS** |
| `UC-83` | UC | `FR-77` to `FR-83` / `UC-77` to `UC-83` \| Operations / lifecycle \| Start Serve | `84a130e` | `docs:line 74` | YES | YES | YES | N/A | **PASS** |
| `UC-84` | UC | `FR-84` to `FR-87` / `UC-84` to `UC-87` \| i18n / query-context \| Query in Non- | `84a130e` | `docs:line 75` | YES | YES | YES | N/A | **PASS** |
| `UC-87` | UC | `FR-84` to `FR-87` / `UC-84` to `UC-87` \| i18n / query-context \| Query in Non- | `84a130e` | `docs:line 75` | YES | YES | YES | N/A | **PASS** |

## Section B — Functional delivery coverage

| id | impl_committed | unit_test | integration_test | acceptance_test | surface_api | surface_mcp | surface_a2a | idam_role_negative | audit_event_emitted | ajobs_integration | preprod_deployed | preprod_smoke | sibling_regression | variation_pinned | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `FR-01` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-02` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-03` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-04` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-05` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-06` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-07` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-08` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-088` | PASS | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-089` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-09` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-090` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-091` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-092` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-093` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-094` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-095` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-096` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-097` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-098` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-099` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-10` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-100` | PASS | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-103` | PASS | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-104` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-105` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-106` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-107` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-11` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-12` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-13` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-14` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-15` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-16` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-17` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-18` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-19` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-20` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-21` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-22` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-23` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-24` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-25` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-26` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-27` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-28` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-29` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-30` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-31` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-32` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-33` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-34` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-35` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-36` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-37` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-38` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-39` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-40` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-41` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-42` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-43` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-44` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-45` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-46` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-47` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-48` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-49` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-50` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-51` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-52` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-53` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-54` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-55` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-56` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-57` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-58` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-59` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-60` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-61` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-62` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-63` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-64` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-65` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-66` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-67` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-68` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-69` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-70` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-71` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-72` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-73` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-74` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-75` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-76` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-77` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-78` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-79` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-80` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-81` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-82` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-83` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-84` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-85` | PASS | BOUND | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-86` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-87` | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-88` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-89` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-90` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-91` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-92` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-93` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-94` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-95` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-96` | PASS | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-97` | PASS | PASS | BOUND | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-98` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| `FR-99` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
## Section C — WebUI + E2E coverage

Stream-C evidence source: `cloud-dog-ai-platform-standards/working/evidence/W28E-1806C/current/`. Official local Docker Playwright: `07-local-docker-playwright-junit.xml` with 58 tests, 58 passed, 0 failed, 0 skipped. Supporting matrices: `02-playwright-coverage-matrix.tsv`, `03-axe-a11y-evidence.tsv`, `04-url-canonical-audit.tsv`, and `05-observation-closure-matrix.tsv`.

| page_or_flow | role | uc_id | playwright_spec | screenshot_or_raw_evidence | axe_a11y | style_conformance | url_canonical | positive_assertion | negative_assertion | webui_observation_closed | preprod_url_smoke | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Login | anonymous | `UC-28`, `UC-29` | `tests/e2e/w28e/07-url-style-a11y.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/login.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Dashboard / Status | admin | `UC-45`, `UC-46`, `UC-47`, `UC-52` | `tests/e2e/w28e/02-webui-base.spec.ts`, `tests/e2e/w28e/04-project-specific.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/root.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| New Query | admin, read-write | `UC-01`, `UC-02`, `UC-53` | `tests/e2e/w28e/02-webui-base.spec.ts`, `tests/e2e/w28e/04-project-specific.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/query.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Data Context | admin, read-only | `UC-09`, `UC-12`, `UC-15`, `UC-55` | `tests/e2e/w28e/04-project-specific.spec.ts`, `tests/e2e/w28e/06-phase2-scale.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/context.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Tables | admin, read-only | `UC-17`, `UC-42`, `UC-60` | `tests/e2e/w28e/04-project-specific.spec.ts`, `tests/e2e/w28e/06-phase2-scale.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/tables.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Files | admin | `CSR-018`, `CSR-020` | `tests/e2e/w28e/07-url-style-a11y.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/files.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Audit & Log | admin, audit-log | `UC-45`, `UC-50`, `UC-58`, `UC-59` | `tests/e2e/w28e/02-webui-base.spec.ts`, `tests/e2e/w28e/05-mcp-a2a.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/audit-log.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Admin Users | admin | `UC-28`, `UC-33`, `CSR-005`, `CSR-006` | `tests/e2e/w28e/02-webui-base.spec.ts`, `tests/e2e/w28e/03-common-conformance.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/admin-users.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Admin Groups | admin, group-admin | `UC-28`, `UC-33`, `PS-IDAM` | `tests/e2e/w28e/02-webui-base.spec.ts`, `tests/e2e/w28e/03-common-conformance.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/admin-groups.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Admin API Keys | admin | `UC-30`, `UC-33`, `CSR-034` | `tests/e2e/w28e/02-webui-base.spec.ts`, `tests/e2e/w28e/03-common-conformance.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/admin-api-keys.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Admin Roles | admin | `PS-IDAM` | `tests/e2e/w28e/03-common-conformance.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/admin-roles.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Admin RBAC | admin, group-admin | `PS-IDAM` | `tests/e2e/w28e/03-common-conformance.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/admin-rbac.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Developer API Docs | admin, read-write | `UC-61`, `CSR-012` | `tests/e2e/w28e/03-common-conformance.spec.ts`, `tests/e2e/w28e/07-url-style-a11y.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/developer-api-docs.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Developer MCP Console | admin, read-write | `UC-62`, `UC-64` to `UC-72` | `tests/e2e/w28e/03-common-conformance.spec.ts`, `tests/e2e/w28e/05-mcp-a2a.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/developer-mcp-console.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Developer A2A Console | admin, read-write | `UC-63`, `UC-73` to `UC-76` | `tests/e2e/w28e/03-common-conformance.spec.ts`, `tests/e2e/w28e/05-mcp-a2a.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/developer-a2a-console.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| System Jobs | admin, job-control | `UC-19` to `UC-27`, `UC-54` | `tests/e2e/w28e/02-webui-base.spec.ts`, `tests/e2e/w28e/03-common-conformance.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/system-jobs.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| System Settings | admin | `UC-34`, `UC-38`, `UC-56` | `tests/e2e/w28e/03-common-conformance.spec.ts`, `tests/e2e/w28e/07-url-style-a11y.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/system-settings.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| System About | admin, read-only | `UC-57`, `CSR-029` | `tests/e2e/w28e/03-common-conformance.spec.ts`, `tests/e2e/w28e/07-url-style-a11y.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/system-about.png` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Legacy alias redirects | admin | `WURL-002`, `WURL-004`, `WURL-010` | `tests/e2e/w28e/07-url-style-a11y.spec.ts` | `raw/playwright-local-evidence/current/07-url-style-a11y/legacy-alias-redirects.json` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| Phase 1 and Phase 2 context scale | admin | `FR-104`, `FR-105`, `UC-81`, `UC-82`, `UC-83` | `tests/e2e/w28e/04-project-specific.spec.ts`, `tests/e2e/w28e/06-phase2-scale.spec.ts` | `raw/playwright-local-evidence/current/07-phase2-scale/p2-01-all-48-tables.json` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
| MCP/A2A WebUI loops | admin, read-write | `UC-62`, `UC-63`, `UC-64` to `UC-76` | `tests/e2e/w28e/05-mcp-a2a.spec.ts` | `raw/playwright-local-evidence/current/06-section-5-mcp-a2a/05m-logs.json` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **PASS** |
