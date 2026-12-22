# BrowserRunRead

One browser-service execution (V18).  The screenshot blob is never serialized here — ``screenshot_available`` tells the UI to offer the authenticated screenshot endpoint instead.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**error_message** | **str** |  | 
**id** | **int** |  | 
**monitor_id** | **int** |  | 
**ran_at** | **datetime** |  | 
**screenshot_available** | **bool** |  | [optional] [default to False]
**status** | **str** |  | 
**step_results** | [**List[BrowserStepResult]**](BrowserStepResult.md) |  | [optional] [default to []]
**total_duration_ms** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.browser_run_read import BrowserRunRead

# TODO update the JSON string below
json = "{}"
# create an instance of BrowserRunRead from a JSON string
browser_run_read_instance = BrowserRunRead.from_json(json)
# print the JSON string representation of the object
print(BrowserRunRead.to_json())

# convert the object into a dict
browser_run_read_dict = browser_run_read_instance.to_dict()
# create an instance of BrowserRunRead from a dict
browser_run_read_from_dict = BrowserRunRead.from_dict(browser_run_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


