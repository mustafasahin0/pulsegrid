# WaitStep


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**ms** | **int** |  | [optional] 
**name** | **str** |  | 
**selector** | **str** |  | [optional] 
**timeout_ms** | **int** |  | [optional] [default to 10000]

## Example

```python
from pulsegrid_sdk.models.wait_step import WaitStep

# TODO update the JSON string below
json = "{}"
# create an instance of WaitStep from a JSON string
wait_step_instance = WaitStep.from_json(json)
# print the JSON string representation of the object
print(WaitStep.to_json())

# convert the object into a dict
wait_step_dict = wait_step_instance.to_dict()
# create an instance of WaitStep from a dict
wait_step_from_dict = WaitStep.from_dict(wait_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


