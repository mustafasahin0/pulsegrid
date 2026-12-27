# pulsegrid_sdk.CrateApiMfaApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**mfa_confirm**](CrateApiMfaApi.md#mfa_confirm) | **POST** /api/v1/auth/mfa/confirm | 
[**mfa_disable**](CrateApiMfaApi.md#mfa_disable) | **POST** /api/v1/auth/mfa/disable | 
[**mfa_enroll**](CrateApiMfaApi.md#mfa_enroll) | **POST** /api/v1/auth/mfa/enroll | 
[**mfa_regenerate_backup_codes**](CrateApiMfaApi.md#mfa_regenerate_backup_codes) | **POST** /api/v1/auth/mfa/backup-codes/regenerate | 
[**mfa_status**](CrateApiMfaApi.md#mfa_status) | **GET** /api/v1/auth/mfa/status | 
[**mfa_verify**](CrateApiMfaApi.md#mfa_verify) | **POST** /api/v1/auth/mfa/verify | 


# **mfa_confirm**
> MfaConfirmResponse mfa_confirm(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_confirm_response import MfaConfirmResponse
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
    api_instance = pulsegrid_sdk.CrateApiMfaApi(api_client)
    body = None # object | MfaConfirmRequest

    try:
        api_response = api_instance.mfa_confirm(body)
        print("The response of CrateApiMfaApi->mfa_confirm:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMfaApi->mfa_confirm: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| MfaConfirmRequest | 

### Return type

[**MfaConfirmResponse**](MfaConfirmResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | MFA enabled |  -  |
**401** | Invalid code |  -  |
**409** | No pending enrollment or MFA already enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_disable**
> object mfa_disable(body)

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
    api_instance = pulsegrid_sdk.CrateApiMfaApi(api_client)
    body = None # object | MfaStepUpRequest

    try:
        api_response = api_instance.mfa_disable(body)
        print("The response of CrateApiMfaApi->mfa_disable:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMfaApi->mfa_disable: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| MfaStepUpRequest | 

### Return type

**object**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | MFA disabled |  -  |
**401** | Invalid code |  -  |
**409** | MFA is not enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_enroll**
> MfaEnrollResponse mfa_enroll()

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiMfaApi(api_client)

    try:
        api_response = api_instance.mfa_enroll()
        print("The response of CrateApiMfaApi->mfa_enroll:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMfaApi->mfa_enroll: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**MfaEnrollResponse**](MfaEnrollResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | New pending enrollment |  -  |
**401** | Unauthorized |  -  |
**403** | API keys cannot access this endpoint |  -  |
**409** | MFA is already enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_regenerate_backup_codes**
> MfaBackupCodesResponse mfa_regenerate_backup_codes(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.mfa_backup_codes_response import MfaBackupCodesResponse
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
    api_instance = pulsegrid_sdk.CrateApiMfaApi(api_client)
    body = None # object | MfaStepUpRequest

    try:
        api_response = api_instance.mfa_regenerate_backup_codes(body)
        print("The response of CrateApiMfaApi->mfa_regenerate_backup_codes:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMfaApi->mfa_regenerate_backup_codes: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| MfaStepUpRequest | 

### Return type

[**MfaBackupCodesResponse**](MfaBackupCodesResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Fresh backup codes |  -  |
**401** | Invalid code |  -  |
**409** | MFA is not enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_status**
> MfaStatusResponse mfa_status()

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiMfaApi(api_client)

    try:
        api_response = api_instance.mfa_status()
        print("The response of CrateApiMfaApi->mfa_status:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMfaApi->mfa_status: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**MfaStatusResponse**](MfaStatusResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | MFA status |  -  |
**401** | Unauthorized |  -  |
**403** | API keys cannot access this endpoint |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **mfa_verify**
> TokenPair mfa_verify(body)

### Example


```python
import pulsegrid_sdk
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
    api_instance = pulsegrid_sdk.CrateApiMfaApi(api_client)
    body = None # object | MfaVerifyRequest

    try:
        api_response = api_instance.mfa_verify(body)
        print("The response of CrateApiMfaApi->mfa_verify:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMfaApi->mfa_verify: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| MfaVerifyRequest | 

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
**200** | Token pair |  -  |
**401** | Invalid code |  -  |
**503** | MFA is temporarily unavailable |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

