# pulsegrid_sdk.CrateApiAuditApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**list_audit_logs**](CrateApiAuditApi.md#list_audit_logs) | **GET** /api/v1/audit-logs | 


# **list_audit_logs**
> AuditLogListResponse list_audit_logs(limit=limit, offset=offset, action=action, resource_type=resource_type)

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAuditApi(api_client)
    limit = 56 # int | Page size (1-200, default 50) (optional)
    offset = 56 # int | Row offset (default 0) (optional)
    action = 'action_example' # str | Exact action filter (optional)
    resource_type = 'resource_type_example' # str | Exact resource_type filter (optional)

    try:
        api_response = api_instance.list_audit_logs(limit=limit, offset=offset, action=action, resource_type=resource_type)
        print("The response of CrateApiAuditApi->list_audit_logs:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAuditApi->list_audit_logs: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**| Page size (1-200, default 50) | [optional] 
 **offset** | **int**| Row offset (default 0) | [optional] 
 **action** | **str**| Exact action filter | [optional] 
 **resource_type** | **str**| Exact resource_type filter | [optional] 

### Return type

[**AuditLogListResponse**](AuditLogListResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Audit log page |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

