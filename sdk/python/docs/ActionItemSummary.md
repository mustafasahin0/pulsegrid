# ActionItemSummary

``GET /action-items/summary`` — org-wide counters.  ``overdue`` counts items whose ``due_date`` is before today and whose status is not ``done``; buckets are not mutually exclusive (an open item past its due date counts in both ``open`` and ``overdue``), but done items are never overdue.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**done** | **int** |  | 
**in_progress** | **int** |  | 
**open** | **int** |  | 
**overdue** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.action_item_summary import ActionItemSummary

# TODO update the JSON string below
json = "{}"
# create an instance of ActionItemSummary from a JSON string
action_item_summary_instance = ActionItemSummary.from_json(json)
# print the JSON string representation of the object
print(ActionItemSummary.to_json())

# convert the object into a dict
action_item_summary_dict = action_item_summary_instance.to_dict()
# create an instance of ActionItemSummary from a dict
action_item_summary_from_dict = ActionItemSummary.from_dict(action_item_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


