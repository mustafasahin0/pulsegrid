# pulsegrid_sdk.IncidentTemplatesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_incident_template_api_v1_incident_templates_post**](IncidentTemplatesApi.md#create_incident_template_api_v1_incident_templates_post) | **POST** /api/v1/incident-templates | Create Incident Template
[**declare_incident_from_template_api_v1_incident_templates_template_id_declare_post**](IncidentTemplatesApi.md#declare_incident_from_template_api_v1_incident_templates_template_id_declare_post) | **POST** /api/v1/incident-templates/{template_id}/declare | Declare Incident From Template
[**delete_incident_template_api_v1_incident_templates_template_id_delete**](IncidentTemplatesApi.md#delete_incident_template_api_v1_incident_templates_template_id_delete) | **DELETE** /api/v1/incident-templates/{template_id} | Delete Incident Template
[**get_incident_template_api_v1_incident_templates_template_id_get**](IncidentTemplatesApi.md#get_incident_template_api_v1_incident_templates_template_id_get) | **GET** /api/v1/incident-templates/{template_id} | Get Incident Template
[**list_incident_templates_api_v1_incident_templates_get**](IncidentTemplatesApi.md#list_incident_templates_api_v1_incident_templates_get) | **GET** /api/v1/incident-templates | List Incident Templates
[**update_incident_template_api_v1_incident_templates_template_id_patch**](IncidentTemplatesApi.md#update_incident_template_api_v1_incident_templates_template_id_patch) | **PATCH** /api/v1/incident-templates/{template_id} | Update Incident Template


# **create_incident_template_api_v1_incident_templates_post**
> IncidentTemplateRead create_incident_template_api_v1_incident_templates_post(incident_template_create_request)

Create Incident Template

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_template_create_request import IncidentTemplateCreateRequest
from pulsegrid_sdk.models.incident_template_read import IncidentTemplateRead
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
    api_instance = pulsegrid_sdk.IncidentTemplatesApi(api_client)
    incident_template_create_request = pulsegrid_sdk.IncidentTemplateCreateRequest() # IncidentTemplateCreateRequest | 

    try:
        # Create Incident Template
        api_response = api_instance.create_incident_template_api_v1_incident_templates_post(incident_template_create_request)
        print("The response of IncidentTemplatesApi->create_incident_template_api_v1_incident_templates_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentTemplatesApi->create_incident_template_api_v1_incident_templates_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_template_create_request** | [**IncidentTemplateCreateRequest**](IncidentTemplateCreateRequest.md)|  | 

### Return type

[**IncidentTemplateRead**](IncidentTemplateRead.md)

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

# **declare_incident_from_template_api_v1_incident_templates_template_id_declare_post**
> IncidentTemplateDeclareResponse declare_incident_from_template_api_v1_incident_templates_template_id_declare_post(template_id, incident_template_declare_request)

Declare Incident From Template

Open an incident from a template in one call.

Every override falls back to the template's defaults; an explicit
``message: null`` declares without an initial update. The template's
default runbook is attached as an in-progress run when it still
resolves within the org (a dangling reference — e.g. the runbook was
deleted — skips the attachment instead of failing the declare). The
``is_public`` flag applies to the initial incident update; incidents
themselves carry no public flag.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_template_declare_request import IncidentTemplateDeclareRequest
from pulsegrid_sdk.models.incident_template_declare_response import IncidentTemplateDeclareResponse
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
    api_instance = pulsegrid_sdk.IncidentTemplatesApi(api_client)
    template_id = 56 # int | 
    incident_template_declare_request = pulsegrid_sdk.IncidentTemplateDeclareRequest() # IncidentTemplateDeclareRequest | 

    try:
        # Declare Incident From Template
        api_response = api_instance.declare_incident_from_template_api_v1_incident_templates_template_id_declare_post(template_id, incident_template_declare_request)
        print("The response of IncidentTemplatesApi->declare_incident_from_template_api_v1_incident_templates_template_id_declare_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentTemplatesApi->declare_incident_from_template_api_v1_incident_templates_template_id_declare_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **template_id** | **int**|  | 
 **incident_template_declare_request** | [**IncidentTemplateDeclareRequest**](IncidentTemplateDeclareRequest.md)|  | 

### Return type

[**IncidentTemplateDeclareResponse**](IncidentTemplateDeclareResponse.md)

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

# **delete_incident_template_api_v1_incident_templates_template_id_delete**
> delete_incident_template_api_v1_incident_templates_template_id_delete(template_id)

Delete Incident Template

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
    api_instance = pulsegrid_sdk.IncidentTemplatesApi(api_client)
    template_id = 56 # int | 

    try:
        # Delete Incident Template
        api_instance.delete_incident_template_api_v1_incident_templates_template_id_delete(template_id)
    except Exception as e:
        print("Exception when calling IncidentTemplatesApi->delete_incident_template_api_v1_incident_templates_template_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **template_id** | **int**|  | 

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

# **get_incident_template_api_v1_incident_templates_template_id_get**
> IncidentTemplateRead get_incident_template_api_v1_incident_templates_template_id_get(template_id)

Get Incident Template

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_template_read import IncidentTemplateRead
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
    api_instance = pulsegrid_sdk.IncidentTemplatesApi(api_client)
    template_id = 56 # int | 

    try:
        # Get Incident Template
        api_response = api_instance.get_incident_template_api_v1_incident_templates_template_id_get(template_id)
        print("The response of IncidentTemplatesApi->get_incident_template_api_v1_incident_templates_template_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentTemplatesApi->get_incident_template_api_v1_incident_templates_template_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **template_id** | **int**|  | 

### Return type

[**IncidentTemplateRead**](IncidentTemplateRead.md)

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

# **list_incident_templates_api_v1_incident_templates_get**
> List[IncidentTemplateRead] list_incident_templates_api_v1_incident_templates_get()

List Incident Templates

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_template_read import IncidentTemplateRead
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
    api_instance = pulsegrid_sdk.IncidentTemplatesApi(api_client)

    try:
        # List Incident Templates
        api_response = api_instance.list_incident_templates_api_v1_incident_templates_get()
        print("The response of IncidentTemplatesApi->list_incident_templates_api_v1_incident_templates_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentTemplatesApi->list_incident_templates_api_v1_incident_templates_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[IncidentTemplateRead]**](IncidentTemplateRead.md)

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

# **update_incident_template_api_v1_incident_templates_template_id_patch**
> IncidentTemplateRead update_incident_template_api_v1_incident_templates_template_id_patch(template_id, incident_template_patch_request)

Update Incident Template

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_template_patch_request import IncidentTemplatePatchRequest
from pulsegrid_sdk.models.incident_template_read import IncidentTemplateRead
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
    api_instance = pulsegrid_sdk.IncidentTemplatesApi(api_client)
    template_id = 56 # int | 
    incident_template_patch_request = pulsegrid_sdk.IncidentTemplatePatchRequest() # IncidentTemplatePatchRequest | 

    try:
        # Update Incident Template
        api_response = api_instance.update_incident_template_api_v1_incident_templates_template_id_patch(template_id, incident_template_patch_request)
        print("The response of IncidentTemplatesApi->update_incident_template_api_v1_incident_templates_template_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentTemplatesApi->update_incident_template_api_v1_incident_templates_template_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **template_id** | **int**|  | 
 **incident_template_patch_request** | [**IncidentTemplatePatchRequest**](IncidentTemplatePatchRequest.md)|  | 

### Return type

[**IncidentTemplateRead**](IncidentTemplateRead.md)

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

