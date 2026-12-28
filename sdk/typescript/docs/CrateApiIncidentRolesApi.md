# CrateApiIncidentRolesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**assignIncidentRole**](CrateApiIncidentRolesApi.md#assignincidentrole) | **POST** /api/v1/incidents/{incident_id}/roles |  |
| [**listIncidentRoles**](CrateApiIncidentRolesApi.md#listincidentroles) | **GET** /api/v1/incidents/{incident_id}/roles |  |
| [**removeIncidentRole**](CrateApiIncidentRolesApi.md#removeincidentrole) | **DELETE** /api/v1/incidents/{incident_id}/roles/{role_id} |  |



## assignIncidentRole

> assignIncidentRole(incidentId, body)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentRolesApi,
} from '@pulsegrid/sdk';
import type { AssignIncidentRoleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentRolesApi(config);

  const body = {
    // number
    incidentId: 56,
    // any | Assign incident role request
    body: ...,
  } satisfies AssignIncidentRoleRequest;

  try {
    const data = await api.assignIncidentRole(body);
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
| **body** | `any` | Assign incident role request | |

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
| **200** | Assign incident role |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |
| **410** | Incident roles are deprecated and read-only; use the AI Incident Commander |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listIncidentRoles

> listIncidentRoles(incidentId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentRolesApi,
} from '@pulsegrid/sdk';
import type { ListIncidentRolesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentRolesApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentRolesRequest;

  try {
    const data = await api.listIncidentRoles(body);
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

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List incident roles |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## removeIncidentRole

> removeIncidentRole(incidentId, roleId)



### Example

```ts
import {
  Configuration,
  CrateApiIncidentRolesApi,
} from '@pulsegrid/sdk';
import type { RemoveIncidentRoleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiIncidentRolesApi(config);

  const body = {
    // number
    incidentId: 56,
    // number
    roleId: 56,
  } satisfies RemoveIncidentRoleRequest;

  try {
    const data = await api.removeIncidentRole(body);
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
| **roleId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Remove incident role |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |
| **410** | Incident roles are deprecated and read-only; use the AI Incident Commander |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

