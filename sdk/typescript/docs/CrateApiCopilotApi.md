# CrateApiCopilotApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createCopilotCommand**](CrateApiCopilotApi.md#createcopilotcommand) | **POST** /api/v1/copilot/commands |  |



## createCopilotCommand

> CopilotExecuteResponse createCopilotCommand(body)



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

[**CopilotExecuteResponse**](CopilotExecuteResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Executed |  -  |
| **403** | Requires a writer role |  -  |
| **422** | Draft failed validation (e.g. SSRF) |  -  |
| **503** | AI is disabled for this organization (ai_disabled) |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

