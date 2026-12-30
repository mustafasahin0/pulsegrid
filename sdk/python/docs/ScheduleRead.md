# ScheduleRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**handoff_hour_utc** | **int** |  | 
**has_calendar_token** | **bool** |  | 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**participants** | [**List[OnCallParticipant]**](OnCallParticipant.md) |  | 
**rotation_type** | **str** |  | 
**timezone** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.schedule_read import ScheduleRead

# TODO update the JSON string below
json = "{}"
# create an instance of ScheduleRead from a JSON string
schedule_read_instance = ScheduleRead.from_json(json)
# print the JSON string representation of the object
print(ScheduleRead.to_json())

# convert the object into a dict
schedule_read_dict = schedule_read_instance.to_dict()
# create an instance of ScheduleRead from a dict
schedule_read_from_dict = ScheduleRead.from_dict(schedule_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


