# OnCallScheduleCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**handoff_hour_utc** | **int** |  | [optional] [default to 9]
**name** | **str** |  | 
**participants** | [**List[OnCallParticipant]**](OnCallParticipant.md) |  | 
**rotation_type** | **str** |  | [optional] [default to 'weekly']
**timezone** | **str** |  | [optional] [default to 'UTC']

## Example

```python
from pulsegrid_sdk.models.on_call_schedule_create_request import OnCallScheduleCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallScheduleCreateRequest from a JSON string
on_call_schedule_create_request_instance = OnCallScheduleCreateRequest.from_json(json)
# print the JSON string representation of the object
print(OnCallScheduleCreateRequest.to_json())

# convert the object into a dict
on_call_schedule_create_request_dict = on_call_schedule_create_request_instance.to_dict()
# create an instance of OnCallScheduleCreateRequest from a dict
on_call_schedule_create_request_from_dict = OnCallScheduleCreateRequest.from_dict(on_call_schedule_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


