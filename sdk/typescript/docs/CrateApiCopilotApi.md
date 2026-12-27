# CrateApiCopilotApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**confirmCopilotCommand**](CrateApiCopilotApi.md#confirmcopilotcommand) | **POST** /api/v1/copilot/commands/{id}/confirm |  |
| [**createCopilotCommand**](CrateApiCopilotApi.md#createcopilotcommand) | **POST** /api/v1/copilot/commands |  |
| [**discardCopilotCommand**](CrateApiCopilotApi.md#discardcopilotcommand) | **POST** /api/v1/copilot/commands/{id}/discard |  |



## confirmCopilotCommand

> CopilotConfirmResponse confirmCopilotCommand(id, body)



### Example

```ts
import {
  Configuration,
  CrateApiCopilotApi,
} from '@pulsegrid/sdk';
import type { ConfirmCopilotCommandRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCopilotApi(config);

  const body = {
    // string | Copilot command id
    id: id_example,
    // any | Optional edited draft
    body: ...,
  } satisfies ConfirmCopilotCommandRequest;

  try {
    const data = await api.confirmCopilotCommand(body);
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
| **id** | `string` | Copilot command id | [Defaults to `undefined`] |
| **body** | `any` | Optional edited draft | |

### Return type

[**CopilotConfirmResponse**](CopilotConfirmResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Search/navigate draft confirmed |  -  |
| **201** | Monitor draft confirmed and created |  -  |
| **404** | Copilot command not found |  -  |
| **409** | Draft expired, confirmed, or discarded |  -  |
| **422** | Draft failed validation (e.g. SSRF) |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createCopilotCommand

> CopilotCommandRead createCopilotCommand(body)



### Example

```ts
import {
  Configuration,
  CrateApiCopilotApi,
} from '@pulsegrid/sdk';
import type { CreateCopilotCommandRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCopilotApi(config);

  const body = {
    // any | CopilotCommandCreateRequest
    body: ...,
  } satisfies CreateCopilotCommandRequest;

  try {
    const data = await api.createCopilotCommand(body);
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
| **body** | `any` | CopilotCommandCreateRequest | |

### Return type

[**CopilotCommandRead**](CopilotCommandRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Draft created (never executes a write) |  -  |
| **403** | Requires a writer role |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## discardCopilotCommand

> CopilotCommandRead discardCopilotCommand(id)



### Example

```ts
import {
  Configuration,
  CrateApiCopilotApi,
} from '@pulsegrid/sdk';
import type { DiscardCopilotCommandRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCopilotApi(config);

  const body = {
    // string | Copilot command id
    id: id_example,
  } satisfies DiscardCopilotCommandRequest;

  try {
    const data = await api.discardCopilotCommand(body);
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
| **id** | `string` | Copilot command id | [Defaults to `undefined`] |

### Return type

[**CopilotCommandRead**](CopilotCommandRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Draft discarded |  -  |
| **404** | Copilot command not found |  -  |
| **409** | Draft already confirmed or discarded |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

