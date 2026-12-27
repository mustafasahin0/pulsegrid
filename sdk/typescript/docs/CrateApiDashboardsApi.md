# CrateApiDashboardsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createDashboard**](CrateApiDashboardsApi.md#createdashboard) | **POST** /api/v1/dashboards |  |
| [**deleteDashboard**](CrateApiDashboardsApi.md#deletedashboard) | **DELETE** /api/v1/dashboards/{dashboard_id} |  |
| [**getDashboard**](CrateApiDashboardsApi.md#getdashboard) | **GET** /api/v1/dashboards/{dashboard_id} |  |
| [**getDashboardData**](CrateApiDashboardsApi.md#getdashboarddata) | **GET** /api/v1/dashboards/{dashboard_id}/data |  |
| [**getPublicDashboard**](CrateApiDashboardsApi.md#getpublicdashboard) | **GET** /api/v1/public/dashboards/{share_token} |  |
| [**listDashboards**](CrateApiDashboardsApi.md#listdashboards) | **GET** /api/v1/dashboards |  |
| [**updateDashboard**](CrateApiDashboardsApi.md#updatedashboard) | **PATCH** /api/v1/dashboards/{dashboard_id} |  |



## createDashboard

> CustomDashboardRead createDashboard(body)



### Example

```ts
import {
  Configuration,
  CrateApiDashboardsApi,
} from '@pulsegrid/sdk';
import type { CreateDashboardRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiDashboardsApi();

  const body = {
    // any | CustomDashboardCreateRequest
    body: ...,
  } satisfies CreateDashboardRequest;

  try {
    const data = await api.createDashboard(body);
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
| **body** | `any` | CustomDashboardCreateRequest | |

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created dashboard |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteDashboard

> deleteDashboard(dashboardId)



### Example

```ts
import {
  Configuration,
  CrateApiDashboardsApi,
} from '@pulsegrid/sdk';
import type { DeleteDashboardRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiDashboardsApi();

  const body = {
    // number | Dashboard id
    dashboardId: 56,
  } satisfies DeleteDashboardRequest;

  try {
    const data = await api.deleteDashboard(body);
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
| **dashboardId** | `number` | Dashboard id | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Deleted |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getDashboard

> CustomDashboardRead getDashboard(dashboardId)



### Example

```ts
import {
  Configuration,
  CrateApiDashboardsApi,
} from '@pulsegrid/sdk';
import type { GetDashboardRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiDashboardsApi();

  const body = {
    // number | Dashboard id
    dashboardId: 56,
  } satisfies GetDashboardRequest;

  try {
    const data = await api.getDashboard(body);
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
| **dashboardId** | `number` | Dashboard id | [Defaults to `undefined`] |

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Dashboard |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getDashboardData

> DashboardDataResponse getDashboardData(dashboardId)



### Example

```ts
import {
  Configuration,
  CrateApiDashboardsApi,
} from '@pulsegrid/sdk';
import type { GetDashboardDataRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiDashboardsApi();

  const body = {
    // number | Dashboard id
    dashboardId: 56,
  } satisfies GetDashboardDataRequest;

  try {
    const data = await api.getDashboardData(body);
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
| **dashboardId** | `number` | Dashboard id | [Defaults to `undefined`] |

### Return type

[**DashboardDataResponse**](DashboardDataResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Computed widget data |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getPublicDashboard

> PublicDashboardResponse getPublicDashboard(shareToken)



### Example

```ts
import {
  Configuration,
  CrateApiDashboardsApi,
} from '@pulsegrid/sdk';
import type { GetPublicDashboardRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiDashboardsApi();

  const body = {
    // string | Public share token
    shareToken: shareToken_example,
  } satisfies GetPublicDashboardRequest;

  try {
    const data = await api.getPublicDashboard(body);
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
| **shareToken** | `string` | Public share token | [Defaults to `undefined`] |

### Return type

[**PublicDashboardResponse**](PublicDashboardResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Public dashboard view |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listDashboards

> Array&lt;CustomDashboardRead&gt; listDashboards()



### Example

```ts
import {
  Configuration,
  CrateApiDashboardsApi,
} from '@pulsegrid/sdk';
import type { ListDashboardsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiDashboardsApi();

  try {
    const data = await api.listDashboards();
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

[**Array&lt;CustomDashboardRead&gt;**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Org dashboards |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateDashboard

> CustomDashboardRead updateDashboard(dashboardId, body)



### Example

```ts
import {
  Configuration,
  CrateApiDashboardsApi,
} from '@pulsegrid/sdk';
import type { UpdateDashboardRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiDashboardsApi();

  const body = {
    // number | Dashboard id
    dashboardId: 56,
    // any | CustomDashboardPatchRequest
    body: ...,
  } satisfies UpdateDashboardRequest;

  try {
    const data = await api.updateDashboard(body);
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
| **dashboardId** | `number` | Dashboard id | [Defaults to `undefined`] |
| **body** | `any` | CustomDashboardPatchRequest | |

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated dashboard |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

