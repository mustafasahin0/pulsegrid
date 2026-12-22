# pulsegrid_sdk.AuthApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**accept_invite_api_v1_auth_accept_invite_post**](AuthApi.md#accept_invite_api_v1_auth_accept_invite_post) | **POST** /api/v1/auth/accept-invite | Accept Invite
[**authorize_api_v1_auth_oidc_org_slug_provider_slug_authorize_get**](AuthApi.md#authorize_api_v1_auth_oidc_org_slug_provider_slug_authorize_get) | **GET** /api/v1/auth/oidc/{org_slug}/{provider_slug}/authorize | Authorize
[**callback_api_v1_auth_oidc_callback_post**](AuthApi.md#callback_api_v1_auth_oidc_callback_post) | **POST** /api/v1/auth/oidc/callback | Callback
[**link_identity_api_v1_auth_oidc_link_post**](AuthApi.md#link_identity_api_v1_auth_oidc_link_post) | **POST** /api/v1/auth/oidc/link | Link Identity
[**list_my_links_api_v1_auth_oidc_links_get**](AuthApi.md#list_my_links_api_v1_auth_oidc_links_get) | **GET** /api/v1/auth/oidc/links | List My Links
[**list_my_orgs_api_v1_auth_orgs_get**](AuthApi.md#list_my_orgs_api_v1_auth_orgs_get) | **GET** /api/v1/auth/orgs | List My Orgs
[**list_public_providers_api_v1_auth_oidc_providers_get**](AuthApi.md#list_public_providers_api_v1_auth_oidc_providers_get) | **GET** /api/v1/auth/oidc/providers | List Public Providers
[**login_api_v1_auth_login_post**](AuthApi.md#login_api_v1_auth_login_post) | **POST** /api/v1/auth/login | Login
[**me_api_v1_auth_me_get**](AuthApi.md#me_api_v1_auth_me_get) | **GET** /api/v1/auth/me | Me
[**mfa_confirm_api_v1_auth_mfa_confirm_post**](AuthApi.md#mfa_confirm_api_v1_auth_mfa_confirm_post) | **POST** /api/v1/auth/mfa/confirm | Mfa Confirm
[**mfa_disable_api_v1_auth_mfa_disable_post**](AuthApi.md#mfa_disable_api_v1_auth_mfa_disable_post) | **POST** /api/v1/auth/mfa/disable | Mfa Disable
[**mfa_enroll_api_v1_auth_mfa_enroll_post**](AuthApi.md#mfa_enroll_api_v1_auth_mfa_enroll_post) | **POST** /api/v1/auth/mfa/enroll | Mfa Enroll
[**mfa_regenerate_backup_codes_api_v1_auth_mfa_backup_codes_regenerate_post**](AuthApi.md#mfa_regenerate_backup_codes_api_v1_auth_mfa_backup_codes_regenerate_post) | **POST** /api/v1/auth/mfa/backup-codes/regenerate | Mfa Regenerate Backup Codes
[**mfa_status_api_v1_auth_mfa_status_get**](AuthApi.md#mfa_status_api_v1_auth_mfa_status_get) | **GET** /api/v1/auth/mfa/status | Mfa Status
[**mfa_verify_api_v1_auth_mfa_verify_post**](AuthApi.md#mfa_verify_api_v1_auth_mfa_verify_post) | **POST** /api/v1/auth/mfa/verify | Mfa Verify
[**refresh_api_v1_auth_refresh_post**](AuthApi.md#refresh_api_v1_auth_refresh_post) | **POST** /api/v1/auth/refresh | Refresh
[**register_api_v1_auth_register_post**](AuthApi.md#register_api_v1_auth_register_post) | **POST** /api/v1/auth/register | Register
[**unlink_identity_api_v1_auth_oidc_link_provider_id_delete**](AuthApi.md#unlink_identity_api_v1_auth_oidc_link_provider_id_delete) | **DELETE** /api/v1/auth/oidc/link/{provider_id} | Unlink Identity


# **accept_invite_api_v1_auth_accept_invite_post**
> TokenPair accept_invite_api_v1_auth_accept_invite_post(accept_invite_request)

Accept Invite

Accept an org invite.

New users post ``token`` + ``password`` (plus optional ``name``) to create
their account and join in one step. Existing users call this endpoint with
a Bearer token instead; their email must match the invite.

Concurrent accepts of the same invite are race-safe (#149): the account
and membership INSERTs run inside SAVEPOINTs, so the loser of a
check-then-act race collides on the unique constraint, rolls back only
its own insert, and returns the same 410/409 a sequential second accept
would — never an unhandled IntegrityError 500.

### Example

* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.accept_invite_request import AcceptInviteRequest
from pulsegrid_sdk.models.token_pair import TokenPair
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    accept_invite_request = pulsegrid_sdk.AcceptInviteRequest() # AcceptInviteRequest | 

    try:
        # Accept Invite
        api_response = api_instance.accept_invite_api_v1_auth_accept_invite_post(accept_invite_request)
        print("The response of AuthApi->accept_invite_api_v1_auth_accept_invite_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->accept_invite_api_v1_auth_accept_invite_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **accept_invite_request** | [**AcceptInviteRequest**](AcceptInviteRequest.md)|  | 

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

[OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **authorize_api_v1_auth_oidc_org_slug_provider_slug_authorize_get**
> object authorize_api_v1_auth_oidc_org_slug_provider_slug_authorize_get(org_slug, provider_slug)

Authorize

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    org_slug = 'org_slug_example' # str | 
    provider_slug = 'provider_slug_example' # str | 

    try:
        # Authorize
        api_response = api_instance.authorize_api_v1_auth_oidc_org_slug_provider_slug_authorize_get(org_slug, provider_slug)
        print("The response of AuthApi->authorize_api_v1_auth_oidc_org_slug_provider_slug_authorize_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->authorize_api_v1_auth_oidc_org_slug_provider_slug_authorize_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_slug** | **str**|  | 
 **provider_slug** | **str**|  | 

### Return type

**object**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **callback_api_v1_auth_oidc_callback_post**
> ResponseCallbackApiV1AuthOidcCallbackPost callback_api_v1_auth_oidc_callback_post(oidc_callback_request)

Callback

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_callback_request import OidcCallbackRequest
from pulsegrid_sdk.models.response_callback_api_v1_auth_oidc_callback_post import ResponseCallbackApiV1AuthOidcCallbackPost
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    oidc_callback_request = pulsegrid_sdk.OidcCallbackRequest() # OidcCallbackRequest | 

    try:
        # Callback
        api_response = api_instance.callback_api_v1_auth_oidc_callback_post(oidc_callback_request)
        print("The response of AuthApi->callback_api_v1_auth_oidc_callback_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->callback_api_v1_auth_oidc_callback_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **oidc_callback_request** | [**OidcCallbackRequest**](OidcCallbackRequest.md)|  | 

### Return type

[**ResponseCallbackApiV1AuthOidcCallbackPost**](ResponseCallbackApiV1AuthOidcCallbackPost.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **link_identity_api_v1_auth_oidc_link_post**
> OidcLinkResponse link_identity_api_v1_auth_oidc_link_post(oidc_link_request)

Link Identity

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_link_request import OidcLinkRequest
from pulsegrid_sdk.models.oidc_link_response import OidcLinkResponse
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    oidc_link_request = pulsegrid_sdk.OidcLinkRequest() # OidcLinkRequest | 

    try:
        # Link Identity
        api_response = api_instance.link_identity_api_v1_auth_oidc_link_post(oidc_link_request)
        print("The response of AuthApi->link_identity_api_v1_auth_oidc_link_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->link_identity_api_v1_auth_oidc_link_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **oidc_link_request** | [**OidcLinkRequest**](OidcLinkRequest.md)|  | 

### Return type

[**OidcLinkResponse**](OidcLinkResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_my_links_api_v1_auth_oidc_links_get**
> List[OidcLinkRead] list_my_links_api_v1_auth_oidc_links_get()

List My Links

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_link_read import OidcLinkRead
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)

    try:
        # List My Links
        api_response = api_instance.list_my_links_api_v1_auth_oidc_links_get()
        print("The response of AuthApi->list_my_links_api_v1_auth_oidc_links_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->list_my_links_api_v1_auth_oidc_links_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[OidcLinkRead]**](OidcLinkRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_my_orgs_api_v1_auth_orgs_get**
> List[UserOrgRead] list_my_orgs_api_v1_auth_orgs_get()

List My Orgs

Every org the caller belongs to, with their role in each (issue #80).

Discovery surface for the org switcher: ``X-Org-Slug`` (and the WS
``?org=`` parameter) select which of these scopes a request; without
one, the first membership remains the default.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.user_org_read import UserOrgRead
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)

    try:
        # List My Orgs
        api_response = api_instance.list_my_orgs_api_v1_auth_orgs_get()
        print("The response of AuthApi->list_my_orgs_api_v1_auth_orgs_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->list_my_orgs_api_v1_auth_orgs_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[UserOrgRead]**](UserOrgRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_public_providers_api_v1_auth_oidc_providers_get**
> List[OidcPublicProvider] list_public_providers_api_v1_auth_oidc_providers_get(org_slug)

List Public Providers

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_public_provider import OidcPublicProvider
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    org_slug = 'org_slug_example' # str | 

    try:
        # List Public Providers
        api_response = api_instance.list_public_providers_api_v1_auth_oidc_providers_get(org_slug)
        print("The response of AuthApi->list_public_providers_api_v1_auth_oidc_providers_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->list_public_providers_api_v1_auth_oidc_providers_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_slug** | **str**|  | 

### Return type

[**List[OidcPublicProvider]**](OidcPublicProvider.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **login_api_v1_auth_login_post**
> ResponseLoginApiV1AuthLoginPost login_api_v1_auth_login_post(login_request)

Login

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.login_request import LoginRequest
from pulsegrid_sdk.models.response_login_api_v1_auth_login_post import ResponseLoginApiV1AuthLoginPost
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    login_request = pulsegrid_sdk.LoginRequest() # LoginRequest | 

    try:
        # Login
        api_response = api_instance.login_api_v1_auth_login_post(login_request)
        print("The response of AuthApi->login_api_v1_auth_login_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->login_api_v1_auth_login_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **login_request** | [**LoginRequest**](LoginRequest.md)|  | 

### Return type

[**ResponseLoginApiV1AuthLoginPost**](ResponseLoginApiV1AuthLoginPost.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **me_api_v1_auth_me_get**
> MeResponse me_api_v1_auth_me_get()

Me

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.me_response import MeResponse
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)

    try:
        # Me
        api_response = api_instance.me_api_v1_auth_me_get()
        print("The response of AuthApi->me_api_v1_auth_me_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->me_api_v1_auth_me_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**MeResponse**](MeResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_confirm_api_v1_auth_mfa_confirm_post**
> MfaConfirmResponse mfa_confirm_api_v1_auth_mfa_confirm_post(mfa_confirm_request)

Mfa Confirm

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_confirm_request import MfaConfirmRequest
from pulsegrid_sdk.models.mfa_confirm_response import MfaConfirmResponse
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    mfa_confirm_request = pulsegrid_sdk.MfaConfirmRequest() # MfaConfirmRequest | 

    try:
        # Mfa Confirm
        api_response = api_instance.mfa_confirm_api_v1_auth_mfa_confirm_post(mfa_confirm_request)
        print("The response of AuthApi->mfa_confirm_api_v1_auth_mfa_confirm_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->mfa_confirm_api_v1_auth_mfa_confirm_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **mfa_confirm_request** | [**MfaConfirmRequest**](MfaConfirmRequest.md)|  | 

### Return type

[**MfaConfirmResponse**](MfaConfirmResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_disable_api_v1_auth_mfa_disable_post**
> object mfa_disable_api_v1_auth_mfa_disable_post(mfa_step_up_request)

Mfa Disable

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_step_up_request import MfaStepUpRequest
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    mfa_step_up_request = pulsegrid_sdk.MfaStepUpRequest() # MfaStepUpRequest | 

    try:
        # Mfa Disable
        api_response = api_instance.mfa_disable_api_v1_auth_mfa_disable_post(mfa_step_up_request)
        print("The response of AuthApi->mfa_disable_api_v1_auth_mfa_disable_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->mfa_disable_api_v1_auth_mfa_disable_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **mfa_step_up_request** | [**MfaStepUpRequest**](MfaStepUpRequest.md)|  | 

### Return type

**object**

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_enroll_api_v1_auth_mfa_enroll_post**
> MfaEnrollResponse mfa_enroll_api_v1_auth_mfa_enroll_post()

Mfa Enroll

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_enroll_response import MfaEnrollResponse
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)

    try:
        # Mfa Enroll
        api_response = api_instance.mfa_enroll_api_v1_auth_mfa_enroll_post()
        print("The response of AuthApi->mfa_enroll_api_v1_auth_mfa_enroll_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->mfa_enroll_api_v1_auth_mfa_enroll_post: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**MfaEnrollResponse**](MfaEnrollResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_regenerate_backup_codes_api_v1_auth_mfa_backup_codes_regenerate_post**
> MfaBackupCodesResponse mfa_regenerate_backup_codes_api_v1_auth_mfa_backup_codes_regenerate_post(mfa_step_up_request)

Mfa Regenerate Backup Codes

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_backup_codes_response import MfaBackupCodesResponse
from pulsegrid_sdk.models.mfa_step_up_request import MfaStepUpRequest
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    mfa_step_up_request = pulsegrid_sdk.MfaStepUpRequest() # MfaStepUpRequest | 

    try:
        # Mfa Regenerate Backup Codes
        api_response = api_instance.mfa_regenerate_backup_codes_api_v1_auth_mfa_backup_codes_regenerate_post(mfa_step_up_request)
        print("The response of AuthApi->mfa_regenerate_backup_codes_api_v1_auth_mfa_backup_codes_regenerate_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->mfa_regenerate_backup_codes_api_v1_auth_mfa_backup_codes_regenerate_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **mfa_step_up_request** | [**MfaStepUpRequest**](MfaStepUpRequest.md)|  | 

### Return type

[**MfaBackupCodesResponse**](MfaBackupCodesResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_status_api_v1_auth_mfa_status_get**
> MfaStatusResponse mfa_status_api_v1_auth_mfa_status_get()

Mfa Status

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_status_response import MfaStatusResponse
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)

    try:
        # Mfa Status
        api_response = api_instance.mfa_status_api_v1_auth_mfa_status_get()
        print("The response of AuthApi->mfa_status_api_v1_auth_mfa_status_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->mfa_status_api_v1_auth_mfa_status_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**MfaStatusResponse**](MfaStatusResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_verify_api_v1_auth_mfa_verify_post**
> TokenPair mfa_verify_api_v1_auth_mfa_verify_post(mfa_verify_request)

Mfa Verify

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_verify_request import MfaVerifyRequest
from pulsegrid_sdk.models.token_pair import TokenPair
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    mfa_verify_request = pulsegrid_sdk.MfaVerifyRequest() # MfaVerifyRequest | 

    try:
        # Mfa Verify
        api_response = api_instance.mfa_verify_api_v1_auth_mfa_verify_post(mfa_verify_request)
        print("The response of AuthApi->mfa_verify_api_v1_auth_mfa_verify_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->mfa_verify_api_v1_auth_mfa_verify_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **mfa_verify_request** | [**MfaVerifyRequest**](MfaVerifyRequest.md)|  | 

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **refresh_api_v1_auth_refresh_post**
> TokenPair refresh_api_v1_auth_refresh_post(refresh_request)

Refresh

Exchange a refresh token for a new pair, spending the presented one.

Refresh tokens are single-use (issue #116). The presented token's rotation
row is marked consumed atomically and its replacement is minted in the
same family; a row that is already consumed or revoked means the chain was
replayed, so the whole family is revoked and neither the stolen token nor
anything minted from it works afterwards. The subject is re-read from the
database as well, so a deleted account's tokens die with it instead of
keeping their 7-day window.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.refresh_request import RefreshRequest
from pulsegrid_sdk.models.token_pair import TokenPair
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    refresh_request = pulsegrid_sdk.RefreshRequest() # RefreshRequest | 

    try:
        # Refresh
        api_response = api_instance.refresh_api_v1_auth_refresh_post(refresh_request)
        print("The response of AuthApi->refresh_api_v1_auth_refresh_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->refresh_api_v1_auth_refresh_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **refresh_request** | [**RefreshRequest**](RefreshRequest.md)|  | 

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **register_api_v1_auth_register_post**
> TokenPair register_api_v1_auth_register_post(register_request)

Register

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.register_request import RegisterRequest
from pulsegrid_sdk.models.token_pair import TokenPair
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    register_request = pulsegrid_sdk.RegisterRequest() # RegisterRequest | 

    try:
        # Register
        api_response = api_instance.register_api_v1_auth_register_post(register_request)
        print("The response of AuthApi->register_api_v1_auth_register_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuthApi->register_api_v1_auth_register_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **register_request** | [**RegisterRequest**](RegisterRequest.md)|  | 

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **unlink_identity_api_v1_auth_oidc_link_provider_id_delete**
> unlink_identity_api_v1_auth_oidc_link_provider_id_delete(provider_id)

Unlink Identity

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AuthApi(api_client)
    provider_id = 56 # int | 

    try:
        # Unlink Identity
        api_instance.unlink_identity_api_v1_auth_oidc_link_provider_id_delete(provider_id)
    except Exception as e:
        print("Exception when calling AuthApi->unlink_identity_api_v1_auth_oidc_link_provider_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **provider_id** | **int**|  | 

### Return type

void (empty response body)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

