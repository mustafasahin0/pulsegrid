# AssertVisibleStep


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**name** | **str** |  | 
**selector** | **str** |  | 
**timeout_ms** | **int** |  | [optional] [default to 10000]

## Example

```python
from pulsegrid_sdk.models.assert_visible_step import AssertVisibleStep

# TODO update the JSON string below
json = "{}"
# create an instance of AssertVisibleStep from a JSON string
assert_visible_step_instance = AssertVisibleStep.from_json(json)
# print the JSON string representation of the object
print(AssertVisibleStep.to_json())

# convert the object into a dict
assert_visible_step_dict = assert_visible_step_instance.to_dict()
# create an instance of AssertVisibleStep from a dict
assert_visible_step_from_dict = AssertVisibleStep.from_dict(assert_visible_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


