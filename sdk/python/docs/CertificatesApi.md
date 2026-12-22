# pulsegrid_sdk.CertificatesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_certificate_api_v1_certificates_post**](CertificatesApi.md#create_certificate_api_v1_certificates_post) | **POST** /api/v1/certificates | Create Certificate
[**delete_certificate_api_v1_certificates_certificate_id_delete**](CertificatesApi.md#delete_certificate_api_v1_certificates_certificate_id_delete) | **DELETE** /api/v1/certificates/{certificate_id} | Delete Certificate
[**get_certificate_api_v1_certificates_certificate_id_get**](CertificatesApi.md#get_certificate_api_v1_certificates_certificate_id_get) | **GET** /api/v1/certificates/{certificate_id} | Get Certificate
[**list_certificates_api_v1_certificates_get**](CertificatesApi.md#list_certificates_api_v1_certificates_get) | **GET** /api/v1/certificates | List Certificates
[**list_expiring_certificates_api_v1_certificates_expiring_get**](CertificatesApi.md#list_expiring_certificates_api_v1_certificates_expiring_get) | **GET** /api/v1/certificates/expiring | List Expiring Certificates
[**record_certificate_check_api_v1_certificates_certificate_id_record_check_post**](CertificatesApi.md#record_certificate_check_api_v1_certificates_certificate_id_record_check_post) | **POST** /api/v1/certificates/{certificate_id}/record-check | Record Certificate Check
[**update_certificate_api_v1_certificates_certificate_id_patch**](CertificatesApi.md#update_certificate_api_v1_certificates_certificate_id_patch) | **PATCH** /api/v1/certificates/{certificate_id} | Update Certificate


# **create_certificate_api_v1_certificates_post**
> CertificateRead create_certificate_api_v1_certificates_post(certificate_create_request)

Create Certificate

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.certificate_create_request import CertificateCreateRequest
from pulsegrid_sdk.models.certificate_read import CertificateRead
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
    api_instance = pulsegrid_sdk.CertificatesApi(api_client)
    certificate_create_request = pulsegrid_sdk.CertificateCreateRequest() # CertificateCreateRequest | 

    try:
        # Create Certificate
        api_response = api_instance.create_certificate_api_v1_certificates_post(certificate_create_request)
        print("The response of CertificatesApi->create_certificate_api_v1_certificates_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CertificatesApi->create_certificate_api_v1_certificates_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **certificate_create_request** | [**CertificateCreateRequest**](CertificateCreateRequest.md)|  | 

### Return type

[**CertificateRead**](CertificateRead.md)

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

# **delete_certificate_api_v1_certificates_certificate_id_delete**
> delete_certificate_api_v1_certificates_certificate_id_delete(certificate_id)

Delete Certificate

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
    api_instance = pulsegrid_sdk.CertificatesApi(api_client)
    certificate_id = 56 # int | 

    try:
        # Delete Certificate
        api_instance.delete_certificate_api_v1_certificates_certificate_id_delete(certificate_id)
    except Exception as e:
        print("Exception when calling CertificatesApi->delete_certificate_api_v1_certificates_certificate_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **certificate_id** | **int**|  | 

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

# **get_certificate_api_v1_certificates_certificate_id_get**
> CertificateRead get_certificate_api_v1_certificates_certificate_id_get(certificate_id)

Get Certificate

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.certificate_read import CertificateRead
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
    api_instance = pulsegrid_sdk.CertificatesApi(api_client)
    certificate_id = 56 # int | 

    try:
        # Get Certificate
        api_response = api_instance.get_certificate_api_v1_certificates_certificate_id_get(certificate_id)
        print("The response of CertificatesApi->get_certificate_api_v1_certificates_certificate_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CertificatesApi->get_certificate_api_v1_certificates_certificate_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **certificate_id** | **int**|  | 

### Return type

[**CertificateRead**](CertificateRead.md)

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

# **list_certificates_api_v1_certificates_get**
> List[CertificateRead] list_certificates_api_v1_certificates_get(status=status)

List Certificates

The inventory — alphabetical by hostname, optionally filtered by
status (``valid`` / ``expiring_soon`` / ``expired``).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.certificate_read import CertificateRead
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
    api_instance = pulsegrid_sdk.CertificatesApi(api_client)
    status = 'status_example' # str |  (optional)

    try:
        # List Certificates
        api_response = api_instance.list_certificates_api_v1_certificates_get(status=status)
        print("The response of CertificatesApi->list_certificates_api_v1_certificates_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CertificatesApi->list_certificates_api_v1_certificates_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **status** | **str**|  | [optional] 

### Return type

[**List[CertificateRead]**](CertificateRead.md)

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

# **list_expiring_certificates_api_v1_certificates_expiring_get**
> List[CertificateRead] list_expiring_certificates_api_v1_certificates_expiring_get()

List Expiring Certificates

Certificates needing attention — ``expired`` or ``expiring_soon``.

Soonest expiry first; never-checked certificates (``expires_at``
NULL) sort last rather than jumping the queue.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.certificate_read import CertificateRead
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
    api_instance = pulsegrid_sdk.CertificatesApi(api_client)

    try:
        # List Expiring Certificates
        api_response = api_instance.list_expiring_certificates_api_v1_certificates_expiring_get()
        print("The response of CertificatesApi->list_expiring_certificates_api_v1_certificates_expiring_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CertificatesApi->list_expiring_certificates_api_v1_certificates_expiring_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[CertificateRead]**](CertificateRead.md)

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

# **record_certificate_check_api_v1_certificates_certificate_id_record_check_post**
> CertificateRead record_certificate_check_api_v1_certificates_certificate_id_record_check_post(certificate_id, certificate_check_request)

Record Certificate Check

Store an observed snapshot and recompute ``status``.

Every body field is optional: a bare ``{}`` stamps
``last_checked_at`` and recomputes the status from the stored
``expires_at``. Provided fields overwrite the snapshot (an explicit
``null`` clears that column). Naive ``expires_at`` values are
normalized to UTC on storage.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.certificate_check_request import CertificateCheckRequest
from pulsegrid_sdk.models.certificate_read import CertificateRead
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
    api_instance = pulsegrid_sdk.CertificatesApi(api_client)
    certificate_id = 56 # int | 
    certificate_check_request = pulsegrid_sdk.CertificateCheckRequest() # CertificateCheckRequest | 

    try:
        # Record Certificate Check
        api_response = api_instance.record_certificate_check_api_v1_certificates_certificate_id_record_check_post(certificate_id, certificate_check_request)
        print("The response of CertificatesApi->record_certificate_check_api_v1_certificates_certificate_id_record_check_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CertificatesApi->record_certificate_check_api_v1_certificates_certificate_id_record_check_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **certificate_id** | **int**|  | 
 **certificate_check_request** | [**CertificateCheckRequest**](CertificateCheckRequest.md)|  | 

### Return type

[**CertificateRead**](CertificateRead.md)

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

# **update_certificate_api_v1_certificates_certificate_id_patch**
> CertificateRead update_certificate_api_v1_certificates_certificate_id_patch(certificate_id, certificate_patch_request)

Update Certificate

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.certificate_patch_request import CertificatePatchRequest
from pulsegrid_sdk.models.certificate_read import CertificateRead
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
    api_instance = pulsegrid_sdk.CertificatesApi(api_client)
    certificate_id = 56 # int | 
    certificate_patch_request = pulsegrid_sdk.CertificatePatchRequest() # CertificatePatchRequest | 

    try:
        # Update Certificate
        api_response = api_instance.update_certificate_api_v1_certificates_certificate_id_patch(certificate_id, certificate_patch_request)
        print("The response of CertificatesApi->update_certificate_api_v1_certificates_certificate_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CertificatesApi->update_certificate_api_v1_certificates_certificate_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **certificate_id** | **int**|  | 
 **certificate_patch_request** | [**CertificatePatchRequest**](CertificatePatchRequest.md)|  | 

### Return type

[**CertificateRead**](CertificateRead.md)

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

