# ChaosDrillCompleteRequest

Verdict recorded when a running drill is completed.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**outcome_notes** | **str** |  | [optional] 
**passed** | **bool** |  | 

## Example

```python
from pulsegrid_sdk.models.chaos_drill_complete_request import ChaosDrillCompleteRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ChaosDrillCompleteRequest from a JSON string
chaos_drill_complete_request_instance = ChaosDrillCompleteRequest.from_json(json)
# print the JSON string representation of the object
print(ChaosDrillCompleteRequest.to_json())

# convert the object into a dict
chaos_drill_complete_request_dict = chaos_drill_complete_request_instance.to_dict()
# create an instance of ChaosDrillCompleteRequest from a dict
chaos_drill_complete_request_from_dict = ChaosDrillCompleteRequest.from_dict(chaos_drill_complete_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


