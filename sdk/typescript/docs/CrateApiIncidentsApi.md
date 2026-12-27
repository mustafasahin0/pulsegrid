# CrateApiIncidentsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**acknowledgeIncident**](CrateApiIncidentsApi.md#acknowledgeincident) | **POST** /api/v1/incidents/{incident_id}/acknowledge |  |
| [**addIncidentUpdate**](CrateApiIncidentsApi.md#addincidentupdate) | **POST** /api/v1/incidents/{incident_id}/updates |  |
| [**createIncident**](CrateApiIncidentsApi.md#createincident) | **POST** /api/v1/incidents |  |
| [**getIncident**](CrateApiIncidentsApi.md#getincident) | **GET** /api/v1/incidents/{incident_id} |  |
| [**getIncidentMetrics**](CrateApiIncidentsApi.md#getincidentmetrics) | **GET** /api/v1/incidents/metrics |  |
| [**getPostmortem**](CrateApiIncidentsApi.md#getpostmortem) | **GET** /api/v1/incidents/{incident_id}/postmortem |  |
| [**getPostmortemMarkdown**](CrateApiIncidentsApi.md#getpostmortemmarkdown) | **GET** /api/v1/incidents/{incident_id}/postmortem.md |  |
| [**listIncidentUpdates**](CrateApiIncidentsApi.md#listincidentupdates) | **GET** /api/v1/incidents/{incident_id}/updates |  |
| [**listIncidents**](CrateApiIncidentsApi.md#listincidents) | **GET** /api/v1/incidents |  |
| [**patchIncident**](CrateApiIncidentsApi.md#patchincident) | **PATCH** /api/v1/incidents/{incident_id} |  |
| [**putPostmortem**](CrateApiIncidentsApi.md#putpostmortem) | **PUT** /api/v1/incidents/{incident_id}/postmortem |  |



## acknowledgeIncident

> any acknowledgeIncident(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { AcknowledgeIncidentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies AcknowledgeIncidentRequest;

  try {
    const data = await api.acknowledgeIncident(body);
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
| **201** | Acknowledge incident |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## addIncidentUpdate

> any addIncidentUpdate(incidentId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { AddIncidentUpdateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // any | Add incident update request
    body: ...,
  } satisfies AddIncidentUpdateRequest;

  try {
    const data = await api.addIncidentUpdate(body);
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
| **body** | `any` | Add incident update request | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Add incident update |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createIncident

> any createIncident(body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { CreateIncidentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // any | Create incident request
    body: ...,
  } satisfies CreateIncidentRequest;

  try {
    const data = await api.createIncident(body);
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
| **body** | `any` | Create incident request | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Create incident |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getIncident

> any getIncident(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { GetIncidentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies GetIncidentRequest;

  try {
    const data = await api.getIncident(body);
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
| **200** | Get incident |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getIncidentMetrics

> any getIncidentMetrics()



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { GetIncidentMetricsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  try {
    const data = await api.getIncidentMetrics();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get incident metrics |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getPostmortem

> any getPostmortem(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { GetPostmortemRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies GetPostmortemRequest;

  try {
    const data = await api.getPostmortem(body);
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
| **200** | Get postmortem |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getPostmortemMarkdown

> getPostmortemMarkdown(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { GetPostmortemMarkdownRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies GetPostmortemMarkdownRequest;

  try {
    const data = await api.getPostmortemMarkdown(body);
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

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get postmortem markdown |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidentUpdates

> any listIncidentUpdates(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentUpdatesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentUpdatesRequest;

  try {
    const data = await api.listIncidentUpdates(body);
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
| **200** | List incident updates |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidents

> any listIncidents()



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  try {
    const data = await api.listIncidents();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List incidents |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchIncident

> any patchIncident(incidentId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { PatchIncidentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // any | Patch incident request
    body: ...,
  } satisfies PatchIncidentRequest;

  try {
    const data = await api.patchIncident(body);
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
| **body** | `any` | Patch incident request | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Patch incident |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## putPostmortem

> any putPostmortem(incidentId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentsApi,
} from '@pulsegrid/sdk';
import type { PutPostmortemRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // any | Put postmortem request
    body: ...,
  } satisfies PutPostmortemRequest;

  try {
    const data = await api.putPostmortem(body);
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
| **body** | `any` | Put postmortem request | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Put postmortem |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

