# API payload samples v1

Status: **Reference, generated from a real run on 2026-12-11.** Every request and response below was captured from the
running FastAPI apps (platform, strategy and optimization) with `fastapi.testclient.TestClient`, one temporary SQLite
database, a temporary object store and the `mock` LLM provider (the same set-up as `optimization_svc/tests/test_optimization_api.py`
and `tests/test_v1_e2e.py`). Test data: `localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/DS01_NorthwindSnacks_US_Awareness_simplified`.

Index and rules (auth, error envelope, codes, limits): [09_api_contract.md](09_api_contract.md).
Field meanings: [../data/data_dictionary_v1.md](../data/data_dictionary_v1.md). Tables: [../data/07_data_model_erd.md](../data/07_data_model_erd.md).

Conventions in this file:

- Bearer tokens are shown as `<token>` and passwords as `<password>`.
- Long arrays keep the first one or two items, then a string `"... trimmed (N items in total)"`. Long texts end in `... trimmed`.
  Parts that repeat another part of the same document are replaced by `"... trimmed (same as ...)"`.
- IDs, hashes and timestamps are the real captured values of that run. Your values differ.
- The mock provider writes deterministic text; a live model writes different prose but the same shape.
- Every response also carries the header `X-Request-Id` (the error envelope repeats it as `error.request_id`).

Contents: [1. Platform](#1-platform-apiplatformv1) | [2. Strategy](#2-strategy-apistrategyv1) |
[3. Optimization](#3-optimization-apioptimizationv1) | [4. Shapes not captured](#4-shapes-from-code-not-captured)

---

## 1. Platform (`/api/platform/v1`)

### 1.1 Health (every service)

#### GET /health (platform_svc)

Request: `GET /health`

Response: **200**

```json
{
  "service": "platform_svc",
  "status": "ok",
  "app_env": "local",
  "llm_provider": null
}
```

#### GET /health (strategy_svc)

Request: `GET /health`

Response: **200**

```json
{
  "service": "strategy_svc",
  "status": "ok",
  "app_env": "local",
  "llm_provider": "mock"
}
```

#### GET /health (optimization_svc)

Request: `GET /health`

Response: **200**

```json
{
  "service": "optimization_svc",
  "status": "ok",
  "app_env": "local",
  "llm_provider": "mock"
}
```

### 1.2 Sign in, session, environments

#### POST /auth/login: success (end user)

The token is opaque. Send it as `Authorization: Bearer <token>` to every service.

Request: `POST /api/platform/v1/auth/login`

```json
{
  "username": "nike.planner",
  "password": "<password>"
}
```

Response: **200**

```json
{
  "token": "<token>",
  "user": {
    "user_id": "usr_c4fe3c29919741c0",
    "username": "nike.planner",
    "role": "end_user",
    "active_environment_id": "nike",
    "home_environment_id": "nike",
    "environments": [
      {
        "environment_id": "nike",
        "display_name": "Nike",
        "client_name": "Nike",
        "status": "active"
      }
    ]
  }
}
```

#### POST /auth/login: success (global admin, no home environment)

Request: `POST /api/platform/v1/auth/login`

```json
{
  "username": "admin",
  "password": "<password>"
}
```

Response: **200**

```json
{
  "token": "<token>",
  "user": {
    "user_id": "usr_8aa02012919d2303",
    "username": "admin",
    "role": "admin",
    "active_environment_id": "nike",
    "home_environment_id": null,
    "environments": [
      {
        "environment_id": "nike",
        "display_name": "Nike",
        "client_name": "Nike",
        "status": "active"
      },
      {
        "environment_id": "target",
        "display_name": "Target",
        "client_name": "Target",
        "status": "active"
      }
    ]
  }
}
```

#### POST /auth/login: wrong password (401)

Request: `POST /api/platform/v1/auth/login`

```json
{
  "username": "nike.planner",
  "password": "<password>"
}
```

Response: **401**

```json
{
  "error": {
    "code": "UNAUTHENTICATED",
    "message": "invalid username or password",
    "request_id": "req_d6dbcea1c94709bc",
    "trace_id": null,
    "details": {}
  }
}
```

#### POST /auth/login: body fails validation (422)

Input values are never echoed; only the field and the rule that failed.

Request: `POST /api/platform/v1/auth/login`

```json
{
  "username": ""
}
```

Response: **422**

```json
{
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "the request is not valid",
    "request_id": "req_f8ba3d6ef9a1de2a",
    "trace_id": null,
    "details": {
      "fields": [
        {
          "field": "username",
          "rule": "string_too_short"
        },
        {
          "field": "password",
          "rule": "missing"
        }
      ]
    }
  }
}
```

#### GET /me

Request: `GET /api/platform/v1/me`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "user_id": "usr_c4fe3c29919741c0",
  "username": "nike.planner",
  "role": "end_user",
  "active_environment_id": "nike",
  "home_environment_id": "nike",
  "environments": [
    {
      "environment_id": "nike",
      "display_name": "Nike",
      "client_name": "Nike",
      "status": "active"
    }
  ]
}
```

#### GET /me without a token (401)

Request: `GET /api/platform/v1/me`

Response: **401**

```json
{
  "error": {
    "code": "UNAUTHENTICATED",
    "message": "sign in required",
    "request_id": "req_bc324507edc3f62b",
    "trace_id": null,
    "details": {}
  }
}
```

#### GET /environments (end user: own environment only)

Request: `GET /api/platform/v1/environments`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "environment_id": "nike",
      "display_name": "Nike",
      "client_name": "Nike",
      "status": "active"
    }
  ]
}
```

#### GET /environments (global admin: every active environment)

Request: `GET /api/platform/v1/environments`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "environment_id": "nike",
      "display_name": "Nike",
      "client_name": "Nike",
      "status": "active"
    },
    {
      "environment_id": "target",
      "display_name": "Target",
      "client_name": "Target",
      "status": "active"
    }
  ]
}
```

#### POST /session/environment (admin)

Request: `POST /api/platform/v1/session/environment`  
Header: `Authorization: Bearer <token>`

```json
{
  "environment_id": "target"
}
```

Response: **200**

```json
{
  "active_environment_id": "target"
}
```

#### POST /session/environment as an end user (403)

Request: `POST /api/platform/v1/session/environment`  
Header: `Authorization: Bearer <token>`

```json
{
  "environment_id": "target"
}
```

Response: **403**

```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "admin role required",
    "request_id": "req_42bc3fd58de876d4",
    "trace_id": null,
    "details": {}
  }
}
```

#### POST /auth/logout (204)

Request: `POST /api/platform/v1/auth/logout`  
Header: `Authorization: Bearer <token>`

Response: **204**

_(no body)_

#### GET /me with the revoked token (401)

Request: `GET /api/platform/v1/me`  
Header: `Authorization: Bearer <token>`

Response: **401**

```json
{
  "error": {
    "code": "UNAUTHENTICATED",
    "message": "sign in required",
    "request_id": "req_1c8dfa79b2acb139",
    "trace_id": null,
    "details": {}
  }
}
```

### 1.3 Use cases and uploads

#### GET /use-cases

Optimization items also carry `defaults` (window and horizon days). The list has 33 items in the demo config.

Request: `GET /api/platform/v1/use-cases`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "use_case_id": "strategy_any_media_brief",
      "service": "strategy",
      "label": "Strategy: any client media brief (Excel)",
      "dataset_id": null,
      "accepts": [
        ".xlsx",
        ".xlsm"
      ]
    },
    {
      "use_case_id": "strategy_ds01_northwind_us_awareness",
      "service": "strategy",
      "label": "Strategy: Northwind Snacks, US, awareness (DS01)",
      "dataset_id": "DS01",
      "accepts": [
        ".xlsx",
        ".xlsm"
      ]
    },
    {
      "use_case_id": "strategy_ds02_lumora_uk_conversion",
      "service": "strategy",
      "label": "Strategy: Lumora Skincare, UK, conversion (DS02)",
      "dataset_id": "DS02",
      "accepts": [
        ".xlsx",
        ".xlsm"
      ]
    },
    {
      "use_case_id": "optimization_ds01_northwind_us_awareness",
      "service": "optimization",
      "label": "Optimization: Northwind Snacks, US, awareness (DS01)",
      "dataset_id": "DS01",
      "accepts": [
        ".csv"
      ],
      "defaults": {
        "window_days": 15,
        "horizon_days": 15
      }
    },
    "... trimmed (33 items in total)"
  ]
}
```

#### POST /uploads (multipart): stored (201)

Request: `POST /api/platform/v1/uploads`  
Header: `Authorization: Bearer <token>`

```json
{
  "multipart": {
    "file": "00_Media_Brief_IO.xlsx",
    "use_case_id": "strategy_ds01_northwind_us_awareness"
  }
}
```

Response: **201**

```json
{
  "upload_id": "upl_71a3512c99897ee5",
  "use_case_id": "strategy_ds01_northwind_us_awareness",
  "service": "strategy",
  "filename": "00_Media_Brief_IO.xlsx",
  "size_bytes": 8715,
  "sha256": "cc52a0cfb324809a8e70c468f9728d5778020c02f4e1bb7b68f32971e5898e00",
  "pii_status": "clean",
  "storage_uri": "local://nike/strategy/input/upl_71a3512c99897ee5/00_Media_Brief_IO.xlsx"
}
```

#### POST /uploads: extension not accepted by the use case (422)

Request: `POST /api/platform/v1/uploads`  
Header: `Authorization: Bearer <token>`

```json
{
  "multipart": {
    "file": "notes.txt",
    "use_case_id": "strategy_ds01_northwind_us_awareness"
  }
}
```

Response: **422**

```json
{
  "error": {
    "code": "FILE_TYPE_NOT_ALLOWED",
    "message": "this use case accepts .xlsx, .xlsm",
    "request_id": "req_1813fe0688104000",
    "trace_id": null,
    "details": {}
  }
}
```

#### POST /uploads: direct identifiers found (422 PII_BLOCKED)

The file is not stored; an `uploads` row with `pii_status = blocked` and an audit event `pii_blocked` are written.

Request: `POST /api/platform/v1/uploads`  
Header: `Authorization: Bearer <token>`

```json
{
  "multipart": {
    "file": "contacts.csv",
    "use_case_id": "optimization_ds01_northwind_us_awareness"
  }
}
```

Response: **422**

```json
{
  "error": {
    "code": "PII_BLOCKED",
    "message": "the file holds direct identifiers and was not stored",
    "request_id": "req_0d0899321eb707cf",
    "trace_id": null,
    "details": {
      "upload_id": "upl_0cbaccf7df25073e",
      "columns": [
        "Email"
      ],
      "findings": [
        {
          "column": "Email",
          "kind": "email",
          "count": 2
        },
        {
          "column": "Email",
          "kind": "identifier_column:email",
          "count": 1
        }
      ]
    }
  }
}
```

### 1.4 Feedback

#### POST /feedback (201)

Request: `POST /api/platform/v1/feedback`  
Header: `Authorization: Bearer <token>`

```json
{
  "run_id": "run_ecad66cff2295487",
  "rating": 4,
  "reason_code": "useful",
  "comment": "Clear reasoning"
}
```

Response: **201**

```json
{
  "feedback_id": "fbk_d24728d3b709b3ed"
}
```

#### POST /feedback: rating outside 1..5 (422)

Request: `POST /api/platform/v1/feedback`  
Header: `Authorization: Bearer <token>`

```json
{
  "run_id": "run_ecad66cff2295487",
  "rating": 9
}
```

Response: **422**

```json
{
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "the request is not valid",
    "request_id": "req_3350c57192bf7c7b",
    "trace_id": null,
    "details": {
      "fields": [
        {
          "field": "rating",
          "rule": "less_than_equal"
        }
      ]
    }
  }
}
```

### 1.5 Admin (role `admin`)

#### GET /admin/analytics

Request: `GET /api/platform/v1/admin/analytics`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "environment_id": "nike",
  "runs": {
    "total": 2,
    "by_status": {
      "succeeded": 2
    },
    "by_use_case": {
      "optimization": 1,
      "strategy": 1
    }
  },
  "approvals": {
    "total": 2
  },
  "llm": {
    "calls": 8,
    "errors": 0,
    "fallbacks": 0,
    "avg_latency_ms": 0.8
  },
  "feedback": {
    "count": 1,
    "avg_rating": 4.0
  }
}
```

#### GET /admin/analytics as an end user (403)

Request: `GET /api/platform/v1/admin/analytics`  
Header: `Authorization: Bearer <token>`

Response: **403**

```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "admin role required",
    "request_id": "req_c05d9e7c9e1faf13",
    "trace_id": null,
    "details": {}
  }
}
```

#### GET /admin/ai-ops?limit=3

Request: `GET /api/platform/v1/admin/ai-ops?limit=3`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "llm_call_id": "llm_09013becf12f37b9",
      "run_id": "run_ecad66cff2295487",
      "purpose": "optimization_chat",
      "provider_name": "mock",
      "model": "mock-deterministic",
      "prompt_version": "optimization.v3",
      "status": "ok",
      "error_code": null,
      "latency_ms": 1,
      "input_chars": 77568,
      "output_chars": 5384,
      "fallback": false,
      "created_at": "2026-12-10T23:44:05.052680+00:00"
    },
    {
      "llm_call_id": "llm_44a64604882847af",
      "run_id": "run_ecad66cff2295487",
      "purpose": "optimization_chat",
      "provider_name": "mock",
      "model": "mock-deterministic",
      "prompt_version": "optimization.v3",
      "status": "ok",
      "error_code": null,
      "latency_ms": 1,
      "input_chars": 77281,
      "output_chars": 791,
      "fallback": false,
      "created_at": "2026-12-10T23:44:04.985157+00:00"
    },
    "... trimmed (3 items in total)"
  ],
  "error_codes": {}
}
```

