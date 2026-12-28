# CrateApiIncidentTemplatesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createIncidentTemplate**](CrateApiIncidentTemplatesApi.md#createincidenttemplate) | **POST** /api/v1/incident-templates |  |
| [**declareIncidentFromTemplate**](CrateApiIncidentTemplatesApi.md#declareincidentfromtemplate) | **POST** /api/v1/incident-templates/{template_id}/declare |  |
| [**deleteIncidentTemplate**](CrateApiIncidentTemplatesApi.md#deleteincidenttemplate) | **DELETE** /api/v1/incident-templates/{template_id} |  |
| [**getIncidentTemplate**](CrateApiIncidentTemplatesApi.md#getincidenttemplate) | **GET** /api/v1/incident-templates/{template_id} |  |
| [**listIncidentTemplates**](CrateApiIncidentTemplatesApi.md#listincidenttemplates) | **GET** /api/v1/incident-templates |  |
| [**updateIncidentTemplate**](CrateApiIncidentTemplatesApi.md#updateincidenttemplate) | **PATCH** /api/v1/incident-templates/{template_id} |  |



## createIncidentTemplate

> createIncidentTemplate(body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { CreateIncidentTemplateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentTemplatesApi(config);

  const body = {
    // any | Create incident template request
    body: ...,
  } satisfies CreateIncidentTemplateRequest;

  try {
    const data = await api.createIncidentTemplate(body);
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
| **body** | `any` | Create incident template request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Create incident template |  -  |
| **401** | Unauthorized |  -  |
| **410** | Incident templates are deprecated and read-only; use the AI Incident Commander |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## declareIncidentFromTemplate

> declareIncidentFromTemplate(templateId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { DeclareIncidentFromTemplateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
    // any | Declare incident from template request
    body: ...,
  } satisfies DeclareIncidentFromTemplateRequest;

  try {
    const data = await api.declareIncidentFromTemplate(body);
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
| **templateId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Declare incident from template request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Declare incident from template |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |
| **410** | Incident templates are deprecated and read-only; use the AI Incident Commander |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteIncidentTemplate

> deleteIncidentTemplate(templateId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { DeleteIncidentTemplateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
  } satisfies DeleteIncidentTemplateRequest;

  try {
    const data = await api.deleteIncidentTemplate(body);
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
| **templateId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Delete incident template |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |
| **410** | Incident templates are deprecated and read-only; use the AI Incident Commander |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getIncidentTemplate

> any getIncidentTemplate(templateId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { GetIncidentTemplateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
  } satisfies GetIncidentTemplateRequest;

  try {
    const data = await api.getIncidentTemplate(body);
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
| **templateId** | `number` |  | [Defaults to `undefined`] |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get incident template |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidentTemplates

> any listIncidentTemplates()



### Example

```ts
import {
  Configuration,
  CrateApiIncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { ListIncidentTemplatesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentTemplatesApi(config);

  try {
    const data = await api.listIncidentTemplates();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List incident templates |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateIncidentTemplate

> any updateIncidentTemplate(templateId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { UpdateIncidentTemplateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
    // any | Update incident template request
    body: ...,
  } satisfies UpdateIncidentTemplateRequest;

  try {
    const data = await api.updateIncidentTemplate(body);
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
| **templateId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Update incident template request | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Update incident template |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |
| **410** | Incident templates are deprecated and read-only; use the AI Incident Commander |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

