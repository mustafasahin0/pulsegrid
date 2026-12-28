# CrateApiBriefingsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**approveStatusUpdateDraft**](CrateApiBriefingsApi.md#approvestatusupdatedraft) | **POST** /api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/approve |  |
| [**createBriefing**](CrateApiBriefingsApi.md#createbriefing) | **POST** /api/v1/briefings |  |
| [**createStatusUpdateDraft**](CrateApiBriefingsApi.md#createstatusupdatedraft) | **POST** /api/v1/incidents/{incident_id}/status-update-drafts |  |
| [**deleteBriefing**](CrateApiBriefingsApi.md#deletebriefing) | **DELETE** /api/v1/briefings/{briefing_id} |  |
| [**draftPostmortem**](CrateApiBriefingsApi.md#draftpostmortem) | **POST** /api/v1/incidents/{incident_id}/postmortem/draft |  |
| [**generateBriefing**](CrateApiBriefingsApi.md#generatebriefing) | **POST** /api/v1/briefings/{briefing_id}/generate |  |
| [**getBriefing**](CrateApiBriefingsApi.md#getbriefing) | **GET** /api/v1/briefings/{briefing_id} |  |
| [**listBriefingRuns**](CrateApiBriefingsApi.md#listbriefingruns) | **GET** /api/v1/briefings/{briefing_id}/runs |  |
| [**listBriefings**](CrateApiBriefingsApi.md#listbriefings) | **GET** /api/v1/briefings |  |
| [**listStatusUpdateDrafts**](CrateApiBriefingsApi.md#liststatusupdatedrafts) | **GET** /api/v1/incidents/{incident_id}/status-update-drafts |  |
| [**patchBriefing**](CrateApiBriefingsApi.md#patchbriefing) | **PATCH** /api/v1/briefings/{briefing_id} |  |
| [**publishPostmortem**](CrateApiBriefingsApi.md#publishpostmortem) | **POST** /api/v1/incidents/{incident_id}/postmortem/publish |  |
| [**rejectStatusUpdateDraft**](CrateApiBriefingsApi.md#rejectstatusupdatedraft) | **POST** /api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/reject |  |



## approveStatusUpdateDraft

> StatusUpdateDraftRead approveStatusUpdateDraft(incidentId, draftId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { ApproveStatusUpdateDraftRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    draftId: 56,
  } satisfies ApproveStatusUpdateDraftRequest;

  try {
    const data = await api.approveStatusUpdateDraft(body);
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
| **draftId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**StatusUpdateDraftRead**](StatusUpdateDraftRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Draft approved and posted |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Draft not found |  -  |
| **409** | Draft already decided |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createBriefing

> BriefingRead createBriefing(body)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { CreateBriefingRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // any | BriefingCreateRequest
    body: ...,
  } satisfies CreateBriefingRequest;

  try {
    const data = await api.createBriefing(body);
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
| **body** | `any` | BriefingCreateRequest | |

### Return type

[**BriefingRead**](BriefingRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created |  -  |
| **403** | Requires a writer role |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createStatusUpdateDraft

> StatusUpdateDraftRead createStatusUpdateDraft(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { CreateStatusUpdateDraftRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies CreateStatusUpdateDraftRequest;

  try {
    const data = await api.createStatusUpdateDraft(body);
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

[**StatusUpdateDraftRead**](StatusUpdateDraftRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Draft created (never posted automatically) |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Incident not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteBriefing

> deleteBriefing(briefingId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { DeleteBriefingRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    briefingId: 56,
  } satisfies DeleteBriefingRequest;

  try {
    const data = await api.deleteBriefing(body);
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
| **briefingId** | `number` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Deleted |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Briefing not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## draftPostmortem

> any draftPostmortem(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { DraftPostmortemRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies DraftPostmortemRequest;

  try {
    const data = await api.draftPostmortem(body);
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Unpublished draft generated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Incident not found |  -  |
| **409** | Incident is not resolved yet |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## generateBriefing

> BriefingRunRead generateBriefing(briefingId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { GenerateBriefingRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    briefingId: 56,
  } satisfies GenerateBriefingRequest;

  try {
    const data = await api.generateBriefing(body);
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
| **briefingId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**BriefingRunRead**](BriefingRunRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Generated run |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Briefing not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getBriefing

> BriefingRead getBriefing(briefingId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { GetBriefingRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    briefingId: 56,
  } satisfies GetBriefingRequest;

  try {
    const data = await api.getBriefing(body);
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
| **briefingId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**BriefingRead**](BriefingRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Briefing |  -  |
| **404** | Briefing not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listBriefingRuns

> Array&lt;BriefingRunRead&gt; listBriefingRuns(briefingId, limit, offset)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { ListBriefingRunsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    briefingId: 56,
    // number | Page size (1-200, default 50) (optional)
    limit: 789,
    // number | Row offset (default 0) (optional)
    offset: 789,
  } satisfies ListBriefingRunsRequest;

  try {
    const data = await api.listBriefingRuns(body);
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
| **briefingId** | `number` |  | [Defaults to `undefined`] |
| **limit** | `number` | Page size (1-200, default 50) | [Optional] [Defaults to `undefined`] |
| **offset** | `number` | Row offset (default 0) | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;BriefingRunRead&gt;**](BriefingRunRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Briefing runs, newest first |  -  |
| **404** | Briefing not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listBriefings

> Array&lt;BriefingRead&gt; listBriefings()



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { ListBriefingsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  try {
    const data = await api.listBriefings();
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

[**Array&lt;BriefingRead&gt;**](BriefingRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Briefings |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listStatusUpdateDrafts

> Array&lt;StatusUpdateDraftRead&gt; listStatusUpdateDrafts(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { ListStatusUpdateDraftsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListStatusUpdateDraftsRequest;

  try {
    const data = await api.listStatusUpdateDrafts(body);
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

[**Array&lt;StatusUpdateDraftRead&gt;**](StatusUpdateDraftRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Status update drafts, newest first |  -  |
| **404** | Incident not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchBriefing

> BriefingRead patchBriefing(briefingId, body)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { PatchBriefingRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    briefingId: 56,
    // any | BriefingPatchRequest
    body: ...,
  } satisfies PatchBriefingRequest;

  try {
    const data = await api.patchBriefing(body);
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
| **briefingId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | BriefingPatchRequest | |

### Return type

[**BriefingRead**](BriefingRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Briefing not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publishPostmortem

> any publishPostmortem(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { PublishPostmortemRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies PublishPostmortemRequest;

  try {
    const data = await api.publishPostmortem(body);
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Postmortem published |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Postmortem not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## rejectStatusUpdateDraft

> StatusUpdateDraftRead rejectStatusUpdateDraft(incidentId, draftId)



### Example

```ts
import {
  Configuration,
  CrateApiBriefingsApi,
} from '@pulsegrid/sdk';
import type { RejectStatusUpdateDraftRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiBriefingsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    draftId: 56,
  } satisfies RejectStatusUpdateDraftRequest;

  try {
    const data = await api.rejectStatusUpdateDraft(body);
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
| **draftId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**StatusUpdateDraftRead**](StatusUpdateDraftRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Draft rejected |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Draft not found |  -  |
| **409** | Draft already decided |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