#### GET /admin/governance?limit=3

Request: `GET /api/platform/v1/admin/governance?limit=3`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "audit_events": [
    {
      "event_id": "aud_36a713e5c9952aba",
      "actor_user_id": "usr_52cd83ebf64cc3fc",
      "action": "login",
      "entity_type": "user",
      "entity_id": "usr_52cd83ebf64cc3fc",
      "request_id": "req_7ff849bf7cfff065",
      "created_at": "2026-12-10T23:44:05.738610+00:00",
      "detail": {}
    },
    {
      "event_id": "aud_3a3547ddc93675bd",
      "actor_user_id": "usr_c4fe3c29919741c0",
      "action": "feedback_recorded",
      "entity_type": "run",
      "entity_id": "run_ecad66cff2295487",
      "request_id": "req_941585d525f34606",
      "created_at": "2026-12-10T23:44:05.708645+00:00",
      "detail": {
        "rating": 4
      }
    },
    "... trimmed (3 items in total)"
  ],
  "uploads": [
    {
      "upload_id": "upl_a9bf17a6d7238955",
      "use_case_id": "optimization_ds01_northwind_us_awareness",
      "filename": "DS01_NorthwindSnacks_US_Awareness_simplified",
      "size_bytes": 70828,
      "sha256": "af88cfad5c291fa803924df1b4276bce37120b9be3057d082123cf444f60be2c",
      "pii_status": "clean",
      "pii_findings": {},
      "uploaded_by": "usr_c4fe3c29919741c0",
      "created_at": "2026-12-10T23:44:03.700923+00:00"
    },
    {
      "upload_id": "upl_0cbaccf7df25073e",
      "use_case_id": "optimization_ds01_northwind_us_awareness",
      "filename": "contacts.csv",
      "size_bytes": 95,
      "sha256": "69ed3b7f1603833bf85a8f187d6be67d1888c6a58dfba4cbb9d91d9ead579514",
      "pii_status": "blocked",
      "pii_findings": [
        {
          "column": "Email",
          "kind": "email",
          "count": 2
        },
        {
          "column": "Email",
          "kind": "identifier_column:email",
          "count": 1
        }
      ],
      "uploaded_by": "usr_c4fe3c29919741c0",
      "created_at": "2026-12-10T23:44:02.551489+00:00"
    },
    "... trimmed (3 items in total)"
  ],
  "approvals": [
    {
      "approval_id": "apr_f775b0485edb1641",
      "run_id": "run_ecad66cff2295487",
      "plan_version": 2,
      "approved_by": "usr_c4fe3c29919741c0",
      "plan_sha256": "bf5d8504cc75623b01a86f1a4171984233533cf6989be7365aeb67349b36c242",
      "approved_at": "2026-12-10T23:44:05.294029+00:00"
    },
    {
      "approval_id": "apr_f84d502089981a71",
      "run_id": "run_5c8bdd42b08a9636",
      "plan_version": 2,
      "approved_by": "usr_c4fe3c29919741c0",
      "plan_sha256": "7301afd013a6ddba836493a01b8b463efb5b9c0ad4e6802bd9721991846f04b5",
      "approved_at": "2026-12-10T23:44:03.385858+00:00"
    }
  ]
}
```

#### GET /admin/users (client admin: own environment)

Request: `GET /api/platform/v1/admin/users`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "user_id": "usr_52cd83ebf64cc3fc",
      "username": "nike.admin",
      "role": "admin",
      "environment_id": "nike",
      "is_active": true
    },
    {
      "user_id": "usr_c4fe3c29919741c0",
      "username": "nike.planner",
      "role": "end_user",
      "environment_id": "nike",
      "is_active": true
    }
  ]
}
```

#### POST /admin/users (201)

Request: `POST /api/platform/v1/admin/users`  
Header: `Authorization: Bearer <token>`

```json
{
  "username": "nike.analyst",
  "role": "end_user",
  "environment_id": null,
  "password": "<password>"
}
```

Response: **201**

```json
{
  "user_id": "usr_35f1669cc740d0be"
}
```

#### POST /admin/users: username exists (409)

Request: `POST /api/platform/v1/admin/users`  
Header: `Authorization: Bearer <token>`

```json
{
  "username": "nike.analyst",
  "role": "end_user",
  "password": "<password>"
}
```

Response: **409**

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "message": "username already exists",
    "request_id": "req_f3e5365aa84a0874",
    "trace_id": null,
    "details": {}
  }
}
```

#### POST /admin/users: client admin tries to add an admin (403)

Request: `POST /api/platform/v1/admin/users`  
Header: `Authorization: Bearer <token>`

```json
{
  "username": "nike.boss",
  "role": "admin",
  "password": "<password>"
}
```

Response: **403**

```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "a client admin can add end users to their own environment only",
    "request_id": "req_c8a3a2fb64ada5f3",
    "trace_id": null,
    "details": {}
  }
}
```

---

## 2. Strategy (`/api/strategy/v1`)

### 2.1 Run

#### POST /runs (202)

Request: `POST /api/strategy/v1/runs`  
Header: `Authorization: Bearer <token>`

```json
{
  "upload_id": "upl_71a3512c99897ee5",
  "use_case_id": "strategy_ds01_northwind_us_awareness"
}
```

Response: **202**

```json
{
  "run_id": "run_5c8bdd42b08a9636",
  "trace_id": "trc_4b76c96dac3a0f99",
  "status": "queued",
  "use_case_id": "strategy_ds01_northwind_us_awareness",
  "status_url": "/api/strategy/v1/runs/run_5c8bdd42b08a9636"
}
```

#### POST /runs/{run_id}/chat while the run is running (409)

Request: `POST /api/strategy/v1/runs/run_5c8bdd42b08a9636/chat`  
Header: `Authorization: Bearer <token>`

```json
{
  "message": "hi"
}
```

Response: **409**

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "message": "chat opens when a plan is ready (succeeded or needs_review)",
    "request_id": "req_5f6f5974ba2685d6",
    "trace_id": null,
    "details": {
      "status": "running"
    }
  }
}
```

#### GET /runs/{run_id} while running (poll)

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "run_id": "run_5c8bdd42b08a9636",
  "trace_id": "trc_4b76c96dac3a0f99",
  "use_case_id": "strategy_ds01_northwind_us_awareness",
  "service": "strategy",
  "status": "running",
  "stage": "extracting_text",
  "stages": [
    {
      "name": "uploading",
      "label": "Uploading",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.585745+00:00",
      "finished_at": "2026-12-10T23:44:02.585754+00:00",
      "detail": "stored: 00_Media_Brief_IO.xlsx"
    },
    {
      "name": "extracting_text",
      "label": "Extracting text",
      "status": "running",
      "started_at": "2026-12-10T23:44:02.605367+00:00",
      "finished_at": null,
      "detail": "reading every worksheet into a data frame"
    },
    {
      "name": "loading_context",
      "label": "Loading playbook and memory",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "calling_llm",
      "label": "Calling LLM",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "parsing_llm_output",
      "label": "Parsing LLM output",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "validating",
      "label": "Validating plan",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "saved",
      "label": "Saved",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    }
  ],
  "current_version": 0,
  "approval_status": "none",
  "error": null,
  "provider": {
    "name": null,
    "model": null,
    "fallback": false
  },
  "params": {},
  "created_at": "2026-12-10T23:44:02.585782+00:00",
  "updated_at": "2026-12-10T23:44:02.605386+00:00"
}
```

#### GET /runs/{run_id} when succeeded

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "run_id": "run_5c8bdd42b08a9636",
  "trace_id": "trc_4b76c96dac3a0f99",
  "use_case_id": "strategy_ds01_northwind_us_awareness",
  "service": "strategy",
  "status": "succeeded",
  "stage": "saved",
  "stages": [
    {
      "name": "uploading",
      "label": "Uploading",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.585745+00:00",
      "finished_at": "2026-12-10T23:44:02.585754+00:00",
      "detail": "stored: 00_Media_Brief_IO.xlsx"
    },
    {
      "name": "extracting_text",
      "label": "Extracting text",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.605367+00:00",
      "finished_at": "2026-12-10T23:44:02.675418+00:00",
      "detail": "4 worksheets, 121 cells; total budget 235,300.00 from IO Summary!B15"
    },
    {
      "name": "loading_context",
      "label": "Loading playbook and memory",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.682370+00:00",
      "finished_at": "2026-12-10T23:44:02.802630+00:00",
      "detail": "playbook 40 slides; memory 8 campaigns (FMCG)"
    },
    {
      "name": "calling_llm",
      "label": "Calling LLM",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.813387+00:00",
      "finished_at": "2026-12-10T23:44:02.871744+00:00",
      "detail": "mock, model mock-deterministic"
    },
    {
      "name": "parsing_llm_output",
      "label": "Parsing LLM output",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.878236+00:00",
      "finished_at": "2026-12-10T23:44:02.891346+00:00",
      "detail": "9 insertion orders, 18 line items, 1 brief cells changed"
    },
    {
      "name": "validating",
      "label": "Validating plan",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.897393+00:00",
      "finished_at": "2026-12-10T23:44:02.940169+00:00",
      "detail": "0 warning(s)"
    },
    {
      "name": "saved",
      "label": "Saved",
      "status": "done",
      "started_at": "2026-12-10T23:44:02.946852+00:00",
      "finished_at": "2026-12-10T23:44:02.953776+00:00",
      "detail": "plan v1 stored"
    }
  ],
  "current_version": 1,
  "approval_status": "none",
  "error": null,
  "provider": {
    "name": "mock",
    "model": "mock-deterministic",
    "fallback": false
  },
  "params": {
    "reference": "... trimmed (code-made reference: campaign, analysis, pivots, memory, playbook, source files)",
    "ai_initial_split": {
      "search": 8.75,
      "social": 26.75,
      "programmatic": 64.5
    }
  },
  "created_at": "2026-12-10T23:44:02.585782+00:00",
  "updated_at": "2026-12-10T23:44:02.961100+00:00"
}
```

#### GET /runs?limit=5

