# pulsegrid_sdk.RunbooksApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**attach_incident_runbook_api_v1_incidents_incident_id_runbooks_runbook_id_attach_post**](RunbooksApi.md#attach_incident_runbook_api_v1_incidents_incident_id_runbooks_runbook_id_attach_post) | **POST** /api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach | Attach Incident Runbook
[**create_runbook_api_v1_runbooks_post**](RunbooksApi.md#create_runbook_api_v1_runbooks_post) | **POST** /api/v1/runbooks | Create Runbook
[**delete_runbook_api_v1_runbooks_runbook_id_delete**](RunbooksApi.md#delete_runbook_api_v1_runbooks_runbook_id_delete) | **DELETE** /api/v1/runbooks/{runbook_id} | Delete Runbook
[**get_runbook_api_v1_runbooks_runbook_id_get**](RunbooksApi.md#get_runbook_api_v1_runbooks_runbook_id_get) | **GET** /api/v1/runbooks/{runbook_id} | Get Runbook
[**list_incident_runbooks_api_v1_incidents_incident_id_runbooks_get**](RunbooksApi.md#list_incident_runbooks_api_v1_incidents_incident_id_runbooks_get) | **GET** /api/v1/incidents/{incident_id}/runbooks | List Incident Runbooks
[**list_runbooks_api_v1_runbooks_get**](RunbooksApi.md#list_runbooks_api_v1_runbooks_get) | **GET** /api/v1/runbooks | List Runbooks
[**update_incident_runbook_run_api_v1_incidents_incident_id_runbooks_run_id_patch**](RunbooksApi.md#update_incident_runbook_run_api_v1_incidents_incident_id_runbooks_run_id_patch) | **PATCH** /api/v1/incidents/{incident_id}/runbooks/{run_id} | Update Incident Runbook Run
[**update_runbook_api_v1_runbooks_runbook_id_patch**](RunbooksApi.md#update_runbook_api_v1_runbooks_runbook_id_patch) | **PATCH** /api/v1/runbooks/{runbook_id} | Update Runbook


# **attach_incident_runbook_api_v1_incidents_incident_id_runbooks_runbook_id_attach_post**
> IncidentRunbookRunRead attach_incident_runbook_api_v1_incidents_incident_id_runbooks_runbook_id_attach_post(incident_id, runbook_id)

Attach Incident Runbook

Attach a runbook to an incident and start a run (409 if already on).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_runbook_run_read import IncidentRunbookRunRead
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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)
    incident_id = 56 # int | 
    runbook_id = 56 # int | 

    try:
        # Attach Incident Runbook
        api_response = api_instance.attach_incident_runbook_api_v1_incidents_incident_id_runbooks_runbook_id_attach_post(incident_id, runbook_id)
        print("The response of RunbooksApi->attach_incident_runbook_api_v1_incidents_incident_id_runbooks_runbook_id_attach_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RunbooksApi->attach_incident_runbook_api_v1_incidents_incident_id_runbooks_runbook_id_attach_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **runbook_id** | **int**|  | 

### Return type

[**IncidentRunbookRunRead**](IncidentRunbookRunRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **create_runbook_api_v1_runbooks_post**
> RunbookRead create_runbook_api_v1_runbooks_post(runbook_create_request)

Create Runbook

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.runbook_create_request import RunbookCreateRequest
from pulsegrid_sdk.models.runbook_read import RunbookRead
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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)
    runbook_create_request = pulsegrid_sdk.RunbookCreateRequest() # RunbookCreateRequest | 

    try:
        # Create Runbook
        api_response = api_instance.create_runbook_api_v1_runbooks_post(runbook_create_request)
        print("The response of RunbooksApi->create_runbook_api_v1_runbooks_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RunbooksApi->create_runbook_api_v1_runbooks_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **runbook_create_request** | [**RunbookCreateRequest**](RunbookCreateRequest.md)|  | 

### Return type

[**RunbookRead**](RunbookRead.md)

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

# **delete_runbook_api_v1_runbooks_runbook_id_delete**
> delete_runbook_api_v1_runbooks_runbook_id_delete(runbook_id)

Delete Runbook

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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)
    runbook_id = 56 # int | 

    try:
        # Delete Runbook
        api_instance.delete_runbook_api_v1_runbooks_runbook_id_delete(runbook_id)
    except Exception as e:
        print("Exception when calling RunbooksApi->delete_runbook_api_v1_runbooks_runbook_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **runbook_id** | **int**|  | 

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

# **get_runbook_api_v1_runbooks_runbook_id_get**
> RunbookRead get_runbook_api_v1_runbooks_runbook_id_get(runbook_id)

Get Runbook

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.runbook_read import RunbookRead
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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)
    runbook_id = 56 # int | 

    try:
        # Get Runbook
        api_response = api_instance.get_runbook_api_v1_runbooks_runbook_id_get(runbook_id)
        print("The response of RunbooksApi->get_runbook_api_v1_runbooks_runbook_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RunbooksApi->get_runbook_api_v1_runbooks_runbook_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **runbook_id** | **int**|  | 

### Return type

[**RunbookRead**](RunbookRead.md)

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

# **list_incident_runbooks_api_v1_incidents_incident_id_runbooks_get**
> List[IncidentRunbookRunRead] list_incident_runbooks_api_v1_incidents_incident_id_runbooks_get(incident_id)

List Incident Runbooks

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_runbook_run_read import IncidentRunbookRunRead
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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)
    incident_id = 56 # int | 

    try:
        # List Incident Runbooks
        api_response = api_instance.list_incident_runbooks_api_v1_incidents_incident_id_runbooks_get(incident_id)
        print("The response of RunbooksApi->list_incident_runbooks_api_v1_incidents_incident_id_runbooks_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RunbooksApi->list_incident_runbooks_api_v1_incidents_incident_id_runbooks_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**List[IncidentRunbookRunRead]**](IncidentRunbookRunRead.md)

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

# **list_runbooks_api_v1_runbooks_get**
> List[RunbookRead] list_runbooks_api_v1_runbooks_get()

List Runbooks

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.runbook_read import RunbookRead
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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)

    try:
        # List Runbooks
        api_response = api_instance.list_runbooks_api_v1_runbooks_get()
        print("The response of RunbooksApi->list_runbooks_api_v1_runbooks_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RunbooksApi->list_runbooks_api_v1_runbooks_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[RunbookRead]**](RunbookRead.md)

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

# **update_incident_runbook_run_api_v1_incidents_incident_id_runbooks_run_id_patch**
> IncidentRunbookRunRead update_incident_runbook_run_api_v1_incidents_incident_id_runbooks_run_id_patch(incident_id, run_id, incident_runbook_run_patch_request)

Update Incident Runbook Run

Check steps off / uncheck them, or flip the run's status.

Completing every step auto-completes the run and stamps
``completed_at``; moving the status away from ``completed`` clears the
stamp again.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_runbook_run_patch_request import IncidentRunbookRunPatchRequest
from pulsegrid_sdk.models.incident_runbook_run_read import IncidentRunbookRunRead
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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)
    incident_id = 56 # int | 
    run_id = 56 # int | 
    incident_runbook_run_patch_request = pulsegrid_sdk.IncidentRunbookRunPatchRequest() # IncidentRunbookRunPatchRequest | 

    try:
        # Update Incident Runbook Run
        api_response = api_instance.update_incident_runbook_run_api_v1_incidents_incident_id_runbooks_run_id_patch(incident_id, run_id, incident_runbook_run_patch_request)
        print("The response of RunbooksApi->update_incident_runbook_run_api_v1_incidents_incident_id_runbooks_run_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RunbooksApi->update_incident_runbook_run_api_v1_incidents_incident_id_runbooks_run_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **run_id** | **int**|  | 
 **incident_runbook_run_patch_request** | [**IncidentRunbookRunPatchRequest**](IncidentRunbookRunPatchRequest.md)|  | 

### Return type

[**IncidentRunbookRunRead**](IncidentRunbookRunRead.md)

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

# **update_runbook_api_v1_runbooks_runbook_id_patch**
> RunbookRead update_runbook_api_v1_runbooks_runbook_id_patch(runbook_id, runbook_patch_request)

Update Runbook

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.runbook_patch_request import RunbookPatchRequest
from pulsegrid_sdk.models.runbook_read import RunbookRead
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
    api_instance = pulsegrid_sdk.RunbooksApi(api_client)
    runbook_id = 56 # int | 
    runbook_patch_request = pulsegrid_sdk.RunbookPatchRequest() # RunbookPatchRequest | 

    try:
        # Update Runbook
        api_response = api_instance.update_runbook_api_v1_runbooks_runbook_id_patch(runbook_id, runbook_patch_request)
        print("The response of RunbooksApi->update_runbook_api_v1_runbooks_runbook_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RunbooksApi->update_runbook_api_v1_runbooks_runbook_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **runbook_id** | **int**|  | 
 **runbook_patch_request** | [**RunbookPatchRequest**](RunbookPatchRequest.md)|  | 

### Return type

[**RunbookRead**](RunbookRead.md)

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

