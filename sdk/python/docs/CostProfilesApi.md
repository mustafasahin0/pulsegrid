# pulsegrid_sdk.CostProfilesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_cost_profile_api_v1_cost_profiles_post**](CostProfilesApi.md#create_cost_profile_api_v1_cost_profiles_post) | **POST** /api/v1/cost-profiles | Create Cost Profile
[**delete_cost_profile_api_v1_cost_profiles_profile_id_delete**](CostProfilesApi.md#delete_cost_profile_api_v1_cost_profiles_profile_id_delete) | **DELETE** /api/v1/cost-profiles/{profile_id} | Delete Cost Profile
[**downtime_impact_api_v1_cost_profiles_impact_get**](CostProfilesApi.md#downtime_impact_api_v1_cost_profiles_impact_get) | **GET** /api/v1/cost-profiles/impact | Downtime Impact
[**get_cost_profile_api_v1_cost_profiles_profile_id_get**](CostProfilesApi.md#get_cost_profile_api_v1_cost_profiles_profile_id_get) | **GET** /api/v1/cost-profiles/{profile_id} | Get Cost Profile
[**list_cost_profiles_api_v1_cost_profiles_get**](CostProfilesApi.md#list_cost_profiles_api_v1_cost_profiles_get) | **GET** /api/v1/cost-profiles | List Cost Profiles
[**update_cost_profile_api_v1_cost_profiles_profile_id_patch**](CostProfilesApi.md#update_cost_profile_api_v1_cost_profiles_profile_id_patch) | **PATCH** /api/v1/cost-profiles/{profile_id} | Update Cost Profile


# **create_cost_profile_api_v1_cost_profiles_post**
> ServiceCostProfileRead create_cost_profile_api_v1_cost_profiles_post(service_cost_profile_create_request)

Create Cost Profile

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_cost_profile_create_request import ServiceCostProfileCreateRequest
from pulsegrid_sdk.models.service_cost_profile_read import ServiceCostProfileRead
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
    api_instance = pulsegrid_sdk.CostProfilesApi(api_client)
    service_cost_profile_create_request = pulsegrid_sdk.ServiceCostProfileCreateRequest() # ServiceCostProfileCreateRequest | 

    try:
        # Create Cost Profile
        api_response = api_instance.create_cost_profile_api_v1_cost_profiles_post(service_cost_profile_create_request)
        print("The response of CostProfilesApi->create_cost_profile_api_v1_cost_profiles_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CostProfilesApi->create_cost_profile_api_v1_cost_profiles_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_cost_profile_create_request** | [**ServiceCostProfileCreateRequest**](ServiceCostProfileCreateRequest.md)|  | 

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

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

# **delete_cost_profile_api_v1_cost_profiles_profile_id_delete**
> delete_cost_profile_api_v1_cost_profiles_profile_id_delete(profile_id)

Delete Cost Profile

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
    api_instance = pulsegrid_sdk.CostProfilesApi(api_client)
    profile_id = 56 # int | 

    try:
        # Delete Cost Profile
        api_instance.delete_cost_profile_api_v1_cost_profiles_profile_id_delete(profile_id)
    except Exception as e:
        print("Exception when calling CostProfilesApi->delete_cost_profile_api_v1_cost_profiles_profile_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **profile_id** | **int**|  | 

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

# **downtime_impact_api_v1_cost_profiles_impact_get**
> DowntimeImpactReport downtime_impact_api_v1_cost_profiles_impact_get(days=days)

Downtime Impact

Estimated downtime cost for incidents started in the last ``days``.

Open incidents accrue up to *now*; resolved ones stop at
``resolved_at``. USD comes from the matched profile (see the module
docstring); incidents with no matching profile count toward the
minutes but add $0. ``by_severity`` always contains the three
severity rows (zeros included), critical first.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.downtime_impact_report import DowntimeImpactReport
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
    api_instance = pulsegrid_sdk.CostProfilesApi(api_client)
    days = 30 # int |  (optional) (default to 30)

    try:
        # Downtime Impact
        api_response = api_instance.downtime_impact_api_v1_cost_profiles_impact_get(days=days)
        print("The response of CostProfilesApi->downtime_impact_api_v1_cost_profiles_impact_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CostProfilesApi->downtime_impact_api_v1_cost_profiles_impact_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**|  | [optional] [default to 30]

### Return type

[**DowntimeImpactReport**](DowntimeImpactReport.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_cost_profile_api_v1_cost_profiles_profile_id_get**
> ServiceCostProfileRead get_cost_profile_api_v1_cost_profiles_profile_id_get(profile_id)

Get Cost Profile

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_cost_profile_read import ServiceCostProfileRead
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
    api_instance = pulsegrid_sdk.CostProfilesApi(api_client)
    profile_id = 56 # int | 

    try:
        # Get Cost Profile
        api_response = api_instance.get_cost_profile_api_v1_cost_profiles_profile_id_get(profile_id)
        print("The response of CostProfilesApi->get_cost_profile_api_v1_cost_profiles_profile_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CostProfilesApi->get_cost_profile_api_v1_cost_profiles_profile_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **profile_id** | **int**|  | 

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_cost_profiles_api_v1_cost_profiles_get**
> List[ServiceCostProfileRead] list_cost_profiles_api_v1_cost_profiles_get()

List Cost Profiles

The org's cost profiles — alphabetical by name.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_cost_profile_read import ServiceCostProfileRead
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
    api_instance = pulsegrid_sdk.CostProfilesApi(api_client)

    try:
        # List Cost Profiles
        api_response = api_instance.list_cost_profiles_api_v1_cost_profiles_get()
        print("The response of CostProfilesApi->list_cost_profiles_api_v1_cost_profiles_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CostProfilesApi->list_cost_profiles_api_v1_cost_profiles_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[ServiceCostProfileRead]**](ServiceCostProfileRead.md)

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

# **update_cost_profile_api_v1_cost_profiles_profile_id_patch**
> ServiceCostProfileRead update_cost_profile_api_v1_cost_profiles_profile_id_patch(profile_id, service_cost_profile_patch_request)

Update Cost Profile

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_cost_profile_patch_request import ServiceCostProfilePatchRequest
from pulsegrid_sdk.models.service_cost_profile_read import ServiceCostProfileRead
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
    api_instance = pulsegrid_sdk.CostProfilesApi(api_client)
    profile_id = 56 # int | 
    service_cost_profile_patch_request = pulsegrid_sdk.ServiceCostProfilePatchRequest() # ServiceCostProfilePatchRequest | 

    try:
        # Update Cost Profile
        api_response = api_instance.update_cost_profile_api_v1_cost_profiles_profile_id_patch(profile_id, service_cost_profile_patch_request)
        print("The response of CostProfilesApi->update_cost_profile_api_v1_cost_profiles_profile_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CostProfilesApi->update_cost_profile_api_v1_cost_profiles_profile_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **profile_id** | **int**|  | 
 **service_cost_profile_patch_request** | [**ServiceCostProfilePatchRequest**](ServiceCostProfilePatchRequest.md)|  | 

### Return type

[**ServiceCostProfileRead**](ServiceCostProfileRead.md)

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

