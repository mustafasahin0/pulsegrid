# CrateApiRunbooksApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**attachIncidentRunbook**](CrateApiRunbooksApi.md#attachincidentrunbook) | **POST** /api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach |  |
| [**createRunbook**](CrateApiRunbooksApi.md#createrunbook) | **POST** /api/v1/runbooks |  |
| [**deleteRunbook**](CrateApiRunbooksApi.md#deleterunbook) | **DELETE** /api/v1/runbooks/{runbook_id} |  |
| [**getRunbook**](CrateApiRunbooksApi.md#getrunbook) | **GET** /api/v1/runbooks/{runbook_id} |  |
| [**listIncidentRunbooks**](CrateApiRunbooksApi.md#listincidentrunbooks) | **GET** /api/v1/incidents/{incident_id}/runbooks |  |
| [**listRunbooks**](CrateApiRunbooksApi.md#listrunbooks) | **GET** /api/v1/runbooks |  |
| [**updateIncidentRunbookRun**](CrateApiRunbooksApi.md#updateincidentrunbookrun) | **PATCH** /api/v1/incidents/{incident_id}/runbooks/{run_id} |  |
| [**updateRunbook**](CrateApiRunbooksApi.md#updaterunbook) | **PATCH** /api/v1/runbooks/{runbook_id} |  |



## attachIncidentRunbook

> IncidentRunbookRunRead attachIncidentRunbook(incidentId, runbookId)



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { AttachIncidentRunbookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    runbookId: 56,
  } satisfies AttachIncidentRunbookRequest;

  try {
    const data = await api.attachIncidentRunbook(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Attach incident runbook |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createRunbook

> createRunbook(body)



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { CreateRunbookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  const body = {
    // any | Create runbook request
    body: ...,
  } satisfies CreateRunbookRequest;

  try {
    const data = await api.createRunbook(body);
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
| **body** | `any` | Create runbook request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **410** | Manual runbook creation is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteRunbook

> deleteRunbook(runbookId)



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { DeleteRunbookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  const body = {
    // number
    runbookId: 56,
  } satisfies DeleteRunbookRequest;

  try {
    const data = await api.deleteRunbook(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual runbook deletion is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getRunbook

> RunbookRead getRunbook(runbookId)



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { GetRunbookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  const body = {
    // number
    runbookId: 56,
  } satisfies GetRunbookRequest;

  try {
    const data = await api.getRunbook(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get runbook |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidentRunbooks

> Array&lt;IncidentRunbookRunRead&gt; listIncidentRunbooks(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { ListIncidentRunbooksRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentRunbooksRequest;

  try {
    const data = await api.listIncidentRunbooks(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List incident runbooks |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listRunbooks

> Array&lt;RunbookRead&gt; listRunbooks()



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { ListRunbooksRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  try {
    const data = await api.listRunbooks();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List runbooks |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateIncidentRunbookRun

> IncidentRunbookRunRead updateIncidentRunbookRun(incidentId, runId, body)



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { UpdateIncidentRunbookRunRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    runId: 56,
    // any | Update incident runbook run request
    body: ...,
  } satisfies UpdateIncidentRunbookRunRequest;

  try {
    const data = await api.updateIncidentRunbookRun(body);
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
| **body** | `any` | Update incident runbook run request | |

### Return type

[**IncidentRunbookRunRead**](IncidentRunbookRunRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Update incident runbook run |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateRunbook

> updateRunbook(runbookId, body)



### Example

```ts
import {
  Configuration,
  CrateApiRunbooksApi,
} from '@pulsegrid/sdk';
import type { UpdateRunbookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRunbooksApi(config);

  const body = {
    // number
    runbookId: 56,
    // any | Update runbook request
    body: ...,
  } satisfies UpdateRunbookRequest;

  try {
    const data = await api.updateRunbook(body);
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
| **body** | `any` | Update runbook request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual runbook edits are deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

