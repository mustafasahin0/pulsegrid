# RunbooksApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**attachIncidentRunbookApiV1IncidentsIncidentIdRunbooksRunbookIdAttachPost**](RunbooksApi.md#attachincidentrunbookapiv1incidentsincidentidrunbooksrunbookidattachpost) | **POST** /api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach | Attach Incident Runbook |
| [**createRunbookApiV1RunbooksPost**](RunbooksApi.md#createrunbookapiv1runbookspost) | **POST** /api/v1/runbooks | Create Runbook |
| [**deleteRunbookApiV1RunbooksRunbookIdDelete**](RunbooksApi.md#deleterunbookapiv1runbooksrunbookiddelete) | **DELETE** /api/v1/runbooks/{runbook_id} | Delete Runbook |
| [**getRunbookApiV1RunbooksRunbookIdGet**](RunbooksApi.md#getrunbookapiv1runbooksrunbookidget) | **GET** /api/v1/runbooks/{runbook_id} | Get Runbook |
| [**listIncidentRunbooksApiV1IncidentsIncidentIdRunbooksGet**](RunbooksApi.md#listincidentrunbooksapiv1incidentsincidentidrunbooksget) | **GET** /api/v1/incidents/{incident_id}/runbooks | List Incident Runbooks |
| [**listRunbooksApiV1RunbooksGet**](RunbooksApi.md#listrunbooksapiv1runbooksget) | **GET** /api/v1/runbooks | List Runbooks |
| [**updateIncidentRunbookRunApiV1IncidentsIncidentIdRunbooksRunIdPatch**](RunbooksApi.md#updateincidentrunbookrunapiv1incidentsincidentidrunbooksrunidpatch) | **PATCH** /api/v1/incidents/{incident_id}/runbooks/{run_id} | Update Incident Runbook Run |
| [**updateRunbookApiV1RunbooksRunbookIdPatch**](RunbooksApi.md#updaterunbookapiv1runbooksrunbookidpatch) | **PATCH** /api/v1/runbooks/{runbook_id} | Update Runbook |



## attachIncidentRunbookApiV1IncidentsIncidentIdRunbooksRunbookIdAttachPost

> IncidentRunbookRunRead attachIncidentRunbookApiV1IncidentsIncidentIdRunbooksRunbookIdAttachPost(incidentId, runbookId)

Attach Incident Runbook

Attach a runbook to an incident and start a run (409 if already on).

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { AttachIncidentRunbookApiV1IncidentsIncidentIdRunbooksRunbookIdAttachPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    runbookId: 56,
  } satisfies AttachIncidentRunbookApiV1IncidentsIncidentIdRunbooksRunbookIdAttachPostRequest;

  try {
    const data = await api.attachIncidentRunbookApiV1IncidentsIncidentIdRunbooksRunbookIdAttachPost(body);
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
| **runbookId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**IncidentRunbookRunRead**](IncidentRunbookRunRead.md)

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


## createRunbookApiV1RunbooksPost

> RunbookRead createRunbookApiV1RunbooksPost(runbookCreateRequest)

Create Runbook

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { CreateRunbookApiV1RunbooksPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  const body = {
    // RunbookCreateRequest
    runbookCreateRequest: ...,
  } satisfies CreateRunbookApiV1RunbooksPostRequest;

  try {
    const data = await api.createRunbookApiV1RunbooksPost(body);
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
| **runbookCreateRequest** | [RunbookCreateRequest](RunbookCreateRequest.md) |  | |

### Return type

[**RunbookRead**](RunbookRead.md)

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


## deleteRunbookApiV1RunbooksRunbookIdDelete

> deleteRunbookApiV1RunbooksRunbookIdDelete(runbookId)

Delete Runbook

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { DeleteRunbookApiV1RunbooksRunbookIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  const body = {
    // number
    runbookId: 56,
  } satisfies DeleteRunbookApiV1RunbooksRunbookIdDeleteRequest;

  try {
    const data = await api.deleteRunbookApiV1RunbooksRunbookIdDelete(body);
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
| **runbookId** | `number` |  | [Defaults to `undefined`] |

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


## getRunbookApiV1RunbooksRunbookIdGet

> RunbookRead getRunbookApiV1RunbooksRunbookIdGet(runbookId)

Get Runbook

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { GetRunbookApiV1RunbooksRunbookIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  const body = {
    // number
    runbookId: 56,
  } satisfies GetRunbookApiV1RunbooksRunbookIdGetRequest;

  try {
    const data = await api.getRunbookApiV1RunbooksRunbookIdGet(body);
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
| **runbookId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**RunbookRead**](RunbookRead.md)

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


## listIncidentRunbooksApiV1IncidentsIncidentIdRunbooksGet

> Array&lt;IncidentRunbookRunRead&gt; listIncidentRunbooksApiV1IncidentsIncidentIdRunbooksGet(incidentId)

List Incident Runbooks

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { ListIncidentRunbooksApiV1IncidentsIncidentIdRunbooksGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentRunbooksApiV1IncidentsIncidentIdRunbooksGetRequest;

  try {
    const data = await api.listIncidentRunbooksApiV1IncidentsIncidentIdRunbooksGet(body);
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

[**Array&lt;IncidentRunbookRunRead&gt;**](IncidentRunbookRunRead.md)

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


## listRunbooksApiV1RunbooksGet

> Array&lt;RunbookRead&gt; listRunbooksApiV1RunbooksGet()

List Runbooks

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { ListRunbooksApiV1RunbooksGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  try {
    const data = await api.listRunbooksApiV1RunbooksGet();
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

[**Array&lt;RunbookRead&gt;**](RunbookRead.md)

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


## updateIncidentRunbookRunApiV1IncidentsIncidentIdRunbooksRunIdPatch

> IncidentRunbookRunRead updateIncidentRunbookRunApiV1IncidentsIncidentIdRunbooksRunIdPatch(incidentId, runId, incidentRunbookRunPatchRequest)

Update Incident Runbook Run

Check steps off / uncheck them, or flip the run\&#39;s status.  Completing every step auto-completes the run and stamps &#x60;&#x60;completed_at&#x60;&#x60;; moving the status away from &#x60;&#x60;completed&#x60;&#x60; clears the stamp again.

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { UpdateIncidentRunbookRunApiV1IncidentsIncidentIdRunbooksRunIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    runId: 56,
    // IncidentRunbookRunPatchRequest
    incidentRunbookRunPatchRequest: ...,
  } satisfies UpdateIncidentRunbookRunApiV1IncidentsIncidentIdRunbooksRunIdPatchRequest;

  try {
    const data = await api.updateIncidentRunbookRunApiV1IncidentsIncidentIdRunbooksRunIdPatch(body);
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
| **runId** | `number` |  | [Defaults to `undefined`] |
| **incidentRunbookRunPatchRequest** | [IncidentRunbookRunPatchRequest](IncidentRunbookRunPatchRequest.md) |  | |

### Return type

[**IncidentRunbookRunRead**](IncidentRunbookRunRead.md)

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


## updateRunbookApiV1RunbooksRunbookIdPatch

> RunbookRead updateRunbookApiV1RunbooksRunbookIdPatch(runbookId, runbookPatchRequest)

Update Runbook

### Example

```ts
import {
  Configuration,
  RunbooksApi,
} from '@pulsegrid/sdk';
import type { UpdateRunbookApiV1RunbooksRunbookIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RunbooksApi(config);

  const body = {
    // number
    runbookId: 56,
    // RunbookPatchRequest
    runbookPatchRequest: ...,
  } satisfies UpdateRunbookApiV1RunbooksRunbookIdPatchRequest;

  try {
    const data = await api.updateRunbookApiV1RunbooksRunbookIdPatch(body);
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
| **runbookId** | `number` |  | [Defaults to `undefined`] |
| **runbookPatchRequest** | [RunbookPatchRequest](RunbookPatchRequest.md) |  | |

### Return type

[**RunbookRead**](RunbookRead.md)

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