Request: `GET /api/strategy/v1/runs?limit=5`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "run_id": "run_5c8bdd42b08a9636",
      "trace_id": "trc_4b76c96dac3a0f99",
      "use_case_id": "strategy_ds01_northwind_us_awareness",
      "service": "strategy",
      "status": "succeeded",
      "stage": "saved",
      "stages": [
        {
          "name": "uploading",
          "label": "Uploading",
          "status": "done",
          "started_at": "2026-12-10T23:44:02.585745+00:00",
          "finished_at": "2026-12-10T23:44:02.585754+00:00",
          "detail": "stored: 00_Media_Brief_IO.xlsx"
        },
        "... trimmed (7 stages in total)"
      ],
      "current_version": 1,
      "approval_status": "none",
      "error": null,
      "provider": {
        "name": "mock",
        "model": "mock-deterministic",
        "fallback": false
      },
      "params": "... trimmed (see GET /runs/{run_id})",
      "created_at": "2026-12-10T23:44:02.585782+00:00",
      "updated_at": "2026-12-10T23:44:02.961100+00:00"
    }
  ]
}
```

### 2.2 Plan document (`strategy_plan.v2`) and brief facts

#### GET /runs/{run_id}/plan (current version; `?version=N` for another)

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636/plan`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "schema_version": "strategy_plan.v2",
  "use_case": "strategy",
  "plan_meta": {
    "plan_id": "pln_fc81a63e3f3805ce",
    "run_id": "run_5c8bdd42b08a9636",
    "version": 1,
    "parent_version": null,
    "change_request": null,
    "created_at": "2026-12-10T23:44:02.884605+00:00",
    "provider": {
      "name": "mock",
      "model": "mock-deterministic",
      "fallback": false,
      "prompt_version": "strategy.v2"
    },
    "source_upload": {
      "upload_id": "upl_71a3512c99897ee5",
      "filename": "00_Media_Brief_IO.xlsx",
      "sha256": "cc52a0cfb324809a8e70c468f9728d5778020c02f4e1bb7b68f32971e5898e00",
      "storage_uri": "local://nike/strategy/input/upl_71a3512c99897ee5/00_Media_Brief_IO.xlsx"
    }
  },
  "campaign": {
    "brand": "Northwind Snacks",
    "domain": "FMCG",
    "subdomain": null,
    "objective": "Awareness",
    "market": "US",
    "currency": "USD"
  },
  "budget": {
    "total": 235300.0,
    "currency": "USD",
    "source_cell": "IO Summary!B15",
    "allocated": 235300.0,
    "unallocated": 0.0,
    "within_budget": true
  },
  "split_journey": {
    "client": {
      "search": 0.0,
      "social": 0.0,
      "programmatic": 100.0,
      "basis": "Every line item in the brief is a DV360 buy (video, display, YouTube, CTV), so the client split is all programmatic."
    },
    "ai_initial": {
      "search": 8.75,
      "social": 26.75,
      "programmatic": 64.5
    },
    "current": {
      "search": 8.75,
      "social": 26.75,
      "programmatic": 64.5
    }
  },
  "channel_split": [
    {
      "channel": "search",
      "share_pct": 8.75,
      "amount": 20588.75,
      "role": "support"
    },
    "... trimmed (3 items in total)"
  ],
  "matrix": {
    "channels": [
      "search",
      "... trimmed (3 items in total)"
    ],
    "stages": [
      "awareness",
      "... trimmed (3 items in total)"
    ],
    "pct": {
      "search": {
        "awareness": 1.75,
        "consideration": 4.0,
        "conversion": 3.0
      },
      "social": {
        "awareness": 16.5,
        "consideration": 7.75,
        "conversion": 2.5
      },
      "programmatic": {
        "awareness": 40.5,
        "consideration": 16.75,
        "conversion": 7.25
      }
    },
    "budget": {
      "search": {
        "awareness": 4117.75,
        "consideration": 9412.0,
        "conversion": 7059.0
      },
      "social": {
        "awareness": 38824.5,
        "consideration": 18235.75,
        "conversion": 5882.5
      },
      "programmatic": {
        "awareness": 95296.5,
        "consideration": 39412.75,
        "conversion": 17059.25
      }
    },
    "row_totals_pct": {
      "search": 8.75,
      "social": 26.75,
      "programmatic": 64.5
    },
    "col_totals_pct": {
      "awareness": 58.75,
      "consideration": 28.5,
      "conversion": 12.75
    },
    "row_totals_budget": {
      "search": 20588.75,
      "social": 62942.75,
      "programmatic": 151768.5
    },
    "col_totals_budget": {
      "awareness": 138238.75,
      "consideration": 67060.5,
      "conversion": 30000.75
    }
  },
  "matrix_explanations": [
    {
      "element": "search_awareness",
      "label": "Search x Awareness",
      "kind": "cell",
      "pct": 1.75,
      "budget": 4117.75,
      "justification": "Search at the awareness stage follows the playbook rule that every channel has one role and one KPI. The historical campaigns in this domain show this weight delivered efficient results without breaking guardrails. The a ... trimmed"
    },
    "... trimmed (15 items in total)"
  ],
  "insertion_orders": [
    {
      "io_id": "IO-SEARCH-AWARENESS",
      "io_key": "search_awareness",
      "channel": "search",
      "stage": "awareness",
      "name": "Northwind Snacks | Search | Awareness",
      "pct": 1.75,
      "budget": 4117.75,
      "status": "funded",
      "line_items": [
        {
          "line_item_id": "LI-SEARCH-AWARENESS-1",
          "io_key": "search_awareness",
          "channel": "search",
          "stage": "awareness",
          "name": "Search awareness 1",
          "geography": "Top 10 metro areas by category sales",
          "device": "Mobile",
          "creative": "Responsive search ads, brand terms",
          "share_of_io_pct": 60.0,
          "budget": 2470.65,
          "kpi": "vCPM",
          "justification": "This search line item follows the playbook rule that every channel has one role and one KPI. The historical campaigns in this domain show this weight delivered efficient results without breaking guardrails. The audience  ... trimmed"
        },
        "... trimmed (2 items in total)"
      ]
    },
    "... trimmed (9 items in total)"
  ],
  "refined_brief": {
    "file": "00_Media_Brief_IO.xlsx",
    "sheets": [
      "IO Summary",
      "... trimmed (4 items in total)"
    ],
    "cell_changes": [
      {
        "sheet": "Insertion Orders",
        "cell": "C2",
        "old_value": 123600,
        "new_value": 111240,
        "reasoning": "Reducing this line budget by 10 percent follows the playbook rule that every channel has one role and one KPI. The historical campaigns in this domain show this weight delivered efficient results without breaking guardra ... trimmed",
        "touches_total_budget": false
      }
    ]
  },
  "memory": {
    "basis": "brief domain equals a memory domain or subdomain",
    "domain_value": "FMCG",
    "domains": [
      "FMCG"
    ],
    "campaigns": [
      {
        "campaign_id": "HM-2025-001",
        "company_name": "Northbay Foods Inc.",
        "brand_name": "Crunchline Chips",
        "domain": "FMCG",
        "subdomain": "Snacks",
        "market": "US",
        "objective": "Awareness",
        "start_date": "2025-09-25",
        "end_date": "2025-10-24",
        "duration_days": 30,
        "total_budget": 386700.0,
        "currency": "USD",
        "allocation_matrix_pct": {
          "search": {
            "awareness": 2,
            "consideration": 4,
            "conversion": 3
          },
          "social": {
            "awareness": 21,
            "consideration": 8,
            "conversion": 3
          },
          "programmatic": {
            "awareness": 34,
            "consideration": 16,
            "conversion": 9
          }
        },
        "top_kpis": "Reach; vCPM; Video completion rate",
        "kpi_results": "Reach 43.4M (target 45.5M); vCPM 6.54 USD (target 6.43); Video completion rate 88.7% (target 82.0%)",
        "learnings": "+ An in-store sales-lift read showed a 30% uplift in exposed regions, which justified the  ... trimmed"
      },
      "... trimmed (8 items in total)"
    ],
    "benchmark": {
      "all_fetched": {
        "campaigns": 8,
        "matrix_pct": {
          "search": {
            "awareness": 2.5,
            "consideration": 5.88,
            "conversion": 10.0
          },
          "social": {
            "awareness": 12.12,
            "consideration": 10.5,
            "conversion": 8.0
          },
          "programmatic": {
            "awareness": 25.5,
            "consideration": 16.25,
            "conversion": 9.25
          }
        },
        "channel_totals_pct": {
          "search": 18.38,
          "social": 30.62,
          "programmatic": 51.0
        }
      },
      "same_objective": {
        "campaigns": 4,
        "matrix_pct": {
          "search": {
            "awareness": 1.75,
            "consideration": 4.0,
            "conversion": 3.0
          },
          "social": {
            "awareness": 16.5,
            "consideration": 7.75,
            "conversion": 2.5
          },
          "programmatic": {
            "awareness": 40.5,
            "consideration": 16.75,
            "conversion": 7.25
          }
        },
        "channel_totals_pct": {
          "search": 8.75,
          "social": 26.75,
          "programmatic": 64.5
        }
      },
      "objective": "Awareness"
    }
  },
  "projections": [
    {
      "metric": "Blended CPM",
      "value": "about 8 in the brief currency",
      "basis": "assumption: memory campaigns in the same domain"
    }
  ],
  "layers": {
    "observed": {
      "brief_file": "00_Media_Brief_IO.xlsx",
      "sheets": [
        {
          "sheet": "IO Summary",
          "rows": 26,
          "columns": 2,
          "non_empty_cells": 52
        },
        "... trimmed (4 items in total)"
      ],
      "profile": {
        "total_budget": 235300.0,
        "brand": "Northwind Snacks",
        "subdomain": null,
        "domain": "FMCG",
        "objective": "Awareness",
        "market": "US",
        "currency": "USD"
      },
      "profile_sources": {
        "brand": "IO Summary!B4",
        "domain": "IO Summary!B6",
        "market": "IO Summary!B7",
        "currency": "IO Summary!B8",
        "objective": "IO Summary!B11",
        "total_budget": "IO Summary!B15"
      },
      "memory": {
        "basis": "brief domain equals a memory domain or subdomain",
        "domains": [
          "FMCG"
        ],
        "campaign_ids": [
          "HM-2025-001",
          "... trimmed (8 items in total)"
        ]
      },
      "playbook": {
        "file": "Media_Strategy_and_Optimization_Playbook_v2.pptx",
        "slides": 40,
        "chars": 34193
      }
    },
    "analysed": {
      "memory_benchmark_pct": "... trimmed (same as memory.benchmark)",
      "client_split_pct": {
        "search": 0.0,
        "social": 0.0,
        "programmatic": 100.0
      },
      "ai_initial_split_pct": {
        "search": 8.75,
        "social": 26.75,
        "programmatic": 64.5
      },
      "current_split_pct": {
        "search": 8.75,
        "social": 26.75,
        "programmatic": 64.5
      },
      "change_vs_client_points": {
        "search": 8.75,
        "social": 26.75,
        "programmatic": -35.5
      },
      "stage_totals_pct": {
        "awareness": 58.75,
        "consideration": 28.5,
        "conversion": 12.75
      },
      "budget_check": "9 cells add to 100.00% and 235,300.00 of 235,300.00",
      "cells_changed_in_brief": 1
    },
    "proposed": {
      "summary": "Rebalanced 3x3 plan led by the objective's lead channels.",
      "highlights": [
        "Matrix follows the objective",
        "... trimmed (3 items in total)"
      ]
    },
    "justified": {
      "reasoning": [
        "Offline responder: matrix from the memory average for this objective."
      ],
      "assumptions": [
        "ASSUMPTION: memory campaigns represent this brand"
      ],
      "confidence": "low",
      "risks": [
        "Offline responder, not a model"
      ],
      "what_would_change": [
        "A live model answer"
      ],
      "memory_campaigns_cited": [
        "HM-2025-001",
        "... trimmed (3 items in total)"
      ],
      "playbook_slides_cited": [
        "Slide 11"
      ]
    }
  },
  "validation": {
    "schema_valid": true,
    "budget_check": true,
    "grounding_check": true,
    "warnings": [],
    "checked_by": "code"
  }
}
```

#### GET /runs/{run_id}/brief-facts

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636/brief-facts`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "run_id": "run_5c8bdd42b08a9636",
  "environment_id": "nike",
  "dataset_id": null,
  "advertiser": "Northwind Snacks",
  "market": "US",
  "currency": "USD",
  "objective": "Awareness",
  "total_budget": 235300.0,
  "io_count": 9,
  "line_item_count": 18,
  "created_at": "2026-12-10T23:44:02.665940+00:00",
  "facts": {
    "profile": {
      "total_budget": 235300.0,
      "brand": "Northwind Snacks",
      "subdomain": null,
      "domain": "FMCG",
      "objective": "Awareness",
      "market": "US",
      "currency": "USD",
      "sources": {
        "brand": "IO Summary!B4",
        "domain": "IO Summary!B6",
        "market": "IO Summary!B7",
        "currency": "IO Summary!B8",
        "objective": "IO Summary!B11",
        "total_budget": "IO Summary!B15"
      }
    },
    "sheets": [
      {
        "sheet": "IO Summary",
        "rows": 26,
        "columns": 2,
        "non_empty_cells": 52
      },
      {
        "sheet": "Insertion Orders",
        "rows": 3,
        "columns": 4,
        "non_empty_cells": 12
      },
      "... trimmed (4 items in total)"
    ]
  }
}
```

#### GET /runs/{run_id}/versions

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636/versions`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "version": 1,
      "parent_version": null,
      "change_request": null,
      "valid": true,
      "created_at": "2026-12-10T23:44:02.906331+00:00",
      "plan_sha256": "9cc24c13a76f51d46a36c2c9c77a238665422ed67387625b52252fa0e6bc752c"
    },
    {
      "version": 2,
      "parent_version": 1,
      "change_request": "Use search 25, social 40, programmatic 35",
      "valid": true,
      "created_at": "2026-12-10T23:44:03.217938+00:00",
      "plan_sha256": "7301afd013a6ddba836493a01b8b463efb5b9c0ad4e6802bd9721991846f04b5"
    }
  ]
}
```

### 2.3 Review and approval chat

#### POST /runs/{run_id}/chat: question (no new version)

Request: `POST /api/strategy/v1/runs/run_5c8bdd42b08a9636/chat`  
Header: `Authorization: Bearer <token>`

```json
{
  "message": "What is the programmatic share and why?"
}
```

Response: **200**

```json
{
  "message_id": "msg_819a7b2ee1250f32",
  "reply": "The current split follows the objective, the playbook and the memory learnings; no change was requested, so the plan stays as it is.",
  "layers": {
    "observed": [
      "current plan matrix"
    ],
    "analysed": [
      "no change requested"
    ],
    "proposed": [
      "keep the current version"
    ],
    "justified": [
      "the question did not ask for a change"
    ]
  },
  "regenerated": false,
  "plan_version": 1,
  "warnings": []
}
```

#### POST /runs/{run_id}/chat: change request (new version 2)

Request: `POST /api/strategy/v1/runs/run_5c8bdd42b08a9636/chat`  
Header: `Authorization: Bearer <token>`

```json
{
  "message": "Use search 25, social 40, programmatic 35"
}
```

Response: **200**

```json
{
  "message_id": "msg_6c02a3a37053de65",
  "reply": "Done. The channel totals are now search 25%, social 40%, programmatic 35%; the stage mix inside each channel is kept.",
  "layers": {
    "observed": [
      "planner request"
    ],
    "analysed": [
      "rescaled each channel row"
    ],
    "proposed": [
      "new version with the requested totals"
    ],
    "justified": [
      "the planner's context overrides the earlier weights"
    ]
  },
  "regenerated": true,
  "plan_version": 2,
  "warnings": []
}
```

#### GET /runs/{run_id}/chat

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636/chat`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "message_id": "msg_961da6b091272404",
      "role": "user",
      "content": "What is the programmatic share and why?",
      "plan_version": 1,
      "regenerated": false,
      "created_at": "2026-12-10T23:44:03.079733+00:00",
      "layers": null
    },
    {
      "message_id": "msg_819a7b2ee1250f32",
      "role": "assistant",
      "content": "The current split follows the objective, the playbook and the memory learnings; no change was requested, so the plan stays as it is.",
      "plan_version": 1,
      "regenerated": false,
      "created_at": "2026-12-10T23:44:03.121328+00:00",
      "layers": {
        "observed": [
          "current plan matrix"
        ],
        "analysed": [
          "no change requested"
        ],
        "proposed": [
          "keep the current version"
        ],
        "justified": [
          "the question did not ask for a change"
        ]
      }
    },
    "... trimmed (4 items in total)"
  ]
}
```

### 2.4 Approval and export

#### POST /runs/{run_id}/approval/preview

Request: `POST /api/strategy/v1/runs/run_5c8bdd42b08a9636/approval/preview`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "plan_version": 2,
  "highlights": [
    "Matrix follows the objective",
    "Two line items per insertion order",
    "... trimmed (3 items in total)"
  ],
  "budget": {
    "total": 235300.0,
    "allocated": 235300.0,
    "unallocated": 0.0
  },
  "channel_split": [
    {
      "channel": "search",
      "share_pct": 25.0,
      "amount": 58825.0,
      "role": "support"
    },
    {
      "channel": "social",
      "share_pct": 40.0,
      "amount": 94120.0,
      "role": "lead"
    },
    "... trimmed (3 items in total)"
  ],
  "actions_count": null,
  "warnings": []
}
```

