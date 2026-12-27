# CrateApiAgentTriageApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**approveAgentAction**](CrateApiAgentTriageApi.md#approveagentaction) | **POST** /api/v1/agent-proposed-actions/{action_id}/approve |  |
| [**getInvestigation**](CrateApiAgentTriageApi.md#getinvestigation) | **GET** /api/v1/agent-investigations/{investigation_id} |  |
| [**listIncidentInvestigations**](CrateApiAgentTriageApi.md#listincidentinvestigations) | **GET** /api/v1/incidents/{incident_id}/investigations |  |
| [**listInvestigations**](CrateApiAgentTriageApi.md#listinvestigations) | **GET** /api/v1/agent-investigations |  |
| [**rejectAgentAction**](CrateApiAgentTriageApi.md#rejectagentaction) | **POST** /api/v1/agent-proposed-actions/{action_id}/reject |  |
| [**triggerIncidentInvestigation**](CrateApiAgentTriageApi.md#triggerincidentinvestigation) | **POST** /api/v1/incidents/{incident_id}/investigations |  |



## approveAgentAction

> any approveAgentAction(actionId)



### Example

```ts
import {
  Configuration,
  CrateApiAgentTriageApi,
} from '@pulsegrid/sdk';
import type { ApproveAgentActionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAgentTriageApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies ApproveAgentActionRequest;

  try {
    const data = await api.approveAgentAction(body);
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
| **actionId** | `number` |  | [Defaults to `undefined`] |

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
| **201** | Approve agent action |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getInvestigation

> any getInvestigation(investigationId)



### Example

```ts
import {
  Configuration,
  CrateApiAgentTriageApi,
} from '@pulsegrid/sdk';
import type { GetInvestigationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAgentTriageApi(config);

  const body = {
    // number
    investigationId: 56,
  } satisfies GetInvestigationRequest;

  try {
    const data = await api.getInvestigation(body);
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
| **investigationId** | `number` |  | [Defaults to `undefined`] |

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
| **200** | Get investigation |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidentInvestigations

> any listIncidentInvestigations(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiAgentTriageApi,
} from '@pulsegrid/sdk';
import type { ListIncidentInvestigationsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAgentTriageApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentInvestigationsRequest;

  try {
    const data = await api.listIncidentInvestigations(body);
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
| **incidentId** | `number` |  | [Defaults to `undefined`] |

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
| **200** | List incident investigations |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listInvestigations

> any listInvestigations()



### Example

```ts
import {
  Configuration,
  CrateApiAgentTriageApi,
} from '@pulsegrid/sdk';
import type { ListInvestigationsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAgentTriageApi(config);

  try {
    const data = await api.listInvestigations();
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
| **200** | List investigations |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## rejectAgentAction

> any rejectAgentAction(actionId, body)



### Example

```ts
import {
  Configuration,
  CrateApiAgentTriageApi,
} from '@pulsegrid/sdk';
import type { RejectAgentActionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAgentTriageApi(config);

  const body = {
    // number
    actionId: 56,
    // any | Reject agent action request
    body: ...,
  } satisfies RejectAgentActionRequest;

  try {
    const data = await api.rejectAgentAction(body);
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
| **actionId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Reject agent action request | |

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
| **201** | Reject agent action |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## triggerIncidentInvestigation

> any triggerIncidentInvestigation(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiAgentTriageApi,
} from '@pulsegrid/sdk';
import type { TriggerIncidentInvestigationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAgentTriageApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies TriggerIncidentInvestigationRequest;

  try {
    const data = await api.triggerIncidentInvestigation(body);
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
| **incidentId** | `number` |  | [Defaults to `undefined`] |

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
| **201** | Trigger incident investigation |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

