# CrateApiOrgsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createInvite**](CrateApiOrgsApi.md#createinvite) | **POST** /api/v1/orgs/invites |  |
| [**getCurrentOrganization**](CrateApiOrgsApi.md#getcurrentorganization) | **GET** /api/v1/orgs/current |  |
| [**listOrgMembers**](CrateApiOrgsApi.md#listorgmembers) | **GET** /api/v1/orgs/members |  |
| [**removeOrgMember**](CrateApiOrgsApi.md#removeorgmember) | **DELETE** /api/v1/orgs/members/{user_id} |  |
| [**updateCurrentOrganization**](CrateApiOrgsApi.md#updatecurrentorganization) | **PATCH** /api/v1/orgs/current |  |



## createInvite

> InviteRead createInvite(body)



### Example

```ts
import {
  Configuration,
  CrateApiOrgsApi,
} from '@pulsegrid/sdk';
import type { CreateInviteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOrgsApi();

  const body = {
    // any | InviteCreateRequest
    body: ...,
  } satisfies CreateInviteRequest;

  try {
    const data = await api.createInvite(body);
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
| **body** | `any` | InviteCreateRequest | |

### Return type

[**InviteRead**](InviteRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Invite (token shown once) |  -  |
| **400** | Email is already a member |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin, or API-key principal |  -  |
| **409** | A pending invite for this email already exists |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCurrentOrganization

> OrgRead getCurrentOrganization()



### Example

```ts
import {
  Configuration,
  CrateApiOrgsApi,
} from '@pulsegrid/sdk';
import type { GetCurrentOrganizationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOrgsApi();

  try {
    const data = await api.getCurrentOrganization();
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

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Current organization |  -  |
| **401** | Unauthorized |  -  |
| **404** | Organization not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listOrgMembers

> OrgMembersResponse listOrgMembers()



### Example

```ts
import {
  Configuration,
  CrateApiOrgsApi,
} from '@pulsegrid/sdk';
import type { ListOrgMembersRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOrgsApi();

  try {
    const data = await api.listOrgMembers();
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

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Members and pending invites |  -  |
| **401** | Unauthorized |  -  |
| **403** | API-key principal |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## removeOrgMember

> removeOrgMember(userId)



### Example

```ts
import {
  Configuration,
  CrateApiOrgsApi,
} from '@pulsegrid/sdk';
import type { RemoveOrgMemberRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOrgsApi();

  const body = {
    // number | Member user id
    userId: 56,
  } satisfies RemoveOrgMemberRequest;

  try {
    const data = await api.removeOrgMember(body);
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
| **userId** | `number` | Member user id | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Member removed |  -  |
| **400** | Cannot remove yourself or an owner |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin, or API-key principal |  -  |
| **404** | Member not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateCurrentOrganization

> OrgRead updateCurrentOrganization(body)



### Example

```ts
import {
  Configuration,
  CrateApiOrgsApi,
} from '@pulsegrid/sdk';
import type { UpdateCurrentOrganizationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOrgsApi();

  const body = {
    // any | OrgUpdateRequest
    body: ...,
  } satisfies UpdateCurrentOrganizationRequest;

  try {
    const data = await api.updateCurrentOrganization(body);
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
| **body** | `any` | OrgUpdateRequest | |

### Return type

[**OrgRead**](OrgRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated organization |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin, or API-key principal |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

