# HeartbeatsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createHeartbeatApiV1HeartbeatsPost**](HeartbeatsApi.md#createheartbeatapiv1heartbeatspost) | **POST** /api/v1/heartbeats | Create Heartbeat |
| [**deleteHeartbeatApiV1HeartbeatsHeartbeatIdDelete**](HeartbeatsApi.md#deleteheartbeatapiv1heartbeatsheartbeatiddelete) | **DELETE** /api/v1/heartbeats/{heartbeat_id} | Delete Heartbeat |
| [**heartbeatPingApiV1PingTokenGet**](HeartbeatsApi.md#heartbeatpingapiv1pingtokenget) | **GET** /api/v1/ping/{token} | Heartbeat Ping |
| [**heartbeatPingApiV1PingTokenGet2**](HeartbeatsApi.md#heartbeatpingapiv1pingtokenget2) | **POST** /api/v1/ping/{token} | Heartbeat Ping |
| [**listHeartbeatsApiV1HeartbeatsGet**](HeartbeatsApi.md#listheartbeatsapiv1heartbeatsget) | **GET** /api/v1/heartbeats | List Heartbeats |
| [**updateHeartbeatApiV1HeartbeatsHeartbeatIdPatch**](HeartbeatsApi.md#updateheartbeatapiv1heartbeatsheartbeatidpatch) | **PATCH** /api/v1/heartbeats/{heartbeat_id} | Update Heartbeat |



## createHeartbeatApiV1HeartbeatsPost

> HeartbeatRead createHeartbeatApiV1HeartbeatsPost(heartbeatCreateRequest)

Create Heartbeat

### Example

```ts
import {
  Configuration,
  HeartbeatsApi,
} from '@pulsegrid/sdk';
import type { CreateHeartbeatApiV1HeartbeatsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new HeartbeatsApi(config);

  const body = {
    // HeartbeatCreateRequest
    heartbeatCreateRequest: ...,
  } satisfies CreateHeartbeatApiV1HeartbeatsPostRequest;

  try {
    const data = await api.createHeartbeatApiV1HeartbeatsPost(body);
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
| **heartbeatCreateRequest** | [HeartbeatCreateRequest](HeartbeatCreateRequest.md) |  | |

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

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


## deleteHeartbeatApiV1HeartbeatsHeartbeatIdDelete

> deleteHeartbeatApiV1HeartbeatsHeartbeatIdDelete(heartbeatId)

Delete Heartbeat

### Example

```ts
import {
  Configuration,
  HeartbeatsApi,
} from '@pulsegrid/sdk';
import type { DeleteHeartbeatApiV1HeartbeatsHeartbeatIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new HeartbeatsApi(config);

  const body = {
    // number
    heartbeatId: 56,
  } satisfies DeleteHeartbeatApiV1HeartbeatsHeartbeatIdDeleteRequest;

  try {
    const data = await api.deleteHeartbeatApiV1HeartbeatsHeartbeatIdDelete(body);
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


## heartbeatPingApiV1PingTokenGet

> HeartbeatPingResponse heartbeatPingApiV1PingTokenGet(token)

Heartbeat Ping

Record one check-in for the heartbeat owning *token*.  Unknown or deactivated tokens get a 404 (existence is not leaked). GET is the one-liner cron form; POST bodies are stored (truncated) in &#x60;&#x60;last_payload&#x60;&#x60; for debugging. A check-in flips the heartbeat &#x60;&#x60;up&#x60;&#x60; and auto-resolves any open incident for it.

### Example

```ts
import {
  Configuration,
  HeartbeatsApi,
} from '@pulsegrid/sdk';
import type { HeartbeatPingApiV1PingTokenGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new HeartbeatsApi();

  const body = {
    // string
    token: token_example,
  } satisfies HeartbeatPingApiV1PingTokenGetRequest;

  try {
    const data = await api.heartbeatPingApiV1PingTokenGet(body);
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
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## heartbeatPingApiV1PingTokenGet2

> HeartbeatPingResponse heartbeatPingApiV1PingTokenGet2(token)

Heartbeat Ping

Record one check-in for the heartbeat owning *token*.  Unknown or deactivated tokens get a 404 (existence is not leaked). GET is the one-liner cron form; POST bodies are stored (truncated) in &#x60;&#x60;last_payload&#x60;&#x60; for debugging. A check-in flips the heartbeat &#x60;&#x60;up&#x60;&#x60; and auto-resolves any open incident for it.

### Example

```ts
import {
  Configuration,
  HeartbeatsApi,
} from '@pulsegrid/sdk';
import type { HeartbeatPingApiV1PingTokenGet2Request } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new HeartbeatsApi();

  const body = {
    // string
    token: token_example,
  } satisfies HeartbeatPingApiV1PingTokenGet2Request;

  try {
    const data = await api.heartbeatPingApiV1PingTokenGet2(body);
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
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listHeartbeatsApiV1HeartbeatsGet

> Array&lt;HeartbeatRead&gt; listHeartbeatsApiV1HeartbeatsGet()

List Heartbeats

Issue #76: member-facing read — the ping-URL secret is masked for everyone but a human writer role that configures the cron job (a write-scoped key\&#39;s synthetic admin membership is masked too).

### Example

```ts
import {
  Configuration,
  HeartbeatsApi,
} from '@pulsegrid/sdk';
import type { ListHeartbeatsApiV1HeartbeatsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new HeartbeatsApi(config);

  try {
    const data = await api.listHeartbeatsApiV1HeartbeatsGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateHeartbeatApiV1HeartbeatsHeartbeatIdPatch

> HeartbeatRead updateHeartbeatApiV1HeartbeatsHeartbeatIdPatch(heartbeatId, heartbeatUpdateRequest)

Update Heartbeat

### Example

```ts
import {
  Configuration,
  HeartbeatsApi,
} from '@pulsegrid/sdk';
import type { UpdateHeartbeatApiV1HeartbeatsHeartbeatIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new HeartbeatsApi(config);

  const body = {
    // number
    heartbeatId: 56,
    // HeartbeatUpdateRequest
    heartbeatUpdateRequest: ...,
  } satisfies UpdateHeartbeatApiV1HeartbeatsHeartbeatIdPatchRequest;

  try {
    const data = await api.updateHeartbeatApiV1HeartbeatsHeartbeatIdPatch(body);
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
| **heartbeatUpdateRequest** | [HeartbeatUpdateRequest](HeartbeatUpdateRequest.md) |  | |

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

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

