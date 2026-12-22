# AuthApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**acceptInviteApiV1AuthAcceptInvitePost**](AuthApi.md#acceptinviteapiv1authacceptinvitepost) | **POST** /api/v1/auth/accept-invite | Accept Invite |
| [**authorizeApiV1AuthOidcOrgSlugProviderSlugAuthorizeGet**](AuthApi.md#authorizeapiv1authoidcorgslugproviderslugauthorizeget) | **GET** /api/v1/auth/oidc/{org_slug}/{provider_slug}/authorize | Authorize |
| [**callbackApiV1AuthOidcCallbackPost**](AuthApi.md#callbackapiv1authoidccallbackpost) | **POST** /api/v1/auth/oidc/callback | Callback |
| [**linkIdentityApiV1AuthOidcLinkPost**](AuthApi.md#linkidentityapiv1authoidclinkpost) | **POST** /api/v1/auth/oidc/link | Link Identity |
| [**listMyLinksApiV1AuthOidcLinksGet**](AuthApi.md#listmylinksapiv1authoidclinksget) | **GET** /api/v1/auth/oidc/links | List My Links |
| [**listMyOrgsApiV1AuthOrgsGet**](AuthApi.md#listmyorgsapiv1authorgsget) | **GET** /api/v1/auth/orgs | List My Orgs |
| [**listPublicProvidersApiV1AuthOidcProvidersGet**](AuthApi.md#listpublicprovidersapiv1authoidcprovidersget) | **GET** /api/v1/auth/oidc/providers | List Public Providers |
| [**loginApiV1AuthLoginPost**](AuthApi.md#loginapiv1authloginpost) | **POST** /api/v1/auth/login | Login |
| [**meApiV1AuthMeGet**](AuthApi.md#meapiv1authmeget) | **GET** /api/v1/auth/me | Me |
| [**mfaConfirmApiV1AuthMfaConfirmPost**](AuthApi.md#mfaconfirmapiv1authmfaconfirmpost) | **POST** /api/v1/auth/mfa/confirm | Mfa Confirm |
| [**mfaDisableApiV1AuthMfaDisablePost**](AuthApi.md#mfadisableapiv1authmfadisablepost) | **POST** /api/v1/auth/mfa/disable | Mfa Disable |
| [**mfaEnrollApiV1AuthMfaEnrollPost**](AuthApi.md#mfaenrollapiv1authmfaenrollpost) | **POST** /api/v1/auth/mfa/enroll | Mfa Enroll |
| [**mfaRegenerateBackupCodesApiV1AuthMfaBackupCodesRegeneratePost**](AuthApi.md#mfaregeneratebackupcodesapiv1authmfabackupcodesregeneratepost) | **POST** /api/v1/auth/mfa/backup-codes/regenerate | Mfa Regenerate Backup Codes |
| [**mfaStatusApiV1AuthMfaStatusGet**](AuthApi.md#mfastatusapiv1authmfastatusget) | **GET** /api/v1/auth/mfa/status | Mfa Status |
| [**mfaVerifyApiV1AuthMfaVerifyPost**](AuthApi.md#mfaverifyapiv1authmfaverifypost) | **POST** /api/v1/auth/mfa/verify | Mfa Verify |
| [**refreshApiV1AuthRefreshPost**](AuthApi.md#refreshapiv1authrefreshpost) | **POST** /api/v1/auth/refresh | Refresh |
| [**registerApiV1AuthRegisterPost**](AuthApi.md#registerapiv1authregisterpost) | **POST** /api/v1/auth/register | Register |
| [**unlinkIdentityApiV1AuthOidcLinkProviderIdDelete**](AuthApi.md#unlinkidentityapiv1authoidclinkprovideriddelete) | **DELETE** /api/v1/auth/oidc/link/{provider_id} | Unlink Identity |



## acceptInviteApiV1AuthAcceptInvitePost

> TokenPair acceptInviteApiV1AuthAcceptInvitePost(acceptInviteRequest)

Accept Invite

Accept an org invite.  New users post &#x60;&#x60;token&#x60;&#x60; + &#x60;&#x60;password&#x60;&#x60; (plus optional &#x60;&#x60;name&#x60;&#x60;) to create their account and join in one step. Existing users call this endpoint with a Bearer token instead; their email must match the invite.  Concurrent accepts of the same invite are race-safe (#149): the account and membership INSERTs run inside SAVEPOINTs, so the loser of a check-then-act race collides on the unique constraint, rolls back only its own insert, and returns the same 410/409 a sequential second accept would — never an unhandled IntegrityError 500.

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { AcceptInviteApiV1AuthAcceptInvitePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  const body = {
    // AcceptInviteRequest
    acceptInviteRequest: ...,
  } satisfies AcceptInviteApiV1AuthAcceptInvitePostRequest;

  try {
    const data = await api.acceptInviteApiV1AuthAcceptInvitePost(body);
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
| **acceptInviteRequest** | [AcceptInviteRequest](AcceptInviteRequest.md) |  | |

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## authorizeApiV1AuthOidcOrgSlugProviderSlugAuthorizeGet

> any authorizeApiV1AuthOidcOrgSlugProviderSlugAuthorizeGet(orgSlug, providerSlug)

Authorize

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { AuthorizeApiV1AuthOidcOrgSlugProviderSlugAuthorizeGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new AuthApi();

  const body = {
    // string
    orgSlug: orgSlug_example,
    // string
    providerSlug: providerSlug_example,
  } satisfies AuthorizeApiV1AuthOidcOrgSlugProviderSlugAuthorizeGetRequest;

  try {
    const data = await api.authorizeApiV1AuthOidcOrgSlugProviderSlugAuthorizeGet(body);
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

**any**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## callbackApiV1AuthOidcCallbackPost

> ResponseCallbackApiV1AuthOidcCallbackPost callbackApiV1AuthOidcCallbackPost(oidcCallbackRequest)

Callback

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { CallbackApiV1AuthOidcCallbackPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new AuthApi();

  const body = {
    // OidcCallbackRequest
    oidcCallbackRequest: ...,
  } satisfies CallbackApiV1AuthOidcCallbackPostRequest;

  try {
    const data = await api.callbackApiV1AuthOidcCallbackPost(body);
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
| **oidcCallbackRequest** | [OidcCallbackRequest](OidcCallbackRequest.md) |  | |

### Return type

[**ResponseCallbackApiV1AuthOidcCallbackPost**](ResponseCallbackApiV1AuthOidcCallbackPost.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## linkIdentityApiV1AuthOidcLinkPost

> OidcLinkResponse linkIdentityApiV1AuthOidcLinkPost(oidcLinkRequest)

Link Identity

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { LinkIdentityApiV1AuthOidcLinkPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  const body = {
    // OidcLinkRequest
    oidcLinkRequest: ...,
  } satisfies LinkIdentityApiV1AuthOidcLinkPostRequest;

  try {
    const data = await api.linkIdentityApiV1AuthOidcLinkPost(body);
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
| **oidcLinkRequest** | [OidcLinkRequest](OidcLinkRequest.md) |  | |

### Return type

[**OidcLinkResponse**](OidcLinkResponse.md)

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


## listMyLinksApiV1AuthOidcLinksGet

> Array&lt;OidcLinkRead&gt; listMyLinksApiV1AuthOidcLinksGet()

List My Links

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { ListMyLinksApiV1AuthOidcLinksGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  try {
    const data = await api.listMyLinksApiV1AuthOidcLinksGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listMyOrgsApiV1AuthOrgsGet

> Array&lt;UserOrgRead&gt; listMyOrgsApiV1AuthOrgsGet()

List My Orgs

Every org the caller belongs to, with their role in each (issue #80).  Discovery surface for the org switcher: &#x60;&#x60;X-Org-Slug&#x60;&#x60; (and the WS &#x60;&#x60;?org&#x3D;&#x60;&#x60; parameter) select which of these scopes a request; without one, the first membership remains the default.

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { ListMyOrgsApiV1AuthOrgsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  try {
    const data = await api.listMyOrgsApiV1AuthOrgsGet();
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

[**Array&lt;UserOrgRead&gt;**](UserOrgRead.md)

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


## listPublicProvidersApiV1AuthOidcProvidersGet

> Array&lt;OidcPublicProvider&gt; listPublicProvidersApiV1AuthOidcProvidersGet(orgSlug)

List Public Providers

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { ListPublicProvidersApiV1AuthOidcProvidersGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new AuthApi();

  const body = {
    // string
    orgSlug: orgSlug_example,
  } satisfies ListPublicProvidersApiV1AuthOidcProvidersGetRequest;

  try {
    const data = await api.listPublicProvidersApiV1AuthOidcProvidersGet(body);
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
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## loginApiV1AuthLoginPost

> ResponseLoginApiV1AuthLoginPost loginApiV1AuthLoginPost(loginRequest)

Login

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { LoginApiV1AuthLoginPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new AuthApi();

  const body = {
    // LoginRequest
    loginRequest: ...,
  } satisfies LoginApiV1AuthLoginPostRequest;

  try {
    const data = await api.loginApiV1AuthLoginPost(body);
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
| **loginRequest** | [LoginRequest](LoginRequest.md) |  | |

### Return type

[**ResponseLoginApiV1AuthLoginPost**](ResponseLoginApiV1AuthLoginPost.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## meApiV1AuthMeGet

> MeResponse meApiV1AuthMeGet()

Me

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MeApiV1AuthMeGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  try {
    const data = await api.meApiV1AuthMeGet();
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

[**MeResponse**](MeResponse.md)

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


## mfaConfirmApiV1AuthMfaConfirmPost

> MfaConfirmResponse mfaConfirmApiV1AuthMfaConfirmPost(mfaConfirmRequest)

Mfa Confirm

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MfaConfirmApiV1AuthMfaConfirmPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  const body = {
    // MfaConfirmRequest
    mfaConfirmRequest: ...,
  } satisfies MfaConfirmApiV1AuthMfaConfirmPostRequest;

  try {
    const data = await api.mfaConfirmApiV1AuthMfaConfirmPost(body);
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
| **mfaConfirmRequest** | [MfaConfirmRequest](MfaConfirmRequest.md) |  | |

### Return type

[**MfaConfirmResponse**](MfaConfirmResponse.md)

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


## mfaDisableApiV1AuthMfaDisablePost

> any mfaDisableApiV1AuthMfaDisablePost(mfaStepUpRequest)

Mfa Disable

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MfaDisableApiV1AuthMfaDisablePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  const body = {
    // MfaStepUpRequest
    mfaStepUpRequest: ...,
  } satisfies MfaDisableApiV1AuthMfaDisablePostRequest;

  try {
    const data = await api.mfaDisableApiV1AuthMfaDisablePost(body);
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
| **mfaStepUpRequest** | [MfaStepUpRequest](MfaStepUpRequest.md) |  | |

### Return type

**any**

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


## mfaEnrollApiV1AuthMfaEnrollPost

> MfaEnrollResponse mfaEnrollApiV1AuthMfaEnrollPost()

Mfa Enroll

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MfaEnrollApiV1AuthMfaEnrollPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  try {
    const data = await api.mfaEnrollApiV1AuthMfaEnrollPost();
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

[**MfaEnrollResponse**](MfaEnrollResponse.md)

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


## mfaRegenerateBackupCodesApiV1AuthMfaBackupCodesRegeneratePost

> MfaBackupCodesResponse mfaRegenerateBackupCodesApiV1AuthMfaBackupCodesRegeneratePost(mfaStepUpRequest)

Mfa Regenerate Backup Codes

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MfaRegenerateBackupCodesApiV1AuthMfaBackupCodesRegeneratePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  const body = {
    // MfaStepUpRequest
    mfaStepUpRequest: ...,
  } satisfies MfaRegenerateBackupCodesApiV1AuthMfaBackupCodesRegeneratePostRequest;

  try {
    const data = await api.mfaRegenerateBackupCodesApiV1AuthMfaBackupCodesRegeneratePost(body);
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
| **mfaStepUpRequest** | [MfaStepUpRequest](MfaStepUpRequest.md) |  | |

### Return type

[**MfaBackupCodesResponse**](MfaBackupCodesResponse.md)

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


## mfaStatusApiV1AuthMfaStatusGet

> MfaStatusResponse mfaStatusApiV1AuthMfaStatusGet()

Mfa Status

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MfaStatusApiV1AuthMfaStatusGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  try {
    const data = await api.mfaStatusApiV1AuthMfaStatusGet();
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

[**MfaStatusResponse**](MfaStatusResponse.md)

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


## mfaVerifyApiV1AuthMfaVerifyPost

> TokenPair mfaVerifyApiV1AuthMfaVerifyPost(mfaVerifyRequest)

Mfa Verify

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MfaVerifyApiV1AuthMfaVerifyPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new AuthApi();

  const body = {
    // MfaVerifyRequest
    mfaVerifyRequest: ...,
  } satisfies MfaVerifyApiV1AuthMfaVerifyPostRequest;

  try {
    const data = await api.mfaVerifyApiV1AuthMfaVerifyPost(body);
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
| **mfaVerifyRequest** | [MfaVerifyRequest](MfaVerifyRequest.md) |  | |

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## refreshApiV1AuthRefreshPost

> TokenPair refreshApiV1AuthRefreshPost(refreshRequest)

Refresh

Exchange a refresh token for a new pair, spending the presented one.  Refresh tokens are single-use (issue #116). The presented token\&#39;s rotation row is marked consumed atomically and its replacement is minted in the same family; a row that is already consumed or revoked means the chain was replayed, so the whole family is revoked and neither the stolen token nor anything minted from it works afterwards. The subject is re-read from the database as well, so a deleted account\&#39;s tokens die with it instead of keeping their 7-day window.

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { RefreshApiV1AuthRefreshPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new AuthApi();

  const body = {
    // RefreshRequest
    refreshRequest: ...,
  } satisfies RefreshApiV1AuthRefreshPostRequest;

  try {
    const data = await api.refreshApiV1AuthRefreshPost(body);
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
| **refreshRequest** | [RefreshRequest](RefreshRequest.md) |  | |

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## registerApiV1AuthRegisterPost

> TokenPair registerApiV1AuthRegisterPost(registerRequest)

Register

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { RegisterApiV1AuthRegisterPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new AuthApi();

  const body = {
    // RegisterRequest
    registerRequest: ...,
  } satisfies RegisterApiV1AuthRegisterPostRequest;

  try {
    const data = await api.registerApiV1AuthRegisterPost(body);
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
| **registerRequest** | [RegisterRequest](RegisterRequest.md) |  | |

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## unlinkIdentityApiV1AuthOidcLinkProviderIdDelete

> unlinkIdentityApiV1AuthOidcLinkProviderIdDelete(providerId)

Unlink Identity

### Example

```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { UnlinkIdentityApiV1AuthOidcLinkProviderIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuthApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies UnlinkIdentityApiV1AuthOidcLinkProviderIdDeleteRequest;

  try {
    const data = await api.unlinkIdentityApiV1AuthOidcLinkProviderIdDelete(body);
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

