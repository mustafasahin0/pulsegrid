# CrateApiCostProfilesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createCostProfile**](CrateApiCostProfilesApi.md#createcostprofile) | **POST** /api/v1/cost-profiles |  |
| [**deleteCostProfile**](CrateApiCostProfilesApi.md#deletecostprofile) | **DELETE** /api/v1/cost-profiles/{profile_id} |  |
| [**downtimeImpact**](CrateApiCostProfilesApi.md#downtimeimpact) | **GET** /api/v1/cost-profiles/impact |  |
| [**getCostProfile**](CrateApiCostProfilesApi.md#getcostprofile) | **GET** /api/v1/cost-profiles/{profile_id} |  |
| [**listCostProfiles**](CrateApiCostProfilesApi.md#listcostprofiles) | **GET** /api/v1/cost-profiles |  |
| [**updateCostProfile**](CrateApiCostProfilesApi.md#updatecostprofile) | **PATCH** /api/v1/cost-profiles/{profile_id} |  |



## createCostProfile

> ServiceCostProfileRead createCostProfile(body)



### Example

```ts
import {
  Configuration,
  CrateApiCostProfilesApi,
} from '@pulsegrid/sdk';
import type { CreateCostProfileRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCostProfilesApi(config);

  const body = {
    // any | ServiceCostProfileCreateRequest
    body: ...,
  } satisfies CreateCostProfileRequest;

  try {
    const data = await api.createCostProfile(body);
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
| **body** | `any` | ServiceCostProfileCreateRequest | |

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Service not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteCostProfile

> deleteCostProfile(profileId)



### Example

```ts
import {
  Configuration,
  CrateApiCostProfilesApi,
} from '@pulsegrid/sdk';
import type { DeleteCostProfileRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCostProfilesApi(config);

  const body = {
    // number | Cost profile id
    profileId: 56,
  } satisfies DeleteCostProfileRequest;

  try {
    const data = await api.deleteCostProfile(body);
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
| **profileId** | `number` | Cost profile id | [Defaults to `undefined`] |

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
| **403** | Requires role: owner, admin |  -  |
| **404** | Cost profile not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## downtimeImpact

> DowntimeImpactReport downtimeImpact(days)



### Example

```ts
import {
  Configuration,
  CrateApiCostProfilesApi,
} from '@pulsegrid/sdk';
import type { DowntimeImpactRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCostProfilesApi(config);

  const body = {
    // number | Window in days (1-365, default 30) (optional)
    days: 789,
  } satisfies DowntimeImpactRequest;

  try {
    const data = await api.downtimeImpact(body);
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
| **days** | `number` | Window in days (1-365, default 30) | [Optional] [Defaults to `undefined`] |

### Return type

[**DowntimeImpactReport**](DowntimeImpactReport.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Downtime impact report |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCostProfile

> ServiceCostProfileRead getCostProfile(profileId)



### Example

```ts
import {
  Configuration,
  CrateApiCostProfilesApi,
} from '@pulsegrid/sdk';
import type { GetCostProfileRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCostProfilesApi(config);

  const body = {
    // number | Cost profile id
    profileId: 56,
  } satisfies GetCostProfileRequest;

  try {
    const data = await api.getCostProfile(body);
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
| **profileId** | `number` | Cost profile id | [Defaults to `undefined`] |

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Cost profile |  -  |
| **404** | Cost profile not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listCostProfiles

> Array&lt;ServiceCostProfileRead&gt; listCostProfiles()



### Example

```ts
import {
  Configuration,
  CrateApiCostProfilesApi,
} from '@pulsegrid/sdk';
import type { ListCostProfilesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCostProfilesApi(config);

  try {
    const data = await api.listCostProfiles();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Cost profiles |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateCostProfile

> ServiceCostProfileRead updateCostProfile(profileId, body)



### Example

```ts
import {
  Configuration,
  CrateApiCostProfilesApi,
} from '@pulsegrid/sdk';
import type { UpdateCostProfileRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCostProfilesApi(config);

  const body = {
    // number | Cost profile id
    profileId: 56,
    // any | ServiceCostProfilePatchRequest
    body: ...,
  } satisfies UpdateCostProfileRequest;

  try {
    const data = await api.updateCostProfile(body);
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
| **profileId** | `number` | Cost profile id | [Defaults to `undefined`] |
| **body** | `any` | ServiceCostProfilePatchRequest | |

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Cost profile or service not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

