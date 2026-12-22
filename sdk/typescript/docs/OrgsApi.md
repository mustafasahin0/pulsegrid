# OrgsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createInviteApiV1OrgsInvitesPost**](OrgsApi.md#createinviteapiv1orgsinvitespost) | **POST** /api/v1/orgs/invites | Create Invite |
| [**getCurrentOrganizationApiV1OrgsCurrentGet**](OrgsApi.md#getcurrentorganizationapiv1orgscurrentget) | **GET** /api/v1/orgs/current | Get Current Organization |
| [**listOrgMembersApiV1OrgsMembersGet**](OrgsApi.md#listorgmembersapiv1orgsmembersget) | **GET** /api/v1/orgs/members | List Org Members |
| [**removeMemberApiV1OrgsMembersUserIdDelete**](OrgsApi.md#removememberapiv1orgsmembersuseriddelete) | **DELETE** /api/v1/orgs/members/{user_id} | Remove Member |
| [**updateCurrentOrganizationApiV1OrgsCurrentPatch**](OrgsApi.md#updatecurrentorganizationapiv1orgscurrentpatch) | **PATCH** /api/v1/orgs/current | Update Current Organization |



## createInviteApiV1OrgsInvitesPost

> InviteRead createInviteApiV1OrgsInvitesPost(inviteCreateRequest)

Create Invite

### Example

```ts
import {
  Configuration,
  OrgsApi,
} from '@pulsegrid/sdk';
import type { CreateInviteApiV1OrgsInvitesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OrgsApi(config);

  const body = {
    // InviteCreateRequest
    inviteCreateRequest: ...,
  } satisfies CreateInviteApiV1OrgsInvitesPostRequest;

  try {
    const data = await api.createInviteApiV1OrgsInvitesPost(body);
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
| **inviteCreateRequest** | [InviteCreateRequest](InviteCreateRequest.md) |  | |

### Return type

[**InviteRead**](InviteRead.md)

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


## getCurrentOrganizationApiV1OrgsCurrentGet

> OrgRead getCurrentOrganizationApiV1OrgsCurrentGet()

Get Current Organization

### Example

```ts
import {
  Configuration,
  OrgsApi,
} from '@pulsegrid/sdk';
import type { GetCurrentOrganizationApiV1OrgsCurrentGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OrgsApi(config);

  try {
    const data = await api.getCurrentOrganizationApiV1OrgsCurrentGet();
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

[**OrgRead**](OrgRead.md)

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


## listOrgMembersApiV1OrgsMembersGet

> OrgMembersResponse listOrgMembersApiV1OrgsMembersGet()

List Org Members

### Example

```ts
import {
  Configuration,
  OrgsApi,
} from '@pulsegrid/sdk';
import type { ListOrgMembersApiV1OrgsMembersGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OrgsApi(config);

  try {
    const data = await api.listOrgMembersApiV1OrgsMembersGet();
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

[**OrgMembersResponse**](OrgMembersResponse.md)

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


## removeMemberApiV1OrgsMembersUserIdDelete

> removeMemberApiV1OrgsMembersUserIdDelete(userId)

Remove Member

Remove a member from the caller\&#39;s org (Phase 2 seat sync hook).  Scoped by both &#x60;&#x60;user_id&#x60;&#x60; and the caller\&#39;s &#x60;&#x60;org_id&#x60;&#x60; — an id from another org answers 404. Self-removal and owner removal are 400. Seat-quantity sync runs post-commit and never fails the removal.

### Example

```ts
import {
  Configuration,
  OrgsApi,
} from '@pulsegrid/sdk';
import type { RemoveMemberApiV1OrgsMembersUserIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OrgsApi(config);

  const body = {
    // number
    userId: 56,
  } satisfies RemoveMemberApiV1OrgsMembersUserIdDeleteRequest;

  try {
    const data = await api.removeMemberApiV1OrgsMembersUserIdDelete(body);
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
| **userId** | `number` |  | [Defaults to `undefined`] |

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


## updateCurrentOrganizationApiV1OrgsCurrentPatch

> OrgRead updateCurrentOrganizationApiV1OrgsCurrentPatch(orgUpdateRequest)

Update Current Organization

### Example

```ts
import {
  Configuration,
  OrgsApi,
} from '@pulsegrid/sdk';
import type { UpdateCurrentOrganizationApiV1OrgsCurrentPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OrgsApi(config);

  const body = {
    // OrgUpdateRequest
    orgUpdateRequest: ...,
  } satisfies UpdateCurrentOrganizationApiV1OrgsCurrentPatchRequest;

  try {
    const data = await api.updateCurrentOrganizationApiV1OrgsCurrentPatch(body);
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
| **orgUpdateRequest** | [OrgUpdateRequest](OrgUpdateRequest.md) |  | |

### Return type

[**OrgRead**](OrgRead.md)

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

