# AgentTriageApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**approveAgentActionApiV1AgentProposedActionsActionIdApprovePost**](AgentTriageApi.md#approveagentactionapiv1agentproposedactionsactionidapprovepost) | **POST** /api/v1/agent-proposed-actions/{action_id}/approve | Approve Agent Action |
| [**getInvestigationApiV1AgentInvestigationsInvestigationIdGet**](AgentTriageApi.md#getinvestigationapiv1agentinvestigationsinvestigationidget) | **GET** /api/v1/agent-investigations/{investigation_id} | Get Investigation |
| [**listIncidentInvestigationsApiV1IncidentsIncidentIdInvestigationsGet**](AgentTriageApi.md#listincidentinvestigationsapiv1incidentsincidentidinvestigationsget) | **GET** /api/v1/incidents/{incident_id}/investigations | List Incident Investigations |
| [**listInvestigationsApiV1AgentInvestigationsGet**](AgentTriageApi.md#listinvestigationsapiv1agentinvestigationsget) | **GET** /api/v1/agent-investigations | List Investigations |
| [**rejectAgentActionApiV1AgentProposedActionsActionIdRejectPost**](AgentTriageApi.md#rejectagentactionapiv1agentproposedactionsactionidrejectpost) | **POST** /api/v1/agent-proposed-actions/{action_id}/reject | Reject Agent Action |
| [**triggerIncidentInvestigationApiV1IncidentsIncidentIdInvestigationsPost**](AgentTriageApi.md#triggerincidentinvestigationapiv1incidentsincidentidinvestigationspost) | **POST** /api/v1/incidents/{incident_id}/investigations | Trigger Incident Investigation |



## approveAgentActionApiV1AgentProposedActionsActionIdApprovePost

> AgentProposedActionRead approveAgentActionApiV1AgentProposedActionsActionIdApprovePost(actionId)

Approve Agent Action

Approve one proposal and execute it.  Writer-only, and the only path in this module that mutates tenant data — the agent proposes, a human disposes. The engine claims the proposal atomically (&#x60;&#x60;pending -&gt; approved&#x60;&#x60;) before running the executor, so two writers approving at the same moment execute it once; the loser gets a 409. The audit row and the executed resource land in the same commit.  &#x60;&#x60;reason&#x60;&#x60;-style free text is not part of this request: an approval is recorded by who did it and what ran.

### Example

```ts
import {
  Configuration,
  AgentTriageApi,
} from '@pulsegrid/sdk';
import type { ApproveAgentActionApiV1AgentProposedActionsActionIdApprovePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AgentTriageApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies ApproveAgentActionApiV1AgentProposedActionsActionIdApprovePostRequest;

  try {
    const data = await api.approveAgentActionApiV1AgentProposedActionsActionIdApprovePost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **actionId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AgentProposedActionRead**](AgentProposedActionRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getInvestigationApiV1AgentInvestigationsInvestigationIdGet

> AgentInvestigationDetailRead getInvestigationApiV1AgentInvestigationsInvestigationIdGet(investigationId)

Get Investigation

One run with its full tool trace and every proposal (any org member).

### Example

```ts
import {
  Configuration,
  AgentTriageApi,
} from '@pulsegrid/sdk';
import type { GetInvestigationApiV1AgentInvestigationsInvestigationIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AgentTriageApi(config);

  const body = {
    // number
    investigationId: 56,
  } satisfies GetInvestigationApiV1AgentInvestigationsInvestigationIdGetRequest;

  try {
    const data = await api.getInvestigationApiV1AgentInvestigationsInvestigationIdGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **investigationId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AgentInvestigationDetailRead**](AgentInvestigationDetailRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidentInvestigationsApiV1IncidentsIncidentIdInvestigationsGet

> AgentInvestigationListResponse listIncidentInvestigationsApiV1IncidentsIncidentIdInvestigationsGet(incidentId, limit, offset)

List Incident Investigations

Triage history for one incident, newest first (any org member).

### Example

```ts
import {
  Configuration,
  AgentTriageApi,
} from '@pulsegrid/sdk';
import type { ListIncidentInvestigationsApiV1IncidentsIncidentIdInvestigationsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AgentTriageApi(config);

  const body = {
    // number
    incidentId: 56,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListIncidentInvestigationsApiV1IncidentsIncidentIdInvestigationsGetRequest;

  try {
    const data = await api.listIncidentInvestigationsApiV1IncidentsIncidentIdInvestigationsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **incidentId** | `number` |  | [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `20`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**AgentInvestigationListResponse**](AgentInvestigationListResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listInvestigationsApiV1AgentInvestigationsGet

> AgentInvestigationListResponse listInvestigationsApiV1AgentInvestigationsGet(incidentId, status, limit, offset)

List Investigations

Org-wide triage history, newest first, with optional filters.

### Example

```ts
import {
  Configuration,
  AgentTriageApi,
} from '@pulsegrid/sdk';
import type { ListInvestigationsApiV1AgentInvestigationsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AgentTriageApi(config);

  const body = {
    // number (optional)
    incidentId: 56,
    // 'running' | 'completed' | 'failed' (optional)
    status: status_example,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListInvestigationsApiV1AgentInvestigationsGetRequest;

  try {
    const data = await api.listInvestigationsApiV1AgentInvestigationsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **incidentId** | `number` |  | [Optional] [Defaults to `undefined`] |
| **status** | `running`, `completed`, `failed` |  | [Optional] [Defaults to `undefined`] [Enum: running, completed, failed] |
| **limit** | `number` |  | [Optional] [Defaults to `20`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**AgentInvestigationListResponse**](AgentInvestigationListResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## rejectAgentActionApiV1AgentProposedActionsActionIdRejectPost

> AgentProposedActionRead rejectAgentActionApiV1AgentProposedActionsActionIdRejectPost(actionId, agentProposedActionRejectRequest)

Reject Agent Action

Decline one proposal without executing anything.  &#x60;&#x60;body.reason&#x60;&#x60; is stored on the proposal row (&#x60;&#x60;execution_result&#x60;&#x60;), not in the audit metadata: it is free text the decider typed and may quote anything, while the audit row\&#39;s job here is to record *who* declined *what*. The rejection is claimed with the same atomic &#x60;&#x60;pending&#x60;&#x60; guard as an approval, so a decision can never be recorded twice.  The body is optional: a reason is worth recording but must not be a precondition for declining, so a bare &#x60;&#x60;POST&#x60;&#x60; (no body, or &#x60;&#x60;{}&#x60;&#x60;) is a valid decision rather than a 422.

### Example

```ts
import {
  Configuration,
  AgentTriageApi,
} from '@pulsegrid/sdk';
import type { RejectAgentActionApiV1AgentProposedActionsActionIdRejectPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AgentTriageApi(config);

  const body = {
    // number
    actionId: 56,
    // AgentProposedActionRejectRequest (optional)
    agentProposedActionRejectRequest: ...,
  } satisfies RejectAgentActionApiV1AgentProposedActionsActionIdRejectPostRequest;

  try {
    const data = await api.rejectAgentActionApiV1AgentProposedActionsActionIdRejectPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **actionId** | `number` |  | [Defaults to `undefined`] |
| **agentProposedActionRejectRequest** | [AgentProposedActionRejectRequest](AgentProposedActionRejectRequest.md) |  | [Optional] |

### Return type

[**AgentProposedActionRead**](AgentProposedActionRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## triggerIncidentInvestigationApiV1IncidentsIncidentIdInvestigationsPost

> AgentInvestigationDetailRead triggerIncidentInvestigationApiV1IncidentsIncidentIdInvestigationsPost(incidentId)

Trigger Incident Investigation

Run the triage agent over one incident and return the full trace.  Writer-only: a run reads telemetry and *proposes* mutations, and the proposal queue is something a read-only member should not be able to fill. There is no de-duplication window — every call is a deliberate new run, and re-running after new telemetry arrives is the intended way to refresh a conclusion. The audit row records who triggered it and which engine produced the summary; &#x60;&#x60;AGENT_LLM_API_KEY&#x60;&#x60; is a server-side setting and never appears in a response, a trace, or an audit row.

### Example

```ts
import {
  Configuration,
  AgentTriageApi,
} from '@pulsegrid/sdk';
import type { TriggerIncidentInvestigationApiV1IncidentsIncidentIdInvestigationsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AgentTriageApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies TriggerIncidentInvestigationApiV1IncidentsIncidentIdInvestigationsPostRequest;

  try {
    const data = await api.triggerIncidentInvestigationApiV1IncidentsIncidentIdInvestigationsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **incidentId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AgentInvestigationDetailRead**](AgentInvestigationDetailRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

