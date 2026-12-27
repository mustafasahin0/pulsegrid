# pulsegrid_sdk.CrateApiOrgsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_invite**](CrateApiOrgsApi.md#create_invite) | **POST** /api/v1/orgs/invites | 
[**get_current_organization**](CrateApiOrgsApi.md#get_current_organization) | **GET** /api/v1/orgs/current | 
[**list_org_members**](CrateApiOrgsApi.md#list_org_members) | **GET** /api/v1/orgs/members | 
[**remove_org_member**](CrateApiOrgsApi.md#remove_org_member) | **DELETE** /api/v1/orgs/members/{user_id} | 
[**update_current_organization**](CrateApiOrgsApi.md#update_current_organization) | **PATCH** /api/v1/orgs/current | 


# **create_invite**
> InviteRead create_invite(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.invite_read import InviteRead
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
    api_instance = pulsegrid_sdk.CrateApiOrgsApi(api_client)
    body = None # object | InviteCreateRequest

    try:
        api_response = api_instance.create_invite(body)
        print("The response of CrateApiOrgsApi->create_invite:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiOrgsApi->create_invite: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| InviteCreateRequest | 

### Return type

[**InviteRead**](InviteRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Invite (token shown once) |  -  |
**400** | Email is already a member |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin, or API-key principal |  -  |
**409** | A pending invite for this email already exists |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_current_organization**
> OrgRead get_current_organization()

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiOrgsApi(api_client)

    try:
        api_response = api_instance.get_current_organization()
        print("The response of CrateApiOrgsApi->get_current_organization:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiOrgsApi->get_current_organization: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**OrgRead**](OrgRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Current organization |  -  |
**401** | Unauthorized |  -  |
**404** | Organization not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_org_members**
> OrgMembersResponse list_org_members()

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiOrgsApi(api_client)

    try:
        api_response = api_instance.list_org_members()
        print("The response of CrateApiOrgsApi->list_org_members:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiOrgsApi->list_org_members: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**OrgMembersResponse**](OrgMembersResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Members and pending invites |  -  |
**401** | Unauthorized |  -  |
**403** | API-key principal |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **remove_org_member**
> remove_org_member(user_id)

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
    api_instance = pulsegrid_sdk.CrateApiOrgsApi(api_client)
    user_id = 56 # int | Member user id

    try:
        api_instance.remove_org_member(user_id)
    except Exception as e:
        print("Exception when calling CrateApiOrgsApi->remove_org_member: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **user_id** | **int**| Member user id | 

### Return type

void (empty response body)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Member removed |  -  |
**400** | Cannot remove yourself or an owner |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin, or API-key principal |  -  |
**404** | Member not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_current_organization**
> OrgRead update_current_organization(body)

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiOrgsApi(api_client)
    body = None # object | OrgUpdateRequest

    try:
        api_response = api_instance.update_current_organization(body)
        print("The response of CrateApiOrgsApi->update_current_organization:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiOrgsApi->update_current_organization: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| OrgUpdateRequest | 

### Return type

[**OrgRead**](OrgRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated organization |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin, or API-key principal |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

