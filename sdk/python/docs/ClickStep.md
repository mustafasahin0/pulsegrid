# ClickStep


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**name** | **str** |  | 
**selector** | **str** |  | 
**timeout_ms** | **int** |  | [optional] [default to 10000]

## Example

```python
from pulsegrid_sdk.models.click_step import ClickStep

# TODO update the JSON string below
json = "{}"
# create an instance of ClickStep from a JSON string
click_step_instance = ClickStep.from_json(json)
# print the JSON string representation of the object
print(ClickStep.to_json())

# convert the object into a dict
click_step_dict = click_step_instance.to_dict()
# create an instance of ClickStep from a dict
click_step_from_dict = ClickStep.from_dict(click_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


