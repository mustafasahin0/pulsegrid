# BrowserStepResult

One executed browser step's outcome (V18).  Deliberately excludes selectors, fill values and expected text so run history can never echo secrets back to readers.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**duration_ms** | **int** |  | 
**error** | **str** |  | [optional] 
**name** | **str** |  | 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.browser_step_result import BrowserStepResult

# TODO update the JSON string below
json = "{}"
# create an instance of BrowserStepResult from a JSON string
browser_step_result_instance = BrowserStepResult.from_json(json)
# print the JSON string representation of the object
print(BrowserStepResult.to_json())

# convert the object into a dict
browser_step_result_dict = browser_step_result_instance.to_dict()
# create an instance of BrowserStepResult from a dict
browser_step_result_from_dict = BrowserStepResult.from_dict(browser_step_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


