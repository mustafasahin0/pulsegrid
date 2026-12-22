# AlertChannelsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createAlertChannelApiV1AlertChannelsPost**](AlertChannelsApi.md#createalertchannelapiv1alertchannelspost) | **POST** /api/v1/alert-channels | Create Alert Channel |
| [**deleteAlertChannelApiV1AlertChannelsChannelIdDelete**](AlertChannelsApi.md#deletealertchannelapiv1alertchannelschanneliddelete) | **DELETE** /api/v1/alert-channels/{channel_id} | Delete Alert Channel |
| [**listAlertChannelsApiV1AlertChannelsGet**](AlertChannelsApi.md#listalertchannelsapiv1alertchannelsget) | **GET** /api/v1/alert-channels | List Alert Channels |
| [**listChannelDeliveriesApiV1AlertChannelsChannelIdDeliveriesGet**](AlertChannelsApi.md#listchanneldeliveriesapiv1alertchannelschanneliddeliveriesget) | **GET** /api/v1/alert-channels/{channel_id}/deliveries | List Channel Deliveries |
| [**retryNotificationDeliveryApiV1AlertChannelsDeliveriesDeliveryIdRetryPost**](AlertChannelsApi.md#retrynotificationdeliveryapiv1alertchannelsdeliveriesdeliveryidretrypost) | **POST** /api/v1/alert-channels/deliveries/{delivery_id}/retry | Retry Notification Delivery |
| [**testAlertChannelApiV1AlertChannelsChannelIdTestPost**](AlertChannelsApi.md#testalertchannelapiv1alertchannelschannelidtestpost) | **POST** /api/v1/alert-channels/{channel_id}/test | Test Alert Channel |
| [**updateAlertChannelApiV1AlertChannelsChannelIdPatch**](AlertChannelsApi.md#updatealertchannelapiv1alertchannelschannelidpatch) | **PATCH** /api/v1/alert-channels/{channel_id} | Update Alert Channel |



## createAlertChannelApiV1AlertChannelsPost

> AlertChannelRead createAlertChannelApiV1AlertChannelsPost(alertChannelCreateRequest)

Create Alert Channel

### Example

```ts
import {
  Configuration,
  AlertChannelsApi,
} from '@pulsegrid/sdk';
import type { CreateAlertChannelApiV1AlertChannelsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AlertChannelsApi(config);

  const body = {
    // AlertChannelCreateRequest
    alertChannelCreateRequest: ...,
  } satisfies CreateAlertChannelApiV1AlertChannelsPostRequest;

  try {
    const data = await api.createAlertChannelApiV1AlertChannelsPost(body);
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
| **alertChannelCreateRequest** | [AlertChannelCreateRequest](AlertChannelCreateRequest.md) |  | |

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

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


## deleteAlertChannelApiV1AlertChannelsChannelIdDelete

> deleteAlertChannelApiV1AlertChannelsChannelIdDelete(channelId)

Delete Alert Channel

### Example

```ts
import {
  Configuration,
  AlertChannelsApi,
} from '@pulsegrid/sdk';
import type { DeleteAlertChannelApiV1AlertChannelsChannelIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AlertChannelsApi(config);

  const body = {
    // number
    channelId: 56,
  } satisfies DeleteAlertChannelApiV1AlertChannelsChannelIdDeleteRequest;

  try {
    const data = await api.deleteAlertChannelApiV1AlertChannelsChannelIdDelete(body);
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
| **channelId** | `number` |  | [Defaults to `undefined`] |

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


## listAlertChannelsApiV1AlertChannelsGet

> Array&lt;AlertChannelRead&gt; listAlertChannelsApiV1AlertChannelsGet()

List Alert Channels

### Example

```ts
import {
  Configuration,
  AlertChannelsApi,
} from '@pulsegrid/sdk';
import type { ListAlertChannelsApiV1AlertChannelsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AlertChannelsApi(config);

  try {
    const data = await api.listAlertChannelsApiV1AlertChannelsGet();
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

[**Array&lt;AlertChannelRead&gt;**](AlertChannelRead.md)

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


## listChannelDeliveriesApiV1AlertChannelsChannelIdDeliveriesGet

> Array&lt;NotificationDeliveryRead&gt; listChannelDeliveriesApiV1AlertChannelsChannelIdDeliveriesGet(channelId, limit)

List Channel Deliveries

V14.2 notification ledger for one channel, newest first (any member).

### Example

```ts
import {
  Configuration,
  AlertChannelsApi,
} from '@pulsegrid/sdk';
import type { ListChannelDeliveriesApiV1AlertChannelsChannelIdDeliveriesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AlertChannelsApi(config);

  const body = {
    // number
    channelId: 56,
    // number (optional)
    limit: 56,
  } satisfies ListChannelDeliveriesApiV1AlertChannelsChannelIdDeliveriesGetRequest;

  try {
    const data = await api.listChannelDeliveriesApiV1AlertChannelsChannelIdDeliveriesGet(body);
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
| **channelId** | `number` |  | [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;NotificationDeliveryRead&gt;**](NotificationDeliveryRead.md)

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


## retryNotificationDeliveryApiV1AlertChannelsDeliveriesDeliveryIdRetryPost

> NotificationDeliveryRead retryNotificationDeliveryApiV1AlertChannelsDeliveriesDeliveryIdRetryPost(deliveryId)

Retry Notification Delivery

Manually replay a terminal (&#x60;&#x60;failed&#x60;&#x60;/&#x60;&#x60;dead&#x60;&#x60;) notification (V14.2).  Re-sends the stored sanitized payload as a fresh attempt (&#x60;&#x60;attempt &#x3D; max attempt in group + 1&#x60;&#x60;, same &#x60;&#x60;group_id&#x60;&#x60;; webhook URLs / the Telegram token are re-read from the channel\&#39;s current config). Only terminal rows may be replayed — 409 for &#x60;&#x60;retry_scheduled&#x60;&#x60; (the sweep will fire it) and for already-&#x60;&#x60;delivered&#x60;&#x60; rows; foreign deliveries are 404. Issue #168: a row superseded by a higher attempt in its group is a 409 too — only the group\&#39;s *latest* attempt may be replayed, mirroring the worker sweep\&#39;s superseded guard (:func:&#x60;app.worker.retry_due_notifications&#x60;), so an already-delivered notification is never re-sent through an old &#x60;&#x60;failed&#x60;&#x60; row. When the channel no longer exists, is inactive, or its config became invalid, the replay dead-letters immediately (a fresh &#x60;&#x60;dead&#x60;&#x60; attempt row, no send), mirroring the worker sweep.

### Example

```ts
import {
  Configuration,
  AlertChannelsApi,
} from '@pulsegrid/sdk';
import type { RetryNotificationDeliveryApiV1AlertChannelsDeliveriesDeliveryIdRetryPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AlertChannelsApi(config);

  const body = {
    // number
    deliveryId: 56,
  } satisfies RetryNotificationDeliveryApiV1AlertChannelsDeliveriesDeliveryIdRetryPostRequest;

  try {
    const data = await api.retryNotificationDeliveryApiV1AlertChannelsDeliveriesDeliveryIdRetryPost(body);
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
| **deliveryId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**NotificationDeliveryRead**](NotificationDeliveryRead.md)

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


## testAlertChannelApiV1AlertChannelsChannelIdTestPost

> AlertChannelTestResult testAlertChannelApiV1AlertChannelsChannelIdTestPost(channelId)

Test Alert Channel

Fire one real test trigger at a channel (PagerDuty / Opsgenie / SMS / Web Push).  Single attempt, no retry scheduling and no active-hours gating — the synchronous result is the truth of the attempt (webhook-test precedent). &#x60;&#x60;incident_id&#x3D;None&#x60;&#x60; forces a unique dedup key per call, so every test fires a fresh real incident in the vendor system. Native channels only: other types get a 422, matching the dashboard, which only surfaces the Test button for them. An SMS test fires one real SMS to *every* configured recipient (the payload carries no recipient index, so the sender fans out); a Web Push test fires one real push to *every* subscription in the organization. &#x60;&#x60;is_active&#x60;&#x60; is deliberately not gated here — testing a paused channel is exactly when a writer wants the truth of an attempt.

### Example

```ts
import {
  Configuration,
  AlertChannelsApi,
} from '@pulsegrid/sdk';
import type { TestAlertChannelApiV1AlertChannelsChannelIdTestPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AlertChannelsApi(config);

  const body = {
    // number
    channelId: 56,
  } satisfies TestAlertChannelApiV1AlertChannelsChannelIdTestPostRequest;

  try {
    const data = await api.testAlertChannelApiV1AlertChannelsChannelIdTestPost(body);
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
| **channelId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AlertChannelTestResult**](AlertChannelTestResult.md)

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


## updateAlertChannelApiV1AlertChannelsChannelIdPatch

> AlertChannelRead updateAlertChannelApiV1AlertChannelsChannelIdPatch(channelId, alertChannelPatchRequest)

Update Alert Channel

### Example

```ts
import {
  Configuration,
  AlertChannelsApi,
} from '@pulsegrid/sdk';
import type { UpdateAlertChannelApiV1AlertChannelsChannelIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AlertChannelsApi(config);

  const body = {
    // number
    channelId: 56,
    // AlertChannelPatchRequest
    alertChannelPatchRequest: ...,
  } satisfies UpdateAlertChannelApiV1AlertChannelsChannelIdPatchRequest;

  try {
    const data = await api.updateAlertChannelApiV1AlertChannelsChannelIdPatch(body);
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
| **channelId** | `number` |  | [Defaults to `undefined`] |
| **alertChannelPatchRequest** | [AlertChannelPatchRequest](AlertChannelPatchRequest.md) |  | |

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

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

