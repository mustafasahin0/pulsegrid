# pulsegrid_sdk.ChaosDrillsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**complete_drill_api_v1_chaos_drills_drill_id_complete_post**](ChaosDrillsApi.md#complete_drill_api_v1_chaos_drills_drill_id_complete_post) | **POST** /api/v1/chaos-drills/{drill_id}/complete | Complete Drill
[**create_drill_api_v1_chaos_drills_post**](ChaosDrillsApi.md#create_drill_api_v1_chaos_drills_post) | **POST** /api/v1/chaos-drills | Create Drill
[**delete_drill_api_v1_chaos_drills_drill_id_delete**](ChaosDrillsApi.md#delete_drill_api_v1_chaos_drills_drill_id_delete) | **DELETE** /api/v1/chaos-drills/{drill_id} | Delete Drill
[**drill_summary_api_v1_chaos_drills_summary_get**](ChaosDrillsApi.md#drill_summary_api_v1_chaos_drills_summary_get) | **GET** /api/v1/chaos-drills/summary | Drill Summary
[**get_drill_api_v1_chaos_drills_drill_id_get**](ChaosDrillsApi.md#get_drill_api_v1_chaos_drills_drill_id_get) | **GET** /api/v1/chaos-drills/{drill_id} | Get Drill
[**list_drills_api_v1_chaos_drills_get**](ChaosDrillsApi.md#list_drills_api_v1_chaos_drills_get) | **GET** /api/v1/chaos-drills | List Drills
[**start_drill_api_v1_chaos_drills_drill_id_start_post**](ChaosDrillsApi.md#start_drill_api_v1_chaos_drills_drill_id_start_post) | **POST** /api/v1/chaos-drills/{drill_id}/start | Start Drill
[**update_drill_api_v1_chaos_drills_drill_id_patch**](ChaosDrillsApi.md#update_drill_api_v1_chaos_drills_drill_id_patch) | **PATCH** /api/v1/chaos-drills/{drill_id} | Update Drill


# **complete_drill_api_v1_chaos_drills_drill_id_complete_post**
> ChaosDrillRead complete_drill_api_v1_chaos_drills_drill_id_complete_post(drill_id, chaos_drill_complete_request)

Complete Drill

Record the verdict: ``running`` → ``completed``, stamp
``ended_at`` and persist ``passed`` / ``outcome_notes``.

409 when the drill is not ``running`` — completing a planned drill
would skip the exercise, and completing twice would rewrite the
verdict of a closed drill. The transition is an atomic conditional
update (the status guard rides in the UPDATE's WHERE, re-checked at
write time), so two concurrent completes cannot both win: the loser
409s and the first verdict stands.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_complete_request import ChaosDrillCompleteRequest
from pulsegrid_sdk.models.chaos_drill_read import ChaosDrillRead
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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)
    drill_id = 56 # int | 
    chaos_drill_complete_request = pulsegrid_sdk.ChaosDrillCompleteRequest() # ChaosDrillCompleteRequest | 

    try:
        # Complete Drill
        api_response = api_instance.complete_drill_api_v1_chaos_drills_drill_id_complete_post(drill_id, chaos_drill_complete_request)
        print("The response of ChaosDrillsApi->complete_drill_api_v1_chaos_drills_drill_id_complete_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->complete_drill_api_v1_chaos_drills_drill_id_complete_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 
 **chaos_drill_complete_request** | [**ChaosDrillCompleteRequest**](ChaosDrillCompleteRequest.md)|  | 

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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

# **create_drill_api_v1_chaos_drills_post**
> ChaosDrillRead create_drill_api_v1_chaos_drills_post(chaos_drill_create_request)

Create Drill

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_create_request import ChaosDrillCreateRequest
from pulsegrid_sdk.models.chaos_drill_read import ChaosDrillRead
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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)
    chaos_drill_create_request = pulsegrid_sdk.ChaosDrillCreateRequest() # ChaosDrillCreateRequest | 

    try:
        # Create Drill
        api_response = api_instance.create_drill_api_v1_chaos_drills_post(chaos_drill_create_request)
        print("The response of ChaosDrillsApi->create_drill_api_v1_chaos_drills_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->create_drill_api_v1_chaos_drills_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **chaos_drill_create_request** | [**ChaosDrillCreateRequest**](ChaosDrillCreateRequest.md)|  | 

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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

# **delete_drill_api_v1_chaos_drills_drill_id_delete**
> delete_drill_api_v1_chaos_drills_drill_id_delete(drill_id)

Delete Drill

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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)
    drill_id = 56 # int | 

    try:
        # Delete Drill
        api_instance.delete_drill_api_v1_chaos_drills_drill_id_delete(drill_id)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->delete_drill_api_v1_chaos_drills_drill_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 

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

# **drill_summary_api_v1_chaos_drills_summary_get**
> ChaosDrillSummary drill_summary_api_v1_chaos_drills_summary_get()

Drill Summary

Total drills, counts by status, and the pass rate over completed
drills (percent, one decimal; ``None`` when nothing completed yet).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_summary import ChaosDrillSummary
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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)

    try:
        # Drill Summary
        api_response = api_instance.drill_summary_api_v1_chaos_drills_summary_get()
        print("The response of ChaosDrillsApi->drill_summary_api_v1_chaos_drills_summary_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->drill_summary_api_v1_chaos_drills_summary_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**ChaosDrillSummary**](ChaosDrillSummary.md)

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

# **get_drill_api_v1_chaos_drills_drill_id_get**
> ChaosDrillRead get_drill_api_v1_chaos_drills_drill_id_get(drill_id)

Get Drill

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_read import ChaosDrillRead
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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)
    drill_id = 56 # int | 

    try:
        # Get Drill
        api_response = api_instance.get_drill_api_v1_chaos_drills_drill_id_get(drill_id)
        print("The response of ChaosDrillsApi->get_drill_api_v1_chaos_drills_drill_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->get_drill_api_v1_chaos_drills_drill_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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

# **list_drills_api_v1_chaos_drills_get**
> List[ChaosDrillRead] list_drills_api_v1_chaos_drills_get(status=status)

List Drills

The drill board — newest first, optionally filtered by status.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_read import ChaosDrillRead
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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)
    status = 'status_example' # str |  (optional)

    try:
        # List Drills
        api_response = api_instance.list_drills_api_v1_chaos_drills_get(status=status)
        print("The response of ChaosDrillsApi->list_drills_api_v1_chaos_drills_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->list_drills_api_v1_chaos_drills_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **status** | **str**|  | [optional] 

### Return type

[**List[ChaosDrillRead]**](ChaosDrillRead.md)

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

# **start_drill_api_v1_chaos_drills_drill_id_start_post**
> ChaosDrillRead start_drill_api_v1_chaos_drills_drill_id_start_post(drill_id)

Start Drill

Begin the exercise: ``planned`` → ``running``, stamp ``started_at``.

409 when the drill is not ``planned`` — re-starting a running drill
would clobber its start stamp, and a completed drill is over. The
transition is an atomic conditional update (the status guard rides in
the UPDATE's WHERE, re-checked at write time), so two concurrent
starts cannot both win: the loser 409s instead of re-stamping.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_read import ChaosDrillRead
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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)
    drill_id = 56 # int | 

    try:
        # Start Drill
        api_response = api_instance.start_drill_api_v1_chaos_drills_drill_id_start_post(drill_id)
        print("The response of ChaosDrillsApi->start_drill_api_v1_chaos_drills_drill_id_start_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->start_drill_api_v1_chaos_drills_drill_id_start_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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

# **update_drill_api_v1_chaos_drills_drill_id_patch**
> ChaosDrillRead update_drill_api_v1_chaos_drills_drill_id_patch(drill_id, chaos_drill_patch_request)

Update Drill

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_patch_request import ChaosDrillPatchRequest
from pulsegrid_sdk.models.chaos_drill_read import ChaosDrillRead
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
    api_instance = pulsegrid_sdk.ChaosDrillsApi(api_client)
    drill_id = 56 # int | 
    chaos_drill_patch_request = pulsegrid_sdk.ChaosDrillPatchRequest() # ChaosDrillPatchRequest | 

    try:
        # Update Drill
        api_response = api_instance.update_drill_api_v1_chaos_drills_drill_id_patch(drill_id, chaos_drill_patch_request)
        print("The response of ChaosDrillsApi->update_drill_api_v1_chaos_drills_drill_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ChaosDrillsApi->update_drill_api_v1_chaos_drills_drill_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 
 **chaos_drill_patch_request** | [**ChaosDrillPatchRequest**](ChaosDrillPatchRequest.md)|  | 

### Return type

[**ChaosDrillRead**](ChaosDrillRead.md)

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

