# FillStep


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**name** | **str** |  | 
**selector** | **str** |  | 
**timeout_ms** | **int** |  | [optional] [default to 10000]
**value** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.fill_step import FillStep

# TODO update the JSON string below
json = "{}"
# create an instance of FillStep from a JSON string
fill_step_instance = FillStep.from_json(json)
# print the JSON string representation of the object
print(FillStep.to_json())

# convert the object into a dict
fill_step_dict = fill_step_instance.to_dict()
# create an instance of FillStep from a dict
fill_step_from_dict = FillStep.from_dict(fill_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


