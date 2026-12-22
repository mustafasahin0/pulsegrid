# ScorecardsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**exportScorecardsCsvApiV1ScorecardsExportCsvGet**](ScorecardsApi.md#exportscorecardscsvapiv1scorecardsexportcsvget) | **GET** /api/v1/scorecards/export.csv | Export Scorecards Csv |
| [**getScorecardsApiV1ScorecardsGet**](ScorecardsApi.md#getscorecardsapiv1scorecardsget) | **GET** /api/v1/scorecards | Get Scorecards |



## exportScorecardsCsvApiV1ScorecardsExportCsvGet

> any exportScorecardsCsvApiV1ScorecardsExportCsvGet(weeks)

Export Scorecards Csv

The same scorecard data as a downloadable flat CSV.

### Example

```ts
import {
  Configuration,
  ScorecardsApi,
} from '@pulsegrid/sdk';
import type { ExportScorecardsCsvApiV1ScorecardsExportCsvGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScorecardsApi(config);

  const body = {
    // number (optional)
    weeks: 56,
  } satisfies ExportScorecardsCsvApiV1ScorecardsExportCsvGetRequest;

  try {
    const data = await api.exportScorecardsCsvApiV1ScorecardsExportCsvGet(body);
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
| **weeks** | `number` |  | [Optional] [Defaults to `8`] |

### Return type

**any**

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


## getScorecardsApiV1ScorecardsGet

> ScorecardReport getScorecardsApiV1ScorecardsGet(weeks)

Get Scorecards

Weekly reliability scorecards per monitor group (+ Ungrouped row).  Readable by any member; see the module docstring for the scoring math.

### Example

```ts
import {
  Configuration,
  ScorecardsApi,
} from '@pulsegrid/sdk';
import type { GetScorecardsApiV1ScorecardsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScorecardsApi(config);

  const body = {
    // number (optional)
    weeks: 56,
  } satisfies GetScorecardsApiV1ScorecardsGetRequest;

  try {
    const data = await api.getScorecardsApiV1ScorecardsGet(body);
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
| **weeks** | `number` |  | [Optional] [Defaults to `8`] |

### Return type

[**ScorecardReport**](ScorecardReport.md)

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