#### POST /runs/{run_id}/approval with an old version (409)

Request: `POST /api/strategy/v1/runs/run_5c8bdd42b08a9636/approval`  
Header: `Authorization: Bearer <token>`

```json
{
  "plan_version": 1,
  "decision": "approve"
}
```

Response: **409**

```json
{
  "error": {
    "code": "STALE_PLAN_VERSION",
    "message": "a newer plan version exists; review it before approving",
    "request_id": "req_c821cf6c67f417aa",
    "trace_id": null,
    "details": {
      "latest_version": 2
    }
  }
}
```

#### POST /runs/{run_id}/approval (201)

Request: `POST /api/strategy/v1/runs/run_5c8bdd42b08a9636/approval`  
Header: `Authorization: Bearer <token>`

```json
{
  "plan_version": 2,
  "decision": "approve",
  "comment": "Looks good"
}
```

Response: **201**

```json
{
  "approval_id": "apr_f84d502089981a71",
  "plan_version": 2,
  "export": {
    "file_name": "strategy_final_plan_run_5c8bdd42b08a9636.xlsx",
    "download_url": "/api/strategy/v1/runs/run_5c8bdd42b08a9636/export"
  }
}
```

#### POST /runs/{run_id}/approval a second time (409)

Request: `POST /api/strategy/v1/runs/run_5c8bdd42b08a9636/approval`  
Header: `Authorization: Bearer <token>`

```json
{
  "plan_version": 2,
  "decision": "approve"
}
```

Response: **409**

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "message": "this run is already approved",
    "request_id": "req_80923e22c45ac6c7",
    "trace_id": null,
    "details": {}
  }
}
```

#### GET /runs/{run_id}/export before approval (409)

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636/export`  
Header: `Authorization: Bearer <token>`

Response: **409**

```json
{
  "error": {
    "code": "APPROVAL_REQUIRED",
    "message": "approve the plan before downloading the Excel file",
    "request_id": "req_8d5830778241dfdc",
    "trace_id": null,
    "details": {}
  }
}
```

#### GET /runs/{run_id}/export (200, binary)

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636/export`  
Header: `Authorization: Bearer <token>`

Response: **200**

```text
<binary application/vnd.openxmlformats-officedocument.spreadsheetml.sheet 16912 bytes; content-disposition: attachment; filename="strategy_final_plan_run_5c8bdd42b08a9636.xlsx">
```

#### GET /runs/{run_id}/plan from another environment (404)

Request: `GET /api/strategy/v1/runs/run_5c8bdd42b08a9636/plan`  
Header: `Authorization: Bearer <token>`

Response: **404**

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "run not found in this environment",
    "request_id": "req_3d4388626ce30f20",
    "trace_id": null,
    "details": {}
  }
}
```

---

## 3. Optimization (`/api/optimization/v1`)

### 3.1 Campaign folder

#### GET /campaign-folders

Request: `GET /api/optimization/v1/campaign-folders`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "folder_id": "DS01",
      "folder_name": "DS01_NorthwindSnacks_US_Awareness_simplified",
      "use_case_id": "optimization_ds01_northwind_us_awareness",
      "label": "Optimization: Northwind Snacks, US, awareness (DS01)",
      "brief_file": "00_Media_Brief_IO.xlsx",
      "advertiser": "Northwind Snacks",
      "market": "US",
      "objective": "awareness",
      "csv_files": 5
    },
    {
      "folder_id": "DS02",
      "folder_name": "DS02_LumoraSkincare_UK_Conversion",
      "use_case_id": "optimization_ds02_lumora_uk_conversion",
      "label": "Optimization: Lumora Skincare, UK, conversion (DS02)",
      "brief_file": "00_Media_Brief_IO.xlsx",
      "advertiser": "Lumora Skincare",
      "market": "UK",
      "objective": "conversion",
      "csv_files": 14
    }
  ]
}
```

#### POST /campaign-folders/{folder_id}/select (201)

Writes one `uploads` row (`filename` = folder name, `sha256` = manifest hash) and one `optimization_inputs` row. The returned `upload_id` starts the run.

Request: `POST /api/optimization/v1/campaign-folders/DS01/select`  
Header: `Authorization: Bearer <token>`

Response: **201**

```json
{
  "upload_id": "upl_a9bf17a6d7238955",
  "input_id": "inp_6ccfda1e0b7479c0",
  "folder_id": "DS01",
  "folder_name": "DS01_NorthwindSnacks_US_Awareness_simplified",
  "use_case_id": "optimization_ds01_northwind_us_awareness",
  "label": "Optimization: Northwind Snacks, US, awareness (DS01)",
  "brief_file": "00_Media_Brief_IO.xlsx",
  "objective": "awareness",
  "manifest_sha256": "af88cfad5c291fa803924df1b4276bce37120b9be3057d082123cf444f60be2c",
  "file_count": 6,
  "files": [
    "00_SDF-InsertionOrders.csv",
    "00_SDF-LineItems.csv",
    "02_DV360_Creative.csv",
    "04_DV360_Device_Environment.csv",
    "05_DV360_Geography.csv",
    "00_Media_Brief_IO.xlsx"
  ],
  "pii_status": "clean",
  "excluded_files": []
}
```

#### POST /campaign-folders/{folder_id}/select: not enabled (404)

Request: `POST /api/optimization/v1/campaign-folders/DS99/select`  
Header: `Authorization: Bearer <token>`

Response: **404**

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "campaign folder is not enabled for this environment",
    "request_id": "req_f4860f628f1e1814",
    "trace_id": null,
    "details": {}
  }
}
```

### 3.2 Run

#### POST /runs (202)

Request: `POST /api/optimization/v1/runs`  
Header: `Authorization: Bearer <token>`

```json
{
  "upload_id": "upl_a9bf17a6d7238955",
  "use_case_id": "optimization_ds01_northwind_us_awareness"
}
```

Response: **202**

```json
{
  "run_id": "run_ecad66cff2295487",
  "trace_id": "trc_b7704365e8f64a64",
  "status": "queued",
  "use_case_id": "optimization_ds01_northwind_us_awareness",
  "status_url": "/api/optimization/v1/runs/run_ecad66cff2295487"
}
```

#### POST /runs: upload made for another use case (422)

Request: `POST /api/optimization/v1/runs`  
Header: `Authorization: Bearer <token>`

```json
{
  "upload_id": "upl_a9bf17a6d7238955",
  "use_case_id": "optimization_ds02_lumora_uk_conversion"
}
```

Response: **422**

```json
{
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "upload was made for a different use case",
    "request_id": "req_2386e654e4fd4a3b",
    "trace_id": null,
    "details": {}
  }
}
```

#### GET /runs/{run_id} while running (poll)

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "run_id": "run_ecad66cff2295487",
  "trace_id": "trc_b7704365e8f64a64",
  "use_case_id": "optimization_ds01_northwind_us_awareness",
  "service": "optimization",
  "status": "running",
  "stage": "extracting_data",
  "stages": [
    {
      "name": "uploading",
      "label": "Selecting campaign folder",
      "status": "done",
      "started_at": "2026-12-10T23:44:03.761892+00:00",
      "finished_at": "2026-12-10T23:44:03.761903+00:00",
      "detail": "stored: DS01_NorthwindSnacks_US_Awareness_simplified"
    },
    {
      "name": "extracting_data",
      "label": "Reading brief, SDF and dimension files",
      "status": "running",
      "started_at": "2026-12-10T23:44:03.799116+00:00",
      "finished_at": null,
      "detail": "media brief, SDF insertion orders and line items, dimension files"
    },
    {
      "name": "building_pivots",
      "label": "Building pivot tables (creative, device, geography)",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "analysing",
      "label": "Analysing pacing and KPIs to date",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "loading_context",
      "label": "Loading playbook and historical memory",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "calling_llm",
      "label": "Calling LLM",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "parsing_llm_output",
      "label": "Parsing LLM output",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "validating",
      "label": "Validating proposal",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    },
    {
      "name": "saved",
      "label": "Saved",
      "status": "pending",
      "started_at": null,
      "finished_at": null,
      "detail": null
    }
  ],
  "current_version": 0,
  "approval_status": "none",
  "error": null,
  "provider": {
    "name": null,
    "model": null,
    "fallback": false
  },
  "params": {},
  "created_at": "2026-12-10T23:44:03.761939+00:00",
  "updated_at": "2026-12-10T23:44:03.799148+00:00"
}
```

#### GET /runs/{run_id} when succeeded

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "run_id": "run_ecad66cff2295487",
  "trace_id": "trc_b7704365e8f64a64",
  "use_case_id": "optimization_ds01_northwind_us_awareness",
  "service": "optimization",
  "status": "succeeded",
  "stage": "saved",
  "stages": [
    {
      "name": "uploading",
      "label": "Selecting campaign folder",
      "status": "done",
      "started_at": "2026-12-10T23:44:03.761892+00:00",
      "finished_at": "2026-12-10T23:44:03.761903+00:00",
      "detail": "stored: DS01_NorthwindSnacks_US_Awareness_simplified"
    },
    {
      "name": "extracting_data",
      "label": "Reading brief, SDF and dimension files",
      "status": "done",
      "started_at": "2026-12-10T23:44:03.799116+00:00",
      "finished_at": "2026-12-10T23:44:03.940397+00:00",
      "detail": "brief 00_Media_Brief_IO.xlsx (2 insertion orders, 4 line items); SDF 4 line items; dimension files: creative (70 rows), device (150 rows), geography (280 rows)"
    },
    {
      "name": "building_pivots",
      "label": "Building pivot tables (creative, device, geography)",
      "status": "done",
      "started_at": "2026-12-10T23:44:03.947841+00:00",
      "finished_at": "2026-12-10T23:44:04.073396+00:00",
      "detail": "creative: 7 values, 17 KPIs; device: 6 values, 12 KPIs; geography: 7 values, 9 KPIs; 4 line items, 10 days"
    },
    {
      "name": "analysing",
      "label": "Analysing pacing and KPIs to date",
      "status": "done",
      "started_at": "2026-12-10T23:44:04.094716+00:00",
      "finished_at": "2026-12-10T23:44:04.111127+00:00",
      "detail": "day 10 of 30; spent 76,560.18 of 235,300.00 USD (pacing 97.6%); code signal very_necessary"
    },
    {
      "name": "loading_context",
      "label": "Loading playbook and historical memory",
      "status": "done",
      "started_at": "2026-12-10T23:44:04.117989+00:00",
      "finished_at": "2026-12-10T23:44:04.593446+00:00",
      "detail": "playbook 40 slides; memory 8 rows (brief vertical equals a memory domain or subdomain)"
    },
    {
      "name": "calling_llm",
      "label": "Calling LLM",
      "status": "done",
      "started_at": "2026-12-10T23:44:04.602831+00:00",
      "finished_at": "2026-12-10T23:44:04.639952+00:00",
      "detail": "mock, 1 ms"
    },
    {
      "name": "parsing_llm_output",
      "label": "Parsing LLM output",
      "status": "done",
      "started_at": "2026-12-10T23:44:04.646960+00:00",
      "finished_at": "2026-12-10T23:44:04.661148+00:00",
      "detail": "verdict very_necessary; 10 reasoning lines; 4 line items re-allocated"
    },
    {
      "name": "validating",
      "label": "Validating proposal",
      "status": "done",
      "started_at": "2026-12-10T23:44:04.667585+00:00",
      "finished_at": "2026-12-10T23:44:04.755368+00:00",
      "detail": "1 warning(s)"
    },
    {
      "name": "saved",
      "label": "Saved",
      "status": "done",
      "started_at": "2026-12-10T23:44:04.762236+00:00",
      "finished_at": "2026-12-10T23:44:04.768087+00:00",
      "detail": "plan v1 stored"
    }
  ],
  "current_version": 1,
  "approval_status": "none",
  "error": null,
  "provider": {
    "name": "mock",
    "model": "mock-deterministic",
    "fallback": false
  },
  "params": {
    "pivots": [
      {
        "name": "pivot_creative",
        "file_name": "pivot_creative.csv",
        "row_count": 7,
        "storage_uri": "local://nike/optimization/output/run_ecad66cff2295487/pivots/pivot_creative.csv"
      },
      {
        "name": "pivot_device",
        "file_name": "pivot_device.csv",
        "row_count": 6,
        "storage_uri": "local://nike/optimization/output/run_ecad66cff2295487/pivots/pivot_device.csv"
      },
      {
        "name": "pivot_geography",
        "file_name": "pivot_geography.csv",
        "row_count": 7,
        "storage_uri": "local://nike/optimization/output/run_ecad66cff2295487/pivots/pivot_geography.csv"
      },
      {
        "name": "pivot_line_item",
        "file_name": "pivot_line_item.csv",
        "row_count": 4,
        "storage_uri": "local://nike/optimization/output/run_ecad66cff2295487/pivots/pivot_line_item.csv"
      },
      {
        "name": "pivot_day",
        "file_name": "pivot_day.csv",
        "row_count": 10,
        "storage_uri": "local://nike/optimization/output/run_ecad66cff2295487/pivots/pivot_day.csv"
      }
    ],
    "kpi_table_id": "kpt_8329ee49d0d8615a",
    "reference": "... trimmed (code-made reference: campaign, analysis, pivots, memory, playbook, source files)"
  },
  "created_at": "2026-12-10T23:44:03.761939+00:00",
  "updated_at": "2026-12-10T23:44:04.777234+00:00"
}
```

