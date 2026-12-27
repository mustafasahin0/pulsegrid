# CrateApiOncallApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createOverride**](CrateApiOncallApi.md#createoverride) | **POST** /api/v1/oncall-schedules/{schedule_id}/overrides |  |
| [**createSchedule**](CrateApiOncallApi.md#createschedule) | **POST** /api/v1/oncall-schedules |  |
| [**deleteOverride**](CrateApiOncallApi.md#deleteoverride) | **DELETE** /api/v1/oncall-schedules/{schedule_id}/overrides/{override_id} |  |
| [**deleteSchedule**](CrateApiOncallApi.md#deleteschedule) | **DELETE** /api/v1/oncall-schedules/{schedule_id} |  |
| [**getCurrent**](CrateApiOncallApi.md#getcurrent) | **GET** /api/v1/oncall-schedules/{schedule_id}/current |  |
| [**listOverrides**](CrateApiOncallApi.md#listoverrides) | **GET** /api/v1/oncall-schedules/{schedule_id}/overrides |  |
| [**listSchedules**](CrateApiOncallApi.md#listschedules) | **GET** /api/v1/oncall-schedules |  |
| [**mintCalendarToken**](CrateApiOncallApi.md#mintcalendartoken) | **POST** /api/v1/oncall/schedules/{schedule_id}/calendar-token |  |
| [**publicOncallCalendar**](CrateApiOncallApi.md#publiconcallcalendar) | **GET** /api/v1/oncall/calendar/{token} |  |
| [**revokeCalendarToken**](CrateApiOncallApi.md#revokecalendartoken) | **DELETE** /api/v1/oncall/schedules/{schedule_id}/calendar-token |  |
| [**updateSchedule**](CrateApiOncallApi.md#updateschedule) | **PATCH** /api/v1/oncall-schedules/{schedule_id} |  |



## createOverride

> createOverride(scheduleId, body)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { CreateOverrideRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
    // any | Create override request
    body: ...,
  } satisfies CreateOverrideRequest;

  try {
    const data = await api.createOverride(body);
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
| **body** | `any` | Create override request | |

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
| **200** | Create override |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createSchedule

> createSchedule(body)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { CreateScheduleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // any | Create schedule request
    body: ...,
  } satisfies CreateScheduleRequest;

  try {
    const data = await api.createSchedule(body);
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
| **body** | `any` | Create schedule request | |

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
| **200** | Create schedule |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteOverride

> deleteOverride(scheduleId, overrideId)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { DeleteOverrideRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
    // number
    overrideId: 56,
  } satisfies DeleteOverrideRequest;

  try {
    const data = await api.deleteOverride(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Delete override |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteSchedule

> deleteSchedule(scheduleId)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { DeleteScheduleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies DeleteScheduleRequest;

  try {
    const data = await api.deleteSchedule(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Delete schedule |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCurrent

> any getCurrent(scheduleId)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { GetCurrentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies GetCurrentRequest;

  try {
    const data = await api.getCurrent(body);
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get current |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listOverrides

> any listOverrides(scheduleId)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { ListOverridesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies ListOverridesRequest;

  try {
    const data = await api.listOverrides(body);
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List overrides |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listSchedules

> any listSchedules()



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { ListSchedulesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  try {
    const data = await api.listSchedules();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List schedules |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## mintCalendarToken

> mintCalendarToken(scheduleId)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { MintCalendarTokenRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies MintCalendarTokenRequest;

  try {
    const data = await api.mintCalendarToken(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Mint calendar token |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicOncallCalendar

> publicOncallCalendar(raw, token)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { PublicOncallCalendarRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOncallApi();

  const body = {
    // string
    raw: raw_example,
    // string
    token: token_example,
  } satisfies PublicOncallCalendarRequest;

  try {
    const data = await api.publicOncallCalendar(body);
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
| **raw** | `string` |  | [Defaults to `undefined`] |
| **token** | `string` |  | [Defaults to `undefined`] |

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
| **200** | Public oncall calendar |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## revokeCalendarToken

> revokeCalendarToken(scheduleId)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { RevokeCalendarTokenRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies RevokeCalendarTokenRequest;

  try {
    const data = await api.revokeCalendarToken(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Revoke calendar token |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateSchedule

> updateSchedule(scheduleId, body)



### Example

```ts
import {
  Configuration,
  CrateApiOncallApi,
} from '@pulsegrid/sdk';
import type { UpdateScheduleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOncallApi(config);

  const body = {
    // number
    scheduleId: 56,
    // any | Update schedule request
    body: ...,
  } satisfies UpdateScheduleRequest;

  try {
    const data = await api.updateSchedule(body);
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
| **body** | `any` | Update schedule request | |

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
| **200** | Update schedule |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

