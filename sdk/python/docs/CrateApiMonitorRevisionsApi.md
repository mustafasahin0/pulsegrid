# pulsegrid_sdk.CrateApiMonitorRevisionsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**restore_revision**](CrateApiMonitorRevisionsApi.md#restore_revision) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router.


# **restore_revision**
> MonitorRead restore_revision(monitor_id, revision_id)

Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors `restore_revision` in the Python router.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_read import MonitorRead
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
    api_instance = pulsegrid_sdk.CrateApiMonitorRevisionsApi(api_client)
    monitor_id = 56 # int | 
    revision_id = 56 # int | 

    try:
        # Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors `restore_revision` in the Python router.
        api_response = api_instance.restore_revision(monitor_id, revision_id)
        print("The response of CrateApiMonitorRevisionsApi->restore_revision:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorRevisionsApi->restore_revision: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **revision_id** | **int**|  | 

### Return type

[**MonitorRead**](MonitorRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Monitor restored from the revision |  -  |
**401** | Unauthorized |  -  |
**403** | Forbidden |  -  |
**404** | Monitor or revision not found |  -  |
**409** | Name conflict or revision race |  -  |
**422** | Invalid revision snapshot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

