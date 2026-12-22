# OnCallCurrent

Who is on call right now for one schedule.  ``source`` says where the responder came from: an active override (``starts_at <= now < ends_at``, latest wins) takes precedence over the computed rotation slot. ``next_handoff_at`` is the override's end while an override is active, otherwise the next rotation boundary — and None when the schedule has no usable participants.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**active_override** | [**OnCallOverrideRead**](OnCallOverrideRead.md) |  | 
**next_handoff_at** | **datetime** |  | 
**responder** | [**OnCallResponder**](OnCallResponder.md) |  | 
**schedule_id** | **int** |  | 
**source** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.on_call_current import OnCallCurrent

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallCurrent from a JSON string
on_call_current_instance = OnCallCurrent.from_json(json)
# print the JSON string representation of the object
print(OnCallCurrent.to_json())

# convert the object into a dict
on_call_current_dict = on_call_current_instance.to_dict()
# create an instance of OnCallCurrent from a dict
on_call_current_from_dict = OnCallCurrent.from_dict(on_call_current_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


