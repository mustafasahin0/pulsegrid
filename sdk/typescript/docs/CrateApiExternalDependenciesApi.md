# CrateApiExternalDependenciesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createDependency**](CrateApiExternalDependenciesApi.md#createdependency) | **POST** /api/v1/external-dependencies |  |
| [**deleteDependency**](CrateApiExternalDependenciesApi.md#deletedependency) | **DELETE** /api/v1/external-dependencies/{dependency_id} |  |
| [**dependencySummary**](CrateApiExternalDependenciesApi.md#dependencysummary) | **GET** /api/v1/external-dependencies/summary |  |
| [**getDependency**](CrateApiExternalDependenciesApi.md#getdependency) | **GET** /api/v1/external-dependencies/{dependency_id} |  |
| [**listDependencies**](CrateApiExternalDependenciesApi.md#listdependencies) | **GET** /api/v1/external-dependencies |  |
| [**listDependencyEvents**](CrateApiExternalDependenciesApi.md#listdependencyevents) | **GET** /api/v1/external-dependencies/{dependency_id}/events |  |
| [**updateDependency**](CrateApiExternalDependenciesApi.md#updatedependency) | **PATCH** /api/v1/external-dependencies/{dependency_id} |  |
| [**updateDependencyStatus**](CrateApiExternalDependenciesApi.md#updatedependencystatus) | **POST** /api/v1/external-dependencies/{dependency_id}/status |  |



## createDependency

> DependencyRead createDependency(body)



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { CreateDependencyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  const body = {
    // any | Create dependency request
    body: ...,
  } satisfies CreateDependencyRequest;

  try {
    const data = await api.createDependency(body);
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
| **body** | `any` | Create dependency request | |

### Return type

[**DependencyRead**](DependencyRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Create dependency |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteDependency

> deleteDependency(dependencyId)



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { DeleteDependencyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
  } satisfies DeleteDependencyRequest;

  try {
    const data = await api.deleteDependency(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Delete dependency |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## dependencySummary

> DependencySummary dependencySummary()



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { DependencySummaryRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  try {
    const data = await api.dependencySummary();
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

[**DependencySummary**](DependencySummary.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Dependency summary |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getDependency

> DependencyRead getDependency(dependencyId)



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { GetDependencyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
  } satisfies GetDependencyRequest;

  try {
    const data = await api.getDependency(body);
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

[**DependencyRead**](DependencyRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get dependency |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listDependencies

> Array&lt;DependencyRead&gt; listDependencies()



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { ListDependenciesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  try {
    const data = await api.listDependencies();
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

[**Array&lt;DependencyRead&gt;**](DependencyRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List dependencies |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listDependencyEvents

> Array&lt;DependencyEventRead&gt; listDependencyEvents(dependencyId)



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { ListDependencyEventsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
  } satisfies ListDependencyEventsRequest;

  try {
    const data = await api.listDependencyEvents(body);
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

[**Array&lt;DependencyEventRead&gt;**](DependencyEventRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List dependency events |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateDependency

> DependencyRead updateDependency(dependencyId, body)



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { UpdateDependencyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
    // any | Update dependency request
    body: ...,
  } satisfies UpdateDependencyRequest;

  try {
    const data = await api.updateDependency(body);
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
| **body** | `any` | Update dependency request | |

### Return type

[**DependencyRead**](DependencyRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Update dependency |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateDependencyStatus

> DependencyRead updateDependencyStatus(dependencyId, body)



### Example

```ts
import {
  Configuration,
  CrateApiExternalDependenciesApi,
} from '@pulsegrid/sdk';
import type { UpdateDependencyStatusRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiExternalDependenciesApi(config);

  const body = {
    // number
    dependencyId: 56,
    // any | Update dependency status request
    body: ...,
  } satisfies UpdateDependencyStatusRequest;

  try {
    const data = await api.updateDependencyStatus(body);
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
| **body** | `any` | Update dependency status request | |

### Return type

[**DependencyRead**](DependencyRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Update dependency status |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

