# CrateApiHeartbeatsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createHeartbeat**](CrateApiHeartbeatsApi.md#createheartbeat) | **POST** /api/v1/heartbeats |  |
| [**deleteHeartbeat**](CrateApiHeartbeatsApi.md#deleteheartbeat) | **DELETE** /api/v1/heartbeats/{heartbeat_id} |  |
| [**heartbeatPingGet**](CrateApiHeartbeatsApi.md#heartbeatpingget) | **GET** /api/v1/ping/{token} | Public check-in. Unauthenticated: the token is the credential. Rate limiting runs in &#x60;app.rs&#x60; middleware (token bucket first, then IP bucket), before this handler ever sees the request. The route is registered as two method-specific handlers sharing &#x60;record_ping&#x60;, so the GET form never stores a payload. |
| [**heartbeatPingPost**](CrateApiHeartbeatsApi.md#heartbeatpingpost) | **POST** /api/v1/ping/{token} |  |
| [**listHeartbeats**](CrateApiHeartbeatsApi.md#listheartbeats) | **GET** /api/v1/heartbeats |  |
| [**updateHeartbeat**](CrateApiHeartbeatsApi.md#updateheartbeat) | **PATCH** /api/v1/heartbeats/{heartbeat_id} | Present-fields-only PATCH; explicit null for any field is a 422, mirroring &#x60;HeartbeatUpdateRequest&#x60;\&#39;s field validators. |



## createHeartbeat

> HeartbeatRead createHeartbeat(body)



### Example

```ts
import {
  Configuration,
  CrateApiHeartbeatsApi,
} from '@pulsegrid/sdk';
import type { CreateHeartbeatRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiHeartbeatsApi(config);

  const body = {
    // any | Create heartbeat request
    body: ...,
  } satisfies CreateHeartbeatRequest;

  try {
    const data = await api.createHeartbeat(body);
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
| **body** | `any` | Create heartbeat request | |

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Create heartbeat |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteHeartbeat

> deleteHeartbeat(heartbeatId)



### Example

```ts
import {
  Configuration,
  CrateApiHeartbeatsApi,
} from '@pulsegrid/sdk';
import type { DeleteHeartbeatRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiHeartbeatsApi(config);

  const body = {
    // number
    heartbeatId: 56,
  } satisfies DeleteHeartbeatRequest;

  try {
    const data = await api.deleteHeartbeat(body);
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
| **heartbeatId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Delete heartbeat |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## heartbeatPingGet

> HeartbeatPingResponse heartbeatPingGet(token)

Public check-in. Unauthenticated: the token is the credential. Rate limiting runs in &#x60;app.rs&#x60; middleware (token bucket first, then IP bucket), before this handler ever sees the request. The route is registered as two method-specific handlers sharing &#x60;record_ping&#x60;, so the GET form never stores a payload.

### Example

```ts
import {
  Configuration,
  CrateApiHeartbeatsApi,
} from '@pulsegrid/sdk';
import type { HeartbeatPingGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiHeartbeatsApi();

  const body = {
    // string
    token: token_example,
  } satisfies HeartbeatPingGetRequest;

  try {
    const data = await api.heartbeatPingGet(body);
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
| **token** | `string` |  | [Defaults to `undefined`] |

### Return type

[**HeartbeatPingResponse**](HeartbeatPingResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Heartbeat ping get |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## heartbeatPingPost

> HeartbeatPingResponse heartbeatPingPost(token, body)



### Example

```ts
import {
  Configuration,
  CrateApiHeartbeatsApi,
} from '@pulsegrid/sdk';
import type { HeartbeatPingPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiHeartbeatsApi();

  const body = {
    // string
    token: token_example,
    // any | Heartbeat ping post request
    body: ...,
  } satisfies HeartbeatPingPostRequest;

  try {
    const data = await api.heartbeatPingPost(body);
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
| **token** | `string` |  | [Defaults to `undefined`] |
| **body** | `any` | Heartbeat ping post request | |

### Return type

[**HeartbeatPingResponse**](HeartbeatPingResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Heartbeat ping post |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listHeartbeats

> Array&lt;HeartbeatRead&gt; listHeartbeats()



### Example

```ts
import {
  Configuration,
  CrateApiHeartbeatsApi,
} from '@pulsegrid/sdk';
import type { ListHeartbeatsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiHeartbeatsApi(config);

  try {
    const data = await api.listHeartbeats();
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

[**Array&lt;HeartbeatRead&gt;**](HeartbeatRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List heartbeats |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateHeartbeat

> HeartbeatRead updateHeartbeat(heartbeatId, body)

Present-fields-only PATCH; explicit null for any field is a 422, mirroring &#x60;HeartbeatUpdateRequest&#x60;\&#39;s field validators.

### Example

```ts
import {
  Configuration,
  CrateApiHeartbeatsApi,
} from '@pulsegrid/sdk';
import type { UpdateHeartbeatRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiHeartbeatsApi(config);

  const body = {
    // number
    heartbeatId: 56,
    // any | Update heartbeat request
    body: ...,
  } satisfies UpdateHeartbeatRequest;

  try {
    const data = await api.updateHeartbeat(body);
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
| **heartbeatId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Update heartbeat request | |

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Update heartbeat |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

