# ConfigApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**exportConfigApiV1ConfigExportGet**](ConfigApi.md#exportconfigapiv1configexportget) | **GET** /api/v1/config/export | Export Config |
| [**importConfigApiV1ConfigImportPost**](ConfigApi.md#importconfigapiv1configimportpost) | **POST** /api/v1/config/import | Import Config |
| [**listConfigSnapshotsApiV1ConfigSnapshotsGet**](ConfigApi.md#listconfigsnapshotsapiv1configsnapshotsget) | **GET** /api/v1/config/snapshots | List Config Snapshots |



## exportConfigApiV1ConfigExportGet

> ConfigExport exportConfigApiV1ConfigExportGet()

Export Config

The org\&#39;s full monitor + SLO configuration as a portable document.  Member-facing read: monitor custom-header credentials are masked for everyone but a human writer role (#70).

### Example

```ts
import {
  Configuration,
  ConfigApi,
} from '@pulsegrid/sdk';
import type { ExportConfigApiV1ConfigExportGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ConfigApi(config);

  try {
    const data = await api.exportConfigApiV1ConfigExportGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**ConfigExport**](ConfigExport.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## importConfigApiV1ConfigImportPost

> ConfigImportResult importConfigApiV1ConfigImportPost(configImportRequest)

Import Config

Upsert a config document into the org — idempotent, snapshot-recorded.  Monitors match existing rows by name; SLOs by (monitor name, SLO name). &#x60;&#x60;dry_run&#x60;&#x60; (the default) computes the same plan without writing anything. On a real apply the plan is persisted in one transaction and one &#x60;&#x60;config_snapshots&#x60;&#x60; row records the payload and the counts.

### Example

```ts
import {
  Configuration,
  ConfigApi,
} from '@pulsegrid/sdk';
import type { ImportConfigApiV1ConfigImportPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ConfigApi(config);

  const body = {
    // ConfigImportRequest
    configImportRequest: ...,
  } satisfies ImportConfigApiV1ConfigImportPostRequest;

  try {
    const data = await api.importConfigApiV1ConfigImportPost(body);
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
| **configImportRequest** | [ConfigImportRequest](ConfigImportRequest.md) |  | |

### Return type

[**ConfigImportResult**](ConfigImportResult.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listConfigSnapshotsApiV1ConfigSnapshotsGet

> ConfigSnapshotListResponse listConfigSnapshotsApiV1ConfigSnapshotsGet(limit, offset)

List Config Snapshots

Snapshot history, newest first (id tie-breaks same-second applies).  Member-facing read: the stored import document\&#39;s monitor header credentials are masked for everyone but a human writer role (#117), exactly as &#x60;&#x60;/config/export&#x60;&#x60; masks them for the live monitors (#70). The read stays open to members — only the credential *values* are masked, so the history, its metadata and every non-credential payload field remain readable.  Issue #208: &#x60;&#x60;limit&#x60;&#x60; / &#x60;&#x60;offset&#x60;&#x60; page the history. Snapshots are append-only and each row stores a whole import document (every monitor spec — headers and bodies included — plus every SLO spec), and nothing prunes them, so an unbounded list made one GET cost the sum of every historical import on each config page load. The bounds mirror &#x60;&#x60;GET /audit-logs&#x60;&#x60;: same parameter names, same default 50 and maximum 200, same &#x60;&#x60;created_at&#x60;&#x60; desc + &#x60;&#x60;id&#x60;&#x60; desc ordering that &#x60;&#x60;offset&#x60;&#x60; pages through. &#x60;&#x60;payload_json&#x60;&#x60; stays on the row — the config page\&#39;s \&quot;Load into import\&quot; viewer and #117\&#39;s member-read masking both read it off this list — so the fix bounds the transfer without dropping the field.  Issue #350: the response is now a &#x60;&#x60;ConfigSnapshotListResponse&#x60;&#x60; envelope (&#x60;&#x60;items&#x60;&#x60; / &#x60;&#x60;total&#x60;&#x60; / &#x60;&#x60;limit&#x60;&#x60; / &#x60;&#x60;offset&#x60;&#x60;) mirroring &#x60;&#x60;AuditLogListResponse&#x60;&#x60;, so the client can report the org\&#39;s true snapshot count and paginate through the full history.

### Example

```ts
import {
  Configuration,
  ConfigApi,
} from '@pulsegrid/sdk';
import type { ListConfigSnapshotsApiV1ConfigSnapshotsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ConfigApi(config);

  const body = {
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListConfigSnapshotsApiV1ConfigSnapshotsGetRequest;

  try {
    const data = await api.listConfigSnapshotsApiV1ConfigSnapshotsGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**ConfigSnapshotListResponse**](ConfigSnapshotListResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

