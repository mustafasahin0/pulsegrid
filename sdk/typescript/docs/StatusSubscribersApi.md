# StatusSubscribersApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**deleteSubscriberApiV1StatusSubscribersSubscriberIdDelete**](StatusSubscribersApi.md#deletesubscriberapiv1statussubscriberssubscriberiddelete) | **DELETE** /api/v1/status-subscribers/{subscriber_id} | Delete Subscriber |
| [**listNotificationsApiV1StatusSubscribersNotificationsGet**](StatusSubscribersApi.md#listnotificationsapiv1statussubscribersnotificationsget) | **GET** /api/v1/status-subscribers/notifications | List Notifications |
| [**listSubscribersApiV1StatusSubscribersGet**](StatusSubscribersApi.md#listsubscribersapiv1statussubscribersget) | **GET** /api/v1/status-subscribers | List Subscribers |
| [**publicSubscribeApiV1PublicStatusOrgSlugSubscribePost**](StatusSubscribersApi.md#publicsubscribeapiv1publicstatusorgslugsubscribepost) | **POST** /api/v1/public/status/{org_slug}/subscribe | Public Subscribe |
| [**publicUnsubscribeApiV1PublicStatusOrgSlugUnsubscribeTokenPost**](StatusSubscribersApi.md#publicunsubscribeapiv1publicstatusorgslugunsubscribetokenpost) | **POST** /api/v1/public/status/{org_slug}/unsubscribe/{token} | Public Unsubscribe |



## deleteSubscriberApiV1StatusSubscribersSubscriberIdDelete

> deleteSubscriberApiV1StatusSubscribersSubscriberIdDelete(subscriberId)

Delete Subscriber

### Example

```ts
import {
  Configuration,
  StatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { DeleteSubscriberApiV1StatusSubscribersSubscriberIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new StatusSubscribersApi(config);

  const body = {
    // number
    subscriberId: 56,
  } satisfies DeleteSubscriberApiV1StatusSubscribersSubscriberIdDeleteRequest;

  try {
    const data = await api.deleteSubscriberApiV1StatusSubscribersSubscriberIdDelete(body);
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
| **subscriberId** | `number` |  | [Defaults to `undefined`] |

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


## listNotificationsApiV1StatusSubscribersNotificationsGet

> Array&lt;SubscriberNotificationRead&gt; listNotificationsApiV1StatusSubscribersNotificationsGet(limit)

List Notifications

Broadcast delivery log — member-facing read.  Issue #97: &#x60;&#x60;subscriber_endpoint&#x60;&#x60; carries the same third-party contact data as the list read, so it is masked under the same policy (human writer role only). The rest of the joined context — delivery status, attempts, incident title, &#x60;&#x60;last_error&#x60;&#x60; (URL-stripped at write time, #89) — stays readable for members.

### Example

```ts
import {
  Configuration,
  StatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { ListNotificationsApiV1StatusSubscribersNotificationsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new StatusSubscribersApi(config);

  const body = {
    // number (optional)
    limit: 56,
  } satisfies ListNotificationsApiV1StatusSubscribersNotificationsGetRequest;

  try {
    const data = await api.listNotificationsApiV1StatusSubscribersNotificationsGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;SubscriberNotificationRead&gt;**](SubscriberNotificationRead.md)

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


## listSubscribersApiV1StatusSubscribersGet

> Array&lt;StatusSubscriberRead&gt; listSubscribersApiV1StatusSubscribersGet()

List Subscribers

The org\&#39;s subscribers — member-facing read.  Issue #97: &#x60;&#x60;endpoint&#x60;&#x60; is masked for everyone but a human writer role (a write-scoped key\&#39;s synthetic admin membership is masked too).

### Example

```ts
import {
  Configuration,
  StatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { ListSubscribersApiV1StatusSubscribersGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new StatusSubscribersApi(config);

  try {
    const data = await api.listSubscribersApiV1StatusSubscribersGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicSubscribeApiV1PublicStatusOrgSlugSubscribePost

> SubscribeResponse publicSubscribeApiV1PublicStatusOrgSlugSubscribePost(orgSlug, statusSubscriberSubscribeRequest)

Public Subscribe

### Example

```ts
import {
  Configuration,
  StatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { PublicSubscribeApiV1PublicStatusOrgSlugSubscribePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusSubscribersApi();

  const body = {
    // string
    orgSlug: orgSlug_example,
    // StatusSubscriberSubscribeRequest
    statusSubscriberSubscribeRequest: ...,
  } satisfies PublicSubscribeApiV1PublicStatusOrgSlugSubscribePostRequest;

  try {
    const data = await api.publicSubscribeApiV1PublicStatusOrgSlugSubscribePost(body);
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
| **orgSlug** | `string` |  | [Defaults to `undefined`] |
| **statusSubscriberSubscribeRequest** | [StatusSubscriberSubscribeRequest](StatusSubscriberSubscribeRequest.md) |  | |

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
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicUnsubscribeApiV1PublicStatusOrgSlugUnsubscribeTokenPost

> UnsubscribeResponse publicUnsubscribeApiV1PublicStatusOrgSlugUnsubscribeTokenPost(orgSlug, token)

Public Unsubscribe

### Example

```ts
import {
  Configuration,
  StatusSubscribersApi,
} from '@pulsegrid/sdk';
import type { PublicUnsubscribeApiV1PublicStatusOrgSlugUnsubscribeTokenPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusSubscribersApi();

  const body = {
    // string
    orgSlug: orgSlug_example,
    // string
    token: token_example,
  } satisfies PublicUnsubscribeApiV1PublicStatusOrgSlugUnsubscribeTokenPostRequest;

  try {
    const data = await api.publicUnsubscribeApiV1PublicStatusOrgSlugUnsubscribeTokenPost(body);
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
| **orgSlug** | `string` |  | [Defaults to `undefined`] |
| **token** | `string` |  | [Defaults to `undefined`] |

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
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

