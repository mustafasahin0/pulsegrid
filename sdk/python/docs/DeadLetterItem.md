# DeadLetterItem

One dead-lettered logical delivery across all sources (V14.4).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**attempt** | **int** |  | 
**channel_id** | **int** |  | [optional] 
**delivery_id** | **int** |  | 
**endpoint_id** | **int** |  | [optional] 
**error_message** | **str** |  | [optional] 
**event_type** | **str** |  | 
**occurred_at** | **datetime** |  | 
**source** | **str** |  | 
**status** | **str** |  | 
**subscriber_id** | **int** |  | [optional] 
**target_label** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.dead_letter_item import DeadLetterItem

# TODO update the JSON string below
json = "{}"
# create an instance of DeadLetterItem from a JSON string
dead_letter_item_instance = DeadLetterItem.from_json(json)
# print the JSON string representation of the object
print(DeadLetterItem.to_json())

# convert the object into a dict
dead_letter_item_dict = dead_letter_item_instance.to_dict()
# create an instance of DeadLetterItem from a dict
dead_letter_item_from_dict = DeadLetterItem.from_dict(dead_letter_item_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


