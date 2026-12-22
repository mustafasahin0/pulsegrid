# DashboardsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createDashboardApiV1DashboardsPost**](DashboardsApi.md#createdashboardapiv1dashboardspost) | **POST** /api/v1/dashboards | Create Dashboard |
| [**deleteDashboardApiV1DashboardsDashboardIdDelete**](DashboardsApi.md#deletedashboardapiv1dashboardsdashboardiddelete) | **DELETE** /api/v1/dashboards/{dashboard_id} | Delete Dashboard |
| [**getDashboardApiV1DashboardsDashboardIdGet**](DashboardsApi.md#getdashboardapiv1dashboardsdashboardidget) | **GET** /api/v1/dashboards/{dashboard_id} | Get Dashboard |
| [**getDashboardDataApiV1DashboardsDashboardIdDataGet**](DashboardsApi.md#getdashboarddataapiv1dashboardsdashboardiddataget) | **GET** /api/v1/dashboards/{dashboard_id}/data | Get Dashboard Data |
| [**getPublicDashboardApiV1PublicDashboardsShareTokenGet**](DashboardsApi.md#getpublicdashboardapiv1publicdashboardssharetokenget) | **GET** /api/v1/public/dashboards/{share_token} | Get Public Dashboard |
| [**listDashboardsApiV1DashboardsGet**](DashboardsApi.md#listdashboardsapiv1dashboardsget) | **GET** /api/v1/dashboards | List Dashboards |
| [**updateDashboardApiV1DashboardsDashboardIdPatch**](DashboardsApi.md#updatedashboardapiv1dashboardsdashboardidpatch) | **PATCH** /api/v1/dashboards/{dashboard_id} | Update Dashboard |



## createDashboardApiV1DashboardsPost

> CustomDashboardRead createDashboardApiV1DashboardsPost(customDashboardCreateRequest)

Create Dashboard

### Example

```ts
import {
  Configuration,
  DashboardsApi,
} from '@pulsegrid/sdk';
import type { CreateDashboardApiV1DashboardsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DashboardsApi(config);

  const body = {
    // CustomDashboardCreateRequest
    customDashboardCreateRequest: ...,
  } satisfies CreateDashboardApiV1DashboardsPostRequest;

  try {
    const data = await api.createDashboardApiV1DashboardsPost(body);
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
| **customDashboardCreateRequest** | [CustomDashboardCreateRequest](CustomDashboardCreateRequest.md) |  | |

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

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


## deleteDashboardApiV1DashboardsDashboardIdDelete

> deleteDashboardApiV1DashboardsDashboardIdDelete(dashboardId)

Delete Dashboard

### Example

```ts
import {
  Configuration,
  DashboardsApi,
} from '@pulsegrid/sdk';
import type { DeleteDashboardApiV1DashboardsDashboardIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DashboardsApi(config);

  const body = {
    // number
    dashboardId: 56,
  } satisfies DeleteDashboardApiV1DashboardsDashboardIdDeleteRequest;

  try {
    const data = await api.deleteDashboardApiV1DashboardsDashboardIdDelete(body);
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
| **dashboardId** | `number` |  | [Defaults to `undefined`] |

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


## getDashboardApiV1DashboardsDashboardIdGet

> CustomDashboardRead getDashboardApiV1DashboardsDashboardIdGet(dashboardId)

Get Dashboard

### Example

```ts
import {
  Configuration,
  DashboardsApi,
} from '@pulsegrid/sdk';
import type { GetDashboardApiV1DashboardsDashboardIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DashboardsApi(config);

  const body = {
    // number
    dashboardId: 56,
  } satisfies GetDashboardApiV1DashboardsDashboardIdGetRequest;

  try {
    const data = await api.getDashboardApiV1DashboardsDashboardIdGet(body);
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
| **dashboardId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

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


## getDashboardDataApiV1DashboardsDashboardIdDataGet

> DashboardDataResponse getDashboardDataApiV1DashboardsDashboardIdDataGet(dashboardId)

Get Dashboard Data

### Example

```ts
import {
  Configuration,
  DashboardsApi,
} from '@pulsegrid/sdk';
import type { GetDashboardDataApiV1DashboardsDashboardIdDataGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DashboardsApi(config);

  const body = {
    // number
    dashboardId: 56,
  } satisfies GetDashboardDataApiV1DashboardsDashboardIdDataGetRequest;

  try {
    const data = await api.getDashboardDataApiV1DashboardsDashboardIdDataGet(body);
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
| **dashboardId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**DashboardDataResponse**](DashboardDataResponse.md)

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


## getPublicDashboardApiV1PublicDashboardsShareTokenGet

> PublicDashboardResponse getPublicDashboardApiV1PublicDashboardsShareTokenGet(shareToken)

Get Public Dashboard

### Example

```ts
import {
  Configuration,
  DashboardsApi,
} from '@pulsegrid/sdk';
import type { GetPublicDashboardApiV1PublicDashboardsShareTokenGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new DashboardsApi();

  const body = {
    // string
    shareToken: shareToken_example,
  } satisfies GetPublicDashboardApiV1PublicDashboardsShareTokenGetRequest;

  try {
    const data = await api.getPublicDashboardApiV1PublicDashboardsShareTokenGet(body);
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
| **shareToken** | `string` |  | [Defaults to `undefined`] |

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
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listDashboardsApiV1DashboardsGet

> Array&lt;CustomDashboardRead&gt; listDashboardsApiV1DashboardsGet()

List Dashboards

The org\&#39;s dashboards — member-facing read.  Issue #92: &#x60;&#x60;share_token&#x60;&#x60; is masked for everyone but a human writer role (a write-scoped key\&#39;s synthetic admin membership is masked too).

### Example

```ts
import {
  Configuration,
  DashboardsApi,
} from '@pulsegrid/sdk';
import type { ListDashboardsApiV1DashboardsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DashboardsApi(config);

  try {
    const data = await api.listDashboardsApiV1DashboardsGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateDashboardApiV1DashboardsDashboardIdPatch

> CustomDashboardRead updateDashboardApiV1DashboardsDashboardIdPatch(dashboardId, customDashboardPatchRequest)

Update Dashboard

### Example

```ts
import {
  Configuration,
  DashboardsApi,
} from '@pulsegrid/sdk';
import type { UpdateDashboardApiV1DashboardsDashboardIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DashboardsApi(config);

  const body = {
    // number
    dashboardId: 56,
    // CustomDashboardPatchRequest
    customDashboardPatchRequest: ...,
  } satisfies UpdateDashboardApiV1DashboardsDashboardIdPatchRequest;

  try {
    const data = await api.updateDashboardApiV1DashboardsDashboardIdPatch(body);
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
| **dashboardId** | `number` |  | [Defaults to `undefined`] |
| **customDashboardPatchRequest** | [CustomDashboardPatchRequest](CustomDashboardPatchRequest.md) |  | |

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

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

