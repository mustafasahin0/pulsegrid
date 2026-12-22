# pulsegrid_sdk.OrgsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_invite_api_v1_orgs_invites_post**](OrgsApi.md#create_invite_api_v1_orgs_invites_post) | **POST** /api/v1/orgs/invites | Create Invite
[**get_current_organization_api_v1_orgs_current_get**](OrgsApi.md#get_current_organization_api_v1_orgs_current_get) | **GET** /api/v1/orgs/current | Get Current Organization
[**list_org_members_api_v1_orgs_members_get**](OrgsApi.md#list_org_members_api_v1_orgs_members_get) | **GET** /api/v1/orgs/members | List Org Members
[**remove_member_api_v1_orgs_members_user_id_delete**](OrgsApi.md#remove_member_api_v1_orgs_members_user_id_delete) | **DELETE** /api/v1/orgs/members/{user_id} | Remove Member
[**update_current_organization_api_v1_orgs_current_patch**](OrgsApi.md#update_current_organization_api_v1_orgs_current_patch) | **PATCH** /api/v1/orgs/current | Update Current Organization


# **create_invite_api_v1_orgs_invites_post**
> InviteRead create_invite_api_v1_orgs_invites_post(invite_create_request)

Create Invite

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.invite_create_request import InviteCreateRequest
from pulsegrid_sdk.models.invite_read import InviteRead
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
    api_instance = pulsegrid_sdk.OrgsApi(api_client)
    invite_create_request = pulsegrid_sdk.InviteCreateRequest() # InviteCreateRequest | 

    try:
        # Create Invite
        api_response = api_instance.create_invite_api_v1_orgs_invites_post(invite_create_request)
        print("The response of OrgsApi->create_invite_api_v1_orgs_invites_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OrgsApi->create_invite_api_v1_orgs_invites_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **invite_create_request** | [**InviteCreateRequest**](InviteCreateRequest.md)|  | 

### Return type

[**InviteRead**](InviteRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_current_organization_api_v1_orgs_current_get**
> OrgRead get_current_organization_api_v1_orgs_current_get()

Get Current Organization

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.org_read import OrgRead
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
    api_instance = pulsegrid_sdk.OrgsApi(api_client)

    try:
        # Get Current Organization
        api_response = api_instance.get_current_organization_api_v1_orgs_current_get()
        print("The response of OrgsApi->get_current_organization_api_v1_orgs_current_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OrgsApi->get_current_organization_api_v1_orgs_current_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**OrgRead**](OrgRead.md)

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

# **list_org_members_api_v1_orgs_members_get**
> OrgMembersResponse list_org_members_api_v1_orgs_members_get()

List Org Members

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.org_members_response import OrgMembersResponse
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
    api_instance = pulsegrid_sdk.OrgsApi(api_client)

    try:
        # List Org Members
        api_response = api_instance.list_org_members_api_v1_orgs_members_get()
        print("The response of OrgsApi->list_org_members_api_v1_orgs_members_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OrgsApi->list_org_members_api_v1_orgs_members_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**OrgMembersResponse**](OrgMembersResponse.md)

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

# **remove_member_api_v1_orgs_members_user_id_delete**
> remove_member_api_v1_orgs_members_user_id_delete(user_id)

Remove Member

Remove a member from the caller's org (Phase 2 seat sync hook).

Scoped by both ``user_id`` and the caller's ``org_id`` — an id from
another org answers 404. Self-removal and owner removal are 400.
Seat-quantity sync runs post-commit and never fails the removal.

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
    api_instance = pulsegrid_sdk.OrgsApi(api_client)
    user_id = 56 # int | 

    try:
        # Remove Member
        api_instance.remove_member_api_v1_orgs_members_user_id_delete(user_id)
    except Exception as e:
        print("Exception when calling OrgsApi->remove_member_api_v1_orgs_members_user_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **user_id** | **int**|  | 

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

# **update_current_organization_api_v1_orgs_current_patch**
> OrgRead update_current_organization_api_v1_orgs_current_patch(org_update_request)

Update Current Organization

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.org_read import OrgRead
from pulsegrid_sdk.models.org_update_request import OrgUpdateRequest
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
    api_instance = pulsegrid_sdk.OrgsApi(api_client)
    org_update_request = pulsegrid_sdk.OrgUpdateRequest() # OrgUpdateRequest | 

    try:
        # Update Current Organization
        api_response = api_instance.update_current_organization_api_v1_orgs_current_patch(org_update_request)
        print("The response of OrgsApi->update_current_organization_api_v1_orgs_current_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OrgsApi->update_current_organization_api_v1_orgs_current_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_update_request** | [**OrgUpdateRequest**](OrgUpdateRequest.md)|  | 

### Return type

[**OrgRead**](OrgRead.md)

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

