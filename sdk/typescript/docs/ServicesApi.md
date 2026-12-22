# ServicesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createDependencyApiV1ServicesServiceIdDependenciesPost**](ServicesApi.md#createdependencyapiv1servicesserviceiddependenciespost) | **POST** /api/v1/services/{service_id}/dependencies | Create Dependency |
| [**createServiceApiV1ServicesPost**](ServicesApi.md#createserviceapiv1servicespost) | **POST** /api/v1/services | Create Service |
| [**deleteDependencyApiV1ServicesServiceIdDependenciesDepIdDelete**](ServicesApi.md#deletedependencyapiv1servicesserviceiddependenciesdepiddelete) | **DELETE** /api/v1/services/{service_id}/dependencies/{dep_id} | Delete Dependency |
| [**deleteServiceApiV1ServicesServiceIdDelete**](ServicesApi.md#deleteserviceapiv1servicesserviceiddelete) | **DELETE** /api/v1/services/{service_id} | Delete Service |
| [**getServiceApiV1ServicesServiceIdGet**](ServicesApi.md#getserviceapiv1servicesserviceidget) | **GET** /api/v1/services/{service_id} | Get Service |
| [**getServiceGraphApiV1ServicesGraphGet**](ServicesApi.md#getservicegraphapiv1servicesgraphget) | **GET** /api/v1/services/graph | Get Service Graph |
| [**linkMonitorApiV1ServicesServiceIdMonitorsMonitorIdPost**](ServicesApi.md#linkmonitorapiv1servicesserviceidmonitorsmonitoridpost) | **POST** /api/v1/services/{service_id}/monitors/{monitor_id} | Link Monitor |
| [**listServicesApiV1ServicesGet**](ServicesApi.md#listservicesapiv1servicesget) | **GET** /api/v1/services | List Services |
| [**unlinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdDelete**](ServicesApi.md#unlinkmonitorapiv1servicesserviceidmonitorsmonitoriddelete) | **DELETE** /api/v1/services/{service_id}/monitors/{monitor_id} | Unlink Monitor |
| [**updateServiceApiV1ServicesServiceIdPatch**](ServicesApi.md#updateserviceapiv1servicesserviceidpatch) | **PATCH** /api/v1/services/{service_id} | Update Service |



## createDependencyApiV1ServicesServiceIdDependenciesPost

> ServiceDependencyRead createDependencyApiV1ServicesServiceIdDependenciesPost(serviceId, serviceDependencyCreateRequest)

Create Dependency

Record that &#x60;&#x60;service_id&#x60;&#x60; depends on &#x60;&#x60;body.depends_on_service_id&#x60;&#x60;.  Self-dependencies and edges that would close a cycle are rejected with 422; duplicate edges with 409.  Concurrent creates are race-safe (#153): both endpoint service rows are locked (ordered by id) for the lifetime of the transaction, so two opposite-edge creates (A→B and B→A) serialize — the second racer\&#39;s cycle probe and the post-flush re-check below run only after the first racer commits, and the cycle is rejected with the documented 422. Duplicate same-edge creates collide on &#x60;&#x60;uq_service_dependencies_pair&#x60;&#x60; (migration 0060) inside a SAVEPOINT and translate to the documented 409 (#150\&#39;s pattern).

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { CreateDependencyApiV1ServicesServiceIdDependenciesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // ServiceDependencyCreateRequest
    serviceDependencyCreateRequest: ...,
  } satisfies CreateDependencyApiV1ServicesServiceIdDependenciesPostRequest;

  try {
    const data = await api.createDependencyApiV1ServicesServiceIdDependenciesPost(body);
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
| **serviceDependencyCreateRequest** | [ServiceDependencyCreateRequest](ServiceDependencyCreateRequest.md) |  | |

### Return type

[**ServiceDependencyRead**](ServiceDependencyRead.md)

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


## createServiceApiV1ServicesPost

> ServiceRead createServiceApiV1ServicesPost(serviceCreateRequest)

Create Service

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { CreateServiceApiV1ServicesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // ServiceCreateRequest
    serviceCreateRequest: ...,
  } satisfies CreateServiceApiV1ServicesPostRequest;

  try {
    const data = await api.createServiceApiV1ServicesPost(body);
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
| **serviceCreateRequest** | [ServiceCreateRequest](ServiceCreateRequest.md) |  | |

### Return type

[**ServiceRead**](ServiceRead.md)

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


## deleteDependencyApiV1ServicesServiceIdDependenciesDepIdDelete

> deleteDependencyApiV1ServicesServiceIdDependenciesDepIdDelete(serviceId, depId)

Delete Dependency

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { DeleteDependencyApiV1ServicesServiceIdDependenciesDepIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // number
    depId: 56,
  } satisfies DeleteDependencyApiV1ServicesServiceIdDependenciesDepIdDeleteRequest;

  try {
    const data = await api.deleteDependencyApiV1ServicesServiceIdDependenciesDepIdDelete(body);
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


## deleteServiceApiV1ServicesServiceIdDelete

> deleteServiceApiV1ServicesServiceIdDelete(serviceId)

Delete Service

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { DeleteServiceApiV1ServicesServiceIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // number
    serviceId: 56,
  } satisfies DeleteServiceApiV1ServicesServiceIdDeleteRequest;

  try {
    const data = await api.deleteServiceApiV1ServicesServiceIdDelete(body);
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


## getServiceApiV1ServicesServiceIdGet

> ServiceRead getServiceApiV1ServicesServiceIdGet(serviceId)

Get Service

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { GetServiceApiV1ServicesServiceIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // number
    serviceId: 56,
  } satisfies GetServiceApiV1ServicesServiceIdGetRequest;

  try {
    const data = await api.getServiceApiV1ServicesServiceIdGet(body);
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


## getServiceGraphApiV1ServicesGraphGet

> ServiceGraphResponse getServiceGraphApiV1ServicesGraphGet()

Get Service Graph

All services with computed health, dependency edges, and impact.  &#x60;&#x60;impacted_services&#x60;&#x60; on a node lists the transitive dependents affected *right now* — non-empty only while the node is down or degraded.

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { GetServiceGraphApiV1ServicesGraphGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  try {
    const data = await api.getServiceGraphApiV1ServicesGraphGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## linkMonitorApiV1ServicesServiceIdMonitorsMonitorIdPost

> ServiceMonitorRead linkMonitorApiV1ServicesServiceIdMonitorsMonitorIdPost(serviceId, monitorId)

Link Monitor

Link one of the org\&#39;s monitors to a service (409 if already on).  Concurrent duplicate links are race-safe (#153): the probe below is check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring #150\&#39;s dependency-create fix) and collides on &#x60;&#x60;uq_service_monitors_pair&#x60;&#x60; (migration 0060) — the loser rolls back only its own insert, re-reads the pair, and returns the same 409 a sequential second link gets, never an unhandled IntegrityError 500 and never a silently committed twin row.

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { LinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // number
    monitorId: 56,
  } satisfies LinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdPostRequest;

  try {
    const data = await api.linkMonitorApiV1ServicesServiceIdMonitorsMonitorIdPost(body);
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


## listServicesApiV1ServicesGet

> Array&lt;ServiceRead&gt; listServicesApiV1ServicesGet()

List Services

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { ListServicesApiV1ServicesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  try {
    const data = await api.listServicesApiV1ServicesGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## unlinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdDelete

> unlinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdDelete(serviceId, monitorId)

Unlink Monitor

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { UnlinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // number
    monitorId: 56,
  } satisfies UnlinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdDeleteRequest;

  try {
    const data = await api.unlinkMonitorApiV1ServicesServiceIdMonitorsMonitorIdDelete(body);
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


## updateServiceApiV1ServicesServiceIdPatch

> ServiceRead updateServiceApiV1ServicesServiceIdPatch(serviceId, servicePatchRequest)

Update Service

### Example

```ts
import {
  Configuration,
  ServicesApi,
} from '@pulsegrid/sdk';
import type { UpdateServiceApiV1ServicesServiceIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ServicesApi(config);

  const body = {
    // number
    serviceId: 56,
    // ServicePatchRequest
    servicePatchRequest: ...,
  } satisfies UpdateServiceApiV1ServicesServiceIdPatchRequest;

  try {
    const data = await api.updateServiceApiV1ServicesServiceIdPatch(body);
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
| **servicePatchRequest** | [ServicePatchRequest](ServicePatchRequest.md) |  | |

### Return type

[**ServiceRead**](ServiceRead.md)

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

