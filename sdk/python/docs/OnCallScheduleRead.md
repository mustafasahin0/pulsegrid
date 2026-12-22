# OnCallScheduleRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**handoff_hour_utc** | **int** |  | 
**has_calendar_token** | **bool** |  | [optional] [default to False]
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**participants** | [**List[OnCallParticipant]**](OnCallParticipant.md) |  | [optional] [default to []]
**rotation_type** | **str** |  | 
**timezone** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.on_call_schedule_read import OnCallScheduleRead

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallScheduleRead from a JSON string
on_call_schedule_read_instance = OnCallScheduleRead.from_json(json)
# print the JSON string representation of the object
print(OnCallScheduleRead.to_json())

# convert the object into a dict
on_call_schedule_read_dict = on_call_schedule_read_instance.to_dict()
# create an instance of OnCallScheduleRead from a dict
on_call_schedule_read_from_dict = OnCallScheduleRead.from_dict(on_call_schedule_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


