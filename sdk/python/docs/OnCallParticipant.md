# OnCallParticipant


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**email** | **str** |  | 
**name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.on_call_participant import OnCallParticipant

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallParticipant from a JSON string
on_call_participant_instance = OnCallParticipant.from_json(json)
# print the JSON string representation of the object
print(OnCallParticipant.to_json())

# convert the object into a dict
on_call_participant_dict = on_call_participant_instance.to_dict()
# create an instance of OnCallParticipant from a dict
on_call_participant_from_dict = OnCallParticipant.from_dict(on_call_participant_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


