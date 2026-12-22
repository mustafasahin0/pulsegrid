# ChaosDrillsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**completeDrillApiV1ChaosDrillsDrillIdCompletePost**](ChaosDrillsApi.md#completedrillapiv1chaosdrillsdrillidcompletepost) | **POST** /api/v1/chaos-drills/{drill_id}/complete | Complete Drill |
| [**createDrillApiV1ChaosDrillsPost**](ChaosDrillsApi.md#createdrillapiv1chaosdrillspost) | **POST** /api/v1/chaos-drills | Create Drill |
| [**deleteDrillApiV1ChaosDrillsDrillIdDelete**](ChaosDrillsApi.md#deletedrillapiv1chaosdrillsdrilliddelete) | **DELETE** /api/v1/chaos-drills/{drill_id} | Delete Drill |
| [**drillSummaryApiV1ChaosDrillsSummaryGet**](ChaosDrillsApi.md#drillsummaryapiv1chaosdrillssummaryget) | **GET** /api/v1/chaos-drills/summary | Drill Summary |
| [**getDrillApiV1ChaosDrillsDrillIdGet**](ChaosDrillsApi.md#getdrillapiv1chaosdrillsdrillidget) | **GET** /api/v1/chaos-drills/{drill_id} | Get Drill |
| [**listDrillsApiV1ChaosDrillsGet**](ChaosDrillsApi.md#listdrillsapiv1chaosdrillsget) | **GET** /api/v1/chaos-drills | List Drills |
| [**startDrillApiV1ChaosDrillsDrillIdStartPost**](ChaosDrillsApi.md#startdrillapiv1chaosdrillsdrillidstartpost) | **POST** /api/v1/chaos-drills/{drill_id}/start | Start Drill |
| [**updateDrillApiV1ChaosDrillsDrillIdPatch**](ChaosDrillsApi.md#updatedrillapiv1chaosdrillsdrillidpatch) | **PATCH** /api/v1/chaos-drills/{drill_id} | Update Drill |



## completeDrillApiV1ChaosDrillsDrillIdCompletePost

> ChaosDrillRead completeDrillApiV1ChaosDrillsDrillIdCompletePost(drillId, chaosDrillCompleteRequest)

Complete Drill

Record the verdict: &#x60;&#x60;running&#x60;&#x60; → &#x60;&#x60;completed&#x60;&#x60;, stamp &#x60;&#x60;ended_at&#x60;&#x60; and persist &#x60;&#x60;passed&#x60;&#x60; / &#x60;&#x60;outcome_notes&#x60;&#x60;.  409 when the drill is not &#x60;&#x60;running&#x60;&#x60; — completing a planned drill would skip the exercise, and completing twice would rewrite the verdict of a closed drill. The transition is an atomic conditional update (the status guard rides in the UPDATE\&#39;s WHERE, re-checked at write time), so two concurrent completes cannot both win: the loser 409s and the first verdict stands.

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { CompleteDrillApiV1ChaosDrillsDrillIdCompletePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
    // ChaosDrillCompleteRequest
    chaosDrillCompleteRequest: ...,
  } satisfies CompleteDrillApiV1ChaosDrillsDrillIdCompletePostRequest;

  try {
    const data = await api.completeDrillApiV1ChaosDrillsDrillIdCompletePost(body);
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
| **chaosDrillCompleteRequest** | [ChaosDrillCompleteRequest](ChaosDrillCompleteRequest.md) |  | |

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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


## createDrillApiV1ChaosDrillsPost

> ChaosDrillRead createDrillApiV1ChaosDrillsPost(chaosDrillCreateRequest)

Create Drill

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { CreateDrillApiV1ChaosDrillsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  const body = {
    // ChaosDrillCreateRequest
    chaosDrillCreateRequest: ...,
  } satisfies CreateDrillApiV1ChaosDrillsPostRequest;

  try {
    const data = await api.createDrillApiV1ChaosDrillsPost(body);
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
| **chaosDrillCreateRequest** | [ChaosDrillCreateRequest](ChaosDrillCreateRequest.md) |  | |

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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


## deleteDrillApiV1ChaosDrillsDrillIdDelete

> deleteDrillApiV1ChaosDrillsDrillIdDelete(drillId)

Delete Drill

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { DeleteDrillApiV1ChaosDrillsDrillIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
  } satisfies DeleteDrillApiV1ChaosDrillsDrillIdDeleteRequest;

  try {
    const data = await api.deleteDrillApiV1ChaosDrillsDrillIdDelete(body);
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


## drillSummaryApiV1ChaosDrillsSummaryGet

> ChaosDrillSummary drillSummaryApiV1ChaosDrillsSummaryGet()

Drill Summary

Total drills, counts by status, and the pass rate over completed drills (percent, one decimal; &#x60;&#x60;None&#x60;&#x60; when nothing completed yet).

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { DrillSummaryApiV1ChaosDrillsSummaryGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  try {
    const data = await api.drillSummaryApiV1ChaosDrillsSummaryGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getDrillApiV1ChaosDrillsDrillIdGet

> ChaosDrillRead getDrillApiV1ChaosDrillsDrillIdGet(drillId)

Get Drill

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { GetDrillApiV1ChaosDrillsDrillIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
  } satisfies GetDrillApiV1ChaosDrillsDrillIdGetRequest;

  try {
    const data = await api.getDrillApiV1ChaosDrillsDrillIdGet(body);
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

[**ChaosDrillRead**](ChaosDrillRead.md)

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


## listDrillsApiV1ChaosDrillsGet

> Array&lt;ChaosDrillRead&gt; listDrillsApiV1ChaosDrillsGet(status)

List Drills

The drill board — newest first, optionally filtered by status.

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { ListDrillsApiV1ChaosDrillsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  const body = {
    // string (optional)
    status: status_example,
  } satisfies ListDrillsApiV1ChaosDrillsGetRequest;

  try {
    const data = await api.listDrillsApiV1ChaosDrillsGet(body);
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
| **status** | `string` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;ChaosDrillRead&gt;**](ChaosDrillRead.md)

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


## startDrillApiV1ChaosDrillsDrillIdStartPost

> ChaosDrillRead startDrillApiV1ChaosDrillsDrillIdStartPost(drillId)

Start Drill

Begin the exercise: &#x60;&#x60;planned&#x60;&#x60; → &#x60;&#x60;running&#x60;&#x60;, stamp &#x60;&#x60;started_at&#x60;&#x60;.  409 when the drill is not &#x60;&#x60;planned&#x60;&#x60; — re-starting a running drill would clobber its start stamp, and a completed drill is over. The transition is an atomic conditional update (the status guard rides in the UPDATE\&#39;s WHERE, re-checked at write time), so two concurrent starts cannot both win: the loser 409s instead of re-stamping.

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { StartDrillApiV1ChaosDrillsDrillIdStartPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
  } satisfies StartDrillApiV1ChaosDrillsDrillIdStartPostRequest;

  try {
    const data = await api.startDrillApiV1ChaosDrillsDrillIdStartPost(body);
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

[**ChaosDrillRead**](ChaosDrillRead.md)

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


## updateDrillApiV1ChaosDrillsDrillIdPatch

> ChaosDrillRead updateDrillApiV1ChaosDrillsDrillIdPatch(drillId, chaosDrillPatchRequest)

Update Drill

### Example

```ts
import {
  Configuration,
  ChaosDrillsApi,
} from '@pulsegrid/sdk';
import type { UpdateDrillApiV1ChaosDrillsDrillIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ChaosDrillsApi(config);

  const body = {
    // number
    drillId: 56,
    // ChaosDrillPatchRequest
    chaosDrillPatchRequest: ...,
  } satisfies UpdateDrillApiV1ChaosDrillsDrillIdPatchRequest;

  try {
    const data = await api.updateDrillApiV1ChaosDrillsDrillIdPatch(body);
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
| **chaosDrillPatchRequest** | [ChaosDrillPatchRequest](ChaosDrillPatchRequest.md) |  | |

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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

