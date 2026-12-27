# pulsegrid_sdk.CrateApiAuthApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**accept_invite**](CrateApiAuthApi.md#accept_invite) | **POST** /api/v1/auth/accept-invite | 
[**login**](CrateApiAuthApi.md#login) | **POST** /api/v1/auth/login | 
[**refresh**](CrateApiAuthApi.md#refresh) | **POST** /api/v1/auth/refresh | 
[**register**](CrateApiAuthApi.md#register) | **POST** /api/v1/auth/register | 


# **accept_invite**
> TokenPair accept_invite(body)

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
    api_instance = pulsegrid_sdk.CrateApiAuthApi(api_client)
    body = None # object | AcceptInviteRequest

    try:
        api_response = api_instance.accept_invite(body)
        print("The response of CrateApiAuthApi->accept_invite:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAuthApi->accept_invite: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| AcceptInviteRequest | 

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
**403** | Invite sent to a different email address |  -  |
**404** | Invite not found |  -  |
**409** | Email already registered |  -  |
**410** | Invite already accepted, superseded, or expired |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **login**
> LoginResponse login(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.login_response import LoginResponse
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
    api_instance = pulsegrid_sdk.CrateApiAuthApi(api_client)
    body = None # object | LoginRequest

    try:
        api_response = api_instance.login(body)
        print("The response of CrateApiAuthApi->login:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAuthApi->login: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| LoginRequest | 

### Return type

[**LoginResponse**](LoginResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Token pair or MFA challenge |  -  |
**401** | Invalid email or password |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **refresh**
> TokenPair refresh(body)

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
    api_instance = pulsegrid_sdk.CrateApiAuthApi(api_client)
    body = None # object | RefreshRequest

    try:
        api_response = api_instance.refresh(body)
        print("The response of CrateApiAuthApi->refresh:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAuthApi->refresh: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| RefreshRequest | 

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
**200** | New token pair |  -  |
**401** | Invalid, revoked, or replayed refresh token |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **register**
> TokenPair register(body)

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
    api_instance = pulsegrid_sdk.CrateApiAuthApi(api_client)
    body = None # object | RegisterRequest

    try:
        api_response = api_instance.register(body)
        print("The response of CrateApiAuthApi->register:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAuthApi->register: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| RegisterRequest | 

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
**201** | Token pair |  -  |
**409** | Email already registered or slug allocation exhausted |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

