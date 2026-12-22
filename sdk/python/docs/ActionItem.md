# ActionItem


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**done** | **bool** |  | [optional] [default to False]
**owner** | **str** |  | [optional] 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.action_item import ActionItem

# TODO update the JSON string below
json = "{}"
# create an instance of ActionItem from a JSON string
action_item_instance = ActionItem.from_json(json)
# print the JSON string representation of the object
print(ActionItem.to_json())

# convert the object into a dict
action_item_dict = action_item_instance.to_dict()
# create an instance of ActionItem from a dict
action_item_from_dict = ActionItem.from_dict(action_item_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


