# CrateApiAlertChannelsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createAlertChannel**](CrateApiAlertChannelsApi.md#createalertchannel) | **POST** /api/v1/alert-channels |  |
| [**deleteAlertChannel**](CrateApiAlertChannelsApi.md#deletealertchannel) | **DELETE** /api/v1/alert-channels/{channel_id} |  |
| [**listAlertChannels**](CrateApiAlertChannelsApi.md#listalertchannels) | **GET** /api/v1/alert-channels |  |
| [**listChannelDeliveries**](CrateApiAlertChannelsApi.md#listchanneldeliveries) | **GET** /api/v1/alert-channels/{channel_id}/deliveries |  |
| [**retryNotificationDelivery**](CrateApiAlertChannelsApi.md#retrynotificationdelivery) | **POST** /api/v1/alert-channels/deliveries/{delivery_id}/retry |  |
| [**testAlertChannel**](CrateApiAlertChannelsApi.md#testalertchannel) | **POST** /api/v1/alert-channels/{channel_id}/test |  |
| [**updateAlertChannel**](CrateApiAlertChannelsApi.md#updatealertchannel) | **PATCH** /api/v1/alert-channels/{channel_id} |  |



## createAlertChannel

> AlertChannelRead createAlertChannel(body)



### Example

```ts
import {
  Configuration,
  CrateApiAlertChannelsApi,
} from '@pulsegrid/sdk';
import type { CreateAlertChannelRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAlertChannelsApi();

  const body = {
    // any | AlertChannelCreateRequest
    body: ...,
  } satisfies CreateAlertChannelRequest;

  try {
    const data = await api.createAlertChannel(body);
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
| **body** | `any` | AlertChannelCreateRequest | |

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created alert channel |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteAlertChannel

> deleteAlertChannel(channelId)



### Example

```ts
import {
  Configuration,
  CrateApiAlertChannelsApi,
} from '@pulsegrid/sdk';
import type { DeleteAlertChannelRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAlertChannelsApi();

  const body = {
    // number | Channel id
    channelId: 56,
  } satisfies DeleteAlertChannelRequest;

  try {
    const data = await api.deleteAlertChannel(body);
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
| **channelId** | `number` | Channel id | [Defaults to `undefined`] |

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
| **204** | Alert channel deleted |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Alert channel not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listAlertChannels

> Array&lt;AlertChannelRead&gt; listAlertChannels()



### Example

```ts
import {
  Configuration,
  CrateApiAlertChannelsApi,
} from '@pulsegrid/sdk';
import type { ListAlertChannelsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAlertChannelsApi(config);

  try {
    const data = await api.listAlertChannels();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Alert channels for the current org |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listChannelDeliveries

> Array&lt;NotificationDeliveryRead&gt; listChannelDeliveries(channelId)



### Example

```ts
import {
  Configuration,
  CrateApiAlertChannelsApi,
} from '@pulsegrid/sdk';
import type { ListChannelDeliveriesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAlertChannelsApi();

  const body = {
    // number | Channel id
    channelId: 56,
  } satisfies ListChannelDeliveriesRequest;

  try {
    const data = await api.listChannelDeliveries(body);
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
| **channelId** | `number` | Channel id | [Defaults to `undefined`] |

### Return type

[**Array&lt;NotificationDeliveryRead&gt;**](NotificationDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Notification ledger for one channel |  -  |
| **401** | Unauthorized |  -  |
| **404** | Alert channel not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## retryNotificationDelivery

> NotificationDeliveryRead retryNotificationDelivery(deliveryId)



### Example

```ts
import {
  Configuration,
  CrateApiAlertChannelsApi,
} from '@pulsegrid/sdk';
import type { RetryNotificationDeliveryRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAlertChannelsApi();

  const body = {
    // number | Delivery id
    deliveryId: 56,
  } satisfies RetryNotificationDeliveryRequest;

  try {
    const data = await api.retryNotificationDelivery(body);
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
| **deliveryId** | `number` | Delivery id | [Defaults to `undefined`] |

### Return type

[**NotificationDeliveryRead**](NotificationDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Replayed notification attempt |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Delivery not found |  -  |
| **409** | Delivery cannot be replayed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## testAlertChannel

> AlertChannelTestResult testAlertChannel(channelId)



### Example

```ts
import {
  Configuration,
  CrateApiAlertChannelsApi,
} from '@pulsegrid/sdk';
import type { TestAlertChannelRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAlertChannelsApi();

  const body = {
    // number | Channel id
    channelId: 56,
  } satisfies TestAlertChannelRequest;

  try {
    const data = await api.testAlertChannel(body);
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
| **channelId** | `number` | Channel id | [Defaults to `undefined`] |

### Return type

[**AlertChannelTestResult**](AlertChannelTestResult.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Test delivery result |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Alert channel not found |  -  |
| **422** | Test alerts are available for PagerDuty, Opsgenie, SMS and Web Push channels only |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateAlertChannel

> AlertChannelRead updateAlertChannel(channelId, body)



### Example

```ts
import {
  Configuration,
  CrateApiAlertChannelsApi,
} from '@pulsegrid/sdk';
import type { UpdateAlertChannelRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAlertChannelsApi();

  const body = {
    // number | Channel id
    channelId: 56,
    // any | AlertChannelPatchRequest
    body: ...,
  } satisfies UpdateAlertChannelRequest;

  try {
    const data = await api.updateAlertChannel(body);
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
| **channelId** | `number` | Channel id | [Defaults to `undefined`] |
| **body** | `any` | AlertChannelPatchRequest | |

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated alert channel |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Alert channel not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

