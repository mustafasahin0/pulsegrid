# CrateApiStatusSubscribersApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**deleteSubscriber**](CrateApiStatusSubscribersApi.md#deletesubscriber) | **DELETE** /api/v1/status-subscribers/{subscriber_id} |  |
| [**listNotifications**](CrateApiStatusSubscribersApi.md#listnotifications) | **GET** /api/v1/status-subscribers/notifications |  |
| [**listSubscribers**](CrateApiStatusSubscribersApi.md#listsubscribers) | **GET** /api/v1/status-subscribers |  |
| [**publicSubscribe**](CrateApiStatusSubscribersApi.md#publicsubscribe) | **POST** /api/v1/public/status/{org_slug}/subscribe |  |
| [**publicUnsubscribe**](CrateApiStatusSubscribersApi.md#publicunsubscribe) | **POST** /api/v1/public/status/{org_slug}/unsubscribe/{token} |  |



## deleteSubscriber

> deleteSubscriber(subscriberId)



### Example

```ts
import {
  Configuration,
  CrateApiStatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { DeleteSubscriberRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiStatusSubscribersApi(config);

  const body = {
    // number | Subscriber id
    subscriberId: 56,
  } satisfies DeleteSubscriberRequest;

  try {
    const data = await api.deleteSubscriber(body);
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
| **subscriberId** | `number` | Subscriber id | [Defaults to `undefined`] |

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
| **204** | Subscriber removed |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Subscriber not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listNotifications

> Array&lt;SubscriberNotificationRead&gt; listNotifications(limit)



### Example

```ts
import {
  Configuration,
  CrateApiStatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { ListNotificationsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiStatusSubscribersApi(config);

  const body = {
    // number | Page size (1-200, default 50) (optional)
    limit: 789,
  } satisfies ListNotificationsRequest;

  try {
    const data = await api.listNotifications(body);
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
| **limit** | `number` | Page size (1-200, default 50) | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;SubscriberNotificationRead&gt;**](SubscriberNotificationRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Broadcast delivery log |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listSubscribers

> Array&lt;StatusSubscriberRead&gt; listSubscribers()



### Example

```ts
import {
  Configuration,
  CrateApiStatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { ListSubscribersRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiStatusSubscribersApi(config);

  try {
    const data = await api.listSubscribers();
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

[**Array&lt;StatusSubscriberRead&gt;**](StatusSubscriberRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | The org\&#39;s subscribers |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicSubscribe

> SubscribeResponse publicSubscribe(orgSlug, body)



### Example

```ts
import {
  Configuration,
  CrateApiStatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { PublicSubscribeRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusSubscribersApi();

  const body = {
    // string | Status page slug
    orgSlug: orgSlug_example,
    // any | StatusSubscriberSubscribeRequest
    body: ...,
  } satisfies PublicSubscribeRequest;

  try {
    const data = await api.publicSubscribe(body);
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
| **orgSlug** | `string` | Status page slug | [Defaults to `undefined`] |
| **body** | `any` | StatusSubscriberSubscribeRequest | |

### Return type

[**SubscribeResponse**](SubscribeResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Already subscribed / race-loser settlement |  -  |
| **201** | Subscribed or confirmation sent |  -  |
| **404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicUnsubscribe

> UnsubscribeResponse publicUnsubscribe(orgSlug, token)



### Example

```ts
import {
  Configuration,
  CrateApiStatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { PublicUnsubscribeRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusSubscribersApi();

  const body = {
    // string | Status page slug
    orgSlug: orgSlug_example,
    // string | Unsubscribe token from the incident email
    token: token_example,
  } satisfies PublicUnsubscribeRequest;

  try {
    const data = await api.publicUnsubscribe(body);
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
| **orgSlug** | `string` | Status page slug | [Defaults to `undefined`] |
| **token** | `string` | Unsubscribe token from the incident email | [Defaults to `undefined`] |

### Return type

[**UnsubscribeResponse**](UnsubscribeResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Unsubscribed |  -  |
| **404** | Status page or unsubscribe token not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

