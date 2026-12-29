# CrateApiServicesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createDependency2**](CrateApiServicesApi.md#createdependency2) | **POST** /api/v1/services/{service_id}/dependencies |  |
| [**createService**](CrateApiServicesApi.md#createservice) | **POST** /api/v1/services |  |
| [**deleteDependency2**](CrateApiServicesApi.md#deletedependency2) | **DELETE** /api/v1/services/{service_id}/dependencies/{dep_id} |  |
| [**deleteService**](CrateApiServicesApi.md#deleteservice) | **DELETE** /api/v1/services/{service_id} |  |
| [**getService**](CrateApiServicesApi.md#getservice) | **GET** /api/v1/services/{service_id} |  |
| [**getServiceGraph**](CrateApiServicesApi.md#getservicegraph) | **GET** /api/v1/services/graph |  |
| [**linkMonitor**](CrateApiServicesApi.md#linkmonitor) | **POST** /api/v1/services/{service_id}/monitors/{monitor_id} |  |
| [**listServices**](CrateApiServicesApi.md#listservices) | **GET** /api/v1/services |  |
| [**unlinkMonitor**](CrateApiServicesApi.md#unlinkmonitor) | **DELETE** /api/v1/services/{service_id}/monitors/{monitor_id} |  |
| [**updateService**](CrateApiServicesApi.md#updateservice) | **PATCH** /api/v1/services/{service_id} |  |



## createDependency2

> ServiceDependencyRead createDependency2(serviceId, body)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { CreateDependency2Request } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // any | Create dependency request
    body: ...,
  } satisfies CreateDependency2Request;

  try {
    const data = await api.createDependency2(body);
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
| **serviceId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Create dependency request | |

### Return type

[**ServiceDependencyRead**](ServiceDependencyRead.md)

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
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createService

> createService(body)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { CreateServiceRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // any | Create service request
    body: ...,
  } satisfies CreateServiceRequest;

  try {
    const data = await api.createService(body);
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
| **body** | `any` | Create service request | |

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
| **410** | Manual service creation is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteDependency2

> deleteDependency2(serviceId, depId)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { DeleteDependency2Request } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // number
    depId: 56,
  } satisfies DeleteDependency2Request;

  try {
    const data = await api.deleteDependency2(body);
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
| **serviceId** | `number` |  | [Defaults to `undefined`] |
| **depId** | `number` |  | [Defaults to `undefined`] |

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


## deleteService

> deleteService(serviceId)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { DeleteServiceRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // number
    serviceId: 56,
  } satisfies DeleteServiceRequest;

  try {
    const data = await api.deleteService(body);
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
| **serviceId** | `number` |  | [Defaults to `undefined`] |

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
| **410** | Manual service deletion is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getService

> ServiceRead getService(serviceId)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { GetServiceRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // number
    serviceId: 56,
  } satisfies GetServiceRequest;

  try {
    const data = await api.getService(body);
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
| **serviceId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ServiceRead**](ServiceRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get service |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getServiceGraph

> ServiceGraphResponse getServiceGraph()



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { GetServiceGraphRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  try {
    const data = await api.getServiceGraph();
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

[**ServiceGraphResponse**](ServiceGraphResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get service graph |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## linkMonitor

> ServiceMonitorRead linkMonitor(serviceId, monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { LinkMonitorRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // number
    monitorId: 56,
  } satisfies LinkMonitorRequest;

  try {
    const data = await api.linkMonitor(body);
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
| **serviceId** | `number` |  | [Defaults to `undefined`] |
| **monitorId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ServiceMonitorRead**](ServiceMonitorRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Link monitor |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listServices

> Array&lt;ServiceRead&gt; listServices()



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { ListServicesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  try {
    const data = await api.listServices();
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

[**Array&lt;ServiceRead&gt;**](ServiceRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List services |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## unlinkMonitor

> unlinkMonitor(serviceId, monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { UnlinkMonitorRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // number
    monitorId: 56,
  } satisfies UnlinkMonitorRequest;

  try {
    const data = await api.unlinkMonitor(body);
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
| **serviceId** | `number` |  | [Defaults to `undefined`] |
| **monitorId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Unlink monitor |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateService

> updateService(serviceId, body)



### Example

```ts
import {
  Configuration,
  CrateApiServicesApi,
} from '@pulsegrid/sdk';
import type { UpdateServiceRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // any | Update service request
    body: ...,
  } satisfies UpdateServiceRequest;

  try {
    const data = await api.updateService(body);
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
| **serviceId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Update service request | |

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
| **410** | Manual service edits are deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

