# IncidentTemplatesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createIncidentTemplateApiV1IncidentTemplatesPost**](IncidentTemplatesApi.md#createincidenttemplateapiv1incidenttemplatespost) | **POST** /api/v1/incident-templates | Create Incident Template |
| [**declareIncidentFromTemplateApiV1IncidentTemplatesTemplateIdDeclarePost**](IncidentTemplatesApi.md#declareincidentfromtemplateapiv1incidenttemplatestemplateiddeclarepost) | **POST** /api/v1/incident-templates/{template_id}/declare | Declare Incident From Template |
| [**deleteIncidentTemplateApiV1IncidentTemplatesTemplateIdDelete**](IncidentTemplatesApi.md#deleteincidenttemplateapiv1incidenttemplatestemplateiddelete) | **DELETE** /api/v1/incident-templates/{template_id} | Delete Incident Template |
| [**getIncidentTemplateApiV1IncidentTemplatesTemplateIdGet**](IncidentTemplatesApi.md#getincidenttemplateapiv1incidenttemplatestemplateidget) | **GET** /api/v1/incident-templates/{template_id} | Get Incident Template |
| [**listIncidentTemplatesApiV1IncidentTemplatesGet**](IncidentTemplatesApi.md#listincidenttemplatesapiv1incidenttemplatesget) | **GET** /api/v1/incident-templates | List Incident Templates |
| [**updateIncidentTemplateApiV1IncidentTemplatesTemplateIdPatch**](IncidentTemplatesApi.md#updateincidenttemplateapiv1incidenttemplatestemplateidpatch) | **PATCH** /api/v1/incident-templates/{template_id} | Update Incident Template |



## createIncidentTemplateApiV1IncidentTemplatesPost

> IncidentTemplateRead createIncidentTemplateApiV1IncidentTemplatesPost(incidentTemplateCreateRequest)

Create Incident Template

### Example

```ts
import {
  Configuration,
  IncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { CreateIncidentTemplateApiV1IncidentTemplatesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentTemplatesApi(config);

  const body = {
    // IncidentTemplateCreateRequest
    incidentTemplateCreateRequest: ...,
  } satisfies CreateIncidentTemplateApiV1IncidentTemplatesPostRequest;

  try {
    const data = await api.createIncidentTemplateApiV1IncidentTemplatesPost(body);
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
| **incidentTemplateCreateRequest** | [IncidentTemplateCreateRequest](IncidentTemplateCreateRequest.md) |  | |

### Return type

[**IncidentTemplateRead**](IncidentTemplateRead.md)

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


## declareIncidentFromTemplateApiV1IncidentTemplatesTemplateIdDeclarePost

> IncidentTemplateDeclareResponse declareIncidentFromTemplateApiV1IncidentTemplatesTemplateIdDeclarePost(templateId, incidentTemplateDeclareRequest)

Declare Incident From Template

Open an incident from a template in one call.  Every override falls back to the template\&#39;s defaults; an explicit &#x60;&#x60;message: null&#x60;&#x60; declares without an initial update. The template\&#39;s default runbook is attached as an in-progress run when it still resolves within the org (a dangling reference — e.g. the runbook was deleted — skips the attachment instead of failing the declare). The &#x60;&#x60;is_public&#x60;&#x60; flag applies to the initial incident update; incidents themselves carry no public flag.

### Example

```ts
import {
  Configuration,
  IncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { DeclareIncidentFromTemplateApiV1IncidentTemplatesTemplateIdDeclarePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
    // IncidentTemplateDeclareRequest
    incidentTemplateDeclareRequest: ...,
  } satisfies DeclareIncidentFromTemplateApiV1IncidentTemplatesTemplateIdDeclarePostRequest;

  try {
    const data = await api.declareIncidentFromTemplateApiV1IncidentTemplatesTemplateIdDeclarePost(body);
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
| **incidentTemplateDeclareRequest** | [IncidentTemplateDeclareRequest](IncidentTemplateDeclareRequest.md) |  | |

### Return type

[**IncidentTemplateDeclareResponse**](IncidentTemplateDeclareResponse.md)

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


## deleteIncidentTemplateApiV1IncidentTemplatesTemplateIdDelete

> deleteIncidentTemplateApiV1IncidentTemplatesTemplateIdDelete(templateId)

Delete Incident Template

### Example

```ts
import {
  Configuration,
  IncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { DeleteIncidentTemplateApiV1IncidentTemplatesTemplateIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
  } satisfies DeleteIncidentTemplateApiV1IncidentTemplatesTemplateIdDeleteRequest;

  try {
    const data = await api.deleteIncidentTemplateApiV1IncidentTemplatesTemplateIdDelete(body);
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


## getIncidentTemplateApiV1IncidentTemplatesTemplateIdGet

> IncidentTemplateRead getIncidentTemplateApiV1IncidentTemplatesTemplateIdGet(templateId)

Get Incident Template

### Example

```ts
import {
  Configuration,
  IncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { GetIncidentTemplateApiV1IncidentTemplatesTemplateIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
  } satisfies GetIncidentTemplateApiV1IncidentTemplatesTemplateIdGetRequest;

  try {
    const data = await api.getIncidentTemplateApiV1IncidentTemplatesTemplateIdGet(body);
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

[**IncidentTemplateRead**](IncidentTemplateRead.md)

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


## listIncidentTemplatesApiV1IncidentTemplatesGet

> Array&lt;IncidentTemplateRead&gt; listIncidentTemplatesApiV1IncidentTemplatesGet()

List Incident Templates

### Example

```ts
import {
  Configuration,
  IncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { ListIncidentTemplatesApiV1IncidentTemplatesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentTemplatesApi(config);

  try {
    const data = await api.listIncidentTemplatesApiV1IncidentTemplatesGet();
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

[**Array&lt;IncidentTemplateRead&gt;**](IncidentTemplateRead.md)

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


## updateIncidentTemplateApiV1IncidentTemplatesTemplateIdPatch

> IncidentTemplateRead updateIncidentTemplateApiV1IncidentTemplatesTemplateIdPatch(templateId, incidentTemplatePatchRequest)

Update Incident Template

### Example

```ts
import {
  Configuration,
  IncidentTemplatesApi,
} from '@pulsegrid/sdk';
import type { UpdateIncidentTemplateApiV1IncidentTemplatesTemplateIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentTemplatesApi(config);

  const body = {
    // number
    templateId: 56,
    // IncidentTemplatePatchRequest
    incidentTemplatePatchRequest: ...,
  } satisfies UpdateIncidentTemplateApiV1IncidentTemplatesTemplateIdPatchRequest;

  try {
    const data = await api.updateIncidentTemplateApiV1IncidentTemplatesTemplateIdPatch(body);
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
| **incidentTemplatePatchRequest** | [IncidentTemplatePatchRequest](IncidentTemplatePatchRequest.md) |  | |

### Return type

[**IncidentTemplateRead**](IncidentTemplateRead.md)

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

