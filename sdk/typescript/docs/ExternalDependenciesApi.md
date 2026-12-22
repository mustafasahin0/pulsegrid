# ExternalDependenciesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createExternalDependencyApiV1ExternalDependenciesPost**](ExternalDependenciesApi.md#createexternaldependencyapiv1externaldependenciespost) | **POST** /api/v1/external-dependencies | Create External Dependency |
| [**deleteExternalDependencyApiV1ExternalDependenciesDependencyIdDelete**](ExternalDependenciesApi.md#deleteexternaldependencyapiv1externaldependenciesdependencyiddelete) | **DELETE** /api/v1/external-dependencies/{dependency_id} | Delete External Dependency |
| [**dependencySummaryApiV1ExternalDependenciesSummaryGet**](ExternalDependenciesApi.md#dependencysummaryapiv1externaldependenciessummaryget) | **GET** /api/v1/external-dependencies/summary | Dependency Summary |
| [**getExternalDependencyApiV1ExternalDependenciesDependencyIdGet**](ExternalDependenciesApi.md#getexternaldependencyapiv1externaldependenciesdependencyidget) | **GET** /api/v1/external-dependencies/{dependency_id} | Get External Dependency |
| [**listDependencyEventsApiV1ExternalDependenciesDependencyIdEventsGet**](ExternalDependenciesApi.md#listdependencyeventsapiv1externaldependenciesdependencyideventsget) | **GET** /api/v1/external-dependencies/{dependency_id}/events | List Dependency Events |
| [**listExternalDependenciesApiV1ExternalDependenciesGet**](ExternalDependenciesApi.md#listexternaldependenciesapiv1externaldependenciesget) | **GET** /api/v1/external-dependencies | List External Dependencies |
| [**patchExternalDependencyApiV1ExternalDependenciesDependencyIdPatch**](ExternalDependenciesApi.md#patchexternaldependencyapiv1externaldependenciesdependencyidpatch) | **PATCH** /api/v1/external-dependencies/{dependency_id} | Patch External Dependency |
| [**updateDependencyStatusApiV1ExternalDependenciesDependencyIdStatusPost**](ExternalDependenciesApi.md#updatedependencystatusapiv1externaldependenciesdependencyidstatuspost) | **POST** /api/v1/external-dependencies/{dependency_id}/status | Update Dependency Status |



## createExternalDependencyApiV1ExternalDependenciesPost

> ExternalDependencyRead createExternalDependencyApiV1ExternalDependenciesPost(externalDependencyCreateRequest)

Create External Dependency

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { CreateExternalDependencyApiV1ExternalDependenciesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  const body = {
    // ExternalDependencyCreateRequest
    externalDependencyCreateRequest: ...,
  } satisfies CreateExternalDependencyApiV1ExternalDependenciesPostRequest;

  try {
    const data = await api.createExternalDependencyApiV1ExternalDependenciesPost(body);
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
| **externalDependencyCreateRequest** | [ExternalDependencyCreateRequest](ExternalDependencyCreateRequest.md) |  | |

### Return type

[**ExternalDependencyRead**](ExternalDependencyRead.md)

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


## deleteExternalDependencyApiV1ExternalDependenciesDependencyIdDelete

> deleteExternalDependencyApiV1ExternalDependenciesDependencyIdDelete(dependencyId)

Delete External Dependency

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { DeleteExternalDependencyApiV1ExternalDependenciesDependencyIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
  } satisfies DeleteExternalDependencyApiV1ExternalDependenciesDependencyIdDeleteRequest;

  try {
    const data = await api.deleteExternalDependencyApiV1ExternalDependenciesDependencyIdDelete(body);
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
| **dependencyId** | `number` |  | [Defaults to `undefined`] |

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


## dependencySummaryApiV1ExternalDependenciesSummaryGet

> ExternalDependencySummary dependencySummaryApiV1ExternalDependenciesSummaryGet()

Dependency Summary

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { DependencySummaryApiV1ExternalDependenciesSummaryGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  try {
    const data = await api.dependencySummaryApiV1ExternalDependenciesSummaryGet();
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

[**ExternalDependencySummary**](ExternalDependencySummary.md)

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


## getExternalDependencyApiV1ExternalDependenciesDependencyIdGet

> ExternalDependencyRead getExternalDependencyApiV1ExternalDependenciesDependencyIdGet(dependencyId)

Get External Dependency

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { GetExternalDependencyApiV1ExternalDependenciesDependencyIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
  } satisfies GetExternalDependencyApiV1ExternalDependenciesDependencyIdGetRequest;

  try {
    const data = await api.getExternalDependencyApiV1ExternalDependenciesDependencyIdGet(body);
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
| **dependencyId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ExternalDependencyRead**](ExternalDependencyRead.md)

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


## listDependencyEventsApiV1ExternalDependenciesDependencyIdEventsGet

> Array&lt;ExternalDependencyEventRead&gt; listDependencyEventsApiV1ExternalDependenciesDependencyIdEventsGet(dependencyId)

List Dependency Events

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { ListDependencyEventsApiV1ExternalDependenciesDependencyIdEventsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
  } satisfies ListDependencyEventsApiV1ExternalDependenciesDependencyIdEventsGetRequest;

  try {
    const data = await api.listDependencyEventsApiV1ExternalDependenciesDependencyIdEventsGet(body);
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
| **dependencyId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;ExternalDependencyEventRead&gt;**](ExternalDependencyEventRead.md)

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


## listExternalDependenciesApiV1ExternalDependenciesGet

> Array&lt;ExternalDependencyRead&gt; listExternalDependenciesApiV1ExternalDependenciesGet()

List External Dependencies

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { ListExternalDependenciesApiV1ExternalDependenciesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  try {
    const data = await api.listExternalDependenciesApiV1ExternalDependenciesGet();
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

[**Array&lt;ExternalDependencyRead&gt;**](ExternalDependencyRead.md)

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


## patchExternalDependencyApiV1ExternalDependenciesDependencyIdPatch

> ExternalDependencyRead patchExternalDependencyApiV1ExternalDependenciesDependencyIdPatch(dependencyId, externalDependencyPatchRequest)

Patch External Dependency

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { PatchExternalDependencyApiV1ExternalDependenciesDependencyIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
    // ExternalDependencyPatchRequest
    externalDependencyPatchRequest: ...,
  } satisfies PatchExternalDependencyApiV1ExternalDependenciesDependencyIdPatchRequest;

  try {
    const data = await api.patchExternalDependencyApiV1ExternalDependenciesDependencyIdPatch(body);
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
| **dependencyId** | `number` |  | [Defaults to `undefined`] |
| **externalDependencyPatchRequest** | [ExternalDependencyPatchRequest](ExternalDependencyPatchRequest.md) |  | |

### Return type

[**ExternalDependencyRead**](ExternalDependencyRead.md)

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


## updateDependencyStatusApiV1ExternalDependenciesDependencyIdStatusPost

> ExternalDependencyRead updateDependencyStatusApiV1ExternalDependenciesDependencyIdStatusPost(dependencyId, externalDependencyStatusUpdateRequest)

Update Dependency Status

Update the dependency\&#39;s current status and record the transition.  The event is written even when the status is unchanged — a repeated check with the same outcome is still worth a history entry (it usually carries a note).

### Example

```ts
import {
  Configuration,
  ExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { UpdateDependencyStatusApiV1ExternalDependenciesDependencyIdStatusPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
    // ExternalDependencyStatusUpdateRequest
    externalDependencyStatusUpdateRequest: ...,
  } satisfies UpdateDependencyStatusApiV1ExternalDependenciesDependencyIdStatusPostRequest;

  try {
    const data = await api.updateDependencyStatusApiV1ExternalDependenciesDependencyIdStatusPost(body);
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
| **dependencyId** | `number` |  | [Defaults to `undefined`] |
| **externalDependencyStatusUpdateRequest** | [ExternalDependencyStatusUpdateRequest](ExternalDependencyStatusUpdateRequest.md) |  | |

### Return type

[**ExternalDependencyRead**](ExternalDependencyRead.md)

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

