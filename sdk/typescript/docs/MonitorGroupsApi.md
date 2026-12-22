# MonitorGroupsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createGroupApiV1MonitorGroupsPost**](MonitorGroupsApi.md#creategroupapiv1monitorgroupspost) | **POST** /api/v1/monitor-groups | Create Group |
| [**deleteGroupApiV1MonitorGroupsGroupIdDelete**](MonitorGroupsApi.md#deletegroupapiv1monitorgroupsgroupiddelete) | **DELETE** /api/v1/monitor-groups/{group_id} | Delete Group |
| [**getGroupApiV1MonitorGroupsGroupIdGet**](MonitorGroupsApi.md#getgroupapiv1monitorgroupsgroupidget) | **GET** /api/v1/monitor-groups/{group_id} | Get Group |
| [**listGroupsApiV1MonitorGroupsGet**](MonitorGroupsApi.md#listgroupsapiv1monitorgroupsget) | **GET** /api/v1/monitor-groups | List Groups |
| [**updateGroupApiV1MonitorGroupsGroupIdPatch**](MonitorGroupsApi.md#updategroupapiv1monitorgroupsgroupidpatch) | **PATCH** /api/v1/monitor-groups/{group_id} | Update Group |



## createGroupApiV1MonitorGroupsPost

> MonitorGroupRead createGroupApiV1MonitorGroupsPost(monitorGroupCreateRequest)

Create Group

### Example

```ts
import {
  Configuration,
  MonitorGroupsApi,
} from '@pulsegrid/sdk';
import type { CreateGroupApiV1MonitorGroupsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorGroupsApi(config);

  const body = {
    // MonitorGroupCreateRequest
    monitorGroupCreateRequest: ...,
  } satisfies CreateGroupApiV1MonitorGroupsPostRequest;

  try {
    const data = await api.createGroupApiV1MonitorGroupsPost(body);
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
| **monitorGroupCreateRequest** | [MonitorGroupCreateRequest](MonitorGroupCreateRequest.md) |  | |

### Return type

[**MonitorGroupRead**](MonitorGroupRead.md)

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


## deleteGroupApiV1MonitorGroupsGroupIdDelete

> deleteGroupApiV1MonitorGroupsGroupIdDelete(groupId)

Delete Group

### Example

```ts
import {
  Configuration,
  MonitorGroupsApi,
} from '@pulsegrid/sdk';
import type { DeleteGroupApiV1MonitorGroupsGroupIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorGroupsApi(config);

  const body = {
    // number
    groupId: 56,
  } satisfies DeleteGroupApiV1MonitorGroupsGroupIdDeleteRequest;

  try {
    const data = await api.deleteGroupApiV1MonitorGroupsGroupIdDelete(body);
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
| **groupId** | `number` |  | [Defaults to `undefined`] |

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


## getGroupApiV1MonitorGroupsGroupIdGet

> MonitorGroupRead getGroupApiV1MonitorGroupsGroupIdGet(groupId)

Get Group

### Example

```ts
import {
  Configuration,
  MonitorGroupsApi,
} from '@pulsegrid/sdk';
import type { GetGroupApiV1MonitorGroupsGroupIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorGroupsApi(config);

  const body = {
    // number
    groupId: 56,
  } satisfies GetGroupApiV1MonitorGroupsGroupIdGetRequest;

  try {
    const data = await api.getGroupApiV1MonitorGroupsGroupIdGet(body);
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
| **groupId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**MonitorGroupRead**](MonitorGroupRead.md)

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


## listGroupsApiV1MonitorGroupsGet

> Array&lt;MonitorGroupRead&gt; listGroupsApiV1MonitorGroupsGet()

List Groups

### Example

```ts
import {
  Configuration,
  MonitorGroupsApi,
} from '@pulsegrid/sdk';
import type { ListGroupsApiV1MonitorGroupsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorGroupsApi(config);

  try {
    const data = await api.listGroupsApiV1MonitorGroupsGet();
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

[**Array&lt;MonitorGroupRead&gt;**](MonitorGroupRead.md)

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


## updateGroupApiV1MonitorGroupsGroupIdPatch

> MonitorGroupRead updateGroupApiV1MonitorGroupsGroupIdPatch(groupId, monitorGroupPatchRequest)

Update Group

### Example

```ts
import {
  Configuration,
  MonitorGroupsApi,
} from '@pulsegrid/sdk';
import type { UpdateGroupApiV1MonitorGroupsGroupIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorGroupsApi(config);

  const body = {
    // number
    groupId: 56,
    // MonitorGroupPatchRequest
    monitorGroupPatchRequest: ...,
  } satisfies UpdateGroupApiV1MonitorGroupsGroupIdPatchRequest;

  try {
    const data = await api.updateGroupApiV1MonitorGroupsGroupIdPatch(body);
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
| **groupId** | `number` |  | [Defaults to `undefined`] |
| **monitorGroupPatchRequest** | [MonitorGroupPatchRequest](MonitorGroupPatchRequest.md) |  | |

### Return type

[**MonitorGroupRead**](MonitorGroupRead.md)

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

