# CrateApiMonitorRevisionsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**restoreRevision**](CrateApiMonitorRevisionsApi.md#restorerevision) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router. |



## restoreRevision

> MonitorRead restoreRevision(monitorId, revisionId)

Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router.

### Example

```ts
import {
  Configuration,
  CrateApiMonitorRevisionsApi,
} from '@pulsegrid/sdk';
import type { RestoreRevisionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiMonitorRevisionsApi();

  const body = {
    // number
    monitorId: 56,
    // number
    revisionId: 56,
  } satisfies RestoreRevisionRequest;

  try {
    const data = await api.restoreRevision(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **monitorId** | `number` |  | [Defaults to `undefined`] |
| **revisionId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**MonitorRead**](MonitorRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Monitor restored from the revision |  -  |
| **401** | Unauthorized |  -  |
| **403** | Forbidden |  -  |
| **404** | Monitor or revision not found |  -  |
| **409** | Name conflict or revision race |  -  |
| **422** | Invalid revision snapshot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

