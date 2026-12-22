# Architecture, ERD, Actor Matrix & Sequence Diagrams

## 1. Architecture Diagram
```mermaid
flowchart LR
    Client["Client (Minimal Web UI / Swagger / LO .oxt Extension)"] -->|HTTPS/JSON :8000| API["Own REST API (FastAPI /api/v1)"]
    API -->|SQL :5432| PG[("PostgreSQL 18\n(9 tables)")]
    API -->|HTTP :11434| OL["Ollama (localhost)\nllama3.2:1b"]
    API -->|HTTP :8081| LT["LanguageTool (localhost)\nSelf-Hosted"]
    API -->|UNO URP :2002| LO["LibreOffice Headless\n(Isolated Profile)"]
    API --> FS[("workspace/<owner_id>/<doc_id>/\nv1.odt, v2.odt, final.pdf")]
```

## 2. Actor Matrix (RBAC)
| Actor | Allowed Actions |
| --- | --- |
| **Administrator** (`admin`) | Deployment, model and tool configuration, access policy, full document access |
| **Document owner / editor** (`editor`) | Create, upload, edit, request AI suggestions, approve or reject, apply, restore, export |
| **Reviewer** (`reviewer`) | Comment and validate proposed changes (cannot upload or apply) |
| **Read-only user** (`reader`) | View authorized final versions only |

## 3. Entity-Relationship Diagram (ERD)
```mermaid
erDiagram
    users ||--o{ documents : owns
    documents ||--o{ document_versions : has
    documents ||--o{ edit_requests : receives
    edit_requests ||--o{ ai_suggestions : produces
    ai_suggestions ||--o{ review_decisions : receives
    edit_requests ||--o{ tool_calls : logs
    users ||--o{ audit_events : triggers
    documents ||--o{ audit_events : subject_of
```

## 4. Sequence Diagram — Full Approval & Export Scenario
```mermaid
sequenceDiagram
    actor U as User
    participant UI as Client UI / .oxt
    participant API as Own REST API
    participant UNO as LibreOffice (UNO)
    participant OL as Ollama
    participant LT as LanguageTool
    participant DB as PostgreSQL

    U->>UI: Import sample.odt
    UI->>API: POST /api/v1/documents/import
    API->>DB: save document + version v1
    U->>UI: Select paragraph, ask AI to rewrite
    UI->>API: POST /api/v1/documents/{id}/ai/suggest
    API->>UNO: extract selected paragraph
    API->>OL: POST /api/chat (structured rewrite)
    OL-->>API: suggested_text + rationale
    API->>DB: store suggestion (proposed)
    API-->>UI: original vs suggestion
    U->>UI: Proofread text
    UI->>API: POST /api/v1/documents/{id}/proofread
    API->>LT: POST /v2/check
    LT-->>API: matches with offsets
    U->>UI: Approve & Apply
    UI->>API: POST .../review (approve)
    UI->>API: POST .../apply
    API->>UNO: replace only approved paragraph
    API->>DB: version v2 + audit event
    API->>UNO: export PDF
    API-->>UI: v2 and PDF ready
```
