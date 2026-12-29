# CrateApiIncidentCommentsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createIncidentComment**](CrateApiIncidentCommentsApi.md#createincidentcomment) | **POST** /api/v1/incidents/{incident_id}/comments |  |
| [**deleteIncidentComment**](CrateApiIncidentCommentsApi.md#deleteincidentcomment) | **DELETE** /api/v1/incidents/{incident_id}/comments/{comment_id} |  |
| [**listIncidentComments**](CrateApiIncidentCommentsApi.md#listincidentcomments) | **GET** /api/v1/incidents/{incident_id}/comments |  |
| [**patchIncidentComment**](CrateApiIncidentCommentsApi.md#patchincidentcomment) | **PATCH** /api/v1/incidents/{incident_id}/comments/{comment_id} |  |



## createIncidentComment

> createIncidentComment(incidentId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentCommentsApi,
} from '@pulsegrid/sdk';
import type { CreateIncidentCommentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentCommentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // any | Create incident comment request
    body: ...,
  } satisfies CreateIncidentCommentRequest;

  try {
    const data = await api.createIncidentComment(body);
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
| **body** | `any` | Create incident comment request | |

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
| **410** | Manual incident comment creation is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteIncidentComment

> deleteIncidentComment(incidentId, commentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentCommentsApi,
} from '@pulsegrid/sdk';
import type { DeleteIncidentCommentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentCommentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    commentId: 56,
  } satisfies DeleteIncidentCommentRequest;

  try {
    const data = await api.deleteIncidentComment(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Delete incident comment |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidentComments

> any listIncidentComments(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentCommentsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentCommentsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentCommentsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentCommentsRequest;

  try {
    const data = await api.listIncidentComments(body);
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
| **200** | List incident comments |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchIncidentComment

> any patchIncidentComment(incidentId, commentId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentCommentsApi,
} from '@pulsegrid/sdk';
import type { PatchIncidentCommentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentCommentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    commentId: 56,
    // any | Patch incident comment request
    body: ...,
  } satisfies PatchIncidentCommentRequest;

  try {
    const data = await api.patchIncidentComment(body);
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
| **body** | `any` | Patch incident comment request | |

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
| **200** | Patch incident comment |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