#### GET /runs?limit=5

Request: `GET /api/optimization/v1/runs?limit=5`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "run_id": "run_ecad66cff2295487",
      "trace_id": "trc_b7704365e8f64a64",
      "use_case_id": "optimization_ds01_northwind_us_awareness",
      "service": "optimization",
      "status": "succeeded",
      "stage": "saved",
      "stages": [
        {
          "name": "uploading",
          "label": "Selecting campaign folder",
          "status": "done",
          "started_at": "2026-12-10T23:44:03.761892+00:00",
          "finished_at": "2026-12-10T23:44:03.761903+00:00",
          "detail": "stored: DS01_NorthwindSnacks_US_Awareness_simplified"
        },
        "... trimmed (9 stages in total)"
      ],
      "current_version": 1,
      "approval_status": "none",
      "error": null,
      "provider": {
        "name": "mock",
        "model": "mock-deterministic",
        "fallback": false
      },
      "params": "... trimmed (see GET /runs/{run_id})",
      "created_at": "2026-12-10T23:44:03.761939+00:00",
      "updated_at": "2026-12-10T23:44:04.777234+00:00"
    }
  ]
}
```

### 3.3 Plan document (`optimization.v1`)

#### GET /runs/{run_id}/plan (version 1)

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/plan`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "schema_version": "optimization.v1",
  "use_case": "optimization",
  "plan_meta": {
    "plan_id": "pln_3e02e8287032c593",
    "run_id": "run_ecad66cff2295487",
    "version": 1,
    "parent_version": null,
    "change_request": null,
    "created_at": "2026-12-10T23:44:04.661043+00:00",
    "provider": {
      "name": "mock",
      "model": "mock-deterministic",
      "fallback": false,
      "prompt_version": "optimization.v3"
    },
    "source_upload": {
      "upload_id": "upl_a9bf17a6d7238955",
      "filename": "DS01_NorthwindSnacks_US_Awareness_simplified",
      "sha256": "af88cfad5c291fa803924df1b4276bce37120b9be3057d082123cf444f60be2c",
      "dataset_id": "DS01"
    }
  },
  "campaign": {
    "advertiser": "Northwind Snacks",
    "brand": "Northwind Snacks",
    "vertical": "FMCG",
    "subdomain": null,
    "market": "US",
    "currency": "USD",
    "objective": "awareness",
    "campaign_name": "NWS_US_Awareness_Nov2026",
    "campaign_id": "66289165",
    "flight_start": "2026-11-15",
    "flight_end": "2026-12-14",
    "flight_days": 30,
    "dataset_id": "DS01"
  },
  "budget": {
    "total": 235300.0,
    "currency": "USD",
    "spent_to_date": 76560.18,
    "remaining": 158739.82,
    "allocated": 235300.0,
    "unallocated": 0.0,
    "within_budget": true
  },
  "analysis_to_date": {
    "as_of": {
      "data_start": "2026-11-15",
      "data_end": "2026-11-24",
      "brief_as_of_date": "2026-11-24",
      "flight_start": "2026-11-15",
      "flight_end": "2026-12-14",
      "flight_days": 30,
      "days_elapsed": 10,
      "days_remaining": 20,
      "checkpoint_pct": 33.3,
      "trailing_days": [
        "2026-11-22",
        "... trimmed (3 items in total)"
      ]
    },
    "campaign": {
      "budget": 235300.0,
      "spend_to_date": 76560.18,
      "expected_spend_to_date": 78433.33,
      "pacing_pct": 97.6,
      "pace_status": "on_track",
      "remaining_budget": 158739.82,
      "share_spent_pct": 32.5,
      "avg_daily_spend": 7656.02,
      "trailing_avg_daily_spend": 7747.82,
      "required_daily_spend": 7936.99,
      "projected_end_spend_at_trailing_rate": 231516.65,
      "projected_end_pct_of_budget": 98.4,
      "currency": "USD",
      "good_kpi_index": 0.95,
      "pacing_band_pct": [
        90.0,
        "... trimmed (2 items in total)"
      ]
    },
    "insertion_orders": [
      {
        "io_id": "76947473",
        "name": "NWS_US_UF_UpperFunnelReach_Nov26",
        "stage": "awareness",
        "pacing": "even",
        "line_item_ids": [
          "509195892",
          "... trimmed (2 items in total)"
        ],
        "budget": 123600.0,
        "spend_to_date": 40100.25,
        "expected_spend_to_date": 41200.0,
        "pacing_pct": 97.3,
        "pace_status": "on_track",
        "remaining_budget": 83499.75,
        "share_spent_pct": 32.4
      },
      "... trimmed (2 items in total)"
    ],
    "stages": [
      {
        "stage": "awareness",
        "io_ids": [
          "76947473",
          "... trimmed (2 items in total)"
        ],
        "share_of_budget_pct": 100.0,
        "share_of_spend_pct": 100.0,
        "budget": 235300.0,
        "spend_to_date": 76560.18,
        "expected_spend_to_date": 78433.33,
        "pacing_pct": 97.6,
        "pace_status": "on_track",
        "remaining_budget": 158739.82,
        "share_spent_pct": 32.5
      }
    ],
    "line_items": [
      {
        "line_item_id": "509195892",
        "name": "NWS_US_UF_CTV_Premium_PG",
        "io_id": "76947473",
        "io_name": "NWS_US_UF_UpperFunnelReach_Nov26",
        "stage": "awareness",
        "type": "Connected TV",
        "channel": "programmatic",
        "budget": 71300.0,
        "spend_to_date": 22920.32,
        "expected_spend_to_date": 23766.67,
        "pacing_pct": 96.4,
        "pace_status": "on_track",
        "remaining_budget": 48379.68,
        "share_spent_pct": 32.1,
        "avg_daily_spend": 2292.03,
        "trailing_avg_daily_spend": 2413.53,
        "kpi": {
          "name": "Video completion rate",
          "key": "vcr",
          "target": 0.916,
          "direction": "higher_is_better",
          "actual_to_date": 0.949737,
          "actual_trailing": 0.927508,
          "index_to_date": 1.0368,
          "index_trailing": 1.0126,
          "status": "good"
        },
        "delivery": {
          "impressions": 766565.0,
          "clicks": 0.0,
          "conversions": 0.0,
          "ctr": 0.0,
          "cpm": 29.900035,
          "viewability": 0.961416,
          "vcr": 0.949737,
          "cpcv": 0.031803,
          "vcpm": 50.158593
        },
        "viewability_guardrail": null,
        "frequency_cap_per_week": 3,
        "settings": {
          "Bid Strategy Type": "Fixed",
          "Bid Strategy Unit": "CPM",
          "Bid Strategy Value": "23.4",
          "Frequency Exposures": "3",
          "Frequency Period": "Weeks",
          "Pacing": "Flight",
          "Pacing Rate": "Even",
          "Creative Assignments": "928596120;",
          "Geography Targeting - Include": "US (all regions)",
          "Viewability Targeting Active View": "None",
          "Inventory Source Targeting - Include": "Deals only",
          "Audience Targeting - Include": "In-market / affinity (category)",
          "Brand Safety Custom Settings": "Standard; exclusion list v2",
          "Status": "Active"
        },
        "source": "Line Items!row 2"
      },
      "... trimmed (4 items in total)"
    ],
    "guardrails": [
      {
        "metric": "Viewability (minimum)",
        "operator": ">=",
        "threshold": 0.7,
        "applies_to": "Display, Video and YouTube line items (not Connected TV)",
        "status": "fail",
        "failing_line_items": [
          "NWS_US_RX_Prospecting_Display_InMarket"
        ],
        "source": "Guardrails!row 2"
      },
      "... trimmed (3 items in total)"
    ],
    "working_well": [
      {
        "line_item_id": "509195892",
        "fact": "NWS_US_UF_CTV_Premium_PG: Video completion rate 0.949737 vs target 0.916 (index 1.0368), pacing 96.4%",
        "issues": []
      },
      "... trimmed (3 items in total)"
    ],
    "not_working": [
      {
        "line_item_id": "449510515",
        "fact": "NWS_US_RX_Prospecting_Display_InMarket: vCPM 6.721439 vs target 7.42 (index 1.1039), pacing 98.1%",
        "issues": [
          "viewability 66.3% below 70%"
        ]
      }
    ],
    "code_signal": "very_necessary",
    "warnings": []
  },
  "dimension_pivots": {
    "creative": {
      "dimension": "creative",
      "file_name": "02_DV360_Creative.csv",
      "group_by": [
        "Creative",
        "... trimmed (3 items in total)"
      ],
      "kpis": [
        "spend",
        "... trimmed (17 items in total)"
      ],
      "unavailable_kpis": [],
      "total": {
        "spend": 76560.18,
        "impressions": 8736386.0,
        "clicks": 13637.0,
        "conversions": 6086.0,
        "viewable": 6014472.0,
        "starts": 3960145.0,
        "completes": 2262861.0,
        "ctr": 0.001561,
        "cpm": 8.76337,
        "cpc": 5.614151,
        "cpa": 12.579721,
        "cvr": 0.446286,
        "viewability": 0.750692,
        "vcpm": 12.729327,
        "vcr": 0.571409,
        "cpcv": 0.033833,
        "cpv": 0.033833
      },
      "rows": [
        {
          "dimension": "creative",
          "value": "NWS_CTV_30sTV_1920x1080_v1 | 1920x1080 | Video",
          "keys": {
            "Creative": "NWS_CTV_30sTV_1920x1080_v1",
            "Creative Size": "1920x1080",
            "Creative Type": "Video"
          },
          "row_count": 10,
          "spend": 22920.32,
          "impressions": 766565.0,
          "clicks": 0.0,
          "conversions": 0.0,
          "viewable": 456957.0,
          "starts": 758830.0,
          "completes": 720689.0,
          "ctr": 0.0,
          "cpm": 29.900035,
          "cpc": null,
          "cpa": null,
          "cvr": null,
          "viewability": 0.961416,
          "vcpm": 50.158593,
          "vcr": 0.949737,
          "cpcv": 0.031803,
          "cpv": 0.031803,
          "line_items": [
            "NWS_US_UF_CTV_Premium_PG"
          ],
          "share_of_spend": 0.2994,
          "share_of_impressions": 0.0877,
          "index_vs_total": {
            "cpm": 0.293,
            "viewability": 1.281,
            "vcpm": 0.254,
            "vcr": 1.662,
            "cpcv": 1.064,
            "cpv": 1.064
          }
        },
        "... trimmed (7 items in total)"
      ],
      "note": "index_vs_total > 1 means better than the file total for that KPI (direction aware)"
    },
    "device": "... trimmed (same shape as creative)",
    "geography": "... trimmed (same shape as creative)"
  },
  "dimension_highlights": [
    {
      "dimension": "creative",
      "kpi": "cpm",
      "rank": "best",
      "value": "NWS_PROS_Hero_728x90_v1 | 728x90 | HTML5",
      "kpi_value": 4.141872,
      "file_total": 8.76337,
      "index_vs_total": 2.116,
      "share_of_spend": 0.0765
    },
    "... trimmed (32 items in total)"
  ],
  "analysis_summary": {
    "summary_lines": [
      "Day 10 of 30: spent 76,560 of 235,300 USD (32.5%), 158,740 USD left for 20 days.",
      "... trimmed (8 items in total)"
    ],
    "working_well": [
      {
        "item": "509195892",
        "evidence": "NWS_US_UF_CTV_Premium_PG: Video completion rate 0.949737 vs target 0.916 (index 1.0368), pacing 96.4%"
      },
      "... trimmed (3 items in total)"
    ],
    "not_working": [
      {
        "item": "449510515",
        "evidence": "NWS_US_RX_Prospecting_Display_InMarket: vCPM 6.721439 vs target 7.42 (index 1.1039), pacing 98.1% | viewability 66.3% below 70%"
      }
    ]
  },
  "verdict": {
    "level": "very_necessary",
    "label": "Very necessary",
    "headline": "Fix the failing guardrail and move budget toward the strongest lines now.",
    "code_signal": "very_necessary",
    "agrees_with_code": true
  },
  "reasoning": {
    "lines": [
      "Spend to date 76,560 USD is 97.6% of the even-pacing expectation 78,433, so total delivery is on track.",
      "... trimmed (10 items in total)"
    ],
    "playbook_refs": [
      "Slide 4: Social, Search and Programmatic: what you buy and who targets",
      "... trimmed (2 items in total)"
    ],
    "memory_refs": [
      "OM-SEED-003",
      "... trimmed (2 items in total)"
    ],
    "assumptions": [
      "Assumption: KPI efficiency of receiving lines holds at higher spend."
    ],
    "confidence": "medium",
    "risks": [
      "Receiving lines may see CPM rise as spend scales."
    ],
    "what_would_change": [
      "A trailing KPI index drop below the good threshold on a receiving line."
    ]
  },
  "proposal": {
    "remaining_budget": 158739.82,
    "days_remaining": 20,
    "insertion_orders": [
      {
        "io_id": "76947473",
        "name": "NWS_US_UF_UpperFunnelReach_Nov26",
        "stage": "awareness",
        "original_budget": 123600.0,
        "spend_to_date": 40100.25,
        "baseline_remaining": 83499.75,
        "new_remaining": 87486.12,
        "new_total_budget": 127586.37,
        "change_pct": 4.77,
        "line_items": [
          {
            "line_item_id": "509195892",
            "name": "NWS_US_UF_CTV_Premium_PG",
            "type": "Connected TV",
            "stage": "awareness",
            "kpi": {
              "name": "Video completion rate",
              "key": "vcr",
              "target": 0.916,
              "direction": "higher_is_better",
              "actual_to_date": 0.949737,
              "actual_trailing": 0.927508,
              "index_to_date": 1.0368,
              "index_trailing": 1.0126,
              "status": "good"
            },
            "pacing_pct": 96.4,
            "original_budget": 71300.0,
            "spend_to_date": 22920.32,
            "baseline_remaining": 48379.68,
            "new_remaining": 50357.13,
            "new_total_budget": 73277.45,
            "change_pct": 4.09,
            "share_of_remaining_pct": 31.72,
            "settings_changes": [],
            "reason": "Baseline remaining 48,380; proposed 50,357. KPI index 1.0368, pacing 96.4%."
          },
          "... trimmed (2 items in total)"
        ]
      },
      "... trimmed (2 items in total)"
    ],
    "stage_split": [
      {
        "stage": "awareness",
        "baseline_remaining": 158739.82,
        "new_remaining": 158739.82,
        "baseline_share_pct": 100.0,
        "new_share_pct": 100.0
      }
    ],
    "dimension_actions": [
      {
        "dimension": "creative",
        "value": "NWS_PROS_Hero_728x90_v1 | 728x90 | HTML5",
        "change": "+10% bid adjustment within the existing line items",
        "evidence": "cpm index 2.116 vs file total"
      },
      "... trimmed (3 items in total)"
    ],
    "rescale_factor": 1.0
  },
  "memory_used": {
    "basis": "brief vertical equals a memory domain or subdomain",
    "rows": [
      {
        "memory_id": "OM-SEED-003",
        "source": "synthetic_seed",
        "environment_id": null,
        "run_id": null,
        "approval_id": null,
        "plan_version": null,
        "brand_name": "Masala Crisp",
        "company_name": "Sunpeak Consumer Pvt Ltd",
        "domain": "FMCG",
        "subdomain": "Snacks",
        "market": "IN",
        "objective": "Awareness",
        "channel": "programmatic",
        "campaign_name": "MasalaCrisp_IN_Awareness_Feb2026",
        "period_start": "2026-02-09",
        "period_end": "2026-03-25",
        "flight_days": 45,
        "checkpoint_day": 10,
        "checkpoint_label": "day 10 of 45",
        "total_budget": 248000.0,
        "currency": "INR",
        "spend_to_date": 62055.11,
        "pacing_pct": 112.6,
        "situation": "The prospecting display line spent at 128.3% of even pacing in its first week because of a ... trimmed",
        "action_taken": "Switched line pacing to Even, capped daily spend at the required daily amount, and moved 5 ... trimmed",
        "reasoning": "Running out early leaves the last week dark for a key audience. Even pacing is the brief r ... trimmed",
        "outcome": "Pacing settled at 103% within four days; the line ran to the flight end. ... trimmed",
        "planner_notes": null,
        "verdict_level": "very_necessary",
        "approved_by": null,
        "created_at": "2026-04-01T00:00:00Z",
        "kpi_snapshot": [
          {
            "kpi": "Pacing",
            "target": 100,
            "actual": 128.3,
            "index": null,
            "line_type": "Display"
          }
        ]
      },
      "... trimmed (8 items in total)"
    ]
  },
  "playbook": {
    "file": "Media_Strategy_and_Optimization_Playbook_v2.pptx",
    "slides": 40,
    "chars": 34193,
    "chars_sent": 34193
  },
  "guardrails": "... trimmed (same as analysis_to_date.guardrails)",
  "projections": [
    {
      "metric": "end-of-flight spend",
      "value": "235,300 USD",
      "basis": "assumption: required daily spend is delivered"
    }
  ],
  "layers": {
    "observed": {
      "dataset": {
        "folder": "DS01_NorthwindSnacks_US_Awareness_simplified",
        "manifest_sha256": "af88cfad5c291fa803924df1b4276bce37120b9be3057d082123cf444f60be2c",
        "input_id": "inp_6ccfda1e0b7479c0",
        "kpi_table_id": "kpt_8329ee49d0d8615a",
        "data_range": [
          "2026-11-15",
          "... trimmed (2 items in total)"
        ]
      },
      "source_files": [
        {
          "file": "00_Media_Brief_IO.xlsx",
          "role": "media_brief",
          "sha256": "cc52a0cfb324809a8e70c468f9728d5778020c02f4e1bb7b68f32971e5898e00"
        },
        "... trimmed (6 items in total)"
      ],
      "as_of": "... trimmed (same as analysis_to_date.as_of)",
      "brief": {
        "total_budget": 235300.0,
        "insertion_orders": [
          {
            "io_id": "76947473",
            "name": "NWS_US_UF_UpperFunnelReach_Nov26",
            "budget": 123600.0,
            "pacing": "even",
            "source": "Insertion Orders!row 2"
          },
          "... trimmed (2 items in total)"
        ],
        "line_items": [
          {
            "line_item_id": "509195892",
            "name": "NWS_US_UF_CTV_Premium_PG",
            "io_id": "76947473",
            "type": "Connected TV",
            "channel": "programmatic",
            "budget": 71300.0,
            "kpi_name": "Video completion rate",
            "kpi_target": 0.916,
            "kpi_direction": "higher_is_better",
            "frequency_cap_per_week": 3,
            "source": "Line Items!row 2"
          },
          "... trimmed (4 items in total)"
        ],
        "guardrails": [
          {
            "metric": "Viewability (minimum)",
            "operator": ">=",
            "threshold": 0.7,
            "applies_to": "Display, Video and YouTube line items (not Connected TV)",
            "source": "Guardrails!row 2"
          },
          "... trimmed (3 items in total)"
        ]
      },
      "delivery_to_date": [
        {
          "line_item_id": "509195892",
          "name": "NWS_US_UF_CTV_Premium_PG",
          "spend": 22920.32,
          "impressions": 766565.0,
          "clicks": 0.0,
          "conversions": 0.0,
          "ctr": 0.0,
          "cpm": 29.900035,
          "viewability": 0.961416,
          "vcr": 0.949737,
          "cpcv": 0.031803,
          "vcpm": 50.158593
        },
        "... trimmed (4 items in total)"
      ],
      "memory_rows": [
        "OM-SEED-003",
        "... trimmed (8 items in total)"
      ],
      "playbook": {
        "file": "Media_Strategy_and_Optimization_Playbook_v2.pptx",
        "slides": 40,
        "chars": 34193
      }
    },
    "analysed": {
      "campaign_pacing": {
        "spend_to_date": 76560.18,
        "expected_spend_to_date": 78433.33,
        "pacing_pct": 97.6,
        "pace_status": "on_track",
        "remaining_budget": 158739.82,
        "required_daily_spend": 7936.99,
        "trailing_avg_daily_spend": 7747.82,
        "projected_end_pct_of_budget": 98.4
      },
      "line_items": [
        {
          "line_item_id": "509195892",
          "name": "NWS_US_UF_CTV_Premium_PG",
          "pacing_pct": 96.4,
          "pace_status": "on_track",
          "kpi": "Video completion rate",
          "kpi_index_to_date": 1.0368,
          "kpi_index_trailing": 1.0126,
          "kpi_status": "good"
        },
        "... trimmed (4 items in total)"
      ],
      "stages": [
        {
          "stage": "awareness",
          "io_ids": [
            "76947473",
            "... trimmed (2 items in total)"
          ],
          "share_of_budget_pct": 100.0,
          "share_of_spend_pct": 100.0,
          "budget": 235300.0,
          "spend_to_date": 76560.18,
          "expected_spend_to_date": 78433.33,
          "pacing_pct": 97.6,
          "pace_status": "on_track",
          "remaining_budget": 158739.82,
          "share_spent_pct": 32.5
        }
      ],
      "guardrails": "... trimmed (same as guardrails)",
      "dimension_highlights": "... trimmed (same as dimension_highlights)",
      "code_signal": "very_necessary"
    },
    "proposed": {
      "summary": "Fix the failing guardrail and move budget toward the strongest lines now.",
      "verdict": "very_necessary",
      "highlights": [
        "Verdict: Very necessary. Fix the failing guardrail and move budget toward the strongest lines now.",
        "... trimmed (4 items in total)"
      ],
      "allocation": [
        {
          "io_id": "76947473",
          "name": "NWS_US_UF_UpperFunnelReach_Nov26",
          "new_remaining": 87486.12,
          "new_total_budget": 127586.37
        },
        "... trimmed (2 items in total)"
      ],
      "dimension_actions": [
        {
          "dimension": "creative",
          "value": "NWS_PROS_Hero_728x90_v1 | 728x90 | HTML5",
          "change": "+10% bid adjustment within the existing line items",
          "evidence": "cpm index 2.116 vs file total"
        },
        "... trimmed (3 items in total)"
      ],
      "constraints": [
        "total budget 235,300.00 unchanged",
        "... trimmed (4 items in total)"
      ]
    },
    "justified": {
      "why": [
        "Spend to date 76,560 USD is 97.6% of the even-pacing expectation 78,433, so total delivery is on track.",
        "... trimmed (10 items in total)"
      ],
      "playbook_refs": [
        "Slide 4: Social, Search and Programmatic: what you buy and who targets",
        "... trimmed (2 items in total)"
      ],
      "memory_refs": [
        "OM-SEED-003",
        "... trimmed (2 items in total)"
      ],
      "assumptions": [
        "Assumption: KPI efficiency of receiving lines holds at higher spend."
      ],
      "confidence": "medium",
      "risks": [
        "Receiving lines may see CPM rise as spend scales."
      ],
      "what_would_change": [
        "A trailing KPI index drop below the good threshold on a receiving line."
      ]
    }
  },
  "validation": {
    "schema_valid": true,
    "budget_check": true,
    "grounding_check": true,
    "warnings": [
      "guardrail 'Viewability (minimum)' fails on NWS_US_RX_Prospecting_Display_InMarket"
    ],
    "checked_by": "code"
  }
}
```

#### GET /runs/{run_id}/versions (after the chat change)

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/versions`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "version": 1,
      "parent_version": null,
      "change_request": null,
      "valid": true,
      "created_at": "2026-12-10T23:44:04.678558+00:00",
      "plan_sha256": "51e9b26f0d609637620d879f308dfb0159d606840f688543f18940d77d302e66"
    },
    {
      "version": 2,
      "parent_version": 1,
      "change_request": "Client call: increase CTV Premium by 10% because CTV is their priority",
      "valid": true,
      "created_at": "2026-12-10T23:44:05.065309+00:00",
      "plan_sha256": "bf5d8504cc75623b01a86f1a4171984233533cf6989be7365aeb67349b36c242"
    }
  ]
}
```

### 3.4 Pivots, analysis, memory, trace

#### GET /runs/{run_id}/pivots

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/pivots`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "name": "pivot_creative",
      "file_name": "pivot_creative.csv",
      "row_count": 7,
      "storage_uri": "local://nike/optimization/output/run_ecad66cff2295487/pivots/pivot_creative.csv"
    },
    "... trimmed (5 items in total)"
  ],
  "kpi_table_id": "kpt_8329ee49d0d8615a",
  "pivots": {
    "creative": {
      "dimension": "creative",
      "file_name": "02_DV360_Creative.csv",
      "group_by": [
        "Creative",
        "... trimmed (3 items in total)"
      ],
      "kpis": [
        "spend",
        "... trimmed (17 items in total)"
      ],
      "unavailable_kpis": [],
      "total": {
        "spend": 76560.18,
        "impressions": 8736386.0,
        "clicks": 13637.0,
        "conversions": 6086.0,
        "viewable": 6014472.0,
        "starts": 3960145.0,
        "completes": 2262861.0,
        "ctr": 0.001561,
        "cpm": 8.76337,
        "cpc": 5.614151,
        "cpa": 12.579721,
        "cvr": 0.446286,
        "viewability": 0.750692,
        "vcpm": 12.729327,
        "vcr": 0.571409,
        "cpcv": 0.033833,
        "cpv": 0.033833
      },
      "rows": [
        {
          "dimension": "creative",
          "value": "NWS_CTV_30sTV_1920x1080_v1 | 1920x1080 | Video",
          "keys": {
            "Creative": "NWS_CTV_30sTV_1920x1080_v1",
            "Creative Size": "1920x1080",
            "Creative Type": "Video"
          },
          "row_count": 10,
          "spend": 22920.32,
          "impressions": 766565.0,
          "clicks": 0.0,
          "conversions": 0.0,
          "viewable": 456957.0,
          "starts": 758830.0,
          "completes": 720689.0,
          "ctr": 0.0,
          "cpm": 29.900035,
          "cpc": null,
          "cpa": null,
          "cvr": null,
          "viewability": 0.961416,
          "vcpm": 50.158593,
          "vcr": 0.949737,
          "cpcv": 0.031803,
          "cpv": 0.031803,
          "line_items": [
            "NWS_US_UF_CTV_Premium_PG"
          ],
          "share_of_spend": 0.2994,
          "share_of_impressions": 0.0877,
          "index_vs_total": {
            "cpm": 0.293,
            "viewability": 1.281,
            "vcpm": 0.254,
            "vcr": 1.662,
            "cpcv": 1.064,
            "cpv": 1.064
          }
        },
        "... trimmed (7 items in total)"
      ],
      "note": "index_vs_total > 1 means better than the file total for that KPI (direction aware)"
    },
    "device": "... trimmed (same shape as creative)",
    "geography": "... trimmed (same shape as creative)"
  },
  "highlights": [
    {
      "dimension": "creative",
      "kpi": "cpm",
      "rank": "best",
      "value": "NWS_PROS_Hero_728x90_v1 | 728x90 | HTML5",
      "kpi_value": 4.141872,
      "file_total": 8.76337,
      "index_vs_total": 2.116,
      "share_of_spend": 0.0765
    },
    "... trimmed (32 items in total)"
  ]
}
```

#### GET /runs/{run_id}/analysis

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/analysis`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "summary": {
    "run_id": "run_ecad66cff2295487",
    "environment_id": "nike",
    "input_id": "inp_6ccfda1e0b7479c0",
    "campaign_id": "66289165",
    "data_start": "2026-11-15",
    "data_end": "2026-11-24",
    "flight_days": 30,
    "days_elapsed": 10,
    "days_remaining": 20,
    "total_budget": 235300.0,
    "spend_to_date": 76560.18,
    "expected_spend_to_date": 78433.33,
    "pacing_pct": 97.6,
    "remaining_budget": 158739.82,
    "code_signal": "very_necessary",
    "line_item_count": 4,
    "guardrail_failures": 1,
    "analysis_uri": "local://nike/optimization/output/run_ecad66cff2295487/analysis_to_date.json",
    "created_at": "2026-12-10T23:44:04.104368+00:00"
  },
  "analysis_to_date": {
    "as_of": {
      "data_start": "2026-11-15",
      "data_end": "2026-11-24",
      "brief_as_of_date": "2026-11-24",
      "flight_start": "2026-11-15",
      "flight_end": "2026-12-14",
      "flight_days": 30,
      "days_elapsed": 10,
      "days_remaining": 20,
      "checkpoint_pct": 33.3,
      "trailing_days": [
        "2026-11-22",
        "... trimmed (3 items in total)"
      ]
    },
    "campaign": {
      "budget": 235300.0,
      "spend_to_date": 76560.18,
      "expected_spend_to_date": 78433.33,
      "pacing_pct": 97.6,
      "pace_status": "on_track",
      "remaining_budget": 158739.82,
      "share_spent_pct": 32.5,
      "avg_daily_spend": 7656.02,
      "trailing_avg_daily_spend": 7747.82,
      "required_daily_spend": 7936.99,
      "projected_end_spend_at_trailing_rate": 231516.65,
      "projected_end_pct_of_budget": 98.4,
      "currency": "USD",
      "good_kpi_index": 0.95,
      "pacing_band_pct": [
        90.0,
        "... trimmed (2 items in total)"
      ]
    },
    "insertion_orders": "... trimmed (same as plan analysis_to_date.insertion_orders)",
    "stages": "... trimmed (same as plan analysis_to_date.stages)",
    "line_items": [
      {
        "line_item_id": "509195892",
        "name": "NWS_US_UF_CTV_Premium_PG",
        "io_id": "76947473",
        "io_name": "NWS_US_UF_UpperFunnelReach_Nov26",
        "stage": "awareness",
        "type": "Connected TV",
        "channel": "programmatic",
        "budget": 71300.0,
        "spend_to_date": 22920.32,
        "expected_spend_to_date": 23766.67,
        "pacing_pct": 96.4,
        "pace_status": "on_track",
        "remaining_budget": 48379.68,
        "share_spent_pct": 32.1,
        "avg_daily_spend": 2292.03,
        "trailing_avg_daily_spend": 2413.53,
        "kpi": {
          "name": "Video completion rate",
          "key": "vcr",
          "target": 0.916,
          "direction": "higher_is_better",
          "actual_to_date": 0.949737,
          "actual_trailing": 0.927508,
          "index_to_date": 1.0368,
          "index_trailing": 1.0126,
          "status": "good"
        },
        "delivery": {
          "impressions": 766565.0,
          "clicks": 0.0,
          "conversions": 0.0,
          "ctr": 0.0,
          "cpm": 29.900035,
          "viewability": 0.961416,
          "vcr": 0.949737,
          "cpcv": 0.031803,
          "vcpm": 50.158593
        },
        "viewability_guardrail": null,
        "frequency_cap_per_week": 3,
        "settings": "... trimmed (SDF settings)",
        "source": "Line Items!row 2"
      },
      "... trimmed (2 items in total)"
    ],
    "guardrails": "... trimmed (same as plan analysis_to_date.guardrails)",
    "working_well": "... trimmed (same as plan analysis_to_date.working_well)",
    "not_working": "... trimmed (same as plan analysis_to_date.not_working)",
    "code_signal": "very_necessary",
    "warnings": []
  }
}
```

#### GET /runs/{run_id}/memory (before approval)

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/memory`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "basis": "brief vertical equals a memory domain or subdomain",
  "used": [
    {
      "memory_id": "OM-SEED-003",
      "source": "synthetic_seed",
      "environment_id": null,
      "run_id": null,
      "approval_id": null,
      "plan_version": null,
      "brand_name": "Masala Crisp",
      "company_name": "Sunpeak Consumer Pvt Ltd",
      "domain": "FMCG",
      "subdomain": "Snacks",
      "market": "IN",
      "objective": "Awareness",
      "channel": "programmatic",
      "campaign_name": "MasalaCrisp_IN_Awareness_Feb2026",
      "period_start": "2026-02-09",
      "period_end": "2026-03-25",
      "flight_days": 45,
      "checkpoint_day": 10,
      "checkpoint_label": "day 10 of 45",
      "total_budget": 248000.0,
      "currency": "INR",
      "spend_to_date": 62055.11,
      "pacing_pct": 112.6,
      "situation": "The prospecting display line spent at 128.3% of even pacing in its first week because of a ... trimmed",
      "action_taken": "Switched line pacing to Even, capped daily spend at the required daily amount, and moved 5 ... trimmed",
      "reasoning": "Running out early leaves the last week dark for a key audience. Even pacing is the brief r ... trimmed",
      "outcome": "Pacing settled at 103% within four days; the line ran to the flight end. ... trimmed",
      "planner_notes": null,
      "verdict_level": "very_necessary",
      "approved_by": null,
      "created_at": "2026-04-01T00:00:00Z",
      "kpi_snapshot": [
        {
          "kpi": "Pacing",
          "target": 100,
          "actual": 128.3,
          "index": null,
          "line_type": "Display"
        }
      ]
    },
    "... trimmed (8 items in total)"
  ],
  "added": []
}
```

#### GET /memory?domain=FMCG&limit=3

`count` is the number of matching rows before `limit` is applied.

Request: `GET /api/optimization/v1/memory?domain=FMCG&limit=3`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "count": 10,
  "items": [
    {
      "memory_id": "OM-SEED-006",
      "source": "synthetic_seed",
      "environment_id": null,
      "run_id": null,
      "approval_id": null,
      "plan_version": null,
      "brand_name": "Kiri Sparkling",
      "company_name": "Asahina Drinks KK",
      "domain": "FMCG",
      "subdomain": "Beverages",
      "market": "JP",
      "objective": "Awareness",
      "channel": "programmatic",
      "campaign_name": "KiriSparklin_JP_Awareness_Jun2026",
      "period_start": "2026-06-30",
      "period_end": "2026-07-30",
      "flight_days": 31,
      "checkpoint_day": 15,
      "checkpoint_label": "day 15 of 31",
      "total_budget": 229000.0,
      "currency": "JPY",
      "spend_to_date": 116125.16,
      "pacing_pct": 104.8,
      "situation": "The device pivot showed tablet app inventory with viewability near 58% and CTR half of sma ... trimmed",
      "action_taken": "Bid tablet app down by 30% and moved the freed spend to smart phone app and desktop web. ... trimmed",
      "reasoning": "Tablet app inventory pulled the display line below the viewability guardrail. A bid change ... trimmed",
      "outcome": "Display viewability rose 5 points; CTR rose 12%. ... trimmed",
      "planner_notes": null,
      "verdict_level": "can_optimize",
      "approved_by": null,
      "created_at": "2026-08-06T00:00:00Z",
      "kpi_snapshot": [
        {
          "kpi": "Viewability",
          "target": 0.7,
          "actual": 0.569,
          "index": 0.86,
          "line_type": "Display"
        }
      ]
    },
    "... trimmed (3 items in total)"
  ]
}
```

