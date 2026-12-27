# CrateApiOidcApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**authorizeOidc**](CrateApiOidcApi.md#authorizeoidc) | **GET** /api/v1/auth/oidc/{org_slug}/{provider_slug}/authorize |  |
| [**createOidcProvider**](CrateApiOidcApi.md#createoidcprovider) | **POST** /api/v1/oidc-providers |  |
| [**deleteOidcProvider**](CrateApiOidcApi.md#deleteoidcprovider) | **DELETE** /api/v1/oidc-providers/{provider_id} |  |
| [**getOidcProvider**](CrateApiOidcApi.md#getoidcprovider) | **GET** /api/v1/oidc-providers/{provider_id} |  |
| [**linkOidcIdentity**](CrateApiOidcApi.md#linkoidcidentity) | **POST** /api/v1/auth/oidc/link |  |
| [**listMyOidcLinks**](CrateApiOidcApi.md#listmyoidclinks) | **GET** /api/v1/auth/oidc/links |  |
| [**listOidcProviders**](CrateApiOidcApi.md#listoidcproviders) | **GET** /api/v1/oidc-providers |  |
| [**listPublicOidcProviders**](CrateApiOidcApi.md#listpublicoidcproviders) | **GET** /api/v1/auth/oidc/providers |  |
| [**oidcCallback**](CrateApiOidcApi.md#oidccallback) | **POST** /api/v1/auth/oidc/callback |  |
| [**testOidcProvider**](CrateApiOidcApi.md#testoidcprovider) | **POST** /api/v1/oidc-providers/{provider_id}/test |  |
| [**unlinkOidcIdentity**](CrateApiOidcApi.md#unlinkoidcidentity) | **DELETE** /api/v1/auth/oidc/link/{provider_id} |  |
| [**updateOidcProvider**](CrateApiOidcApi.md#updateoidcprovider) | **PATCH** /api/v1/oidc-providers/{provider_id} |  |



## authorizeOidc

> authorizeOidc(orgSlug, providerSlug)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { AuthorizeOidcRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOidcApi();

  const body = {
    // string
    orgSlug: orgSlug_example,
    // string
    providerSlug: providerSlug_example,
  } satisfies AuthorizeOidcRequest;

  try {
    const data = await api.authorizeOidc(body);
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
| **orgSlug** | `string` |  | [Defaults to `undefined`] |
| **providerSlug** | `string` |  | [Defaults to `undefined`] |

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
| **302** | Redirect to the IdP authorization endpoint |  -  |
| **404** | Provider not found |  -  |
| **502** | IdP unavailable |  -  |
| **503** | OIDC is not configured for this deployment |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createOidcProvider

> OidcProviderCreateResponse createOidcProvider(body)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { CreateOidcProviderRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // any | OidcProviderCreate
    body: ...,
  } satisfies CreateOidcProviderRequest;

  try {
    const data = await api.createOidcProvider(body);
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
| **body** | `any` | OidcProviderCreate | |

### Return type

[**OidcProviderCreateResponse**](OidcProviderCreateResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created provider (client secret shown once) |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **409** | Provider slug already exists |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteOidcProvider

> deleteOidcProvider(providerId)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { DeleteOidcProviderRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies DeleteOidcProviderRequest;

  try {
    const data = await api.deleteOidcProvider(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Deleted |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Provider not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getOidcProvider

> OidcProviderRead getOidcProvider(providerId)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { GetOidcProviderRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies GetOidcProviderRequest;

  try {
    const data = await api.getOidcProvider(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**OidcProviderRead**](OidcProviderRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Provider |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Provider not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## linkOidcIdentity

> OidcLinkResponse linkOidcIdentity(body)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { LinkOidcIdentityRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // any | OidcLinkRequest
    body: ...,
  } satisfies LinkOidcIdentityRequest;

  try {
    const data = await api.linkOidcIdentity(body);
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
| **body** | `any` | OidcLinkRequest | |

### Return type

[**OidcLinkResponse**](OidcLinkResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Identity linked |  -  |
| **401** | Unauthorized |  -  |
| **403** | Link challenge is bound to a different email |  -  |
| **409** | Identity is already linked |  -  |
| **410** | Link token is expired or already used |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listMyOidcLinks

> Array&lt;OidcLinkRead&gt; listMyOidcLinks()



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { ListMyOidcLinksRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  try {
    const data = await api.listMyOidcLinks();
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

[**Array&lt;OidcLinkRead&gt;**](OidcLinkRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Linked identities |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listOidcProviders

> OidcProviderListResponse listOidcProviders(limit, offset)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { ListOidcProvidersRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // number | Page size (1-200, default 50) (optional)
    limit: 789,
    // number | Row offset (default 0) (optional)
    offset: 789,
  } satisfies ListOidcProvidersRequest;

  try {
    const data = await api.listOidcProviders(body);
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
| **limit** | `number` | Page size (1-200, default 50) | [Optional] [Defaults to `undefined`] |
| **offset** | `number` | Row offset (default 0) | [Optional] [Defaults to `undefined`] |

### Return type

[**OidcProviderListResponse**](OidcProviderListResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Provider page |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listPublicOidcProviders

> Array&lt;OidcPublicProvider&gt; listPublicOidcProviders(orgSlug)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { ListPublicOidcProvidersRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOidcApi();

  const body = {
    // string | Organization slug
    orgSlug: orgSlug_example,
  } satisfies ListPublicOidcProvidersRequest;

  try {
    const data = await api.listPublicOidcProviders(body);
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
| **orgSlug** | `string` | Organization slug | [Defaults to `undefined`] |

### Return type

[**Array&lt;OidcPublicProvider&gt;**](OidcPublicProvider.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Enabled providers for the org |  -  |
| **404** | Organization not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## oidcCallback

> any oidcCallback(body)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { OidcCallbackRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiOidcApi();

  const body = {
    // any | OidcCallbackRequest
    body: ...,
  } satisfies OidcCallbackRequest;

  try {
    const data = await api.oidcCallback(body);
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
| **body** | `any` | OidcCallbackRequest | |

### Return type

**any**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Callback outcome, discriminated by &#x60;status&#x60; |  -  |
| **401** | Invalid IdP response |  -  |
| **403** | User is not a member of this organization |  -  |
| **502** | IdP unavailable |  -  |
| **503** | OIDC is not configured for this deployment |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## testOidcProvider

> OidcProviderTestResult testOidcProvider(providerId)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { TestOidcProviderRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies TestOidcProviderRequest;

  try {
    const data = await api.testOidcProvider(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**OidcProviderTestResult**](OidcProviderTestResult.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Discovery test result |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Provider not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## unlinkOidcIdentity

> unlinkOidcIdentity(providerId)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { UnlinkOidcIdentityRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies UnlinkOidcIdentityRequest;

  try {
    const data = await api.unlinkOidcIdentity(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Unlinked |  -  |
| **401** | Unauthorized |  -  |
| **404** | Identity not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateOidcProvider

> OidcProviderRead updateOidcProvider(providerId, body)



### Example

```ts
import {
  Configuration,
  CrateApiOidcApi,
} from '@pulsegrid/sdk';
import type { UpdateOidcProviderRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiOidcApi(config);

  const body = {
    // number
    providerId: 56,
    // any | OidcProviderUpdate
    body: ...,
  } satisfies UpdateOidcProviderRequest;

  try {
    const data = await api.updateOidcProvider(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | OidcProviderUpdate | |

### Return type

[**OidcProviderRead**](OidcProviderRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated provider |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Provider not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

