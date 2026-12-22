# RoutingRulesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createRoutingRuleApiV1RoutingRulesPost**](RoutingRulesApi.md#createroutingruleapiv1routingrulespost) | **POST** /api/v1/routing-rules | Create Routing Rule |
| [**deleteRoutingRuleApiV1RoutingRulesRuleIdDelete**](RoutingRulesApi.md#deleteroutingruleapiv1routingrulesruleiddelete) | **DELETE** /api/v1/routing-rules/{rule_id} | Delete Routing Rule |
| [**getRoutingRuleApiV1RoutingRulesRuleIdGet**](RoutingRulesApi.md#getroutingruleapiv1routingrulesruleidget) | **GET** /api/v1/routing-rules/{rule_id} | Get Routing Rule |
| [**listRoutingRulesApiV1RoutingRulesGet**](RoutingRulesApi.md#listroutingrulesapiv1routingrulesget) | **GET** /api/v1/routing-rules | List Routing Rules |
| [**simulateRoutingApiV1RoutingRulesSimulatePost**](RoutingRulesApi.md#simulateroutingapiv1routingrulessimulatepost) | **POST** /api/v1/routing-rules/simulate | Simulate Routing |
| [**updateRoutingRuleApiV1RoutingRulesRuleIdPatch**](RoutingRulesApi.md#updateroutingruleapiv1routingrulesruleidpatch) | **PATCH** /api/v1/routing-rules/{rule_id} | Update Routing Rule |



## createRoutingRuleApiV1RoutingRulesPost

> RoutingRuleRead createRoutingRuleApiV1RoutingRulesPost(routingRuleCreateRequest)

Create Routing Rule

### Example

```ts
import {
  Configuration,
  RoutingRulesApi,
} from '@pulsegrid/sdk';
import type { CreateRoutingRuleApiV1RoutingRulesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RoutingRulesApi(config);

  const body = {
    // RoutingRuleCreateRequest
    routingRuleCreateRequest: ...,
  } satisfies CreateRoutingRuleApiV1RoutingRulesPostRequest;

  try {
    const data = await api.createRoutingRuleApiV1RoutingRulesPost(body);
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
| **routingRuleCreateRequest** | [RoutingRuleCreateRequest](RoutingRuleCreateRequest.md) |  | |

### Return type

[**RoutingRuleRead**](RoutingRuleRead.md)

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


## deleteRoutingRuleApiV1RoutingRulesRuleIdDelete

> deleteRoutingRuleApiV1RoutingRulesRuleIdDelete(ruleId)

Delete Routing Rule

### Example

```ts
import {
  Configuration,
  RoutingRulesApi,
} from '@pulsegrid/sdk';
import type { DeleteRoutingRuleApiV1RoutingRulesRuleIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RoutingRulesApi(config);

  const body = {
    // number
    ruleId: 56,
  } satisfies DeleteRoutingRuleApiV1RoutingRulesRuleIdDeleteRequest;

  try {
    const data = await api.deleteRoutingRuleApiV1RoutingRulesRuleIdDelete(body);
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
| **ruleId** | `number` |  | [Defaults to `undefined`] |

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


## getRoutingRuleApiV1RoutingRulesRuleIdGet

> RoutingRuleRead getRoutingRuleApiV1RoutingRulesRuleIdGet(ruleId)

Get Routing Rule

### Example

```ts
import {
  Configuration,
  RoutingRulesApi,
} from '@pulsegrid/sdk';
import type { GetRoutingRuleApiV1RoutingRulesRuleIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RoutingRulesApi(config);

  const body = {
    // number
    ruleId: 56,
  } satisfies GetRoutingRuleApiV1RoutingRulesRuleIdGetRequest;

  try {
    const data = await api.getRoutingRuleApiV1RoutingRulesRuleIdGet(body);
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
| **ruleId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**RoutingRuleRead**](RoutingRuleRead.md)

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


## listRoutingRulesApiV1RoutingRulesGet

> Array&lt;RoutingRuleRead&gt; listRoutingRulesApiV1RoutingRulesGet()

List Routing Rules

The routing table — active and inactive, priority ascending.  Issue #87: member-facing read — &#x60;&#x60;target_config&#x60;&#x60; credential values are masked for everyone but a human writer role that configures them.

### Example

```ts
import {
  Configuration,
  RoutingRulesApi,
} from '@pulsegrid/sdk';
import type { ListRoutingRulesApiV1RoutingRulesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RoutingRulesApi(config);

  try {
    const data = await api.listRoutingRulesApiV1RoutingRulesGet();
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

[**Array&lt;RoutingRuleRead&gt;**](RoutingRuleRead.md)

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


## simulateRoutingApiV1RoutingRulesSimulatePost

> Array&lt;RoutingRuleRead&gt; simulateRoutingApiV1RoutingRulesSimulatePost(routeSimulateRequest)

Simulate Routing

Return the rules that would fire for a candidate alert payload.  Active rules only, priority ascending (ties on id) — the order a real dispatch would walk them. An empty payload (no severity, no tags) matches exactly the rules whose filters are all unset.  Issue #87: the simulation serializes the same member-facing read schema, so &#x60;&#x60;target_config&#x60;&#x60; credential values are masked under the same rule as the list/get endpoints.

### Example

```ts
import {
  Configuration,
  RoutingRulesApi,
} from '@pulsegrid/sdk';
import type { SimulateRoutingApiV1RoutingRulesSimulatePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RoutingRulesApi(config);

  const body = {
    // RouteSimulateRequest
    routeSimulateRequest: ...,
  } satisfies SimulateRoutingApiV1RoutingRulesSimulatePostRequest;

  try {
    const data = await api.simulateRoutingApiV1RoutingRulesSimulatePost(body);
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
| **routeSimulateRequest** | [RouteSimulateRequest](RouteSimulateRequest.md) |  | |

### Return type

[**Array&lt;RoutingRuleRead&gt;**](RoutingRuleRead.md)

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


## updateRoutingRuleApiV1RoutingRulesRuleIdPatch

> RoutingRuleRead updateRoutingRuleApiV1RoutingRulesRuleIdPatch(ruleId, routingRulePatchRequest)

Update Routing Rule

### Example

```ts
import {
  Configuration,
  RoutingRulesApi,
} from '@pulsegrid/sdk';
import type { UpdateRoutingRuleApiV1RoutingRulesRuleIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RoutingRulesApi(config);

  const body = {
    // number
    ruleId: 56,
    // RoutingRulePatchRequest
    routingRulePatchRequest: ...,
  } satisfies UpdateRoutingRuleApiV1RoutingRulesRuleIdPatchRequest;

  try {
    const data = await api.updateRoutingRuleApiV1RoutingRulesRuleIdPatch(body);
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
| **ruleId** | `number` |  | [Defaults to `undefined`] |
| **routingRulePatchRequest** | [RoutingRulePatchRequest](RoutingRulePatchRequest.md) |  | |

### Return type

[**RoutingRuleRead**](RoutingRuleRead.md)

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