### 3.5 Review and approval chat

#### POST /runs/{run_id}/chat: question (no new version)

Request: `POST /api/optimization/v1/runs/run_ecad66cff2295487/chat`  
Header: `Authorization: Bearer <token>`

```json
{
  "message": "Why cut the display line?"
}
```

Response: **200**

```json
{
  "message_id": "msg_1e0693845083b1eb",
  "reply": "The current proposal is version 1 (very_necessary). Campaign pacing is 97.6% with 158,740 left. Ask me to 'increase <line item> by N%' to change it.",
  "layers": {
    "observed": [
      "current plan version 1"
    ],
    "analysed": [
      "pacing 97.6%",
      "remaining 158,740"
    ],
    "proposed": [],
    "justified": [
      "Spend to date 76,560 USD is 97.6% of the even-pacing expectation 78,433, so total delivery is on track.",
      "Guardrail 'Viewability (minimum)' (minimum 0.7) fails on NWS_US_RX_Prospecting_Display_InMarket; per Slide 4 guardrails are fixed before efficiency, so that line gives 15% of its remaining budget.",
      "... trimmed (3 items in total)"
    ]
  },
  "regenerated": false,
  "plan_version": 1,
  "warnings": []
}
```

#### POST /runs/{run_id}/chat: change request (regenerates version 2)

