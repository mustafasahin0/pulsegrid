# OncallApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createOverrideApiV1OncallSchedulesScheduleIdOverridesPost**](OncallApi.md#createoverrideapiv1oncallschedulesscheduleidoverridespost) | **POST** /api/v1/oncall-schedules/{schedule_id}/overrides | Create Override |
| [**createScheduleApiV1OncallSchedulesPost**](OncallApi.md#createscheduleapiv1oncallschedulespost) | **POST** /api/v1/oncall-schedules | Create Schedule |
| [**deleteOverrideApiV1OncallSchedulesScheduleIdOverridesOverrideIdDelete**](OncallApi.md#deleteoverrideapiv1oncallschedulesscheduleidoverridesoverrideiddelete) | **DELETE** /api/v1/oncall-schedules/{schedule_id}/overrides/{override_id} | Delete Override |
| [**deleteScheduleApiV1OncallSchedulesScheduleIdDelete**](OncallApi.md#deletescheduleapiv1oncallschedulesscheduleiddelete) | **DELETE** /api/v1/oncall-schedules/{schedule_id} | Delete Schedule |
| [**getCurrentApiV1OncallSchedulesScheduleIdCurrentGet**](OncallApi.md#getcurrentapiv1oncallschedulesscheduleidcurrentget) | **GET** /api/v1/oncall-schedules/{schedule_id}/current | Get Current |
| [**listOverridesApiV1OncallSchedulesScheduleIdOverridesGet**](OncallApi.md#listoverridesapiv1oncallschedulesscheduleidoverridesget) | **GET** /api/v1/oncall-schedules/{schedule_id}/overrides | List Overrides |
| [**listSchedulesApiV1OncallSchedulesGet**](OncallApi.md#listschedulesapiv1oncallschedulesget) | **GET** /api/v1/oncall-schedules | List Schedules |
| [**updateScheduleApiV1OncallSchedulesScheduleIdPatch**](OncallApi.md#updatescheduleapiv1oncallschedulesscheduleidpatch) | **PATCH** /api/v1/oncall-schedules/{schedule_id} | Update Schedule |



## createOverrideApiV1OncallSchedulesScheduleIdOverridesPost

> OnCallOverrideRead createOverrideApiV1OncallSchedulesScheduleIdOverridesPost(scheduleId, onCallOverrideCreateRequest)

Create Override

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { CreateOverrideApiV1OncallSchedulesScheduleIdOverridesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  const body = {
    // number
    scheduleId: 56,
    // OnCallOverrideCreateRequest
    onCallOverrideCreateRequest: ...,
  } satisfies CreateOverrideApiV1OncallSchedulesScheduleIdOverridesPostRequest;

  try {
    const data = await api.createOverrideApiV1OncallSchedulesScheduleIdOverridesPost(body);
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
| **scheduleId** | `number` |  | [Defaults to `undefined`] |
| **onCallOverrideCreateRequest** | [OnCallOverrideCreateRequest](OnCallOverrideCreateRequest.md) |  | |

### Return type

[**OnCallOverrideRead**](OnCallOverrideRead.md)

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


## createScheduleApiV1OncallSchedulesPost

> OnCallScheduleRead createScheduleApiV1OncallSchedulesPost(onCallScheduleCreateRequest)

Create Schedule

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { CreateScheduleApiV1OncallSchedulesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  const body = {
    // OnCallScheduleCreateRequest
    onCallScheduleCreateRequest: ...,
  } satisfies CreateScheduleApiV1OncallSchedulesPostRequest;

  try {
    const data = await api.createScheduleApiV1OncallSchedulesPost(body);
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
| **onCallScheduleCreateRequest** | [OnCallScheduleCreateRequest](OnCallScheduleCreateRequest.md) |  | |

### Return type

[**OnCallScheduleRead**](OnCallScheduleRead.md)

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


## deleteOverrideApiV1OncallSchedulesScheduleIdOverridesOverrideIdDelete

> deleteOverrideApiV1OncallSchedulesScheduleIdOverridesOverrideIdDelete(scheduleId, overrideId)

Delete Override

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { DeleteOverrideApiV1OncallSchedulesScheduleIdOverridesOverrideIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  const body = {
    // number
    scheduleId: 56,
    // number
    overrideId: 56,
  } satisfies DeleteOverrideApiV1OncallSchedulesScheduleIdOverridesOverrideIdDeleteRequest;

  try {
    const data = await api.deleteOverrideApiV1OncallSchedulesScheduleIdOverridesOverrideIdDelete(body);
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
| **scheduleId** | `number` |  | [Defaults to `undefined`] |
| **overrideId** | `number` |  | [Defaults to `undefined`] |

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


## deleteScheduleApiV1OncallSchedulesScheduleIdDelete

> deleteScheduleApiV1OncallSchedulesScheduleIdDelete(scheduleId)

Delete Schedule

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { DeleteScheduleApiV1OncallSchedulesScheduleIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies DeleteScheduleApiV1OncallSchedulesScheduleIdDeleteRequest;

  try {
    const data = await api.deleteScheduleApiV1OncallSchedulesScheduleIdDelete(body);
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
| **scheduleId** | `number` |  | [Defaults to `undefined`] |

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


## getCurrentApiV1OncallSchedulesScheduleIdCurrentGet

> OnCallCurrent getCurrentApiV1OncallSchedulesScheduleIdCurrentGet(scheduleId)

Get Current

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { GetCurrentApiV1OncallSchedulesScheduleIdCurrentGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies GetCurrentApiV1OncallSchedulesScheduleIdCurrentGetRequest;

  try {
    const data = await api.getCurrentApiV1OncallSchedulesScheduleIdCurrentGet(body);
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
| **scheduleId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**OnCallCurrent**](OnCallCurrent.md)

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


## listOverridesApiV1OncallSchedulesScheduleIdOverridesGet

> Array&lt;OnCallOverrideRead&gt; listOverridesApiV1OncallSchedulesScheduleIdOverridesGet(scheduleId)

List Overrides

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { ListOverridesApiV1OncallSchedulesScheduleIdOverridesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies ListOverridesApiV1OncallSchedulesScheduleIdOverridesGetRequest;

  try {
    const data = await api.listOverridesApiV1OncallSchedulesScheduleIdOverridesGet(body);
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
| **scheduleId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;OnCallOverrideRead&gt;**](OnCallOverrideRead.md)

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


## listSchedulesApiV1OncallSchedulesGet

> Array&lt;OnCallScheduleRead&gt; listSchedulesApiV1OncallSchedulesGet()

List Schedules

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { ListSchedulesApiV1OncallSchedulesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  try {
    const data = await api.listSchedulesApiV1OncallSchedulesGet();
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

[**Array&lt;OnCallScheduleRead&gt;**](OnCallScheduleRead.md)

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


## updateScheduleApiV1OncallSchedulesScheduleIdPatch

> OnCallScheduleRead updateScheduleApiV1OncallSchedulesScheduleIdPatch(scheduleId, onCallSchedulePatchRequest)

Update Schedule

### Example

```ts
import {
  Configuration,
  OncallApi,
} from '@pulsegrid/sdk';
import type { UpdateScheduleApiV1OncallSchedulesScheduleIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallApi(config);

  const body = {
    // number
    scheduleId: 56,
    // OnCallSchedulePatchRequest
    onCallSchedulePatchRequest: ...,
  } satisfies UpdateScheduleApiV1OncallSchedulesScheduleIdPatchRequest;

  try {
    const data = await api.updateScheduleApiV1OncallSchedulesScheduleIdPatch(body);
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
| **scheduleId** | `number` |  | [Defaults to `undefined`] |
| **onCallSchedulePatchRequest** | [OnCallSchedulePatchRequest](OnCallSchedulePatchRequest.md) |  | |

### Return type

[**OnCallScheduleRead**](OnCallScheduleRead.md)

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

