---
title: Epic API Process & Token Architecture
type: ArchitectureReference
project: clinical-interface-bridge
tags:
  - health-it
  - epic
  - oauth2
  - fhir
  - interoperability
  - integration-engineering
date: 2026-09-30
status: 🟢 Curated
---

# Epic API Process & Token Architecture

A comprehensive reference specification for clinical integration engineers detailing authentication lifecycles, session cookies, OAuth 2.0 tokens, and SMART on FHIR security models across Epic systems (EpicCare Link, Hyperspace, and Epic on FHIR).

---

## 🏛️ Executive Summary & Security Philosophy

Enterprise EHR integration with Epic systems requires distinct authentication models depending on the operational context:

1. **Browser-Based Clinical Staff Access (EpicCare Link)**: Employs HTTP-only encrypted session cookies as primary identity anchors, performing silent background exchanges for short-lived static API tokens.
2. **SMART on FHIR Integrated Clinical Apps**: Utilizes standard OAuth 2.0 authorization code flows with launch contexts, enforcing strict **Refresh Token Rotation (RTR)** tied to the user's active session.
3. **System-to-System Backend Interfaces**: Leverages asymmetric JSON Web Token (JWT) assertions signed with private RSA keys (SMART Backend Services specification) without user interaction.

> [!IMPORTANT]
> **Why Epic Strictly Forbids a "Master Token":**
> Epic architectural standards prohibit static, long-lived "master tokens." A static master token represents an unacceptable single point of failure under HIPAA and ONC interoperability rules—if exfiltrated, it would grant persistent unauthorized access to Protected Health Information (PHI) across entire clinical populations. All access tokens must be ephemeral (5 to 15 minutes), scoped to minimum necessary permissions, and strictly invalidated upon clinician session termination.

---

## 🔐 1. Web Portal Session & Cookie-to-Token Exchange (EpicCare Link)

When clinical staff access patient charts via browser-based portals such as EpicCare Link, the portal abstracts low-level OAuth complexity away from the clinician.

```mermaid
sequenceDiagram
    autonumber
    actor Clinician as Clinical Staff
    participant Browser as EpicCare Link (Browser)
    participant Auth as Epic Identity Provider (IdP)
    participant Gateway as Epic API Gateway
    participant FHIR as Epic FHIR Server

    Clinician->>Browser: Enters credentials / MFA
    Browser->>Auth: Authenticates credentials
    Auth-->>Browser: Sets HTTP-Only Encrypted Session Cookie
    Note over Browser,Auth: Sliding window (15–30 min inactivity timeout)

    Browser->>Gateway: Invokes internal clinical widget (Cookie attached)
    Gateway->>Gateway: Validates session cookie & clinical RBAC
    Gateway->>Gateway: Mints ephemeral Access Token (JWT, 5–15 min)
    Gateway->>FHIR: Executes REST / FHIR request with JWT
    FHIR-->>Gateway: Returns FHIR Resource (Patient, Observation)
    Gateway-->>Browser: Renders clinical data in UI
```

### Key Characteristics
- **Session Anchor**: The HTTP-only, encrypted session cookie serves as the sole identity anchor. Client-side JavaScript cannot read or leak this cookie.
- **Silent Background Exchange**: Background static API calls trigger an internal gateway exchange. If the session cookie remains valid, the gateway generates a fresh, short-lived JWT.
- **Sliding Inactivity Window**: Clinician inactivity (typically 15 to 30 minutes) terminates the session cookie, automatically invalidating any capability to mint downstream API tokens.

---

## 🔄 2. SMART on FHIR App Integration & Refresh Token Flow

Custom integration tools embedded within Epic EHR (or launched standalone by authorized clinical users) follow the **SMART App Launch Framework**.

```mermaid
sequenceDiagram
    autonumber
    participant App as Integration App
    participant EpicOAuth as Epic OAuth2 / Token Endpoint
    participant EpicFHIR as Epic FHIR API

    Note over App,EpicOAuth: App launches with launch context & requested scopes
    App->>EpicOAuth: POST /oauth2/token (authorization_code + client_id + PKCE)
    EpicOAuth-->>App: Returns { access_token, refresh_token, patient, expires_in: 300 }
    
    App->>EpicFHIR: GET /api/FHIR/R4/Patient/{id} (Bearer access_token)
    EpicFHIR-->>App: 200 OK (Patient Resource)

    Note over App: 4.5 minutes elapse (expires_in approaching)
    App->>EpicOAuth: POST /oauth2/token (grant_type=refresh_token, refresh_token=RT_1)
    Note over EpicOAuth: Epic rotates refresh token: RT_1 invalidated!
    EpicOAuth-->>App: Returns { access_token: new_JWT, refresh_token: RT_2, expires_in: 300 }
    
    App->>EpicFHIR: GET /api/FHIR/R4/Observation (Bearer new_JWT)
    EpicFHIR-->>App: 200 OK (Observation Resources)
```

