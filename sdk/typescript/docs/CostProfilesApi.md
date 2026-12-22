# CostProfilesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createCostProfileApiV1CostProfilesPost**](CostProfilesApi.md#createcostprofileapiv1costprofilespost) | **POST** /api/v1/cost-profiles | Create Cost Profile |
| [**deleteCostProfileApiV1CostProfilesProfileIdDelete**](CostProfilesApi.md#deletecostprofileapiv1costprofilesprofileiddelete) | **DELETE** /api/v1/cost-profiles/{profile_id} | Delete Cost Profile |
| [**downtimeImpactApiV1CostProfilesImpactGet**](CostProfilesApi.md#downtimeimpactapiv1costprofilesimpactget) | **GET** /api/v1/cost-profiles/impact | Downtime Impact |
| [**getCostProfileApiV1CostProfilesProfileIdGet**](CostProfilesApi.md#getcostprofileapiv1costprofilesprofileidget) | **GET** /api/v1/cost-profiles/{profile_id} | Get Cost Profile |
| [**listCostProfilesApiV1CostProfilesGet**](CostProfilesApi.md#listcostprofilesapiv1costprofilesget) | **GET** /api/v1/cost-profiles | List Cost Profiles |
| [**updateCostProfileApiV1CostProfilesProfileIdPatch**](CostProfilesApi.md#updatecostprofileapiv1costprofilesprofileidpatch) | **PATCH** /api/v1/cost-profiles/{profile_id} | Update Cost Profile |



## createCostProfileApiV1CostProfilesPost

> ServiceCostProfileRead createCostProfileApiV1CostProfilesPost(serviceCostProfileCreateRequest)

Create Cost Profile

### Example

```ts
import {
  Configuration,
  CostProfilesApi,
} from '@pulsegrid/sdk';
import type { CreateCostProfileApiV1CostProfilesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CostProfilesApi(config);

  const body = {
    // ServiceCostProfileCreateRequest
    serviceCostProfileCreateRequest: ...,
  } satisfies CreateCostProfileApiV1CostProfilesPostRequest;

  try {
    const data = await api.createCostProfileApiV1CostProfilesPost(body);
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
| **serviceCostProfileCreateRequest** | [ServiceCostProfileCreateRequest](ServiceCostProfileCreateRequest.md) |  | |

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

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


## deleteCostProfileApiV1CostProfilesProfileIdDelete

> deleteCostProfileApiV1CostProfilesProfileIdDelete(profileId)

Delete Cost Profile

### Example

```ts
import {
  Configuration,
  CostProfilesApi,
} from '@pulsegrid/sdk';
import type { DeleteCostProfileApiV1CostProfilesProfileIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CostProfilesApi(config);

  const body = {
    // number
    profileId: 56,
  } satisfies DeleteCostProfileApiV1CostProfilesProfileIdDeleteRequest;

  try {
    const data = await api.deleteCostProfileApiV1CostProfilesProfileIdDelete(body);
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
| **profileId** | `number` |  | [Defaults to `undefined`] |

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


## downtimeImpactApiV1CostProfilesImpactGet

> DowntimeImpactReport downtimeImpactApiV1CostProfilesImpactGet(days)

Downtime Impact

Estimated downtime cost for incidents started in the last &#x60;&#x60;days&#x60;&#x60;.  Open incidents accrue up to *now*; resolved ones stop at &#x60;&#x60;resolved_at&#x60;&#x60;. USD comes from the matched profile (see the module docstring); incidents with no matching profile count toward the minutes but add $0. &#x60;&#x60;by_severity&#x60;&#x60; always contains the three severity rows (zeros included), critical first.

### Example

```ts
import {
  Configuration,
  CostProfilesApi,
} from '@pulsegrid/sdk';
import type { DowntimeImpactApiV1CostProfilesImpactGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CostProfilesApi(config);

  const body = {
    // number (optional)
    days: 56,
  } satisfies DowntimeImpactApiV1CostProfilesImpactGetRequest;

  try {
    const data = await api.downtimeImpactApiV1CostProfilesImpactGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `30`] |

### Return type

[**DowntimeImpactReport**](DowntimeImpactReport.md)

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


## getCostProfileApiV1CostProfilesProfileIdGet

> ServiceCostProfileRead getCostProfileApiV1CostProfilesProfileIdGet(profileId)

Get Cost Profile

### Example

```ts
import {
  Configuration,
  CostProfilesApi,
} from '@pulsegrid/sdk';
import type { GetCostProfileApiV1CostProfilesProfileIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CostProfilesApi(config);

  const body = {
    // number
    profileId: 56,
  } satisfies GetCostProfileApiV1CostProfilesProfileIdGetRequest;

  try {
    const data = await api.getCostProfileApiV1CostProfilesProfileIdGet(body);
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
| **profileId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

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


## listCostProfilesApiV1CostProfilesGet

> Array&lt;ServiceCostProfileRead&gt; listCostProfilesApiV1CostProfilesGet()

List Cost Profiles

The org\&#39;s cost profiles — alphabetical by name.

### Example

```ts
import {
  Configuration,
  CostProfilesApi,
} from '@pulsegrid/sdk';
import type { ListCostProfilesApiV1CostProfilesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CostProfilesApi(config);

  try {
    const data = await api.listCostProfilesApiV1CostProfilesGet();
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

[**Array&lt;ServiceCostProfileRead&gt;**](ServiceCostProfileRead.md)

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


## updateCostProfileApiV1CostProfilesProfileIdPatch

> ServiceCostProfileRead updateCostProfileApiV1CostProfilesProfileIdPatch(profileId, serviceCostProfilePatchRequest)

Update Cost Profile

### Example

```ts
import {
  Configuration,
  CostProfilesApi,
} from '@pulsegrid/sdk';
import type { UpdateCostProfileApiV1CostProfilesProfileIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CostProfilesApi(config);

  const body = {
    // number
    profileId: 56,
    // ServiceCostProfilePatchRequest
    serviceCostProfilePatchRequest: ...,
  } satisfies UpdateCostProfileApiV1CostProfilesProfileIdPatchRequest;

  try {
    const data = await api.updateCostProfileApiV1CostProfilesProfileIdPatch(body);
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
| **profileId** | `number` |  | [Defaults to `undefined`] |
| **serviceCostProfilePatchRequest** | [ServiceCostProfilePatchRequest](ServiceCostProfilePatchRequest.md) |  | |

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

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

