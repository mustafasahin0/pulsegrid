# CrateApiPushSubscriptionsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createPushSubscription**](CrateApiPushSubscriptionsApi.md#createpushsubscription) | **POST** /api/v1/push-subscriptions |  |
| [**deletePushSubscription**](CrateApiPushSubscriptionsApi.md#deletepushsubscription) | **DELETE** /api/v1/push-subscriptions/{subscription_id} |  |
| [**listPushSubscriptions**](CrateApiPushSubscriptionsApi.md#listpushsubscriptions) | **GET** /api/v1/push-subscriptions |  |
| [**vapidPublicKey**](CrateApiPushSubscriptionsApi.md#vapidpublickey) | **GET** /api/v1/push-subscriptions/vapid-public-key |  |



## createPushSubscription

> PushSubscriptionRead createPushSubscription(body)



### Example

```ts
import {
  Configuration,
  CrateApiPushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { CreatePushSubscriptionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiPushSubscriptionsApi();

  const body = {
    // any | PushSubscriptionCreate
    body: ...,
  } satisfies CreatePushSubscriptionRequest;

  try {
    const data = await api.createPushSubscription(body);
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
| **body** | `any` | PushSubscriptionCreate | |

### Return type

[**PushSubscriptionRead**](PushSubscriptionRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Refreshed existing subscription |  -  |
| **201** | Created subscription |  -  |
| **401** | Unauthorized |  -  |
| **403** | API keys cannot access this endpoint |  -  |
| **409** | subscription already registered |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deletePushSubscription

> deletePushSubscription(subscriptionId)



### Example

```ts
import {
  Configuration,
  CrateApiPushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { DeletePushSubscriptionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiPushSubscriptionsApi();

  const body = {
    // number | Subscription id
    subscriptionId: 56,
  } satisfies DeletePushSubscriptionRequest;

  try {
    const data = await api.deletePushSubscription(body);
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
| **subscriptionId** | `number` | Subscription id | [Defaults to `undefined`] |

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
| **200** | Push subscription deleted |  -  |
| **401** | Unauthorized |  -  |
| **403** | API keys cannot access this endpoint |  -  |
| **404** | Push subscription not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listPushSubscriptions

> Array&lt;PushSubscriptionRead&gt; listPushSubscriptions()



### Example

```ts
import {
  Configuration,
  CrateApiPushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { ListPushSubscriptionsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiPushSubscriptionsApi(config);

  try {
    const data = await api.listPushSubscriptions();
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

[**Array&lt;PushSubscriptionRead&gt;**](PushSubscriptionRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | The caller\&#39;s own subscriptions |  -  |
| **401** | Unauthorized |  -  |
| **403** | API keys cannot access this endpoint |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## vapidPublicKey

> VapidPublicKey vapidPublicKey()



### Example

```ts
import {
  Configuration,
  CrateApiPushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { VapidPublicKeyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiPushSubscriptionsApi(config);

  try {
    const data = await api.vapidPublicKey();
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

[**VapidPublicKey**](VapidPublicKey.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | VAPID public key |  -  |
| **401** | Unauthorized |  -  |
| **503** | Web Push is not configured on this deployment |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

