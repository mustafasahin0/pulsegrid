# CrateApiChaosDrillsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**completeDrill**](CrateApiChaosDrillsApi.md#completedrill) | **POST** /api/v1/chaos-drills/{drill_id}/complete |  |
| [**createDrill**](CrateApiChaosDrillsApi.md#createdrill) | **POST** /api/v1/chaos-drills |  |
| [**deleteDrill**](CrateApiChaosDrillsApi.md#deletedrill) | **DELETE** /api/v1/chaos-drills/{drill_id} |  |
| [**drillSummary**](CrateApiChaosDrillsApi.md#drillsummary) | **GET** /api/v1/chaos-drills/summary |  |
| [**getDrill**](CrateApiChaosDrillsApi.md#getdrill) | **GET** /api/v1/chaos-drills/{drill_id} |  |
| [**listDrills**](CrateApiChaosDrillsApi.md#listdrills) | **GET** /api/v1/chaos-drills |  |
| [**startDrill**](CrateApiChaosDrillsApi.md#startdrill) | **POST** /api/v1/chaos-drills/{drill_id}/start |  |
| [**updateDrill**](CrateApiChaosDrillsApi.md#updatedrill) | **PATCH** /api/v1/chaos-drills/{drill_id} |  |



## completeDrill

> ChaosDrillRow completeDrill(drillId, body)



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { CompleteDrillRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
    // any
    body: ...,
  } satisfies CompleteDrillRequest;

  try {
    const data = await api.completeDrill(body);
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
| **drillId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` |  | |

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Completed drill |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Chaos drill not found |  -  |
| **409** | Drill is not running |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createDrill

> ChaosDrillRow createDrill(body)



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { CreateDrillRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  const body = {
    // any
    body: ...,
  } satisfies CreateDrillRequest;

  try {
    const data = await api.createDrill(body);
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
| **body** | `any` |  | |

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created drill |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Service not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteDrill

> deleteDrill(drillId)



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { DeleteDrillRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
  } satisfies DeleteDrillRequest;

  try {
    const data = await api.deleteDrill(body);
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
| **drillId** | `number` |  | [Defaults to `undefined`] |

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
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Chaos drill not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## drillSummary

> ChaosDrillSummary drillSummary()



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { DrillSummaryRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  try {
    const data = await api.drillSummary();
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

[**ChaosDrillSummary**](ChaosDrillSummary.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Drill statistics |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getDrill

> ChaosDrillRow getDrill(drillId)



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { GetDrillRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
  } satisfies GetDrillRequest;

  try {
    const data = await api.getDrill(body);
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
| **drillId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Drill |  -  |
| **401** | Unauthenticated |  -  |
| **404** | Chaos drill not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listDrills

> Array&lt;ChaosDrillRow&gt; listDrills()



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { ListDrillsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  try {
    const data = await api.listDrills();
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

[**Array&lt;ChaosDrillRow&gt;**](ChaosDrillRow.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Drills, newest first |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## startDrill

> ChaosDrillRow startDrill(drillId)



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { StartDrillRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
  } satisfies StartDrillRequest;

  try {
    const data = await api.startDrill(body);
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
| **drillId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Running drill |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Chaos drill not found |  -  |
| **409** | Drill is not planned |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateDrill

> ChaosDrillRow updateDrill(drillId, body)



### Example

```ts
import {
  Configuration,
  CrateApiChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { UpdateDrillRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
    // any
    body: ...,
  } satisfies UpdateDrillRequest;

  try {
    const data = await api.updateDrill(body);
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
| **drillId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` |  | |

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated drill |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