### The `online_access` Pattern
- **Scope Requirement**: Provider-facing embedded apps must request the `online_access` scope.
- **Session Coupling**: The refresh token is cryptographically bound to the clinical staff member's live EHR session. If the provider logs out of Hyperspace or closes the chart, the refresh token dies immediately.
- **Refresh Token Rotation (RTR)**: Every refresh request invalidates the submitted refresh token and yields a brand-new refresh token alongside the new access token. Replay of an expired or consumed refresh token triggers immediate revocation of the entire token family.

---

## 🎯 3. Standard OAuth 2.0 Scopes for Clinical Integrations

Epic enforces granular, context-aware HL7 SMART on FHIR scopes:

| Scope | Category | Technical Purpose |
| :--- | :--- | :--- |
| `user/Patient.read` | User-Level Clinical | Allows reading patient demographics that the authenticated clinician is authorized to see. |
| `user/Observation.read` | User-Level Clinical | Grants read access to clinical observations (vitals, laboratory results, panel batteries). |
| `user/Condition.read` | User-Level Clinical | Grants read access to patient problem lists and active diagnoses. |
| `launch` / `launch/patient` | Contextual Binding | Directs Epic to bind the OAuth transaction to the active patient chart in the EHR session. |
| `openid` | Identity / OIDC | Authenticates identity via OpenID Connect. |
| `profile` | Identity / OIDC | Requests profile claims (name, role). |
| `fhirUser` | Identity / OIDC | Returns a FHIR URL identifying the specific clinician (e.g. `Practitioner/12345`). |
| `online_access` | Lifecycle | Requests a refresh token bound to the live user session. |

---

## 🛡️ 4. API Gateway Security, RBAC & Fault Handling

### Expiration Timers & Proactive Renewal
- **Access Tokens**: Short-lived (typically 300 to 900 seconds / 5 to 15 minutes).
- **Proactive Refresh**: Integration clients should track `expires_in` and dispatch a refresh request at ~80% of token lifetime (e.g. at 4 minutes for a 5-minute token) rather than waiting for an HTTP 401.

### Robust Error Response Handling

```text
+-------------------------+-------------------------------------------------------------+
| HTTP Response           | Integration Handling Logic                                   |
+-------------------------+-------------------------------------------------------------+
| 401 Unauthorized        | Access token has expired. Intercept request, fire           |
|                         | POST /oauth2/token with grant_type=refresh_token, and retry |
|                         | the failed request with the new access token.               |
+-------------------------+-------------------------------------------------------------+
| 403 Forbidden           | Permission denied. Independent of token expiration. Caused |
|                         | by scope restriction, clinician role lack of authorization,  |
|                         | or chart-level privacy lock (e.g. VIP patient). Log audit.  |
+-------------------------+-------------------------------------------------------------+
| 400 Bad Request         | Invalid token request or already consumed refresh token     |
| (invalid_grant)         | (token rotation violation). Purge cached state and prompt  |
|                         | full re-authentication / launch handshake.                  |
+-------------------------+-------------------------------------------------------------+
```

---

## 🔗 Contextual Relationship to Clinical Interface Bridge

In the **Clinical Interface Bridge** architecture:
- Traditional hospital HL7 v2.x feeds (`ADT`, `ORU`) enter via TCP/MLLP sockets (Channels 1 & 2 in NextGen Connect).
- Modern REST/FHIR consumers (clinical analytics dashboards, mobile notification systems, care coordination portals) connect via the FHIR interoperability layer.
- When querying or synchronizing downstream FHIR resources back into an enterprise EHR (or embedding the bridge's real-time panic alert dashboard into Epic Hyperspace / EpicCare Link), the integration client adheres to the OAuth 2.0 SMART on FHIR patterns formalized in this document.