Request: `POST /api/optimization/v1/runs/run_ecad66cff2295487/chat`  
Header: `Authorization: Bearer <token>`

```json
{
  "message": "Client call: increase CTV Premium by 10% because CTV is their priority"
}
```

Response: **200**

```json
{
  "message_id": "msg_8fba4ada4a6be429",
  "reply": "Done: NWS_US_UF_CTV_Premium_PG increased by 10% of its remaining budget; the other lines were rebalanced so the plan still adds to the remaining budget.",
  "layers": {
    "observed": [
      "current plan version 1"
    ],
    "analysed": [],
    "proposed": [
      "increase NWS_US_UF_CTV_Premium_PG by 10%, rebalanced across the other lines"
    ],
    "justified": [
      "planner instruction, applied within the remaining budget"
    ]
  },
  "regenerated": true,
  "plan_version": 2,
  "warnings": [
    "guardrail 'Viewability (minimum)' fails on NWS_US_RX_Prospecting_Display_InMarket"
  ]
}
```

#### GET /runs/{run_id}/chat

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/chat`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "items": [
    {
      "message_id": "msg_d2dea5372e2df72b",
      "role": "user",
      "content": "Why cut the display line?",
      "plan_version": 1,
      "regenerated": false,
      "created_at": "2026-12-10T23:44:04.972233+00:00",
      "layers": null
    },
    {
      "message_id": "msg_1e0693845083b1eb",
      "role": "assistant",
      "content": "The current proposal is version 1 (very_necessary). Campaign pacing is 97.6% with 158,740 left. Ask me to 'increase <line item> by N%' to change it.",
      "plan_version": 1,
      "regenerated": false,
      "created_at": "2026-12-10T23:44:04.994140+00:00",
      "layers": {
        "observed": [
          "current plan version 1"
        ],
        "analysed": [
          "pacing 97.6%",
          "remaining 158,740"
        ],
        "proposed": [],
        "justified": [
          "Spend to date 76,560 USD is 97.6% of the even-pacing expectation 78,433, so total delivery is on track.",
          "Guardrail 'Viewability (minimum)' (minimum 0.7) fails on NWS_US_RX_Prospecting_Display_InMarket; per Slide 4 guardrails are fixed before efficiency, so that line gives 15% of its remaining budget.",
          "... trimmed (3 items in total)"
        ]
      }
    },
    "... trimmed (4 items in total)"
  ]
}
```

