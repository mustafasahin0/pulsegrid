# GotoStep


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**name** | **str** |  | 
**timeout_ms** | **int** |  | [optional] [default to 10000]
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.goto_step import GotoStep

# TODO update the JSON string below
json = "{}"
# create an instance of GotoStep from a JSON string
goto_step_instance = GotoStep.from_json(json)
# print the JSON string representation of the object
print(GotoStep.to_json())

# convert the object into a dict
goto_step_dict = goto_step_instance.to_dict()
# create an instance of GotoStep from a dict
goto_step_from_dict = GotoStep.from_dict(goto_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


