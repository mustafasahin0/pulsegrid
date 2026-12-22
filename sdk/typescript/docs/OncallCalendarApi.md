# OncallCalendarApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**mintCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenPost**](OncallCalendarApi.md#mintcalendartokenapiv1oncallschedulesscheduleidcalendartokenpost) | **POST** /api/v1/oncall/schedules/{schedule_id}/calendar-token | Mint Calendar Token |
| [**revokeCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenDelete**](OncallCalendarApi.md#revokecalendartokenapiv1oncallschedulesscheduleidcalendartokendelete) | **DELETE** /api/v1/oncall/schedules/{schedule_id}/calendar-token | Revoke Calendar Token |



## mintCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenPost

> OnCallCalendarTokenRead mintCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenPost(scheduleId)

Mint Calendar Token

Mint-or-return the schedule\&#39;s public feed token (owner/admin).  Stable across calls until revoked — minting again after a mint returns the same token; rotation is DELETE (revoke) + POST (mint). Issue #182: every call appends exactly one audit row — &#x60;&#x60;create&#x60;&#x60; on the first mint, &#x60;&#x60;reveal&#x60;&#x60; on a re-return, which hands the live bearer token back to the caller just the same. The token is never written to the audit log.

### Example

```ts
import {
  Configuration,
  OncallCalendarApi,
} from '@pulsegrid/sdk';
import type { MintCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallCalendarApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies MintCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenPostRequest;

  try {
    const data = await api.mintCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenPost(body);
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

[**OnCallCalendarTokenRead**](OnCallCalendarTokenRead.md)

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


## revokeCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenDelete

> revokeCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenDelete(scheduleId)

Revoke Calendar Token

Revoke the schedule\&#39;s feed token (owner/admin; idempotent).

### Example

```ts
import {
  Configuration,
  OncallCalendarApi,
} from '@pulsegrid/sdk';
import type { RevokeCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OncallCalendarApi(config);

  const body = {
    // number
    scheduleId: 56,
  } satisfies RevokeCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenDeleteRequest;

  try {
    const data = await api.revokeCalendarTokenApiV1OncallSchedulesScheduleIdCalendarTokenDelete(body);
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

