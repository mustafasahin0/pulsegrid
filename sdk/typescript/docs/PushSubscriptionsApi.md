# PushSubscriptionsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createPushSubscriptionApiV1PushSubscriptionsPost**](PushSubscriptionsApi.md#createpushsubscriptionapiv1pushsubscriptionspost) | **POST** /api/v1/push-subscriptions | Create Push Subscription |
| [**deletePushSubscriptionApiV1PushSubscriptionsSubscriptionIdDelete**](PushSubscriptionsApi.md#deletepushsubscriptionapiv1pushsubscriptionssubscriptioniddelete) | **DELETE** /api/v1/push-subscriptions/{subscription_id} | Delete Push Subscription |
| [**listPushSubscriptionsApiV1PushSubscriptionsGet**](PushSubscriptionsApi.md#listpushsubscriptionsapiv1pushsubscriptionsget) | **GET** /api/v1/push-subscriptions | List Push Subscriptions |
| [**vapidPublicKeyApiV1PushSubscriptionsVapidPublicKeyGet**](PushSubscriptionsApi.md#vapidpublickeyapiv1pushsubscriptionsvapidpublickeyget) | **GET** /api/v1/push-subscriptions/vapid-public-key | Vapid Public Key |



## createPushSubscriptionApiV1PushSubscriptionsPost

> PushSubscriptionRead createPushSubscriptionApiV1PushSubscriptionsPost(pushSubscriptionCreate)

Create Push Subscription

Subscribe this browser, upserting on the globally-unique endpoint.  A refresh of the caller\&#39;s own existing endpoint answers 200; a brand-new row answers 201 (the route\&#39;s declared default).

### Example

```ts
import {
  Configuration,
  PushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { CreatePushSubscriptionApiV1PushSubscriptionsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new PushSubscriptionsApi(config);

  const body = {
    // PushSubscriptionCreate
    pushSubscriptionCreate: ...,
  } satisfies CreatePushSubscriptionApiV1PushSubscriptionsPostRequest;

  try {
    const data = await api.createPushSubscriptionApiV1PushSubscriptionsPost(body);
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
| **pushSubscriptionCreate** | [PushSubscriptionCreate](PushSubscriptionCreate.md) |  | |

### Return type

[**PushSubscriptionRead**](PushSubscriptionRead.md)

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


## deletePushSubscriptionApiV1PushSubscriptionsSubscriptionIdDelete

> any deletePushSubscriptionApiV1PushSubscriptionsSubscriptionIdDelete(subscriptionId)

Delete Push Subscription

Unsubscribe: own row only; foreign or missing ids return 404.

### Example

```ts
import {
  Configuration,
  PushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { DeletePushSubscriptionApiV1PushSubscriptionsSubscriptionIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new PushSubscriptionsApi(config);

  const body = {
    // number
    subscriptionId: 56,
  } satisfies DeletePushSubscriptionApiV1PushSubscriptionsSubscriptionIdDeleteRequest;

  try {
    const data = await api.deletePushSubscriptionApiV1PushSubscriptionsSubscriptionIdDelete(body);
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
| **subscriptionId** | `number` |  | [Defaults to `undefined`] |

### Return type

**any**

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


## listPushSubscriptionsApiV1PushSubscriptionsGet

> Array&lt;PushSubscriptionRead&gt; listPushSubscriptionsApiV1PushSubscriptionsGet()

List Push Subscriptions

Only the caller\&#39;s own subscriptions (never key material).

### Example

```ts
import {
  Configuration,
  PushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { ListPushSubscriptionsApiV1PushSubscriptionsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new PushSubscriptionsApi(config);

  try {
    const data = await api.listPushSubscriptionsApiV1PushSubscriptionsGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## vapidPublicKeyApiV1PushSubscriptionsVapidPublicKeyGet

> VapidPublicKey vapidPublicKeyApiV1PushSubscriptionsVapidPublicKeyGet()

Vapid Public Key

The deployment\&#39;s VAPID public key, for &#x60;&#x60;PushManager.subscribe&#x60;&#x60;.  Empty in development (local runs need no key material); 503 outside development when unconfigured so the frontend can surface a clear \&quot;push not configured\&quot; state instead of subscribing with an empty key.

### Example

```ts
import {
  Configuration,
  PushSubscriptionsApi,
} from '@pulsegrid/sdk';
import type { VapidPublicKeyApiV1PushSubscriptionsVapidPublicKeyGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new PushSubscriptionsApi(config);

  try {
    const data = await api.vapidPublicKeyApiV1PushSubscriptionsVapidPublicKeyGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