### 3.6 Approval (adds a memory row), export, trace

#### POST /runs/{run_id}/approval/preview

`channel_split` and `actions_count` are `null` for optimization: the plan has no such keys.

Request: `POST /api/optimization/v1/runs/run_ecad66cff2295487/approval/preview`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "plan_version": 2,
  "highlights": [
    "Verdict: Very necessary. Fix the failing guardrail and move budget toward the strongest lines now.",
    "NWS_US_UF_UpperFunnelReach_Nov26: remaining 83,500 -> 88,917 USD (+6.5%)",
    "... trimmed (4 items in total)"
  ],
  "budget": {
    "total": 235300.0,
    "allocated": 235300.0,
    "unallocated": 0.0
  },
  "channel_split": null,
  "actions_count": null,
  "warnings": [
    "guardrail 'Viewability (minimum)' fails on NWS_US_RX_Prospecting_Display_InMarket"
  ]
}
```

#### POST /runs/{run_id}/approval with version 1 (409)

Request: `POST /api/optimization/v1/runs/run_ecad66cff2295487/approval`  
Header: `Authorization: Bearer <token>`

```json
{
  "plan_version": 1,
  "decision": "approve"
}
```

Response: **409**

```json
{
  "error": {
    "code": "STALE_PLAN_VERSION",
    "message": "a newer plan version exists; review it before approving",
    "request_id": "req_f7c2e28b8b43b898",
    "trace_id": null,
    "details": {
      "latest_version": 2
    }
  }
}
```

#### POST /runs/{run_id}/approval with decision `reject` (422)

Request: `POST /api/optimization/v1/runs/run_ecad66cff2295487/approval`  
Header: `Authorization: Bearer <token>`

```json
{
  "plan_version": 2,
  "decision": "reject"
}
```

Response: **422**

```json
{
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "the request is not valid",
    "request_id": "req_7e5f852971077a54",
    "trace_id": null,
    "details": {
      "fields": [
        {
          "field": "decision",
          "rule": "string_pattern_mismatch"
        }
      ]
    }
  }
}
```

#### POST /runs/{run_id}/approval (201, with memory_id)

`on_approved` adds one `optimization_memory` row (`source = pipeline`) and a trace link `approval --added_memory--> optimization_memory`. If that step fails, the approval stands and the response carries `post_approval_error` instead of `memory_id`.

Request: `POST /api/optimization/v1/runs/run_ecad66cff2295487/approval`  
Header: `Authorization: Bearer <token>`

```json
{
  "plan_version": 2,
  "decision": "approve",
  "comment": "Agreed with client on the call"
}
```

Response: **201**

```json
{
  "approval_id": "apr_f775b0485edb1641",
  "plan_version": 2,
  "export": {
    "file_name": "optimization_final_plan_run_ecad66cff2295487.xlsx",
    "download_url": "/api/optimization/v1/runs/run_ecad66cff2295487/export"
  },
  "memory_id": "om_17811def12b3e757"
}
```

#### GET /runs/{run_id}/memory (after approval)

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/memory`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "basis": "brief vertical equals a memory domain or subdomain",
  "used": [
    {
      "memory_id": "OM-SEED-003",
      "source": "synthetic_seed",
      "environment_id": null,
      "run_id": null,
      "approval_id": null,
      "plan_version": null,
      "brand_name": "Masala Crisp",
      "company_name": "Sunpeak Consumer Pvt Ltd",
      "domain": "FMCG",
      "subdomain": "Snacks",
      "market": "IN",
      "objective": "Awareness",
      "channel": "programmatic",
      "campaign_name": "MasalaCrisp_IN_Awareness_Feb2026",
      "period_start": "2026-02-09",
      "period_end": "2026-03-25",
      "flight_days": 45,
      "checkpoint_day": 10,
      "checkpoint_label": "day 10 of 45",
      "total_budget": 248000.0,
      "currency": "INR",
      "spend_to_date": 62055.11,
      "pacing_pct": 112.6,
      "situation": "The prospecting display line spent at 128.3% of even pacing in its first week because of a ... trimmed",
      "action_taken": "Switched line pacing to Even, capped daily spend at the required daily amount, and moved 5 ... trimmed",
      "reasoning": "Running out early leaves the last week dark for a key audience. Even pacing is the brief r ... trimmed",
      "outcome": "Pacing settled at 103% within four days; the line ran to the flight end. ... trimmed",
      "planner_notes": null,
      "verdict_level": "very_necessary",
      "approved_by": null,
      "created_at": "2026-04-01T00:00:00Z",
      "kpi_snapshot": [
        {
          "kpi": "Pacing",
          "target": 100,
          "actual": 128.3,
          "index": null,
          "line_type": "Display"
        }
      ]
    },
    "... trimmed (8 items in total)"
  ],
  "added": [
    {
      "memory_id": "om_17811def12b3e757",
      "approval_id": "apr_f775b0485edb1641",
      "plan_version": 2,
      "verdict_level": "very_necessary",
      "created_at": "2026-12-10T23:44:05.606939+00:00"
    }
  ]
}
```

#### GET /runs/{run_id}/export (200, binary)

Sheets: IO Summary, Insertion Orders, Line Items, Guardrails, Analysis To Date, Dimension KPIs, Verdict & Reasoning, Four Layers, Sources & Warnings, Approval.

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/export`  
Header: `Authorization: Bearer <token>`

Response: **200**

```text
<binary application/vnd.openxmlformats-officedocument.spreadsheetml.sheet 28802 bytes; content-disposition: attachment; filename="optimization_final_plan_run_ecad66cff2295487.xlsx">
```

#### GET /runs/{run_id}/trace

The full list for this run had 46 links with 15 distinct relations (see the data dictionary, trace relations).

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/trace`  
Header: `Authorization: Bearer <token>`

Response: **200**

```json
{
  "run_id": "run_ecad66cff2295487",
  "items": [
    {
      "link_id": "lnk_f2b46632315fe4ee",
      "source_type": "run",
      "source_id": "run_ecad66cff2295487",
      "relation": "uses_input",
      "target_type": "upload",
      "target_id": "upl_a9bf17a6d7238955",
      "actor_user_id": "usr_c4fe3c29919741c0",
      "created_at": "2026-12-10T23:44:03.770744+00:00"
    },
    {
      "link_id": "lnk_5bde327bc326d7d5",
      "source_type": "upload",
      "source_id": "upl_a9bf17a6d7238955",
      "relation": "selected_input",
      "target_type": "optimization_input",
      "target_id": "inp_6ccfda1e0b7479c0",
      "actor_user_id": "usr_c4fe3c29919741c0",
      "created_at": "2026-12-10T23:44:03.790689+00:00"
    },
    {
      "link_id": "lnk_e6df0b21be9747df",
      "source_type": "optimization_input",
      "source_id": "inp_6ccfda1e0b7479c0",
      "relation": "contains_file",
      "target_type": "dataframe",
      "target_id": "dfr_47943a44eff80e32",
      "actor_user_id": "usr_c4fe3c29919741c0",
      "created_at": "2026-12-10T23:44:03.848494+00:00"
    },
    "... trimmed (35 items in total)"
  ]
}
```

#### GET /runs/{run_id}/trace from another environment (404)

Request: `GET /api/optimization/v1/runs/run_ecad66cff2295487/trace`  
Header: `Authorization: Bearer <token>`

Response: **404**

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "run not found in this environment",
    "request_id": "req_10f5fb9571d7c276",
    "trace_id": null,
    "details": {}
  }
}
```

---

## 4. Shapes from code, not captured

These paths need a failing provider or an invalid model answer, which the mock provider does not produce. The shapes
come from `platform_svc/src/platform_svc/services/plan_runs.py` (`launch`, `run_view`) and the chat handlers.

#### Run ends in `needs_review` (invalid model output after one repair, or a blocking budget check)

```json
{
  "run_id": "run_...",
  "status": "needs_review",
  "stage": "parsing_llm_output",
  "current_version": 0,
  "approval_status": "none",
  "error": {"code": "LLM_INVALID_OUTPUT", "message": "the model output missed required parts after one repair: ..."},
  "...": "other run fields as in 3.2"
}
```

`current_version` is 0 for `LLM_INVALID_OUTPUT` (nothing saved) and 1 or more for `BUDGET_EXCEEDED` / `BUDGET_CHANGED`
(the invalid version is saved with `valid = false`). Chat is open in `needs_review` only when `current_version >= 1`;
approval needs `status = succeeded` and a valid current version.

#### Run ends in `failed` (provider error after retries and fallback)

```json
{
  "status": "failed",
  "stage": "calling_llm",
  "error": {"code": "LLM_TIMEOUT", "message": "..."},
  "provider": {"name": "openrouter", "model": "<OPENROUTER_MODEL>", "fallback": false}
}
```

Other `error.code` values on a failed run: `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED`, `DATA_INVALID`, `BRIEF_INVALID`,
`BUDGET_MISMATCH`, `VALIDATION_FAILED`, `PLAYBOOK_MISSING`, `CONFIG_MISSING`, `MEMORY_MISSING`, `MEMORY_INVALID`,
`UNSUPPORTED_FORMAT`, `INTERNAL_ERROR`, and `INTERRUPTED` (set at service start for runs a stopped process left
`queued` or `running`).

#### Chat when the model does not answer (502)

```json
{"error": {"code": "LLM_TIMEOUT", "message": "the model did not answer; the plan is unchanged",
           "request_id": "req_...", "trace_id": null, "details": {}}}
```

The user message is already stored in `chat_messages`; no assistant message is written.

#### Chat answer that is not valid JSON or fails the chat schema (200)

```json
{"message_id": "msg_...", "reply": "The answer could not be used, so the plan is unchanged. Please ask again in other words.",
 "layers": {"observed": [], "analysed": [], "proposed": [], "justified": []},
 "regenerated": false, "plan_version": 1, "warnings": ["invalid_chat_output"]}
```

#### Login rate limit (429)

```json
{"error": {"code": "RATE_LIMITED", "message": "too many failed logins; wait 10 minutes",
           "request_id": "req_...", "trace_id": null, "details": {}}}
```
