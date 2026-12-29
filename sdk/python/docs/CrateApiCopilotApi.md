# pulsegrid_sdk.CrateApiCopilotApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_copilot_command**](CrateApiCopilotApi.md#create_copilot_command) | **POST** /api/v1/copilot/commands | 


# **create_copilot_command**
> CopilotExecuteResponse create_copilot_command(body)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.copilot_execute_response import CopilotExecuteResponse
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

# Configure API key authorization: ApiKeyHeader
configuration.api_key['ApiKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['ApiKeyHeader'] = 'Bearer'

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiCopilotApi(api_client)
    body = None # object | CopilotCommandCreateRequest

    try:
        api_response = api_instance.create_copilot_command(body)
        print("The response of CrateApiCopilotApi->create_copilot_command:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiCopilotApi->create_copilot_command: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| CopilotCommandCreateRequest | 

### Return type

[**CopilotExecuteResponse**](CopilotExecuteResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Executed |  -  |
**403** | Requires a writer role |  -  |
**422** | Draft failed validation (e.g. SSRF) |  -  |
**503** | AI is disabled for this organization (ai_disabled) |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

