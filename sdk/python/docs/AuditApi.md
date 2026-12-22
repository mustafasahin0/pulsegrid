# pulsegrid_sdk.AuditApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**list_audit_logs_api_v1_audit_logs_get**](AuditApi.md#list_audit_logs_api_v1_audit_logs_get) | **GET** /api/v1/audit-logs | List Audit Logs


# **list_audit_logs_api_v1_audit_logs_get**
> AuditLogListResponse list_audit_logs_api_v1_audit_logs_get(limit=limit, offset=offset, action=action, resource_type=resource_type)

List Audit Logs

Paginated audit trail for the caller's org (owner/admin only).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.audit_log_list_response import AuditLogListResponse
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
    api_instance = pulsegrid_sdk.AuditApi(api_client)
    limit = 50 # int |  (optional) (default to 50)
    offset = 0 # int |  (optional) (default to 0)
    action = 'action_example' # str |  (optional)
    resource_type = 'resource_type_example' # str |  (optional)

    try:
        # List Audit Logs
        api_response = api_instance.list_audit_logs_api_v1_audit_logs_get(limit=limit, offset=offset, action=action, resource_type=resource_type)
        print("The response of AuditApi->list_audit_logs_api_v1_audit_logs_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AuditApi->list_audit_logs_api_v1_audit_logs_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**|  | [optional] [default to 50]
 **offset** | **int**|  | [optional] [default to 0]
 **action** | **str**|  | [optional] 
 **resource_type** | **str**|  | [optional] 

### Return type

[**AuditLogListResponse**](AuditLogListResponse.md)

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

