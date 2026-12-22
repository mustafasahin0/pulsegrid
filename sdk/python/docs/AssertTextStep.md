# AssertTextStep


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**name** | **str** |  | 
**selector** | **str** |  | [optional] 
**text** | **str** |  | 
**timeout_ms** | **int** |  | [optional] [default to 10000]

## Example

```python
from pulsegrid_sdk.models.assert_text_step import AssertTextStep

# TODO update the JSON string below
json = "{}"
# create an instance of AssertTextStep from a JSON string
assert_text_step_instance = AssertTextStep.from_json(json)
# print the JSON string representation of the object
print(AssertTextStep.to_json())

# convert the object into a dict
assert_text_step_dict = assert_text_step_instance.to_dict()
# create an instance of AssertTextStep from a dict
assert_text_step_from_dict = AssertTextStep.from_dict(assert_text_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


