# IncidentsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**acknowledgeIncidentApiV1IncidentsIncidentIdAcknowledgePost**](IncidentsApi.md#acknowledgeincidentapiv1incidentsincidentidacknowledgepost) | **POST** /api/v1/incidents/{incident_id}/acknowledge | Acknowledge Incident |
| [**addIncidentUpdateApiV1IncidentsIncidentIdUpdatesPost**](IncidentsApi.md#addincidentupdateapiv1incidentsincidentidupdatespost) | **POST** /api/v1/incidents/{incident_id}/updates | Add Incident Update |
| [**assignIncidentRoleApiV1IncidentsIncidentIdRolesPost**](IncidentsApi.md#assignincidentroleapiv1incidentsincidentidrolespost) | **POST** /api/v1/incidents/{incident_id}/roles | Assign Incident Role |
| [**createIncidentApiV1IncidentsPost**](IncidentsApi.md#createincidentapiv1incidentspost) | **POST** /api/v1/incidents | Create Incident |
| [**createIncidentCommentApiV1IncidentsIncidentIdCommentsPost**](IncidentsApi.md#createincidentcommentapiv1incidentsincidentidcommentspost) | **POST** /api/v1/incidents/{incident_id}/comments | Create Incident Comment |
| [**deleteIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdDelete**](IncidentsApi.md#deleteincidentcommentapiv1incidentsincidentidcommentscommentiddelete) | **DELETE** /api/v1/incidents/{incident_id}/comments/{comment_id} | Delete Incident Comment |
| [**getIncidentApiV1IncidentsIncidentIdGet**](IncidentsApi.md#getincidentapiv1incidentsincidentidget) | **GET** /api/v1/incidents/{incident_id} | Get Incident |
| [**getIncidentMetricsApiV1IncidentsMetricsGet**](IncidentsApi.md#getincidentmetricsapiv1incidentsmetricsget) | **GET** /api/v1/incidents/metrics | Get Incident Metrics |
| [**getPostmortemApiV1IncidentsIncidentIdPostmortemGet**](IncidentsApi.md#getpostmortemapiv1incidentsincidentidpostmortemget) | **GET** /api/v1/incidents/{incident_id}/postmortem | Get Postmortem |
| [**listIncidentCommentsApiV1IncidentsIncidentIdCommentsGet**](IncidentsApi.md#listincidentcommentsapiv1incidentsincidentidcommentsget) | **GET** /api/v1/incidents/{incident_id}/comments | List Incident Comments |
| [**listIncidentRolesApiV1IncidentsIncidentIdRolesGet**](IncidentsApi.md#listincidentrolesapiv1incidentsincidentidrolesget) | **GET** /api/v1/incidents/{incident_id}/roles | List Incident Roles |
| [**listIncidentUpdatesApiV1IncidentsIncidentIdUpdatesGet**](IncidentsApi.md#listincidentupdatesapiv1incidentsincidentidupdatesget) | **GET** /api/v1/incidents/{incident_id}/updates | List Incident Updates |
| [**listIncidentsApiV1IncidentsGet**](IncidentsApi.md#listincidentsapiv1incidentsget) | **GET** /api/v1/incidents | List Incidents |
| [**listSimilarIncidentsApiV1IncidentsIncidentIdSimilarGet**](IncidentsApi.md#listsimilarincidentsapiv1incidentsincidentidsimilarget) | **GET** /api/v1/incidents/{incident_id}/similar | List Similar Incidents |
| [**patchIncidentApiV1IncidentsIncidentIdPatch**](IncidentsApi.md#patchincidentapiv1incidentsincidentidpatch) | **PATCH** /api/v1/incidents/{incident_id} | Patch Incident |
| [**patchIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdPatch**](IncidentsApi.md#patchincidentcommentapiv1incidentsincidentidcommentscommentidpatch) | **PATCH** /api/v1/incidents/{incident_id}/comments/{comment_id} | Patch Incident Comment |
| [**putPostmortemApiV1IncidentsIncidentIdPostmortemPut**](IncidentsApi.md#putpostmortemapiv1incidentsincidentidpostmortemput) | **PUT** /api/v1/incidents/{incident_id}/postmortem | Put Postmortem |
| [**removeIncidentRoleApiV1IncidentsIncidentIdRolesRoleIdDelete**](IncidentsApi.md#removeincidentroleapiv1incidentsincidentidrolesroleiddelete) | **DELETE** /api/v1/incidents/{incident_id}/roles/{role_id} | Remove Incident Role |



## acknowledgeIncidentApiV1IncidentsIncidentIdAcknowledgePost

> IncidentRead acknowledgeIncidentApiV1IncidentsIncidentIdAcknowledgePost(incidentId)

Acknowledge Incident

Acknowledge an incident (V3.2).  Stamps acknowledged_at / acknowledged_by (MTTA input for the dashboard stats), appends a timeline note, and publishes &#x60;&#x60;incident.updated&#x60;&#x60; on the org\&#39;s realtime stream. Any org member may acknowledge.  Issue #172: the repeat guard is an atomic claim, not a read-check-write. Two members acknowledging at the same moment used to both pass the &#x60;&#x60;acknowledged_at is None&#x60;&#x60; check and both commit — two timeline notes, and the second stamp overwriting the first (corrupting the MTTA attribution the stamp exists for). The acknowledgement is now claimed with a single conditional UPDATE that only matches while &#x60;&#x60;acknowledged_at IS NULL&#x60;&#x60;; the rowcount-0 loser gets the 409 this endpoint always promised, and only the winner appends the timeline note and publishes the event. The in-memory pre-check below is a fast path for the sequential case, not the guard — a stale read passes it and still loses the claim.

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { AcknowledgeIncidentApiV1IncidentsIncidentIdAcknowledgePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies AcknowledgeIncidentApiV1IncidentsIncidentIdAcknowledgePostRequest;

  try {
    const data = await api.acknowledgeIncidentApiV1IncidentsIncidentIdAcknowledgePost(body);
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

[**IncidentRead**](IncidentRead.md)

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


## addIncidentUpdateApiV1IncidentsIncidentIdUpdatesPost

> IncidentUpdateRead addIncidentUpdateApiV1IncidentsIncidentIdUpdatesPost(incidentId, incidentUpdateRequest)

Add Incident Update

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { AddIncidentUpdateApiV1IncidentsIncidentIdUpdatesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // IncidentUpdateRequest
    incidentUpdateRequest: ...,
  } satisfies AddIncidentUpdateApiV1IncidentsIncidentIdUpdatesPostRequest;

  try {
    const data = await api.addIncidentUpdateApiV1IncidentsIncidentIdUpdatesPost(body);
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
| **incidentUpdateRequest** | [IncidentUpdateRequest](IncidentUpdateRequest.md) |  | |

### Return type

[**IncidentUpdateRead**](IncidentUpdateRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## assignIncidentRoleApiV1IncidentsIncidentIdRolesPost

> IncidentRoleRead assignIncidentRoleApiV1IncidentsIncidentIdRolesPost(incidentId, incidentRoleAssignRequest)

Assign Incident Role

Assign one role on an incident (409 if the role is already taken).  Concurrent duplicate assignments are race-safe (#154): the probe below is check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring #153\&#39;s link fix) and collides on &#x60;&#x60;uq_incident_roles_pair&#x60;&#x60; (migration 0061) — the loser rolls back only its own insert, re-reads the pair, and returns the same 409 a sequential duplicate assignment gets.

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { AssignIncidentRoleApiV1IncidentsIncidentIdRolesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // IncidentRoleAssignRequest
    incidentRoleAssignRequest: ...,
  } satisfies AssignIncidentRoleApiV1IncidentsIncidentIdRolesPostRequest;

  try {
    const data = await api.assignIncidentRoleApiV1IncidentsIncidentIdRolesPost(body);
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
| **incidentRoleAssignRequest** | [IncidentRoleAssignRequest](IncidentRoleAssignRequest.md) |  | |

### Return type

[**IncidentRoleRead**](IncidentRoleRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createIncidentApiV1IncidentsPost

> IncidentRead createIncidentApiV1IncidentsPost(incidentCreateRequest)

Create Incident

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { CreateIncidentApiV1IncidentsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // IncidentCreateRequest
    incidentCreateRequest: ...,
  } satisfies CreateIncidentApiV1IncidentsPostRequest;

  try {
    const data = await api.createIncidentApiV1IncidentsPost(body);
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
| **incidentCreateRequest** | [IncidentCreateRequest](IncidentCreateRequest.md) |  | |

### Return type

[**IncidentRead**](IncidentRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createIncidentCommentApiV1IncidentsIncidentIdCommentsPost

> IncidentCommentRead createIncidentCommentApiV1IncidentsIncidentIdCommentsPost(incidentId, incidentCommentCreateRequest)

Create Incident Comment

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { CreateIncidentCommentApiV1IncidentsIncidentIdCommentsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // IncidentCommentCreateRequest
    incidentCommentCreateRequest: ...,
  } satisfies CreateIncidentCommentApiV1IncidentsIncidentIdCommentsPostRequest;

  try {
    const data = await api.createIncidentCommentApiV1IncidentsIncidentIdCommentsPost(body);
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
| **incidentCommentCreateRequest** | [IncidentCommentCreateRequest](IncidentCommentCreateRequest.md) |  | |

### Return type

[**IncidentCommentRead**](IncidentCommentRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdDelete

> deleteIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdDelete(incidentId, commentId)

Delete Incident Comment

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { DeleteIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    commentId: 56,
  } satisfies DeleteIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdDeleteRequest;

  try {
    const data = await api.deleteIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdDelete(body);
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
| **commentId** | `number` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getIncidentApiV1IncidentsIncidentIdGet

> IncidentRead getIncidentApiV1IncidentsIncidentIdGet(incidentId)

Get Incident

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { GetIncidentApiV1IncidentsIncidentIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies GetIncidentApiV1IncidentsIncidentIdGetRequest;

  try {
    const data = await api.getIncidentApiV1IncidentsIncidentIdGet(body);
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

[**IncidentRead**](IncidentRead.md)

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


## getIncidentMetricsApiV1IncidentsMetricsGet

> IncidentMetricsResponse getIncidentMetricsApiV1IncidentsMetricsGet()

Get Incident Metrics

Org-wide incident metrics: MTTA / MTTR in minutes plus the SLA compliance breakdown by severity (V7.3).  MTTA averages &#x60;&#x60;acknowledged_at - started_at&#x60;&#x60; over acknowledged incidents; MTTR averages &#x60;&#x60;resolved_at - started_at&#x60;&#x60; over resolved ones. Per severity, an incident is ack-compliant when acknowledged within the org\&#39;s target (policy row, else the 15-minute default) and resolve-compliant when resolved within the resolve target (else the 120-minute default); unacked / unresolved incidents count toward neither side and a rate stays None without samples.  Issue #195: every aggregate is computed in SQL — one org-wide row (counts + &#x60;&#x60;AVG&#x60;&#x60; over per-dialect timestamp deltas) and one grouped row per severity with the policy targets folded into the &#x60;&#x60;CASE&#x60;&#x60; predicates via &#x60;&#x60;COALESCE&#x60;&#x60; — so no query materialises the incident history. A NULL delta (missing timestamp) is skipped by &#x60;&#x60;AVG&#x60;&#x60; and matches no &#x60;&#x60;CASE&#x60;&#x60; branch, mirroring the pre-fix &#x60;&#x60;is not None&#x60;&#x60; guards.

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { GetIncidentMetricsApiV1IncidentsMetricsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  try {
    const data = await api.getIncidentMetricsApiV1IncidentsMetricsGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**IncidentMetricsResponse**](IncidentMetricsResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getPostmortemApiV1IncidentsIncidentIdPostmortemGet

> PostmortemRead getPostmortemApiV1IncidentsIncidentIdPostmortemGet(incidentId)

Get Postmortem

Fetch the incident\&#39;s postmortem (404 when none exists yet).

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { GetPostmortemApiV1IncidentsIncidentIdPostmortemGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies GetPostmortemApiV1IncidentsIncidentIdPostmortemGetRequest;

  try {
    const data = await api.getPostmortemApiV1IncidentsIncidentIdPostmortemGet(body);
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

[**PostmortemRead**](PostmortemRead.md)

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


## listIncidentCommentsApiV1IncidentsIncidentIdCommentsGet

> IncidentCommentListResponse listIncidentCommentsApiV1IncidentsIncidentIdCommentsGet(incidentId, limit, offset)

List Incident Comments

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentCommentsApiV1IncidentsIncidentIdCommentsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListIncidentCommentsApiV1IncidentsIncidentIdCommentsGetRequest;

  try {
    const data = await api.listIncidentCommentsApiV1IncidentsIncidentIdCommentsGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**IncidentCommentListResponse**](IncidentCommentListResponse.md)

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


## listIncidentRolesApiV1IncidentsIncidentIdRolesGet

> Array&lt;IncidentRoleRead&gt; listIncidentRolesApiV1IncidentsIncidentIdRolesGet(incidentId)

List Incident Roles

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentRolesApiV1IncidentsIncidentIdRolesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentRolesApiV1IncidentsIncidentIdRolesGetRequest;

  try {
    const data = await api.listIncidentRolesApiV1IncidentsIncidentIdRolesGet(body);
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

[**Array&lt;IncidentRoleRead&gt;**](IncidentRoleRead.md)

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


## listIncidentUpdatesApiV1IncidentsIncidentIdUpdatesGet

> Array&lt;IncidentUpdateRead&gt; listIncidentUpdatesApiV1IncidentsIncidentIdUpdatesGet(incidentId)

List Incident Updates

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentUpdatesApiV1IncidentsIncidentIdUpdatesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentUpdatesApiV1IncidentsIncidentIdUpdatesGetRequest;

  try {
    const data = await api.listIncidentUpdatesApiV1IncidentsIncidentIdUpdatesGet(body);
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

[**Array&lt;IncidentUpdateRead&gt;**](IncidentUpdateRead.md)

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


## listIncidentsApiV1IncidentsGet

> Array&lt;IncidentRead&gt; listIncidentsApiV1IncidentsGet(status, monitorId, limit)

List Incidents

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentsApiV1IncidentsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // string (optional)
    status: status_example,
    // number (optional)
    monitorId: 56,
    // number (optional)
    limit: 56,
  } satisfies ListIncidentsApiV1IncidentsGetRequest;

  try {
    const data = await api.listIncidentsApiV1IncidentsGet(body);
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
| **status** | `string` |  | [Optional] [Defaults to `undefined`] |
| **monitorId** | `number` |  | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;IncidentRead&gt;**](IncidentRead.md)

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


## listSimilarIncidentsApiV1IncidentsIncidentIdSimilarGet

> Array&lt;SimilarIncidentRead&gt; listSimilarIncidentsApiV1IncidentsIncidentIdSimilarGet(incidentId)

List Similar Incidents

Top-5 incidents that look like the given one (V11.2).  Ranking: incidents sharing the exact fingerprint (same monitor / heartbeat target *and* the same normalized title tokens) come first, most similar first with recency breaking ties; the rest are ranked by title-token Jaccard similarity, then recency. Zero-similarity incidents are dropped.  Issue #197 bounded both candidate sources before scoring, so the request\&#39;s cost no longer grows with the org\&#39;s total incident history. Issue #338 corrects how the group-0 half of that bound was justified: exact fingerprint matches are fetched directly by the indexed &#x60;&#x60;fingerprint&#x60;&#x60; column, newest first, bounded by &#x60;&#x60;SIMILAR_FP_GROUP_CAP&#x60;&#x60; — a cost bound, not a selection rule. The ranking and the &#x60;&#x60;[:SIMILAR_LIMIT]&#x60;&#x60; slice both happen after the fetch, so the response holds the five most similar matches rather than the five newest for any group up to that bound. Bounding group 0 at &#x60;&#x60;SIMILAR_LIMIT&#x60;&#x60; instead made a larger group return its newest members: the old \&quot;the most slots group 0 can occupy in the top-5\&quot; justification is true of the slot count and silent about which incidents fill them, and its fallback — \&quot;for unpatched titles a same-fingerprint pair always scores 1.0, so recency is the documented tie-break anyway\&quot; — only holds while titles are unpatched. The fingerprint is stamped at creation and never recomputed, and &#x60;&#x60;patch_incident&#x60;&#x60; sets &#x60;&#x60;title&#x60;&#x60; without recomputing it, so a PATCHed row stays in its group at a lower similarity than its group-mates; that is exactly the case the ranking exists to order. The residual trade-off is a group larger than &#x60;&#x60;SIMILAR_FP_GROUP_CAP&#x60;&#x60;, still truncated newest-first. The Jaccard pool is the &#x60;&#x60;SIMILAR_CANDIDATE_CAP&#x60;&#x60; most recent other incidents, fingerprint matches excluded in SQL. Each candidate\&#39;s similarity is computed once and reused for the returned rows (the old code recomputed it for the five rows it returned).

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { ListSimilarIncidentsApiV1IncidentsIncidentIdSimilarGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListSimilarIncidentsApiV1IncidentsIncidentIdSimilarGetRequest;

  try {
    const data = await api.listSimilarIncidentsApiV1IncidentsIncidentIdSimilarGet(body);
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

[**Array&lt;SimilarIncidentRead&gt;**](SimilarIncidentRead.md)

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


## patchIncidentApiV1IncidentsIncidentIdPatch

> IncidentRead patchIncidentApiV1IncidentsIncidentIdPatch(incidentId, incidentPatchRequest)

Patch Incident

Patch an incident\&#39;s title, severity and/or status.  Issue #141: a &#x60;&#x60;resolved&#x60;&#x60; -&gt; non-&#x60;&#x60;resolved&#x60;&#x60; transition is a *reopen* — a fresh open lifecycle for the same incident — and it used to be silent in every way that matters. It dispatched nothing (no alert channels, no routing rules, no status subscribers, no outbound webhook, no remediation, no live event), and it kept the first lifecycle\&#39;s &#x60;&#x60;acknowledged_at&#x60;&#x60; / &#x60;&#x60;acknowledged_by&#x60;&#x60;, which left the incident escalation-dead (the worker\&#39;s &#x60;&#x60;escalate_incidents&#x60;&#x60; sweep filters on &#x60;&#x60;acknowledged_at IS NULL&#x60;&#x60;) and made &#x60;&#x60;POST /{id}/acknowledge&#x60;&#x60; answer 409 forever. No worker cycle compensates: &#x60;&#x60;apply_check_results&#x60;&#x60; only opens an incident when none is open, and the reopened row is no longer &#x60;&#x60;resolved&#x60;&#x60;, so it is skipped — the manual reopen was the one open transition that notified nobody.  The reopen now clears the acknowledgement and dispatches &#x60;&#x60;incident.opened&#x60;&#x60; through the same helper manual creation uses, exactly once per resolved -&gt; open transition. It never fires for a title/severity edit, for a PATCH that leaves an already-open incident open, or for a re-resolve of an already-resolved incident, so no steady state can turn it into per-cycle or per-PATCH spam.  Issue #181: the &#x60;&#x60;\&quot;Incident status changed to ...\&quot;&#x60;&#x60; timeline note now fires only when the status value actually changed. It used to be appended on every PATCH — including empty, title-only and severity-only payloads, and a status PATCH resending the current value — permanently dirtying the public timeline (&#x60;&#x60;is_public&#x60;&#x60; defaults True) with notes claiming transitions that never happened. Real transitions keep exactly their note; the reopen path above is unaffected (a reopen is always a real transition).  Known interaction with #140/#280 (deliberately NOT changed here): when the reopened incident is the worker\&#39;s own down incident and the monitor is healthy, the next up cycle\&#39;s auto-resolve branch is marker-eligible and closes it again — the notification above still went out once, but the reopen does not hold. #280 replaced the title comparison that used to decide this with the &#x60;&#x60;Incident.kind &#x3D;&#x3D; \&quot;monitor_down\&quot;&#x60;&#x60; marker, which a manual reopen neither clears nor re-stamps, so \&quot;worker-opened\&quot; and \&quot;operator-reopened\&quot; are still indistinguishable on a reopened row. An operator-declared incident (manual create, template declare, inbound ingest) carries no marker, so #140\&#39;s guard leaves it open — including one titled exactly &#x60;&#x60;\&quot;&lt;monitor&gt; is down\&quot;&#x60;&#x60;, which the old title comparison DID close. Closing the reopen gap needs a transition hook or a new column; #140 logged the same missing discriminator and left it alone for that reason.  Issue #199: the resolve transition is now claimed atomically — a single conditional UPDATE that only matches while the row is not resolved — so two concurrent resolve PATCHes produce exactly one &#x60;&#x60;incident.resolved&#x60;&#x60; dispatch (one set of deliveries), one status-changed note and one stable &#x60;&#x60;resolved_at&#x60;&#x60;. The rowcount-0 loser keeps this endpoint\&#39;s existing sequential contract instead of #172\&#39;s 409: re-PATCHing an already-resolved incident stays an idempotent 200 with no dispatch. See the claim block below for the mechanics.

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { PatchIncidentApiV1IncidentsIncidentIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // IncidentPatchRequest
    incidentPatchRequest: ...,
  } satisfies PatchIncidentApiV1IncidentsIncidentIdPatchRequest;

  try {
    const data = await api.patchIncidentApiV1IncidentsIncidentIdPatch(body);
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
| **incidentPatchRequest** | [IncidentPatchRequest](IncidentPatchRequest.md) |  | |

### Return type

[**IncidentRead**](IncidentRead.md)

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


## patchIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdPatch

> IncidentCommentRead patchIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdPatch(incidentId, commentId, incidentCommentPatchRequest)

Patch Incident Comment

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { PatchIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    commentId: 56,
    // IncidentCommentPatchRequest
    incidentCommentPatchRequest: ...,
  } satisfies PatchIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdPatchRequest;

  try {
    const data = await api.patchIncidentCommentApiV1IncidentsIncidentIdCommentsCommentIdPatch(body);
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
| **commentId** | `number` |  | [Defaults to `undefined`] |
| **incidentCommentPatchRequest** | [IncidentCommentPatchRequest](IncidentCommentPatchRequest.md) |  | |

### Return type

[**IncidentCommentRead**](IncidentCommentRead.md)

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


## putPostmortemApiV1IncidentsIncidentIdPostmortemPut

> PostmortemRead putPostmortemApiV1IncidentsIncidentIdPostmortemPut(incidentId, postmortemUpsertRequest)

Put Postmortem

Create or replace the incident\&#39;s postmortem (upsert, V4.4).  Flipping &#x60;&#x60;is_public&#x60;&#x60; to True stamps &#x60;&#x60;published_at&#x60;&#x60; the first time; later edits keep the original publish timestamp. The audit row is staged on the same session so it commits (or rolls back) with the postmortem.  Concurrent first-time PUTs are race-safe (#155): the INSERT runs inside a SAVEPOINT, so the loser of a check-then-insert race collides on the unique &#x60;&#x60;postmortems.incident_id&#x60;&#x60;, rolls back only its own insert, re-reads the winner\&#39;s row and applies this request\&#39;s fields to it — last-writer-wins — instead of surfacing an unhandled IntegrityError 500 and losing the second writer\&#39;s payload.

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { PutPostmortemApiV1IncidentsIncidentIdPostmortemPutRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // PostmortemUpsertRequest
    postmortemUpsertRequest: ...,
  } satisfies PutPostmortemApiV1IncidentsIncidentIdPostmortemPutRequest;

  try {
    const data = await api.putPostmortemApiV1IncidentsIncidentIdPostmortemPut(body);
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
| **postmortemUpsertRequest** | [PostmortemUpsertRequest](PostmortemUpsertRequest.md) |  | |

### Return type

[**PostmortemRead**](PostmortemRead.md)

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


## removeIncidentRoleApiV1IncidentsIncidentIdRolesRoleIdDelete

> removeIncidentRoleApiV1IncidentsIncidentIdRolesRoleIdDelete(incidentId, roleId)

Remove Incident Role

### Example

```ts
import {
  Configuration,
  IncidentsApi,
} from '@pulsegrid/sdk';
import type { RemoveIncidentRoleApiV1IncidentsIncidentIdRolesRoleIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    roleId: 56,
  } satisfies RemoveIncidentRoleApiV1IncidentsIncidentIdRolesRoleIdDeleteRequest;

  try {
    const data = await api.removeIncidentRoleApiV1IncidentsIncidentIdRolesRoleIdDelete(body);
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
| **roleId** | `number` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

